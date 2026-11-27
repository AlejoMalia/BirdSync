"""Cameras, microphone and the two GPIO switches: real and simulated.

The real classes have not been tested on hardware yet. Cameras are opened only
while somebody needs frames and closed after a few idle seconds.
"""
import glob
import io
import math
import random
import subprocess
import threading
import time
import wave
from pathlib import Path

IDLE_CLOSE_S = 10


class Camera:
    """Reference-counts use so the sensor is off unless needed."""

    def __init__(self):
        self._lock = threading.Lock()
        self._opened = False
        self._last = 0.0

    def _open(self):
        pass

    def _close(self):
        pass

    def _grab(self) -> bytes:
        raise NotImplementedError

    @property
    def active(self):
        return self._opened

    def frame(self) -> bytes:
        with self._lock:
            if not self._opened:
                self._open()
                self._opened = True
            self._last = time.monotonic()
            return self._grab()

    def close_if_idle(self, force=False):
        with self._lock:
            if self._opened and (force or time.monotonic() - self._last > IDLE_CLOSE_S):
                self._close()
                self._opened = False


class IndoorPiCamera(Camera):
    def __init__(self, number=0):
        super().__init__()
        self.number = number
        self._cam = None

    def _open(self):
        from picamera2 import Picamera2
        self._cam = Picamera2(self.number)
        self._cam.configure(self._cam.create_video_configuration(
            main={"size": (1280, 720)}, controls={"FrameRate": 10}))
        self._cam.start()

    def _grab(self):
        buf = io.BytesIO()
        self._cam.capture_file(buf, format="jpeg")
        return buf.getvalue()

    def _close(self):
        self._cam.stop()
        self._cam.close()
        self._cam = None


class OutdoorUsbCamera(Camera):
    """UVC camera: powered through a switch, read as MJPEG by ffmpeg."""

    def __init__(self, device: str, power):
        super().__init__()
        self.device, self.power = device, power
        self._proc = None
        self._buf = b""

    def _open(self):
        self.power.set(True)
        for _ in range(50):
            device = self.device or next(iter(glob.glob(
                "/dev/v4l/by-id/usb-*-video-index0")), "")
            if device and Path(device).exists():
                break
            time.sleep(0.2)
        else:
            self.power.set(False)
            raise RuntimeError("outdoor camera not found")
        self._proc = subprocess.Popen(
            ["ffmpeg", "-loglevel", "error", "-f", "v4l2", "-input_format", "mjpeg",
             "-video_size", "640x480", "-framerate", "10", "-i", device,
             "-c:v", "copy", "-f", "mjpeg", "pipe:1"], stdout=subprocess.PIPE)
        self._buf = b""

    def _grab(self):
        while True:
            start = self._buf.find(b"\xff\xd8")
            end = self._buf.find(b"\xff\xd9", start + 2)
            if start >= 0 and end >= 0:
                frame, self._buf = self._buf[start:end + 2], self._buf[end + 2:]
                return frame
            chunk = self._proc.stdout.read1(65536)
            if not chunk or len(self._buf) > 4_000_000:
                raise RuntimeError("outdoor camera stopped")
            self._buf += chunk

    def _close(self):
        self._proc.terminate()
        self._proc.wait(timeout=5)
        self.power.set(False)


class SimCamera(Camera):
    """Draws a nest (or a garden) with a bird that moves from time to time."""

    def __init__(self, view: str):
        super().__init__()
        self.view = view

    def _grab(self):
        from PIL import Image, ImageDraw
        t = time.time()
        indoor = self.view == "indoor"
        im = Image.new("L" if indoor else "RGB", (640, 480),
                       70 if indoor else (170, 196, 214))
        d = ImageDraw.Draw(im)
        gray = (lambda v: v) if indoor else None
        if indoor:
            d.rectangle((110, 30, 530, 450), fill=gray(95))
            rnd = random.Random(7)
            for _ in range(900):
                x, y = rnd.gauss(320, 85), rnd.gauss(255, 70)
                a = rnd.random() * math.pi
                d.line((x, y, x + 28 * math.cos(a), y + 28 * math.sin(a)),
                       fill=gray(rnd.randint(105, 175)), width=2)
        else:
            d.rectangle((0, 330, 640, 480), fill=(116, 146, 96))
            d.ellipse((250, 150, 390, 290), fill=(40, 34, 28))
        cycle = t % 20
        if cycle < 12:          # the bird visits for 12 of every 20 seconds
            x = 320 + 80 * math.sin(t * 1.3)
            y = (250 if indoor else 290) + 35 * math.sin(t * 2.1)
            body, head, beak = ((215, 60, 230) if indoor
                                else ((214, 190, 60), (30, 44, 60), (60, 50, 40)))
            d.ellipse((x - 55, y - 32, x + 40, y + 34), fill=body)
            d.ellipse((x + 12, y - 52, x + 66, y + 2), fill=head)
            d.polygon([(x + 62, y - 32), (x + 90, y - 24), (x + 62, y - 16)], fill=beak)
        d.text((12, 12), f"SIMULATION · {self.view} · {time.strftime('%H:%M:%S')}",
               fill=255 if indoor else (0, 0, 0))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
        return buf.getvalue()


class Switch:
    """A GPIO output; does nothing in simulation."""

    def __init__(self, pin: int = None, pwm=False):
        self.state = False
        self._dev = None
        if pin is not None:
            from gpiozero import DigitalOutputDevice, PWMOutputDevice
            self._dev = PWMOutputDevice(pin) if pwm else DigitalOutputDevice(pin)
        self._level = 0.6 if pwm else 1

    def set(self, on: bool):
        self.state = bool(on)
        if self._dev is not None:
            self._dev.value = self._level if on else 0


def record_audio(path: Path, seconds: int, device: str, simulate: bool):
    if not simulate:
        subprocess.run(["arecord", "-q", "-D", device, "-f", "S16_LE", "-r", "32000", "-c", "1",
                        "-d", str(seconds), str(path)], check=True, timeout=seconds + 10)
        return
    rate = 16000
    frames = bytearray()
    for i in range(rate * seconds):
        t = i / rate
        chirp = math.sin(2 * math.pi * (3200 + 900 * math.sin(t * 25)) * t)
        gate = 1 if (t % 0.6) < 0.25 else 0
        frames += int(5000 * chirp * gate).to_bytes(2, "little", signed=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
