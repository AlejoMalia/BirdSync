#include "core.h"
#include "smart.h"
#include "trace.h"

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <sstream>

namespace bs {

const char *name(Level l) {
  static const char *n[] = {"survival", "saving", "normal", "full"};
  return n[static_cast<int>(l)];
}
const char *name(CameraMode m) {
  static const char *n[] = {"ondemand", "scheduled", "fixed"};
  return n[static_cast<int>(m)];
}
const char *name(Reason r) {
  static const char *n[] = {"none", "ondemand", "schedule", "fixed", "heat", "identify"};
  return n[static_cast<int>(r)];
}

// ---------------------------------------------------------------- parsing
static bool to_int(const std::string &s, int lo, int hi, int &out) {
  if (s.empty() || s.size() > 7) return false;
  char *end = nullptr;
  long v = std::strtol(s.c_str(), &end, 10);
  if (*end != '\0' || v < lo || v > hi) return false;
  out = static_cast<int>(v);
  return true;
}

static bool parse_clock(const std::string &s, int &minutes) {
  size_t colon = s.find(':');
  int h, m;
  if (colon == std::string::npos || !to_int(s.substr(0, colon), 0, 23, h) ||
      !to_int(s.substr(colon + 1), 0, 59, m))
    return false;
  minutes = h * 60 + m;
  return true;
}

static bool parse_windows(const std::string &s, std::vector<Window> &out) {
  std::vector<Window> w;
  if (s != "none") {
    std::stringstream ss(s);
    std::string item;
    while (std::getline(ss, item, ',')) {
      size_t dash = item.find('-');
      Window x{};
      if (dash == std::string::npos || !parse_clock(item.substr(0, dash), x.start_min) ||
          !parse_clock(item.substr(dash + 1), x.end_min) || x.start_min == x.end_min)
        return false;
      w.push_back(x);
    }
    if (w.empty() || w.size() > 4) return false;
  }
  out = w;
  return true;
}

bool Config::set(const std::string &k, const std::string &v) {
  Config c = *this;
  int b = 0;
  bool ok = false;
  if (k == "sensor_min") ok = to_int(v, 1, 120, c.sensor_min);
  else if (k == "camera_mode") {
    ok = true;
    if (v == "ondemand") c.camera_mode = CameraMode::OnDemand;
    else if (v == "scheduled") c.camera_mode = CameraMode::Scheduled;
    else if (v == "fixed") c.camera_mode = CameraMode::Fixed;
    else ok = false;
  } else if (k == "session_min") ok = to_int(v, 1, 30, c.session_min);
  else if (k == "windows") ok = parse_windows(v, c.windows);
  else if (k == "fixed_hours_normal") ok = to_int(v, 0, 24, c.fixed_hours_normal);
  else if (k == "full_pct") ok = to_int(v, 1, 99, c.full_pct);
  else if (k == "normal_pct") ok = to_int(v, 1, 99, c.normal_pct);
  else if (k == "saving_pct") ok = to_int(v, 10, 99, c.saving_pct);  // reserve floor
  else if (k == "hysteresis") ok = to_int(v, 1, 15, c.hysteresis);
  else if (k == "reserve_target") ok = to_int(v, 20, 100, c.reserve_target);
  else if (k == "ble_period_s") ok = to_int(v, 10, 600, c.ble_period_s);
  else if (k == "ble_window_s") ok = to_int(v, 1, 10, c.ble_window_s);
  else if (k == "counter") { ok = to_int(v, 0, 1, b); c.counter = b; }
  else if (k == "heat") { ok = to_int(v, 0, 1, b); c.heat = b; }
  else if (k == "heat_below_c") ok = to_int(v, -20, 15, c.heat_below_c);
  else if (k == "nest_alert_c") ok = to_int(v, 25, 45, c.nest_alert_c);
  else if (k == "tz_min") ok = to_int(v, -720, 840, c.tz_min);
  else if (k == "activity") { ok = to_int(v, 0, 1, b); c.activity = b; }
  else if (k == "bird_min_g") ok = to_int(v, 3, 30, c.bird_min_g);
  else if (k == "species") ok = parse_species(v, c.species);
  else if (k == "hole_mm") ok = to_int(v, 28, 35, c.hole_mm);
  else if (k == "hemisphere") { ok = v == "north" || v == "south"; c.south = v == "south"; }
  else if (k == "adapt") { ok = to_int(v, 0, 1, b); c.adapt = b; }
  else if (k == "id_photos") ok = to_int(v, 0, 6, c.id_photos);
  else if (k == "power_trace") { ok = to_int(v, 0, 1, b); c.power_trace = b; }
  else if (k == "sag_mv") ok = to_int(v, 2500, 3200, c.sag_mv);
  if (!ok || !(c.saving_pct < c.normal_pct && c.normal_pct < c.full_pct)) return false;
  *this = c;
  return true;
}

std::string Config::dump() const {
  std::string w;
  for (const auto &x : windows) {
    char buf[24];
    std::snprintf(buf, sizeof buf, "%s%02d:%02d-%02d:%02d", w.empty() ? "" : ",",
                  x.start_min / 60, x.start_min % 60, x.end_min / 60, x.end_min % 60);
    w += buf;
  }
  if (w.empty()) w = "none";
  std::ostringstream o;
  o << "sensor_min=" << sensor_min << " camera_mode=" << name(camera_mode)
    << " session_min=" << session_min << " windows=" << w
    << " fixed_hours_normal=" << fixed_hours_normal << " full_pct=" << full_pct
    << " normal_pct=" << normal_pct << " saving_pct=" << saving_pct
    << " hysteresis=" << hysteresis << " reserve_target=" << reserve_target
    << " ble_period_s=" << ble_period_s << " ble_window_s=" << ble_window_s
    << " counter=" << counter << " heat=" << heat << " heat_below_c=" << heat_below_c
    << " nest_alert_c=" << nest_alert_c << " tz_min=" << tz_min << " activity=" << activity
    << " bird_min_g=" << bird_min_g << " species=" << species_code(species)
    << " hole_mm=" << hole_mm << " hemisphere=" << (south ? "south" : "north")
    << " adapt=" << adapt << " id_photos=" << id_photos << " power_trace=" << power_trace
    << " sag_mv=" << sag_mv;
  return o.str();
}

// ------------------------------------------------------------ state of charge
float SocEstimator::update(float delta_mah, float volts, float current_ma) {
  if (soc < 0) {  // rough first guess; the flat LiFePO4 curve is corrected later
    if (volts >= 3.40f) soc = 90;
    else if (volts >= 3.30f) soc = 70;
    else if (volts >= 3.25f) soc = 50;
    else if (volts >= 3.20f) soc = 30;
    else if (volts >= 3.00f) soc = 15;
    else soc = 5;
  } else {
    soc += 100.0f * delta_mah / capacity_mah;
  }
  // anchors: end of charge and nearly empty
  if (volts >= 3.55f && current_ma >= 0 && current_ma < 100) soc = 100;
  if (volts <= 2.90f && current_ma > -300) soc = std::min(soc, 5.0f);
  soc = std::max(0.0f, std::min(100.0f, soc));
  return soc;
}

// ---------------------------------------------------------------- controller
void Controller::update_level(float t) {
  auto raw = [&](float pct) {
    if (pct > cfg.full_pct) return Level::Full;
    if (pct >= cfg.normal_pct) return Level::Normal;
    if (pct >= cfg.saving_pct) return Level::Saving;
    return Level::Survival;
  };
  Level now = raw(t);
  if (!have_level_ || now < level_) {
    level_ = now;  // going down is immediate
    have_level_ = true;
    return;
  }
  Level up = raw(t - cfg.hysteresis);  // going up needs a margin
  if (up > level_) level_ = up;
}

int Controller::max_session_min() const {
  switch (level_) {
    case Level::Survival: return 0;
    case Level::Saving: return 3;
    default: return 30;
  }
}

CameraResult Controller::camera_on(uint32_t now, int minutes) {
  if (minutes > 24 * 60) return CameraResult::BadRequest;
  if (level_ == Level::Survival) return CameraResult::BatteryTooLow;
  if (minutes <= 0) minutes = cfg.session_min;
  minutes = std::min(minutes, max_session_min());
  session_end_ = now + static_cast<uint32_t>(minutes) * 60;
  return CameraResult::Ok;
}

void Controller::camera_off() { session_end_ = 0; }

Outputs Controller::step(uint32_t now, const Inputs &in) {
  Outputs o;
  const Bank *b = in.bank;
  total_ = (b[0].soc + b[1].soc) / 2;
  update_level(total_);
  if (level_ == Level::Survival) session_end_ = 0;

  // daily budget of the fixed mode
  uint32_t local = now + static_cast<int32_t>(cfg.tz_min) * 60;
  uint32_t today = local / 86400;
  if (today != day_) {
    day_ = today;
    fixed_used_s_ = 0;
    id_count_ = 0;
  } else if (fixed_running_ && now > last_step_) {
    fixed_used_s_ += now - last_step_;
  }
  last_step_ = now;

  // supply: use the fuller bank, switching only on a clear difference
  int other = 1 - supply_;
  if (b[other].soc - b[supply_].soc >= 15 ||
      (b[supply_].soc < 10 && b[other].soc > b[supply_].soc))
    supply_ = other;
  other = 1 - supply_;
  o.load[supply_] = true;
  o.load[other] = b[supply_].soc < 5;  // never risk a blackout

  // charging: temperature window with hysteresis, reserve first
  for (int i = 0; i < 2; i++) {
    float t = b[i].temp_c;
    if (t < 1 || t > 45) blocked_[i] = true;
    else if (t > 4 && t < 42) blocked_[i] = false;
  }
  auto can = [&](int i, float limit) { return !blocked_[i] && b[i].soc < limit; };
  if (can(other, cfg.reserve_target)) o.charge_bank = other;
  else if (can(supply_, 99)) o.charge_bank = supply_;
  else if (can(other, 99)) o.charge_bank = other;
  else o.charge_bank = -1;

  // sensors
  int interval = in.advice.sensor_min > 0 ? in.advice.sensor_min : cfg.sensor_min;
  if (level_ == Level::Saving) interval = std::max(interval, 15);
  if (level_ == Level::Survival) interval = std::max(interval, 30);
  o.sensor_interval_s = interval * 60;
  o.counter = cfg.counter && level_ >= Level::Normal;
  o.nest_hot = in.nest_c >= (in.advice.hot_c > 0 ? in.advice.hot_c : cfg.nest_alert_c);

  // camera / Pi
  fixed_running_ = false;
  if (session_end_ > now) {
    o.reason = Reason::OnDemand;
  } else if (cfg.camera_mode == CameraMode::Scheduled && level_ >= Level::Normal) {
    int m = static_cast<int>(local % 86400) / 60;
    for (const auto &w : cfg.windows) {
      bool inside = w.start_min < w.end_min ? (m >= w.start_min && m < w.end_min)
                                            : (m >= w.start_min || m < w.end_min);
      if (inside) o.reason = Reason::Schedule;
    }
  } else if (cfg.camera_mode == CameraMode::Fixed && level_ >= Level::Normal) {
    bool budget = level_ == Level::Full ||
                  fixed_used_s_ < static_cast<uint32_t>(cfg.fixed_hours_normal) * 3600;
    if (budget) {
      o.reason = Reason::Fixed;
      fixed_running_ = level_ == Level::Normal;
    }
  }
  // short photo session to identify the resident while it is on the scale
  if (level_ < Level::Normal || cfg.id_photos == 0) id_end_ = 0;
  if (o.reason == Reason::None && level_ >= Level::Normal && cfg.id_photos > 0) {
    if (id_end_ <= now && in.advice.want_photo && id_count_ < cfg.id_photos &&
        (id_last_ == 0 || now - id_last_ >= 3600)) {
      id_end_ = now + 120;
      id_last_ = now;
      id_count_++;
    }
    if (id_end_ > now) o.reason = Reason::Identify;
  }
  if (o.reason == Reason::None && cfg.heat && level_ == Level::Full && in.solar_w > 2.0f &&
      in.outdoor_c < cfg.heat_below_c && in.nest_c < 25)
    o.reason = Reason::Heat;  // uses surplus sun only
  o.want_pi = o.reason != Reason::None;
  return o;
}

Controller::State Controller::save() const {
  State s;
  s.level = have_level_ ? static_cast<int>(level_) : -1;
  s.supply = supply_;
  s.session_end = session_end_;
  s.last_step = last_step_;
  s.day = day_;
  s.fixed_used_s = fixed_used_s_;
  s.fixed_running = fixed_running_;
  s.blocked[0] = blocked_[0];
  s.blocked[1] = blocked_[1];
  s.id_end = id_end_;
  s.id_last = id_last_;
  s.id_count = id_count_;
  return s;
}

void Controller::restore(const State &s) {
  have_level_ = s.level >= 0;
  if (have_level_) level_ = static_cast<Level>(s.level);
  supply_ = s.supply ? 1 : 0;
  session_end_ = s.session_end;
  last_step_ = s.last_step;
  day_ = s.day;
  fixed_used_s_ = s.fixed_used_s;
  fixed_running_ = s.fixed_running;
  blocked_[0] = s.blocked[0];
  blocked_[1] = s.blocked[1];
  id_end_ = s.id_end;
  id_last_ = s.id_last;
  id_count_ = s.id_count;
}

// ------------------------------------------------------------------ Pi power
void PiPower::step(uint32_t now, bool want, bool halted) {
  switch (state_) {
    case Off:
      if (want) { state_ = On; since_ = now; halted_at_ = 0; }
      break;
    case On:
      if (!want) { state_ = Stopping; since_ = now; halted_at_ = 0; }
      break;
    case Stopping:
      if (halted && !halted_at_) halted_at_ = now;
      if ((halted_at_ && now - halted_at_ >= GRACE_S) || now - since_ >= STOP_TIMEOUT_S)
        state_ = Off;
      break;
  }
}

void PiPower::goodbye(uint32_t now) {
  if (state_ == On) { state_ = Stopping; since_ = now; halted_at_ = 0; }
}

// -------------------------------------------------------------- beam counter
void BeamCounter::update(bool outer, bool inner) {
  if (!outer && !inner) {
    // a passage touched both beams and left on the side opposite to where it came
    if (both_ && first_ == 1 && last_ == 2) entries++;
    if (both_ && first_ == 2 && last_ == 1) exits++;
    first_ = last_ = 0;
    both_ = false;
    return;
  }
  if (outer && inner) both_ = true;
  else last_ = outer ? 1 : 2;
  if (!first_ && !(outer && inner)) first_ = outer ? 1 : 2;
}

// ------------------------------------------------------------------- samples
std::string Sample::line() const {
  char buf[384];
  std::snprintf(buf, sizeof buf,
                "D seq=%u t=%u nest_c=%.1f nest_rh=%.0f out_c=%.1f out_rh=%.0f hpa=%.0f "
                "lux=%.0f weight_g=%.1f soc_a=%.1f soc_b=%.1f solar_w=%.2f entries=%d exits=%d "
                "visits=%d present_s=%d bird_g=%.1f alerts=%u",
                static_cast<unsigned>(seq), static_cast<unsigned>(t), nest_c, nest_rh, out_c,
                out_rh, hpa, lux, weight_g, soc_a, soc_b, solar_w,
                static_cast<int>(entries), static_cast<int>(exits), static_cast<int>(visits),
                static_cast<int>(present_s), bird_g, static_cast<unsigned>(alerts));
  return buf;
}

void RamStore::add(Sample &s) {
  s.seq = next_++;
  data_.push_back(s);
  if (data_.size() > cap_) data_.erase(data_.begin());
}

std::vector<Sample> RamStore::since(uint32_t seq, size_t max) {
  std::vector<Sample> out;
  for (const auto &s : data_)
    if (s.seq > seq && out.size() < max) out.push_back(s);
  return out;
}

// ------------------------------------------------------------------ protocol
std::string Protocol::status(uint32_t now) const {
  uint32_t left = ctl_.session_end() > now ? ctl_.session_end() - now : 0;
  char buf[640];
  std::snprintf(
      buf, sizeof buf,
      "OK level=%s soc=%.1f soc_a=%.1f soc_b=%.1f volts_a=%.2f volts_b=%.2f "
      "ma_a=%.0f ma_b=%.0f temp_a=%.1f temp_b=%.1f supply=%s charge=%s solar_w=%.2f "
      "pi=%d shutdown=%d reason=%s left_s=%u interval_s=%d nest_hot=%d wifi=%d time=%u "
      "present=%d phase=%s resident=%s alerts=%s",
      name(ctl_.level()), ctl_.total_soc(), inputs.bank[0].soc, inputs.bank[1].soc,
      inputs.bank[0].volts, inputs.bank[1].volts, inputs.bank[0].current_ma,
      inputs.bank[1].current_ma, inputs.bank[0].temp_c, inputs.bank[1].temp_c,
      ctl_.save().supply ? "B" : "A",
      outputs.charge_bank < 0 ? "none" : (outputs.charge_bank ? "B" : "A"), inputs.solar_w,
      pi_.powered(), pi_.shutdown_requested(), name(outputs.reason),
      static_cast<unsigned>(left), outputs.sensor_interval_s, outputs.nest_hot,
      wifi_ssid_.empty() ? 0 : 1, static_cast<unsigned>(now), smart_.present(),
      name(smart_.phase()), species_code(smart_.estimate(ctl_.cfg).resident()),
      smart_.active_list().c_str());
  return buf;
}

std::string Protocol::activity() const {
  const Smart::State &s = smart_.state();
  char buf[200];
  std::snprintf(buf, sizeof buf,
                "OK present=%d bird_g=%.1f base_g=%.1f visits_today=%d present_min=%u "
                "last_visit=%u enabled=%d",
                s.present, s.last_bird_g, s.has_base ? s.base : 0.0f, s.day_visits,
                static_cast<unsigned>(s.day_present_s / 60), static_cast<unsigned>(s.last_visit),
                ctl_.cfg.activity);
  return buf;
}

std::string Protocol::profile() const {
  Estimate e = smart_.estimate(ctl_.cfg);
  Advice a = smart_.advice(ctl_.cfg);
  char buf[256];
  std::snprintf(buf, sizeof buf,
                "OK species=%s resident=%s candidate=%s conf=%d phase=%s weights=%d "
                "median_g=%.1f votes=%.1f hot_c=%.0f interval_min=%d adapt=%d",
                species_code(ctl_.cfg.species), species_code(e.resident()),
                species_code(e.best), e.confidence, name(smart_.phase()), e.weights, e.median_g,
                e.votes, a.hot_c > 0 ? a.hot_c : static_cast<float>(ctl_.cfg.nest_alert_c),
                outputs.sensor_interval_s / 60, ctl_.cfg.adapt);
  return buf;
}

std::string Protocol::alerts() const {
  std::string out;
  const Smart::State &s = smart_.state();
  int count = std::min(s.log_count, Smart::LOG_SIZE);
  for (int i = 0; i < count; i++) {  // oldest first
    const AlertEvent &e = s.log[(s.log_count - count + i) % Smart::LOG_SIZE];
    char buf[128];
    std::snprintf(buf, sizeof buf, "D code=%s start=%u end=%u value=%.1f\n",
                  name(static_cast<Alert>(e.code)), static_cast<unsigned>(e.start),
                  static_cast<unsigned>(e.end), e.value);
    out += buf;
  }
  return out + "OK active=" + smart_.active_list() + " count=" + std::to_string(count);
}

// Finished sessions, oldest first, and the running one when there is one.
std::string Protocol::power() const {
  auto row = [](const PowerSession &s, bool open) {
    char buf[320];
    std::snprintf(
        buf, sizeof buf,
        "D seq=%u start=%u seconds=%u rest_mv=%u min_mv=%u end_mv=%u peak_ma=%u low_ms=%u "
        "bank=%s soc=%u flags=%u min_at=%s boot_mv=%u idle_mv=%u live_mv=%u record_mv=%u "
        "audio_mv=%u open=%d\n",
        static_cast<unsigned>(s.seq), static_cast<unsigned>(s.start), s.seconds, s.rest_mv,
        s.min_mv, s.end_mv, s.peak_ma, static_cast<unsigned>(s.low_ms), s.bank ? "B" : "A", s.soc,
        s.flags, name(static_cast<Activity>(s.min_activity)), s.by_activity_mv[1],
        s.by_activity_mv[2], s.by_activity_mv[3], s.by_activity_mv[4], s.by_activity_mv[5], open);
    return std::string(buf);
  };
  std::string out;
  for (int i = 0; i < trace_.logged(); i++) out += row(trace_.logged_at(i), false);
  if (trace_.open()) out += row(trace_.state().current, true);
  return out + "OK count=" + std::to_string(trace_.logged() + trace_.open()) +
         " open=" + std::to_string(trace_.open()) + " warn_mv=" + std::to_string(ctl_.cfg.sag_mv);
}

// The curve of the running session, or of the last finished one, in pages.
std::string Protocol::curve(bool last, int from) const {
  const PowerCurve &c = last ? trace_.state().last : trace_.state().live;
  std::string out;
  int i = from, sent = 0;
  for (; i < c.used && sent < 60; i++) {
    const PowerBin &b = c.bins[i];
    if (!b.min_mv) continue;
    char buf[96];
    std::snprintf(buf, sizeof buf, "D ms=%u mv=%u ma=%u act=%s\n",
                  static_cast<unsigned>(i * c.bin_ms), b.min_mv, b.max_ma,
                  name(static_cast<Activity>(b.activity)));
    out += buf;
    sent++;
  }
  return out + "OK seq=" + std::to_string(c.seq) + " bin_ms=" + std::to_string(c.bin_ms) +
         " next=" + std::to_string(i) + " total=" + std::to_string(c.used);
}

static bool is_base64(const std::string &s, size_t max) {
  if (s.empty() || s.size() > max) return false;
  return std::all_of(s.begin(), s.end(), [](unsigned char c) {
    return std::isalnum(c) || c == '+' || c == '/' || c == '=';
  });
}

std::string Protocol::handle(const std::string &line, uint32_t now) {
  if (line.size() > 200) return "ERR too_long";
  std::istringstream in(line);
  std::string cmd, a, b, extra;
  in >> cmd >> a >> b >> extra;
  if (!extra.empty()) return "ERR syntax";

  if (cmd == "PING") return "OK birdsync 1";
  if (cmd == "STATUS") return status(now);
  if (cmd == "GET") return "OK " + ctl_.cfg.dump();
  if (cmd == "SET") {
    if (!ctl_.cfg.set(a, b)) return "ERR invalid";
    config_dirty = true;
    return "OK";
  }
  if (cmd == "CAMERA") {
    if (a == "OFF") { ctl_.camera_off(); return "OK"; }
    int minutes = 0;
    if (a != "ON" || (!b.empty() && !to_int(b, 1, 1440, minutes))) return "ERR syntax";
    CameraResult r = ctl_.camera_on(now, minutes);
    if (r == CameraResult::BatteryTooLow) return "ERR battery_low";
    if (r != CameraResult::Ok) return "ERR invalid";
    return "OK left_s=" + std::to_string(ctl_.session_end() - now);
  }
  if (cmd == "LOG") {
    int since = 0;
    if (!a.empty() && !to_int(a, 0, 9999999, since)) return "ERR syntax";
    std::string out;
    uint32_t last = since;
    for (const auto &s : store_.since(since, 40)) {
      out += s.line() + "\n";
      last = s.seq;
    }
    return out + "OK next=" + std::to_string(last);
  }
  if (cmd == "TIME") {
    int dummy;
    char *end = nullptr;
    unsigned long t = std::strtoul(a.c_str(), &end, 10);
    (void)dummy;
    if (a.empty() || *end || t < 1700000000UL) return "ERR invalid";
    new_time = static_cast<uint32_t>(t);
    return "OK";
  }
  if (cmd == "WIFI") {
    if (!is_base64(a, 48) || !is_base64(b, 88)) return "ERR invalid";
    wifi_ssid_ = a;
    wifi_pass_ = b;
    return "OK";
  }
  if (cmd == "WIFI?") {
    if (wifi_ssid_.empty()) return "ERR none";
    std::string r = "OK ssid=" + wifi_ssid_ + " pass=" + wifi_pass_;
    wifi_ssid_.clear();
    wifi_pass_.clear();
    return r;
  }
  if (cmd == "ACTIVITY") return activity();
  if (cmd == "POWER") return power();
  if (cmd == "TRACE") {  // TRACE LIVE|LAST [from]
    int from = 0;
    if ((a != "LIVE" && a != "LAST") || (!b.empty() && !to_int(b, 0, PowerCurve::BINS, from)))
      return "ERR syntax";
    return curve(a == "LAST", from);
  }
  if (cmd == "MARK") {  // sent by the Pi when what it does changes
    if (!b.empty() || !trace_.mark(a)) return "ERR invalid";
    return "OK";
  }
  if (cmd == "PROFILE") return profile();
  if (cmd == "ALERTS") return alerts();
  if (cmd == "VOTE") {  // sent by the Pi after looking at a picture
    int species = -2, confidence = 0;
    if (!parse_species(a, species) || species < 0 || !to_int(b, 1, 100, confidence))
      return "ERR invalid";
    smart_.vote(species, confidence);
    return "OK";
  }
  if (cmd == "SPECIES") {
    if (a != "RESET" || !b.empty()) return "ERR syntax";
    smart_.forget_resident();
    return "OK";
  }
  if (cmd == "TARE") { tare_requested = true; smart_.reset_scale(); return "OK"; }
  if (cmd == "BYE") { ctl_.camera_off(); pi_.goodbye(now); return "OK"; }
  return "ERR unknown";
}

}  // namespace bs
