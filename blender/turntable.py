"""360 degree animations of the house, assembled and coming apart.

Run:  blender -b output/blend/birdsync.blend -P blender/turntable.py -- <frames dir>

All pieces leave their place at the same time and at the same pace, and end up
spread around the centre with a clear margin between them. The camera frames a
bounding sphere, so nothing is ever cut off while it turns.
Frames are written as PNG; blender/make_gifs.py turns them into GIFs.
"""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "blender"), str(ROOT / "design")]
import build  # noqa: E402

FRAMES = Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else ROOT / "output" / "frames"
SIZE = 720
ASSEMBLED_FRAMES = 72
EXPLODE_FRAMES = 144
ELEVATION = math.radians(20)
START_AZIMUTH = math.radians(-125)   # front-left view
MARGIN = 14.0                        # free space kept around every piece, mm
SPREAD = Vector((1.75, 1.75, 1.45))  # uniform radial growth from the centre
SIDEWAYS = 0.45                      # share of the hand-set explode direction
# Pieces that travel together.
TOGETHER = {"camera_lens": "camera_module"}


def bounds(ob):
    pts = [ob.matrix_world @ v.co for v in ob.data.vertices]
    lo = Vector([min(p[i] for p in pts) for i in range(3)])
    hi = Vector([max(p[i] for p in pts) for i in range(3)])
    return lo, hi


def targets(objs):
    """Final offset of every piece: radial spread, then push apart until free."""
    explode = {p[0]: Vector(p[4]) for p in build.PARTS}
    explode.update({d[0]: Vector(d[3]) for d in build.dummies()})
    for ob in [o for o in bpy.data.objects if o.name.endswith(".001")]:
        bpy.data.objects.remove(ob)     # dummies() recreated copies; only vectors needed
    leaders = [o for o in objs if o.name not in TOGETHER]
    box = {}
    for o in leaders:
        members = [o] + [m for m in objs if TOGETHER.get(m.name) == o.name]
        lows, highs = zip(*(bounds(m) for m in members))
        lo = Vector([min(v[i] for v in lows) for i in range(3)])
        hi = Vector([max(v[i] for v in highs) for i in range(3)])
        box[o.name] = ((lo + hi) / 2, (hi - lo) / 2)
    lo = Vector([min(c[i] - h[i] for c, h in box.values()) for i in range(3)])
    hi = Vector([max(c[i] + h[i] for c, h in box.values()) for i in range(3)])
    centre = (lo + hi) / 2
    pos = {}
    for name, (c, _) in box.items():
        radial = Vector([(c[i] - centre[i]) * SPREAD[i] for i in range(3)])
        side = explode[name] * SIDEWAYS
        side.z = 0
        pos[name] = centre + radial + side
    names = sorted(pos)
    for _ in range(600):
        moved = False
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                d = pos[b] - pos[a]
                gap = [box[a][1][k] + box[b][1][k] + MARGIN - abs(d[k]) for k in range(3)]
                if min(gap) <= 0:
                    continue
                axis = gap.index(min(gap))       # cheapest way out
                sign = 1 if d[axis] >= 0 else -1
                step = (gap[axis] / 2 + 0.2) * sign * 0.6
                pos[a][axis] -= step
                pos[b][axis] += step
                moved = True
        if not moved:
            break
    offsets = {n: pos[n] - box[n][0] for n in names}
    for member, leader in TOGETHER.items():
        offsets[member] = offsets[leader]
    return offsets


def sphere(objs, offsets, factor):
    """Centre on the turning axis and radius enclosing every vertex."""
    pts = [o.matrix_world @ v.co + offsets[o.name] * factor for o in objs for v in o.data.vertices]
    zc = (min(p.z for p in pts) + max(p.z for p in pts)) / 2
    xs = (min(p.x for p in pts) + max(p.x for p in pts)) / 2
    ys = (min(p.y for p in pts) + max(p.y for p in pts)) / 2
    centre = Vector((xs, ys, zc))
    return centre, max((p - centre).length for p in pts)


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * t * (t * (t * 6 - 15) + 10)


def explode_factor(t):
    """One loop: closed, opens, stays open, closes."""
    if t < 0.42:
        return smooth((t - 0.08) / 0.34)
    return 1 - smooth((t - 0.64) / 0.30)


def main():
    FRAMES.mkdir(parents=True, exist_ok=True)
    skip = build.ALTERNATIVES
    # keep the real objects before targets() asks build for the explode vectors
    objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name not in skip]
    offsets = targets(objs)
    for o in list(bpy.data.objects):
        if o not in objs:
            bpy.data.objects.remove(o)
    cam = build.setup_render()
    sc = bpy.context.scene
    sc.render.resolution_x = sc.render.resolution_y = SIZE
    sc.display.render_aa = "11"
    closed = sphere(objs, offsets, 0)
    opened = sphere(objs, offsets, 1)

    def render(path, azimuth, factor):
        for o in objs:
            o.location = offsets[o.name] * factor
        centre = closed[0].lerp(opened[0], factor)
        # the radius changes linearly with the factor, never below what is needed
        radius = closed[1] + (opened[1] - closed[1]) * factor
        d = Vector((math.cos(azimuth) * math.cos(ELEVATION),
                    math.sin(azimuth) * math.cos(ELEVATION), math.sin(ELEVATION)))
        cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        cam.location = centre + d * 3000
        cam.data.ortho_scale = 2 * radius * 1.04
        sc.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)

    for i in range(ASSEMBLED_FRAMES):
        t = i / ASSEMBLED_FRAMES
        render(FRAMES / f"turn_{i:03d}.png", START_AZIMUTH + t * 2 * math.pi, 0)
    for i in range(EXPLODE_FRAMES):
        t = i / EXPLODE_FRAMES
        render(FRAMES / f"explode_{i:03d}.png", START_AZIMUTH + t * 2 * math.pi,
               explode_factor(t))
    for k, deg in enumerate(range(0, 360, 45)):      # still views
        render(FRAMES / f"angle_{k}_{deg:03d}.png", math.radians(-90 + deg), 0)
    render(FRAMES / "exploded_sphere.png", START_AZIMUTH, 1)

    # report that the open state really is free of overlaps
    for o in objs:
        o.location = offsets[o.name]
    bpy.context.view_layer.update()
    boxes = {o.name: bounds(o) for o in objs}
    close = [(a, b) for i, a in enumerate(sorted(boxes)) for b in sorted(boxes)[i + 1:]
             if TOGETHER.get(a) != b and TOGETHER.get(b) != a
             and all(boxes[a][0][k] < boxes[b][1][k] + 1 and boxes[b][0][k] < boxes[a][1][k] + 1
                     for k in range(3))]
    print(f"pieces {len(objs)}  open-state overlaps {len(close)} {close}")


main()
