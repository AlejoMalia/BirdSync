# Power circuit

[Español](power_circuit.es.md) · Diagram: [wiring_power_en.svg](wiring_power_en.svg)

**Status: design, not yet built.** Test it on the bench, in the order below,
before it goes anywhere near the house.

## Principle: the two banks never touch

| Path | How it is kept apart |
|---|---|
| Charging | Each cell has its own charger, wired permanently. Only the **solar input** is switched between chargers, never a battery terminal. |
| Load | Each cell feeds the bus through its own ideal diode with reverse blocking, so a fuller bank cannot push current into the other. |
| Default state | With the ESP32 in reset, both load paths are **on** (no blackout while either bank has charge) and solar goes to charger A. |

## Per bank

`cell + protection board → 3 A fuse → INA228 shunt → node → charger BAT and ideal diode input`

The shunt sits next to the cell so it counts both charge and discharge.

## Switch control

- **LM66100 CE pin.** It is compared with the input voltage, not with a logic
  threshold: a 3.3 V signal does not reliably disable a 3.4 V input. Pull CE up
  to that bank voltage through the N-MOSFET stage described in the TI datasheet,
  and check on the bench that `PIN_LOAD_x_OFF = high` really disconnects.
- **Solar switches.** P-MOSFET high side, driven by N-MOSFETs. Resistors must give:
  A = on and B = off while the ESP32 pins float.
- The firmware holds the pin levels during deep sleep (`gpio_hold_en`).

## Cold and heat

- LiFePO4 must not be charged below 0 °C. Two independent barriers: the 10 kΩ NTC
  on each charger (check the TH jumper and thresholds in the charger guide) and
  the firmware, which removes solar below 1 °C and restores it above 4 °C.
- The firmware also stops charging above 45 °C.

## Current limits to check

- The LM66100 is rated 1.5 A. Estimated Pi peaks from a 3.0 V bank are close to
  1 A. Measure them; if they exceed 1.2 A use a larger ideal diode or power mux.
- Confirm the 5 V converter starts the Pi at 3.0 V input.

## Bench test order

1. Chargers alone: jumper set to 3.65 V, measure it with no cell attached.
2. One bank, fused, with a dummy load.
3. Both banks at different voltages: current between banks must read ≈ 0 mA.
4. Switch loads 100 times while logging the bus: no reset of the ESP32.
5. Cool a probe below 0 °C: charge current must fall to zero.
6. Pi boot and clean shutdown at 3.0 V, 3.2 V and 3.4 V.
