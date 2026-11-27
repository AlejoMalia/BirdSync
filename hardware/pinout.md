# Pinout

Generated from hardware/pins.py. Do not edit by hand.

## ESP32 (FireBeetle 2 ESP32-E)

| GPIO | Signal | Use |
|---:|---|---|
| 21 | `PIN_I2C_SDA` | I2C data (sensors, clock, monitors) |
| 22 | `PIN_I2C_SCL` | I2C clock |
| 16 | `PIN_PI_RX` | UART from Pi TXD (1 kΩ in series) |
| 17 | `PIN_PI_TX` | UART to Pi RXD (1 kΩ in series) |
| 25 | `PIN_PI_POWER` | 5 V boost enable (pull-down: Pi off) |
| 34 | `PIN_PI_HALTED` | High when the Pi has halted (external pull-down) |
| 26 | `PIN_LOAD_A_OFF` | High disconnects bank A from the load |
| 27 | `PIN_LOAD_B_OFF` | High disconnects bank B from the load |
| 13 | `PIN_SOLAR_A_OFF` | High removes solar from charger A |
| 4 | `PIN_SOLAR_B_ON` | High gives solar to charger B |
| 35 | `PIN_HX711_DT` | Scale data |
| 18 | `PIN_HX711_SCK` | Scale clock (held high: power down) |
| 23 | `PIN_ONEWIRE` | Two DS18B20 battery probes (4.7 kΩ pull-up) |
| 33 | `PIN_BUTTON` | Wake button to ground (pull-up) |
| 19 | `PIN_BEAM_LED` | IR beam emitters through a transistor |
| 36 | `PIN_BEAM_OUTER` | Outer beam receiver (external pull-up) |
| 39 | `PIN_BEAM_INNER` | Inner beam receiver (external pull-up) |

## Raspberry Pi Zero 2 W (BCM)

| GPIO | Signal | Use |
|---:|---|---|
| 14 | `UART_TX` | UART to ESP32 |
| 15 | `UART_RX` | UART from ESP32 |
| 12 | `IR_LEDS` | 940 nm LEDs through a MOSFET (PWM) |
| 23 | `USB_CAMERA_POWER` | Switches 5 V of the outdoor USB camera |
| 26 | `HALTED` | gpio-poweroff signal to ESP32 |
| 18 | `I2S_BCLK` | Microphone bit clock |
| 19 | `I2S_LRCLK` | Microphone word select |
| 20 | `I2S_DIN` | Microphone data |

## I2C (ESP32)

| Device | Address |
|---|---|
| SHT41 (nest) | `0x44` |
| BME280 (outdoor) | `0x76` |
| BH1750 (light) | `0x23` |
| DS3231 (clock) | `0x68` |
| INA228 A (bank A) | `0x40` |
| INA228 B (bank B) | `0x41` |
| INA219 (solar) | `0x45` |
