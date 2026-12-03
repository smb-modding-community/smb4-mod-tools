"""Blender: build a park block-out (starter .blend) from a small JSON layout, in the game's own frame.

Game frame (see tools/phyrephys.py): metres, Z up, home plate at the origin, 1B line along +X, 3B line along +Y.
Blender uses the same frame, so nothing is converted later. Angles in the layout: 0 = left-field (3B) line,
90 = right-field (1B) line; distances in feet from home plate; heights in feet.

Run (headless):
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" -b --python tools/blender/park_blockout.py -- \
      <layout.json> <out.blend> [preview_dir]

Collections made (the naming the park pipeline will expect):
  Field      grass (fair + foul), infield dirt, mound, bases, home plate marker
  Fence      outfield wall pieces, one object per segment, named by the layout ("Monster", ...)
  Stands     seating tiers (generated rows), named by the layout
  Collision  empty: walls/stands the ball should hit go here later
  Reference  dimension labels; put your photos/top-down image here (they never go into the mod)
"""
import json
import math
import os
import sys

import bpy
import bmesh

FT = 0.3048


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(a) < 2:
        raise SystemExit("usage: blender -b --python park_blockout.py -- <layout.json> <out.blend> [preview_dir]")
    return a[0], a[1], (a[2] if len(a) > 2 else None)


def direction(ang_deg):
    """Unit vector for an angle measured from the 3B line (0, +Y) to the 1B line (90, +X)."""
    t = math.radians(ang_deg)
    return math.sin(t), math.cos(t)


def interp(profile, ang):
    """Linear interpolation over [[angle, value], ...] (sorted by angle)."""
    if ang <= profile[0][0]:
        return profile[0][1]
    for (a0, v0), (a1, v1) in zip(profile, profile[1:]):
        if a0 <= ang <= a1:
            t = 0 if a1 == a0 else (ang - a0) / (a1 - a0)
            return v0 + t * (v1 - v0)
    return profile[-1][1]


def collection(name):
    c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
    if c.name not in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.link(c)
    return c


def material(name, rgb, rough=0.8):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1)
    if hasattr(m, "use_nodes") and not m.use_nodes:
        m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*rgb, 1)
        bsdf.inputs["Roughness"].default_value = rough
    return m


def obj_from_bmesh(name, bm, coll, mat=None):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if mat:
        me.materials.append(mat)
    return ob


def fan(name, outline, coll, mat, z=0.0):
    """Flat polygon (fan from the first point is fine for these convex-ish shapes)."""
    bm = bmesh.new()
    vs = [bm.verts.new((x, y, z)) for x, y in outline]
    bm.faces.new(vs)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    return obj_from_bmesh(name, bm, coll, mat)


def fence_line(lay, step=1.0):
    angs = [a * step for a in range(int(90 / step) + 1)]
    return [(a, interp(lay["fence_ft"], a) * FT) for a in angs]


# Light towers, foul poles and scoreboards. Sizes from Motor Yard: foul poles 33.8 m tall, 0.35 m wide, net from
# 9.4 m up reaching 1.2 m into fair territory; big light towers ~49-51 m high; light stands on stands 14.4 m.
def tower(frame, lamps, x, y, zb, zt, base_w=2.4, top_w=1.2, bank=(8.0, 4.0)):
    """Lattice-style light tower: 4 tapered legs + bracing rings, a lamp bank on top facing home plate."""
    import mathutils
    fx, fy = -x, -y
    fl = math.hypot(fx, fy) or 1
    fx, fy = fx / fl, fy / fl                  # facing home
    tx, ty = -fy, fx
    corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    zt0 = zt - bank[1] - 0.5
    for cx, cy in corners:                      # legs
        v = []
        for z, w in ((zb, base_w / 2), (zt0, top_w / 2)):
            px, py = x + tx * cx * w + fx * cy * w, y + ty * cx * w + fy * cy * w
            for dx, dy in ((-0.12, -0.12), (0.12, -0.12), (0.12, 0.12), (-0.12, 0.12)):
                v.append(frame.verts.new((px + dx, py + dy, z)))
        for k in range(4):
            frame.faces.new((v[k], v[(k + 1) % 4], v[4 + (k + 1) % 4], v[4 + k]))
    n = max(2, int((zt0 - zb) / 4))
    for i in range(n + 1):                      # bracing rings
        z = zb + (zt0 - zb) * i / n
        w = (base_w + (top_w - base_w) * i / n) / 2
        ring = [(x + tx * cx * w + fx * cy * w, y + ty * cx * w + fy * cy * w) for cx, cy in corners]
        for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
            v = [frame.verts.new(p) for p in ((ax, ay, z - 0.08), (bx, by, z - 0.08), (bx, by, z + 0.08), (ax, ay, z + 0.08))]
            frame.faces.new(v)
    bw, bh = bank                               # lamp bank: frame panel + lamp grid on the field side
    zc = zt - bh / 2
    v = [frame.verts.new((x + tx * a - fx * 0.3, y + ty * a - fy * 0.3, zc + b))
         for a, b in ((-bw / 2, -bh / 2), (bw / 2, -bh / 2), (bw / 2, bh / 2), (-bw / 2, bh / 2))]
    frame.faces.new(v)
    cols, rows = 6, 3
    for i in range(cols):
        for j in range(rows):
            a = -bw / 2 + bw * (i + 0.5) / cols
            b = -bh / 2 + bh * (j + 0.5) / rows
            m = mathutils.Matrix.Translation((x + tx * a + fx * 0.05, y + ty * a + fy * 0.05, zc + b))
            bmesh.ops.create_cube(lamps, size=0.9, matrix=m)


def build_extras(lay, cols, mats):
    import mathutils
    # foul poles at the ends of the fence on both lines, net on the fair side
    fp = lay.get("foul_poles")
    if fp:
        h = fp.get("height_m", 33.8)
        pm = material("FoulPole", tuple(fp.get("color", (0.9, 0.78, 0.1))))
        bm, net = bmesh.new(), bmesh.new()
        for a in (0, 90):
            d = interp(lay["fence_ft"], a) * FT + 0.3
            ux, uy = direction(a)
            x, y = d * ux, d * uy
            bmesh.ops.create_cube(bm, size=1.0, matrix=mathutils.Matrix.Translation((x, y, h / 2)) @
                                  mathutils.Matrix.Diagonal((0.35, 0.35, h, 1)))
            fx, fy = (1, 0) if a == 0 else (0, 1)      # toward fair territory
            z0 = min(9.4, h * 0.3)
            v = [net.verts.new(p) for p in ((x, y, z0), (x + fx * 1.2, y + fy * 1.2, z0), (x + fx * 1.2, y + fy * 1.2, h),
                                            (x, y, h))]
            net.faces.new(v)
        obj_from_bmesh("FoulPoles", bm, cols["Fence"], pm)
        obj_from_bmesh("FoulPoleNets", net, cols["Fence"], pm)
    # light towers placed by angle behind the fence
    lt = lay.get("light_towers", [])
    if lt:
        frame, lamps = bmesh.new(), bmesh.new()
        for t in lt:
            d = interp(lay["fence_ft"], t["angle"]) * FT + t.get("behind_ft", 20) * FT
            ux, uy = direction(t["angle"])
            tower(frame, lamps, d * ux, d * uy, t.get("base_ft", 0) * FT, t.get("top_m", 45.0))
        obj_from_bmesh("LightTowers", frame, cols["Stands"], mats["metal"])
        obj_from_bmesh("LightTowerLamps", lamps, cols["Stands"], mats["lamp"])
    # scoreboards: a panel on the wall face, or a video board on legs behind the stands
    for sb in lay.get("scoreboards", []):
        bm, face = bmesh.new(), bmesh.new()
        if sb["type"] == "wall":
            a0, a1 = sb["angles"]
            z0, z1 = (z * FT for z in sb["z_ft"])
            n = max(2, int(abs(a1 - a0) * 2))
            ring = []
            for i in range(n + 1):
                a = a0 + (a1 - a0) * i / n
                d = interp(lay["fence_ft"], a) * FT - 0.15
                ring.append((d * direction(a)[0], d * direction(a)[1]))
            for (ax, ay), (bx, by) in zip(ring, ring[1:]):
                bm.faces.new([bm.verts.new(p) for p in ((ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1))])
            for i in range(1, 4):                   # white line rows (line score)
                zz = z0 + (z1 - z0) * i / 4
                for (ax, ay), (bx, by) in zip(ring, ring[1:]):
                    ox, oy = -ax * 0.002, -ay * 0.002
                    face.faces.new([face.verts.new(p) for p in ((ax + ox, ay + oy, zz - 0.06), (bx + ox, by + oy, zz - 0.06),
                                                                (bx + ox, by + oy, zz + 0.06), (ax + ox, ay + oy, zz + 0.06))])
        else:
            d = interp(lay["fence_ft"], sb["angle"]) * FT + sb.get("behind_ft", 90) * FT
            ux, uy = direction(sb["angle"])
            x, y = d * ux, d * uy
            w, hh = sb.get("size_m", (30, 12))
            zb = sb.get("base_m", 12)
            fx, fy = -ux, -uy
            tx, ty = -fy, fx
            v = [bm.verts.new((x + tx * a + fx * o, y + ty * a + fy * o, z)) for o in (0, -1.5)
                 for a, z in ((-w / 2, zb), (w / 2, zb), (w / 2, zb + hh), (-w / 2, zb + hh))]
            for k in range(4):
                bm.faces.new((v[k], v[(k + 1) % 4], v[4 + (k + 1) % 4], v[4 + k]))
            bm.faces.new(v[4:])
            for a in (-w / 3, w / 3):               # legs
                bmesh.ops.create_cube(bm, size=1.0, matrix=mathutils.Matrix.Translation(
                    (x + tx * a - fx * 0.75, y + ty * a - fy * 0.75, zb / 2)) @ mathutils.Matrix.Diagonal((0.8, 0.8, zb, 1)))
            m = 0.6
            face.faces.new([face.verts.new((x + tx * a + fx * 0.05, y + ty * a + fy * 0.05, z)) for a, z in
                            ((-w / 2 + m, zb + m), (w / 2 - m, zb + m), (w / 2 - m, zb + hh - m), (-w / 2 + m, zb + hh - m))])
        obj_from_bmesh(f"Scoreboard_{sb['name']}", bm, cols["Fence"], mats["board"])
        obj_from_bmesh(f"Scoreboard_{sb['name']}_Face", face, cols["Fence"], mats["lamp" if sb["type"] == "wall" else "screen"])
    print(f"EXTRAS: foul poles {'yes' if fp else 'no'}, towers {len(lt)}, scoreboards {len(lay.get('scoreboards', []))}")


def build_field(lay, coll, mats):
    line = fence_line(lay)
    fair = [(0.0, 0.0)] + [(d * direction(a)[0], d * direction(a)[1]) for a, d in line]
    fan("Field_FairGrass", fair, coll, mats["grass"])
    # foul territory: a band outside the lines out to the stands' front (foul_ft), behind home too
    foul = lay.get("foul_ft", 60) * FT
    back = lay.get("backstop_ft", 60) * FT
    ring = []
    for a in range(-135, 136, 5):          # around home plate, behind it
        t = math.radians(a + 45)           # 0 = toward center field
        ring.append((back * math.sin(t) * -1, back * math.cos(t) * -1))
    bm = bmesh.new()
    lf_end = interp(lay["fence_ft"], 0) * FT
    rf_end = interp(lay["fence_ft"], 90) * FT
    def outline(f, bk, lf, rf):
        """Out along each line at f from it; behind home an arc of radius bk around the plate when bk reaches past
        the side walls (bk > f * sqrt 2), else a square corner at the side walls."""
        if bk <= f * math.sqrt(2) + 1e-6:
            return [(-f, lf), (-f, -f), (rf, -f), (rf, 0), (0, 0), (0, lf)]
        side = math.sqrt(bk * bk - f * f)
        a0, a1 = math.atan2(side, -f), 2 * math.pi + math.atan2(-f, side)
        arc = [(bk * math.cos(a0 + (a1 - a0) * k / 24), bk * math.sin(a0 + (a1 - a0) * k / 24)) for k in range(25)]
        return [(-f, lf)] + arc + [(rf, -f), (rf, 0), (0, 0), (0, lf)]

    pts = outline(foul, back, lf_end, rf_end)
    wt = lay.get("warning_track_ft", 15) * FT
    if wt > 0:   # foul territory: dirt track along the stands, grass inside it
        fan("Field_FoulTrack", pts, coll, mats["dirt"], z=-0.06)
        pts = outline(foul - wt, back - wt, lf_end - wt, rf_end - wt)
    vs = [bm.verts.new((x, y, -0.05)) for x, y in pts]
    bm.faces.new(vs)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    obj_from_bmesh("Field_FoulGrass", bm, coll, mats["grass_dark"])
    if wt > 0:   # warning track inside the outfield fence
        bm = bmesh.new()
        line = fence_line(lay, 0.5)
        for (a0, d0), (a1, d1) in zip(line, line[1:]):
            q = [((d0 - wt) * direction(a0)[0], (d0 - wt) * direction(a0)[1]), (d0 * direction(a0)[0], d0 * direction(a0)[1]),
                 (d1 * direction(a1)[0], d1 * direction(a1)[1]), ((d1 - wt) * direction(a1)[0], (d1 - wt) * direction(a1)[1])]
            bm.faces.new([bm.verts.new((x, y, 0.02)) for x, y in q])
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        obj_from_bmesh("Field_WarningTrack", bm, coll, mats["dirt"])
    # infield dirt: arc of 95 ft around the mound + base paths area
    mound = (60.5 * FT / math.sqrt(2), 60.5 * FT / math.sqrt(2))
    r = 95 * FT
    arc = [(0.0, 0.0)] + [(mound[0] + r * direction(a)[0], mound[1] + r * direction(a)[1]) for a in range(-2, 93, 3)]
    fan("Field_InfieldDirt", arc, coll, mats["dirt"], z=0.05)
    # infield grass square (inside the bases), mound, bases, home plate
    b = 90 * FT
    inset = 3 * FT
    sq = [(inset * 1.4, inset * 1.4), (b - inset, inset), (b - inset, b - inset), (inset, b - inset)]
    fan("Field_InfieldGrass", sq, coll, mats["grass"], z=0.10)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=9 * FT, radius2=2.5 * FT, depth=0.25)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(mound[0], mound[1], 0.12))
    obj_from_bmesh("Field_Mound", bm, coll, mats["dirt"])
    for name, (x, y) in {"1B": (b, 0), "2B": (b, b), "3B": (0, b)}.items():
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.25 * FT)
        bmesh.ops.scale(bm, vec=(1, 1, 0.2), verts=bm.verts)
        bmesh.ops.translate(bm, verts=bm.verts, vec=(x, y, 0.04))
        obj_from_bmesh(f"Field_Base_{name}", bm, coll, mats["white"])
    s = 17 / 12 * FT
    plate = [(0, 0), (s * 0.5 / math.sqrt(2) * 0, 0)]
    plate = [(0, 0), (s * 0.7, -s * 0.0), (s * 0.7, -s * 0.7), (0, -s * 0.7)]
    fan("Field_HomePlate", [(x - s * 0.35, y + s * 0.35) for x, y in plate], coll, mats["white"], z=0.13)
    # dirt circle around home (13 ft), base cut-outs, base paths (6 ft wide) on the infield grass
    bm = bmesh.new()
    for (cx, cy), rad in (((0, 0), 13 * FT), ((b, 0), 9 * FT), ((b, b), 9 * FT), ((0, b), 9 * FT)):
        bmesh.ops.create_circle(bm, cap_ends=True, segments=32, radius=rad,
                                matrix=__import__("mathutils").Matrix.Translation((cx, cy, 0.11)))
    w = 3 * FT
    for q in ([(0, -w), (b, -w), (b, w), (0, w)], [(-w, 0), (w, 0), (w, b), (-w, b)],
              [(b - w, 0), (b + w, 0), (b + w, b), (b - w, b)], [(0, b - w), (b, b - w), (b, b + w), (0, b + w)]):
        bm.faces.new([bm.verts.new((x, y, 0.11)) for x, y in q])
    obj_from_bmesh("Field_HomeAndPaths", bm, coll, mats["dirt"])


def build_fence(lay, coll, mats):
    thick = 0.6
    for seg in lay["wall_segments"]:
        a0, a1, h_ft = seg["from"], seg["to"], seg["height_ft"]
        bm = bmesh.new()
        angs = [a0 + (a1 - a0) * i / max(1, int(abs(a1 - a0))) for i in range(int(abs(a1 - a0)) + 1)]
        inner, outer = [], []
        for a in angs:
            d = interp(lay["fence_ft"], a) * FT
            ux, uy = direction(a)
            inner.append((d * ux, d * uy))
            outer.append(((d + thick) * ux, (d + thick) * uy))
        h = h_ft * FT
        rows = []
        for (ix, iy), (ox, oy) in zip(inner, outer):
            rows.append([bm.verts.new(v) for v in ((ix, iy, 0), (ix, iy, h), (ox, oy, h), (ox, oy, 0))])
        for r0, r1 in zip(rows, rows[1:]):
            for k in range(3):
                bm.faces.new((r0[k], r1[k], r1[k + 1], r0[k + 1]))
        bm.faces.new(rows[0][::-1])
        bm.faces.new(rows[-1])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        obj_from_bmesh(f"Fence_{seg['name']}", bm, coll, mats.get(seg.get("material", "wall"), mats["wall"]))


# SMB4 stand style, measured on Motor Yard (lab/stadium/ref/motoryard_stands.json, knowledge-base/formats/stadium_visual.md).
# A layout may override any key in "stand_style" (whole park) or per stand.
STAND_STYLE = {
    "tread_m": 1.333,          # row depth, the same in every SMB4 tier measured
    "riser_m": 0.444,          # lower bowl / mid tier; the upper deck uses 1.0
    "section_m": 12.0,         # seats between two aisles (Motor Yard lower bowl 11-13 m)
    "aisle_m": 2.0,            # stepped aisle, two steps per row
    "seat_from_m": 0.64,       # seat strip, measured from the tread front
    "seat_to_m": 1.30,
    "seat_h_m": 0.26,
    "back_h_m": 0.62,          # seat back top above the tread
    "front_wall_m": 1.2,       # wall in front of the first row (Motor Yard WallLow 1.2 m)
    "back_wall_m": 1.2,
    "rail_h_m": 0.9,           # aisle handrail height
}


def edge_normals(pts, radial, smooth_m):
    """Normals square to a front edge (rows then keep their depth where the edge runs at a slant to the radial
    direction, e.g. where a stand's gap to the wall changes fast), turned away from home and averaged over
    +-smooth_m along the edge so a bend fans the rows smoothly instead of twisting them."""
    raw = []
    for i in range(len(pts)):
        x0, y0 = pts[max(i - 1, 0)]
        x1, y1 = pts[min(i + 1, len(pts) - 1)]
        tx, ty = x1 - x0, y1 - y0
        l = math.hypot(tx, ty) or 1
        nx, ny = ty / l, -tx / l
        if nx * radial[i][0] + ny * radial[i][1] < 0:
            nx, ny = -nx, -ny
        raw.append((nx, ny))
    s = [0.0]
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        s.append(s[-1] + math.hypot(xb - xa, yb - ya))
    out = []
    for i in range(len(pts)):
        sx = sum(raw[j][0] for j in range(len(pts)) if abs(s[j] - s[i]) <= smooth_m)
        sy = sum(raw[j][1] for j in range(len(pts)) if abs(s[j] - s[i]) <= smooth_m)
        l = math.hypot(sx, sy) or 1
        out.append((sx / l, sy / l))
    return out


def stand_front(st, lay):
    """Front edge of a stand as (points, outward normals, base distance offset): rows step along the normal."""
    if "angles" in st:   # outfield stand behind the wall
        a0, a1 = st["angles"]
        n = max(2, int(abs(a1 - a0) * 4))
        pts, nrm = [], []
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            gap = interp(st["gap_profile_ft"], a) if "gap_profile_ft" in st else st.get("gap_ft", 2)
            d = interp(lay["fence_ft"], a) * FT + gap * FT
            ux, uy = direction(a)
            pts.append((d * ux, d * uy))
            nrm.append((ux, uy))
        if st.get("rows_follow_front", True):
            nrm = edge_normals(pts, nrm, st.get("normal_smooth_m", 4.0))
        return pts, nrm
    if "path_ft" in st:  # front edge given as [x_ft, y_ft] points; rows step away from the field
        pts = [(x * FT, y * FT) for x, y in st["path_ft"]]
        cx, cy = 150 * FT, 150 * FT
        nrm = []
        for i, (x, y) in enumerate(pts):
            x0, y0 = pts[max(i - 1, 0)]
            x1, y1 = pts[min(i + 1, len(pts) - 1)]
            tx, ty = x1 - x0, y1 - y0
            l = math.hypot(tx, ty) or 1
            nx, ny = ty / l, -tx / l
            if nx * (x - cx) + ny * (y - cy) < 0:
                nx, ny = -nx, -ny
            nrm.append((nx, ny))
        if st.get("normal_smooth_m"):   # round a sharp turn of the path (rows fan instead of kinking)
            nrm = edge_normals(pts, nrm, st["normal_smooth_m"])
        return pts, nrm
    side = st["line"]   # straight run along a foul line, set back from it
    f0, f1 = st["along_ft"]
    off = st.get("offset_ft", lay.get("foul_ft", 60)) * FT
    if side == "1B":
        return [(f0 * FT, -off), (f1 * FT, -off)], [(0, -1), (0, -1)]
    return [(-off, f0 * FT), (-off, f1 * FT)], [(-1, 0), (-1, 0)]


def densify(pts, nrm, step=0.5):
    """Resample the front edge every ~step metres; returns [(s, x, y, nx, ny)] with s = distance along the edge."""
    out = [(0.0, pts[0][0], pts[0][1], nrm[0][0], nrm[0][1])]
    s = 0.0
    for (p0, n0), (p1, n1) in zip(zip(pts, nrm), zip(pts[1:], nrm[1:])):
        L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        k = max(1, int(L / step))
        for i in range(1, k + 1):
            t = i / k
            nx, ny = n0[0] + t * (n1[0] - n0[0]), n0[1] + t * (n1[1] - n0[1])
            nl = math.hypot(nx, ny) or 1
            out.append((s + t * L, p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1]), nx / nl, ny / nl))
        s += L
    return out


def insert_at(samples, cuts):
    """Add samples exactly at the distances in cuts (interpolated), so section and aisle borders line up."""
    out = list(samples)
    for c in cuts:
        for i in range(len(out) - 1):
            s0, s1 = out[i][0], out[i + 1][0]
            if s0 < c < s1:
                t = (c - s0) / (s1 - s0)
                a, b = out[i], out[i + 1]
                out.insert(i + 1, tuple([c] + [a[k] + t * (b[k] - a[k]) for k in range(1, 5)]))
                break
    return out


def loft(bm, samples, profile, closed=False):
    """Sweep a 2D profile [(out, z), ...] (out = metres along the normal) along consecutive samples."""
    rings = [[bm.verts.new((x + nx * o, y + ny * o, z)) for o, z in profile] for _, x, y, nx, ny in samples]
    m = len(profile)
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(m if closed else m - 1):
            k1 = (k + 1) % m
            bm.faces.new((r0[k], r1[k], r1[k1], r0[k1]))
    if closed and len(rings) > 1:
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])


def runs(samples, keep):
    """Split samples into contiguous runs where keep(s) holds (shared end samples keep the mesh closed)."""
    out, cur = [], []
    for smp in samples:
        if keep(smp[0]):
            cur.append(smp)
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [r for r in out if len(r) > 1]


SEAT_SPOTS = []           # crowd seat spots (game frame): [x, y, z, back_x, back_y, stand] -> <blend>_seats.json
SEAT_STEP_M = 0.673       # Motor Yard's seat spacing along a row (Stadium05Extras.agx Seat list, 2026-12-03)
SEAT_BEFORE_PAN_M = 0.24  # a Seat's position stands this far in front of its seat pan, at tread height


def seat_spots(piece, u, z, stand):
    """Crowd seats along one row strip: the front-edge samples offset u metres back (along the normal), one seat
    every SEAT_STEP_M with half a step at both ends; back direction = the row normal (away from the field)."""
    P = [(x + nx * u, y + ny * u, nx, ny) for _, x, y, nx, ny in piece]
    L = [0.0]
    for a, b in zip(P, P[1:]):
        L.append(L[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    n = int(L[-1] / SEAT_STEP_M)
    if n < 1:
        return
    pad = (L[-1] - n * SEAT_STEP_M) / 2 + SEAT_STEP_M / 2
    j = 0
    for i in range(n):
        d = pad + i * SEAT_STEP_M
        while j < len(L) - 2 and L[j + 1] < d:
            j += 1
        t = (d - L[j]) / ((L[j + 1] - L[j]) or 1)
        a, b = P[j], P[j + 1]
        bx, by = a[2] + t * (b[2] - a[2]), a[3] + t * (b[3] - a[3])
        bl = math.hypot(bx, by) or 1
        SEAT_SPOTS.append([round(a[0] + t * (b[0] - a[0]), 3), round(a[1] + t * (b[1] - a[1]), 3), round(z, 3),
                           round(bx / bl, 4), round(by / bl, 4), stand])


def seat_mat(st, mats):
    """Seat colour per stand ("seat_color": [r, g, b]), default green."""
    return material(f"Seats_{st['name']}", tuple(st["seat_color"])) if "seat_color" in st else mats["seats"]


def runs_p(samples, keep):
    """Like runs(), but keep() gets the whole sample (s, x, y, nx, ny)."""
    out, cur = [], []
    for smp in samples:
        if keep(smp):
            cur.append(smp)
        elif cur:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [r for r in out if len(r) > 1]


def box_along(bm, run, u0, u1, z0, z1):
    loft(bm, run, [(u0, z0), (u0, z1), (u1, z1), (u1, z0)], closed=True)


def end_wall(bm, smp, u0, u1, z0, z1, th=0.3):
    """A wall across the stand at one sample (from u0 to u1 out from the front edge), th thick along the edge."""
    _, x, y, nx, ny = smp
    tx, ty = -ny, nx
    v = [bm.verts.new((x + nx * u + tx * w, y + ny * u + ty * w, z)) for z in (z0, z1)
         for u, w in ((u0, -th / 2), (u1, -th / 2), (u1, th / 2), (u0, th / 2))]
    for k in range(4):
        bm.faces.new((v[k], v[(k + 1) % 4], v[4 + (k + 1) % 4], v[4 + k]))
    bm.faces.new(v[:4][::-1])
    bm.faces.new(v[4:])


# Dugout sizes measured on Motor Yard (1B side): 16 m long, floor 1.14 m below the field, 4.9 m from the field edge
# to the back wall, 1 m rail along the field edge, bench along the back wall, ceiling ~2.6 m above the field.
def build_dugout(st, dg, run, ground, coll, mats):
    """Sunken dugout under the front rows of a stand. Objects Dugout_<side>_Shell / _Roof / _Bench / _Rail."""
    if len(run) < 2:
        return
    side, dep, zr = dg["side"], dg["dep"], dg["zr"]
    fl = -dg.get("floor_ft", 3.75) * FT
    bm = bmesh.new()
    box_along(bm, run, 0.0, dep, fl - 0.2, fl)                   # floor
    box_along(bm, run, dep - 0.3, dep, fl, zr)                   # back wall
    box_along(bm, run, -0.05, 0.35, fl, 0.0)                     # field-side lip down to the floor
    end_wall(bm, run[0], 0.0, dep, fl, zr)
    end_wall(bm, run[-1], 0.0, dep, fl, zr)
    obj_from_bmesh(f"Dugout_{side}_Shell", bm, coll, mats["concrete_dark"])
    bm = bmesh.new()
    box_along(bm, run, -0.2, dep, zr - 0.35, zr)
    obj_from_bmesh(f"Dugout_{side}_Roof", bm, coll, mats["concrete"])
    bm = bmesh.new()
    box_along(bm, run[2:-2] if len(run) > 6 else run, dep - 0.95, dep - 0.35, fl, fl + 0.45)
    obj_from_bmesh(f"Dugout_{side}_Bench", bm, coll, mats["wood"])
    bm = bmesh.new()
    box_along(bm, run, 0.0, 0.06, 0.94, 1.0)                     # top rail at 1 m, like Motor Yard's fence
    for p in run[::6]:
        end_wall(bm, p, 0.0, 0.06, 0.0, 1.0, th=0.06)
    obj_from_bmesh(f"Dugout_{side}_Rail", bm, coll, mats["metal"])
    print(f"DUGOUT {side}: {len(run) * 0.5:.0f} m long, {dep:.1f} m deep, floor {fl:.2f} m, roof top {zr:.2f} m, "
          f"first row over it = row {dg['kc']}")


# Bullpen sizes measured on Motor Yard: an 11 m deep strip behind the wall, mounds at the two outer ends,
# plates 18.4 m in from each, two lanes per pen (5 m apart), bench along the back.
def build_bullpens(lay, coll, mats):
    bp = lay.get("bullpens")
    if not bp:
        return
    a0, a1 = bp["angles"]
    dep = bp.get("depth_ft", 36) * FT
    pts, nrm = [], []
    n = max(2, int(abs(a1 - a0) * 4))
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        d = interp(lay["fence_ft"], a) * FT + 0.6
        ux, uy = direction(a)
        pts.append((d * ux, d * uy))
        nrm.append((ux, uy))
    smp = densify(pts, nrm, 0.25)
    total = smp[-1][0]

    def at(s):
        return min(smp, key=lambda p: abs(p[0] - s))

    bm = bmesh.new()
    loft(bm, smp, [(0.0, -0.1), (0.0, 0.02), (dep, 0.02), (dep, -0.1)], closed=True)
    obj_from_bmesh("Bullpen_Floor", bm, coll, mats["grass_dark"])
    dirt, white = bmesh.new(), bmesh.new()
    lanes = [dep * 0.33, dep * 0.67]
    for s_mound, sign in ((2.5, 1), (total - 2.5, -1)):       # mounds at both outer ends, throwing inward
        for u in lanes:
            for s_c, rad, hgt, mound in ((s_mound, 2.7, 0.25, True), (s_mound + sign * 18.44, 1.6, 0.04, False)):
                _, x, y, nx, ny = at(s_c)
                cx, cy = x + nx * u, y + ny * u
                if mound:
                    bmesh.ops.create_cone(dirt, cap_ends=True, segments=24, radius1=rad, radius2=0.8, depth=hgt,
                                          matrix=__import__("mathutils").Matrix.Translation((cx, cy, hgt / 2)))
                    w, l, z = 0.15, 0.6, hgt + 0.01                # rubber
                else:
                    bmesh.ops.create_cone(dirt, cap_ends=True, segments=24, radius1=rad, radius2=rad, depth=0.04,
                                          matrix=__import__("mathutils").Matrix.Translation((cx, cy, 0.03)))
                    w, l, z = 0.43, 0.43, 0.06                     # plate
                tx, ty = -ny, nx
                v = [white.verts.new((cx + tx * a + nx * b, cy + ty * a + ny * b, z))
                     for a, b in ((-w / 2, -l / 2), (w / 2, -l / 2), (w / 2, l / 2), (-w / 2, l / 2))]
                white.faces.new(v)
    obj_from_bmesh("Bullpen_Dirt", dirt, coll, mats["dirt"])
    obj_from_bmesh("Bullpen_Marks", white, coll, mats["white"])
    bm = bmesh.new()
    mid = at(total / 2)
    end_wall(bm, mid, 0.0, dep, 0.0, 2.4, th=0.08)              # divider between the two pens
    obj_from_bmesh("Bullpen_Divider", bm, coll, mats["metal"])
    bm = bmesh.new()
    for part in (smp[: len(smp) // 2 - 8], smp[len(smp) // 2 + 8:]):
        box_along(bm, part[8:-8], dep - 1.0, dep - 0.4, 0.0, 0.45)
    obj_from_bmesh("Bullpen_Bench", bm, coll, mats["wood"])
    print(f"BULLPENS: angles {a0}-{a1}, {total:.1f} m along the wall, {dep:.1f} m deep, 2 pens x 2 lanes")


def build_stand(st, lay, coll, mats):
    """SMB4-style stand: stepped concrete, seat strips, stepped aisles with handrails, front/back walls.
    Objects: Stands_<name>_Concrete / _Seats / _Stairs / _Railings / _Walls (Motor Yard naming by role)."""
    sty = dict(STAND_STYLE, **lay.get("stand_style", {}), **st.get("style", {}))
    t = sty["tread_m"]
    r = sty["riser_m"]
    if "row_depth_ft" in st:   # old layouts
        t, r = st["row_depth_ft"] * FT, st["row_rise_ft"] * FT
    rows = st["rows"] if "rows" in st else max(1, round(st["depth_ft"] * FT / t))
    base = st.get("base_height_ft", 3) * FT
    pts, nrm = stand_front(st, lay)
    smp = densify(pts, nrm)
    total = smp[-1][0]
    per = sty["section_m"] + sty["aisle_m"]
    n_sec = max(1, round((total + sty["aisle_m"]) / per))
    sec = (total - (n_sec - 1) * sty["aisle_m"]) / n_sec          # stretch sections to fit the run exactly
    period = sec + sty["aisle_m"]
    cuts = [j * period + d for j in range(n_sec) for d in (0.0, sec)] + [j * period for j in range(1, n_sec)]
    smp = insert_at(smp, sorted(set(round(c, 6) for c in cuts if 0 < c < total)))
    pos = lambda s: s - period * math.floor(s / period + 1e-7)       # position inside one section+aisle period
    in_seats = lambda s: pos(s) <= sec + 1e-5 or pos(s) > period - 1e-5 or s >= total - 1e-5
    in_aisle = lambda s: (pos(s) >= sec - 1e-5 or pos(s) < 1e-5) and 1e-5 < s < total - 1e-5
    top = base + rows * r
    ground = 0.0 if base < 3 else base - 0.3

    # dugouts cut into the front of this stand ("dugout_cuts": true): rows in front of the dugout are left out and
    # the remaining rows start one riser above the dugout roof
    dugs = []
    if st.get("dugout_cuts"):
        for dg in lay.get("dugouts", []):
            dep = dg["depth_ft"] * FT
            kc = min(rows - 1, math.ceil(dep / t))
            dugs.append(dict(dg, dep=dep, kc=kc, zr=base + kc * r - r))

    def dug_at(p, grow=0.0):
        """Index of the dugout a sample's front point sits in (along its foul line), or None."""
        _, x, y = p[0], p[1], p[2]
        for n, dg in enumerate(dugs):
            along, off = (x, y) if dg["side"] == "1B" else (y, x)
            if off < 0 and dg["from_ft"] * FT - grow <= along <= dg["to_ft"] * FT + grow:
                return n
        return None

    seat_p = lambda p: in_seats(p[0]) and dug_at(p) is None
    aisle_p = lambda p: in_aisle(p[0]) and dug_at(p) is None
    plain_p = lambda p: dug_at(p) is None

    def stepped(k0, front):
        """Stepped profile from row k0; front = [(u, z), ...] points before the first tread."""
        prof = list(front)
        for k in range(k0, rows):
            z = base + k * r
            prof += [((k + 1) * t, z), ((k + 1) * t, z + r)]
        return prof + [(rows * t + 0.4, top), (rows * t + 0.4, ground)]

    # concrete: stepped profile, front face down to the ground, back face down again
    steps = stepped(0, [(0.0, ground), (0.0, base)])
    bm = bmesh.new()
    for run in runs_p(smp, seat_p):
        loft(bm, run, steps, closed=True)
    for n, dg in enumerate(dugs):          # behind and above the dugout (overlaps the neighbours by 0.5 m)
        kc, dep, zr = dg["kc"], dg["dep"], dg["zr"]
        prof = stepped(kc, [(dep, ground), (dep, zr), (kc * t, zr), (kc * t, base + kc * r)])
        for run in runs_p(smp, lambda p, n=n: dug_at(p, 0.5) == n):
            loft(bm, run, prof, closed=True)
    obj_from_bmesh(f"Stands_{st['name']}_Concrete", bm, coll, mats["concrete"])

    # collision proxy for the park's physics: front wall + one ramp over all rows, coarse (<= COLLISION_SAMPLES
    # samples, so it fits in an existing physics shape's counts); not rendered
    nc = min(COLLISION_SAMPLES, len(smp))
    coarse = [smp[i] for i in sorted({round(j * (len(smp) - 1) / (nc - 1)) for j in range(nc)})]
    bm = bmesh.new()
    loft(bm, coarse, [(0.0, 0.0), (0.0, base), (rows * t + 0.4, top)])
    ob = obj_from_bmesh(f"Stands_{st['name']}_Collision", bm, coll)
    ob.hide_render = True
    ob.display_type = "WIRE"

    # aisles: two half steps per row
    half = [(0.0, ground), (0.0, base)]
    for k in range(rows):
        z = base + k * r
        half += [(k * t + t / 2, z), (k * t + t / 2, z + r / 2), ((k + 1) * t, z + r / 2), ((k + 1) * t, z + r)]
    half += [(rows * t + 0.4, top), (rows * t + 0.4, ground)]
    bm = bmesh.new()
    aisle_runs = runs_p(smp, aisle_p) if n_sec > 1 else []
    for run in aisle_runs:
        loft(bm, run, half, closed=True)
    obj_from_bmesh(f"Stands_{st['name']}_Stairs", bm, coll, mats["concrete"])

    # seats: one strip per row per section (seat + back), like SMB4's StandSeating strips
    bm = bmesh.new()
    a, b, h, bh = sty["seat_from_m"], sty["seat_to_m"], sty["seat_h_m"], sty["back_h_m"]
    for run in runs_p(smp, lambda p: in_seats(p[0])):
        trim = [x for x in run if 0.25 <= pos(x[0]) <= sec - 0.25 or n_sec == 1]
        if len(trim) < 2:
            continue
        for k in range(rows):
            part = [x for x in trim if dug_at(x) is None or k >= dugs[dug_at(x)]["kc"]]
            for piece in runs_p(part, lambda p: True) if len(part) > 1 else []:
                z = base + k * r
                seat = [(k * t + a, z), (k * t + a, z + h), (k * t + b - 0.10, z + h), (k * t + b - 0.10, z + bh),
                        (k * t + b, z + bh), (k * t + b, z)]
                gaps = [0] + [m for m in range(1, len(piece)) if piece[m][0] - piece[m - 1][0] > 1.0] + [len(piece)]
                for g0, g1 in zip(gaps, gaps[1:]):
                    if g1 - g0 > 1:
                        loft(bm, piece[g0:g1], seat, closed=True)
                        seat_spots(piece[g0:g1], k * t + a - SEAT_BEFORE_PAN_M, z, st["name"])
    obj_from_bmesh(f"Stands_{st['name']}_Seats", bm, coll, seat_mat(st, mats))

    # walls: front wall (field side) and back wall; over a dugout the front wall becomes a parapet on its roof
    bm = bmesh.new()
    fw = [(-0.4, ground), (-0.4, base + sty["front_wall_m"]), (0.0, base + sty["front_wall_m"]), (0.0, ground)]
    for run in runs_p(smp, plain_p):
        loft(bm, run, fw, closed=True)
    for n, dg in enumerate(dugs):
        u = dg["kc"] * t
        for run in runs_p(smp, lambda p, n=n: dug_at(p) == n):
            loft(bm, run, [(u - 0.3, dg["zr"]), (u - 0.3, dg["zr"] + 1.0), (u, dg["zr"] + 1.0), (u, dg["zr"])],
                 closed=True)
    bk = [(rows * t, top), (rows * t, top + sty["back_wall_m"]), (rows * t + 0.4, top + sty["back_wall_m"]),
          (rows * t + 0.4, top)]
    loft(bm, smp, bk, closed=True)
    obj_from_bmesh(f"Stands_{st['name']}_Walls", bm, coll, mats["concrete_dark"])

    # railings: one sloped handrail up the middle of each aisle, plus a rail on top of the front wall
    bm = bmesh.new()
    rh = sty["rail_h_m"]
    for run in aisle_runs:
        mid = run[len(run) // 2]
        _, x, y, nx, ny = mid
        tx, ty = -ny, nx
        for o0, z0, o1, z1 in [(0.2, base + rh, rows * t, top + rh)]:
            v = []
            for o, z in ((o0, z0), (o1, z1)):
                for dx, dz in ((-0.03, -0.03), (0.03, -0.03), (0.03, 0.03), (-0.03, 0.03)):
                    v.append(bm.verts.new((x + nx * o + tx * dx, y + ny * o + ty * dx, z + dz)))
            for k in range(4):
                bm.faces.new((v[k], v[(k + 1) % 4], v[4 + (k + 1) % 4], v[4 + k]))
    rail = [(-0.23, base + sty["front_wall_m"] + 0.25), (-0.17, base + sty["front_wall_m"] + 0.25),
            (-0.17, base + sty["front_wall_m"] + 0.31), (-0.23, base + sty["front_wall_m"] + 0.31)]
    for run in runs_p(smp, plain_p):
        loft(bm, run, rail, closed=True)
    obj_from_bmesh(f"Stands_{st['name']}_Railings", bm, coll, mats["metal"])
    for n, dg in enumerate(dugs):
        build_dugout(st, dg, [p for p in smp if dug_at(p) == n], ground, coll, mats)
    print(f"STAND {st['name']}: rows={rows} tread={t:.3f} riser={r:.3f} length={total:.1f} m sections={n_sec} x {sec:.1f} m")
    if "roof" in st:
        build_roof(st, sty, smp, dict(rows=rows, t=t, r=r, base=base, top=top, total=total, sec=sec, n_sec=n_sec,
                                      pos=pos, in_seats=in_seats), coll, mats)


COLLISION_SAMPLES = 45          # 45 samples x 3 = 135 vertices, 176 triangles

ROOF_STYLE = {
    "from_row": 9,              # roof front edge sits above this row (rows behind it are covered)
    "clear_m": 4.0,             # underside height above the top row
    "deck_m": 0.8,              # roof deck thickness
    "back_overhang_m": 1.0,
    "trim_m": [12.0, 12.0],     # leave the roof off the first/last metres of the stand
    "column_m": 0.4,            # square columns at the roof front, one per seat section
    "upper_rows": 6,            # seats on top of the roof (Motor Yard upper deck: riser 1.0 m)
    "upper_riser_m": 1.0,
    "upper_setback_m": 1.5,
    "press_box_m": [4.0, 3.5],  # depth, height behind the top row
}


def build_roof(st, sty, smp, g, coll, mats):
    """Covered grandstand: roof deck on columns over the back rows, a seating level on top, press box behind.
    Objects: Stands_<name>_Roof / _RoofColumns / _UpperConcrete / _UpperSeats / _PressBox / _UpperRailings."""
    rf = dict(ROOF_STYLE, **st["roof"]) if isinstance(st["roof"], dict) else dict(ROOF_STYLE)
    t, r, rows, base, top = g["t"], g["r"], g["rows"], g["base"], g["top"]
    s0, s1 = rf["trim_m"][0], g["total"] - rf["trim_m"][1]
    run = [x for x in smp if s0 <= x[0] <= s1]
    if len(run) < 2:
        return
    name = st["name"]
    k0 = min(rf["from_row"], rows - 1)
    u0 = k0 * t                                   # roof front edge (over the front of row k0)
    u1 = rows * t + 0.4 + rf["back_overhang_m"]   # roof back edge
    z0 = top + rf["clear_m"]                      # underside
    z1 = z0 + rf["deck_m"]                        # roof top / upper level floor
    bm = bmesh.new()
    loft(bm, run, [(u0, z0), (u0, z1), (u1, z1), (u1, z0)], closed=True)
    roof_mat = material(f"Roof_{name}", tuple(rf["color"])) if "color" in rf else mats["concrete_dark"]
    obj_from_bmesh(f"Stands_{name}_Roof", bm, coll, roof_mat)

    # columns: one per seat section at the roof front, standing on the tread of row k0
    bm = bmesh.new()
    c = rf["column_m"] / 2
    pos, sec = g["pos"], g["sec"]
    done = set()
    for s, x, y, nx, ny in run:
        j = int(s // (sec + sty["aisle_m"]))
        if j in done or abs(pos(s) - sec / 2) > 0.5:
            continue
        done.add(j)
        tx, ty = -ny, nx
        cx, cy = x + nx * (u0 + 0.6), y + ny * (u0 + 0.6)
        zb = base + k0 * r
        v = [bm.verts.new((cx + nx * a + tx * b, cy + ny * a + ty * b, z)) for z in (zb, z0)
             for a, b in ((-c, -c), (c, -c), (c, c), (-c, c))]
        for k in range(4):
            bm.faces.new((v[k], v[(k + 1) % 4], v[4 + (k + 1) % 4], v[4 + k]))
        bm.faces.new(v[4:])
    obj_from_bmesh(f"Stands_{name}_RoofColumns", bm, coll, mats["metal"])

    # upper level: stepped rows on the roof, seat strips per section, front wall/rail
    ur, uq = rf["upper_rows"], rf["upper_riser_m"]
    ua = u0 + rf["upper_setback_m"]
    utop = z1 + ur * uq
    prof = [(ua, z1)]
    for k in range(ur):
        z = z1 + k * uq
        prof += [(ua + (k + 1) * t, z), (ua + (k + 1) * t, z + uq)]
    prof += [(ua + ur * t + 0.3, utop), (ua + ur * t + 0.3, z1)]
    bm = bmesh.new()
    loft(bm, run, prof, closed=True)
    obj_from_bmesh(f"Stands_{name}_UpperConcrete", bm, coll, mats["concrete"])
    bm = bmesh.new()
    a, b, h, bh = sty["seat_from_m"], sty["seat_to_m"], sty["seat_h_m"], sty["back_h_m"]
    for part in runs(run, g["in_seats"]):
        trim = [x for x in part if 0.25 <= pos(x[0]) <= sec - 0.25 or g["n_sec"] == 1]
        if len(trim) < 2:
            continue
        for k in range(ur):
            z = z1 + k * uq
            u = ua + k * t
            loft(bm, trim, [(u + a, z), (u + a, z + h), (u + b - 0.10, z + h), (u + b - 0.10, z + bh), (u + b, z + bh),
                            (u + b, z)], closed=True)
            seat_spots(trim, u + a - SEAT_BEFORE_PAN_M, z, name)
    obj_from_bmesh(f"Stands_{name}_UpperSeats", bm, coll, seat_mat(st, mats))
    bm = bmesh.new()
    loft(bm, run, [(ua - 0.3, z1), (ua - 0.3, z1 + 1.0), (ua, z1 + 1.0), (ua, z1)], closed=True)   # front parapet
    loft(bm, run, [(u0, z1), (u0, z1 + 1.1), (u0 + 0.06, z1 + 1.1), (u0 + 0.06, z1)], closed=True)  # roof-edge rail
    obj_from_bmesh(f"Stands_{name}_UpperRailings", bm, coll, mats["metal"])

    # press box behind the top row
    pd, ph = rf["press_box_m"]
    ub = ua + ur * t + 0.3
    bm = bmesh.new()
    loft(bm, run, [(ub, utop - 1.0), (ub, utop + ph), (ub + pd, utop + ph), (ub + pd, utop - 1.0)], closed=True)
    obj_from_bmesh(f"Stands_{name}_PressBox", bm, coll, mats["concrete_dark"])
    bm = bmesh.new()
    loft(bm, run, [(ub - 0.05, utop + 0.6), (ub - 0.05, utop + ph - 0.6), (ub, utop + ph - 0.6), (ub, utop + 0.6)],
         closed=True)
    obj_from_bmesh(f"Stands_{name}_PressBoxGlass", bm, coll, mats["glass"])
    if rf.get("towers_at_m"):          # light towers standing on the roof's back edge
        frame, lamps = bmesh.new(), bmesh.new()
        for sm in rf["towers_at_m"]:
            _, x, y, nx, ny = min(run, key=lambda p: abs(p[0] - sm))
            u = ub + pd - 1.2
            tower(frame, lamps, x + nx * u, y + ny * u, utop + ph, rf.get("tower_top_m", 45.0), base_w=1.8, top_w=1.0)
        obj_from_bmesh(f"Stands_{name}_RoofTowers", frame, coll, mats["metal"])
        obj_from_bmesh(f"Stands_{name}_RoofTowerLamps", lamps, coll, mats["lamp"])
    print(f"ROOF {name}: covers rows {k0}-{rows} over {s1 - s0:.0f} m, underside {z0:.1f} m, upper {ur} rows to "
          f"{utop:.1f} m, press box top {utop + ph:.1f} m, columns {len(done)}")


def labels(lay, coll):
    for a, d in lay.get("labels", lay["fence_ft"]):
        ux, uy = direction(a)
        cu = bpy.data.curves.new(f"lbl_{a}", "FONT")
        cu.body = f"{d:.0f}"
        cu.size = 3
        ob = bpy.data.objects.new(f"Ref_Dist_{a:g}deg_{d:.0f}ft", cu)
        ob.location = ((d * FT - 4) * ux, (d * FT - 4) * uy, 0.2)
        coll.objects.link(ob)


def camera_and_light(target=(35, 35, 5)):
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy = 4
    sun.rotation_euler = (math.radians(45), 0, math.radians(30))
    bpy.context.scene.collection.objects.link(sun)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    return cam


def look_at(cam, eye, target, lens=24):
    from mathutils import Vector
    cam.location = eye
    cam.rotation_euler = (Vector(target) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens


def previews(cam, outdir):
    outdir = os.path.abspath(outdir)
    os.makedirs(outdir, exist_ok=True)
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.display.shading.light = "STUDIO"
    sc.display.shading.color_type = "MATERIAL"
    sc.display.shading.show_shadows = True
    sc.render.resolution_x, sc.render.resolution_y = 1280, 720
    views = {
        "behind_home": ((-25, -25, 18), (60, 60, 4), 22),
        "aerial": ((-60, -60, 140), (55, 55, 0), 22),
        "from_cf": ((150, 150, 25), (10, 10, 4), 24),
        "lf_corner": ((105, 10, 12), (-5, 95, 8), 22),
    }
    for name, (eye, tgt, lens) in views.items():
        look_at(cam, eye, tgt, lens)
        sc.render.filepath = os.path.join(outdir, f"{name}.png")
        bpy.ops.render.render(write_still=True)


def main():
    layout_path, out_blend, preview_dir = args()
    lay = json.load(open(layout_path, encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = "METRIC"
    mats = {
        "grass": material("Grass", (0.10, 0.40, 0.10)),
        "grass_dark": material("GrassFoul", (0.08, 0.32, 0.08)),
        "dirt": material("Dirt", (0.55, 0.36, 0.20)),
        "white": material("White", (0.9, 0.9, 0.9)),
        "wall": material("Wall", (0.05, 0.25, 0.12), 0.6),
        "monster": material("MonsterGreen", (0.04, 0.30, 0.14), 0.6),
        "padding": material("Padding", (0.05, 0.12, 0.30), 0.6),
        "seats": material("Seats", (0.08, 0.28, 0.16)),
        "concrete": material("Concrete", (0.55, 0.55, 0.53)),
        "concrete_dark": material("ConcreteDark", (0.38, 0.38, 0.37)),
        "metal": material("Railing", (0.75, 0.77, 0.80), 0.3),
        "glass": material("Glass", (0.10, 0.14, 0.18), 0.1),
        "wood": material("Wood", (0.45, 0.30, 0.16)),
        "lamp": material("Lamp", (0.95, 0.95, 0.88)),
        "board": material("Board", (0.05, 0.18, 0.10)),
        "screen": material("Screen", (0.08, 0.10, 0.14), 0.2),
    }
    cols = {n: collection(n) for n in ("Field", "Fence", "Stands", "Collision", "Reference")}
    build_field(lay, cols["Field"], mats)
    build_fence(lay, cols["Fence"], mats)
    for st in lay.get("stands", []):
        build_stand(st, lay, cols["Stands"], mats)
    build_bullpens(lay, cols["Field"], mats)
    build_extras(lay, cols, mats)
    labels(lay, cols["Reference"])
    cam = camera_and_light()
    os.makedirs(os.path.dirname(os.path.abspath(out_blend)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out_blend))
    seats_path = os.path.splitext(os.path.abspath(out_blend))[0] + "_seats.json"
    json.dump({"format": 1, "frame": "game: metres, z up, home plate = origin, 0 deg = right-field line",
               "fields": ["x", "y", "z", "back_x", "back_y", "stand"], "seats": SEAT_SPOTS}, open(seats_path, "w"))
    print("SEATS", len(SEAT_SPOTS), seats_path)
    if preview_dir:
        previews(cam, preview_dir)
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(out_blend))
    print("PARK_BLOCKOUT_OK", out_blend)


main()
