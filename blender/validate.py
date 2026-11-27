"""Checks the generated model.

Run:  blender -b output/blend/birdsync.blend -P blender/validate.py

Fails (exit 1) if a printed part is not watertight, does not fit the bed, is
split into loose pieces, or overlaps another part of the assembly.
"""
import itertools
import json
import sys
from pathlib import Path

import bmesh
import bpy

ROOT = Path(__file__).resolve().parent.parent
MAX_OVERLAP_MM3 = 1.0
# Alternative rings share one seat; the lens passes through the camera board.
SKIP = {"entrance_ring_28", "entrance_ring_35"}

report = json.loads((ROOT / "output" / "parts.json").read_text())
failures = []


def shells(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    seen, count = set(), 0
    for v in bm.verts:
        if v in seen:
            continue
        count += 1
        stack = [v]
        seen.add(v)
        while stack:
            cur = stack.pop()
            for e in cur.link_edges:
                o = e.other_vert(cur)
                if o not in seen:
                    seen.add(o)
                    stack.append(o)
    bm.free()
    return count


def bbox(ob):
    co = [ob.matrix_world @ v.co for v in ob.data.vertices]
    return [(min(c[i] for c in co), max(c[i] for c in co)) for i in range(3)]


def overlap_volume(a, b):
    probe = a.copy()
    probe.data = a.data.copy()
    bpy.context.scene.collection.objects.link(probe)
    mod = probe.modifiers.new("i", "BOOLEAN")
    mod.operation = "INTERSECT"
    mod.solver = "MANIFOLD"   # all meshes are verified watertight first
    mod.object = b
    dg = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(probe.evaluated_get(dg))
    bm = bmesh.new()
    bm.from_mesh(mesh)
    vol = abs(bm.calc_volume(signed=True)) if bm.faces else 0.0
    bm.free()
    bpy.data.objects.remove(probe)
    bpy.data.meshes.remove(mesh)
    return vol


printed = [p["name"] for p in report["parts"]]
for p in report["parts"]:
    if p["open_edges"]:
        failures.append(f"{p['name']}: {p['open_edges']} non-manifold edges")
    if not p["fits_bed"]:
        failures.append(f"{p['name']}: {p['size_mm']} does not fit the bed")
    n = shells(bpy.data.objects[p["name"]])
    if n != 1:
        failures.append(f"{p['name']}: {n} separate shells")

for ob in bpy.data.objects:
    ob.hide_viewport = False
objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name not in SKIP]
boxes = {o.name: bbox(o) for o in objs}
checked = 0
for a, b in itertools.combinations(objs, 2):
    if a.name not in printed and b.name not in printed:
        continue
    if any(boxes[a.name][i][1] <= boxes[b.name][i][0] or
           boxes[b.name][i][1] <= boxes[a.name][i][0] for i in range(3)):
        continue
    checked += 1
    v = overlap_volume(a, b)
    if v > MAX_OVERLAP_MM3:
        failures.append(f"overlap {a.name} / {b.name}: {v:.1f} mm3")

# Door swing: move the door group around its pivot and look for collisions.
sys.path[:0] = [str(ROOT / "blender"), str(ROOT / "design")]
import build  # noqa: E402

group = [bpy.data.objects[n] for n in build.DOOR_GROUP]
others = [o for o in objs if o.name not in build.DOOR_GROUP]
for deg in range(5, build.P.DOOR_OPEN_DEG + 1, 5):
    swing = build.door_swing(deg)
    for g in group:
        moved = g.copy()
        moved.data = g.data.copy()
        moved.data.transform(swing)
        bpy.context.scene.collection.objects.link(moved)
        bpy.context.view_layer.update()
        mb = bbox(moved)
        for o in others:
            if any(mb[i][1] <= boxes[o.name][i][0] or
                   boxes[o.name][i][1] <= mb[i][0] for i in range(3)):
                continue
            v = overlap_volume(moved, o)
            if v > MAX_OVERLAP_MM3:
                failures.append(f"door at {deg} deg: {g.name} hits {o.name} ({v:.1f} mm3)")
        bpy.data.objects.remove(moved)

print(f"checked {len(printed)} printed parts and {checked} neighbouring pairs")
for f in failures:
    print("FAIL", f)
print("RESULT:", "FAIL" if failures else "OK")
sys.exit(1 if failures else 0)
