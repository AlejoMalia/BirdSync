#include "trace.h"

#include <algorithm>

namespace bs {

const char *name(Activity a) {
  static const char *n[] = {"rest", "boot", "idle", "live", "record", "audio"};
  return n[static_cast<int>(a)];
}

void PowerCurve::add(uint32_t at_ms, uint16_t mv, uint16_t ma, uint8_t activity) {
  while (at_ms / bin_ms >= BINS) {  // full: merge pairs
    for (int i = 0; i < BINS / 2; i++) {
      PowerBin a = bins[2 * i], b = bins[2 * i + 1];
      if (!a.min_mv || (b.min_mv && b.min_mv < a.min_mv)) {
        a.min_mv = b.min_mv;
        a.activity = b.activity;
      }
      a.max_ma = std::max(a.max_ma, b.max_ma);
      bins[i] = a;
    }
    for (int i = BINS / 2; i < BINS; i++) bins[i] = PowerBin{};
    bin_ms *= 2;
    used = (used + 1) / 2;
  }
  int i = static_cast<int>(at_ms / bin_ms);
  PowerBin &x = bins[i];
  if (!x.min_mv || mv < x.min_mv) {
    x.min_mv = mv;
    x.activity = activity;  // the activity that caused the lowest point
  }
  x.max_ma = std::max(x.max_ma, ma);
  used = std::max(used, i + 1);
}

void PowerTrace::arm() {
  if (s_.open) close();
  s_.current = PowerSession{};
  s_.live = PowerCurve{};
  s_.elapsed_ms = s_.rest_sum = s_.rest_n = 0;
  s_.activity = static_cast<uint8_t>(Activity::Rest);
  s_.ready_seen = false;
}

void PowerTrace::rest(uint16_t mv, uint16_t ma, uint32_t ms) {
  if (s_.open || !mv) return;
  s_.rest_sum += mv;
  s_.rest_n++;
  s_.live.add(s_.elapsed_ms, mv, ma, s_.activity);
  s_.elapsed_ms += ms;
}

void PowerTrace::begin(uint32_t now, int bank, float soc) {
  PowerSession &c = s_.current;
  c.seq = s_.live.seq = s_.next_seq++;
  c.start = now;
  c.bank = static_cast<uint8_t>(bank);
  c.soc = static_cast<uint8_t>(std::max(0.0f, std::min(100.0f, soc)) + 0.5f);
  c.rest_mv = s_.rest_n ? static_cast<uint16_t>(s_.rest_sum / s_.rest_n) : 0;
  s_.activity = static_cast<uint8_t>(Activity::Boot);
  s_.open = true;
}

void PowerTrace::sample(uint16_t mv, uint16_t ma, uint32_t ms, uint16_t warn_mv) {
  if (!s_.open || !mv) return;  // 0 mV: the monitor did not answer
  PowerSession &c = s_.current;
  if (!c.min_mv || mv < c.min_mv) {
    c.min_mv = mv;
    c.min_activity = s_.activity;
  }
  uint16_t &low = c.by_activity_mv[s_.activity];
  if (!low || mv < low) low = mv;
  c.peak_ma = std::max(c.peak_ma, ma);
  c.end_mv = mv;
  if (mv < warn_mv) {
    c.low_ms += ms;
    c.flags |= LOW_VOLTAGE;
  }
  s_.live.add(s_.elapsed_ms, mv, ma, s_.activity);
  s_.elapsed_ms += ms;
  c.seconds = static_cast<uint16_t>(std::min<uint32_t>(s_.elapsed_ms / 1000, 65535));
}

bool PowerTrace::mark(const std::string &what) {
  if (what == "ready") {
    if (s_.open && s_.ready_seen) s_.current.flags |= PI_RESTART;
    s_.ready_seen = true;
    s_.activity = static_cast<uint8_t>(Activity::Idle);
    return true;
  }
  for (int i = static_cast<int>(Activity::Idle); i < static_cast<int>(Activity::Count); i++)
    if (what == name(static_cast<Activity>(i))) {
      s_.activity = static_cast<uint8_t>(i);
      return true;
    }
  return false;
}

void PowerTrace::close() {
  s_.log[s_.count++ % LOG_SIZE] = s_.current;
  s_.last = s_.live;
  s_.open = false;
}

void PowerTrace::end(uint32_t now) {
  if (!s_.open) return;
  if (now > s_.current.start)
    s_.current.seconds = static_cast<uint16_t>(std::min<uint32_t>(now - s_.current.start, 65535));
  close();
}

void PowerTrace::recover(bool brownout) {
  if (!s_.open) return;
  s_.current.flags |= ESP_RESTART | (brownout ? BROWNOUT : 0);
  close();
}

const PowerSession &PowerTrace::logged_at(int i) const {
  return s_.log[(s_.count - logged() + i) % LOG_SIZE];
}

}  // namespace bs
