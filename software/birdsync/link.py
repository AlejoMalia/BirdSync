"""Talks the BirdSync text protocol to the ESP32, or to the simulator."""
import shutil
import subprocess
import threading
import time

from .config import REPO


class LinkError(RuntimeError):
    pass


def parse_pairs(text: str) -> dict:
    out = {}
    for token in text.split():
        key, sep, value = token.partition("=")
        if not sep:
            continue
        for cast in (int, float):
            try:
                value = cast(value)
                break
            except ValueError:
                continue
        out[key] = value
    return out


class Link:
    def __init__(self):
        self._lock = threading.Lock()

    def _write(self, line: str):
        raise NotImplementedError

    def _read(self) -> str:
        raise NotImplementedError

    def request(self, line: str):
        """Returns (data rows, final fields). Raises LinkError on ERR or silence."""
        if "\n" in line or "\r" in line:
            raise LinkError("invalid")
        rows = []
        with self._lock:
            self._write(line)
            while True:
                reply = self._read()
                if reply.startswith("D "):
                    rows.append(parse_pairs(reply[2:]))
                elif reply == "OK" or reply.startswith("OK "):
                    return rows, parse_pairs_raw(reply[3:]) if line == "WIFI?" else parse_pairs(reply[3:])
                elif reply.startswith("ERR"):
                    raise LinkError(reply[4:] or "error")
                elif not reply:
                    raise LinkError("timeout")

    def status(self) -> dict:
        return self.request("STATUS")[1]

    def close(self):
        pass


def parse_pairs_raw(text: str) -> dict:
    """Like parse_pairs but keeps strings (base64 may look numeric or hold '=')."""
    return dict(t.split("=", 1) for t in text.split() if "=" in t)


class SerialLink(Link):
    def __init__(self, port: str):
        super().__init__()
        import serial  # pyserial, installed on the Pi
        self._serial = serial.Serial(port, 115200, timeout=2)

    def _write(self, line):
        self._serial.reset_input_buffer()
        self._serial.write((line + "\n").encode())

    def _read(self):
        return self._serial.readline().decode(errors="replace").strip()

    def close(self):
        self._serial.close()


def build_simulator():
    """Compiles the firmware's control logic for this computer."""
    src = REPO / "firmware" / "test_host"
    binary = src / "build" / "sim"
    core = REPO / "firmware" / "lib" / "core"
    sources = [src / "sim_main.cpp", core / "core.cpp", core / "smart.cpp", core / "trace.cpp"]
    if binary.exists() and binary.stat().st_mtime >= max(
            p.stat().st_mtime for p in sources + list(core.glob("*.h"))):
        return binary
    compiler = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
    if not compiler:
        raise LinkError("a C++ compiler is needed for --simulate")
    binary.parent.mkdir(exist_ok=True)
    subprocess.run([compiler, "-std=c++17", "-O2", *map(str, sources), "-o", str(binary)],
                   check=True)
    return binary


class SimLink(Link):
    def __init__(self, history_days: float = 3):
        super().__init__()
        self._proc = subprocess.Popen([str(build_simulator())], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, text=True, bufsize=1)
        self._clock = time.time()
        if history_days:
            self.request(f"SIM start {int(self._clock - history_days * 86400)}")
            self.request(f"ADVANCE {int(history_days * 86400)}")
        else:
            self.request(f"SIM start {int(self._clock)}")

    def _write(self, line):
        self._proc.stdin.write(line + "\n")
        self._proc.stdin.flush()

    def _read(self):
        line = self._proc.stdout.readline()
        if not line:
            raise LinkError("simulator stopped")
        return line.strip()

    def tick(self):
        """Moves simulated time forward with the wall clock."""
        elapsed = int(time.time() - self._clock)
        if elapsed > 0:
            self._clock += elapsed
            self.request(f"ADVANCE {elapsed}")

    def close(self):
        self._proc.stdin.close()
        self._proc.wait(timeout=5)
