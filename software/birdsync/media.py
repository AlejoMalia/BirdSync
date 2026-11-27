"""Motion detection, event clips and the gallery folder."""
import io
import re
import time
from pathlib import Path

NAME = re.compile(r"^\d{8}-\d{6}-(indoor|outdoor|audio)(-motion)?(-\d+)?\.(jpg|webp|wav)$")


class MotionDetector:
    """Frame differencing on a small grey copy; light enough for a Pi Zero."""

    def __init__(self, threshold=18, min_share=0.012):
        self.threshold, self.min_share = threshold, min_share
        self._prev = None

    def update(self, jpeg: bytes) -> bool:
        from PIL import Image
        im = Image.open(io.BytesIO(jpeg))
        im.draft("L", (160, 120))
        small = im.convert("L").resize((80, 60))
        pixels = small.tobytes()
        prev, self._prev = self._prev, pixels
        if prev is None:
            return False
        # ignore overall brightness changes (clouds, exposure)
        shift = (sum(pixels) - sum(prev)) / len(pixels)
        changed = sum(1 for a, b in zip(pixels, prev) if abs(a - b - shift) > self.threshold)
        return changed / len(pixels) >= self.min_share

    def reset(self):
        self._prev = None


class Gallery:
    def __init__(self, folder: Path, limit_mb: int):
        self.folder, self.limit = Path(folder), limit_mb * 1_000_000
        self.folder.mkdir(parents=True, exist_ok=True)

    def new_path(self, kind: str, ext: str, motion=False) -> Path:
        stem = time.strftime("%Y%m%d-%H%M%S") + f"-{kind}" + ("-motion" if motion else "")
        path = self.folder / f"{stem}.{ext}"
        n = 1
        while path.exists():
            n += 1
            path = self.folder / f"{stem}-{n}.{ext}"
        return path

    def snapshot(self, kind: str, jpeg: bytes, motion=False) -> Path:
        path = self.new_path(kind, "jpg", motion)
        path.write_bytes(jpeg)
        self.prune()
        return path

    def clip(self, camera, kind: str, seconds=6, fps=4) -> Path:
        """A short animated WebP that any browser can play."""
        from PIL import Image
        frames = []
        for _ in range(int(seconds * fps)):
            started = time.monotonic()
            frames.append(Image.open(io.BytesIO(camera.frame())).convert("RGB").resize((640, 360)
                          if kind == "indoor" else (640, 480)))
            time.sleep(max(0, 1 / fps - (time.monotonic() - started)))
        path = self.new_path(kind, "webp", motion=True)
        frames[0].save(path, "WEBP", save_all=True, append_images=frames[1:],
                       duration=int(1000 / fps), loop=0, quality=60, method=0)
        self.prune()
        return path

    def files(self):
        found = [p for p in self.folder.iterdir() if NAME.match(p.name)]
        return sorted(found, key=lambda p: p.name, reverse=True)

    def path_of(self, name: str):
        if not NAME.match(name):
            return None
        p = self.folder / name
        return p if p.is_file() else None

    def prune(self):
        files = self.files()
        total = sum(p.stat().st_size for p in files)
        while files and total > self.limit:
            old = files.pop()
            total -= old.stat().st_size
            old.unlink(missing_ok=True)
