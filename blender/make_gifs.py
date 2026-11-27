"""Turns the frames of turntable.py into the README pictures (needs Pillow)."""
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
FRAMES = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "output" / "frames"
OUT = ROOT / "docs" / "images"


def flat(path, size=None):
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGB", im.size, "white")
    bg.paste(im, mask=im.getchannel("A"))
    if size:
        bg = bg.resize((size, size), Image.LANCZOS)
    return bg


def gif(pattern, name, size, ms):
    frames = [flat(p, size) for p in sorted(FRAMES.glob(pattern))]
    if not frames:
        sys.exit(f"no frames match {pattern}")
    # one shared palette taken from several frames avoids colour flicker
    picks = frames[:: max(1, len(frames) // 8)]
    sheet = Image.new("RGB", (size * len(picks), size), "white")
    for i, f in enumerate(picks):
        sheet.paste(f, (i * size, 0))
    palette = sheet.quantize(colors=128, method=Image.MEDIANCUT)
    out = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    out[0].save(OUT / name, save_all=True, append_images=out[1:], duration=ms, loop=0,
                optimize=True, disposal=1)
    print(name, f"{len(out)} frames, {(OUT / name).stat().st_size / 1e6:.1f} MB")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    gif("turn_*.png", "turntable.gif", 560, 80)
    gif("explode_*.png", "explode_360.gif", 720, 70)
    stills = sorted(FRAMES.glob("angle_*.png"))
    sheet = Image.new("RGB", (4 * 480, 2 * 480), "white")
    for i, p in enumerate(stills):
        sheet.paste(flat(p, 480), ((i % 4) * 480, (i // 4) * 480))
    sheet.save(OUT / "angles.jpg", quality=88)
    flat(FRAMES / "exploded_sphere.png").save(OUT / "exploded.jpg", quality=88)


if __name__ == "__main__":
    main()
