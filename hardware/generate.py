"""Builds firmware/include/pins.h, pinout tables and wiring diagrams.

Run: python3 hardware/generate.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import pins  # noqa: E402

TXT = {
    "en": dict(title="Pinout", signal="Signal", gpio="GPIO", use="Use", dev="Device",
               addr="Address", note="Generated from hardware/pins.py. Do not edit by hand.",
               power="Power wiring", data="Signal wiring", solar="Solar panel 6 V",
               sw="Solar switches", chg="Charger", bank="Bank", mon="INA228 + fuse",
               diode="Ideal diode", bus="Battery bus 2.8–3.65 V", boost="5 V boost (enable)",
               reg="3.3 V buck-boost", esp="ESP32 + sensors", pi="Pi Zero 2 W + cameras",
               ctrl="control", aux="USB-C auxiliary input"),
    "es": dict(title="Asignación de pines", signal="Señal", gpio="GPIO", use="Uso",
               dev="Dispositivo", addr="Dirección",
               note="Generado desde hardware/pins.py. No editar a mano.",
               power="Cableado de potencia", data="Cableado de señales",
               solar="Panel solar 6 V", sw="Interruptores solares", chg="Cargador",
               bank="Banco", mon="INA228 + fusible", diode="Diodo ideal",
               bus="Bus de batería 2,8–3,65 V", boost="Elevador 5 V (activable)",
               reg="Buck-boost 3,3 V", esp="ESP32 + sensores",
               pi="Pi Zero 2 W + cámaras", ctrl="control",
               aux="Entrada auxiliar USB-C"),
}


def header():
    lines = ["// Generated from hardware/pins.py. Do not edit by hand.", "#pragma once", ""]
    lines += [f"constexpr int {name} = {gpio};" for name, gpio, *_ in pins.ESP32]
    return "\n".join(lines) + "\n"


def pinout(lang):
    t, col = TXT[lang], 3 if lang == "en" else 4
    out = [f"# {t['title']}", "", t["note"], ""]
    for title, table in (("ESP32 (FireBeetle 2 ESP32-E)", pins.ESP32),
                         ("Raspberry Pi Zero 2 W (BCM)", pins.PI)):
        out += [f"## {title}", "", f"| {t['gpio']} | {t['signal']} | {t['use']} |",
                "|---:|---|---|"]
        out += [f"| {r[1]} | `{r[0]}` | {r[col]} |" for r in table]
        out.append("")
    out += ["## I2C (ESP32)", "", f"| {t['dev']} | {t['addr']} |", "|---|---|"]
    out += [f"| {r[0]} ({r[col - 1]}) | `0x{r[1]:02X}` |" for r in pins.I2C]
    return "\n".join(out) + "\n"


class Svg:
    def __init__(self, w, h, title):
        self.s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
                  f'viewBox="0 0 {w} {h}" font-family="Helvetica, Arial, sans-serif">',
                  '<rect width="100%" height="100%" fill="white"/>',
                  f'<text x="20" y="30" font-size="20" font-weight="bold">{title}</text>']

    def box(self, x, y, w, h, *lines, fill="#eef3ee"):
        self.s.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" '
                      'stroke="#234" stroke-width="1.2"/>')
        top = y + h / 2 - (len(lines) - 1) * 8 + 4
        for i, line in enumerate(lines):
            self.s.append(f'<text x="{x + w / 2}" y="{top + i * 16}" font-size="12" '
                          f'text-anchor="middle">{line}</text>')

    def wire(self, pts, color="#c0392b", label="", dash=False):
        d = "M" + " L".join(f"{x},{y}" for x, y in pts)
        extra = ' stroke-dasharray="5 4"' if dash else ""
        self.s.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"{extra}/>')
        if label:
            x, y = pts[0]
            self.s.append(f'<text x="{x + 6}" y="{y - 5}" font-size="10" '
                          f'fill="{color}">{label}</text>')

    def save(self, path):
        path.write_text("\n".join(self.s + ["</svg>"]) + "\n")


def power_diagram(lang):
    t = TXT[lang]
    g = Svg(950, 470, t["power"])
    g.box(20, 200, 110, 60, t["solar"], "INA219", fill="#dfe8f7")
    g.box(170, 200, 110, 60, t["sw"])
    for i, (letter, y) in enumerate((("A", 80), ("B", 320))):
        g.box(320, y, 110, 60, f"{t['chg']} {letter}", "bq25185")
        g.box(465, y, 110, 60, t["mon"])
        g.box(465, y + (75 if i == 0 else -75), 110, 50, f"{t['bank']} {letter}", "LiFePO4",
              fill="#fdf0d5")
        g.box(610, y, 100, 60, t["diode"], letter)
        g.wire([(280, 230), (300, 230), (300, y + 30), (320, y + 30)])
        g.wire([(430, y + 30), (465, y + 30)])
        g.wire([(520, y + 60 if i == 0 else y), (520, y + 75 if i == 0 else y - 25)])
        g.wire([(575, y + 30), (610, y + 30)])
        g.wire([(710, y + 30), (735, y + 30), (735, 230)])
    g.wire([(130, 230), (170, 230)])
    g.box(605, 205, 110, 50, t["bus"].rsplit(" ", 2)[0], " ".join(t["bus"].rsplit(" ", 2)[1:]),
          fill="#fbe3e3")
    g.wire([(735, 230), (715, 230)])
    g.box(760, 120, 125, 55, t["reg"])
    g.box(760, 200, 125, 55, t["esp"], fill="#e8e0f5")
    g.box(760, 290, 125, 55, t["boost"])
    g.box(760, 370, 125, 55, t["pi"], fill="#e8e0f5")
    g.wire([(735, 230), (745, 230), (745, 147), (760, 147)])
    g.wire([(822, 175), (822, 200)])
    g.wire([(745, 230), (745, 317), (760, 317)])
    g.wire([(822, 345), (822, 370)])
    g.wire([(885, 228), (895, 228), (895, 317), (885, 317)], "#2c6fbb", t["ctrl"], True)
    g.box(140, 360, 160, 45, t["aux"], fill="#dfe8f7")
    g.wire([(225, 360), (225, 260)])
    g.save(HERE / f"wiring_power_{lang}.svg")


def signal_diagram(lang):
    t, col = TXT[lang], 3 if lang == "en" else 4
    n = max(len(pins.ESP32), len(pins.PI))
    g = Svg(1100, 80 + n * 30 + 20, t["data"])
    for x, title, table in ((20, "ESP32", pins.ESP32), (570, "Pi Zero 2 W (BCM)", pins.PI)):
        g.box(x, 45, 510, 26, title, fill="#e8e0f5")
        for i, r in enumerate(table):
            y = 80 + i * 30
            g.box(x, y, 64, 24, f"GPIO {r[1]}")
            g.wire([(x + 64, y + 12), (x + 96, y + 12)], "#2c6fbb")
            g.s.append(f'<text x="{x + 102}" y="{y + 16}" font-size="12">{r[col]}</text>')
    g.save(HERE / f"wiring_signals_{lang}.svg")


def main():
    inc = ROOT / "firmware" / "include"
    inc.mkdir(parents=True, exist_ok=True)
    (inc / "pins.h").write_text(header())
    for lang, name in (("en", "pinout.md"), ("es", "pinout.es.md")):
        (HERE / name).write_text(pinout(lang))
        power_diagram(lang)
        signal_diagram(lang)
    print("pins.h, pinout tables and wiring diagrams written")


if __name__ == "__main__":
    main()
