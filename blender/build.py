"""Parametric BirdSync model.

Run:  blender -b --factory-startup -P blender/build.py [-- --no-render]

Writes output/blend/birdsync.blend, output/stl/*.stl (print orientation),
output/parts.json and output/renders/*.png.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "design"))
import params as P  # noqa: E402

OUT = ROOT / "output"
H = P.OUTER / 2
IH = P.INNER / 2
Z_BAY = P.BASE_LID_H
Z_THERMAL = Z_BAY + P.BAY_H
Z_NEST = Z_THERMAL + P.THERMAL_H
Z_HEAD = Z_NEST + P.NEST_H

COLORS = {
    "wood": (0.80, 0.62, 0.40, 1),
    "wood2": (0.72, 0.53, 0.32, 1),
    "green": (0.05, 0.22, 0.14, 1),
    "dark": (0.10, 0.11, 0.12, 1),
    "grey": (0.45, 0.47, 0.50, 1),
    "pcb": (0.03, 0.30, 0.12, 1),
    "cell": (0.05, 0.25, 0.60, 1),
    "panel": (0.02, 0.04, 0.12, 1),
    "metal": (0.60, 0.62, 0.65, 1),
    "new": (0.95, 0.35, 0.05, 1),
}


# ---------------------------------------------------------------- primitives
def _obj(name, bm):
    mesh = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    return ob


def box(x0, x1, y0, y1, z0, z1):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(x1 - x0, y1 - y0, z1 - z0), verts=bm.verts)
    bmesh.ops.translate(bm, vec=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), verts=bm.verts)
    return _obj("b", bm)


def sq(half, z0, z1):
    return box(-half, half, -half, half, z0, z1)


def cyl(d, length, center, axis="Z", seg=48):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=d / 2,
                          radius2=d / 2, depth=length)
    if isinstance(axis, Vector):
        rot = Vector((0, 0, 1)).rotation_difference(axis.normalized()).to_matrix().to_4x4()
    else:
        rot = {"Z": Matrix(), "X": Matrix.Rotation(math.pi / 2, 4, "Y"),
               "Y": Matrix.Rotation(math.pi / 2, 4, "X")}[axis]
    if rot != Matrix():
        bmesh.ops.transform(bm, matrix=rot.to_4x4(), verts=bm.verts)
    bmesh.ops.translate(bm, vec=center, verts=bm.verts)
    return _obj("c", bm)


def boolean(base, tool, op):
    mod = base.modifiers.new("m", "BOOLEAN")
    mod.operation = op
    mod.solver = "EXACT"
    mod.object = tool
    dg = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(base.evaluated_get(dg))
    base.modifiers.clear()
    old = base.data
    base.data = mesh
    bpy.data.meshes.remove(old)
    tm = tool.data
    bpy.data.objects.remove(tool)
    bpy.data.meshes.remove(tm)
    return base


def union(base, *tools):
    for t in tools:
        boolean(base, t, "UNION")
    return base


def cut(base, *tools):
    for t in tools:
        boolean(base, t, "DIFFERENCE")
    return base


def tube(half_out, half_in, z0, z1):
    return cut(sq(half_out, z0, z1), sq(half_in, z0 - 1, z1 + 1))


# ------------------------------------------------------------- joint helpers
# Screw positions of a module joint as (axis, sign, offset along the wall).
JOINT_STD = [("X", -1, 0.0), ("X", 1, 0.0), ("Y", 1, -42.0), ("Y", 1, 42.0)]
# Four-fold symmetric set so the head can be turned in 90 degree steps.
JOINT_C4 = [("X", 1, 42.0), ("Y", 1, -42.0), ("X", -1, -42.0), ("Y", -1, 42.0)]


def radial(axis, sign, off, depth, z, d, length):
    c = sign * depth
    pos = (c, off, z) if axis == "X" else (off, c, z)
    return cyl(d, length, pos, axis)


def add_lip(body, top, joint):
    """Spigot on top of a module, with thicker pads where screws bite."""
    out = IH - P.FIT
    union(body, tube(IH + 0.4, out - P.LIP_T, top - 4.0, top))
    union(body, tube(out, out - P.LIP_T, top - 0.05, top + P.LIP_H))
    for axis, sign, off in joint:
        a, b = sign * (out - P.LIP_T - 2.0), sign * (out - P.LIP_T + 0.2)
        lo, hi = min(a, b), max(a, b)
        if axis == "X":
            union(body, box(lo, hi, off - 6, off + 6, top - 4, top + P.LIP_H))
        else:
            union(body, box(off - 6, off + 6, lo, hi, top - 4, top + P.LIP_H))
    for axis, sign, off in joint:
        cut(body, radial(axis, sign, off, out - 2.0, top + P.LIP_H / 2, P.SCREW_PILOT, 7.0))
    return body


def joint_holes(body, bottom, joint):
    for axis, sign, off in joint:
        cut(body, radial(axis, sign, off, H - 2.0, bottom + P.LIP_H / 2, P.SCREW_CLEAR, 6.0))
    return body


PIVOT_Y = -H + P.PIVOT_FROM_FRONT
BAND = P.DOOR_TOP_Z + 1.0        # bottom of the fixed front band (camera hood)
DOOR_GROUP = ("door", "entrance_ring_32")


def door_swing(deg):
    pivot = Vector((0, PIVOT_Y, Z_NEST + P.PIVOT_Z))
    return (Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(-deg), 4, "X")
            @ Matrix.Translation(-pivot))


# ------------------------------------------------------------------- parts
BOSS = IH - 4.5


def corners(v):
    return [(sx * v, sy * v) for sx in (-1, 1) for sy in (-1, 1)]


def base_lid():
    lid = sq(H, 0, P.BASE_LID_H)
    ring = tube(IH - P.FIT, IH - P.FIT - 1.8, P.BASE_LID_H - 0.05, P.BASE_LID_H + 2.4)
    for x, y in corners(BOSS):
        cut(ring, box(x - 6.63, x + 6.63, y - 6.57, y + 6.57, 0, 12))
    union(lid, ring)
    for x, y in corners(BOSS):
        cut(lid, cyl(P.SCREW_CLEAR, 10, (x, y, 1)), cyl(6.43, 3.07, (x, y, 0.41), seg=40))
    for x in (-24, 24):                       # cable glands
        cut(lid, cyl(12.5, 12, (x, -34, 1)))
    for x, y in corners(40):                  # sled screws
        cut(lid, cyl(P.SCREW_CLEAR, 10, (x * 1.0, y * 0.55, 1)),
            cyl(6.4, 2.4, (x * 1.0, y * 0.55, 0.2)))
    return lid


def electronics_bay():
    z0, z1 = Z_BAY, Z_BAY + P.BAY_H
    b = tube(H, IH, z0, z1)
    for x, y in corners(BOSS):
        post = cyl(9.6, 12.0, (x, y, z0 + 8.4))     # starts above the lid ring
        sx, sy = math.copysign(1, x), math.copysign(1, y)
        web = box(min(x, x + sx * 5.0), max(x, x + sx * 5.0),
                  min(y, y + sy * 5.0), max(y, y + sy * 5.0), z0 + 2.4, z0 + 14.4)
        union(b, post, web)
        cut(b, cyl(P.SCREW_PILOT, 14, (x, y, z0 + 8)))
    add_lip(b, z1, JOINT_STD)
    cut(b, box(-13, 13, IH - 8, H + 2, z0 + 55, z0 + 66))              # to cable channel
    cut(b, cyl(12.2, 14, (H - 2, -30, z0 + 36), "X"))                  # power switch
    cut(b, box(H - 8, H + 2, 14, 27, z0 + 12, z0 + 19.5))              # auxiliary USB-C
    cut(b, box(-H - 2, -IH + 2, -6, 6, z0 + 30, z0 + 36))              # sensor shield wires
    for y in (-18, 18):
        cut(b, cyl(P.SCREW_PILOT, 12, (-H + 2, y, z0 + 62), "X"))
    for x in (-25, 25):                                                # cable channel
        cut(b, cyl(P.SCREW_PILOT, 8, (x, H - 1.5, z0 + 70), "Y"))
    for x in (-60, 60):                                                # lower wall bracket
        cut(b, cyl(P.SCREW_CLEAR, 12, (x, H - 1, z0 + 30), "Y"))
    return b


def thermal_module():
    z0 = Z_THERMAL
    t = tube(H, IH, z0, z0 + P.THERMAL_H)
    joint_holes(t, z0, JOINT_STD)
    bottom = sq(IH + 0.4, z0 + P.LIP_H + 0.1, z0 + 8.5)
    for y in (-52, 52):
        for x in (-28, 28):
            cut(bottom, box(x - 18, x + 18, y - 3, y + 3, z0, z0 + 12))
    first = -P.LOADCELL[0] / 2 + P.LOADCELL_HOLE_END
    for x in (first, first + P.LOADCELL_HOLE_PITCH):      # screwdriver access
        cut(bottom, cyl(9.0, 14, (x, 0, z0 + 7)))
    union(t, bottom)
    deck = sq(IH + 0.4, z0 + 17.0, z0 + P.THERMAL_H)
    top = z0 + P.THERMAL_H
    for y in (-34, 34):
        for x in (-28, 28):
            union(deck, box(x - 17, x + 17, y - 4.6, y + 4.6, top - 0.05, top + 4.0))
            cut(deck, box(x - 15.4, x + 15.4, y - 3, y + 3, z0 + 10, top + 8))
    # load cell pad: fixed end of the bar on the -X side
    union(deck, box(-41, -19, -8, 8, top - 0.05, top + P.SPACER_H))
    first = -P.LOADCELL[0] / 2 + P.LOADCELL_HOLE_END
    for x in (first, first + P.LOADCELL_HOLE_PITCH):
        cut(deck, cyl(4.4, 20, (x, 0, top)), cyl(8.2, 4.0, (x, 0, z0 + 17.0)))
    cut(deck, cyl(8, 12, (-55, 0, top - 1)))                            # load cell wires
    union(t, deck)
    cut(bottom := t, cyl(8, 8, (-55, 0, z0 + 7)))
    add_lip(t, top, JOINT_STD)
    for y in (-20, 20):                                                 # drain notches
        for s in (-1, 1):
            cut(t, box(s * (IH - 8) - 6, s * (IH - 8) + 6, y - 4, y + 4, top, top + 2.6))
    for s in (-1, 1):                                                   # side vents
        for y in (-26, 0, 26):
            if y == 0:
                zlo = z0 + 9.4
            else:
                zlo = z0 + 9.0
            cut(t, box(s * H - 6, s * H + 6, y - 8, y + 8, zlo, z0 + 16.4))
        for y in (-58, 58):
            cut(t, cyl(P.SCREW_PILOT, 8, (s * (H - 2), y, z0 + 12.5), "X"))
    return t


def vent_shutter(s):
    z0 = Z_THERMAL
    x0, x1 = (H + 0.05, H + 2.45) if s > 0 else (-H - 2.45, -H - 0.05)
    sh = box(x0, x1, -66, 66, z0 + 6.6, z0 + 19.4)
    for y in (-26, 0, 26):                      # open when slid to the +Y stop
        cut(sh, box(x0 - 2, x1 + 2, y - 8, y + 8, z0 + 9.4, z0 + 16.4))
    for y in (-58, 58):                         # 13 mm travel
        cut(sh, box(x0 - 2, x1 + 2, y - 8.2, y + 1.7, z0 + 10.8, z0 + 14.2))
    tab = box(x0 - (0 if s > 0 else 3), x1 + (3 if s > 0 else 0), 10, 14,
              z0 + 7.0, z0 + 19.0)
    return union(sh, tab)


def nest_module():
    z0, z1 = Z_NEST, Z_NEST + P.NEST_H
    n = tube(H, IH, z0, z1)
    cut(n, box(-IH, IH, -H - 2, -IH + 0.05, z0 + P.DOOR_BOTTOM_Z, z0 + P.DOOR_TOP_Z))
    joint_holes(n, z0, [j for j in JOINT_STD])
    add_lip(n, z1, JOINT_C4)
    cut(n, cyl(P.SCREW_CLEAR, 12, (H - 1, PIVOT_Y, z0 + P.LOCK_Z), "X"))
    # drain notches matching the thermal lip
    for y in (-20, 20):
        for s in (-1, 1):
            cut(n, box(s * H - 9, s * H + 9, y - 4, y + 4, z0 - 1, z0 + 2.6))
    # high ventilation, under the head
    for s in (-1, 1):
        for y in (-18, 0, 18):
            cut(n, box(s * H - 8, s * H + 8, y - 6, y + 6, z1 - 22, z1 - 19))
    for s in (-1, 1):                                   # door pivots
        cut(n, cyl(P.SCREW_CLEAR, 12, (s * (H - 1), PIVOT_Y, z0 + P.PIVOT_Z), "X"))
    cut(n, box(-7, 7, -H - 2, -IH + 6, z0 + BAND + 15, z0 + BAND + 22))      # outdoor camera wires
    for x in (-24, 24):
        cut(n, cyl(P.SCREW_PILOT, 12, (x, -H + 1, z0 + BAND + 19), "Y"))
    cut(n, box(-13, 13, IH - 8, H + 2, z1 - 14, z1 - 6))         # to cable channel
    for x in (-60, 60):                                          # upper wall bracket
        cut(n, cyl(P.SCREW_CLEAR, 12, (x, H - 1, z0 + 142), "Y"))
    for z in (75, 168):                                          # channel flange screws
        for x in (-25, 25):
            cut(n, cyl(P.SCREW_PILOT, 8, (x, H - 1.5, z0 + z), "Y"))
    return n


def door():
    z0 = Z_NEST
    w = P.DOOR_W / 2
    y0, y1 = -H, -H + P.WALL
    zlo, zhi = z0 + P.DOOR_BOTTOM_Z + 0.4, z0 + P.DOOR_TOP_Z - 0.4
    d = box(-w, w, y0, y1, zlo, zhi)
    hz = z0 + P.HOLE_Z
    union(d, cyl(P.RING_FLANGE_D + 2, P.RING_DEPTH - P.WALL + 0.1,
                 (0, y1 + (P.RING_DEPTH - P.WALL) / 2 - 0.05, hz), "Y", 72))
    for s in (-1, 1):                                   # pivot bosses
        xa, xb = sorted((s * (w - 7), s * w))
        union(d, box(xa, xb, y1 - 0.05, y1 + 6.0, z0 + P.PIVOT_Z - 6, z0 + P.PIVOT_Z + 5))
        cut(d, cyl(P.SCREW_PILOT, 12, (s * (w - 5), PIVOT_Y, z0 + P.PIVOT_Z), "X"))
    union(d, box(w - 7, w, y1 - 0.05, y1 + 6.0, z0 + P.LOCK_Z - 5, z0 + P.LOCK_Z + 5))
    # round the top edge around the pivot so the door never catches the fixed band
    zp = z0 + P.PIVOT_Z
    keep = box(-w - 2, w + 2, y0 - 5, y1 + 20, zlo - 5, zp)
    union(keep, cyl(2 * (zhi - zp), 2 * w + 3.7, (0, PIVOT_Y, zp), "X", 96))
    boolean(d, keep, "INTERSECT")
    # climbing ridges below the entrance (score the liner the same way)
    for k in range(9):
        z = z0 + 34 + k * 10
        union(d, box(-22, 22, y1 - 0.05, y1 + 1.2, z, z + 2.0))
    cut(d, cyl(P.RING_SEAT_D, 40, (0, y0 + 8, hz), "Y", 72))
    for dz in (-P.RING_SCREW_R, P.RING_SCREW_R):
        cut(d, cyl(P.SCREW_PILOT, 11, (0, y0 + 4, hz + dz), "Y"))
    for yb in P.BEAM_Y:                                  # beam sensor pockets
        cut(d, cyl(P.BEAM_D + 0.3, P.RING_FLANGE_D + 8, (0, y0 + yb, hz), "X"))
    lz = z0 + P.LOCK_Z                                   # side locking screw
    cut(d, cyl(P.SCREW_PILOT, 12, (w - 5, PIVOT_Y, lz), "X"))
    return d


def entrance_ring(hole):
    hz = Z_NEST + P.HOLE_Z
    y0 = -H
    r = cyl(P.RING_FLANGE_D, 3.0, (0, y0 - 1.55, hz), "Y", 72)
    union(r, cyl(P.RING_OD, P.RING_DEPTH + 0.1, (0, y0 + P.RING_DEPTH / 2 - 0.1, hz), "Y", 72))
    cut(r, cyl(hole, 60, (0, y0 + 5, hz), "Y", 72))
    for yb in P.BEAM_Y:
        cut(r, cyl(P.BEAM_D, P.RING_OD + 2, (0, y0 + yb, hz), "X"))
    for dz in (-P.RING_SCREW_R, P.RING_SCREW_R):
        cut(r, cyl(P.SCREW_CLEAR, 10, (0, y0 - 1.5, hz + dz), "Y"))
    return r


def nest_tray():
    top = Z_NEST + P.NEST_FLOOR_Z
    w = P.TRAY_W / 2
    t = sq(w, top - P.TRAY_T, top)
    union(t, tube(w, w - 2.0, top - 0.05, top + P.TRAY_RIM))
    union(t, box(14, 41, -8, 8, top - P.TRAY_T - P.SPACER_H + 0.05, top - P.TRAY_T + 0.05))
    first = P.LOADCELL[0] / 2 - P.LOADCELL_HOLE_END
    for x in (first, first - P.LOADCELL_HOLE_PITCH):
        cut(t, cyl(5.4, 30, (x, 0, top)), cyl(10, 3.0, (x, 0, top)))
    for x in range(-48, 49, 24):                 # drain holes away from the cell
        for y in (-48, -26, 26, 48):
            cut(t, cyl(4.0, 12, (x, y, top - 1)))
    return t


def ceiling_plate():
    z = Z_HEAD + P.LIP_H + 0.05
    w = IH - P.FIT - 0.2
    c = sq(w, z, z + 3.0)
    for x, y in [(sx * 10.5, sy * 6.25) for sx in (-1, 1) for sy in (-1, 1)]:
        union(c, cyl(5.0, 3.1, (x, y, z + 4.45)))
    cut(c, box(-8.5, 8.5, -7.0, 10.0, z - 2, z + 8))
    for x, y in [(sx * 10.5, sy * 6.25) for sx in (-1, 1) for sy in (-1, 1)]:
        cut(c, cyl(1.7, 10, (x, y, z + 4)))
    for x, y in corners(24):                     # 940 nm LEDs
        cut(c, cyl(5.2, 10, (x, y, z + 1)))
    for dx in (-3, 0, 3):                        # microphone holes
        for dy in (-3, 0, 3):
            cut(c, cyl(1.5, 10, (44 + dx, -30 + dy, z + 1), seg=12))
    cut(c, box(-12, 12, w - 12, w + 2, z - 2, z + 8))    # cable slot (rear)
    return c


def cable_guard():
    """Covers the cables between the ceiling slot and the rear wall hole."""
    z1 = Z_HEAD
    g = box(-17, 17, IH - 14, IH - 0.05, z1 - 28, z1 - 4.1)
    cut(g, box(-14, 14, IH - 12, IH + 2, z1 - 25.5, z1))
    for x in (-15.5, 15.5):
        cut(g, cyl(2.2, 30, (x, IH - 7, z1 - 22), "Y"))
    return g


def slope_z(y):
    return Z_HEAD + P.ATTIC_LOW + (y + H) * math.tan(math.radians(P.ROOF_ANGLE))


def roof_matrix():
    zc = Z_HEAD + (P.ATTIC_LOW + P.ATTIC_HIGH) / 2
    return Matrix.Translation((0, 0, zc)) @ Matrix.Rotation(math.radians(P.ROOF_ANGLE), 4, "X")


ROOF_SCREWS = [(sx * (IH - 4.0), sy * (IH - 4.0)) for sx in (-1, 1) for sy in (-1, 1)]


def above_slope():
    """Half space above the roof plane, used to trim the head."""
    b = box(-200, 200, -200, 200, 0, 200)
    b.data.transform(roof_matrix())
    return b


def head():
    z0 = Z_HEAD
    top = z0 + P.ATTIC_HIGH + 4
    h = tube(H, IH, z0, top)
    for x, y in ROOF_SCREWS:
        sx, sy = math.copysign(1, x), math.copysign(1, y)
        post = cyl(9.0, top - z0 - 11, (x, y, (z0 + 11 + top) / 2))
        union(h, post, box(min(x, x + sx * 4.5), max(x, x + sx * 4.5),
                           min(y, y + sy * 4.5), max(y, y + sy * 4.5), z0 + 11, top))
    cut(h, above_slope())
    joint_holes(h, z0, JOINT_C4)
    n = roof_matrix().to_3x3() @ Vector((0, 0, 1))
    for x, y in ROOF_SCREWS:
        cut(h, cyl(P.SCREW_PILOT, 26, Vector((x, y, slope_z(y))), n))
    for s in (-1, 1):                              # vents on the side walls
        for y in (-5, 15, 35):
            zc = slope_z(y) - 11
            cut(h, box(s * H - 8, s * H + 8, y - 7, y + 7, zc - 1.5, zc + 1.5))
    return h


def roof_half(side):
    hw, hd, t = P.ROOF_W / 2, P.ROOF_D / 2, P.ROOF_T
    lap = 5.0
    if side < 0:
        r = box(-hw, -lap, -hd, hd, 0, t)
        union(r, box(-lap - 0.1, lap, -hd, hd, 0, t / 2 - 0.1))
    else:
        r = box(lap + 0.2, hw, -hd, hd, 0, t)
        union(r, box(-lap + 0.2, lap + 0.3, -hd, hd, t / 2 + 0.1, t))
    pw, pd = P.PANEL[0] / 2 + 0.5, P.PANEL[1] / 2 + 0.5
    a, b = sorted((side * pw, side * hw))
    union(r, box(a, b, -hd, hd, t - 0.05, t + 2.4))
    a, b = sorted((side * 8.0, side * (pw + 0.1)))
    union(r, box(a, b, pd, hd, t - 0.05, t + 2.4))                 # top rim
    union(r, box(a, b, -hd, -pd, t - 0.05, t + 2.4))               # lower rim
    cut(r, box(side * 55 - 8, side * 55 + 8, -hd - 2, -pd + 1, t, t + 4))   # drain
    cut(r, box(a - 2, b + 2, -hd + 4, -hd + 6.5, -1, 1.4))          # drip groove
    if side < 0:
        cut(r, cyl(9, 12, (-18, 40, 1)))                            # panel wires
    inv = roof_matrix().inverted()
    n = roof_matrix().to_3x3() @ Vector((0, 0, 1))
    r.data.transform(roof_matrix())
    for x, y in ROOF_SCREWS:
        if math.copysign(1, x) == side:
            base = Vector((x, y, slope_z(y)))
            cut(r, cyl(P.SCREW_CLEAR, 16, base + n * 2, n),
                cyl(6.6, 4.0, base + n * (t + 0.2), n))
    del inv
    return r


def camera_hood():
    z0 = Z_NEST + BAND
    z1 = z0 + 38.4
    depth = 28.0
    y1 = -H - 0.05
    y0 = y1 - depth
    h = box(-19.5, 19.5, y0, y1, z0, z1)
    cut(h, box(-17.0, 17.0, y0 + 2.4, y1 + 2, z0 + 2.0, z1 - 2.4))
    zc = (z0 + z1) / 2
    for x in (-13.5, 13.5):
        for dz in (-13.5, 13.5):
            union(h, cyl(4.6, 3.1, (x, y0 + 3.9, zc + dz), "Y"))
    union(h, box(-21, 21, y0 - 6, y0 + 0.1, z1 - 2.4, z1))             # rain visor
    for x in (-24, 24):
        s = math.copysign(1, x)
        a, b = sorted((s * 19.4, s * 28.5))
        union(h, box(a, b, y1 - 3.0, y1, z0 + 13, z0 + 25))
        cut(h, cyl(P.SCREW_CLEAR, 10, (x, y1 - 1.5, Z_NEST + BAND + 19), "Y"))
    for x in (-13.5, 13.5):
        for dz in (-13.5, 13.5):
            cut(h, cyl(1.7, 6, (x, y0 + 4.5, zc + dz), "Y"))
    cut(h, cyl(14.0, 8, (0, y0 + 1, zc), "Y"))                          # lens
    cut(h, cyl(8.0, 8, (0, y0 + 12, z1 - 1)))                           # light sensor
    cut(h, cyl(3.0, 8, (0, y1 - 10, z0 + 1)))                           # condensation drain
    return h


def sensor_shield():
    z0, z1 = Z_BAY + 14, Z_BAY + 70
    x1 = -H - 0.05
    x0 = x1 - 26
    s = box(x0, x1, -24, 24, z0, z1)
    cut(s, box(x0 + 2.0, x1 + 2, -22, 22, z0 - 2, z1 - 2.4))
    for k in range(5):
        z = z0 + 6 + k * 7.5
        cut(s, box(x0 - 2, x0 + 4, -18, 18, z, z + 3.2))
        for y in (-23, 23):
            cut(s, box(x0 + 6, x1 - 7, y - 3, y + 3, z, z + 3.2))
    for y in (-18, 18):
        union(s, box(x1 - 4.0, x1, y - 5, y + 5, Z_BAY + 57, Z_BAY + 67.6))
        cut(s, cyl(P.SCREW_CLEAR, 14, (x1 - 3, y, Z_BAY + 62), "X"),
            cyl(6.6, 22, (x1 - 15, y, Z_BAY + 62), "X"))
    return s


def cable_channel(z0, z1, screws):
    y0, y1 = H + 0.05, H + 10.0
    c = box(-20, 20, y0, y1, z0, z1)
    for s in (-1, 1):
        a, b = sorted((s * 19.9, s * 30))
        union(c, box(a, b, y0, y0 + 3.0, z0, z1))
    cut(c, box(-17.6, 17.6, y0 - 2, y1 - 2.4, z0 + 2.4, z1 - 2.4))
    if z0 > 150:
        cut(c, box(-17.6, 17.6, y0 - 2, y1 - 2.4, z0 - 2, z0 + 6))
    else:
        cut(c, box(-17.6, 17.6, y0 - 2, y1 - 2.4, z1 - 6, z1 + 2))
    for z in screws:
        for x in (-25, 25):
            cut(c, cyl(P.SCREW_CLEAR, 12, (x, y0 + 1.5, z), "Y"))
    return c


CH_Z0, CH_MID = 52.0, 187.0
CH_Z1 = Z_HEAD - 2.0


def wall_bracket(z0):
    y0, y1 = H + 0.05, H + 12.0
    w = box(-100, 100, y0, y1, z0, z0 + 24)
    cut(w, box(-30.6, 30.6, y0 - 2, y0 + 10.8, z0 - 2, z0 + 26))
    zc = z0 + 12.07
    zs = Z_BAY + 30 if z0 < 150 else Z_NEST + 142
    for x in (-60, 60):
        cut(w, cyl(P.SCREW_CLEAR, 30, (x, y0 + 5, zs), "Y"), cyl(7.0, 8, (x, y1, zs), "Y"))
    for x in (-88, 88):                      # wall screws, outside the house
        cut(w, cyl(5.0, 30, (x, y0 + 5, zc), "Y"), cyl(10.0, 8, (x, y0, zc), "Y"))
    for x in (-72, 72):                      # tree strap slots
        cut(w, box(x - 2.5, x + 2.5, y0 + 3, y1 - 3.5, z0 - 2, z0 + 26))
    return w


SLED_Z = Z_BAY + 0.05
CELLS = [(-25.0, 4.0), (-25.0, 38.0)]
PILLARS = [(57, 59), (-57, 59), (57, -59), (-57, -59)]


def battery_tray():
    z = SLED_Z
    t = sq(64.0, z, z + 3.0)
    for x, y in corners(BOSS):
        cut(t, box(x - 7.5, x + 7.5, y - 7.5, y + 7.5, z - 2, z + 8))
    for cx, cy in CELLS:
        for dx in (-24, 24):
            saddle = box(cx + dx - 4, cx + dx + 4, cy - 16.8, cy + 16.8, z + 2.95, z + 13)
            cut(saddle, cyl(P.CELL_D + 0.6, 12, (cx + dx, cy, z + 3 + 1.2 + P.CELL_D / 2), "X"))
            union(t, saddle)
    for x, y in PILLARS:
        union(t, cyl(7.0, 42.1, (x, y, z + 23.95)))
        cut(t, cyl(P.SCREW_PILOT, 14, (x, y, z + 40)))
    for x, y in corners(40):
        cut(t, cyl(P.SCREW_PILOT, 10, (x * 1.0, y * 0.55, z + 1)))
    for x, y in [(-48, -40), (4, -40), (34, -20), (34, 20), (-24, -55), (24, -55)]:
        cut(t, box(x - 1.6, x + 1.6, y - 5, y + 5, z - 2, z + 6))       # zip tie slots
    return t


DECK_Z = SLED_Z + 45.05
PI_POS = (0.0, 30.0)


def electronics_deck():
    z = DECK_Z
    d = sq(63.0, z, z + 2.4)
    for x, y in PILLARS:
        union(d, cyl(8.0, 2.4, (x, y, z + 1.2)))
    for dx in (-29, 29):
        for dy in (-11.5, 11.5):
            union(d, cyl(5.6, 4.1, (PI_POS[0] + dx, PI_POS[1] + dy, z + 4.35)))
            cut(d, cyl(2.1, 14, (PI_POS[0] + dx, PI_POS[1] + dy, z + 2)))
    for y in (-37.8, -10.2):                                  # ESP32 side rails
        union(d, box(-31, 31, y - 1.0, y + 1.0, z + 2.35, z + 7.0))
    cut(d, box(-56, -42, -20, 20, z - 2, z + 5))              # cable pass
    cut(d, box(42, 56, -20, 20, z - 2, z + 5))
    for x, y in PILLARS:
        cut(d, cyl(P.SCREW_CLEAR, 12, (x, y, z + 1)))
    return d


# ---------------------------------------------------------------- assembly
def printable(ob, rot):
    """Copy of ob rotated for printing, resting on the bed at the origin."""
    mesh = ob.data.copy()
    mesh.transform(rot)
    xs = [v.co.x for v in mesh.vertices]
    ys = [v.co.y for v in mesh.vertices]
    zs = [v.co.z for v in mesh.vertices]
    mesh.transform(Matrix.Translation((-(min(xs) + max(xs)) / 2,
                                       -(min(ys) + max(ys)) / 2, -min(zs))))
    return bpy.data.objects.new(ob.name + "_print", mesh)


def R(deg, axis):
    return Matrix.Rotation(math.radians(deg), 4, axis)


FLAT = Matrix()
ROOF_FLAT = R(-P.ROOF_ANGLE, "X")

# name, builder, colour, print rotation, quantity key, explode offset
PARTS = [
    ("base_lid", base_lid, "wood2", FLAT, (0, 0, -150)),
    ("battery_tray", battery_tray, "grey", FLAT, (0, -250, -95)),
    ("electronics_deck", electronics_deck, "grey", FLAT, (0, -250, -20)),
    ("electronics_bay", electronics_bay, "wood", FLAT, (0, 0, -40)),
    ("sensor_shield", sensor_shield, "wood2", R(180, "X"), (-110, 0, -40)),
    ("thermal_module", thermal_module, "wood2", FLAT, (0, 0, 30)),
    ("vent_shutter_left", lambda: vent_shutter(-1), "green", R(-90, "Y"), (-80, 0, 30)),
    ("vent_shutter_right", lambda: vent_shutter(1), "green", R(90, "Y"), (80, 0, 30)),
    ("nest_tray", nest_tray, "grey", FLAT, (0, -240, 80)),
    ("nest_module", nest_module, "wood", FLAT, (0, 0, 120)),
    ("door", door, "wood2", R(-90, "X"), (0, -130, 120)),
    ("entrance_ring_28", lambda: entrance_ring(28), "green", R(-90, "X"), (-80, -230, 130)),
    ("entrance_ring_32", lambda: entrance_ring(32), "green", R(-90, "X"), (0, -230, 130)),
    ("entrance_ring_35", lambda: entrance_ring(35), "green", R(-90, "X"), (80, -230, 130)),
    ("cable_guard", cable_guard, "grey", R(-90, "X"), (0, 130, 215)),
    ("camera_hood", camera_hood, "green", R(-90, "X"), (0, -150, 175)),
    ("ceiling_plate", ceiling_plate, "grey", FLAT, (0, 0, 240)),
    ("head", head, "wood", FLAT, (0, 0, 330)),
    ("roof_left", lambda: roof_half(-1), "green", ROOF_FLAT, (-45, 0, 430)),
    ("roof_right", lambda: roof_half(1), "green", ROOF_FLAT, (45, 0, 430)),
    ("cable_channel_lower", lambda: cable_channel(
        CH_Z0, CH_MID - 0.1, [Z_BAY + 70, Z_NEST + 75]), "wood2", R(90, "X"), (0, 160, 20)),
    ("cable_channel_upper", lambda: cable_channel(
        CH_MID + 0.1, CH_Z1, [Z_NEST + 168]), "wood2", R(90, "X"), (0, 160, 110)),
    ("wall_bracket_lower", lambda: wall_bracket(Z_BAY + 18), "dark", R(90, "X"), (0, 240, -40)),
    ("wall_bracket_upper", lambda: wall_bracket(Z_NEST + 130), "dark", R(90, "X"), (0, 240, 120)),
]
ALTERNATIVES = {"entrance_ring_28", "entrance_ring_35"}


def dummies():
    """Bought components, used for renders and clearance checks only."""
    out = []

    def add(name, ob, color, explode):
        ob.name = name
        out.append((name, ob, color, explode))

    z = SLED_Z
    for i, (cx, cy) in enumerate(CELLS):
        add(f"cell_{i}", cyl(P.CELL_D, P.CELL_L, (cx, cy, z + 4.2 + P.CELL_D / 2), "X"),
            "cell", (0, -250, -60))
    boards = [("charger_a", (-40, -40), (40, 30, 8)), ("charger_b", (4, -40), (40, 30, 8)),
              ("ina228_a", (45, -30), (26, 23, 5)), ("ina228_b", (45, 0), (26, 23, 5)),
              ("hx711", (40, 24), (34, 21, 5)), ("boost_5v", (30, 45), (25, 18, 8))]
    for name, (x, y), (sx, sy, sz) in boards:
        add(name, box(x - sx / 2, x + sx / 2, y - sy / 2, y + sy / 2, z + 3.05, z + 3.05 + sz),
            "pcb", (0, -250, -60))
    add("pi_zero_2w", box(-32.5, 32.5, PI_POS[1] - 15, PI_POS[1] + 15,
                          DECK_Z + 6.45, DECK_Z + 11.45), "pcb", (0, -250, 20))
    add("esp32", box(-30, 30, -36.7, -11.3, DECK_Z + 2.45, DECK_Z + 10.4),
        "dark", (0, -250, 20))
    top = Z_THERMAL + P.THERMAL_H
    lx, ly, lz = P.LOADCELL
    add("load_cell", box(-lx / 2, lx / 2, -ly / 2, ly / 2, top + P.SPACER_H + 0.02,
                         top + P.SPACER_H + lz - 0.02), "metal", (0, -240, 55))
    cz = Z_HEAD + P.LIP_H + 3.05 + 6.05
    add("camera_module", box(-12.5, 12.5, -8.5, 15.4, cz, cz + 1.2), "pcb", (0, 0, 270))
    add("camera_lens", box(-6, 6, -4.5, 7.5, cz - 7.0, cz - 0.01), "dark", (0, 0, 270))
    hy = -H - 28.05 + 5.5
    zc = Z_NEST + BAND + 19.2
    add("usb_camera", box(-16, 16, hy, hy + 8, zc - 16, zc + 16), "pcb", (0, -150, 175))
    pw, pd, pt = P.PANEL
    panel = box(-pw / 2, pw / 2, -pd / 2, pd / 2, P.ROOF_T + 0.05, P.ROOF_T + pt)
    panel.data.transform(roof_matrix())
    add("solar_panel", panel, "panel", (0, 0, 520))
    return out


STEPS = [
    ("sled", ["battery_tray", "cell_0", "cell_1", "charger_a", "charger_b", "ina228_a",
              "ina228_b", "hx711", "boost_5v", "base_lid"]),
    ("deck", ["electronics_deck", "pi_zero_2w", "esp32"]),
    ("bay", ["electronics_bay", "sensor_shield"]),
    ("thermal", ["thermal_module", "vent_shutter_left", "vent_shutter_right"]),
    ("scale", ["load_cell", "nest_tray"]),
    ("nest", ["nest_module", "cable_guard"]),
    ("door", ["door", "entrance_ring_32"]),
    ("outdoor_camera", ["usb_camera", "camera_hood"]),
    ("ceiling", ["ceiling_plate", "camera_module", "camera_lens"]),
    ("roof", ["head", "roof_left", "roof_right", "solar_panel"]),
    ("mounting", ["cable_channel_lower", "cable_channel_upper",
                  "wall_bracket_lower", "wall_bracket_upper"]),
]


def mesh_stats(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    open_edges = sum(1 for e in bm.edges if not e.is_manifold)
    vol = bm.calc_volume(signed=True)
    bm.free()
    return open_edges, vol


def strip_png_text(path):
    """Blender writes the local file path into PNG text chunks: remove them."""
    data = path.read_bytes()
    out, i = [data[:8]], 8
    while i < len(data):
        size = 12 + int.from_bytes(data[i:i + 4], "big")
        if data[i + 4:i + 8] not in (b"tEXt", b"zTXt", b"iTXt"):
            out.append(data[i:i + size])
        i += size
    path.write_bytes(b"".join(out))


def scrub_home(path):
    """Keeps the author's home folder out of the published .blend file."""
    data = path.read_bytes()
    home = str(Path.home()).encode()
    path.write_bytes(data.replace(home, (b"/home/user" + b"_" * len(home))[:len(home)]))


def setup_render():
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light = "STUDIO"
    sh.color_type = "OBJECT"
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.show_object_outline = True
    sh.object_outline_color = (0.05, 0.05, 0.05)
    sh.show_shadows = False
    sc.display.render_aa = "16"
    sc.render.film_transparent = True
    sc.view_settings.view_transform = "Standard"
    sc.render.image_settings.color_mode = "RGBA"
    cam = bpy.data.cameras.new("cam")
    cam.type = "ORTHO"
    cam.clip_end = 10000
    co = bpy.data.objects.new("cam", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    return co


def shot(cam, objs, name, direction, size=(1600, 1600), margin=1.08):
    sc = bpy.context.scene
    d = Vector(direction).normalized()
    q = d.to_track_quat("Z", "Y")
    inv = q.to_matrix().inverted()
    pts = [inv @ (o.matrix_world @ v.co) for o in objs for v in o.data.vertices]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    centre = (lo + hi) / 2
    cam.rotation_euler = q.to_euler()
    cam.location = q @ Vector((centre.x, centre.y, hi.z + 1500))
    w, h = hi.x - lo.x, hi.y - lo.y
    sc.render.resolution_x, sc.render.resolution_y = size
    aspect = size[0] / size[1]
    if aspect >= 1:
        cam.data.ortho_scale = max(w, h * aspect) * margin
    else:
        cam.data.ortho_scale = max(h, w / aspect) * margin
    visible = set(objs)
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = o not in visible
    sc.render.filepath = str(OUT / "renders" / name)
    bpy.ops.render.render(write_still=True)
    strip_png_text(OUT / "renders" / name)


def main():
    render = "--no-render" not in sys.argv
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for sub in ("stl", "blend", "renders"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)
    for old in (OUT / "stl").glob("*.stl"):
        old.unlink()
    if render:
        for old in (OUT / "renders").glob("*.png"):
            old.unlink()

    objs, offsets, colors, report = {}, {}, {}, []
    parts_col = bpy.context.scene.collection
    for name, builder, color, rot, explode in PARTS:
        ob = builder()
        ob.name = name
        ob.color = COLORS[color]
        objs[name], offsets[name], colors[name] = ob, Vector(explode), COLORS[color]
        pr = printable(ob, rot)
        parts_col.objects.link(pr)
        open_edges, vol = mesh_stats(pr)
        dims = [round(d, 1) for d in pr.dimensions] if False else None
        co = [v.co for v in pr.data.vertices]
        dims = [round(max(c[i] for c in co) - min(c[i] for c in co), 1) for i in range(3)]
        report.append({
            "name": name, "size_mm": dims, "volume_cm3": round(vol / 1000, 1),
            "open_edges": open_edges, "fits_bed": all(d <= b for d, b in zip(dims, P.BED)),
            "optional": name in ALTERNATIVES,
        })
        bpy.ops.object.select_all(action="DESELECT")
        pr.select_set(True)
        bpy.context.view_layer.objects.active = pr
        bpy.ops.wm.stl_export(filepath=str(OUT / "stl" / f"{name}.stl"),
                              export_selected_objects=True)
        mesh = pr.data
        bpy.data.objects.remove(pr)
        bpy.data.meshes.remove(mesh)
        print(f"built {name:22s} {dims} open={open_edges}")

    for name, ob, color, explode in dummies():
        ob.color = COLORS[color]
        objs[name], offsets[name], colors[name] = ob, Vector(explode), COLORS[color]

    (OUT / "parts.json").write_text(json.dumps(
        {"parts": report, "steps": STEPS, "total_height_mm": round(P.TOTAL_H, 1),
         "door_open_deg": P.DOOR_OPEN_DEG}, indent=1))

    # Collections make the .blend easy to browse.
    printed = bpy.data.collections.new("Printed parts")
    bought = bpy.data.collections.new("Bought components (reference only)")
    for col in (printed, bought):
        parts_col.children.link(col)
    names = {p[0] for p in PARTS}
    for name, ob in objs.items():
        parts_col.objects.unlink(ob)
        (printed if name in names else bought).objects.link(ob)
        if name in ALTERNATIVES:
            ob.hide_viewport = True

    cam = setup_render()
    blend = OUT / "blend" / "birdsync.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=False, relative_remap=True)
    scrub_home(blend)
    if not render:
        return

    shown = [o for n, o in objs.items() if n not in ALTERNATIVES]
    front = (-0.75, -1.0, 0.45)
    shot(cam, shown, "assembled.png", front)
    shot(cam, shown, "assembled_back.png", (0.8, 1.0, 0.45))
    shot(cam, shown, "view_front.png", (0, -1, 0))
    shot(cam, shown, "view_side.png", (1, 0, 0))

    # door open, pivoting about its screws
    swing = door_swing(55)
    for n in DOOR_GROUP:
        objs[n].matrix_world = swing
    bpy.context.view_layer.update()
    shot(cam, shown, "door_open.png", (-0.85, -1.0, 0.35))
    for n in DOOR_GROUP:
        objs[n].matrix_world = Matrix()

    # cut-away: left halves removed
    copies = []
    for o in shown:
        c = o.copy()
        c.data = o.data.copy()
        parts_col.objects.link(c)
        bpy.context.view_layer.update()
        if any(v.co.x < 0.5 for v in c.data.vertices):
            cut(c, box(-300, 0.5, -300, 300, -100, 800))
        if len(c.data.vertices):
            copies.append(c)
        c.color = o.color
    shot(cam, copies, "section.png", (-1.0, -0.12, 0.08), (1300, 1600))
    for c in copies:
        bpy.data.objects.remove(c)

    for n, o in objs.items():
        o.location = offsets[n]
    bpy.context.view_layer.update()
    shot(cam, shown, "exploded.png", (-1.0, -0.62, 0.35), (1800, 1900), 1.03)
    for o in objs.values():
        o.location = (0, 0, 0)
    bpy.context.view_layer.update()

    done = []
    for i, (key, added) in enumerate(STEPS, 1):
        for n in added:
            objs[n].color = COLORS["new"]
            done.append(objs[n])
        if key == "sled":
            view = (-0.6, -1.0, 0.9)
        elif key in ("deck", "scale"):
            view = (-0.7, -1.0, 0.8)
        elif key == "mounting":
            view = (0.8, 1.0, 0.45)
        elif key == "ceiling":
            view = (-0.6, -0.8, 1.0)
        else:
            view = front
        shot(cam, done, f"step_{i:02d}_{key}.png", view, (1200, 1200))
        for n in added:
            objs[n].color = colors[n]

    for name, *_ in PARTS:
        shot(cam, [objs[name]], f"part_{name}.png", (-0.8, -1.0, 0.7), (600, 600), 1.12)


if __name__ == "__main__":
    main()
