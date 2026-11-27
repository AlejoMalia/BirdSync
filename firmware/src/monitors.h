// Minimal register drivers for the INA228 (batteries) and INA219 (solar).
// Formulas from the Texas Instruments datasheets.
#pragma once
#include <Wire.h>

namespace mon {

constexpr float SHUNT_OHM = 0.015f;   // check the resistor on your breakout
constexpr float MAX_AMPS = 3.2f;
constexpr double CURRENT_LSB = MAX_AMPS / 524288.0;  // 2^19

inline bool write16(uint8_t addr, uint8_t reg, uint16_t v) {
  Wire.beginTransmission(addr);
  Wire.write(reg);
  Wire.write(v >> 8);
  Wire.write(v & 0xFF);
  return Wire.endTransmission() == 0;
}

inline bool readN(uint8_t addr, uint8_t reg, uint8_t n, uint64_t &out) {
  Wire.beginTransmission(addr);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(addr, n) != n) return false;
  out = 0;
  while (n--) out = (out << 8) | Wire.read();
  return true;
}

inline int64_t signExtend(uint64_t v, int bits) {
  uint64_t m = 1ULL << (bits - 1);
  return static_cast<int64_t>((v ^ m)) - static_cast<int64_t>(m);
}

// Positive current = charging: wire IN+ to the load/charger node, IN- to the cell.
struct Ina228 {
  uint8_t addr;
  bool begin() {
    // SHUNT_CAL = 13107.2e6 * CURRENT_LSB * Rshunt
    return write16(addr, 0x02, static_cast<uint16_t>(13107.2e6 * CURRENT_LSB * SHUNT_OHM));
  }
  bool volts(float &v) {
    uint64_t raw;
    if (!readN(addr, 0x05, 3, raw)) return false;
    v = (raw >> 4) * 195.3125e-6f;
    return true;
  }
  bool milliamps(float &ma) {
    uint64_t raw;
    if (!readN(addr, 0x07, 3, raw)) return false;
    ma = signExtend(raw >> 4, 20) * CURRENT_LSB * 1000.0;
    return true;
  }
  // Accumulated charge in mAh since power-up (register keeps counting in ESP32 sleep).
  bool charge_mah(double &mah) {
    uint64_t raw;
    if (!readN(addr, 0x0A, 5, raw)) return false;
    mah = signExtend(raw, 40) * CURRENT_LSB / 3.6;
    return true;
  }
};

struct Ina219 {
  uint8_t addr;
  float shunt_ohm = 0.1f;
  float watts() {
    uint64_t bus, shunt;
    if (!readN(addr, 0x02, 2, bus) || !readN(addr, 0x01, 2, shunt)) return 0;
    float v = (bus >> 3) * 0.004f;
    float a = signExtend(shunt, 16) * 10e-6f / shunt_ohm;
    return a > 0 ? v * a : 0;
  }
};

}  // namespace mon
