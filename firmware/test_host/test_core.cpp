// Host tests of the control logic: c++ -std=c++17 test_core.cpp ../lib/core/core.cpp
#include <cstdio>
#include <string>

#include "../lib/core/core.h"

using namespace bs;

static int failures = 0, checks = 0;
#define CHECK(x)                                              \
  do {                                                        \
    checks++;                                                 \
    if (!(x)) {                                               \
      failures++;                                             \
      std::printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #x); \
    }                                                         \
  } while (0)

static Inputs banks(float a, float b, float temp = 20) {
  Inputs in;
  in.bank[0].soc = a;
  in.bank[1].soc = b;
  in.bank[0].temp_c = in.bank[1].temp_c = temp;
  return in;
}

constexpr uint32_t T0 = 1750000000 - 1750000000 % 86400;  // a UTC midnight

static void defaults_save_energy() {
  Controller c;
  Outputs o = c.step(T0, banks(80, 80));
  CHECK(!o.want_pi);
  CHECK(!o.counter);
  CHECK(o.sensor_interval_s == 600);
  CHECK(c.cfg.camera_mode == CameraMode::OnDemand);
  CHECK(!c.cfg.heat);
}

static void levels_have_hysteresis() {
  Controller c;
  c.step(T0, banks(80, 80));
  CHECK(c.level() == Level::Full);
  c.step(T0 + 1, banks(69, 69));
  CHECK(c.level() == Level::Normal);
  c.step(T0 + 2, banks(72, 72));  // not yet 70 + 5
  CHECK(c.level() == Level::Normal);
  c.step(T0 + 3, banks(76, 76));
  CHECK(c.level() == Level::Full);
  c.step(T0 + 4, banks(10, 10));
  CHECK(c.level() == Level::Survival);
  c.step(T0 + 5, banks(22, 22));
  CHECK(c.level() == Level::Survival);
  c.step(T0 + 6, banks(26, 26));
  CHECK(c.level() == Level::Saving);
}

static void camera_on_demand_expires() {
  Controller c;
  c.step(T0, banks(60, 60));
  CHECK(c.camera_on(T0, 0) == CameraResult::Ok);
  CHECK(c.step(T0 + 299, banks(60, 60)).want_pi);
  CHECK(!c.step(T0 + 301, banks(60, 60)).want_pi);
}

static void reserve_is_untouchable() {
  Controller c;
  c.cfg.set("camera_mode", "fixed");
  Outputs o = c.step(T0, banks(15, 15));
  CHECK(!o.want_pi);
  CHECK(o.sensor_interval_s == 1800);
  CHECK(c.camera_on(T0, 5) == CameraResult::BatteryTooLow);
  // a running session is cancelled when the battery falls into survival
  Controller d;
  d.step(T0, banks(60, 60));
  d.camera_on(T0, 30);
  CHECK(!d.step(T0 + 10, banks(19, 19)).want_pi);
  CHECK(!d.step(T0 + 20, banks(60, 60)).want_pi);
}

static void saving_shortens_sessions_and_stops_automation() {
  Controller c;
  c.cfg.set("camera_mode", "fixed");
  Outputs o = c.step(T0, banks(30, 30));
  CHECK(!o.want_pi);
  CHECK(o.sensor_interval_s == 900);
  c.camera_on(T0, 30);
  CHECK(c.session_end() == T0 + 180);
}

static void fixed_mode_has_daily_budget() {
  Controller c;
  c.cfg.set("camera_mode", "fixed");
  c.cfg.set("fixed_hours_normal", "2");
  uint32_t t = T0;
  int on = 0;
  for (; t < T0 + 86400; t += 60)
    if (c.step(t, banks(55, 55)).want_pi) on += 60;
  CHECK(on >= 7200 && on <= 7320);
  CHECK(c.step(t, banks(55, 55)).want_pi);  // new day
  Controller full;
  full.cfg.set("camera_mode", "fixed");
  full.cfg.set("fixed_hours_normal", "0");
  CHECK(full.step(T0, banks(90, 90)).want_pi);
}

static void schedule_windows_and_timezone() {
  Controller c;
  CHECK(c.cfg.set("camera_mode", "scheduled"));
  CHECK(c.cfg.set("windows", "07:00-07:10,23:50-00:10"));
  CHECK(c.cfg.set("tz_min", "60"));
  Inputs in = banks(60, 60);
  CHECK(c.step(T0 + 6 * 3600 + 60, in).want_pi);   // 07:01 local
  CHECK(!c.step(T0 + 7 * 3600, in).want_pi);       // 08:00 local
  CHECK(c.step(T0 + 23 * 3600, in).want_pi);       // 00:00 local, crosses midnight
}

static void banks_are_shared_sensibly() {
  Controller c;
  Outputs o = c.step(T0, banks(60, 55));
  CHECK(o.load[0] && !o.load[1]);
  CHECK(o.charge_bank == 1);                       // reserve first
  o = c.step(T0 + 1, banks(60, 70));               // difference below 15: keep
  CHECK(o.load[0] && !o.load[1]);
  o = c.step(T0 + 2, banks(50, 70));
  CHECK(o.load[1] && !o.load[0]);
  CHECK(o.charge_bank == 0);
  o = c.step(T0 + 3, banks(3, 4));                 // almost empty: both connected
  CHECK(o.load[0] && o.load[1]);
  Controller d;
  o = d.step(T0, banks(60, 95));                   // reserve already above target
  CHECK(o.load[1]);
  CHECK(o.charge_bank == 0);
}

static void no_charging_in_the_cold() {
  Controller c;
  CHECK(c.step(T0, banks(50, 50, -2)).charge_bank == -1);
  CHECK(c.step(T0 + 1, banks(50, 50, 3)).charge_bank == -1);  // hysteresis
  CHECK(c.step(T0 + 2, banks(50, 50, 5)).charge_bank >= 0);
  CHECK(c.step(T0 + 3, banks(50, 50, 46)).charge_bank == -1);
  Inputs in = banks(60, 40);
  in.bank[1].temp_c = -5;
  Controller d;
  CHECK(d.step(T0, in).charge_bank == 0);
}

static void heat_only_with_surplus() {
  Controller c;
  c.cfg.set("heat", "1");
  Inputs in = banks(90, 90);
  in.outdoor_c = 0;
  in.nest_c = 4;
  CHECK(!c.step(T0, in).want_pi);                  // no sun
  in.solar_w = 4;
  CHECK(c.step(T0 + 1, in).reason == Reason::Heat);
  in.bank[0].soc = in.bank[1].soc = 50;
  CHECK(!c.step(T0 + 2, in).want_pi);
}

static void pi_power_sequence() {
  PiPower p;
  p.step(0, true, false);
  CHECK(p.powered() && !p.shutdown_requested());
  p.step(10, false, false);
  CHECK(p.powered() && p.shutdown_requested());
  p.step(20, false, true);
  CHECK(p.powered());
  p.step(26, false, true);
  CHECK(!p.powered());
  p.step(30, true, false);
  p.step(31, false, false);
  p.step(31 + PiPower::STOP_TIMEOUT_S, false, false);  // hung Pi
  CHECK(!p.powered());
}

static void beam_counter_direction() {
  BeamCounter b;
  auto pass = [&](bool from_outside) {
    b.update(from_outside, !from_outside);
    b.update(true, true);
    b.update(!from_outside, from_outside);
    b.update(false, false);
  };
  pass(true);
  pass(true);
  pass(false);
  CHECK(b.entries == 2 && b.exits == 1);
  b.update(true, false);  // peeks in and leaves
  b.update(true, true);
  b.update(true, false);
  b.update(false, false);
  CHECK(b.entries == 2 && b.exits == 1);
}

static void soc_counts_charge() {
  SocEstimator s;
  s.update(0, 3.27f, -50);
  CHECK(s.soc == 50);
  s.update(-600, 3.26f, -50);
  CHECK(s.soc > 39.9f && s.soc < 40.1f);
  s.update(0, 3.6f, 20);
  CHECK(s.soc == 100);
  s.update(0, 2.85f, -100);
  CHECK(s.soc == 5);
}

static void protocol_validates_input() {
  Controller c;
  PiPower p;
  RamStore store(3);
  Protocol proto(c, p, store);
  proto.outputs = c.step(T0, banks(60, 60));
  CHECK(proto.handle("PING", T0) == "OK birdsync 1");
  CHECK(proto.handle("SET sensor_min 5", T0) == "OK" && c.cfg.sensor_min == 5);
  CHECK(proto.config_dirty);
  CHECK(proto.handle("SET sensor_min 0", T0) == "ERR invalid");
  CHECK(proto.handle("SET saving_pct 5", T0) == "ERR invalid");
  CHECK(proto.handle("SET normal_pct 80", T0) == "ERR invalid");  // above full_pct
  CHECK(proto.handle("SET windows 25:00-26:00", T0) == "ERR invalid");
  CHECK(proto.handle("SET nope 1", T0) == "ERR invalid");
  CHECK(proto.handle("CAMERA ON abc", T0) == "ERR syntax");
  CHECK(proto.handle("CAMERA ON 2", T0) == "OK left_s=120");
  CHECK(proto.handle("STATUS", T0).rfind("OK level=normal", 0) == 0);
  CHECK(proto.handle("WIFI aG9tZQ== c2VjcmV0", T0) == "OK");
  CHECK(proto.handle("WIFI?", T0) == "OK ssid=aG9tZQ== pass=c2VjcmV0");
  CHECK(proto.handle("WIFI?", T0) == "ERR none");  // read once
  CHECK(proto.handle("TIME 12", T0) == "ERR invalid");
  CHECK(proto.handle("rm -rf", T0) == "ERR unknown");
  CHECK(proto.handle(std::string(300, 'A'), T0) == "ERR too_long");
  for (int i = 0; i < 5; i++) {
    Sample s;
    store.add(s);
  }
  std::string log = proto.handle("LOG 0", T0);
  CHECK(log.rfind("D seq=3 ", 0) == 0);
  CHECK(log.find("OK next=5") != std::string::npos);
}

static void state_survives_sleep() {
  Controller a;
  a.step(T0, banks(40, 70));
  a.camera_on(T0, 10);
  Controller b;
  b.restore(a.save());
  CHECK(b.session_end() == a.session_end());
  CHECK(b.save().supply == 1);
  CHECK(b.level() == a.level());
}

// A dark week in fixed mode: the camera stops early and the reserve holds.
static void dark_week_keeps_reserve() {
  Controller c;
  c.cfg.set("camera_mode", "fixed");
  float a = 80, b = 80;
  int camera_below_normal = 0;
  for (uint32_t t = T0; t < T0 + 7 * 86400; t += 60) {
    Outputs o = c.step(t, banks(a, b));
    if (o.want_pi && (a + b) / 2 < 40) camera_below_normal++;
    float drain = o.want_pi ? 2.1f : 0.045f;  // watts, planning figures
    float pct = drain * 60 / 3600 / 19.2f * 100;
    (c.save().supply ? b : a) -= pct;
  }
  CHECK(camera_below_normal == 0);
  CHECK((a + b) / 2 > 20);
  CHECK(a > 0 && b > 0);
}

int main() {
  defaults_save_energy();
  levels_have_hysteresis();
  camera_on_demand_expires();
  reserve_is_untouchable();
  saving_shortens_sessions_and_stops_automation();
  fixed_mode_has_daily_budget();
  schedule_windows_and_timezone();
  banks_are_shared_sensibly();
  no_charging_in_the_cold();
  heat_only_with_surplus();
  pi_power_sequence();
  beam_counter_direction();
  soc_counts_charge();
  protocol_validates_input();
  state_survives_sleep();
  dark_week_keeps_reserve();
  std::printf("%d checks, %d failures\n", checks, failures);
  return failures ? 1 : 0;
}
