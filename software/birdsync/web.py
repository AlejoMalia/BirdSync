"""Web panel on the standard library: small enough for a Pi Zero 2 W.

Plain HTTP for use inside your home network. Do not expose it to the internet.
"""
import json
import mimetypes
import re
import secrets
import threading
import time
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import energy_model as em
from .config import PACKAGE, REPO, check_password, ensure_password
from .link import LinkError

STATIC = PACKAGE / "static"
LANGS = ("en", "es")
SESSION_S = 7 * 86400
MAX_BODY = 4096
STREAM_FPS = 6


def translations(lang: str) -> dict:
    lang = lang if lang in LANGS else "en"
    path = REPO / "i18n" / f"{lang}.json"
    return json.loads(path.read_text())["web"]


def estimate(cfg: dict, state: dict) -> dict:
    """Autonomy preview for a set of settings."""
    mode = cfg.get("camera_mode", "ondemand")
    minutes, sessions = 10.0, 2
    if mode == "fixed":
        minutes, sessions = 1440.0, 1
    elif mode == "scheduled":
        minutes, sessions = 0.0, 0
        windows = str(cfg.get("windows", "none"))
        for w in [] if windows == "none" else windows.split(","):
            if not re.fullmatch(r"\d\d:\d\d-\d\d:\d\d", w):
                raise ValueError("windows")
            a, b = [int(x[:2]) * 60 + int(x[3:]) for x in w.split("-")]
            minutes += (b - a) % 1440
            sessions += 1
    photos = int(float(cfg.get("id_photos", 0)))
    if mode != "fixed":
        minutes, sessions = minutes + 2 * photos, sessions + photos
    profile = em.Profile(
        activity=str(cfg.get("activity", 1)) == "1",
        sensor_interval_min=max(1, float(cfg.get("sensor_min", 10))),
        ble_period_s=max(10, float(cfg.get("ble_period_s", 30))),
        camera_min_per_day=minutes, sessions_per_day=sessions,
        counter=str(cfg.get("counter", 0)) == "1")
    wh = em.daily_wh(profile)["total"]
    charge = float(state.get("soc", 100))

    def days(season):
        d = em.autonomy_days(wh, season, charge)
        return None if d == float("inf") else round(d, 1)

    return {"wh_day": round(wh, 2), "days_dark": days(None), "days_winter": days("winter"),
            "days_summer": days("summer")}


class Handler(BaseHTTPRequestHandler):
    server_version = "BirdSync"
    sys_version = ""

    # filled in by make_server
    service = None
    password_hash = ""
    sessions: dict = None
    failures: list = None
    lock: threading.Lock = None

    def log_message(self, *args):
        pass

    # ------------------------------------------------------------- helpers
    def send(self, status, body=b"", ctype="application/json", headers=()):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' blob: data:; media-src 'self'")
        self.send_header("Cache-Control", "no-store")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def json(self, data, status=HTTPStatus.OK, headers=()):
        self.send(status, json.dumps(data).encode(), headers=headers)

    def error(self, status, code):
        self.json({"error": code}, status)

    def authorised(self) -> bool:
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        token = cookie["session"].value if "session" in cookie else ""
        return self.sessions.get(token, 0) > time.time()

    def body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 <= length <= MAX_BODY:
            raise ValueError("length")
        data = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(data, dict):
            raise ValueError("body")
        return data

    # ----------------------------------------------------------------- GET
    def do_GET(self):
        try:
            self.route_get(urlparse(self.path))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except PermissionError:
            self.error(HTTPStatus.CONFLICT, "camera_off")
        except LinkError as e:
            self.error(HTTPStatus.BAD_GATEWAY, str(e))
        except (ValueError, KeyError):
            self.error(HTTPStatus.BAD_REQUEST, "invalid")
        except (RuntimeError, OSError, ImportError):
            self.error(HTTPStatus.INTERNAL_SERVER_ERROR, "device")

    def route_get(self, url):
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        path = url.path
        static = {"/": "index.html", "/app.js": "app.js", "/style.css": "style.css"}
        if path in static:
            f = STATIC / static[path]
            return self.send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "text/plain")
        if path == "/api/i18n":
            return self.json(translations(q.get("lang", "en")))
        if not self.authorised():
            return self.error(HTTPStatus.UNAUTHORIZED, "login")
        svc = self.service
        if path == "/api/status":
            return self.json({"state": svc.state, "error": svc.error,
                              "simulate": svc.s.simulate, "motion": svc.motion_enabled,
                              "ir": svc.ir_mode, "profile": svc.profile,
                              "activity": svc.activity, "alerts": svc.alerts,
                              "model": svc.classifier is not None,
                              "latest": (svc.storage.history(
                                  int(svc.state.get("time", 0)) - 86400) or [None])[-1]})
        if path == "/api/history":
            hours = min(24 * 90, max(1, int(q.get("hours", 24))))
            return self.json(svc.storage.history(
                int(svc.state.get("time", time.time())) - hours * 3600, 600))
        if path == "/api/config":
            return self.json(svc.config())
        if path == "/api/power":
            return self.json({"sessions": svc.storage.sessions(), "warn_mv": svc.power_warn})
        if path == "/api/power/curve":
            return self.json(svc.storage.curve(int(q["seq"]), int(q["start"])))
        if path == "/api/power.csv":
            return self.send(200, svc.storage.power_csv().encode(), "text/csv",
                             [("Content-Disposition", "attachment; filename=birdsync-power.csv")])
        if path == "/api/estimate":
            return self.json(estimate(q, svc.state))
        if path == "/api/gallery":
            return self.json([p.name for p in svc.gallery.files()[:60]])
        if path.startswith("/media/"):
            f = svc.gallery.path_of(path[len("/media/"):])
            if not f:
                return self.error(HTTPStatus.NOT_FOUND, "missing")
            return self.send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "image/webp")
        if path == "/api/export.csv":
            return self.send(200, svc.storage.csv().encode(), "text/csv",
                             [("Content-Disposition", "attachment; filename=birdsync.csv")])
        m = re.fullmatch(r"/api/frame/(indoor|outdoor)\.jpg", path)
        if m:
            return self.send(200, svc.frame(m[1]), "image/jpeg")
        m = re.fullmatch(r"/api/stream/(indoor|outdoor)\.mjpg", path)
        if m:
            return self.stream(m[1])
        self.error(HTTPStatus.NOT_FOUND, "missing")

    def stream(self, which):
        frame = self.service.frame(which)          # fail before the headers go out
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            while self.service.session_active() and self.authorised():
                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                 + str(len(frame)).encode() + b"\r\n\r\n" + frame + b"\r\n")
                time.sleep(1 / STREAM_FPS)
                frame = self.service.frame(which)
        except (BrokenPipeError, ConnectionResetError, PermissionError, RuntimeError):
            pass
        self.close_connection = True

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            # A custom header cannot be sent cross-site without permission (CSRF guard).
            if self.headers.get("X-BirdSync") != "1":
                return self.error(HTTPStatus.FORBIDDEN, "header")
            data = self.body()
            if path == "/api/login":
                return self.login(str(data.get("password", "")))
            if not self.authorised():
                return self.error(HTTPStatus.UNAUTHORIZED, "login")
            self.route_post(path, data)
        except PermissionError:
            self.error(HTTPStatus.CONFLICT, "camera_off")
        except LinkError as e:
            self.error(HTTPStatus.BAD_REQUEST, str(e))
        except (ValueError, KeyError, TypeError):
            self.error(HTTPStatus.BAD_REQUEST, "invalid")
        except (RuntimeError, OSError, ImportError):
            self.error(HTTPStatus.INTERNAL_SERVER_ERROR, "device")

    def login(self, password):
        now = time.time()
        with self.lock:
            self.failures[:] = [t for t in self.failures if now - t < 60]
            if len(self.failures) >= 8:
                return self.error(HTTPStatus.TOO_MANY_REQUESTS, "wait")
        if not check_password(password, self.password_hash):
            with self.lock:
                self.failures.append(now)
            return self.error(HTTPStatus.UNAUTHORIZED, "password")
        token = secrets.token_urlsafe(32)
        with self.lock:
            for t in [t for t, end in self.sessions.items() if end < now]:
                del self.sessions[t]
            self.sessions[token] = now + SESSION_S
        self.json({"ok": True}, headers=[(
            "Set-Cookie", f"session={token}; HttpOnly; SameSite=Strict; Path=/; "
                          f"Max-Age={SESSION_S}")])

    def route_post(self, path, data):
        svc = self.service
        if path == "/api/camera":
            if data.get("on"):
                svc.camera_on(int(data.get("minutes", 0)))
            else:
                svc.camera_off()
        elif path == "/api/config":
            self.save_config(data)
        elif path == "/api/options":
            if "motion" in data:
                svc.motion_enabled = bool(data["motion"])
            if "ir" in data:
                if data["ir"] not in ("auto", "on", "off"):
                    raise ValueError("ir")
                svc.ir_mode = data["ir"]
                svc.update_ir()
        elif path == "/api/snapshot":
            which = data.get("camera")
            if which not in svc.cameras:
                raise ValueError("camera")
            return self.json({"name": svc.gallery.snapshot(which, svc.frame(which)).name})
        elif path == "/api/audio":
            return self.json({"name": svc.record_audio(5).name})
        elif path == "/api/resident/reset":
            svc.forget_resident()
        elif path == "/api/tare":
            svc.link.request("TARE")
        else:
            return self.error(HTTPStatus.NOT_FOUND, "missing")
        self.json({"ok": True})

    def save_config(self, data):
        current = {k: str(v) for k, v in self.service.config().items()}
        changes = {}
        for key, value in data.items():
            value = str(value).replace(" ", "")
            if key not in current or not re.fullmatch(r"[a-z0-9_:,\-]{1,60}", value):
                raise ValueError(key)
            if current[key] != value:
                changes[key] = value
        # Thresholds constrain each other: retry rejected values after the others.
        while changes:
            done = []
            for key, value in changes.items():
                try:
                    self.service.link.request(f"SET {key} {value}")
                    done.append(key)
                except LinkError:
                    pass
            if not done:
                for key, value in current.items():       # restore
                    try:
                        self.service.link.request(f"SET {key} {value}")
                    except LinkError:
                        pass
                raise ValueError(next(iter(changes)))
            for key in done:
                del changes[key]


def make_server(service, host=None, port=None) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {
        "service": service, "password_hash": ensure_password(service.s),
        "sessions": {}, "failures": [], "lock": threading.Lock()})
    server = ThreadingHTTPServer((host or service.s.host,
                                  service.s.port if port is None else port), handler)
    server.daemon_threads = True
    return server
