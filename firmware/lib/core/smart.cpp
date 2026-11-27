#include "smart.h"

#include <algorithm>
#include <cmath>

namespace bs {

const char *name(Phase p) {
  static const char *n[] = {"unknown",     "empty",     "roosting", "prospecting",
                            "incubation",  "nestlings", "fledged"};
  return n[static_cast<int>(p)];
}

const char *name(Alert a) {
  static const char *n[] = {"nest_hot", "nest_cold", "temp_rise", "damp",      "storm",
                            "frost",    "heatwave",  "unusual",   "sensor",    "no_visits",
                            "heavy_visitor"};
  return n[static_cast<int>(a)];
}

const char *species_code(int s) {
  if (s == -2) return "auto";
  if (s < 0 || s >= SPECIES_COUNT) return "generic";
  return SPECIES[s].code;
}

bool parse_species(const std::string &text, int &species) {
  if (text == "auto") { species = -2; return true; }
  if (text == "generic") { species = -1; return true; }
  for (int i = 0; i < SPECIES_COUNT; i++)
    if (text == SPECIES[i].code) { species = i; return true; }
  return false;
}

static uint32_t local_time(uint32_t now, const Config &cfg) {
  return now + static_cast<int32_t>(cfg.tz_min) * 60;
}

// Month (1-12) of a Unix time (civil calendar from a day number).
static int month_of(uint32_t t) {
  uint32_t z = t / 86400 + 719468;
  uint32_t doe = z % 146097;
  uint32_t yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
  uint32_t doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
  uint32_t mp = (5 * doy + 2) / 153;
  return static_cast<int>(mp < 10 ? mp + 3 : mp - 9);
}

bool in_season(int species, uint32_t local, bool south) {
  int m = month_of(local);
  if (south) m = (m + 5) % 12 + 1;
  if (species < 0 || species >= SPECIES_COUNT) return m >= 3 && m <= 8;
  return m >= SPECIES[species].first_month && m <= SPECIES[species].last_month;
}

// ------------------------------------------------------------------- activity
void Smart::weigh(uint32_t now, float grams, const Config &cfg) {
  roll_day(now, cfg);
  if (!cfg.activity || !std::isfinite(grams)) return;
  if (!s_.has_base) {
    s_.has_base = true;
    s_.base = grams;
    s_.last_weigh = now;
    return;
  }
  uint32_t dt = now > s_.last_weigh ? std::min<uint32_t>(now - s_.last_weigh, 120) : 0;
  s_.last_weigh = now;
  float step = static_cast<float>(cfg.bird_min_g);
  float d = grams - s_.base;
  set_alert(Alert::HeavyVisitor, d >= 60 || (s_.heavy_at && now - s_.heavy_at < 3600), now, d);
  if (d >= 60) s_.heavy_at = now;

  if (!s_.present) {
    if (d >= step) {  // somebody arrived: the empty-nest weight stays frozen
      s_.present = true;
      s_.arrived = now;
      s_.visit_sum = d;
      s_.visit_n = 1;
      s_.low_count = 0;
      s_.day_visits++;
      s_.interval_visits++;
    } else if (d <= -step) {  // material removed, or the first reading had a bird
      if (++s_.low_count >= 3) {
        s_.base = grams;
        s_.low_count = 0;
      }
    } else {  // slow drift: nest material, droppings, growing chicks, temperature
      s_.base += 0.1f * d;
      s_.low_count = 0;
    }
  } else if (d < 0.6f * step) {
    finish_visit(now);
  } else {
    s_.visit_sum += d;
    s_.visit_n++;
    s_.interval_present_s += dt;
    s_.day_present_s += dt;
    if (now - s_.arrived > STUCK_S) {  // something was left on the tray
      s_.base = grams;
      s_.present = false;
    }
  }

  int hour = static_cast<int>(local_time(now, cfg) % 86400) / 3600;
  if (hour >= 7 && hour < 20) {
    s_.day_n++;
    s_.day_p += s_.present;
  } else if (hour >= 22 || hour < 5) {
    s_.night_n++;
    s_.night_p += s_.present;
  }
}

void Smart::finish_visit(uint32_t now) {
  s_.present = false;
  float w = s_.visit_n ? s_.visit_sum / s_.visit_n : 0;
  s_.last_bird_g = s_.interval_bird_g = w;
  s_.last_visit = now;
  if (w >= 5 && w <= 45) s_.weights[s_.weight_count++ % WEIGHTS] = w;
}

void Smart::passages(uint32_t now, int entries, const Config &cfg) {
  roll_day(now, cfg);
  if (entries <= 0) return;
  s_.day_entries += entries;
  s_.last_visit = now;
}

void Smart::fill(Sample &x) {
  x.visits = s_.interval_visits;
  x.present_s = static_cast<int32_t>(s_.interval_present_s);
  x.bird_g = s_.present && s_.visit_n ? s_.visit_sum / s_.visit_n : s_.interval_bird_g;
  x.alerts = s_.active;
  s_.interval_visits = 0;
  s_.interval_present_s = 0;
  s_.interval_bird_g = 0;
}

void Smart::reset_scale() {
  s_.has_base = false;
  s_.present = false;
  s_.low_count = 0;
}

// ------------------------------------------------------------------- resident
void Smart::vote(int species, int confidence) {
  if (species < 0 || species >= SPECIES_COUNT || confidence <= 0) return;
  s_.votes[species] += std::min(confidence, 100) / 100.0f;
  float total = 0;
  for (float v : s_.votes) total += v;
  if (total > 20)  // recent pictures weigh more than old ones
    for (float &v : s_.votes) v *= 20 / total;
}

void Smart::forget_resident() {
  s_.weight_count = 0;
  for (float &v : s_.votes) v = 0;
  s_.phase = 0;
  s_.sit_streak = s_.busy_streak = s_.gone_streak = 0;
}

Estimate Smart::estimate(const Config &cfg) const {
  Estimate e;
  int n = std::min(s_.weight_count, WEIGHTS);
  e.weights = n;
  if (n) {
    float sorted[WEIGHTS];
    std::copy(s_.weights, s_.weights + n, sorted);
    std::sort(sorted, sorted + n);
    e.median_g = n % 2 ? sorted[n / 2] : (sorted[n / 2 - 1] + sorted[n / 2]) / 2;
  }
  for (float v : s_.votes) e.votes += v;
  if (cfg.species >= 0) {  // chosen by the user
    e.best = cfg.species;
    e.confidence = 100;
    e.decided = true;
    return e;
  }
  bool weighed = n >= 8, seen = e.votes >= 3;
  if (cfg.species == -1 || (!weighed && !seen)) return e;
  double total = 0, best = 0;
  for (int i = 0; i < SPECIES_COUNT; i++) {
    const Species &sp = SPECIES[i];
    if (sp.hole_mm > cfg.hole_mm) continue;  // cannot get in
    double score = 1;
    if (weighed) {
      double sd = std::sqrt(sp.sd_g * sp.sd_g + 0.36);  // plus scale noise
      double z = (e.median_g - sp.mean_g) / sd;
      if (std::fabs(z) > 3) continue;
      score = std::exp(-0.5 * z * z) / sd;
    }
    if (e.votes >= 2) score *= s_.votes[i] + 0.15;
    total += score;
    if (score > best) {
      best = score;
      e.best = i;
    }
  }
  if (total > 0) e.confidence = static_cast<int>(100 * best / total + 0.5);
  e.decided = e.best >= 0 && e.confidence >= SURE;
  return e;
}

// --------------------------------------------------------------------- phases
void Smart::roll_day(uint32_t now, const Config &cfg) {
  uint32_t today = local_time(now, cfg) / 86400;
  if (today == s_.day) return;
  if (s_.day && today > s_.day) close_day(s_.day, cfg);
  s_.day = today;
  s_.day_visits = s_.day_entries = 0;
  s_.day_present_s = 0;
  s_.day_n = s_.day_p = s_.night_n = s_.night_p = 0;
}

void Smart::enter(Phase p, uint32_t day) {
  if (phase() == p) return;
  s_.phase = static_cast<int>(p);
  s_.phase_day = day;
}

// Judges a finished day: how long somebody sat, and how often anybody came.
void Smart::close_day(uint32_t day, const Config &cfg) {
  if (s_.day_n < 200 || s_.night_n < 100) return;  // not enough of the day seen
  float days = static_cast<float>(s_.day_p) / s_.day_n;
  float nights = static_cast<float>(s_.night_p) / s_.night_n;
  int visits = std::max(s_.day_visits, s_.day_entries);
  bool sitting = nights >= 0.7f && days >= 0.4f;
  bool busy = visits >= 30 && days < 0.45f;
  bool gone = visits <= 2 && nights < 0.2f;
  s_.sit_streak = sitting ? s_.sit_streak + 1 : 0;
  s_.busy_streak = busy ? s_.busy_streak + 1 : 0;
  s_.gone_streak = gone ? s_.gone_streak + 1 : 0;

  int species = estimate(cfg).resident();
  bool season = in_season(species, day * 86400, cfg.south);
  int incubation = species >= 0 ? SPECIES[species].incubation_min : 11;
  int in_phase = static_cast<int>(day - s_.phase_day);

  switch (phase()) {
    case Phase::Incubation:
      if (s_.busy_streak >= 2 && in_phase >= incubation - 4) enter(Phase::Nestlings, day);
      else if (s_.gone_streak >= 2) enter(Phase::Empty, day);
      break;
    case Phase::Nestlings:
      if (s_.gone_streak >= 2) enter(Phase::Fledged, day);
      break;
    case Phase::Fledged:
      if (in_phase >= 5) enter(Phase::Empty, day);
      break;
    default:
      if (season && s_.sit_streak >= 2) enter(Phase::Incubation, day);
      else if (season && s_.busy_streak >= 3) enter(Phase::Nestlings, day);  // joined late
      else if (nights >= 0.5f && (!season || (!sitting && days < 0.3f))) enter(Phase::Roosting, day);
      else if (season && visits >= 3) enter(Phase::Prospecting, day);
      else if (gone && (s_.gone_streak >= 3 || phase() == Phase::Unknown))
        enter(Phase::Empty, day);
      break;
  }
}

Advice Smart::advice(const Config &cfg) const {
  Advice a;
  Estimate e = estimate(cfg);
  a.want_photo = cfg.id_photos > 0 && cfg.species == -2 && !e.decided && s_.present;
  if (!cfg.adapt) return a;
  Phase p = phase();
  bool breeding = p == Phase::Incubation || p == Phase::Nestlings;
  if (p == Phase::Empty) a.sensor_min = std::max(cfg.sensor_min, 30);
  if (p == Phase::Roosting) a.sensor_min = std::max(cfg.sensor_min, 20);
  if (breeding) {
    a.sensor_min = std::min(cfg.sensor_min, 5);
    float limit = e.resident() >= 0 ? SPECIES[e.resident()].hot_c : 34;
    a.hot_c = std::min(limit, static_cast<float>(cfg.nest_alert_c));
  }
  return a;
}

// ---------------------------------------------------------------- environment
void Smart::set_alert(Alert a, bool on, uint32_t now, float value) {
  uint32_t bit = 1u << static_cast<int>(a);
  if (on == static_cast<bool>(s_.active & bit)) return;
  if (on) {
    s_.active |= bit;
    AlertEvent &e = s_.log[s_.log_count++ % LOG_SIZE];
    e.code = static_cast<uint8_t>(a);
    e.start = now;
    e.end = 0;
    e.value = value;
  } else {
    s_.active &= ~bit;
    for (AlertEvent &e : s_.log)
      if (e.start && !e.end && e.code == static_cast<uint8_t>(a)) e.end = now;
  }
}

std::string Smart::active_list() const {
  std::string out;
  for (int i = 0; i < static_cast<int>(Alert::Count); i++)
    if (s_.active & (1u << i)) out += (out.empty() ? "" : ",") + std::string(name(static_cast<Alert>(i)));
  return out.empty() ? "none" : out;
}

void Smart::sense(uint32_t now, const Environment &v, const Config &cfg) {
  roll_day(now, cfg);
  // raise at one limit, clear at another, so alerts do not flicker
  auto limit = [&](Alert a, float value, float raise, float clear, bool above) {
    bool on = alert(a) ? (above ? value > clear : value < clear)
                       : (above ? value >= raise : value <= raise);
    set_alert(a, on, now, value);
  };
  bool nest = v.nest_ok && v.nest_c > -35 && v.nest_c < 65 && v.nest_rh >= 0 && v.nest_rh <= 100;
  bool out = v.out_ok && v.out_c > -35 && v.out_c < 60 && v.hpa > 700 && v.hpa < 1100;
  s_.bad_reads = nest && out ? 0 : s_.bad_reads + 1;
  if (s_.bad_reads >= 2) set_alert(Alert::Sensor, true, now, static_cast<float>(s_.bad_reads));
  if (!s_.bad_reads) set_alert(Alert::Sensor, false, now, 0);

  Advice a = advice(cfg);
  Estimate e = estimate(cfg);
  Phase p = phase();
  bool breeding = p == Phase::Incubation || p == Phase::Nestlings;

  if (nest) {
    float hot = a.hot_c > 0 ? a.hot_c : static_cast<float>(cfg.nest_alert_c);
    limit(Alert::NestHot, v.nest_c, hot, hot - 1, true);
    float cold = e.resident() >= 0 ? SPECIES[e.resident()].cold_c : 8;
    if (p == Phase::Nestlings) limit(Alert::NestCold, v.nest_c, cold, cold + 1, false);
    else set_alert(Alert::NestCold, false, now, v.nest_c);

    // rise against the coolest reading of the last 45 minutes
    float lowest = v.nest_c;
    for (int i = 0; i < 8; i++)
      if (s_.temp_t[i] && now - s_.temp_t[i] <= 2700) lowest = std::min(lowest, s_.temps[i]);
    float rise = v.nest_c - lowest;
    bool sunny = !out || v.nest_c - v.out_c >= 5;
    set_alert(Alert::TempRise, alert(Alert::TempRise) ? rise > 3 : (rise >= 6 && sunny), now, rise);
    s_.temps[s_.temp_pos % 8] = v.nest_c;
    s_.temp_t[s_.temp_pos++ % 8] = now;

    if (v.nest_rh >= 88) {
      if (!s_.damp_since) s_.damp_since = now;
      if (now - s_.damp_since >= 3600) set_alert(Alert::Damp, true, now, v.nest_rh);
    } else if (v.nest_rh < 82) {
      s_.damp_since = 0;
      set_alert(Alert::Damp, false, now, v.nest_rh);
    }
  }

  if (out) {
    limit(Alert::Frost, v.out_c, -3, -1, false);
    limit(Alert::Heatwave, v.out_c, 35, 33, true);
    // pressure fall over about three hours, one stored point every half hour
    float drop = 0;
    for (int i = 0; i < 8; i++) {
      uint32_t age = now - s_.pressure_t[i];
      if (s_.pressure_t[i] && age >= 3600 && age <= 12600)
        drop = std::max(drop, s_.pressures[i] - v.hpa);
    }
    limit(Alert::Storm, drop, 3, 1.5f, true);
    uint32_t last = s_.pressure_pos ? s_.pressure_t[(s_.pressure_pos - 1) % 8] : 0;
    if (!last || now - last >= 1700) {
      s_.pressures[s_.pressure_pos % 8] = v.hpa;
      s_.pressure_t[s_.pressure_pos++ % 8] = now;
    }
  }

  int hour = static_cast<int>(local_time(now, cfg) % 86400) / 3600;
  if (nest && out) {  // learn how the nest usually differs from outdoors, hour by hour
    float delta = v.nest_c - v.out_c;
    uint16_t n = s_.usual_n[hour];
    float diff = delta - s_.usual_mean[hour];
    float spread = std::sqrt(s_.usual_var[hour]);
    float threshold = std::max(5.0f, 4 * spread);
    bool odd = n >= 30 && std::fabs(diff) > (alert(Alert::Unusual) ? threshold / 2 : threshold);
    set_alert(Alert::Unusual, odd, now, diff);
    float alpha = odd ? 0.005f : std::max(0.02f, 1.0f / (n + 1));
    s_.usual_mean[hour] += alpha * diff;
    s_.usual_var[hour] = (1 - alpha) * (s_.usual_var[hour] + alpha * diff * diff);
    if (n < 60000) s_.usual_n[hour] = n + 1;
  }

  // parents missing: counted only in daylight and only while the scale works
  bool daytime = hour >= 7 && hour < 20;
  if (!breeding || !daytime || !cfg.activity || s_.present) {
    s_.quiet_since = 0;
    set_alert(Alert::NoVisits, false, now, 0);
  } else {
    if (!s_.quiet_since) s_.quiet_since = now;
    uint32_t since = std::max(s_.quiet_since, s_.last_visit);
    float hours = now > since ? (now - since) / 3600.0f : 0;
    set_alert(Alert::NoVisits, hours >= 4, now, hours);
  }
}

}  // namespace bs
