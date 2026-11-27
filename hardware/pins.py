"""Single source for pin assignments and I2C addresses.

`python3 hardware/generate.py` turns this into the firmware header, the pinout
tables (EN/ES) and the wiring diagrams.
"""

# DFRobot FireBeetle 2 ESP32-E. Strapping pins 0, 2, 5, 12, 15 are left free.
# (constant, gpio, direction, english, spanish)
ESP32 = [
    ("PIN_I2C_SDA", 21, "io", "I2C data (sensors, clock, monitors)", "Datos I2C (sensores, reloj, monitores)"),
    ("PIN_I2C_SCL", 22, "out", "I2C clock", "Reloj I2C"),
    ("PIN_PI_RX", 16, "in", "UART from Pi TXD (1 kΩ in series)", "UART desde TXD de la Pi (1 kΩ en serie)"),
    ("PIN_PI_TX", 17, "out", "UART to Pi RXD (1 kΩ in series)", "UART hacia RXD de la Pi (1 kΩ en serie)"),
    ("PIN_PI_POWER", 25, "out", "5 V boost enable (pull-down: Pi off)", "Activa el elevador 5 V (pull-down: Pi apagada)"),
    ("PIN_PI_HALTED", 34, "in", "High when the Pi has halted (external pull-down)", "Alto cuando la Pi se ha apagado (pull-down externo)"),
    ("PIN_LOAD_A_OFF", 26, "out", "High disconnects bank A from the load", "Alto desconecta el banco A de la carga"),
    ("PIN_LOAD_B_OFF", 27, "out", "High disconnects bank B from the load", "Alto desconecta el banco B de la carga"),
    ("PIN_SOLAR_A_OFF", 13, "out", "High removes solar from charger A", "Alto quita el solar al cargador A"),
    ("PIN_SOLAR_B_ON", 4, "out", "High gives solar to charger B", "Alto da el solar al cargador B"),
    ("PIN_HX711_DT", 35, "in", "Scale data", "Datos de la báscula"),
    ("PIN_HX711_SCK", 18, "out", "Scale clock (held high: power down)", "Reloj de la báscula (en alto: apagada)"),
    ("PIN_ONEWIRE", 23, "io", "Two DS18B20 battery probes (4.7 kΩ pull-up)", "Dos sondas DS18B20 de batería (pull-up 4,7 kΩ)"),
    ("PIN_BUTTON", 33, "in", "Wake button to ground (pull-up)", "Pulsador de despertar a masa (pull-up)"),
    ("PIN_BEAM_LED", 19, "out", "IR beam emitters through a transistor", "Emisores IR de barrera mediante transistor"),
    ("PIN_BEAM_OUTER", 36, "in", "Outer beam receiver (external pull-up)", "Receptor de barrera exterior (pull-up externo)"),
    ("PIN_BEAM_INNER", 39, "in", "Inner beam receiver (external pull-up)", "Receptor de barrera interior (pull-up externo)"),
]

# Raspberry Pi Zero 2 W, BCM numbering.
PI = [
    ("UART_TX", 14, "out", "UART to ESP32", "UART hacia el ESP32"),
    ("UART_RX", 15, "in", "UART from ESP32", "UART desde el ESP32"),
    ("IR_LEDS", 12, "out", "940 nm LEDs through a MOSFET (PWM)", "LED 940 nm mediante MOSFET (PWM)"),
    ("USB_CAMERA_POWER", 23, "out", "Switches 5 V of the outdoor USB camera", "Conmuta los 5 V de la cámara USB exterior"),
    ("HALTED", 26, "out", "gpio-poweroff signal to ESP32", "Señal gpio-poweroff hacia el ESP32"),
    ("I2S_BCLK", 18, "out", "Microphone bit clock", "Reloj de bit del micrófono"),
    ("I2S_LRCLK", 19, "out", "Microphone word select", "Selección de palabra del micrófono"),
    ("I2S_DIN", 20, "in", "Microphone data", "Datos del micrófono"),
]

# (device, address, english role, spanish role)
I2C = [
    ("SHT41", 0x44, "nest", "nido"),
    ("BME280", 0x76, "outdoor", "exterior"),
    ("BH1750", 0x23, "light", "luz"),
    ("DS3231", 0x68, "clock", "reloj"),
    ("INA228 A", 0x40, "bank A", "banco A"),
    ("INA228 B", 0x41, "bank B", "banco B"),
    ("INA219", 0x45, "solar", "solar"),
]


def check():
    for table in (ESP32, PI):
        gpios = [r[1] for r in table]
        assert len(gpios) == len(set(gpios)), "GPIO used twice"
    assert not {r[1] for r in ESP32} & {0, 2, 5, 12, 15}, "strapping pin in use"
    assert all(r[2] == "in" for r in ESP32 if r[1] >= 34), "GPIO34-39 are input only"
    addrs = [row[1] for row in I2C]
    assert len(addrs) == len(set(addrs)), "I2C address collision"


check()
