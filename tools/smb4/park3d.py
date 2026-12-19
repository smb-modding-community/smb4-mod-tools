"""The Texture Tool's 3D view data: a park's shapes by albedo picture + a light grey outline of the whole park.

Read from the player's own install at run time (the same walk as parkexport.export_park) and cached per park in the
tool's state folder; nothing of the game ships. Y-up metres (game x, z, -y), like the reference export.

    data = load(5, assets, cache_root, say)     # {"outline": (pos float32 (N,3), tri uint32 (M,3)),
                                                #  "textures": {name: (pos, uv float32 (N,2), tri)}}
    places(data, "Detroit_FieldWall01_ALB.png") # -> [(pos, uv, tri)] one per place (connected group), [] = unused
"""
import hashlib
import json
import os
import re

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


def walk(n, assets, say=None):
    for _name, *seg in segments(n, assets, say):
        yield tuple(seg[:5])


def segments(n, assets, say=None, only=None, index=None):
    """Yield (mesh name, albedo path or None, effect?, world positions (N,3) Y-up, uv (N,2), triangles (M,3), cluster
    path, segment number) per segment (only: a set of mesh names to read, others are skipped; index: as in
    parkexport.Archives, e.g. to read smb4mm's originals).
    shortcut: repeats export_park's instance walk instead of sharing it, to leave the exporter untouched."""
    park = f"Stadium{n:02d}"
    A = P.Archives([a for a in archives(n) if P.mtarchive.chunk_files(a, assets)], assets, index)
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
        albs = lvl.albedos(inst)
        local = [(np.eye(3), np.zeros(3))]
        if not path.lower().endswith(f"/{park}.dae".lower()):
            own = [k for k, _a, tgt in M.instances() if tgt == mk]
            if own:
                local = [M.matrix(k) for k in own]
                albs = albs or M.albedos(own[0])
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
