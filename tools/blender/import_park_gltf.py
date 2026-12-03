"""Import a park glTF (from phyre2gltf) into Blender, save a .blend, render previews.

blender -b --python tools/blender/import_park_gltf.py -- <park.gltf> <out.blend> <preview_dir>

Previews: top-down (orthographic) and an aerial view from behind home plate (Workbench, textures).
Home plate is the origin; the game is Z-up metres, glTF import gives Blender Z-up again.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:]
src, out_blend, prev_dir = argv[0], argv[1], argv[2]
os.makedirs(prev_dir, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=src)
scene = bpy.context.scene

meshes = [o for o in scene.objects if o.type == 'MESH']
lo = Vector((1e9, 1e9, 1e9))
hi = -lo
for o in meshes:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        lo = Vector(map(min, lo, w))
        hi = Vector(map(max, hi, w))
tris = sum(len(o.data.polygons) for o in meshes)
print('PARK meshes=%d polys=%d bounds lo=%s hi=%s' % (len(meshes), tris, tuple(round(v, 1) for v in lo),
                                                      tuple(round(v, 1) for v in hi)))

# where is the outfield? centre of the field-grass mesh (shader PBR_FieldGrass), relative to home (0,0)
grass = [o for o in meshes if any(s.material and 'grass' in (s.material.get('effect', '') + s.material.name).lower()
                                  for s in o.material_slots)]
pts = [o.matrix_world @ Vector(c) for o in grass for c in o.bound_box] or [Vector((0, 1, 0))]
gl = Vector(map(min, *pts)) if len(pts) > 1 else pts[0]
gh = Vector(map(max, *pts)) if len(pts) > 1 else pts[0]
cen = (gl + gh) / 2
print('PARK grass objects=%d centre %s size %s' % (len(grass), tuple(round(v, 1) for v in cen),
                                                   tuple(round(v, 1) for v in gh - gl)))

bpy.ops.wm.save_as_mainfile(filepath=out_blend)

scene.render.engine = 'BLENDER_WORKBENCH'
sh = scene.display.shading
sh.light = 'STUDIO'
sh.color_type = 'TEXTURE'
sh.show_shadows = True
sh.show_cavity = True
scene.render.resolution_x, scene.render.resolution_y = 1600, 1000
scene.world = bpy.data.worlds.new('w') if not scene.world else scene.world


def shot(name, loc, target, ortho=None, lens=24):
    cam_data = bpy.data.cameras.new(name)
    cam_data.clip_end = 5000
    if ortho:
        cam_data.type = 'ORTHO'
        cam_data.ortho_scale = ortho
    else:
        cam_data.lens = lens
    cam = bpy.data.objects.new(name, cam_data)
    scene.collection.objects.link(cam)
    cam.location = loc
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam
    scene.render.filepath = os.path.join(prev_dir, name + '.png')
    bpy.ops.render.render(write_still=True)
    print('PARK rendered', scene.render.filepath)


mid = (lo + hi) / 2
span = max(hi.x - lo.x, hi.y - lo.y)
shot('top', (mid.x, mid.y, hi.z + 200), (mid.x, mid.y, 0), ortho=span * 1.05)
# aerial from behind home plate, looking toward the outfield (direction home -> object centroid in XY)
fwd = Vector((cen.x, cen.y, 0))
fwd = fwd.normalized() if fwd.length > 1 else Vector((0, 1, 0))
shot('field_top', (cen.x, cen.y, 400), (cen.x, cen.y, 0), ortho=260)
shot('aerial', tuple(-fwd * 40 + Vector((0, 0, 110))), tuple(fwd * 70), lens=20)
shot('outfield_view', tuple(fwd * 150 + Vector((0, 0, 35))), (0, 0, 5), lens=20)
