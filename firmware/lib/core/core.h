// BirdSync power and control logic. Plain C++17: the same code runs on the
// ESP32 and inside the simulator on your computer.
#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace bs {

enum class Level { Survival = 0, Saving, Normal, Full };
enum class CameraMode { OnDemand = 0, Scheduled, Fixed };
enum class Reason { None = 0, OnDemand, Schedule, Fixed, Heat, Identify };
enum class CameraResult { Ok, BatteryTooLow, BadRequest };

const char *name(Level);
const char *name(CameraMode);
const char *name(Reason);

struct Window {
  int start_min;  // minutes after local midnight
  int end_min;    // may be smaller than start (crosses midnight)
};

struct Config {
  int sensor_min = 10;
  CameraMode camera_mode = CameraMode::OnDemand;
  int session_min = 5;          // on-demand session length
  std::vector<Window> windows;  // scheduled mode, at most 4
  int fixed_hours_normal = 4;   // daily limit of fixed mode at level Normal
  int full_pct = 70;
  int normal_pct = 40;
  int saving_pct = 20;
  int hysteresis = 5;
  int reserve_target = 90;
  int ble_period_s = 30;
  int ble_window_s = 3;
  bool counter = false;
  bool heat = false;
  int heat_below_c = 5;
  int nest_alert_c = 35;
  int tz_min = 0;  // local time offset from UTC
  // smart behaviour
  bool activity = true;   // read the scale on every wake-up to detect visits
  int bird_min_g = 5;     // weight step that counts as a bird
  int species = -2;       // -2 automatic, -1 generic, otherwise index in SPECIES
  int hole_mm = 32;       // entrance ring fitted
  bool south = false;     // southern hemisphere: seasons shift six months
  bool adapt = true;      // regulate sensors and alerts by species and season
  int id_photos = 0;      // photo sessions a day to identify the resident (0 = off)
  bool power_trace = true;  // record the voltage before and during every Pi session
  int sag_mv = 2900;        // warn when the battery falls under this under load

  // Returns false (and changes nothing) for unknown keys or invalid values.
  bool set(const std::string &key, const std::string &value);
  std::string dump() const;  // "key=value key=value ..."
};

struct Bank {
  float soc = 50;  // percent
  float volts = 3.25f;
  float current_ma = 0;  // positive while charging
  float temp_c = 20;
  bool temp_blocked = false;  // maintained by the controller
};

struct SocEstimator {
  float capacity_mah = 6000;
  float soc = -1;  // unknown until the first update
  // delta_mah: charge counted since the previous update (positive = into the cell)
  float update(float delta_mah, float volts, float current_ma);
};

// What the species and season logic asks of the controller.
struct Advice {
  int sensor_min = 0;   // 0: keep the user's interval
  float hot_c = 0;      // 0: keep the user's heat alert
  bool want_photo = false;
};

struct Inputs {
  Advice advice;
  Bank bank[2];
  float solar_w = 0;
  float nest_c = 20;
  float outdoor_c = 15;
};

struct Outputs {
  bool want_pi = false;
  Reason reason = Reason::None;
  bool load[2] = {true, true};  // ideal diodes enabled
  int charge_bank = 0;          // 0, 1 or -1 for none
  int sensor_interval_s = 600;
  bool counter = false;
  bool nest_hot = false;
};

class Controller {
 public:
  Config cfg;

  Outputs step(uint32_t now, const Inputs &in);
  CameraResult camera_on(uint32_t now, int minutes);  // minutes <= 0: default
  void camera_off();

  Level level() const { return level_; }
  float total_soc() const { return total_; }
  uint32_t session_end() const { return session_end_; }

  // State that must survive deep sleep.
  struct State {
    int level = -1;
    int supply = 0;
    uint32_t session_end = 0;
    uint32_t last_step = 0;
    uint32_t day = 0;
    uint32_t fixed_used_s = 0;
    bool fixed_running = false;
    bool blocked[2] = {false, false};
    uint32_t id_end = 0;
    uint32_t id_last = 0;
    int id_count = 0;
  };
  State save() const;
  void restore(const State &);

 private:
  Level level_ = Level::Normal;
  bool have_level_ = false;
  float total_ = 50;
  int supply_ = 0;
  uint32_t session_end_ = 0;
  uint32_t last_step_ = 0;
  uint32_t day_ = 0;
  uint32_t fixed_used_s_ = 0;
  bool fixed_running_ = false;
  bool blocked_[2] = {false, false};
  uint32_t id_end_ = 0;
  uint32_t id_last_ = 0;
  int id_count_ = 0;

  void update_level(float total);
  int max_session_min() const;
};

// Sequences the Raspberry Pi power: boot, ask to shut down, cut power.
class PiPower {
 public:
  static constexpr uint32_t STOP_TIMEOUT_S = 60;
  static constexpr uint32_t GRACE_S = 5;  // after the halted signal

  void step(uint32_t now, bool want, bool halted_signal);
  bool powered() const { return state_ != Off; }
  bool shutdown_requested() const { return state_ == Stopping; }
  void goodbye(uint32_t now);  // the Pi says it is halting

 private:
  enum S { Off, On, Stopping } state_ = Off;
  uint32_t since_ = 0;
  uint32_t halted_at_ = 0;
};

// Two beams across the entrance tunnel give the direction of each passage.
class BeamCounter {
 public:
  int entries = 0;
  int exits = 0;
  void update(bool outer_blocked, bool inner_blocked);

 private:
  int first_ = 0;  // 0 none, 1 outer, 2 inner
  int last_ = 0;   // beam that was blocked alone most recently
  bool both_ = false;
};

struct Sample {
  uint32_t seq = 0;
  uint32_t t = 0;
  float nest_c = 0, nest_rh = 0, out_c = 0, out_rh = 0, hpa = 0, lux = 0;
  float weight_g = 0, soc_a = 0, soc_b = 0, solar_w = 0;
  int32_t entries = 0, exits = 0;
  int32_t visits = 0, present_s = 0;  // seen by the scale since the previous sample
  float bird_g = 0;                   // weight of the last visitor in that time
  uint32_t alerts = 0;                // bit per Alert
  std::string line() const;  // "D seq=.. t=.. ..."
};

struct SampleStore {
  virtual ~SampleStore() = default;
  virtual void add(Sample &) = 0;  // assigns seq
  virtual std::vector<Sample> since(uint32_t seq, size_t max) = 0;
};

class RamStore : public SampleStore {
 public:
  explicit RamStore(size_t capacity = 4096) : cap_(capacity) {}
  void add(Sample &) override;
  std::vector<Sample> since(uint32_t seq, size_t max) override;

 private:
  size_t cap_;
  uint32_t next_ = 1;
  std::vector<Sample> data_;
};

class Smart;       // smart.h
class PowerTrace;  // trace.h

// Text protocol shared by Bluetooth, the Pi serial link and the simulator.
// Each request is one line. A reply is any number of "D ..." lines followed by
// exactly one "OK ..." or "ERR ..." line.
class Protocol {
 public:
  Protocol(Controller &c, PiPower &p, SampleStore &s, Smart &m, PowerTrace &t)
      : ctl_(c), pi_(p), store_(s), smart_(m), trace_(t) {}

  std::string handle(const std::string &line, uint32_t now);

  // Latest values, filled in by the platform after every step.
  Inputs inputs;
  Outputs outputs;
  Sample latest;

  // Requests for the platform to act on.
  bool config_dirty = false;
  bool tare_requested = false;
  uint32_t new_time = 0;

 private:
  Controller &ctl_;
  PiPower &pi_;
  SampleStore &store_;
  Smart &smart_;
  PowerTrace &trace_;
  std::string wifi_ssid_, wifi_pass_;  // base64, kept only until the Pi reads them
  std::string status(uint32_t now) const;
  std::string activity() const;
  std::string profile() const;
  std::string alerts() const;
  std::string power() const;
  std::string curve(bool last, int from) const;
};

}  // namespace bs
