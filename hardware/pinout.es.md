# Asignación de pines

Generado desde hardware/pins.py. No editar a mano.

## ESP32 (FireBeetle 2 ESP32-E)

| GPIO | Señal | Uso |
|---:|---|---|
| 21 | `PIN_I2C_SDA` | Datos I2C (sensores, reloj, monitores) |
| 22 | `PIN_I2C_SCL` | Reloj I2C |
| 16 | `PIN_PI_RX` | UART desde TXD de la Pi (1 kΩ en serie) |
| 17 | `PIN_PI_TX` | UART hacia RXD de la Pi (1 kΩ en serie) |
| 25 | `PIN_PI_POWER` | Activa el elevador 5 V (pull-down: Pi apagada) |
| 34 | `PIN_PI_HALTED` | Alto cuando la Pi se ha apagado (pull-down externo) |
| 26 | `PIN_LOAD_A_OFF` | Alto desconecta el banco A de la carga |
| 27 | `PIN_LOAD_B_OFF` | Alto desconecta el banco B de la carga |
| 13 | `PIN_SOLAR_A_OFF` | Alto quita el solar al cargador A |
| 4 | `PIN_SOLAR_B_ON` | Alto da el solar al cargador B |
| 35 | `PIN_HX711_DT` | Datos de la báscula |
| 18 | `PIN_HX711_SCK` | Reloj de la báscula (en alto: apagada) |
| 23 | `PIN_ONEWIRE` | Dos sondas DS18B20 de batería (pull-up 4,7 kΩ) |
| 33 | `PIN_BUTTON` | Pulsador de despertar a masa (pull-up) |
| 19 | `PIN_BEAM_LED` | Emisores IR de barrera mediante transistor |
| 36 | `PIN_BEAM_OUTER` | Receptor de barrera exterior (pull-up externo) |
| 39 | `PIN_BEAM_INNER` | Receptor de barrera interior (pull-up externo) |

## Raspberry Pi Zero 2 W (BCM)

| GPIO | Señal | Uso |
|---:|---|---|
| 14 | `UART_TX` | UART hacia el ESP32 |
| 15 | `UART_RX` | UART desde el ESP32 |
| 12 | `IR_LEDS` | LED 940 nm mediante MOSFET (PWM) |
| 23 | `USB_CAMERA_POWER` | Conmuta los 5 V de la cámara USB exterior |
| 26 | `HALTED` | Señal gpio-poweroff hacia el ESP32 |
| 18 | `I2S_BCLK` | Reloj de bit del micrófono |
| 19 | `I2S_LRCLK` | Selección de palabra del micrófono |
| 20 | `I2S_DIN` | Datos del micrófono |

## I2C (ESP32)

| Dispositivo | Dirección |
|---|---|
| SHT41 (nido) | `0x44` |
| BME280 (exterior) | `0x76` |
| BH1750 (luz) | `0x23` |
| DS3231 (reloj) | `0x68` |
| INA228 A (banco A) | `0x40` |
| INA228 B (banco B) | `0x41` |
| INA219 (solar) | `0x45` |
