import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "software"), str(ROOT / "design"), str(ROOT / "hardware")]

from birdsync import config, devices, energy_model, vision, wifi    # noqa: E402
from birdsync.link import LinkError, SimLink, parse_pairs           # noqa: E402
from birdsync.media import Gallery, MotionDetector                  # noqa: E402
from birdsync.service import Service                                # noqa: E402
from birdsync.web import estimate, make_server                      # noqa: E402

PASSWORD = "test-password-123"


def flat(data, prefix=""):
    for k, v in data.items():
        if isinstance(v, dict):
            yield from flat(v, f"{prefix}{k}.")
        else:
            yield prefix + k, v


def load(lang):
    return dict(flat(json.loads((ROOT / "i18n" / f"{lang}.json").read_text())))


def test_languages_have_the_same_keys_and_placeholders():
    en, es = load("en"), load("es")
    assert set(en) == set(es)
    for key in en:
        assert type(en[key]) is type(es[key]), key
        if isinstance(en[key], str):
            assert en[key].strip() and es[key].strip(), key
            assert sorted(re.findall(r"{\w*}", en[key])) == sorted(re.findall(r"{\w*}", es[key]))
        else:
            assert len(en[key]) == len(es[key]), key


def test_every_panel_text_exists():
    en = {k.split(".", 1)[1] for k in load("en") if k.startswith("web.")}
    static = ROOT / "software" / "birdsync" / "static"
    html, js = (static / "index.html").read_text(), (static / "app.js").read_text()
    used = set(re.findall(r'data-i18n="(\w+)"', html))
    used |= set(re.findall(r"\bt\('([a-z0-9_]+[a-z0-9])'\)", js))
    fields = re.findall(r"^  \['(\w+)', '(?:select|number|text|check)'", js, re.M)
    species = [s["code"] for s in vision.species_table()]
    assert all(f"'{code}'" in js for code in species)
    used |= {f"species_{x}" for x in species + ["auto", "generic"]}
    used |= {f"hemisphere_{x}" for x in ("north", "south")}
    used |= {f"act_{x}" for x in ("rest", "boot", "idle", "live", "record", "audio")}
    cpp = (ROOT / "firmware" / "lib" / "core" / "smart.cpp").read_text()
    alerts = re.findall(r'"(\w+)"', cpp.split("const char *name(Alert a)")[1].split("};")[0])
    phases = re.findall(r'"(\w+)"', cpp.split("const char *name(Phase p)")[1].split("};")[0])
    assert len(alerts) == 11 and len(phases) == 7
    used |= {f"{p}_{a}" for p in ("alert", "advice") for a in alerts}
    used |= {f"phase_{x}" for x in phases}
    used |= {f"cfg_{f}" for f in fields} | {f"help_{f}" for f in fields}
    used |= {f"level_{x}" for x in ("full", "normal", "saving", "survival")}
    used |= {f"reason_{x}" for x in ("ondemand", "schedule", "fixed", "heat",
                                    "identify")}
    used |= {f"mode_{x}" for x in ("ondemand", "scheduled", "fixed")}
    assert not used - en, used - en
    template = (ROOT / "software" / "ble" / "control.template.html").read_text()
    ble = {k.split(".", 1)[1] for k in load("en") if k.startswith("ble.")}
    assert set(re.findall(r'data-i18n="(\w+)"', template)) <= ble


def test_pins_and_design_rules():
    import params
    import pins
    pins.check()
    params.check()
    header = (ROOT / "firmware" / "include" / "pins.h").read_text()
    for name, gpio, *_ in pins.ESP32:
        assert f"{name} = {gpio};" in header
    service = (ROOT / "software" / "birdsync" / "service.py").read_text()
    pi = {name: gpio for name, gpio, *_ in pins.PI}
    assert f"Switch({pi['IR_LEDS']}, pwm=True)" in service
    assert f"Switch({pi['USB_CAMERA_POWER']})" in service
    unit = (ROOT / "software" / "install.sh").read_text()
    assert f"gpiopin={pi['HALTED']}" in unit


def test_default_energy_is_low_and_fixed_is_not_sustainable():
    default = energy_model.daily_wh(energy_model.Profile())["total"]
    fixed = energy_model.daily_wh(energy_model.SCENARIOS["fixed_24h"])["total"]
    assert default < 1.5
    assert default < energy_model.solar_wh("overcast")
    assert fixed > energy_model.solar_wh("summer")
    assert estimate({"camera_mode": "fixed"}, {"soc": 100})["days_winter"] is not None
    assert estimate({}, {"soc": 100})["days_winter"] is None
    with pytest.raises(ValueError):
        estimate({"camera_mode": "scheduled", "windows": "bad"}, {})


def test_passwords(tmp_path):
    stored = config.hash_password(PASSWORD)
    assert config.check_password(PASSWORD, stored)
    assert not config.check_password("other", stored)
    assert not config.check_password(PASSWORD, "garbage")
    s = config.load(data_dir=tmp_path)
    first = config.ensure_password(s)
    assert config.ensure_password(s) == first
    secret = tmp_path / "first-password.txt"
    assert config.check_password(secret.read_text().strip(), first)
    assert secret.stat().st_mode & 0o077 == 0


def test_wifi_text_is_validated():
    assert wifi.decode("aG9tZQ==") == "home"
    for bad in ("", "!!!", "YQpi"):
        with pytest.raises(ValueError):
            wifi.decode(bad)


def test_protocol_parsing():
    assert parse_pairs("level=normal soc=51.5 pi=1") == {"level": "normal", "soc": 51.5, "pi": 1}


def test_motion_and_gallery(tmp_path):
    cam = devices.SimCamera("indoor")
    still = cam.frame()
    detector = MotionDetector()
    assert not detector.update(still)
    assert not detector.update(still)
    from PIL import Image, ImageDraw
    import io
    im = Image.open(io.BytesIO(still))
    ImageDraw.Draw(im).ellipse((100, 100, 300, 300), fill=255)
    buf = io.BytesIO()
    im.save(buf, "JPEG")
    assert detector.update(buf.getvalue())
    g = Gallery(tmp_path, limit_mb=1)
    assert g.path_of("../secret.jpg") is None
    assert g.path_of("/etc/passwd") is None
    for _ in range(5):
        g.snapshot("indoor", b"x" * 400_000)
    assert len(g.files()) == 2        # oldest files pruned to the limit
    cam.close_if_idle(force=True)
    assert not cam.active


@pytest.fixture
def running(tmp_path):
    settings = config.load(data_dir=tmp_path, simulate=True,
                           password_hash=config.hash_password(PASSWORD))
    link = SimLink(history_days=1)
    link.request("SIM soc_a 80")
    link.request("SIM soc_b 70")
    service = Service(settings, link=link)
    server = make_server(service, "127.0.0.1", 0)
    service.sync()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield service, f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    service.stop()
    server.server_close()


class Client:
    def __init__(self, base):
        self.base, self.cookie = base, ""

    def call(self, path, body=None, header=True):
        req = urllib.request.Request(self.base + path)
        if self.cookie:
            req.add_header("Cookie", self.cookie)
        if body is not None:
            req.data = json.dumps(body).encode()
            if header:
                req.add_header("X-BirdSync", "1")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                data = r.read()
                if r.headers.get("Set-Cookie"):
                    self.cookie = r.headers["Set-Cookie"].split(";")[0]
                if r.headers["Content-Type"] == "application/json":
                    data = json.loads(data)
                return r.status, data
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())


def test_web_panel_end_to_end(running):
    service, base = running
    c = Client(base)
    assert c.call("/")[0] == 200
    assert c.call("/api/i18n?lang=es")[1]["tab_home"] == "Ahora"
    assert c.call("/api/i18n?lang=../../etc")[1]["tab_home"] == "Now"
    for path in ("/api/status", "/api/config", "/media/x.jpg", "/api/frame/indoor.jpg"):
        assert c.call(path)[0] == 401
    assert c.call("/api/camera", {"on": True})[0] == 401
    assert c.call("/api/login", {"password": PASSWORD}, header=False)[0] == 403
    assert c.call("/api/login", {"password": "nope"})[0] == 401
    assert c.call("/api/login", {"password": PASSWORD})[0] == 200

    state = c.call("/api/status")[1]["state"]
    assert state["pi"] == 0 and state["reason"] == "none"     # saving by default
    assert c.call("/api/frame/indoor.jpg")[0] == 409          # camera really off
    assert len(c.call("/api/history?hours=24")[1]) > 100

    assert c.call("/api/camera", {"on": True, "minutes": 2})[0] == 200
    status, frame = c.call("/api/frame/indoor.jpg")
    assert status == 200 and frame[:2] == b"\xff\xd8"
    name = c.call("/api/snapshot", {"camera": "outdoor"})[1]["name"]
    assert name in c.call("/api/gallery")[1]
    assert c.call("/media/" + name)[0] == 200
    assert c.call("/media/..%2Fsim.db")[0] == 404
    assert c.call("/api/camera", {"on": False})[0] == 200
    assert c.call("/api/frame/indoor.jpg")[0] == 409
    assert not service.cameras["indoor"].active

    # settings, including thresholds that only fit together
    new = {"sensor_min": "5", "normal_pct": "75", "full_pct": "90"}
    assert c.call("/api/config", new)[0] == 200
    cfg = c.call("/api/config")[1]
    assert (cfg["sensor_min"], cfg["normal_pct"], cfg["full_pct"]) == (5, 75, 90)
    assert c.call("/api/config", {"saving_pct": "95"})[0] == 400
    assert c.call("/api/config", {"sensor_min": "5\nCAMERA ON"})[0] == 400
    assert c.call("/api/config", {"unknown": "1"})[0] == 400
    assert c.call("/api/config")[1]["saving_pct"] == 20

    # low battery protects the reserve
    service.link.request("SIM soc_a 12")
    service.link.request("SIM soc_b 12")
    assert c.call("/api/camera", {"on": True}) == (400, {"error": "battery_low"})
    assert b"soc_a" in c.call("/api/export.csv")[1]


def test_login_is_rate_limited(running):
    c = Client(running[1])
    codes = [c.call("/api/login", {"password": "bad"})[0] for _ in range(10)]
    assert codes[-1] == 429


def test_log_download_resumes(tmp_path):
    link = SimLink(history_days=0.5)
    service = Service(config.load(data_dir=tmp_path, simulate=True), link=link)
    service.sync()
    first = len(service.storage.history(0))
    link.request("ADVANCE 3600")
    service.sync()
    assert len(service.storage.history(0)) == first + 6
    with pytest.raises(LinkError):
        link.request("NOPE")
    service.stop()


def test_activity_resident_and_alerts_reach_the_panel(running):
    service, base = running
    c = Client(base)
    c.call("/api/login", {"password": PASSWORD})
    service.link.request("SIM bird 18.6")
    service.link.request("ADVANCE 86400")
    service.sync()
    status = c.call("/api/status")[1]
    assert status["profile"]["resident"] == "great_tit"
    assert status["profile"]["weights"] >= 8
    assert 17.5 < status["profile"]["median_g"] < 19.7
    assert sum(r["visits"] or 0 for r in c.call("/api/history?hours=48")[1]) > 5
    assert isinstance(status["alerts"], list)
    assert c.call("/api/config", {"species": "blue_tit", "id_photos": "2"})[0] == 200
    service.sync()
    assert service.profile["resident"] == "blue_tit"
    assert c.call("/api/config", {"species": "dodo"})[0] == 400
    assert c.call("/api/config", {"species": "auto"})[0] == 200
    assert c.call("/api/resident/reset", {})[0] == 200
    assert service.profile["weights"] == 0


def test_picture_guesses_become_votes(running):
    service, _ = running
    service.link.request("SPECIES RESET")
    service.camera_on(5)
    for _ in range(8):
        service._looked = 0
        service.look()
    service.sync()
    assert service.profile["votes"] >= 3
    assert service.profile["resident"] == "great_tit"


def test_classifier_labels_are_matched_by_scientific_name():
    labels = ["Haemorhous cassinii (Cassin's Finch)", "Parus major (Great Tit)",
              "Cyanistes caeruleus (Eurasian Blue Tit)", "background"]
    assert vision.match_labels(labels, vision.species_table()) == {1: "great_tit",
                                                                   2: "blue_tit"}
    assert vision.load(config.Settings()) is None      # no model, no guesses


def test_old_databases_are_upgraded(tmp_path):
    import sqlite3
    from birdsync.storage import Storage
    db = sqlite3.connect(tmp_path / "old.db")
    db.execute("CREATE TABLE samples (seq INTEGER, t INTEGER, nest_c REAL, PRIMARY KEY (seq, t))")
    db.execute("INSERT INTO samples VALUES (1, 100, 20)")
    db.commit()
    db.close()
    store = Storage(tmp_path / "old.db")
    store.add([{"seq": 2, "t": 200, "visits": 3}])
    rows = store.history(0)
    assert rows[0]["visits"] is None and rows[1]["visits"] == 3
    assert store.history(0, 1)[0]["visits"] == 3      # thinning keeps the sum


def test_voltage_is_recorded_for_each_camera_session(running):
    service, base = running
    c = Client(base)
    c.call("/api/login", {"password": PASSWORD})
    assert c.call("/api/power")[1] == {"sessions": [], "warn_mv": 2900}
    for _ in range(2):
        service.camera_on(2)
        service.link.request("ADVANCE 20")
        service.sync()
        service.frame("indoor")                     # live view
        service.link.request("ADVANCE 20")
        service.record_audio(1)
        service.sync()
        running_now = c.call("/api/power")[1]["sessions"][0]
        assert running_now["open"] == 1 and running_now["has_curve"]
        service.camera_off()
        service.link.request("ADVANCE 120")
        service.sync()
    sessions = c.call("/api/power")[1]["sessions"]
    assert len(sessions) == 2 and not any(s["open"] for s in sessions)
    last = sessions[0]
    assert last["rest_mv"] > last["min_mv"] > 2500 and last["peak_ma"] > 500
    assert last["boot_mv"] and last["live_mv"] and last["audio_mv"]
    assert last["flags"] & 4 == 0
    curve = c.call(f"/api/power/curve?seq={last['seq']}&start={last['start']}")[1]
    assert curve[0]["act"] == "rest" and min(p["mv"] for p in curve) == last["min_mv"]
    assert 20 < len(curve) <= 240
    assert c.call("/api/power.csv")[1].count(b"\n") == 3
    # a higher warning level marks the next session
    assert c.call("/api/config", {"sag_mv": "3200"})[0] == 200
    service.link.request("SIM soc_a 35")
    service.link.request("SIM soc_b 35")
    service.link.request("ADVANCE 5")
    service.camera_on(2)
    service.link.request("ADVANCE 60")
    service.sync()
    newest = c.call("/api/power")[1]["sessions"][0]
    assert newest["flags"] & 1 and newest["low_ms"] > 0
