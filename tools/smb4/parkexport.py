"""Export a park as reference models: the visual meshes (OBJ + MTL + albedo textures), the collision shell (OBJ) and
a dimensions sheet. Reads YOUR install (archives StadiumNN + StadiumNNA); writes nothing to the game.

    rep = export_park(13, out_dir)          # -> visual.obj/.mtl, textures/, collision.obj, dimensions.md

Graph (knowledge-base/formats/stadium_visual.md, "Reference export"):
  level StadiumNNA.plv  PMeshInstance --m_mesh (user fixup: big-endian u16 import index)--> PAssetReferenceImport
                        '<cluster path>.DAE#<mesh>-mesh' (the park's StadiumNN.DAE or a prefab DAE)
                        PMeshInstance --m_localToWorldMatrix--> PWorldMatrix (same packing as the park cluster)
                        PMeshInstance --m_materialSet--> PMaterialSet --(array, array_index = material index)-->
                        PMaterial --m_parameterBuffer--> its own PParameterBuffer list, whose user fixups are
                        texture imports; the albedo is the one ending '_ALB.png' / '_ALBA.png'.
  PMeshSegment.m_materialIndex picks the material; the material UV set is the lowest ST stream.
  Prefab instances carry no level materials: their own DAE's instance material set is used instead.
Output axes: OBJ is Y-up metres (game x, z, -y), like phyrephys.py obj, so Blender's default import stands it up.
"""
import io
import math
import os
import re
import struct
import sys

from .stadiumvis import Visual  # adds the user site-packages (numpy) first
from . import clusterwrite as W
from . import clusterinsert as I
from . import clustergraph as G

import numpy as np  # noqa: E402

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import mtarchive  # noqa: E402
import phyretex  # noqa: E402
import phyrephys  # noqa: E402

ALB = re.compile(r"_ALBA?\.png$", re.I)
FEET = 3.28084
NAMES = {0: "Testosto Park", 1: "Apple Field", 2: "Sakura Hills", 3: "Colonial Plaza", 4: "Swagger Center",
         5: "Motor Yard", 6: "Bingata Bowl", 7: "Emerald Diamond", 8: "Shaka Sports Turf", 9: "Red Rock Park",
         10: "El Viejo Stadium", 11: "Founders Field", 12: "Big Sky Park", 13: "Lafayette Corner", 14: "Tiger Den",
         15: "Parque Jardineros", 16: "Stade Royale", 17: "Battery Bay", 18: "The Corral", 19: "Golden Field",
         20: "Whackers Wheel", 21: "Peril Point", 22: "Ciudad de Colores", 23: "Castillo Arena"}


def folder_name(n):
    return f"{n:02d} {NAMES[n]}"


class Archives:
    """Clusters by asset name over several archives, inflated lazily."""

    def __init__(self, names, assets=None, index=None):
        """index: archive name -> path of the .mt.index to read (e.g. smb4mm's backup of the original), or None."""
        self.names, self.blobs, self.index = list(names), {}, {}
        for a in self.names:
            blob = bytes(mtarchive.inflate_archive(a, assets or mtarchive.ASSETS, index(a) if index else None))
            self.blobs[a] = blob
            for o, n, nm in mtarchive.clusters(blob):
                self.index.setdefault(nm.lower(), (a, o, n))    # Stadium23's level imports '...Stadium23.dae' 

    def get(self, asset):
        """Cluster bytes by asset name (case-insensitive). Fallbacks seen in the game: Castillo Arena's park meshes
        sit in a cluster labelled 'Stadium23.agx' while its level imports 'Stadium23.dae#...'; a few textures are
        stored as '.dds' where the material names '.png'."""
        key = asset.lower()
        hit = self.index.get(key)
        for a_, b_ in ((".dae", ".agx"), (".png", ".dds")):
            if hit is None and key.endswith(a_):
                hit = self.index.get(key[:-4] + b_)
        if hit is None:
            return None
        a, o, n = hit
        return self.blobs[a][o:o + n]


# ---- materials -------------------------------------------------------------------------------------------------
class Materials:
    """Instances of one cluster (level or DAE): mesh asset id, world matrix, [albedo texture path per material]."""

    def __init__(self, data):
        d = self.d = W.decode(data)
        self.ai = G._cls(d, "PAssetReferenceImport") if self._has(d, "PAssetReferenceImport") else None
        self.ids = G._id_strings(d, self.ai) if self.ai is not None else {}
        self.mi = G._cls(d, "PMeshInstance")
        src = lambda c, m: G._namespace_member_index(d, c, m)
        self.s_mesh = src("PMeshInstance", "m_mesh")
        self.s_ms = src("PMeshInstance", "m_materialSet")
        self.s_wm = src("PMeshInstance", "m_localToWorldMatrix")
        self.ms = G._cls(d, "PMaterialSet") if self._has(d, "PMaterialSet") else None
        self.pm = G._cls(d, "PMaterial") if self._has(d, "PMaterial") else None
        self.s_pb = src("PMaterial", "m_parameterBuffer") if self.pm is not None else None
        self.wm = G._cls(d, "PWorldMatrix")
        self.by_obj = {}
        for li in {self.mi, self.ms, self.pm}:
            if li is None:
                continue
            for f in d.fixups["pointer"][li]:
                self.by_obj.setdefault((li, f["object"]), []).append(f)

    @staticmethod
    def _has(d, name):
        return sum(1 for l in d.lists if l.class_name == name) == 1

    def _imp(self, uid):
        ud = I.user_data(self.d, uid)
        return self.ids.get(struct.unpack(">H", ud)[0], ("", "", None))[2] if len(ud) == 2 else None

    def instances(self):
        """[(inst, mesh asset id or None)]: imported meshes (level) carry a user fixup, local ones (DAE) a pointer."""
        out = []
        for k in range(self.d.lists[self.mi].count):
            f = [g for g in self.by_obj.get((self.mi, k), []) if g["source"] == self.s_mesh]
            out.append((k, self._imp(f[0]["user"]) if f and f[0]["user"] is not None else None,
                        f[0]["target"] if f and f[0]["user"] is None else None))
        return out

    def matrix(self, inst):
        f = [g for g in self.by_obj[(self.mi, inst)] if g["source"] == self.s_wm and g["user"] is None][0]
        l = self.d.lists[self.wm]
        sz = len(l.objects) // l.count
        v = struct.unpack_from("<12f", l.objects, sz * f["target"])
        R = np.array([[v[3], v[0], v[4]], [v[7], v[1], v[5]], [v[11], v[2], v[6]]], np.float64)
        return R, np.array(v[8:11], np.float64)

    def albedos(self, inst):
        """[albedo texture path or None] by material index."""
        if self.ms is None:
            return []
        out = {}
        for g in self.by_obj[(self.mi, inst)]:
            if g["source"] != self.s_ms or g["user"] is not None:
                continue
            for h in self.by_obj.get((self.ms, g["target"]), []):
                if h["user"] is not None or h["list"] != self.pm:
                    continue
                tex = None
                for x in self.by_obj.get((self.pm, h["target"]), []):
                    if x["source"] != self.s_pb:
                        continue
                    for y in self.d.fixups["pointer"][x["list"]]:
                        if y["user"] is not None:
                            t = self._imp(y["user"])
                            if t and ALB.search(t):
                                tex = t
                out[h.get("array_index", 0)] = tex
        return [out.get(i) for i in range(max(out) + 1)] if out else []


# ---- textures --------------------------------------------------------------------------------------------------
def save_texture(blob, path_noext, max_size=1024):
    """Albedo cluster -> PNG (alpha kept) or JPG, top mip, downscaled to max_size. Returns the file name or None.
    Pixels are written as stored (the game's top row first); OBJ UVs are flipped to match (v -> 1 - v)."""
    from PIL import Image
    t = phyretex.parse(blob)
    img = phyretex.to_image(t).convert("RGBA")
    if max(img.size) > max_size:
        s = max_size / max(img.size)
        img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    a = np.asarray(img)[:, :, 3]
    if a.min() < 250:
        fn = path_noext + ".png"
        img.save(fn, optimize=True)
    else:
        fn = path_noext + ".jpg"
        img.convert("RGB").save(fn, quality=88)
    return os.path.basename(fn)


# ---- export ----------------------------------------------------------------------------------------------------
HEADER = ["# SMB4 reference export: visual meshes as placed in the day level. Metres, Y-up (game x, z, -y).",
          "# Home plate at the origin; game +x = 1B line, +y = 3B line. Objects = mesh names. Relative face indices.",
          "mtllib visual.mtl"]
# Effect meshes go to effects.obj: drawn as additive glows or not at all in game (light beams, glow skirts, shadow
# catchers, occluders), they would be solid sheets in a plain OBJ viewer.
EFFECT_TEX = re.compile(r"/Effects/|Effects_", re.I)
EFFECT_MESH = re.compile(r"^(ShadowPlane|Occluder)", re.I)
MAX_FILE = 90_000_000          # GitHub refuses files over 100 MB: larger parks go to visual.obj + visual_part2.obj ...


def write_split_obj(out, objects, max_bytes=MAX_FILE):
    """Objects in order, filled into visual.obj, visual_part2.obj, ... each under max_bytes. Returns the file names.
    Faces use relative indices, so any object boundary is a valid split."""
    for f in os.listdir(out):
        if re.fullmatch(r"visual(_part\d+)?\.obj", f):
            os.remove(os.path.join(out, f))
    files, cur, size = [], [], 0
    for name, lines in objects:
        text = "\n".join(lines) + "\n"
        if cur and size + len(text) > max_bytes:
            files.append(cur); cur, size = [], 0
        cur.append(text); size += len(text)
    if cur:
        files.append(cur)
    names = []
    for i, chunk in enumerate(files):
        fn = "visual.obj" if i == 0 else f"visual_part{i + 1}.obj"
        with open(os.path.join(out, fn), "w", newline="\n") as f:
            f.write("\n".join(HEADER) + "\n" + "".join(chunk))
        names.append(fn)
    return names
def _safe(s):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", s)


def export_park(n, out, max_tex=1024, log=print):
    os.makedirs(os.path.join(out, "textures"), exist_ok=True)
    park = f"Stadium{n:02d}"
    # shared textures (e.g. Testosto Park's Dirt_Layer1/2_ALB) live in StaticAssetsStadiumShared
    arcs = [park, park + "A"] + [a for a in ("StadiumShared", "StaticAssetsStadiumShared") if mtarchive.chunk_files(a)]
    A = Archives(arcs)
    lvl = Materials(A.get(f"assets/LevelEditor/baseball/Levels/{park}A.plv"))
    vis_cache, mat_cache = {}, {}

    def cluster(path):
        if path not in vis_cache:
            b = A.get(path)
            vis_cache[path] = (Visual(b), Materials(b)) if b is not None else (None, None)
        return vis_cache[path]

    tex_files, missing = {}, set()

    def texture(path):
        if path is None:
            return None
        if path not in tex_files:
            b = A.get(path)
            if b is None:
                missing.add(path)
                tex_files[path] = None
            else:
                try:
                    tex_files[path] = save_texture(b, os.path.join(out, "textures",
                                                                   _safe(os.path.basename(path)[:-4])), max_tex)
                except (ValueError, KeyError, AttributeError) as e:
                    missing.add(f"{path} ({e})")
                    tex_files[path] = None
        return tex_files[path]

    mtl = {"default": None}
    ov, ot = [], []
    obj = []                       # [(object name, [lines])]; faces use relative (negative) indices
    stats = dict(instances=0, meshes=0, vertices=0, triangles=0, prefabs=0, skipped=[])
    placed = {}                    # level instances per mesh asset: a mesh placed twice can only be moved, not reshaped
    for _i, asset, _t in lvl.instances():
        if asset:
            placed[asset] = placed.get(asset, 0) + 1
    pieces, used = [], {}
    for inst, asset, _ in lvl.instances():
        if not asset or "#" not in asset:
            continue
        path, mesh = asset.split("#", 1)
        mesh = mesh[:-5] if mesh.endswith("-mesh") else mesh
        V, M = cluster(path)
        if V is None:
            stats["skipped"].append(asset)
            continue
        try:
            mk = V.find_mesh(mesh)
        except KeyError:
            stats["skipped"].append(asset)
            continue
        R, t = lvl.matrix(inst)
        albs = lvl.albedos(inst)
        prefab = not path.lower().endswith(f"/{park}.dae".lower())
        local = [(np.eye(3), np.zeros(3))]
        if prefab:
            stats["prefabs"] += 1
            # a prefab DAE's own instances place its meshes inside the prefab; its materials live there too
            own = [k for k, _a, tgt in M.instances() if tgt == mk]
            if own:
                local = [M.matrix(k) for k in own]
                if not albs:
                    albs = M.albedos(own[0])
        for li, (Rl, tl) in enumerate(local):
            name = _safe(mesh) + (f"_{li}" if len(local) > 1 else "")
            used[name] = used.get(name, 0) + 1
            if used[name] > 1:                             # unique object names (Blender would add .001)
                name = f"{name}__{used[name]}"
            segs = V.segments(mk)
            nv = [max(sg["imax"] + 1, 0) for sg in segs]
            piece = dict(object=name, mesh=mesh, cluster=path, prefab=prefab, level_instances=placed[asset],
                         park_instances=len(V.instances_of(mk)), segments=len(segs), vertices=sum(nv))
            if prefab:
                piece["send_back"], piece["why"] = "reference", "prefab prop (cars, boats, birds, flags...): not rebuildable yet"
            elif placed[asset] > 1 or piece["park_instances"] > 1:
                piece["send_back"], piece["why"] = "move", f"placed {max(placed[asset], piece['park_instances'])} times: mesh_place/mesh_hide only"
            elif max(nv, default=0) > 65535:
                piece["send_back"], piece["why"] = "move", "over 65,535 vertices in one part (u16 indices)"
            else:
                piece["send_back"], piece["why"] = "edit", "mesh op (one per segment if several), mesh_place, mesh_hide/cut, texture"
            pieces.append(piece)
            lines = [f"o {name}"]
            fx = [bool(EFFECT_MESH.search(mesh))]          # any non-effect material clears it below
            obj.append((name, lines, fx))
            for sg in segs:
                try:
                    s, idx = V.read(sg)
                except (ValueError, KeyError) as e:
                    stats["skipped"].append(f"{mesh} seg {sg['k']}: {e}")
                    continue
                if ("Vertex", 0) not in s and ("SkinnableVertex", 0) in s:   # skinned props: bind pose
                    s[("Vertex", 0)] = s[("SkinnableVertex", 0)]
                if ("Vertex", 0) not in s:
                    stats["skipped"].append(f"{mesh} seg {sg['k']}: streams {sorted(s)}")
                    continue
                p = s[("Vertex", 0)][:, :3]
                p = (p @ Rl.T + tl) @ R.T + t
                uvset = min((k[1] for k in s if k[0] == "ST"), default=None)
                uv = s[("ST", uvset)][:, :2] if uvset is not None else np.zeros((len(p), 2))
                mi = sg["material"]
                tex = texture(albs[mi]) if mi < len(albs) else None
                mname = _safe(os.path.basename(albs[mi])[:-4]) if mi < len(albs) and albs[mi] else "default"
                mtl.setdefault(mname, tex)
                fx.append(bool(mi < len(albs) and albs[mi] and EFFECT_TEX.search(albs[mi])))
                lines.append(f"usemtl {mname}")
                ov.append(len(p))
                lines += [f"v {x:.3f} {z:.3f} {-y:.3f}" for x, y, z in p]
                lines += [f"vt {u:.4f} {1 - v:.4f}" for u, v in uv]
                T = idx.reshape(-1, 3)
                T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
                T = T - len(p)
                lines += [f"f {a}/{a} {b}/{b} {c}/{c}" for a, b, c in T]
                stats["vertices"] += len(p)
                stats["triangles"] += len(T)
            stats["meshes"] += 1
        stats["instances"] += 1
    is_fx = lambda f: f[0] or (len(f) > 1 and all(f[1:]))
    stats["visual_files"] = write_split_obj(out, [(n, l) for n, l, f in obj if not is_fx(f)])
    stats["effects"] = [n for n, l, f in obj if is_fx(f)]
    fxs = set(stats["effects"])
    for pc in pieces:
        if pc["object"] in fxs:
            pc["send_back"], pc["why"] = "reference", "effect (glow / light beam / helper plane)"
    stats["send_back"] = {k: sum(1 for pc in pieces if pc["send_back"] == k) for k in ("edit", "move", "reference")}
    import json
    with open(os.path.join(out, "pieces.json"), "w", newline="\n") as f:
        json.dump(dict(park=folder_name(n), stadium=park, note="send_back: edit = reshape with a smb4mm mesh op; "
                       "move = mesh_place / mesh_hide only; reference = cannot go back yet", pieces=pieces), f, indent=1)
    eff = os.path.join(out, "effects.obj")
    if stats["effects"]:
        with open(eff, "w", newline="\n") as f:
            f.write("\n".join(HEADER).replace("visual meshes", "effect meshes (glows, light beams, helper planes)")
                    + "\n" + "".join("\n".join(l) + "\n" for n, l, fl in obj if is_fx(fl)))
    elif os.path.exists(eff):
        os.remove(eff)
    lines = ["# SMB4 reference export materials: albedo (base colour) only."]
    for m, tex in mtl.items():
        lines += [f"newmtl {m}", "Kd 1 1 1", "Ka 0 0 0", "Ks 0 0 0", "d 1", "illum 1"]
        if tex:
            lines.append(f"map_Kd textures/{tex}")
            if tex.endswith(".png"):
                lines.append(f"map_d textures/{tex}")
        lines.append("")
    with open(os.path.join(out, "visual.mtl"), "w", newline="\n") as f:
        f.write("\n".join(lines))
    stats["materials"] = len(mtl)
    stats["textures"] = sum(1 for v in tex_files.values() if v)
    stats["missing_textures"] = sorted(missing)

    # collision + dimensions
    phys = A.get(f"assets/scenes/baseball/{park}/export/{park}_Physics.DAE")
    P = phyrephys.parse(phys)
    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    try:
        phyrephys.cmd_obj(P, os.path.join(out, "collision.obj"))
    finally:
        sys.stdout = old
    stats["collision_shapes"] = len(P["meshes"])
    write_dimensions(n, P, os.path.join(out, "dimensions.md"), stats)
    return stats


def fence_table(P, step=5.0):
    hr = [t for m in P["meshes"] if phyrephys.HOMERUN.search(m["name"]) for t in phyrephys.tris(m)]
    walls = [t for m in P["meshes"] if not phyrephys.NOT_FENCE.search(m["name"]) for t in phyrephys.tris(m)]
    rows, a = [], 0.0
    while a <= 90.0001:
        ang = math.radians(90 - min(max(a, 0.5), 89.5))
        h = phyrephys.ray_hits(hr, ang)
        if h:
            d = min(s for s, _ in h)
            w = [zz for s, zz in phyrephys.ray_hits(walls, ang) if d - 2.5 < s < d + 0.5]
            rows.append((a, d, max(w) if w else None))
        a += step
    return rows


def write_dimensions(n, P, path, stats):
    rows = fence_table(P)
    pick = {0: "Left-field line", 22.5: "Left-centre", 45: "Centre field", 67.5: "Right-centre", 90: "Right-field line"}
    L = [f"# {folder_name(n)} (Stadium{n:02d}): dimensions", "",
         "Measured from the game's own collision (`collision.obj`): the home-run line is where the home-run trigger",
         "starts along each angle from home plate; wall height is the highest solid surface just in front of it.",
         "", "| Spot | Distance (ft) | Distance (m) | Wall height (ft) |", "|---|---|---|---|"]
    for a, d, w in rows:
        if a in pick:
            L.append(f"| {pick[a]} | {d * FEET:.0f} | {d:.1f} | {w * FEET:.1f} |" if w is not None else
                     f"| {pick[a]} | {d * FEET:.0f} | {d:.1f} | ? |")
    L += ["", "Every 5 degrees (0 = left-field line, 45 = centre, 90 = right-field line):", "",
          "| Angle | Distance (ft) | Wall height (ft) |", "|---|---|---|"]
    for a, d, w in rows:
        L.append(f"| {a:.0f} | {d * FEET:.0f} | {'' if w is None else f'{w * FEET:.1f}'} |")
    L += ["", "## Files", "",
          f"- {' + '.join('`%s`' % f for f in stats['visual_files'])} + `visual.mtl` + `textures/`: every mesh of the park "
          "as placed in the day level,",
          "  with its base-colour texture (textures downscaled to 1024 px for size). One object per mesh, named as in "
          "the game." + (" Import every visual file: the park is split so each file stays under GitHub's 100 MB."
                         if len(stats['visual_files']) > 1 else ""),
          "- `effects.obj`: glow/light-beam and helper meshes (drawn faintly or not at all in game); import only if wanted.",
          "- `collision.obj`: the invisible collision shell (walls, foul poles, home-run trigger `P_Homerun`, ground).",
          "- Units: metres. The OBJ files are Y-up, so Blender's default OBJ import stands them upright. In Blender",
          "  home plate is at the origin, the first-base line runs along +X, the third-base line along +Y, up is +Z.",
          "- Import both OBJs together: they line up. The infield dirt and chalk lines are painted by the game's field",
          "  shader, not a texture, so the field shows as plain grass.",
          "", f"Counts: {stats['meshes']} placed meshes ({stats['prefabs']} prefab props), {stats['vertices']:,} vertices, "
          f"{stats['triangles']:,} triangles, {stats['textures']} textures, {stats['collision_shapes']} collision shapes.", ""]
    with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write("\n".join(L))
