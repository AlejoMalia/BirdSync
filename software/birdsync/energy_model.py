"""Daily energy estimate.

Every figure below is a planning estimate, not a measurement. Replace them with
your own readings once the prototype is built (the INA228 monitors report them).
"""
from dataclasses import dataclass

BUS_V = 3.2
BANK_WH = 3.2 * 6.0          # one 6000 mAh LiFePO4 cell
BANKS = 2
USABLE = 0.8                 # share of nominal capacity used
PANEL_W = 6.0
SOLAR_CHAIN = 0.65           # charger, temperature, dirt, imperfect angle
BOOST_EFF = 0.85

# currents at the bus, mA
SLEEP_MA = 0.1               # ESP32 deep sleep board + clock + converters
MONITORS_MA = 1.5            # two INA228 integrating all the time
SAMPLE_MA, SAMPLE_S = 45.0, 2.0
BLE_MA, BLE_WINDOW_S = 100.0, 2.0
COUNTER_MA = 30.0            # beam counter keeps the ESP32 awake
SCALE_MA, SCALE_S = 6.0, 0.5  # scale amplifier and load cell, once per wake-up

# watts at the 5 V rail
PI_IDLE_W = 1.0
CAMERA_W = 0.7               # added while the indoor camera streams
OUTDOOR_W = 0.8
IR_W = 0.5
BOOT_W, BOOT_S = 1.5, 45.0

PEAK_SUN_HOURS = {"winter": 3.0, "spring_autumn": 4.8, "summer": 6.5, "overcast": 0.8}


@dataclass
class Profile:
    sensor_interval_min: float = 10
    ble_period_s: float = 30
    camera_min_per_day: float = 10
    sessions_per_day: float = 2
    outdoor_share: float = 0.2     # share of camera time using the outdoor camera
    ir_share: float = 0.3          # share of camera time in the dark
    counter: bool = False
    activity: bool = True          # weigh on every wake-up


def daily_wh(p: Profile) -> dict:
    """Energy drawn from the batteries in one day, by consumer."""
    mah_to_wh = BUS_V / 1000
    wake = 86400 / (p.sensor_interval_min * 60) * SAMPLE_S * SAMPLE_MA / 3600
    ble = 0 if p.counter else 86400 / p.ble_period_s * BLE_WINDOW_S * BLE_MA / 3600
    minutes = min(p.camera_min_per_day, 1440)
    pi_w = PI_IDLE_W + CAMERA_W + OUTDOOR_W * p.outdoor_share + IR_W * p.ir_share
    sessions = p.sessions_per_day if 0 < minutes < 1440 else 0
    out = {
        "standby": (SLEEP_MA + MONITORS_MA) * 24 * mah_to_wh,
        "sensors": wake * mah_to_wh,
        "bluetooth": ble * mah_to_wh,
        "counter": (COUNTER_MA * 24 * mah_to_wh) if p.counter else 0.0,
        "activity": (86400 / p.ble_period_s * SCALE_MA * SCALE_S / 3600 * mah_to_wh
                     if p.activity else 0.0),
        "pi_boot": sessions * BOOT_W * BOOT_S / 3600 / BOOST_EFF,
        "camera": pi_w * minutes / 60 / BOOST_EFF,
    }
    out["total"] = sum(out.values())
    return out


def solar_wh(season: str) -> float:
    return PANEL_W * PEAK_SUN_HOURS[season] * SOLAR_CHAIN


def autonomy_days(consumption_wh: float, season: str = None, charge_pct: float = 100) -> float:
    """Days until empty; season=None means no sun at all. inf if sun covers use."""
    stored = BANK_WH * BANKS * USABLE * charge_pct / 100
    net = consumption_wh - (solar_wh(season) if season else 0)
    return float("inf") if net <= 0 else stored / net


SCENARIOS = {
    "default": Profile(),
    "sensors_only": Profile(camera_min_per_day=0, sessions_per_day=0),
    "sensors_5min": Profile(sensor_interval_min=5),
    "breeding": Profile(sensor_interval_min=5, camera_min_per_day=14, sessions_per_day=4),
    "one_hour_camera": Profile(camera_min_per_day=60, sessions_per_day=4),
    "with_counter": Profile(counter=True),
    "fixed_4h": Profile(camera_min_per_day=240, sessions_per_day=1),
    "fixed_24h": Profile(camera_min_per_day=1440),
}
