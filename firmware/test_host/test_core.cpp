// Host tests of the control logic: make test-core
#include <cstdio>
#include <string>

#include <cmath>
#include <random>

#include "../lib/core/core.h"
#include "../lib/core/smart.h"
#include "../lib/core/trace.h"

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
  Smart smart;
  PowerTrace trace;
  Protocol proto(c, p, store, smart, trace);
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

// ------------------------------------------------------------- smart behaviour
// An invented nest with a known truth: noisy scale, slow drift, a resident that
// comes and goes. The detector sees only the grams, as on the real house.
struct Nest {
  Config cfg;
  Smart smart;
  std::mt19937 rng{42};
  double nest_g = 60;
  uint32_t now = 1743465600;  // 1 April 2025, 00:00 UTC
  int true_visits = 0;        // arrivals that at least one reading saw
  bool was_home = false;

  double uniform() { return std::uniform_real_distribution<>(0, 1)(rng); }

  // share of daytime at home, mean visit length, whether the bird sleeps there
  void days(int n, double bird, double share, int stay_s, bool nights, double growth = 0) {
    std::normal_distribution<> noise(0, 0.4);
    bool home = false;
    uint32_t until = 0;
    for (uint32_t end = now + n * 86400; now < end; now += 30) {
      int hour = now % 86400 / 3600;
      if (hour >= 20 || hour < 6) {
        home = nights;
        until = now;
      } else if (now >= until) {
        home = !home && share > 0;
        double mean = home ? stay_s : stay_s * (1 - share) / (share > 0 ? share : 1);
        if (share == 0) mean = 3600;
        until = now + 30 + static_cast<uint32_t>(-mean * std::log(1 - uniform()));
      }
      nest_g += growth * 30 / 86400 + 0.0002 * noise(rng);
      if (home && !was_home) true_visits++;
      was_home = home;
      smart.weigh(now, static_cast<float>(nest_g + (home ? bird : 0) + noise(rng)), cfg);
    }
  }
};

static void activity_is_recovered_from_noisy_weights() {
  for (double bird : {10.9, 18.6, 28.0}) {
    Nest n;
    n.days(2, bird, 0.1, 120, false, 2.0);  // visits while material piles up 2 g a day
    int seen = n.smart.state().weight_count;
    CHECK(n.true_visits > 20);
    CHECK(std::abs(seen - n.true_visits) <= n.true_visits / 10 + 1);
    CHECK(std::fabs(n.smart.estimate(n.cfg).median_g - bird) < 0.7);
  }
  Nest empty;
  empty.days(5, 0, 0, 600, false, 1.0);  // nobody: drift and noise only
  CHECK(empty.smart.state().weight_count == 0);
}

static void resident_is_estimated_or_left_open() {
  Nest great;
  great.days(2, 18.6, 0.1, 120, false);
  Estimate e = great.smart.estimate(great.cfg);
  CHECK(e.decided && std::string(species_code(e.resident())) == "great_tit");

  // 11 g fits blue and crested tit alike: no decision from weight alone
  Nest small;
  small.days(2, 11.2, 0.1, 120, false);
  CHECK(!small.smart.estimate(small.cfg).decided);
  int blue = -2;
  CHECK(parse_species("blue_tit", blue));
  for (int i = 0; i < 8; i++) small.smart.vote(blue, 85);  // pictures settle it
  e = small.smart.estimate(small.cfg);
  CHECK(e.decided && e.resident() == blue);

  // the entrance ring excludes birds that cannot get in
  Nest sparrow;
  sparrow.days(2, 28.0, 0.1, 120, false);
  CHECK(std::string(species_code(sparrow.smart.estimate(sparrow.cfg).resident())) == "house_sparrow");
  sparrow.cfg.set("hole_mm", "28");
  CHECK(!sparrow.smart.estimate(sparrow.cfg).decided);
  sparrow.cfg.set("species", "nuthatch");  // the user knows best
  CHECK(sparrow.smart.estimate(sparrow.cfg).confidence == 100);
  sparrow.cfg.set("species", "auto");
  sparrow.smart.forget_resident();
  CHECK(sparrow.smart.estimate(sparrow.cfg).weights == 0);
}

static void phases_follow_a_breeding_season() {
  Nest n;
  n.days(4, 18.6, 0.06, 150, false);
  CHECK(n.smart.phase() == Phase::Prospecting);
  n.days(5, 18.6, 0.75, 1500, true);
  CHECK(n.smart.phase() == Phase::Incubation);
  CHECK(n.smart.advice(n.cfg).sensor_min == 5);
  CHECK(n.smart.advice(n.cfg).hot_c == 34);
  n.days(8, 18.6, 0.75, 1500, true);
  CHECK(n.smart.phase() == Phase::Incubation);
  n.days(5, 18.6, 0.2, 90, true, 3.0);  // chicks: many short visits, weight grows
  CHECK(n.smart.phase() == Phase::Nestlings);
  n.days(4, 0, 0, 600, false);
  CHECK(n.smart.phase() == Phase::Fledged);
  n.days(9, 0, 0, 600, false);
  CHECK(n.smart.phase() == Phase::Empty);
  CHECK(n.smart.advice(n.cfg).sensor_min == 30);
  n.cfg.set("adapt", "0");
  CHECK(n.smart.advice(n.cfg).sensor_min == 0);

  Nest winter;
  winter.now = 1764547200;  // 1 December 2025
  winter.days(4, 18.6, 0.02, 120, true);
  CHECK(winter.smart.phase() == Phase::Roosting);
  CHECK(winter.smart.advice(winter.cfg).sensor_min == 20);
  CHECK(in_season(-1, 1743465600, false) && !in_season(-1, 1743465600, true));
}

static Environment mild() {
  Environment e;
  e.nest_c = 18;
  e.nest_rh = 60;
  e.out_c = 15;
  e.out_rh = 65;
  e.hpa = 1015;
  return e;
}

static void environment_raises_and_clears_alerts() {
  Config cfg;
  Smart s;
  uint32_t t = T0;
  auto step = [&](const Environment &e) { s.sense(t += 600, e, cfg); };
  for (int i = 0; i < 6; i++) step(mild());
  CHECK(s.alerts() == 0);
  Environment e = mild();
  e.nest_c = 36;
  step(e);
  CHECK(s.alert(Alert::NestHot) && s.alert(Alert::TempRise));
  e.nest_c = 34.5f;
  step(e);
  CHECK(s.alert(Alert::NestHot));  // hysteresis
  for (int i = 0; i < 6; i++) step(mild());
  CHECK(s.alerts() == 0);
  CHECK(s.state().log_count == 2 && s.state().log[0].end > s.state().log[0].start);

  e = mild();
  e.nest_rh = 95;
  step(e);
  CHECK(!s.alert(Alert::Damp));  // needs an hour
  for (int i = 0; i < 6; i++) step(e);
  CHECK(s.alert(Alert::Damp));
  step(mild());
  CHECK(!s.alert(Alert::Damp));

  e = mild();
  for (int i = 0; i < 18; i++) {  // 5 hPa lost in three hours
    e.hpa -= 5.0f / 18;
    step(e);
  }
  CHECK(s.alert(Alert::Storm));
  for (int i = 0; i < 24; i++) step(e);
  CHECK(!s.alert(Alert::Storm));

  e = mild();
  e.out_c = -6;
  step(e);
  CHECK(s.alert(Alert::Frost));
  e.out_c = 37;
  step(e);
  CHECK(s.alert(Alert::Heatwave) && !s.alert(Alert::Frost));

  e = mild();
  e.nest_ok = false;
  step(e);
  CHECK(!s.alert(Alert::Sensor));
  step(e);
  CHECK(s.alert(Alert::Sensor));
  step(mild());
  CHECK(!s.alert(Alert::Sensor));

  s.weigh(t, 60, cfg);
  s.weigh(t + 30, 360, cfg);  // a squirrel on the tray
  CHECK(s.alert(Alert::HeavyVisitor));
  CHECK(s.state().weight_count == 0);
}

static void unusual_is_learned_per_hour() {
  Config cfg;
  Smart s;
  uint32_t t = T0;
  Environment e = mild();
  for (; t < T0 + 8 * 86400; t += 600) {  // eight ordinary days, nest 3 °C warmer
    e.out_c = 14 + 6 * std::sin(t % 86400 / 86400.0 * 6.2832);
    e.nest_c = e.out_c + 3;
    s.sense(t, e, cfg);
    CHECK(!s.alert(Alert::Unusual));
  }
  e.nest_c = e.out_c + 12;
  s.sense(t, e, cfg);
  CHECK(s.alert(Alert::Unusual));
}

static void missing_parents_are_noticed() {
  Nest n;
  n.days(6, 18.6, 0.75, 1500, true);
  CHECK(n.smart.phase() == Phase::Incubation);
  n.now += 7 * 3600;  // 07:00, then nobody comes
  Environment e = mild();
  for (int i = 0; i < 36; i++, n.now += 600) {
    n.smart.weigh(n.now, static_cast<float>(n.nest_g), n.cfg);
    n.smart.sense(n.now, e, n.cfg);
  }
  CHECK(n.smart.alert(Alert::NoVisits));
  Sample x;
  n.smart.fill(x);
  CHECK(x.alerts & (1u << static_cast<int>(Alert::NoVisits)));
}

static void identification_photos_are_opt_in_and_limited() {
  Controller c;
  Inputs in = banks(60, 60);
  in.advice.want_photo = true;
  CHECK(!c.step(T0, in).want_pi);  // off by default
  c.cfg.set("id_photos", "2");
  CHECK(c.step(T0 + 10, in).reason == Reason::Identify);
  CHECK(!c.step(T0 + 200, in).want_pi);  // two minutes, then at least an hour apart
  CHECK(c.step(T0 + 3700, in).want_pi);
  CHECK(!c.step(T0 + 7500, in).want_pi);  // daily limit
  Inputs low = banks(30, 30);
  low.advice.want_photo = true;
  CHECK(!c.step(T0 + 90000, low).want_pi);
}

static void smart_protocol_and_memory() {
  Controller c;
  PiPower p;
  RamStore store(3);
  Smart smart;
  PowerTrace trace;
  Protocol proto(c, p, store, smart, trace);
  CHECK(proto.handle("VOTE great_tit 90", T0) == "OK");
  CHECK(proto.handle("VOTE dodo 90", T0) == "ERR invalid");
  CHECK(proto.handle("VOTE auto 90", T0) == "ERR invalid");
  for (int i = 0; i < 4; i++) proto.handle("VOTE great_tit 90", T0);
  CHECK(proto.handle("PROFILE", T0).find("resident=great_tit") != std::string::npos);
  CHECK(proto.handle("ACTIVITY", T0).rfind("OK present=0", 0) == 0);
  CHECK(proto.handle("ALERTS", T0) == "OK active=none count=0");
  CHECK(proto.handle("SET species blue_tit", T0) == "OK");
  CHECK(proto.handle("SET species dodo", T0) == "ERR invalid");
  CHECK(proto.handle("SET hemisphere south", T0) == "OK" && c.cfg.south);
  CHECK(proto.handle("GET", T0).find("species=blue_tit") != std::string::npos);
  Smart::State saved = smart.state();
  Smart other;
  other.restore(saved);
  Config automatic;
  CHECK(other.estimate(automatic).decided);
  CHECK(proto.handle("SPECIES RESET", T0) == "OK");
  CHECK(smart.estimate(automatic).votes == 0);
}

// --------------------------------------------------------------- power sessions
static void start_session(PowerTrace &t, uint32_t now) {
  t.arm();
  for (int i = 0; i < 40; i++) t.rest(3300, 3, 25);
  t.begin(now, 1, 63.4f);
}

static void a_short_sag_is_caught_and_attributed() {
  PowerTrace t;
  start_session(t, T0);
  for (int i = 0; i < 2000; i++) t.sample(3220, 500, 5, 2900);  // 10 s booting
  CHECK(t.mark("ready"));
  CHECK(t.mark("live"));
  for (int i = 0; i < 60000; i++)  // five minutes, one 15 ms burst
    t.sample(i >= 30000 && i < 30003 ? 2810 : 3180, i >= 30000 && i < 30003 ? 1900 : 650, 5, 2900);
  const PowerSession &s = t.state().current;
  CHECK(s.rest_mv == 3300 && s.bank == 1 && s.soc == 63);
  CHECK(s.min_mv == 2810 && s.peak_ma == 1900);
  CHECK(std::string(name(static_cast<Activity>(s.min_activity))) == "live");
  CHECK(s.low_ms == 15 && (s.flags & LOW_VOLTAGE));
  CHECK(s.by_activity_mv[static_cast<int>(Activity::Boot)] == 3220);
  CHECK(s.by_activity_mv[static_cast<int>(Activity::Audio)] == 0);
  // the curve was compressed several times and still holds the burst
  const PowerCurve &c = t.state().live;
  CHECK(c.used <= PowerCurve::BINS && c.bin_ms > PowerCurve::FIRST_BIN_MS);
  int low = 9999;
  for (int i = 0; i < c.used; i++)
    if (c.bins[i].min_mv && c.bins[i].min_mv < low) low = c.bins[i].min_mv;
  CHECK(low == 2810);
  t.end(T0 + 311);
  CHECK(!t.open() && t.logged() == 1 && t.logged_at(0).seconds == 311);
  CHECK(t.state().last.seq == 1);
  start_session(t, T0 + 4000);
  CHECK(t.state().last.seq == 1 && t.state().live.seq == 2);  // the previous curve stays
}

static void restarts_are_noticed() {
  PowerTrace t;
  start_session(t, T0);
  t.sample(3100, 900, 5, 2900);
  t.mark("ready");
  t.mark("ready");
  CHECK(t.state().current.flags & PI_RESTART);
  PowerTrace::State saved = t.state();  // what was in flash when the power failed
  PowerTrace after;
  after.restore(saved);
  after.recover(true);
  CHECK(!after.open() && after.logged() == 1);
  CHECK((after.logged_at(0).flags & (ESP_RESTART | BROWNOUT)) == (ESP_RESTART | BROWNOUT));
  after.recover(true);
  CHECK(after.logged() == 1);
  for (int i = 0; i < 40; i++) {
    start_session(after, T0 + 100 * i);
    after.end(T0 + 100 * i + 10);
  }
  CHECK(after.logged() == PowerTrace::LOG_SIZE);
  CHECK(after.logged_at(0).seq + PowerTrace::LOG_SIZE - 1 == after.logged_at(PowerTrace::LOG_SIZE - 1).seq);
}

static void power_protocol() {
  Controller c;
  PiPower p;
  RamStore store(3);
  Smart smart;
  PowerTrace trace;
  Protocol proto(c, p, store, smart, trace);
  CHECK(proto.handle("POWER", T0) == "OK count=0 open=0 warn_mv=2900");
  start_session(trace, T0);
  trace.sample(3150, 700, 5, 2900);
  CHECK(proto.handle("MARK live", T0) == "OK");
  CHECK(proto.handle("MARK boot", T0) == "ERR invalid");
  CHECK(proto.handle("MARK party", T0) == "ERR invalid");
  CHECK(proto.handle("POWER", T0).find("min_mv=3150") != std::string::npos);
  CHECK(proto.handle("TRACE LIVE", T0).find("mv=3150") != std::string::npos);
  CHECK(proto.handle("TRACE LAST", T0).find("total=0") != std::string::npos);
  CHECK(proto.handle("TRACE SIDEWAYS", T0) == "ERR syntax");
  CHECK(proto.handle("SET sag_mv 3000", T0) == "OK" && c.cfg.sag_mv == 3000);
  CHECK(proto.handle("SET sag_mv 100", T0) == "ERR invalid");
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
  activity_is_recovered_from_noisy_weights();
  resident_is_estimated_or_left_open();
  phases_follow_a_breeding_season();
  environment_raises_and_clears_alerts();
  unusual_is_learned_per_hour();
  missing_parents_are_noticed();
  identification_photos_are_opt_in_and_limited();
  smart_protocol_and_memory();
  a_short_sag_is_caught_and_attributed();
  restarts_are_noticed();
  power_protocol();
  std::printf("%d checks, %d failures\n", checks, failures);
  return failures ? 1 : 0;
}
