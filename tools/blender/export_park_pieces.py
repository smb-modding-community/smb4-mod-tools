"""Export blockout objects as OBJ files for smb4mm's `mesh` / `physics_shape` ops.

blender -b <park.blend> --python tools/blender/export_park_pieces.py -- <out_dir> <file.obj>=<Obj>[+<Obj>...] ...

- World coordinates (the blockout is built in the game frame: metres, Z up, home = origin) written in our OBJ
  convention: `v x z -y` (Y up), triangles, counter-clockwise seen from outside (closed parts are turned outward
  with recalc_face_normals; the blockout itself winds by sweep direction), 1-based, no vt (smb4mm then
  box-projects the material UVs).
- Several objects joined into one file with `+`.
- `<Obj>@<from>:<to>` keeps only that object's triangles whose centre lies between those game angles (degrees,
  0 = right-field line, 90 = left-field line, negative = foul side of the RF line), e.g. a grandstand's corner part.
- Objects named *_Collision: every triangle is turned to face home plate / up (a ball comes from the field).
"""
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index('--') + 1:]
out_dir, jobs = argv[0], argv[1:]
os.makedirs(out_dir, exist_ok=True)


def keep_angles(P, T, a0, a1):
    """Triangles whose centre is between game angles a0..a1 (degrees), with their vertices renumbered."""
    keep = []
    for t in T:
        cx = sum(P[i][0] for i in t) / 3
        cy = sum(P[i][1] for i in t) / 3
        if a0 <= math.degrees(math.atan2(cy, cx)) <= a1:
            keep.append(t)
    used = sorted({i for t in keep for i in t})
    new = {i: n for n, i in enumerate(used)}
    return [P[i] for i in used], [[new[i] for i in t] for t in keep]


def tris_world(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    # The blockout's lofts wind their faces by sweep direction, so a stand swept the other way round comes out
    # inside-out (top caps facing down). The game culls back faces: in game 2026-12-03 the RF corner boxes' wall top
    # showed as a black hole (lab/work/p4f_game/g1c/f06.png). Turn every closed part's faces outward.
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.transform(ob.matrix_world)
    bm.verts.ensure_lookup_table()
    P = [tuple(v.co) for v in bm.verts]
    T = [[v.index for v in f.verts] for f in bm.faces]
    bm.free()
    if ob.name.endswith('_Collision'):
        for t in T:
            a, b, c = (Vector(P[i]) for i in t)
            n = (b - a).cross(c - a)
            cen = (a + b + c) / 3
            toward = Vector((-cen.x, -cen.y, 0)).normalized() + Vector((0, 0, 1))
            if n.dot(toward) < 0:
                t[1], t[2] = t[2], t[1]
    return P, T


for job in jobs:
    fname, names = job.split('=', 1)
    lines, base, nv, nt = ['# SMB4 park piece from the Blender blockout (game frame, Y up: v x z -y)'], 1, 0, 0
    for name in names.split('+'):
        name, _, rng = name.partition('@')
        ob = bpy.data.objects.get(name)
        if ob is None or ob.type != 'MESH':
            raise SystemExit(f'EXPORT no mesh object {name!r}')
        P, T = tris_world(ob)
        if rng:
            a0, a1 = (float(v) for v in rng.split(':'))
            P, T = keep_angles(P, T, a0, a1)
        lines.append(f'o {name}')
        lines += [f'v {x:.5f} {z:.5f} {-y:.5f}' for x, y, z in P]
        lines += [f'f {a + base} {b + base} {c + base}' for a, b, c in T]
        base += len(P)
        nv += len(P)
        nt += len(T)
    path = os.path.join(out_dir, fname)
    with open(path, 'w') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'EXPORT {fname}: {nv} vertices, {nt} triangles from {names}')
