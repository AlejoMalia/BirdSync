// Generated from hardware/species.py. Do not edit by hand.
#pragma once

namespace bs {

struct Species {
  const char *code;
  float mean_g, sd_g;
  int hole_mm, first_month, last_month;
  int incubation_min, incubation_max;
  int hot_c, cold_c;
};

constexpr Species SPECIES[] = {
    {"blue_tit", 10.9f, 1.0f, 28, 3, 7, 12, 16, 34, 8},
    {"coal_tit", 9.1f, 1.0f, 28, 3, 7, 14, 16, 34, 8},
    {"crested_tit", 11.5f, 1.0f, 28, 3, 7, 13, 18, 34, 8},
    {"great_tit", 18.6f, 1.4f, 28, 3, 7, 12, 15, 34, 8},
    {"pied_flycatcher", 12.5f, 1.4f, 28, 4, 7, 12, 15, 34, 9},
    {"tree_sparrow", 21.5f, 1.8f, 28, 4, 8, 11, 14, 35, 9},
    {"nuthatch", 22.1f, 1.4f, 32, 3, 7, 14, 18, 34, 8},
    {"house_sparrow", 28.0f, 2.8f, 32, 3, 8, 11, 14, 36, 9},
};
constexpr int SPECIES_COUNT = 8;

}  // namespace bs
