# Blender (headless): build a ready-to-open park.blend from a stadiumexport.py folder.
#   blender -b --factory-startup --python tools/blender/build_park_blend.py -- "<park folder>" [<park folder> ...]
# Collections: "Can go back - reshape" (green), "Can go back - move only" (orange), "Reference only" (grey),
# "Effects" (hidden), "Collision" (wireframe; home-run trigger pink). Each object keeps its game name and carries
# custom properties (game_mesh / game_shape, send_back, why) from pieces.json. Textures stay as relative paths to
# textures/ next to the .blend. A "READ ME" text block explains how pieces go back into the game.
import json
import os
import sys

import bpy
import mathutils

COLL = [("edit", "Can go back - reshape", (0.25, 0.8, 0.3, 1)),
        ("move", "Can go back - move only", (1.0, 0.6, 0.1, 1)),
        ("reference", "Reference only", (0.6, 0.6, 0.6, 1))]

README = """SMB4 reference park: {park}

Collections (Outliner, top right; click the eye to show/hide, the checkbox to exclude):
- Can go back - reshape (green): edit freely, then File > Export > Wavefront (.obj) with "Selection Only",
  Forward -Z / Up Y (Blender's default), and point a smb4mm "mesh" step at it ("mesh": the object's game_mesh).
  Pieces with several materials are several game parts: export one OBJ per material ("segment" in the step).
  Up to 65,535 vertices per part. Also: mesh_place (move/turn), mesh_hide / mesh_cut, texture.
- Can go back - move only (orange): placed several times or too big to rebuild: mesh_place / mesh_hide only.
- Reference only (grey): prefab props (cars, boats, birds, flags) and effects: cannot go back yet.
- Effects (hidden): glows, light beams, helper planes; drawn faintly or not at all in game.
- Collision (wireframe): the invisible walls, foul poles, ground; pink = home-run trigger (P_Homerun).
  Reshape with a smb4mm "physics_shape" step ("shape": the object's game_shape); it must keep the same
  vertex and triangle counts. Fence distances: the "fence" step.

Object properties (N panel > Item, or Object Properties > Custom Properties): game_mesh / game_shape,
send_back, why.
Units: metres. Home plate at the origin, 1B line +X, 3B line +Y, up +Z.
Sharing: a mod you share must be your own geometry: smb4mm check refuses a piece that is still mostly the
original (half or more of its points unchanged). This file is the game's own art: keep it private.
Guide: knowledge-base/stadium/reference_export.md and mod-manager/mod_json_reference.md in the project.
"""


def import_obj(path):
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def collection(name, parent=None):
    c = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(c)
    return c


def move_to(ob, coll):
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    coll.objects.link(ob)


def build(folder):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    info = json.load(open(os.path.join(folder, "pieces.json"), encoding="utf-8"))
    by_name = {p["object"]: p for p in info["pieces"]}
    colls = {k: collection(n) for k, n, _ in COLL}
    colour = {k: c for k, _, c in COLL}
    fx_coll = collection("Effects")
    col_coll = collection("Collision")
    visual = sorted(f for f in os.listdir(folder) if f.startswith("visual") and f.endswith(".obj"))
    for f in visual:
        for ob in import_obj(os.path.join(folder, f)):
            p = by_name.get(ob.name)
            k = p["send_back"] if p else "reference"
            move_to(ob, colls[k])
            ob.color = colour[k]
            if p:
                ob["game_mesh"], ob["send_back"], ob["why"] = p["mesh"], p["send_back"], p["why"]
                ob["game_cluster"] = p["cluster"]
    if os.path.exists(os.path.join(folder, "effects.obj")):
        for ob in import_obj(os.path.join(folder, "effects.obj")):
            move_to(ob, fx_coll)
            p = by_name.get(ob.name)
            ob["send_back"], ob["why"] = "reference", "effect (glow / light beam / helper plane)"
            if p:
                ob["game_mesh"] = p["mesh"]
    pink = bpy.data.materials.new("Collision_HomeRun"); pink.diffuse_color = (1, 0.1, 0.6, 0.5)
    for ob in import_obj(os.path.join(folder, "collision.obj")):
        move_to(ob, col_coll)
        ob.display_type = "WIRE"
        shape = ob.name.split("_", 1)[1] if "_" in ob.name else ob.name
        ob["game_shape"] = shape
        ob["send_back"] = "physics_shape (same vertex/triangle counts)"
        if "homerun" in shape.lower().replace(" ", ""):
            ob.color = (1, 0.1, 0.6, 1)
            ob.data.materials.clear(); ob.data.materials.append(pink)
    vl = bpy.context.view_layer
    vl.layer_collection.children["Effects"].hide_viewport = True
    fx_coll.hide_render = True
    col_coll.hide_render = True                          # wireframe is a viewport setting; renders show the park
    t = bpy.data.texts.new("READ ME")
    t.write(README.format(park=info["park"]))
    # viewport: Material Preview, looking at the park from behind home plate
    for scr in bpy.data.screens:
        for area in scr.areas:
            if area.type == "VIEW_3D":
                for sp in area.spaces:
                    if sp.type == "VIEW_3D":
                        sp.shading.type = "MATERIAL"
                        sp.clip_end = 5000
                        r = sp.region_3d
                        r.view_location = (60, 60, 0)
                        r.view_distance = 320
                        r.view_rotation = mathutils.Euler((1.05, 0, -0.785)).to_quaternion()
            if area.type == "TEXT_EDITOR":
                area.spaces[0].text = t
    out = os.path.join(folder, "park.blend")
    bpy.context.preferences.filepaths.save_version = 0      # no park.blend1 backup
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    n = {k: len(c.objects) for k, c in colls.items()}
    print("BUILT", out, n, "effects", len(fx_coll.objects), "collision", len(col_coll.objects))


for folder in sys.argv[sys.argv.index("--") + 1:]:
    build(os.path.abspath(folder))
