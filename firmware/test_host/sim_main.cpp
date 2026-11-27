// BirdSync simulator: the real control logic with an invented environment.
// Reads protocol lines on stdin. Extra commands:
//   ADVANCE <seconds>
//   SIM <soc_a|soc_b|temp|sun> <value>      sun: 0..2 multiplier of the harvest
//   SIM start <unix time>
#include <cmath>
#include <iostream>
#include <sstream>

#include "../lib/core/core.h"

using namespace bs;

namespace {
constexpr double CAPACITY_MAH = 6000;
constexpr double BUS_V = 3.2;

struct World {
  Controller ctl;
  PiPower pi;
  RamStore store;
  Protocol proto{ctl, pi, store};
  uint32_t now = 1750000000;
  uint32_t next_sample = 0;
  double soc[2] = {78, 64};
  double temp_offset = 0;
  double sun = 1.0;

  double outdoor() const {
    double hour = fmod(now / 3600.0, 24.0);
    return 14 + temp_offset + 6 * sin((hour - 9) / 24 * 2 * M_PI);
  }
  double solar() const {
    double hour = fmod(now / 3600.0, 24.0);
    if (hour < 7 || hour > 19) return 0;
    return 4.0 * sun * sin((hour - 7) / 12 * M_PI);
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
    proto.outputs = ctl.step(now, in);
    pi.step(now, proto.outputs.want_pi, pi.shutdown_requested());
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
      x.weight_g = 82 + 18 * (sin(now / 5000.0) > 0.4);
      x.soc_a = soc[0];
      x.soc_b = soc[1];
      x.solar_w = in.solar_w;
      proto.latest = x;
      store.add(x);
      next_sample = now + proto.outputs.sensor_interval_s;
    }
  }

  void advance(uint32_t seconds) {
    while (seconds) {
      uint32_t step = std::min<uint32_t>(seconds, pi.powered() ? 5 : 60);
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
        else if (key == "start") { w.now = static_cast<uint32_t>(v); w.next_sample = 0; }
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
