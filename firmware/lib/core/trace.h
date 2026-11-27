// Battery voltage before and during every Raspberry Pi session. A Wi-Fi burst or
// the boot of the Pi can pull the voltage down far enough to reset the house even
// when the battery looks fine at rest. Plain C++17, like core.h.
#pragma once
#include <cstdint>
#include <string>

namespace bs {

// What the house was doing when a reading was taken.
enum class Activity { Rest = 0, Boot, Idle, Live, Record, Audio, Count };
const char *name(Activity);

enum SessionFlag : uint8_t {
  LOW_VOLTAGE = 1,   // went under the warning voltage
  ESP_RESTART = 2,   // the ESP32 restarted in the middle of the session
  PI_RESTART = 4,    // the Pi reported "ready" twice: it restarted
  BROWNOUT = 8,      // the chip itself blamed the restart on low voltage
};

struct PowerSession {
  uint32_t seq = 0, start = 0, low_ms = 0;
  uint16_t seconds = 0;
  uint16_t rest_mv = 0;  // average just before the Pi was powered
  uint16_t min_mv = 0, end_mv = 0, peak_ma = 0;
  uint16_t by_activity_mv[static_cast<int>(Activity::Count)] = {};  // lowest; 0: not seen
  uint8_t bank = 0, soc = 0, flags = 0, min_activity = 0;
};

struct PowerBin {
  uint16_t min_mv = 0, max_ma = 0;  // lowest voltage and highest draw; 0 mV: empty
  uint8_t activity = 0;
};

// One session drawn with a fixed number of points: when they run out, pairs are
// merged and each point covers twice as long. Minima are never lost.
struct PowerCurve {
  static constexpr int BINS = 240;
  static constexpr uint32_t FIRST_BIN_MS = 250;
  uint32_t seq = 0, bin_ms = FIRST_BIN_MS;
  int used = 0;
  PowerBin bins[BINS] = {};
  void add(uint32_t at_ms, uint16_t mv, uint16_t ma, uint8_t activity);
};

class PowerTrace {
 public:
  static constexpr int LOG_SIZE = 16;

  // Plain data: saved to flash as raw bytes.
  struct State {
    PowerSession log[LOG_SIZE] = {};
    int count = 0;  // sessions finished so far
    uint32_t next_seq = 1;
    bool open = false, ready_seen = false;
    PowerSession current = {};
    uint32_t elapsed_ms = 0, rest_sum = 0, rest_n = 0;
    uint8_t activity = 0;
    PowerCurve live = {}, last = {};
  };

  void arm();                               // a session is about to start
  void rest(uint16_t mv, uint16_t ma, uint32_t ms);  // readings before the Pi gets power
  void begin(uint32_t now, int bank, float soc);
  // One reading during the session; ms is the time since the previous one.
  void sample(uint16_t mv, uint16_t ma, uint32_t ms, uint16_t warn_mv);
  bool mark(const std::string &what);       // "ready", "idle", "live", "record", "audio"
  void end(uint32_t now);
  void recover(bool brownout);              // after a restart: close what was open

  bool open() const { return s_.open; }
  int logged() const { return s_.count < LOG_SIZE ? s_.count : LOG_SIZE; }
  const PowerSession &logged_at(int i) const;  // 0 is the oldest kept
  const State &state() const { return s_; }
  void restore(const State &s) { s_ = s; }

 private:
  State s_;
  void close();
};

}  // namespace bs
