"""Settings of the Raspberry Pi side (the energy settings live on the ESP32)."""
import hashlib
import hmac
import os
import secrets
import tomllib
from dataclasses import dataclass
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
SOFTWARE = PACKAGE.parent
REPO = SOFTWARE.parent


@dataclass
class Settings:
    data_dir: Path = SOFTWARE / "data"
    host: str = "0.0.0.0"
    port: int = 8080
    serial_port: str = "/dev/serial0"
    indoor_camera: int = 0
    outdoor_device: str = ""        # empty: first USB camera found
    audio_device: str = "default"
    password_hash: str = ""
    hotspot_password: str = ""      # empty: the fallback access point stays off
    simulate: bool = False
    media_limit_mb: int = 2000
    species_model: str = ""         # TensorFlow Lite file; empty: no picture guesses
    species_labels: str = ""


def load(path: Path = None, **overrides) -> Settings:
    s = Settings()
    if path and Path(path).exists():
        values = tomllib.loads(Path(path).read_text())
        for key, value in values.items():
            if not hasattr(s, key):
                raise ValueError(f"unknown setting: {key}")
            setattr(s, key, type(getattr(s, key))(value))
    for key, value in overrides.items():
        if value is not None:
            setattr(s, key, value)
    s.data_dir = Path(s.data_dir)
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        scheme, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        other = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1)
        return hmac.compare_digest(other.hex(), digest)
    except (ValueError, TypeError):
        return False


def ensure_password(s: Settings) -> str:
    """Returns the stored hash; creates a random password on first start."""
    if s.password_hash:
        return s.password_hash
    stored = s.data_dir / "password.hash"
    if stored.exists():
        return stored.read_text().strip()
    password = secrets.token_urlsafe(9)
    first = s.data_dir / "first-password.txt"
    for path, text in ((stored, hash_password(password)), (first, password)):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(text + "\n")
    print(f"A web password was created. Read it in {first}, then delete that file.")
    return stored.read_text().strip()
