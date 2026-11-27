"""Wi-Fi through NetworkManager (Raspberry Pi OS). Untested on hardware."""
import base64
import subprocess


def decode(value: str) -> str:
    text = base64.b64decode(value, validate=True).decode()
    if not text or any(ord(c) < 32 for c in text):
        raise ValueError("invalid Wi-Fi text")
    return text


def _nmcli(*args, timeout=45):
    return subprocess.run(["sudo", "-n", "nmcli", *args], capture_output=True, text=True,
                          timeout=timeout)


def connect(ssid_b64: str, password_b64: str) -> bool:
    ssid, password = decode(ssid_b64), decode(password_b64)
    # arguments are passed as a list: no shell, and "--" values cannot become options
    if ssid.startswith("-") or password.startswith("-"):
        return False
    return _nmcli("device", "wifi", "connect", ssid, "password", password).returncode == 0


def connected() -> bool:
    r = _nmcli("-t", "-f", "TYPE,STATE", "device")
    return any(line == "wifi:connected" for line in r.stdout.splitlines())


def hotspot(password: str) -> bool:
    if len(password) < 8:
        return False
    return _nmcli("device", "wifi", "hotspot", "ssid", "BirdSync", "password",
                  password).returncode == 0
