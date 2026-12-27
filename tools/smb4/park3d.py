"""The Texture Tool's 3D view data: a park's shapes by albedo picture + a light grey outline of the whole park.

Read from the player's own install at run time (the same walk as parkexport.export_park) and cached per park in the
tool's state folder; nothing of the game ships. Y-up metres (game x, z, -y), like the reference export.

    data = load(5, assets, cache_root, say)     # {"outline": (pos float32 (N,3), tri uint32 (M,3)),
                                                #  "textures": {name: (pos, uv float32 (N,2), tri)}}
    places(data, "Detroit_FieldWall01_ALB.png") # -> [(pos, uv, tri)] one per place (connected group), [] = unused
    park = whole(5, assets, cache_root, say)    # every visible piece with its picture, for the "Whole park" view
"""
import hashlib
import io
import json
import os
import re
import struct

from . import parkexport as P  # adds the user site-packages (numpy) first

import numpy as np  # noqa: E402

FORMAT = 2                       # bump when the cache layout or its contents change (2: tilted placements fixed)
GRID = 0.6                       # outline simplification: vertices snapped to this grid (metres)


def tex_name(path):
    """'assets/.../Detroit_FieldWall01_ALB.png' or a Texture Tool asset -> 'detroit_fieldwall01_alb' (.png/.dds alike)."""
    return re.sub(r"\.(png|dds)$", "", os.path.basename(path or "").lower())


def archives(n):
    park = f"Stadium{n:02d}"
    return [park, park + "A", "StadiumShared", "StaticAssetsStadiumShared"]


def cache_key(n, assets):
    """Changes when any archive the park is read from changes (game update or an applied mod)."""
    h = hashlib.sha1(f"{FORMAT}|{n}".encode())
    for a in archives(n):
        for f in P.mtarchive.chunk_files(a, assets):
            st = os.stat(f)
            h.update(f"{os.path.basename(f)}|{st.st_size}|{st.st_mtime_ns}".encode())
    return h.hexdigest()[:16]


def _archive(n, assets, index=None):
    return P.Archives([a for a in archives(n) if P.mtarchive.chunk_files(a, assets)], assets, index)


def walk(n, assets, say=None):
    for _name, *seg in segments(n, assets, say):
        yield tuple(seg[:5])


def segments(n, assets, say=None, only=None, index=None, read=P.Materials.albedos, archive=None):
    """Yield (mesh name, albedo path or None, effect?, world positions (N,3) Y-up, uv (N,2), triangles (M,3), cluster
path, segment number) per segment (only: a set of mesh names to read, others are skipped; index: as in
    parkexport.Archives, e.g. to read smb4mm's originals; read: what to give per material in place of the albedo path;
    archive: a parkexport.Archives opened before).
    shortcut: repeats export_park's instance walk instead of sharing it, to leave the exporter untouched."""
    park = f"Stadium{n:02d}"
    A = archive or _archive(n, assets, index)
    lvl = P.Materials(A.get(f"assets/LevelEditor/baseball/Levels/{park}A.plv"))
    cache = {}
    insts = [(i, a) for i, a, _ in lvl.instances() if a and "#" in a]
    for done, (inst, asset) in enumerate(insts):
        if say and done % 40 == 0:
            say(done, len(insts))
        path, mesh = asset.split("#", 1)
        mesh = mesh[:-5] if mesh.endswith("-mesh") else mesh
        if only is not None and mesh not in only:
            continue
        if path not in cache:
            b = A.get(path)
            cache[path] = (P.Visual(b), P.Materials(b)) if b is not None else (None, None)
        V, M = cache[path]
        if V is None:
            continue
        try:
            mk = V.find_mesh(mesh)
        except KeyError:
            continue
        R, t = lvl.matrix(inst)
        albs = read(lvl, inst)
        local = [(np.eye(3), np.zeros(3))]
        if not path.lower().endswith(f"/{park}.dae".lower()):
            own = [k for k, _a, tgt in M.instances() if tgt == mk]
            if own:
                local = [M.matrix(k) for k in own]
                albs = albs or read(M, own[0])
            if not albs and read is materials:
                albs = materials(M, None, mk)
        fx_mesh = bool(P.EFFECT_MESH.search(mesh))
        for Rl, tl in local:
            for k, sg in enumerate(V.segments(mk)):
                try:
                    s, idx = V.read(sg)
                except (ValueError, KeyError):
                    continue
                if ("Vertex", 0) not in s:
                    s[("Vertex", 0)] = s.get(("SkinnableVertex", 0))
                if s[("Vertex", 0)] is None:
                    continue
                p = (s[("Vertex", 0)][:, :3] @ Rl.T + tl) @ R.T + t
                uvset = min((k[1] for k in s if k[0] == "ST"), default=None)
                uv = s[("ST", uvset)][:, :2] if uvset is not None else np.zeros((len(p), 2))
                T = idx.reshape(-1, 3)
                T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2]) & (T.max(1) < len(p))]
                mi = sg["material"]
                tex = albs[mi] if mi < len(albs) else None
                if isinstance(tex, dict):              # lamps wear an effect picture too: only the see-through ones are glows
                    fx = fx_mesh or tex["mode"] == "blend" and bool(P.EFFECT_TEX.search(tex["tex"]))
                else:
                    fx = fx_mesh or bool(tex and P.EFFECT_TEX.search(tex))
                yield mesh, tex, fx, np.c_[p[:, 0], p[:, 2], -p[:, 1]], uv, T, path, k


def simplify(pos, tri, grid=GRID):
    """Snap vertices to a grid, merge them, drop collapsed and repeated triangles (vertex clustering)."""
    if not len(tri):
        return np.zeros((0, 3), np.float32), np.zeros((0, 3), np.uint32)
    q = np.round(pos / grid).astype(np.int64)
    keys, inv = np.unique(q, axis=0, return_inverse=True)
    t = inv.reshape(-1)[tri]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    t = np.unique(np.sort(t, 1), axis=0)
    used, t2 = np.unique(t, return_inverse=True)
    return (keys[used] * grid).astype(np.float32), t2.reshape(-1, 3).astype(np.uint32)


def build(n, assets, say=None):
    """-> {"outline": (pos, tri), "textures": {name: (pos, uv, tri)}} from the install."""
    opos, otri, by = [], [], {}
    base = 0
    for tex, fx, p, uv, T in walk(n, assets, say):
        if not fx:
            opos.append(p); otri.append(T + base); base += len(p)
        if tex:
            by.setdefault(tex_name(tex), []).append((p, uv, T))
    pos = np.concatenate(opos) if opos else np.zeros((0, 3))
    tri = np.concatenate(otri) if otri else np.zeros((0, 3), np.int64)
    textures = {}
    for name, parts in by.items():
        off = np.cumsum([0] + [len(p) for p, _, _ in parts[:-1]])
        textures[name] = (np.concatenate([p for p, _, _ in parts]).astype(np.float32),
                          np.concatenate([uv for _, uv, _ in parts]).astype(np.float32),
                          np.concatenate([T + o for (_, _, T), o in zip(parts, off)]).astype(np.uint32))
    return {"outline": simplify(pos, tri), "textures": textures}


def save(data, path):
    names = sorted(data["textures"])
    arrs = {"outline_pos": data["outline"][0], "outline_tri": data["outline"][1],
            "names": np.array(json.dumps(names))}
    for i, nm in enumerate(names):
        arrs[f"p{i}"], arrs[f"uv{i}"], arrs[f"t{i}"] = data["textures"][nm]
    tmp = path + ".tmp.npz"
    np.savez_compressed(tmp, **arrs)
    os.replace(tmp, path)


def read(path):
    with np.load(path) as z:
        names = json.loads(str(z["names"]))
        return {"outline": (z["outline_pos"], z["outline_tri"]),
                "textures": {nm: (z[f"p{i}"], z[f"uv{i}"], z[f"t{i}"]) for i, nm in enumerate(names)}}


def load(n, assets, cache_root, say=None):
    """The park's 3D data from the cache, built (and cached) first when missing or out of date."""
    path = os.path.join(cache_root, f"Stadium{n:02d}-{cache_key(n, assets)}.npz")
    if os.path.exists(path):
        try:
            return read(path)
        except (OSError, ValueError, KeyError):
            pass                                        # damaged cache: build again
    data = build(n, assets, say)
    os.makedirs(cache_root, exist_ok=True)
    for f in os.listdir(cache_root):                    # older caches of this park
        if f.startswith(f"Stadium{n:02d}-") and f.endswith(".npz"):
            os.remove(os.path.join(cache_root, f))
    save(data, path)
    return data


def places(data, asset):
    """The shapes using a picture, split into places (groups of touching triangles, by shared vertex positions)."""
    hit = data["textures"].get(tex_name(asset))
    if hit is None:
        return []
    pos, uv, tri = hit
    return [(pos[used], uv[used], t) for used, t in groups(pos, tri)]


def groups(pos, tri):
    """places()' split: [(vertex indices used, triangles renumbered to them)], biggest first."""
    q = np.round(pos / 0.01).astype(np.int64)
    _, vid = np.unique(q, axis=0, return_inverse=True)
    vid = vid.reshape(-1)
    parent = np.arange(vid.max() + 1)

    def root(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b, c in vid[tri]:
        ra, rb, rc = root(a), root(b), root(c)
        parent[rb] = ra
        parent[root(rc)] = ra
    group = np.array([root(v) for v in vid[tri[:, 0]]])
    out = []
    for g in np.unique(group):
        t = tri[group == g]
        used, t2 = np.unique(t, return_inverse=True)
        out.append((used, t2.reshape(-1, 3).astype(np.uint32)))
    out.sort(key=lambda o: -len(o[1]))
    return out


# ---------- the whole park: every visible piece with its own picture ----------
WHOLE = 2                        # bump when whole()'s cache changes
SHARP, SOFT, BIGGEST = 1024, 512, 24     # picture sizes: the pictures that fill most of the view, all others, how many are sharp
SCREEN = re.compile(r"Jumbotron.*Surface", re.I)
ALBEDO, GRASS, MASK = 144, "PBR_FieldGrass", 168                         # where a material keeps its colour picture; the field's masks
TINT = {500: 448, 560: 500, 344: 320, 372: 352, 432: 400}                 # size of a material's settings -> where its colour is
# the field shader mixes its colours from pictures no viewer can use as they are: plain colours picked from in-game photos
LIGHT_GRASS, DARK_GRASS, WORN_GRASS, DIRT = (112, 118, 52), (78, 94, 36), (124, 112, 62), (140, 103, 72)


def materials(M, inst, mesh=None):
    """[{"tex", "tint" (linear), "mode": solid / cut (see-through or not) / blend / glow, "double"}] by material index of
    one instance (M: parkexport.Materials), or of a mesh with materials of its own (cars, flags, the skyline)."""
    if mesh is not None:
        li = next(i for i, l in enumerate(M.d.lists) if l.class_name == "PMesh")
        links = [f for f in M.d.fixups["pointer"][li] if f["object"] == mesh]
    else:
        links = [h for g in M.by_obj[(M.mi, inst)] if M.ms is not None and g["source"] == M.s_ms and g["user"] is None
                 for h in M.by_obj.get((M.ms, g["target"]), [])]
    out = {h.get("array_index", 0): _material(M, h["target"]) for h in links if h["user"] is None and h["list"] == M.pm}
    return [out.get(i) for i in range(max(out) + 1)] if out else []


def _material(M, k):
    shader, tex, raw = "", {}, b""
    for x in M.by_obj.get((M.pm, k), []):
        if x["source"] == M.s_pb:
            raw = M.d.lists[x["list"]].objects
            tex = {y["source"]: M._imp(y["user"]) or "" for y in M.d.fixups["pointer"][x["list"]] if y["user"] is not None}
        elif x["user"] is not None:
            shader = (M._imp(x["user"]) or "").split("/")[-1].split(".")[0]
    field = "Grass" if shader == GRASS else "Dirt" if shader == "PBR_FieldDirt" else None
    at, words = TINT.get(len(raw)), shader.split("_")
    pic = tex.get(MASK if field == "Grass" else 72 if field else ALBEDO) or tex.get(48) or ""
    return {"tex": pic, "field": field, "tint": [round(max(v, 0.0), 4) for v in struct.unpack_from("<3f", raw, at)] if at else [1, 1, 1],
            "mode": "blend" if field == "Grass" or "AL" in words else "cut" if {"AT", "AC"} & set(words) else
                    "glow" if "Emissive" in words or P.EFFECT_TEX.search(pic) else "solid",
            "double": "DS" in words or "Billboard" in words}


def _picture(blob, cap):
    """An archive's picture cluster as RGBA, read from the first level that is at most cap wide."""
    import phyretex
    cut = len(blob) - struct.unpack_from("<I", blob, 84)[0]      # older names of what phyretex reads
    head = blob[:cut].replace(b"\0DXT1_SRGB\0", b"\0BC1".ljust(11, b"\0")).replace(b"\0DXT5_SRGB\0", b"\0BC3".ljust(11, b"\0"))
    t = phyretex.parse(re.sub(rb"\.(dds|jpg)\0", b".png\0", head) + blob[cut:])
    bpp = phyretex.FORMATS[t["format"].encode()]
    while t["mips"] > 1 and max(t["width"], t["height"]) > cap and min(t["width"], t["height"]) > 4:
        t = dict(t, pixels=t["pixels"][phyretex.level_size(t["width"], t["height"], bpp):], width=t["width"] // 2, height=t["height"] // 2,
                 mips=t["mips"] - 1)
    return phyretex.to_image(t).convert("RGBA")


def field_picture(raw, kind):
    """What the field shader makes of its mask picture, in plain colours: the grass with its mowing pattern (see-through where
    none grows), or the dirt under it."""
    from PIL import Image
    m = np.asarray(raw.convert("RGBA"), np.float32) / 255
    if kind == "Grass":
        t = ((m[..., 2:3] - 0.5) / 0.4).clip(0, 1)
        c = np.float32(DARK_GRASS) * (1 - t) + np.float32(LIGHT_GRASS) * t
        c = c + (np.float32(WORN_GRASS) - c) * m[..., 1:2] * 0.25
        return Image.fromarray(np.dstack([c * (0.9 + 0.1 * m[..., :1]), m[..., 3:] * 255]).clip(0, 255).astype(np.uint8), "RGBA")
    c = np.float32(DIRT) * m[..., :3] / max(float(m[..., :3].mean()), 0.05)
    return Image.fromarray(c.clip(0, 255).astype(np.uint8), "RGB")


def packed(img):
    """(kind, bytes) of a picture for the page: JPEG, or WebP / PNG when parts of it are see-through."""
    from PIL import features
    f = io.BytesIO()
    if img.mode != "RGBA" or img.getextrema()[3][0] >= 250:
        img.convert("RGB").save(f, "JPEG", quality=88)
        return "jpeg", f.getvalue()
    if features.check("webp"):
        img.save(f, "WEBP", quality=88, method=2)
        return "webp", f.getvalue()
    img.save(f, "PNG")
    return "png", f.getvalue()


def _build_whole(n, assets, say=None):
    """{"groups": [{"tex": index or None, "tint", "mode", "double"}], "shapes": [(pos, uv, tri)], "textures": [{"name",
    "field", "kind"}], "pictures": [bytes]}; groups and pictures nearest to the field first, uv for upright pictures."""
    by, seen, arch = {}, {}, _archive(n, assets)
    lvl = P.Materials(arch.get(f"assets/LevelEditor/baseball/Levels/Stadium{n:02d}A.plv"))
    # traffic stands at home plate until the game drives it round: left out
    waiting = {a.split("#")[0] for i, a, _ in lvl.instances() if a and f"/stadium{n:02d}.dae" not in a.lower() and not lvl.matrix(i)[1].any()}
    for mesh, mat, fx, p, uv, T, path, _ in segments(n, assets, say and (lambda done, total: say(50 * done // total, 100)), read=materials, archive=arch):
        if fx or path in waiting and np.linalg.norm(p[:, [0, 2]].mean(0)) < 15:
            continue
        if mat and len(T):                           # without a material the game draws nothing
            if SCREEN.search(mesh):                      # the game draws on the big screens itself: switched off here
                mat = dict(mat, tint=[0.01, 0.01, 0.012])
            key = (mat["tex"], mat["field"], tuple(mat["tint"]), mat["mode"], mat["double"])
            by.setdefault(key, []).append((np.float32(p), np.float32(np.c_[uv[:, 0], 1 - uv[:, 1]]), T))
    from PIL import Image
    rows = []
    for key, parts in by.items():
        off = np.cumsum([0] + [len(p) for p, _, _ in parts[:-1]])
        both = np.c_[np.concatenate([p for p, _, _ in parts]), np.concatenate([u for _, u, _ in parts])]
        tri = np.concatenate([t + o for (_, _, t), o in zip(parts, off)])
        # corners split only for the light the game bakes in are one corner here
        _, first, inv = np.unique(np.ascontiguousarray(both).view(np.dtype((np.void, both.dtype.itemsize * 5))).ravel(),
                                  return_index=True, return_inverse=True)
        both, tri = both[first], inv.reshape(-1)[tri].astype(np.uint32)
        p = both[:, :3]
        a, b, c = p[tri[:, 0]], p[tri[:, 1]], p[tri[:, 2]]
        area, mid = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2, (a + b + c) / 3
        seen[key[0]] = seen.get(key[0], 0) + float((area / (400 + (mid ** 2).sum(1))).sum())
        rows.append((float(np.median(np.linalg.norm(mid[:, [0, 2]], axis=1))), key, both[:, :3], both[:, 3:], tri))
    rows.sort(key=lambda r: (r[1][1] is None, r[0]))         # the field, then outwards
    sharp, textures, pictures, index = set(sorted(seen, key=seen.get, reverse=True)[:BIGGEST]), [], [], {}
    for i, (_, (tex, field, *_), *_) in enumerate(rows):
        if say:
            say(50 + 50 * i // len(rows), 100)
        if (tex, field) in index:
            continue
        index[tex, field] = None
        blob = arch.get(tex) if tex and not P.EFFECT_TEX.search(tex) else None
        if blob is None:
            continue
        try:
            img = _picture(blob, 2048 if field else SHARP if tex in sharp else SOFT)
        except (ValueError, KeyError, AttributeError, NotImplementedError):       # a kind of picture phyretex can't read: plain
            continue
        img = (field_picture(img, field) if field else img).transpose(Image.FLIP_TOP_BOTTOM)     # parks are stored upside down
        index[tex, field] = len(textures)
        kind, data = packed(img)
        textures.append({"name": tex_name(tex), "field": field, "kind": kind})
        pictures.append(data)
    # a see-through shape without its picture would be a solid sheet. shortcut: DXT3 pictures (Peril Point's far trees) aren't read
    rows = [r for r in rows if r[1][3] in ("solid", "glow") or index[r[1][0], r[1][1]] is not None]
    groups = [{"tex": index[k[0], k[1]], "name": tex_name(k[0]), "tint": list(k[2]), "mode": k[3], "double": k[4]} for _, k, *_ in rows]
    return {"groups": groups, "shapes": [(p, uv, t) for *_, p, uv, t in rows], "textures": textures, "pictures": pictures}


def whole(n, assets, cache_root, say=None):
    """_build_whole()'s data from the cache, built (and cached) first when missing or out of date."""
    path = os.path.join(cache_root, f"Whole{n:02d}-{WHOLE}{cache_key(n, assets)}.npz")
    if os.path.exists(path):
        try:
            with np.load(path) as z:
                meta = json.loads(str(z["meta"]))
                raw, at = bytes(z["pictures"]), np.cumsum([0] + meta.pop("sizes")).tolist()
                return {**meta, "shapes": [(z[f"p{i}"], z[f"uv{i}"], z[f"t{i}"]) for i in range(len(meta["groups"]))],
                        "pictures": [raw[a:b] for a, b in zip(at, at[1:])]}
        except (OSError, ValueError, KeyError):
            pass                                        # damaged cache: build again
    data = _build_whole(n, assets, say)
    os.makedirs(cache_root, exist_ok=True)
    for f in os.listdir(cache_root):                    # older caches of this park
        if f.startswith(f"Whole{n:02d}-"):
            os.remove(os.path.join(cache_root, f))
    arrs = {k + str(i): a for i, shape in enumerate(data["shapes"]) for k, a in zip(("p", "uv", "t"), shape)}
    meta = {"groups": data["groups"], "textures": data["textures"], "sizes": [len(b) for b in data["pictures"]]}
    np.savez(path + ".tmp.npz", meta=np.array(json.dumps(meta)), pictures=np.frombuffer(b"".join(data["pictures"]), np.uint8), **arrs)
    os.replace(path + ".tmp.npz", path)
    return data
