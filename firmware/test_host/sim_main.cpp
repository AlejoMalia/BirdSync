// BirdSync simulator: the real control logic with an invented environment.
// Reads protocol lines on stdin. Extra commands:
//   ADVANCE <seconds>
//   SIM <soc_a|soc_b|temp|sun> <value>      sun: 0..2 multiplier of the harvest
//   SIM start <unix time>
//   SIM bird <grams>      resident weight (0: nobody lives here)
//   SIM stage <0..3>      0 visits, 1 nest building, 2 incubation, 3 chicks
//   SIM seen <species>    what the invented picture classifier would report
#include <cmath>
#include <iostream>
#include <sstream>

#include "../lib/core/core.h"
#include "../lib/core/smart.h"
#include "../lib/core/trace.h"

using namespace bs;

namespace {
constexpr double CAPACITY_MAH = 6000;
constexpr double BUS_V = 3.2;

struct World {
  Controller ctl;
  PiPower pi;
  RamStore store;
  Smart smart;
  PowerTrace trace;
  Protocol proto{ctl, pi, store, smart, trace};
  uint32_t next_weigh = 0;
  double bird = 18.6;  // a great tit
  int stage = 1;
  uint32_t now = 1750000000;
  uint32_t next_sample = 0;
  double soc[2] = {78, 64};
  double temp_offset = 0;
  double sun = 1.0;

  double outdoor() const {
    double hour = fmod(now / 3600.0, 24.0);
    return 14 + temp_offset + 6 * sin((hour - 9) / 24 * 2 * M_PI);
  }
  // Invented comings and goings, repeatable: pseudo-noise from the time itself.
  static double chance(uint32_t k) {
    uint32_t x = k * 2654435761u;
    x ^= x >> 15;
    x *= 2246822519u;
    x ^= x >> 13;
    return (x % 10000) / 10000.0;
  }
  bool at_home() const {
    if (bird <= 0) return false;
    double hour = fmod(now / 3600.0, 24.0);
    bool night = hour >= 20.5 || hour < 6.5;
    if (night) return stage >= 2;
    uint32_t slot = now / 90;  // visits last a minute or two
    double share = stage == 0 ? 0.02 : stage == 1 ? 0.06 : stage == 2 ? 0.7 : 0.22;
    if (stage == 2) slot = now / 900;  // long sitting spells
    return chance(slot) < share;
  }
  double scale() const {
    double nest = 62 + (stage >= 3 ? 20 : 0) + (chance(now) - 0.5);
    return nest + (at_home() ? bird + (chance(now / 90 + 7) - 0.5) : 0);
  }

  double solar() const {
    double hour = fmod(now / 3600.0, 24.0);
    if (hour < 7 || hour > 19) return 0;
    return 4.0 * sun * sin((hour - 7) / 12 * M_PI);
  }

  // Invented electrical behaviour: draw by activity, with short Wi-Fi bursts.
  static uint16_t draw_ma(uint8_t activity, uint32_t k) {
    static const int base[] = {2, 800, 380, 620, 760, 450};
    int ma = base[activity] + static_cast<int>(chance(k) * 60);
    if (activity >= 2 && chance(k * 7 + 3) < 0.03) ma += 700;
    return static_cast<uint16_t>(ma);
  }
  // Battery voltage = resting voltage minus the drop in its internal resistance.
  uint16_t volts(int bank, int ma) const {
    return static_cast<uint16_t>(3000 + 4.5 * soc[bank] - 0.18 * ma);
  }

  void tick(uint32_t dt) {
    now += dt;
    Inputs &in = proto.inputs;
    in.outdoor_c = outdoor();
    in.nest_c = outdoor() + 3;
    in.solar_w = solar();
    for (int i = 0; i < 2; i++) {
      in.bank[i].soc = soc[i];
      in.bank[i].volts = 3.0 + 0.0045 * soc[i];
      in.bank[i].temp_c = outdoor() + 2;
    }
    if (now >= next_weigh) {
      smart.weigh(now, static_cast<float>(scale()), ctl.cfg);
      next_weigh = now + ctl.cfg.ble_period_s;
    }
    in.advice = smart.advice(ctl.cfg);
    proto.outputs = ctl.step(now, in);
    bool was_on = pi.powered();
    pi.step(now, proto.outputs.want_pi, pi.shutdown_requested());
    int bank = ctl.save().supply;
    if (!was_on && pi.powered() && ctl.cfg.power_trace) {  // one second at rest first
      trace.arm();
      for (int k = 0; k < 8; k++) trace.rest(volts(bank, 2 + k % 2), 2 + k % 2, 125);
      trace.begin(now, bank, soc[bank]);
    }
    if (trace.open() && pi.powered())
      for (uint32_t ms = 0; ms < dt * 1000; ms += 100) {
        uint16_t draw = draw_ma(trace.state().activity, now * 10 + ms / 100);
        trace.sample(volts(bank, draw), draw, 100, ctl.cfg.sag_mv);
      }
    if (was_on && !pi.powered()) trace.end(now);
    // energy balance in watt seconds -> percent
    double load_w = 0.006 + (pi.powered() ? 2.1 : 0) + (proto.outputs.counter ? 0.1 : 0);
    int s = ctl.save().supply;
    double ma[2] = {0, 0};
    ma[s] -= load_w / BUS_V * 1000;
    int c = proto.outputs.charge_bank;
    if (c >= 0) ma[c] += in.solar_w * 0.75 / BUS_V * 1000;
    for (int i = 0; i < 2; i++) {
      in.bank[i].current_ma = ma[i];
      soc[i] += 100.0 * ma[i] * dt / 3600.0 / CAPACITY_MAH;
      soc[i] = std::max(0.0, std::min(100.0, soc[i]));
      in.bank[i].soc = soc[i];
    }
    if (now >= next_sample) {
      Sample x;
      x.t = now;
      x.nest_c = in.nest_c;
      x.nest_rh = 62 - (in.nest_c - 17);
      x.out_c = in.outdoor_c;
      x.out_rh = 68 - 1.5 * (in.outdoor_c - 14);
      x.hpa = 1014 + 3 * sin(now / 200000.0);
      x.lux = in.solar_w * 9000;
      x.weight_g = scale();
      x.soc_a = soc[0];
      x.soc_b = soc[1];
      x.solar_w = in.solar_w;
      Environment env;
      env.nest_c = x.nest_c;
      env.nest_rh = x.nest_rh;
      env.out_c = x.out_c;
      env.out_rh = x.out_rh;
      env.hpa = x.hpa;
      smart.sense(now, env, ctl.cfg);
      smart.fill(x);
      proto.latest = x;
      store.add(x);
      next_sample = now + proto.outputs.sensor_interval_s;
    }
  }

  void advance(uint32_t seconds) {
    while (seconds) {
      uint32_t step = std::min<uint32_t>(seconds, pi.powered() ? 5 : ctl.cfg.ble_period_s);
      tick(step);
      seconds -= step;
    }
  }
};
}  // namespace

int main() {
  World w;
  w.tick(0);
  std::string line;
  while (std::getline(std::cin, line)) {
    std::istringstream in(line);
    std::string cmd, key;
    double v = 0;
    in >> cmd;
    if (cmd == "ADVANCE") {
      if (in >> v && v >= 0 && v <= 86400 * 400) {
        w.advance(static_cast<uint32_t>(v));
        std::cout << "OK time=" << w.now << std::endl;
      } else {
        std::cout << "ERR invalid" << std::endl;
      }
    } else if (cmd == "SIM") {
      if (in >> key >> v) {
        if (key == "soc_a") w.soc[0] = v;
        else if (key == "soc_b") w.soc[1] = v;
        else if (key == "temp") w.temp_offset = v;
        else if (key == "sun") w.sun = v;
        else if (key == "start") { w.now = static_cast<uint32_t>(v); w.next_sample = w.next_weigh = 0; }
        else if (key == "bird") w.bird = v;
        else if (key == "stage") w.stage = static_cast<int>(v);
        w.tick(0);
        std::cout << "OK" << std::endl;
      } else {
        std::cout << "ERR syntax" << std::endl;
      }
    } else {
      std::string reply = w.proto.handle(line, w.now);
      if (w.proto.new_time) w.proto.new_time = 0;  // the simulator keeps its own clock
      w.tick(0);                                   // apply the request at once
      std::cout << reply << std::endl;
    }
  }
}
