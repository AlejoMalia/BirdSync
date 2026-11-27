"""Wooden-version drawings and plywood liner, generated from design/params.py.

Writes plans/output/<lang>/*.svg (1:1, millimetres), plans/output/dxf/*.dxf and
a cut list per language. Only the Python standard library is needed.

Each piece is drawn as seen from outside the house, origin at its lower left.
"""
import csv
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "design"))
import params as P  # noqa: E402

OUT = Path(__file__).resolve().parent / "output"

T = P.WOOD_T
INNER = P.WOOD_INNER
OUTER = P.WOOD_OUTER
TAN = math.tan(math.radians(P.ROOF_ANGLE))

# Height stack of the wooden carcass, from the ground up.
BASE_T = T
BAY = P.BAY_H
DIVIDER_Z = BASE_T + BAY
AIR = 12.0
DECK_Z = DIVIDER_Z + P.PLY_T + AIR
NEST_Z = DECK_Z + T                      # same datum as the printed nest module
H_FRONT = NEST_Z + P.NEST_H + P.ATTIC_LOW
H_BACK = H_FRONT + OUTER * TAN

DOOR_BOTTOM = NEST_Z + P.DOOR_BOTTOM_Z
BAND_BOTTOM = NEST_Z + P.DOOR_TOP_Z
DOOR_GAP = 2.0
DOOR_TOP = BAND_BOTTOM - DOOR_GAP
PIVOT_Z = DOOR_TOP - T                   # radius to the top corner stays < T + gap
PIVOT_FROM_FRONT = T / 2
LOCK_ABOVE = 40.0                        # lock screw above the door bottom
HOLE_Z = NEST_Z + P.HOLE_Z
DOOR_W = INNER - 2.0
ROOF_W, ROOF_D = 240.0, 215.0


def rect(w, h):
    return [(0, 0), (w, 0), (w, h), (0, h)]


def circle(x, y, d):
    return ("circle", x, y, d)


def slot(x, y, w, h):
    return ("poly", [(x - w / 2, y - h / 2), (x + w / 2, y - h / 2),
                     (x + w / 2, y + h / 2), (x - w / 2, y + h / 2)])


def load_cell_holes():
    first = -P.LOADCELL[0] / 2 + P.LOADCELL_HOLE_END
    return [circle(INNER / 2 + x, INNER / 2, 4.5)
            for x in (first, first + P.LOADCELL_HOLE_PITCH)]


def side(name, mirrored):
    """Side seen from outside; x = 0 at the front edge for the right side."""
    pts = [(0, 0), (OUTER, 0), (OUTER, H_BACK), (0, H_FRONT)]
    holes = [circle(PIVOT_FROM_FRONT, PIVOT_Z, 3.5)]
    for y in (40, OUTER / 2, OUTER - 40):
        holes.append(circle(y, NEST_Z + P.NEST_H - 20, 8))        # nest vents
        holes.append(circle(y, DIVIDER_Z + P.PLY_T + AIR / 2, 8))  # air gap vents
    if mirrored:     # left side: sensor shield wires
        holes.append(circle(OUTER / 2, BASE_T + 33, 10))
    else:            # right side: power switch and auxiliary USB-C
        holes.append(circle(OUTER / 2 - 30, BASE_T + 36, 12.2))
        holes.append(slot(OUTER / 2 + 20, BASE_T + 15, 13, 7.5))
        holes.append(circle(PIVOT_FROM_FRONT, DOOR_BOTTOM + LOCK_ABOVE, 3.5))   # door lock
    if mirrored:
        pts = [(OUTER - x, y) for x, y in pts]
        holes = [mirror(h, OUTER) for h in holes]
    return dict(key=name, t=T, mat="pine", outline=pts, holes=holes, note="n_slope")


def mirror(h, w):
    if h[0] == "circle":
        return circle(w - h[1], h[2], h[3])
    return ("poly", [(w - x, y) for x, y in h[1]])


def pieces_wood():
    mid = INNER / 2
    ceiling = [("poly", [(mid - 8.5, mid - 7), (mid + 8.5, mid - 7),
                         (mid + 8.5, mid + 10), (mid - 8.5, mid + 10)]),
               slot(mid, INNER - 6, 24, 12)]
    ceiling += [circle(mid + sx * 10.5, mid + sy * 6.25, 2.2)
                for sx in (-1, 1) for sy in (-1, 1)]
    ceiling += [circle(mid + sx * 24, mid + sy * 24, 5.2)
                for sx in (-1, 1) for sy in (-1, 1)]
    ceiling += [circle(mid + 44 + dx, mid - 30 + dy, 1.5)
                for dx in (-3, 0, 3) for dy in (-3, 0, 3)]
    door_h = DOOR_TOP - DOOR_BOTTOM
    hole_y = HOLE_Z - DOOR_BOTTOM
    door_holes = [circle(DOOR_W / 2, hole_y, P.RING_SEAT_D),
                  circle(DOOR_W / 2, hole_y + P.RING_SCREW_R, 2.5),
                  circle(DOOR_W / 2, hole_y - P.RING_SCREW_R, 2.5)]
    deck = load_cell_holes() + [circle(mid - 55, mid, 8)]
    deck += [slot(mid + x, mid + y, 30, 6) for x in (-28, 28) for y in (-34, 34)]
    divider = [slot(mid + x, mid + y, 36, 6) for x in (-28, 28) for y in (-52, 52)]
    divider.append(circle(mid - 55, mid, 8))
    return [
        side("side_left", True),
        side("side_right", False),
        dict(key="back", t=T, mat="pine", outline=rect(INNER, H_BACK),
             holes=[slot(mid, BASE_T + 60, 26, 11),
                    slot(mid, NEST_Z + P.NEST_H - 10, 26, 8)], note="n_bevel"),
        dict(key="front_band", t=T, mat="pine",
             outline=rect(INNER, H_FRONT + T * TAN - BAND_BOTTOM),
             holes=[slot(mid, 19.5, 14, 7),
                    circle(mid - 24, 20, 2.5), circle(mid + 24, 20, 2.5)], note="n_bevel"),
        dict(key="front_low", t=T, mat="pine", outline=rect(INNER, DOOR_BOTTOM - 0.5),
             holes=[], note=None),
        dict(key="door", t=T, mat="pine", outline=rect(DOOR_W, door_h),
             holes=door_holes, note="n_door"),
        dict(key="base", t=T, mat="pine", outline=rect(INNER, INNER),
             holes=[circle(mid - 24, 20, 12.5), circle(mid + 24, 20, 12.5)], note="n_base"),
        dict(key="divider", t=P.PLY_T, mat="ply", outline=rect(INNER, INNER),
             holes=divider, note=None),
        dict(key="spacer", t=AIR, mat="pine", outline=rect(INNER, AIR), holes=[],
             note="n_spacer", qty=2),
        dict(key="deck", t=T, mat="pine", outline=rect(INNER, INNER),
             holes=deck, note="n_deck"),
        dict(key="ceiling", t=P.PLY_T, mat="ply", outline=rect(INNER, INNER),
             holes=ceiling, note="n_ceiling"),
        dict(key="roof", t=T, mat="pine", outline=rect(ROOF_W, ROOF_D),
             holes=[circle(ROOF_W / 2 - 18, ROOF_D / 2 + 40, 9)], note="n_roof"),
    ]


def pieces_liner():
    """4 mm plywood liner of the printed nest module."""
    z0 = P.LIP_H
    side_w = P.INNER - P.LINER - 7.0           # leaves the door pivot bosses free
    side_h = P.NEST_H - 4.0 - z0
    vents = []
    centre = P.INNER / 2 - 7.0                 # printed centre in liner coordinates
    for y in (-18, 0, 18):
        vents.append(slot(centre + y, P.NEST_H - 20.5 - z0, 12, 3))
    back_h = P.NEST_H - 30 - z0
    door_h = P.HOLE_Z - P.RING_FLANGE_D / 2 - 4 - z0
    return [
        dict(key="liner_side", t=P.LINER, mat="ply", outline=rect(side_w, side_h),
             holes=vents, note="n_liner", qty=2),
        dict(key="liner_back", t=P.LINER, mat="ply", outline=rect(P.INNER - 0.6, back_h),
             holes=[circle(P.INNER / 2 - 0.3 + x, 142 - z0, 8.0) for x in (-60, 60)],
             note="n_liner"),
        dict(key="liner_door", t=P.LINER, mat="ply", outline=rect(P.INNER - 16, door_h),
             holes=[], note="n_liner"),
    ]


def size(piece):
    xs = [p[0] for p in piece["outline"]]
    ys = [p[1] for p in piece["outline"]]
    return max(xs) - min(xs), max(ys) - min(ys)


def svg(piece, tr):
    w, h = size(piece)
    m = 30.0
    W, Hh = max(w + 2 * m, 230.0), h + 2 * m + 30
    ox, oy = (W - w) / 2, m + 22

    def X(x):
        return ox + x

    def Y(y):
        return oy + h - y

    def path(pts):
        return "M" + " L".join(f"{X(x):.2f},{Y(y):.2f}" for x, y in pts) + " Z"

    qty = piece.get("qty", 1)
    head = (f"{tr[piece['key']]} — {tr[piece['mat']]}, "
            f"{tr['thick'].format(t=f'{piece['t']:g}')}, {tr['qty'].format(n=qty)}")
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.1f}mm" height="{Hh:.1f}mm" '
         f'viewBox="0 0 {W:.1f} {Hh:.1f}" font-family="Helvetica, Arial, sans-serif">',
         '<rect width="100%" height="100%" fill="white"/>',
         f'<text x="8" y="10" font-size="5" font-weight="bold">{head}</text>',
         f'<text x="8" y="17" font-size="3.6">{tr["scale"]}</text>']
    if piece.get("note"):
        s.append(f'<text x="8" y="23" font-size="3.6" fill="#a33">{tr[piece["note"]]}</text>')
    s.append(f'<path d="{path(piece["outline"])}" fill="#f6ead8" stroke="black" '
             'stroke-width="0.35"/>')
    labels = []
    for hole in piece["holes"]:
        if hole[0] == "circle":
            _, x, y, d = hole
            s.append(f'<circle cx="{X(x):.2f}" cy="{Y(y):.2f}" r="{d / 2:.2f}" fill="white" '
                     'stroke="black" stroke-width="0.3"/>')
            s.append(f'<path d="M{X(x) - 1.2:.2f},{Y(y):.2f}h2.4M{X(x):.2f},'
                     f'{Y(y) - 1.2:.2f}v2.4" stroke="#c00" stroke-width="0.18"/>')
            labels.append((x, y, f"Ø{d:g} ({x:.1f}, {y:.1f})"))
        else:
            pts = hole[1]
            s.append(f'<path d="{path(pts)}" fill="white" stroke="black" stroke-width="0.3"/>')
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            labels.append((cx, cy, f"{max(xs) - min(xs):g}×{max(ys) - min(ys):g} "
                                   f"({cx:.1f}, {cy:.1f})"))
    if len(labels) <= 16:              # dense patterns are read from the DXF
        for x, y, text in labels:
            s.append(f'<text x="{X(x) + 2.5:.2f}" y="{Y(y) - 2.5:.2f}" font-size="2.6" '
                     f'fill="#333">{text}</text>')
    # overall dimensions: bottom, and every distinct vertical edge
    dim = 'stroke="#1565c0" stroke-width="0.25"'
    yb = oy + h + 8
    s.append(f'<path d="M{X(0)},{yb}H{X(w)}M{X(0)},{yb - 2}v4M{X(w)},{yb - 2}v4" {dim}/>')
    s.append(f'<text x="{X(w / 2)}" y="{yb + 5}" font-size="4" text-anchor="middle" '
             f'fill="#1565c0">{w:.1f}</text>')
    xs = [p[0] for p in piece["outline"]]
    for edge, sign in ((min(xs), -1), (max(xs), 1)):
        top = max(p[1] for p in piece["outline"] if abs(p[0] - edge) < 1e-6)
        if sign > 0 and abs(top - h) < 1e-6 and len({p[1] for p in piece["outline"]}) == 2:
            continue
        xd = X(edge) + sign * 8
        s.append(f'<path d="M{xd},{Y(0)}V{Y(top)}M{xd - 2},{Y(0)}h4M{xd - 2},{Y(top)}h4" {dim}/>')
        s.append(f'<text transform="translate({xd + sign * 5},{Y(top / 2)}) rotate(-90)" '
                 f'font-size="4" text-anchor="middle" fill="#1565c0">{top:.1f}</text>')
    yb = Hh - 8
    s.append(f'<path d="M8,{yb}h100M8,{yb - 2}v4M108,{yb - 2}v4" stroke="black" '
             'stroke-width="0.4"/>')
    s.append(f'<text x="112" y="{yb + 1.5}" font-size="4">{tr["bar"]}</text></svg>')
    return "\n".join(s)


def dxf(piece):
    """Minimal ASCII DXF (R12): layer CUT, millimetres."""
    out = ["0", "SECTION", "2", "ENTITIES"]

    def line(a, b):
        out.extend(["0", "LINE", "8", "CUT", "10", f"{a[0]:.3f}", "20", f"{a[1]:.3f}",
                    "11", f"{b[0]:.3f}", "21", f"{b[1]:.3f}"])

    def poly(pts):
        for a, b in zip(pts, pts[1:] + pts[:1]):
            line(a, b)

    poly(piece["outline"])
    for h in piece["holes"]:
        if h[0] == "circle":
            out.extend(["0", "CIRCLE", "8", "CUT", "10", f"{h[1]:.3f}", "20", f"{h[2]:.3f}",
                        "40", f"{h[3] / 2:.3f}"])
        else:
            poly(h[1])
    out.extend(["0", "ENDSEC", "0", "EOF"])
    return "\n".join(out) + "\n"


def all_pieces():
    return pieces_wood() + pieces_liner()


def main():
    (OUT / "dxf").mkdir(parents=True, exist_ok=True)
    for lang in ("en", "es"):
        tr = json.loads((ROOT / "i18n" / f"{lang}.json").read_text())["plans"]
        d = OUT / lang
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "cut_list.csv", "w", newline="") as f:
            wr = csv.writer(f)
            wr.writerow([tr[k] for k in ("piece", "width", "height", "material", "count",
                                         "notes")])
            for i, p in enumerate(all_pieces(), 1):
                w, h = size(p)
                wr.writerow([tr[p["key"]], f"{w:.1f}", f"{h:.1f}",
                             f"{tr[p['mat']]} {p['t']:g} mm", p.get("qty", 1),
                             tr[p["note"]] if p.get("note") else ""])
                (d / f"{i:02d}_{p['key']}.svg").write_text(svg(p, tr))
    for i, p in enumerate(all_pieces(), 1):
        (OUT / "dxf" / f"{i:02d}_{p['key']}.dxf").write_text(dxf(p))
    print(f"{len(all_pieces())} pieces written to {OUT}")


if __name__ == "__main__":
    main()
