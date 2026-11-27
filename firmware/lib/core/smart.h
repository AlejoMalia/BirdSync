// Smart behaviour: bird activity from the weighing nest, environmental alerts and
// self-regulation by species and breeding phase. Plain C++17, like core.h.
#pragma once
#include <cstdint>
#include <string>

#include "core.h"
#include "species_table.h"

namespace bs {

enum class Phase { Unknown = 0, Empty, Roosting, Prospecting, Incubation, Nestlings, Fledged };

enum class Alert {
  NestHot = 0,   // nest above the heat limit
  NestCold,      // cold nest while there are chicks
  TempRise,      // nest warming fast: direct sun
  Damp,          // humidity high for an hour: leak or condensation
  Storm,         // air pressure falling fast
  Frost,
  Heatwave,
  Unusual,       // nest differs from what is usual at this hour
  Sensor,        // a sensor stopped answering or reads nonsense
  NoVisits,      // eggs or chicks, and no parent for hours in daylight
  HeavyVisitor,  // far heavier than any small bird: possible intruder
  Count
};

const char *name(Phase);
const char *name(Alert);
const char *species_code(int species);  // "auto", "generic"/"unknown" or a code
bool parse_species(const std::string &text, int &species);

struct Environment {
  float nest_c = 0, nest_rh = 0, out_c = 0, out_rh = 0, hpa = 0;
  bool nest_ok = true, out_ok = true;  // false when the sensor did not answer
};

struct AlertEvent {
  uint8_t code = 0;
  uint32_t start = 0, end = 0;  // end 0: still active
  float value = 0;
};

struct Estimate {
  int best = -1;  // most likely species, -1 when there is nothing to go on
  int confidence = 0;
  bool decided = false;
  int weights = 0;
  float median_g = 0;
  float votes = 0;
  int resident() const { return decided ? best : -1; }
};

class Smart {
 public:
  static constexpr int WEIGHTS = 32;
  static constexpr int LOG_SIZE = 12;
  static constexpr int SLOTS = 12;               // room for species votes
  static constexpr float SURE = 70;              // confidence needed to decide
  static constexpr uint32_t STUCK_S = 20 * 3600;  // a load this long is not a bird

  // Plain data: survives deep sleep and power cuts as raw bytes.
  struct State {
    // activity
    bool has_base = false, present = false;
    float base = 0, visit_sum = 0, last_bird_g = 0, interval_bird_g = 0;
    int visit_n = 0, low_count = 0;
    uint32_t last_weigh = 0, arrived = 0, last_visit = 0;
    int interval_visits = 0;
    uint32_t interval_present_s = 0;
    // the running local day
    uint32_t day = 0, day_present_s = 0;
    int day_visits = 0, day_entries = 0;
    int day_n = 0, day_p = 0, night_n = 0, night_p = 0;
    // resident
    float weights[WEIGHTS] = {};
    int weight_count = 0;
    float votes[SLOTS] = {};
    int phase = 0;
    uint32_t phase_day = 0;
    int sit_streak = 0, busy_streak = 0, gone_streak = 0;
    // environment
    float temps[8] = {}, pressures[8] = {};
    uint32_t temp_t[8] = {}, pressure_t[8] = {};
    int temp_pos = 0, pressure_pos = 0;
    uint32_t damp_since = 0, heavy_at = 0, quiet_since = 0;
    int bad_reads = 0;
    float usual_mean[24] = {}, usual_var[24] = {};
    uint16_t usual_n[24] = {};
    uint32_t active = 0;
    AlertEvent log[LOG_SIZE] = {};
    int log_count = 0;
  };

  // One reading of the scale, in grams.
  void weigh(uint32_t now, float grams, const Config &cfg);
  // Birds that went in according to the optional beam counter.
  void passages(uint32_t now, int entries, const Config &cfg);
  // One set of sensor readings; raises and clears alerts.
  void sense(uint32_t now, const Environment &env, const Config &cfg);
  // A picture-based guess from the Raspberry Pi.
  void vote(int species, int confidence);

  Estimate estimate(const Config &cfg) const;
  Advice advice(const Config &cfg) const;
  Phase phase() const { return static_cast<Phase>(s_.phase); }
  bool present() const { return s_.present; }
  bool alert(Alert a) const { return s_.active & (1u << static_cast<int>(a)); }
  uint32_t alerts() const { return s_.active; }
  std::string active_list() const;  // "nest_hot,damp" or "none"

  // Moves the activity counters of the last interval into a sample.
  void fill(Sample &sample);
  void reset_scale();       // after setting the scale to zero
  void forget_resident();   // new occupant: start learning again

  const State &state() const { return s_; }
  void restore(const State &s) { s_ = s; }

 private:
  State s_;

  void roll_day(uint32_t now, const Config &cfg);
  void close_day(uint32_t day, const Config &cfg);
  void enter(Phase p, uint32_t day);
  void finish_visit(uint32_t now);
  void set_alert(Alert a, bool on, uint32_t now, float value);
};

bool in_season(int species, uint32_t local_time, bool south);

}  // namespace bs
