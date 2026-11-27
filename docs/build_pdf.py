"""Builds the assembly guide in English and Spanish.

Needs reportlab, pymupdf and pillow:  make pdf
Run blender/build.py, plans/generate.py and hardware/generate.py first.
"""
import csv
import importlib.util
import io
import json
import math
import sys
from pathlib import Path
from xml.sax.saxutils import escape

import pymupdf
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, PageBreak,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parent.parent
for sub in ("design", "hardware", "software"):
    sys.path.insert(0, str(ROOT / sub))
import energy  # noqa: E402
import params as P  # noqa: E402
import pins  # noqa: E402
from birdsync import vision  # noqa: E402

# plans/generate.py shares its file name with hardware/generate.py: load by path
_spec = importlib.util.spec_from_file_location("wood_plans", ROOT / "plans" / "generate.py")
plans = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plans)

OUTPUT = {"en": ROOT / "docs" / "en" / "BirdSync_assembly_guide.pdf",
          "es": ROOT / "docs" / "es" / "BirdSync_guia_de_montaje.pdf"}
RENDERS = ROOT / "output" / "renders"
WIDTH = A4[0] - 36 * mm
GREEN = colors.HexColor("#12503a")
LINE = colors.HexColor("#d8d7ce")
ASA_G_CM3 = 1.07


def fonts():
    """Helvetica covers English and Spanish; Arial is used when installed."""
    base = Path("/System/Library/Fonts/Supplemental")
    if (base / "Arial.ttf").exists():
        pdfmetrics.registerFont(TTFont("Body", str(base / "Arial.ttf")))
        pdfmetrics.registerFont(TTFont("Bold", str(base / "Arial Bold.ttf")))
        return "Body", "Bold"
    return "Helvetica", "Helvetica-Bold"


REG, BOLD = fonts()
S = getSampleStyleSheet()
BODY = ParagraphStyle("body", parent=S["BodyText"], fontName=REG, fontSize=9.5, leading=13.2,
                      spaceAfter=5, alignment=TA_LEFT)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.6, leading=9.6, spaceAfter=0)
HEAD = ParagraphStyle("head", parent=SMALL, fontName=BOLD, textColor=colors.white)
H1 = ParagraphStyle("h1", parent=BODY, fontName=BOLD, fontSize=17, leading=21, textColor=GREEN,
                    spaceAfter=10)
H2 = ParagraphStyle("h2", parent=BODY, fontName=BOLD, fontSize=11.5, leading=15, spaceBefore=6)
CAP = ParagraphStyle("cap", parent=SMALL, textColor=colors.HexColor("#52514e"), alignment=1)
BULLET = ParagraphStyle("bullet", parent=BODY, leftIndent=13, bulletIndent=2, spaceAfter=3)


class Doc(BaseDocTemplate):
    def __init__(self, path, title, page_word):
        super().__init__(str(path), pagesize=A4, title=title, author="BirdSync",
                         leftMargin=18 * mm, rightMargin=18 * mm,
                         topMargin=16 * mm, bottomMargin=18 * mm)
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height,
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)

        def decorate(canvas, doc):
            if doc.page == 1:
                return
            canvas.setFont(REG, 7.5)
            canvas.setFillColor(colors.HexColor("#898781"))
            canvas.drawString(18 * mm, 10 * mm, title)
            canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"{page_word} {doc.page}")

        self.addPageTemplates(PageTemplate(frames=[frame], onPage=decorate))

    def afterFlowable(self, flowable):
        if getattr(flowable, "style", None) is H1:
            key = f"s{self.page}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(flowable.getPlainText(), key, 0)
            self.notify("TOCEntry", (0, flowable.getPlainText(), self.page, key))


def p(text, style=BODY):
    return Paragraph(escape(str(text)), style)


def bullets(items, numbered=False):
    return [Paragraph(escape(t), BULLET, bulletText=f"{i}." if numbered else "•")
            for i, t in enumerate(items, 1)]


def table(rows, widths, head=True):
    data = [[c if not isinstance(c, str) else p(c, HEAD if head and i == 0 else SMALL)
             for c in row] for i, row in enumerate(rows)]
    t = Table(data, colWidths=[w * WIDTH for w in widths], repeatRows=1 if head else 0)
    style = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
             ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
             ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if head:
        style.append(("BACKGROUND", (0, 0), (-1, 0), GREEN))
    t.setStyle(TableStyle(style))
    return t


def picture(source, max_w, max_h, crop=True, px=1300):
    """Flattens transparency onto white, trims margins and keeps the file small."""
    im = source if isinstance(source, PILImage.Image) else PILImage.open(source)
    im = im.convert("RGBA")
    if crop:
        box = im.getchannel("A").getbbox()
        if box:
            im = im.crop(box)
    flat = PILImage.new("RGB", im.size, "white")
    flat.paste(im, mask=im.getchannel("A"))
    flat.thumbnail((px, px))
    buf = io.BytesIO()
    flat.save(buf, "JPEG", quality=88)
    buf.seek(0)
    scale = min(max_w / flat.width, max_h / flat.height)
    return Image(buf, flat.width * scale, flat.height * scale)


def svg_image(path):
    doc = pymupdf.open(path)
    pix = doc[0].get_pixmap(dpi=170)
    return PILImage.frombytes("RGB", (pix.width, pix.height), pix.samples)


def gallery(items, cols, height):
    cells = [[picture(src, WIDTH / cols - 8, height), p(caption, CAP)] for src, caption in items]
    rows = [cells[i:i + cols] for i in range(0, len(cells), cols)]
    for row in rows:
        row += [""] * (cols - len(row))
    t = Table(rows, colWidths=[WIDTH / cols] * cols)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
                           ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
    return t


def build(lang):
    texts = json.loads((ROOT / "i18n" / f"{lang}.json").read_text())
    T, names, plan_tr = texts["pdf"], texts["parts"], texts["plans"]
    model = json.loads((ROOT / "output" / "parts.json").read_text())
    story = []

    def section(key, first=False):
        if not first:
            story.append(PageBreak())
        story.append(p(T[key], H1))

    # cover
    story += [Spacer(1, 6 * mm),
              p(T["title"], ParagraphStyle("t", parent=H1, fontSize=26, leading=31)),
              p(T["subtitle"], H2), Spacer(1, 4 * mm),
              picture(RENDERS / "assembled.png", WIDTH, 190 * mm), Spacer(1, 6 * mm),
              p(T["status"]), PageBreak()]
    toc = TableOfContents()
    toc.levelStyles = [ParagraphStyle("toc", parent=BODY, fontSize=11, leading=20)]
    story += [p(T["contents"], ParagraphStyle("c", parent=H1)), toc]

    section("s_how")
    story += [p(T["how_intro"]), table(T["how_table"], [0.14, 0.43, 0.43]), Spacer(1, 4 * mm)]
    story += bullets(T["how_list"])
    story.append(gallery([(RENDERS / "section.png", T["cap_section"]),
                          (RENDERS / "door_open.png", T["cap_open"])], 2, 100 * mm))
    story.append(p(T["heat_note"]))
    story.append(PageBreak())
    story.append(gallery([(RENDERS / "exploded.png", T["cap_exploded"])], 1, 235 * mm))

    section("s_safety")
    story += bullets(T["safety_list"])

    section("s_print")
    story += [p(T["print_intro"]), table(T["print_settings"], [0.22, 0.78]), Spacer(1, 3 * mm),
              p(T["ring_note"])]
    rows = [T["parts_head"]]
    total = 0
    for part in model["parts"]:
        qty = "1"
        if part["name"].startswith("entrance_ring"):
            qty = T["choose_one"]
        if not part["optional"]:
            total += part["volume_cm3"]
        rows.append([picture(RENDERS / f"part_{part['name']}.png", 19 * mm, 17 * mm, px=260),
                     Paragraph(f"{escape(names[part['name']])}<br/><font color='#777777'>"
                               f"{part['name']}.stl</font>", SMALL),
                     " × ".join(f"{v:g}" for v in part["size_mm"]),
                     f"{part['volume_cm3']:g} cm³", qty])
    kg = math.ceil(total * ASA_G_CM3 / 100) / 10
    story += [table(rows, [0.14, 0.40, 0.22, 0.14, 0.10]), Spacer(1, 3 * mm),
              p(T["mass_note"].format(vol=f"{total:.0f}", kg=f"{kg:g}"))]

    section("s_shop")
    story.append(p(T["shop_intro"]))
    with open(ROOT / "hardware" / "bom.csv", newline="") as f:
        bom = list(csv.DictReader(f))
    for group, label in T["groups"].items():
        rows = [T["shop_head"]] + [[r["qty"], r[f"item_{lang}"], r[f"spec_{lang}"]]
                                   for r in bom if r["group"] == group]
        story += [p(label, H2), table(rows, [0.08, 0.46, 0.46])]

    section("s_wiring")
    story += [p(T["power_intro"]),
              picture(svg_image(ROOT / "hardware" / f"wiring_power_{lang}.svg"), WIDTH,
                      110 * mm, crop=False, px=1900), Spacer(1, 3 * mm)]
    story += bullets(T["power_list"])
    col = 3 if lang == "en" else 4
    for key, rows_ in (("pins_esp", pins.ESP32), ("pins_pi", pins.PI)):
        rows = [T["pins_head"]] + [[str(r[1]), r[0], r[col]] for r in rows_]
        story += [p(T[key], H2), table(rows, [0.09, 0.27, 0.64])]
    story += [p(T["i2c_title"], H2),
              p(" · ".join(f"{r[0]} ({r[col - 1]}): 0x{r[1]:02X}" for r in pins.I2C))]

    section("s_assembly")
    story.append(p(T["assembly_intro"]))
    for i, (key, _) in enumerate(model["steps"], 1):
        title, *lines = T["steps"][key]
        block = [p(f"{i}. {title}", H2),
                 Table([[picture(RENDERS / f"step_{i:02d}_{key}.png", WIDTH * 0.42, 74 * mm),
                         bullets(lines)]], colWidths=[WIDTH * 0.45, WIDTH * 0.55],
                       style=[("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0)]),
                 Spacer(1, 3 * mm)]
        story.append(KeepTogether(block))

    section("s_wood")
    heights = dict(divider=f"{plans.DIVIDER_Z:.0f}", deck=f"{plans.NEST_Z:.0f}",
                   ceiling=f"{plans.NEST_Z + P.NEST_H + 9:.0f}")
    story += [p(T["wood_intro"])]
    story += bullets([s.format(**heights) for s in T["wood_steps"]], numbered=True)
    with open(ROOT / "plans" / "output" / lang / "cut_list.csv", newline="") as f:
        cut = list(csv.reader(f))
    story += [p(plan_tr["cutlist"], H2), table(cut, [0.20, 0.11, 0.11, 0.20, 0.06, 0.32])]
    drawings = sorted((ROOT / "plans" / "output" / lang).glob("*.svg"))
    wood_count = len(plans.pieces_wood())
    for title, group in ((None, drawings[:wood_count]), ("liner_title", drawings[wood_count:])):
        story.append(PageBreak())
        if title:
            story.append(p(T[title], H2))
        items = [(svg_image(d), plan_tr[d.stem.split("_", 1)[1]]) for d in group]
        for i in range(0, len(items), 4):
            story.append(gallery(items[i:i + 4], 2, 112 * mm))

    section("s_software")
    story += [p(T["sw_try"]), p(T["sw_pi"], H2)] + bullets(T["sw_pi_list"], numbered=True)
    story += [p(T["sw_esp"], H2)] + bullets(T["sw_esp_list"], numbered=True)
    shot = ROOT / "docs" / "images" / f"panel_{lang}.jpg"
    if shot.exists():
        story.append(gallery([(shot, T["cap_panel"])], 1, 85 * mm))

    section("s_energy")
    story += [p(T["energy_intro"]), table(T["modes"], [0.28, 0.72]), Spacer(1, 4 * mm),
              table(T["levels"], [0.18, 0.18, 0.64]), Spacer(1, 4 * mm)]
    story += bullets(T["sharing"])
    md = energy.markdown(lang).splitlines()
    story += [p(md[0].lstrip("# "), H2), p(md[2]),
              table(energy.table(lang), [0.40, 0.12, 0.16, 0.16, 0.16])]

    section("s_smart")
    story.append(p(T["smart_intro"]))
    story += bullets(T["smart_list"])
    story += [p(T["smart_phase_title"], H2), table(T["smart_phases"], [0.24, 0.40, 0.36])]
    web = texts["web"]
    rows = [T["smart_alert_head"]]
    rows += [[web[f"alert_{k}"], T["smart_alerts"][k], web[f"advice_{k}"]] for k in T["smart_alerts"]]
    story += [p(T["smart_alert_title"], H2), table(rows, [0.26, 0.38, 0.36])]
    rows = [T["smart_species_head"]]
    for s in vision.species_table():
        rows.append([s[lang], f"{s['mean']:g}", f"≥ {s['hole']}", f"{s['season'][0]}–{s['season'][1]}",
                     f"{s['incubation'][0]}–{s['incubation'][1]}", f"{s['nestling'][0]}–{s['nestling'][1]}"])
    story += [p(T["smart_species_title"], H2), table(rows, [0.30, 0.13, 0.13, 0.13, 0.15, 0.16]),
              p(T["smart_species_note"], SMALL)]

    story += [p(T["power_title"], H2)] + bullets(T["power_list"])

    section("s_place")
    story += bullets(T["place_list"])
    story += [Spacer(1, 3 * mm), table(T["care_table"], [0.22, 0.78])]

    section("s_test")
    story += bullets([f"[  ]  {x}" for x in T["test_list"]])
    story.append(gallery([(RENDERS / "assembled_back.png", T["cap_assembled"])], 1, 110 * mm))

    OUTPUT[lang].parent.mkdir(parents=True, exist_ok=True)
    Doc(OUTPUT[lang], T["title"], T["page"]).multiBuild(story)
    print("written", OUTPUT[lang].relative_to(ROOT))


if __name__ == "__main__":
    (ROOT / "docs" / "images").mkdir(parents=True, exist_ok=True)
    cover = PILImage.open(RENDERS / "assembled.png").convert("RGBA")
    cover = cover.crop(cover.getchannel("A").getbbox())
    flat = PILImage.new("RGB", cover.size, "white")          # README picture
    flat.paste(cover, mask=cover.getchannel("A"))
    flat.thumbnail((900, 900))
    flat.save(ROOT / "docs" / "images" / "assembled.jpg", quality=88)
    for language in OUTPUT:
        build(language)
