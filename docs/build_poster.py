"""Composes the bilingual (English/Spanish) A3 assembly poster from the panels of blender/poster.py.

Run after the Blender step: see `make poster`.
"""
import io
import json
import sys
from pathlib import Path

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas as pdfcanvas

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "docs"))
import build_pdf  # noqa: E402  (fonts)

PANELS = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "output" / "poster"
OUTPUT = ROOT / "docs" / "BirdSync_assembly_plan_A3_en_es.pdf"
PAGE_W, PAGE_H = landscape(A3)
BACKGROUND = colors.HexColor("#cfdeea")
CARD = colors.HexColor("#dde9f2")
INK = colors.HexColor("#10222f")
ACCENT = colors.HexColor("#12503a")
FIT = colors.HexColor("#c8391b")
SOFT = colors.HexColor("#5b7385")
SECOND = colors.HexColor("#4d6575")      # Spanish line under the English one
MARGIN = 8 * mm
HEADER = 20 * mm

# page layouts: (panel, left, top, width, height) in shares of the drawing area
PAGES = [
    [("sled", 0.00, 0, 0.24, 1), ("deck", 0.24, 0, 0.24, 1),
     ("bay", 0.48, 0, 0.52, 0.5), ("thermal", 0.48, 0.5, 0.28, 0.5),
     ("scale", 0.76, 0.5, 0.24, 0.5)],
    [("nest", 0.00, 0, 0.32, 0.5), ("door", 0.32, 0, 0.30, 0.5),
     ("outdoor_camera", 0.62, 0, 0.38, 0.5), ("ceiling", 0.00, 0.5, 0.35, 0.5),
     ("roof", 0.35, 0.5, 0.30, 0.5), ("mounting", 0.65, 0.5, 0.35, 0.5)],
    [("stack", 0.00, 0, 0.35, 1), ("finished", 0.35, 0, 0.30, 1)],
]
# objects that share a number
SAME = {"cell_0": "cells", "cell_1": "cells", "charger_a": "charger", "charger_b": "charger",
        "ina228_a": "ina228", "ina228_b": "ina228", "camera_lens": "camera_module"}


def codes(model):
    """P01… printed parts (in model order), C01… bought components."""
    out = {p["name"]: f"P{i:02d}" for i, p in enumerate(model["parts"], 1)}
    bought = []
    for _, added in model["steps"]:
        for name in added:
            key = SAME.get(name, name)
            if key not in out and key not in bought:
                bought.append(key)
    out.update({key: f"C{i:02d}" for i, key in enumerate(bought, 1)})
    return out


def visible_points(key, items):
    """For every piece, a visible pixel near the middle of what can be seen of it."""
    im = Image.open(PANELS / f"{key}_id.png").convert("RGBA")
    pixels = {i["name"]: [] for i in items}
    wanted = [(i["name"], i["id"]) for i in items]
    step = 6
    data = im.load()
    for y in range(0, im.height, step):
        for x in range(0, im.width, step):
            r, g, b, a = data[x, y]
            if a < 255:
                continue
            for name, (ir, ig, ib) in wanted:
                if abs(r - ir) < 20 and abs(g - ig) < 20 and abs(b - ib) < 20:
                    pixels[name].append((x, y))
                    break
    out = {}
    for name, found in pixels.items():
        if found:
            mx = sum(p[0] for p in found) / len(found)
            my = sum(p[1] for p in found) / len(found)
            x, y = min(found, key=lambda p: (p[0] - mx) ** 2 + (p[1] - my) ** 2)
            out[name] = (x / im.width, y / im.height, len(found))
    return out


def overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def place_labels(c, items, code_of, to_page, points, bounds):
    """A number tag near every piece, tied to a visible point of it by a leader."""
    boxes = {it["name"]: (*to_page(it["box"][0], it["box"][3]),
                          *to_page(it["box"][2], it["box"][1])) for it in items}
    anchors = {n: to_page(u, v) for n, (u, v, _) in points.items()}
    groups = {}
    for it in items:
        if it["new"]:
            groups.setdefault(SAME.get(it["name"], it["name"]), []).append(it["name"])
    placed, leaders = [], []
    for group, members in sorted(groups.items(),
                                 key=lambda kv: -max(boxes[n][3] for n in kv[1])):
        seen = [n for n in members if n in anchors]
        if seen:
            name = max(seen, key=lambda n: points[n][2])
        else:       # hidden behind others in this view: point at where it sits
            name = members[0]
            anchors[name] = to_page(*next(i["at"] for i in items if i["name"] == name))
        count = 1 if group == "camera_module" else len(members)
        text = code_of[group] + (f"  ×{count}" if count > 1 else "")
        w = pdfmetrics.stringWidth(text, build_pdf.BOLD, 9) + 9
        h = 13
        ax, ay = anchors[name]
        x0, y0, x1, y1 = boxes[name]
        best = None
        for gap in (6, 14, 24, 38, 56, 80, 110):
            for x, y in ((x1 + gap, ay - h / 2), (x0 - gap - w, ay - h / 2),
                         (ax - w / 2, y1 + gap), (ax - w / 2, y0 - gap - h),
                         (x1 + gap, ay + 12), (x0 - gap - w, ay + 12),
                         (x1 + gap, ay - 24), (x0 - gap - w, ay - 24)):
                tag = (x, y, x + w, y + h)
                if (x < bounds[0] or y < bounds[1] or x + w > bounds[2] or y + h > bounds[3]
                        or any(overlaps(tag, o) for o in placed)):
                    continue
                cover = sum(max(0, min(tag[2], b[2]) - max(tag[0], b[0]))
                            * max(0, min(tag[3], b[3]) - max(tag[1], b[1]))
                            for b in boxes.values())
                reach = ((x + w / 2 - ax) ** 2 + (y + h / 2 - ay) ** 2) ** 0.5
                crossed = sum(overlaps(tag, (min(p[0], q[0]), min(p[1], q[1]),
                                             max(p[0], q[0]), max(p[1], q[1])))
                              and abs(p[1] - q[1]) < 8 for p, q in leaders)
                score = cover * 0.5 + reach * 3 + crossed * 200
                if best is None or score < best[0]:
                    best = (score, tag)
        if best is None:
            raise RuntimeError(f"no room for the tag of {group}")
        tag = best[1]
        placed.append(tag)
        tx, ty = (tag[0] + tag[2]) / 2, (tag[1] + tag[3]) / 2
        leaders.append(((tx, ty), (ax, ay)))
    for (tag, (start, end)) in zip(placed, leaders):
        c.setStrokeColor(SOFT)
        c.setLineWidth(0.5)
        c.line(*start, *end)
        c.setFillColor(INK)
        c.circle(*end, 1.6, fill=1, stroke=0)
    for tag, (group, _) in zip(placed, sorted(groups.items(), key=lambda kv: -max(boxes[n][3] for n in kv[1]))):
        count = 1 if group == "camera_module" else len(groups[group])
        text = code_of[group] + (f"  ×{count}" if count > 1 else "")
        c.setFillColor(colors.white)
        c.roundRect(tag[0], tag[1], tag[2] - tag[0], tag[3] - tag[1], 6, fill=1, stroke=0)
        c.setFillColor(INK)
        c.setFont(build_pdf.BOLD, 9)
        c.drawCentredString((tag[0] + tag[2]) / 2, tag[1] + 3.5, text)


def arrow(c, start, end):
    """Dashed fitting line from a pulled-out piece to where it goes."""
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = (dx * dx + dy * dy) ** 0.5
    if length < 8:
        return
    ux, uy = dx / length, dy / length
    c.setStrokeColor(FIT)
    c.setFillColor(FIT)
    c.setLineWidth(1.1)
    c.setDash(4, 3)
    c.line(*start, *end)
    c.setDash()
    head = c.beginPath()
    head.moveTo(*end)
    head.lineTo(end[0] - ux * 8 - uy * 3.5, end[1] - uy * 8 + ux * 3.5)
    head.lineTo(end[0] - ux * 8 + uy * 3.5, end[1] - uy * 8 - ux * 3.5)
    head.close()
    c.drawPath(head, fill=1, stroke=0)


def panel(c, key, rect, data, code_of, titles, number):
    x, y, w, h = rect
    c.setFillColor(CARD)
    c.roundRect(x, y, w, h, 10, fill=1, stroke=0)
    c.setFillColor(ACCENT)
    c.circle(x + 15, y + h - 15, 10, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(build_pdf.BOLD, 11)
    c.drawCentredString(x + 15, y + h - 19, number)
    c.setFillColor(INK)
    c.setFont(build_pdf.BOLD, 11)
    c.drawString(x + 30, y + h - 15, titles[0])
    c.setFillColor(SECOND)
    c.setFont(build_pdf.REG, 9.5)
    c.drawString(x + 30, y + h - 27, titles[1])

    iw, ih = data["size"]
    area = (x + 26, y + 18, x + w - 26, y + h - 48)
    scale = min((area[2] - area[0]) / iw, (area[3] - area[1]) / ih)
    dw, dh = iw * scale, ih * scale
    ox, oy = (area[0] + area[2] - dw) / 2, (area[1] + area[3] - dh) / 2

    def to_page(u, v):
        return ox + u * dw, oy + (1 - v) * dh

    for it in data["items"]:            # under the picture: visible only in the gaps
        if it["pulled"] and it["new"] and it["name"] != "camera_lens":
            if key in ("bay", "stack") and it["name"] in SLED_FOLLOWERS:
                continue
            arrow(c, to_page(*it["at"]), to_page(*it["home"]))
    buf = io.BytesIO()
    Image.open(PANELS / f"{key}.png").save(buf, "PNG", optimize=True)
    buf.seek(0)
    c.drawImage(ImageReader(buf), ox, oy, dw, dh, mask="auto")
    items = data["items"]
    if key in ("bay", "stack"):         # the finished sled keeps only one tag
        items = [dict(i, new=i["new"] and i["name"] not in SLED_FOLLOWERS) for i in items]
    if key != "finished":
        place_labels(c, items, code_of, to_page, visible_points(key, data["items"]),
                     (x + 4, y + 4, x + w - 4, y + h - 36))


SLED_FOLLOWERS = {"battery_tray", "cell_0", "cell_1", "charger_a", "charger_b", "ina228_a",
                  "ina228_b", "hx711", "boost_5v", "electronics_deck", "pi_zero_2w", "esp32"}


def legend(c, rect, code_of, texts, model):
    """Parts list, English name first and Spanish after it."""
    x, y, w, h = rect
    en, es = texts["en"], texts["es"]
    c.setFillColor(colors.white)
    c.roundRect(x, y, w, h, 10, fill=1, stroke=0)

    def both(top, size, key, colour=INK):
        c.setFillColor(colour)
        c.setFont(build_pdf.BOLD, size)
        c.drawString(x + 10, top, f"{en['poster'][key]} · {es['poster'][key]}")

    both(y + h - 20, 13, "parts")
    qty = {}
    for _, added in model["steps"]:
        for n in added:
            if n != "camera_lens":
                qty[SAME.get(n, n)] = qty.get(SAME.get(n, n), 0) + 1
    rows = sorted(code_of.items(), key=lambda kv: (kv[1][0] != "P", kv[1]))
    line = (h - 125) / len(rows)
    top = y + h - 30
    kind = None
    for key, code in rows:
        if code[0] != kind:
            kind = code[0]
            top -= 13
            both(top, 9, "printed" if kind == "P" else "bought", ACCENT)
            top -= 1
        top -= line * 0.98
        c.setFillColor(INK)
        c.setFont(build_pdf.BOLD, 8)
        c.drawString(x + 10, top, code)
        first, second = (t["parts"].get(key) or t["poster"]["bought_names"][key]
                         for t in (en, es))
        count = qty.get(key, 0)
        if key.startswith("entrance_ring"):
            extra = " *"
        else:
            extra = f"  ×{count}" if count > 1 else ""
        size = 8.0
        full = pdfmetrics.stringWidth(first + extra + " · " + second, build_pdf.REG, size)
        size = min(size, size * (w - 46) / full)
        c.setFont(build_pdf.REG, size)
        c.drawString(x + 36, top, first + extra)
        c.setFillColor(SECOND)
        c.drawString(x + 36 + pdfmetrics.stringWidth(first + extra, build_pdf.REG, size), top,
                     " · " + second)
    c.setDash(4, 3)
    c.setStrokeColor(FIT)
    c.line(x + 10, y + 36, x + 30, y + 36)
    c.setDash()
    c.setFont(build_pdf.REG, 7.8)
    for i, t in enumerate((en, es)):
        c.setFillColor(INK if i == 0 else SECOND)
        c.drawString(x + 36, y + 34 - i * 9, f"{t['poster']['fit_line']}  ·  * {t['poster']['choose']}")
        c.drawString(x + 10, y + 15 - i * 9, t["poster"]["pale"])


def build():
    texts = {lang: json.loads((ROOT / "i18n" / f"{lang}.json").read_text())
             for lang in ("en", "es")}
    en, es = texts["en"], texts["es"]
    model = json.loads((ROOT / "output" / "parts.json").read_text())
    data = json.loads((PANELS / "panels.json").read_text())
    code_of = codes(model)
    order = [key for key, _ in model["steps"]]
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    c = pdfcanvas.Canvas(str(OUTPUT), pagesize=(PAGE_W, PAGE_H))
    c.setTitle(f"{en['poster']['title']} · {es['poster']['title']}")
    for number, layout in enumerate(PAGES, 1):
        c.setFillColor(BACKGROUND)
        c.rect(0, 0, PAGE_W, PAGE_H, fill=1, stroke=0)
        c.setFillColor(ACCENT)
        c.setFont(build_pdf.BOLD, 26)
        c.drawString(MARGIN, PAGE_H - MARGIN - 24, "BirdSync")
        for i, t in enumerate((en, es)):
            c.setFillColor(INK if i == 0 else SECOND)
            c.setFont(build_pdf.BOLD if i == 0 else build_pdf.REG, 13 if i == 0 else 11)
            c.drawString(MARGIN + 130, PAGE_H - MARGIN - 13 - i * 15,
                         f"{t['poster']['title']} · {t['poster']['pages'][number - 1]}")
        c.setFillColor(INK)
        c.setFont(build_pdf.REG, 10)
        c.drawRightString(PAGE_W - MARGIN, PAGE_H - MARGIN - 19,
                          f"{en['poster']['sheet']} · {es['poster']['sheet']}  "
                          f"{number} / {len(PAGES)} · A3")
        width, height = PAGE_W - 2 * MARGIN, PAGE_H - 2 * MARGIN - HEADER
        for key, left, top, w, h in layout:
            rect = (MARGIN + left * width + 2, MARGIN + (1 - top - h) * height + 2,
                    w * width - 4, h * height - 4)
            titles = [t["pdf"]["steps"][key][0] if key in t["pdf"]["steps"] else t["poster"][key]
                      for t in (en, es)]
            label = str(order.index(key) + 1) if key in order else en["poster"]["marks"][key]
            panel(c, key, rect, data[key], code_of, titles, label)
        if number == len(PAGES):
            legend(c, (MARGIN + 0.65 * width + 2, MARGIN + 2, 0.35 * width - 4, height - 4),
                   code_of, texts, model)
        c.showPage()
    c.save()
    print("written", OUTPUT.relative_to(ROOT))


if __name__ == "__main__":
    build_pdf.fonts()
    build()
