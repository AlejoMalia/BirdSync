"""The Pi's job while it is awake: sync data, serve cameras, shut down when told."""
import contextlib
import subprocess
import threading
import time

from . import devices, vision, wifi
from .config import Settings
from .link import Link, LinkError, SerialLink, SimLink
from .media import Gallery, MotionDetector
from .storage import Storage

POLL_S = 5
MOTION_PERIOD_S = 0.7
MOTION_COOLDOWN_S = 60
HOTSPOT_AFTER_S = 90
DARK_LUX = 5
LOOK_PERIOD_S = 15      # how often a running camera is shown to the classifier
SIM_BOOT_S = 10         # the simulated Pi takes this long to report ready


class Service:
    def __init__(self, settings: Settings, link: Link = None, history_days: float = 3):
        self.s = settings
        if link is None:
            link = SimLink(history_days) if settings.simulate else SerialLink(settings.serial_port)
        self.link = link
        self.storage = Storage(settings.data_dir / ("sim.db" if settings.simulate else "birdsync.db"))
        self.gallery = Gallery(settings.data_dir / ("sim-media" if settings.simulate else "media"),
                               settings.media_limit_mb)
        if settings.simulate:
            self.ir = devices.Switch()
            usb = devices.Switch()
            self.cameras = {"indoor": devices.SimCamera("indoor"),
                            "outdoor": devices.SimCamera("outdoor")}
        else:
            self.ir = devices.Switch(12, pwm=True)
            usb = devices.Switch(23)
            self.cameras = {"indoor": devices.IndoorPiCamera(settings.indoor_camera),
                            "outdoor": devices.OutdoorUsbCamera(settings.outdoor_device, usb)}
        self.motion_enabled = False      # off by default: it keeps a camera running
        self.ir_mode = "auto"
        self.state = {}
        self.profile, self.activity, self.alerts = {}, {}, []
        self.vision_error = ""
        try:
            self.classifier = vision.load(settings)
        except (ImportError, OSError, RuntimeError, ValueError) as e:
            self.classifier, self.vision_error = None, str(e)
        self._looked = 0.0
        self._photo_taken = False
        self.power_warn = 2900
        self._marked = None        # what the ESP32 was last told the Pi is doing
        self._powered_at = None    # simulation only: when this session started
        self._busy = []
        self._curve_seq = None     # newest finished session whose curve is stored
        self.error = ""
        self._stop = threading.Event()
        self._started = time.monotonic()
        self._hotspot_done = False
        self._threads = []

    # ------------------------------------------------------------- ESP32 sync
    def sync(self):
        if isinstance(self.link, SimLink):
            self.link.tick()
        self.state = self.link.status()
        since = self.storage.last_seq()
        for _ in range(200):
            rows, final = self.link.request(f"LOG {since}")
            if not rows:
                break
            self.storage.add(rows)
            since = final["next"]
        self.profile = self.link.request("PROFILE")[1]
        self.activity = self.link.request("ACTIVITY")[1]
        self.alerts = self.link.request("ALERTS")[0]
        self.note_activity()
        self.sync_power()
        if self.state.get("wifi") and not self.s.simulate:
            _, creds = self.link.request("WIFI?")
            wifi.connect(creds["ssid"], creds["pass"])
        self.error = ""

    def session_active(self) -> bool:
        """True while the ESP32 wants this Pi powered (cameras allowed)."""
        return self.state.get("reason", "none") != "none"

    # ------------------------------------------------------------- resident
    def look(self):
        """Shows the cameras to the classifier and passes its guesses on."""
        if self.state.get("reason") != "identify":
            self._photo_taken = False
        if not self.session_active() or time.monotonic() - self._looked < LOOK_PERIOD_S:
            return
        identifying = self.state.get("reason") == "identify"
        if not identifying and self.classifier is None:
            return
        self._looked = time.monotonic()
        best = None
        for which, cam in self.cameras.items():
            try:
                jpeg = cam.frame()
            except (RuntimeError, OSError, ImportError) as e:
                self.error = f"camera: {e}"
                continue
            if identifying and not self._photo_taken and which == "indoor":
                self.gallery.snapshot(which, jpeg)   # something to confirm by eye
                self._photo_taken = True
            if self.classifier:
                guess = self.classifier.classify(jpeg)
                if guess and (best is None or guess[1] > best[1]):
                    best = guess
        if best:    # one vote per look, from the clearer picture
            self.link.request(f"VOTE {best[0]} {best[1]}")

    def forget_resident(self):
        self.link.request("SPECIES RESET")
        self.profile = self.link.request("PROFILE")[1]

    # ---------------------------------------------------------------- voltage
    def note_activity(self, opening=False):
        """Tells the ESP32 what the Pi is doing, so each dip has a cause."""
        if not self.state.get("pi"):
            self._marked = self._powered_at = None
            return
        if self.s.simulate:
            self._powered_at = self._powered_at or self.state.get("time", 0)
            if self.state.get("time", 0) - self._powered_at < SIM_BOOT_S:
                return
        if self._marked is None:
            self.link.request("MARK ready")
            self._marked = "idle"
        if self._busy:
            wanted = self._busy[-1]
        else:
            live = opening or any(cam.active for cam in self.cameras.values())
            wanted = "live" if live else "idle"
        if wanted != self._marked:
            self.link.request(f"MARK {wanted}")
            self._marked = wanted

    @contextlib.contextmanager
    def doing(self, activity: str):
        self._busy.append(activity)
        try:
            self.note_activity()
            yield
        finally:
            self._busy.remove(activity)
            self.note_activity()

    def _curve(self, which: str):
        """Downloads a voltage curve (LIVE or LAST) in pages: (number, points)."""
        points, start = [], 0
        while True:
            rows, final = self.link.request(f"TRACE {which} {start}")
            points += rows
            if final["next"] >= final["total"] or final["next"] <= start:
                return final["seq"], points
            start = final["next"]

    def sync_power(self):
        rows, final = self.link.request("POWER")
        self.power_warn = final["warn_mv"]
        self.storage.add_sessions(rows)
        finished = [r["seq"] for r in rows if not r["open"]]
        # the end of a session happens after the Pi halts: fetch it next time
        if finished and finished[-1] != self._curve_seq:
            seq, points = self._curve("LAST")
            if points:
                self.storage.set_curve(seq, points)
            self._curve_seq = finished[-1]
        if final["open"]:
            seq, points = self._curve("LIVE")
            if points:
                self.storage.set_curve(seq, points)

    def update_ir(self):
        indoor = self.cameras["indoor"].active
        last = self.storage.history(int(self.state.get("time", time.time())) - 7200)
        # the nest is darker than outdoors, so outdoor light is only a hint
        dark = bool(last) and (last[-1]["lux"] or 0) < DARK_LUX
        self.ir.set(indoor and (self.ir_mode == "on" or (self.ir_mode == "auto" and dark)))

    def _shutdown(self):
        for cam in self.cameras.values():
            cam.close_if_idle(force=True)
        self.ir.set(False)
        if not self.s.simulate:
            subprocess.run(["sudo", "-n", "systemctl", "poweroff"], check=False)
            self._stop.set()

    def _poll_loop(self):
        while not self._stop.is_set():
            try:
                self.sync()
                self.look()
                for cam in self.cameras.values():
                    cam.close_if_idle(force=not self.session_active())
                self.update_ir()
                if self.state.get("shutdown"):
                    self._shutdown()
                self._maybe_hotspot()
            except (LinkError, OSError, subprocess.SubprocessError, ValueError, KeyError) as e:
                self.error = str(e) or type(e).__name__
            self._stop.wait(POLL_S)

    def _maybe_hotspot(self):
        if (self.s.simulate or self._hotspot_done or not self.s.hotspot_password
                or time.monotonic() - self._started < HOTSPOT_AFTER_S):
            return
        self._hotspot_done = True
        if not wifi.connected():
            wifi.hotspot(self.s.hotspot_password)

    # ----------------------------------------------------------------- motion
    def _motion_wanted(self) -> bool:
        return self.session_active() and (
            self.motion_enabled or self.state.get("reason") in ("schedule", "fixed"))

    def _motion_loop(self):
        detector = MotionDetector()
        quiet_until = 0
        while not self._stop.is_set():
            if not self._motion_wanted():
                detector.reset()
                self._stop.wait(2)
                continue
            try:
                cam = self.cameras["indoor"]
                if detector.update(cam.frame()) and time.monotonic() > quiet_until:
                    with self.doing("record"):
                        self.gallery.clip(cam, "indoor")
                    quiet_until = time.monotonic() + MOTION_COOLDOWN_S
                    detector.reset()
            except Exception as e:      # a camera fault must not kill the service
                self.error = f"camera: {e}"
                self._stop.wait(10)
            self._stop.wait(MOTION_PERIOD_S)

    # ---------------------------------------------------------------- control
    def frame(self, which: str) -> bytes:
        if not self.session_active():
            raise PermissionError("camera is off")
        cam = self.cameras[which]
        if not cam.active:
            self.note_activity(opening=True)   # mark first: starting draws a peak
        return cam.frame()

    def camera_on(self, minutes: int = 0):
        self.link.request(f"CAMERA ON {minutes}" if minutes else "CAMERA ON")
        self.state = self.link.status()
        self.note_activity()

    def camera_off(self):
        self.link.request("CAMERA OFF")
        self.state = self.link.status()
        if not self.session_active():
            for cam in self.cameras.values():
                cam.close_if_idle(force=True)

    def record_audio(self, seconds=10):
        if not self.session_active():
            raise PermissionError("camera is off")
        path = self.gallery.new_path("audio", "wav")
        with self.doing("audio"):
            devices.record_audio(path, seconds, self.s.audio_device, self.s.simulate)
            if self.s.simulate:    # the invented recording takes simulated time too
                self.link.request(f"ADVANCE {seconds}")
        self.gallery.prune()
        return path

    def config(self) -> dict:
        return self.link.request("GET")[1]

    def start(self):
        self.sync()
        for target in (self._poll_loop, self._motion_loop):
            t = threading.Thread(target=target, daemon=True)
            t.start()
            self._threads.append(t)

    def stop(self):
        self._stop.set()
        for t in self._threads:
            t.join(timeout=8)
        for cam in self.cameras.values():
            cam.close_if_idle(force=True)
        self.link.close()
