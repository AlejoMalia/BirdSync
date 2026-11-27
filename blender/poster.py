"""Renders the panels of the A3 assembly poster (toy-manual style).

Run:  blender -b output/blend/birdsync.blend -P blender/poster.py -- <out dir>

Each panel shows one assembly step in isometric view: the receiving piece in
place and the new pieces pulled out along the way they slot in. panels.json
stores where every piece landed on the picture, so docs/build_poster.py can
number the pieces and draw the fitting lines.
"""
import json
import math
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "blender"), str(ROOT / "design")]
import build  # noqa: E402

OUT = Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else ROOT / "output" / "poster"
LONG_SIDE = 1800                     # pixels
ELEVATION = math.radians(30)
FRONT_LEFT = math.radians(-135)      # isometric, entrance towards the lower left
BACK_RIGHT = math.radians(45)

COLOURS = {                          # warm, soft and easy to tell apart
    "wood": (0.86, 0.63, 0.36), "wood2": (0.66, 0.40, 0.20), "green": (0.10, 0.40, 0.25),
    "grey": (0.60, 0.65, 0.70), "dark": (0.12, 0.13, 0.15), "pcb": (0.05, 0.38, 0.30),
    "cell": (0.95, 0.68, 0.08), "metal": (0.80, 0.82, 0.85), "panel": (0.04, 0.09, 0.28),
}
SLED = ["base_lid", "battery_tray", "cell_0", "cell_1", "charger_a", "charger_b", "ina228_a",
        "ina228_b", "hx711", "boost_5v", "electronics_deck", "pi_zero_2w", "esp32"]
BODY = ["electronics_bay", "sensor_shield", "thermal_module", "vent_shutter_left",
        "vent_shutter_right", "nest_module", "door", "entrance_ring_32", "camera_hood",
        "head", "roof_left", "roof_right", "solar_panel"]


def move(names, x=0, y=0, z=0):
    return [(n, (x, y, z)) for n in names]


# (panel, [(object, pulled-out offset in mm)], context objects, camera azimuth)
PANELS = [
    ("sled", move(["base_lid"]) + move(["battery_tray"], z=70)
     + move(["cell_0", "cell_1"], z=150)
     + [("charger_a", (-130, -70, 275)), ("charger_b", (60, -75, 345)),
        ("ina228_a", (80, -45, 275)), ("ina228_b", (95, 35, 300)),
        ("hx711", (35, 95, 330)), ("boost_5v", (-55, 75, 315))], [], FRONT_LEFT),
    ("deck", move(["electronics_deck"], z=90) + [("pi_zero_2w", (0, 10, 160)),
     ("esp32", (0, -25, 175))], SLED[:10], FRONT_LEFT),
    ("bay", move(["electronics_bay"]) + move(SLED, y=-290)
     + move(["sensor_shield"], x=-110), [], FRONT_LEFT),
    ("thermal", move(["thermal_module"]) + move(["vent_shutter_left"], x=-95)
     + move(["vent_shutter_right"], x=95), [], FRONT_LEFT),
    ("scale", move(["load_cell"], z=75) + move(["nest_tray"], z=170), ["thermal_module"],
     FRONT_LEFT),
    ("nest", move(["nest_module"]) + move(["cable_guard"], y=170), [], BACK_RIGHT),
    ("door", move(["door"], y=-130) + move(["entrance_ring_32"], y=-250), ["nest_module"],
     FRONT_LEFT),
    ("outdoor_camera", move(["usb_camera"], y=-100, z=20) + move(["camera_hood"], y=-210, z=40),
     ["nest_module", "door", "entrance_ring_32"], FRONT_LEFT),
    ("ceiling", move(["ceiling_plate"]) + move(["camera_module", "camera_lens"], z=85), [],
     FRONT_LEFT),
    ("roof", move(["head"]) + move(["roof_left"], x=-60, z=130)
     + move(["roof_right"], x=60, z=130) + move(["solar_panel"], z=270), [], FRONT_LEFT),
    ("mounting", move(["cable_channel_lower", "cable_channel_upper"], y=130)
     + move(["wall_bracket_lower", "wall_bracket_upper"], y=250), BODY, BACK_RIGHT),
    # how the finished modules stack
    ("stack", move(SLED, y=-290) + move(["electronics_bay", "sensor_shield"])
     + move(["thermal_module", "vent_shutter_left", "vent_shutter_right"], z=75)
     + move(["load_cell"], z=135) + move(["nest_tray"], z=165)
     + move(["nest_module", "cable_guard"], z=300)
     + move(["door", "entrance_ring_32"], y=-130, z=300)
     + move(["usb_camera", "camera_hood"], y=-190, z=330)
     + move(["ceiling_plate", "camera_module", "camera_lens"], z=400)
     + move(["head", "roof_left", "roof_right", "solar_panel"], z=480), [], FRONT_LEFT),
    ("finished", [], BODY + ["cable_channel_lower", "cable_channel_upper",
                             "wall_bracket_lower", "wall_bracket_upper"], FRONT_LEFT),
]


def setup(colour_of):
    scene = bpy.context.scene
    cam = build.setup_render()
    shading = scene.display.shading
    shading.light = "STUDIO"
    shading.show_cavity = False           # clean shapes: no drawn edges
    shading.show_object_outline = False
    scene.render.dither_intensity = 0
    scene.display.render_aa = "32"
    scene.view_settings.exposure = 0.75
    for name, colour in colour_of.items():
        bpy.data.objects[name].color = (*colour, 1)
    return cam


def corners(ob):
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


def id_colour(i):
    """A distinct 8-bit colour per piece."""
    return [40 + 70 * (i % 4), 40 + 70 * (i // 4 % 4), 40 + 70 * (i // 16 % 4)]


def id_render(scene, objs, path):
    """Flat unique colours: tells which pixels of each piece can be seen."""
    sh = scene.display.shading
    saved = [(o, tuple(o.color)) for o in objs]
    for o in objs:
        linear = [((v / 255 + 0.055) / 1.055) ** 2.4 for v in id_colour(o["id"])]
        o.color = (*linear, 1)
    sh.light = "FLAT"
    scene.display.render_aa, exposure = "OFF", scene.view_settings.exposure
    scene.view_settings.exposure = 0
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    build.strip_png_text(path)
    sh.light = "STUDIO"
    scene.display.render_aa = "32"
    scene.view_settings.exposure = exposure
    for o, colour in saved:
        o.color = colour


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    colour_of = {p[0]: COLOURS[p[2]] for p in build.PARTS}
    # build.dummies() makes copies: read their colours, then drop the copies
    existing = set(bpy.data.objects.keys())
    for name, ob, colour, _ in build.dummies():
        colour_of[name.split(".")[0]] = COLOURS[colour]
    for ob in [o for o in bpy.data.objects if o.name not in existing]:
        bpy.data.objects.remove(ob)
    colour_of = {n: c for n, c in colour_of.items() if n in bpy.data.objects}
    cam = setup(colour_of)
    scene = bpy.context.scene
    report = {}
    for key, pulled, context, azimuth in PANELS:
        offsets = {n: Vector(o) for n, o in pulled}
        for n in context:
            offsets.setdefault(n, Vector())
        shown = [bpy.data.objects[n] for n in offsets]
        for ob in bpy.data.objects:
            if ob.type == "MESH":
                ob.hide_render = ob.name not in offsets
                ob.location = offsets.get(ob.name, Vector())
                if ob.name in colour_of:   # pieces already in place are paler
                    c = colour_of[ob.name]
                    pale = ob.name in context and key not in ("mounting", "finished")
                    ob.color = (*[v + (0.92 - v) * 0.65 if pale else v for v in c], 1)
        bpy.context.view_layer.update()
        d = Vector((math.cos(azimuth) * math.cos(ELEVATION),
                    math.sin(azimuth) * math.cos(ELEVATION), math.sin(ELEVATION)))
        q = d.to_track_quat("Z", "Y")
        inv = q.to_matrix().inverted()
        pts = [inv @ p for o in shown for p in corners(o)]
        lo = Vector([min(p[i] for p in pts) for i in range(3)])
        hi = Vector([max(p[i] for p in pts) for i in range(3)])
        mid = (lo + hi) / 2
        w, h = (hi.x - lo.x) * 1.04, (hi.y - lo.y) * 1.04
        cam.rotation_euler = q.to_euler()
        cam.location = q @ Vector((mid.x, mid.y, hi.z + 1500))
        scale = LONG_SIDE / max(w, h)
        scene.render.resolution_x, scene.render.resolution_y = round(w * scale), round(h * scale)
        cam.data.ortho_scale = max(w, h)
        bpy.context.view_layer.update()

        def project(p):
            v = world_to_camera_view(scene, cam, p)
            return [round(v.x, 4), round(1 - v.y, 4)]     # origin top left

        items = []
        for i, n in enumerate(offsets):
            bpy.data.objects[n]["id"] = i
        for n, off in offsets.items():
            ob = bpy.data.objects[n]
            world = corners(ob)
            flat = [project(p) for p in world]
            centre = sum(world, Vector()) / len(world)
            box = [min(p[0] for p in flat), min(p[1] for p in flat),
                   max(p[0] for p in flat), max(p[1] for p in flat)]
            items.append({"name": n, "box": box, "at": project(centre),
                          "home": project(centre - off), "pulled": off.length > 1,
                          "id": id_colour(ob["id"]),
                          "new": n not in context})
        path = OUT / f"{key}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        build.strip_png_text(path)
        id_render(scene, shown, OUT / f"{key}_id.png")
        report[key] = {"size": [scene.render.resolution_x, scene.render.resolution_y],
                       "items": items}
        print("panel", key, report[key]["size"], len(items))
    (OUT / "panels.json").write_text(json.dumps(report, indent=1))


main()
