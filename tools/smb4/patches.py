"""Uniform patches: the player's PNG on any part of the jersey, the cap, the batting helmet or the pants (op "patch").

A patch lies on the cloth like a real one: from its middle outwards every point of the game's own shape gets a place on the
flat picture by walking along the surface (_walk), so nothing stretches, mirrors or breaks at a seam. All patches of one
uniform on one part go into one see-through picture, on layer 8 of that part: over the game's own colours, name, number and
logo. The jersey needs one picture per body type; the caps of all heads share one picture, the helmets three.

    op    {"op": "patch", "place": "cap_left", "png": "logo.png", "uniform": {...}, "size": 0.05, "up": 0, "across": 0, "turn": 0}
          size = the picture's longer side, metres; up / across = metres up and to the right as seen from outside; turn =
          degrees clockwise. "hide_logo": true takes the game's own team logo off that part (cap, helmet, front of the jersey).
    PLACES                      the table of places, for the window
    check(op), ops(rec), records(ops, picture)       as in gearlook.py
    shapes(part, ...), bake(patches, mesh)           the 3D view: the cloth, and its picture
    apply(manager, rules, items, added)              called by modmgr when mods are applied
"""
import functools
import hashlib
import heapq
import json
import struct

from . import charrules as R, gear3d, gearuv, sleeves
from .cluster import lists, namespace

import numpy as np  # noqa: E402  (gear3d adds the user site-packages)

LAYER = 8                                         # 0-7 are the game's on the jersey, 0-4 on caps and helmets, 0-3 on pants
FRONT, BACK, LEFT, RIGHT, TOP = (0, 0, 1), (0, 0, -1), (1, 0, 0), (-1, 0, 0), (0, 1, 0)
# where the game puts its own things on a jersey: name -> (which of the extra uv sets, its u where that thing's picture starts)
ZONES = {"logo": (0, 0), "name": (0, 2), "number": (1, 8)}

# place -> part, label, seen from, middle, usual size, note.
# Middle, jersey: (zone, across, up) with -1..1 = the edges of the game's logo / name / number on that body; from a side
# "across" is metres forward of the middle. Cap and helmet: metres on the usual head (the other heads share its picture).
# Pants: (None, across, metres below the waist). Collar: degrees round the neck from the front, to the player's left; those
# are worked into the collar's own cloth by clothes.py, not put on a layer.
_LOW = "Can cover the small front number, if the uniform has one on that side."
_LOGO = "Covers the game's own logo."
_VEST = "Not on sleeveless jerseys."
_NECK = "Shows on players who wear a turtleneck or mock neck (add it under Gear and clothes)."
PLACES = {
    "sleeve_left": ("jersey", "Left sleeve", LEFT, None, 0.10, _VEST),
    "sleeve_right": ("jersey", "Right sleeve", RIGHT, None, 0.10, _VEST),
    "chest_left": ("jersey", "Left chest", FRONT, ("logo", 0.62, 0.72), 0.06, ""),
    "chest_right": ("jersey", "Right chest", FRONT, ("logo", -0.62, 0.72), 0.06, ""),
    "chest_top": ("jersey", "Chest, under the collar", FRONT, ("logo", 0, 0.78), 0.045, ""),
    "chest_middle": ("jersey", "Middle of the chest", FRONT, ("logo", 0, 0), 0.20, _LOGO),
    "nape": ("jersey", "Back of the neck, above the name", BACK, ("name", 0, 1.45), 0.045, ""),
    "lower_back": ("jersey", "Lower back, under the number", BACK, ("number", 0, -1.25), 0.05, ""),
    "hem_left": ("jersey", "Left front, above the belt", FRONT, ("logo", 0.62, -0.95), 0.06, _LOW),
    "hem_right": ("jersey", "Right front, above the belt", FRONT, ("logo", -0.62, -0.95), 0.06, _LOW),
    "side_left": ("jersey", "Left side, under the arm", LEFT, ("logo", 0, -0.45), 0.08, ""),
    "side_right": ("jersey", "Right side, under the arm", RIGHT, ("logo", 0, -0.45), 0.08, ""),
    "cap_front": ("cap", "Front of the cap", FRONT, (0, 1.920), 0.06, _LOGO),
    "cap_left": ("cap", "Left side of the cap", LEFT, (-0.005, 1.893), 0.05, ""),
    "cap_right": ("cap", "Right side of the cap", RIGHT, (-0.005, 1.893), 0.05, ""),
    "cap_back": ("cap", "Back of the cap", BACK, (0, 1.875), 0.05, ""),
    "bill_top": ("cap", "Top of the bill", TOP, (0, 0.175), 0.05, ""),
    "helmet_front": ("helmet", "Front of the batting helmet", FRONT, (0, 1.925), 0.06, _LOGO),
    "helmet_left": ("helmet", "Left side of the batting helmet", LEFT, (-0.02, 1.885), 0.06, ""),
    "helmet_right": ("helmet", "Right side of the batting helmet", RIGHT, (-0.02, 1.885), 0.06, ""),
    "helmet_back": ("helmet", "Back of the batting helmet", BACK, (0, 1.85), 0.06, ""),
    "hip_left": ("pants", "Left hip", LEFT, (None, 0, 0.12), 0.06, ""),
    "hip_right": ("pants", "Right hip", RIGHT, (None, 0, 0.12), 0.06, ""),
    "thigh_left": ("pants", "Left thigh", FRONT, (None, 0.105, 0.30), 0.07, ""),
    "thigh_right": ("pants", "Right thigh", FRONT, (None, -0.105, 0.30), 0.07, ""),
    "collar_left": ("collar", "Turtleneck, left side of the neck", LEFT, (38,), 0.030, _NECK),
    "collar_right": ("collar", "Turtleneck, right side of the neck", RIGHT, (-38,), 0.030, _NECK),
    "collar_front": ("collar", "Turtleneck, front", FRONT, (0,), 0.030, _NECK),
    "collar_back": ("collar", "Turtleneck, back", BACK, (180,), 0.030, _NECK),
}
PARTS = {"jersey": "Jersey", "cap": "Cap", "helmet": "Batting helmet", "pants": "Pants", "collar": "Turtleneck or mock neck"}
STOCK_LOGO = {"jersey": (("JerseyMesh",), 4), "cap": (("Hat",), 4), "helmet": (("HelmetLeft", "HelmetRight"), 3)}   # and its layer
HEAD = "Head_Male_02"
RANGES = {"size": (0.01, 0.4), "up": (-0.3, 0.3), "across": (-0.3, 0.3), "turn": (-360, 360)}


def part(op):
    return "jersey" if op["op"] == "sleeve_logo" else PLACES[op["place"]][0]


def place(op):
    return "sleeve_" + op["side"] if op["op"] == "sleeve_logo" else op["place"]


def size(op):
    return op.get("size") or PLACES[place(op)][4]


def check(op):
    """What is wrong with a patch op of a mod, or None."""
    if not isinstance(op["place"], str) or op["place"] not in PLACES:
        return f"'place' must be one of {', '.join(PLACES)}"
    for k, (lo, hi) in RANGES.items():
        v = op.get(k, lo)
        if type(v) not in (int, float) or not lo <= v <= hi:
            return f"'{k}' must be a number from {lo} to {hi}"
    if not isinstance(op.get("hide_logo", False), bool) or (op.get("hide_logo") and part(op) not in STOCK_LOGO):
        return "'hide_logo' must be true or false (only jerseys, caps and helmets have a logo)"
    return None


# ---------- the cloth ----------
@functools.lru_cache(maxsize=64)
def _zones(mesh, assets):
    """{"logo": (middle x, half width, middle y, half height), ...} in metres: where the game puts its own logo, name and
    number on this jersey, from the extra uv sets of its most detailed level."""
    b = gear3d._part(gearuv.BODY + mesh + ".DAE", assets)
    _, cls, _, s = namespace(b)
    names, L = [s(c[2]) for c in cls], lists(b)[0]
    db, vs, cpu, sg = (next(x for x in L if names[x["cid"] - 1] == w)
                       for w in ("PDataBlock", "PVertexStream", "CPUDataBlock", "PMeshSegment"))
    at, best = 0, []
    for k in range(sg["count"]):
        n = b[sg["objects"] + 49 * k + 17]
        level = [(struct.unpack_from("<I", b, db["objects"] + 27 * i + 4)[0], b[vs["objects"] + 7 * i + 5],
                  cpu["arrays"] + struct.unpack_from("<I", b, db["objects"] + 27 * i + 19)[0]) for i in range(at, at + n)]
        best, at = max(best, level, key=lambda q: q[0][0] if q else 0), at + n
    half = [np.frombuffer(b, "<f2", 4 * n, o).reshape(-1, 4)[:, :2].astype(np.float64) for n, kind, o in best if kind == 7]
    P = gear3d._mesh(mesh, assets)[0].astype(np.float64)
    out = {}
    for z, (k, start) in ZONES.items():
        uv = half[2 + k] - [start, 0]                    # the first two are the normals and the picture's own uv
        on = (np.abs(uv - 0.5) <= 0.5).all(1) & (P[:, 2] * (1 if z == "logo" else -1) > 0)
        fit = np.linalg.lstsq(np.c_[uv[on] - 0.5, np.ones(on.sum())], P[on, :2], rcond=None)[0]
        out[z] = (float(fit[2, 0]), abs(float(fit[0, 0])) / 2, float(fit[2, 1]), abs(float(fit[1, 1])) / 2)
    return out


@functools.lru_cache(maxsize=64)
def _cloth(mesh, assets):
    """(pos, uv, tri, the welded point of each point, and of those: position, normal, neighbours) of a part's shape."""
    P, UV, T = gear3d._mesh(mesh, assets)
    _, first, weld = np.unique(np.round(P, 4), axis=0, return_index=True, return_inverse=True)
    weld, W = weld.ravel(), P[first].astype(np.float64)
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]).astype(np.float64)
    N = np.zeros_like(W)
    for k in range(3):
        np.add.at(N, weld[T[:, k]], n)
    N /= np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]
    near = [set() for _ in W]
    for a, b, c in weld[T].tolist():
        near[a] |= {b, c}
        near[b] |= {a, c}
        near[c] |= {a, b}
    return P, UV, T, weld, W, N, [sorted(s - {i}) for i, s in enumerate(near)]


def _weights(flat, tri, x, y):
    """(area, weights of (x, y)) of every triangle of a flat shape."""
    a, b, c = (flat[tri[:, k]] for k in range(3))
    cross = lambda u, v: u[:, 0] * v[:, 1] - v[:, 0] * u[:, 1]
    with np.errstate(divide="ignore", invalid="ignore"):          # triangles without a size, points out of reach
        area, p = cross(b - a, c - a), np.float64([x, y]) - a
        w1, w2 = cross(p, c - a) / area, cross(b - a, p) / area
        return area, np.c_[1 - w1 - w2, w1, w2]


def _unit(v):
    return v / max(np.linalg.norm(v), 1e-12)


def _start(op, mesh, cloth, assets):
    """The middle of an op's place on this shape: (triangle, weights in it, up)."""
    _, _, way, mid, _, _ = PLACES[place(op)]
    P, T, side = cloth[0].astype(np.float64), cloth[2], way in (LEFT, RIGHT)
    if len(mid) == 2:
        x, y = mid
    elif mid[0] is None:
        x, y = mid[1], P[:, 1].max() - mid[2]
    else:
        cx, w, cy, h = _zones(mesh, assets)[mid[0]]
        x, y = mid[1] if side else cx + mid[1] * w, cy + mid[2] * h
    if side and len(mid) == 3:                           # from the middle of the body, front to back, at that height
        ring = P[np.abs(P[:, 1] - y) < 0.04, 2]
        x += (ring.min() + ring.max()) / 2
    up = np.float64((0, 0, -1) if way is TOP else (0, 1, 0))
    x, y = {FRONT: (x, y), BACK: (-x, y), LEFT: (-x, y), RIGHT: (x, y), TOP: (x, -y)}[way]       # to the right / up in this view
    area, w = _weights(np.c_[P @ np.cross(up, way), P @ up], T, x, y)
    on = np.flatnonzero((area > 1e-12) & (w >= -1e-6).all(1))        # cloth that faces the viewer
    if not len(on):
        raise ValueError(f"{place(op)} is not on the cloth of {mesh}")
    t = on[((P[T[on]] @ np.float64(way)) * w[on]).sum(1).argmax()]    # the outermost
    return T[t], w[t], up


def _walk(cloth, corners, w, up, reach):
    """(flat, right): the place of each welded point in metres (right, up) from the start and what "right" is there, NaN out
    of reach. Walks outwards: each point is placed from its neighbours that already have a place, along the surface."""
    _, _, _, weld, W, N, near = cloth
    c = weld[corners]
    mid, n0 = w @ W[c], _unit(w @ N[c])
    right = _unit(np.cross(up, n0))
    turn = lambda r, n: _unit(r - n * (r @ n))
    step = lambda d, r, n: np.linalg.norm(d) * _unit(np.array([d @ r, d @ np.cross(n, r)]))
    flat, way = np.full((len(W), 2), np.nan), np.full((len(W), 3), np.nan)
    start = {int(i) for i in c}
    best = {i: float(np.linalg.norm(W[i] - mid)) for i in start}
    heap, done = [(d, i) for i, d in best.items()], set()
    heapq.heapify(heap)
    while heap:
        d, i = heapq.heappop(heap)
        if i in done:
            continue
        rows = [(mid, n0, right, np.zeros(2))] if i in start else [(W[j], N[j], way[j], flat[j]) for j in near[i] if j in done]
        k = np.array([1 / max(np.linalg.norm(W[i] - p), 1e-6) for p, _, _, _ in rows])
        k /= k.sum()
        way[i] = _unit(sum(a * turn(r, N[i]) for a, (_, _, r, _) in zip(k, rows)))
        flat[i] = sum(a * (f + (step(W[i] - p, r, n) + step(W[i] - p, way[i], N[i])) / 2) for a, (p, n, r, f) in zip(k, rows))
        done.add(i)
        for j in near[i]:
            far = d + float(np.linalg.norm(W[j] - W[i]))
            if j not in done and far < best.get(j, reach):
                best[j] = far
                heapq.heappush(heap, (far, j))
    return flat, way


def lay(op, mesh, assets=None):
    """(pos, uv, all triangles, those near the patch, flat) as sleeves.paint takes them, or None: no such cloth on this shape."""
    assets, at = assets or gear3d.T.smb4paths.ASSETS, place(op)
    if at.startswith("sleeve_"):
        body = mesh.split("_Jersey_")[0][len("Player_"):].replace("_", "")
        return None if mesh.endswith("Sleeveless") else sleeves.lay(dict(op, side=at[len("sleeve_"):]), body, assets)
    cloth = _cloth(mesh, assets)
    P, UV, T, weld, _, N, _ = cloth
    corners, w, up = _start(op, mesh, cloth, assets)
    x, y = float(op.get("across", 0)), float(op.get("up", 0))
    if x or y:                                           # go there first, so the patch lies flat from its own middle
        flat, way = _walk(cloth, corners, w, up, float(np.hypot(x, y)) * 1.3 + 0.05)
        area, ww = _weights(flat, weld[T], x, y)
        past = np.where(np.isfinite(ww).all(1) & (area > 0), np.maximum(-ww, 0).sum(1), np.inf)
        k = int(past.argmin())                           # past the edge of the cloth: the piece of it nearest to there
        corners, w = T[k], np.clip(ww[k], 0, None) / np.clip(ww[k], 0, None).sum()
        up = np.cross(_unit(w @ N[weld[corners]]), _unit(w @ way[weld[corners]]))
    flat = sleeves.turned(_walk(cloth, corners, w, up, size(op) * 0.75 + 0.04)[0], op.get("turn", 0))[weld]
    return P, UV, T, T[np.isfinite(flat[T]).all((1, 2))], flat


def bake(ops_, mesh, assets=None):
    """Patch and sleeve_logo ops ("png" = path or PIL image) of one part in one see-through picture for one of its shapes
    (Head_Male_02_Hat), laid out as the game stores it (upside down); later ones lie on top."""
    out = np.zeros((sleeves.SIZE, sleeves.SIZE, 4), np.float32)
    for op in ops_:
        at = lay(op, mesh, assets)
        if at is None:
            continue
        one = np.zeros_like(out)
        sleeves.paint(one, op["png"], size(op), *at, pads=(2, 0.6))
        rows, cols = np.flatnonzero(one[..., 3].any(1)), np.flatnonzero(one[..., 3].any(0))
        if len(rows):
            box = slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)
            out[box] = one[box] + out[box] * (1 - one[box][..., 3:])
    return sleeves.finish(out)


# ---------- into the game ----------
_TPL = "characters/baseball/Heads/maps/Head_Male_InnerMouth.png.mt.stream"         # a see-through 1024 picture
_leaf = lambda opt, *o: [(R.LEAF, 1, opt[o])]


def targets(d, which, uniform):
    """[(mesh names in the rules, a shape that has that picture, condition)]: one picture each. A one-player uniform names
    its body, so that player needs one jersey picture only."""
    opt = R.options(d)
    li = R._list(d, "Option")
    cat, name = R._strings(d, li, 0), R._strings(d, li, 5)
    if which == "cap":
        return [(("Hat",), HEAD + "_Hat", [])]
    if which == "helmet":                                # one flap (a shape and a picture layout per side) or two
        one, two = _leaf(opt, "Helmet", 0), _leaf(opt, "Helmet", 1)
        return [(("HelmetLeft",), HEAD + "_Helmet_01_Left", one), (("HelmetRight",), HEAD + "_Helmet_01_Right", one),
                (("HelmetLeft", "HelmetRight"), HEAD + "_Helmet_02", two)]
    bodies = [k for k in cat if cat[k] == "Body" and name[k] in sleeves.BODIES and
              ("Body" not in uniform or opt["Body", uniform["Body"]] == k)]
    mesh = lambda k: "Player_" + ("Female_" if name[k].startswith("Female") else "Male_") + name[k].split("ale", 1)[1]
    if which == "jersey":
        cut = "Sleeveless" if name[opt["JerseyStyle", uniform["JerseyStyle"]]].startswith("Sleeveless") else "Classic"
        return [(("JerseyMesh",), f"{mesh(k)}_Jersey_{cut}", [(R.LEAF, 1, k)]) for k in bodies]
    # pants: a picture per body and leg length; the game's own shadow picture rules know which one is worn (catchers wear short ones)
    li = R._list(d, "Texture2DCharacterMaterialArgument")
    nodes, param, on, files = R._Nodes(d), R._params(d, li), R._strings(d, li, 0), R._strings(d, li, R.FILE)
    style, out = opt["PantPattern", uniform["PantPattern"]], []
    for k, f in files.items():
        if on.get(k) == "Pants" and param.get(k) == "AmbientOcclusionMap":
            cond = R._condition(d, nodes, li, k)
            if any(o == style for _, _, o in cond) and any(mesh(b) + "_" in f for b in bodies):
                out.append((("Pants",), f.rsplit("/", 1)[-1].split("_AO.png")[0], cond))
    return out


def layer(d, pictures, uniform, but=()):
    """See-through pictures on LAYER for one uniform. pictures: [(mesh names, new file, condition)]; but: uniforms inside this
    one (a player of the team) with pictures of their own."""
    team, p = R._without(d, R._team(d, uniform), but), f"Layer{LAYER}_"
    rows = [("Texture2D", p + "AlbedoMap", m, R._all([cond, team]), file) for meshes, file, cond in pictures for m in meshes]
    for m in dict.fromkeys(r[2] for r in rows):
        rows += [("Int32", p + "UVSet", m, team, 1), ("Int32", p + "BlendMode", m, team, 0), ("Int32", p + "LayerOptions", m, team, 257),
                 ("Int32", f"_switchUseLayer{LAYER}", m, team, 1), ("Float", p + "UOffset", m, team, 0.0)]
    R.add_rules(d, rows)


def no_logo(d, which, uniform, but=()):
    """Take the game's own team logo off a part of one uniform: its layer is switched off."""
    team, nodes, li = R._without(d, R._team(d, uniform), but), R._Nodes(d), R._list(d, "Int32CharacterMaterialArgument")
    meshes, n = STOCK_LOGO[which]
    on, param = R._strings(d, li, 0), R._params(d, li)
    for k in [k for k, m in on.items() if m in meshes and param.get(k) == f"_switchUseLayer{n}"]:
        R._set_condition(d, nodes, li, k, R._all([R._condition(d, nodes, li, k), [(R.NOT, 1 + len(team), None)] + team]))
    R.add_rules(d, [("Int32", f"_switchUseLayer{n}", m, team, 0) for m in meshes])


def plan(ops_):
    """[(part, uniform, its patches in drawing order, uniforms inside it that have their own)] of patch and sleeve_logo ops.
    A uniform inside another one (a player of the team, or a team next to an old pack's four values) also wears the wider
    one's patches, but for the places where it has its own."""
    by = {}
    for op in ops_:
        by.setdefault(part(op), {}).setdefault(json.dumps(op["uniform"], sort_keys=True), []).append(op)
    out = []
    for which, group in sorted(by.items()):
        unis = {k: json.loads(k) for k in group}
        for k, u in sorted(unis.items(), key=lambda x: (len(x[1]), x[0])):
            wide = sorted((w for w in unis if unis[w].items() < u.items()), key=lambda w: len(unis[w]))
            mine = {place(o) for o in group[k]}
            worn = [o for w in wide for o in group[w] if place(o) not in mine] + group[k]
            out.append((which, u, worn, [unis[w] for w in unis if unis[w].items() > u.items()]))
    return out


def apply(mgr, rules, items, added):
    """The patch and sleeve_logo ops of all mods, [(mod id, op with "png" as a full path)], into the rulebook and new files."""
    import phyretex
    from . import logoagx
    from .modmgr import ModError
    items = [(mid, op) for mid, op in items if part(op) != "collar"]       # those are clothes.py's
    ids = {id(op): mid for mid, op in items}
    tpl, made = phyretex.inflate(open(mgr.original_path(_TPL), "rb").read()), {}
    t = phyretex.parse(tpl)
    seen = lambda op: hashlib.sha1(open(op["png"], "rb").read()).hexdigest()
    try:
        for which, uniform, worn, but in plan([op for _, op in items]):
            mid, pictures = ids[id(worn[-1])], []
            look = [[place(o), size(o), *(o.get(k, 0) for k in ("up", "across", "turn")), seen(o)] for o in worn]
            for meshes, shape, cond in targets(rules, which, uniform):
                mgr._cancel_point()
                tag = hashlib.sha1(json.dumps([shape, look]).encode()).hexdigest()[:8]     # uniforms with the same patches share it
                if tag not in made:
                    img = bake(worn, shape, mgr.assets)
                    made[tag] = None
                    if img.getextrema()[3][1]:
                        new = mgr._new_file(f"characters/baseball/Bodies/maps/Patch_{shape}_T{tag}_ALB.png.mt.stream", mid)
                        added[new] = phyretex.deflate(logoagx.texture_cluster(tpl, "assets/" + new[:-len(R.STREAM)], mgr._pixels(t, img, mid)))
                        made[tag] = "assets/" + new
                if made[tag]:
                    pictures.append((meshes, made[tag], cond))
            if pictures:                                 # none: only sleeve patches, on a sleeveless jersey
                layer(rules, pictures, uniform, but)
            if any(o.get("hide_logo") for o in worn):
                no_logo(rules, which, uniform, but)
            mgr.say(f"{mid}: {len(worn)} patch{'es' if len(worn) > 1 else ''} on the {PARTS[which].lower()} for "
                    f"{mgr._who({'uniform': uniform})} ({len(pictures)} pictures)")
    except (OSError, KeyError, ValueError) as e:
        raise ModError(f"{', '.join(sorted(set(ids.values())))}: patch: {e}") from None


# ---------- the window's records ----------
# {"picture": PIL image, "place", "size", "up", "across", "turn", "hide_logo", "target": {"team", "uniforms": [{"name",
#  "values"}], "player": {"name", "values"} or None} or None}
KEYS = ("place", "size", "up", "across", "turn", "hide_logo")


def ops(rec, png):
    """The patch ops of a record whose picture is saved in the pack as `png`."""
    t, seen, out = rec["target"], [], []
    who = t.get("player")
    for u in t["uniforms"]:
        values = {**u["values"], **(who["values"] if who else {})}
        if values not in seen:                           # home and alternate can be the same uniform to the game
            seen.append(values)
            out.append(dict({"op": "patch", "png": png, "uniform": values, "team": t["team"], "wears": u["name"]},
                            **{k: rec[k] for k in KEYS if rec.get(k) or k in ("place", "size")}, **({"player": who["name"]} if who else {})))
    return out


def records(ops_, picture):
    """Records of a pack's patch ops (the reverse of ops()); picture(png) -> PIL image."""
    out = []
    for o in ops_:
        n = dict({"place": o["place"], "hide_logo": bool(o.get("hide_logo"))}, size=float(size(o)),
                 **{k: float(o.get(k, 0)) for k in ("up", "across", "turn")})
        own = {k: v for k, v in o["uniform"].items() if k in R.PLAYER}
        t = {"team": str(o.get("team") or "One team"),
             "player": {"name": str(o.get("player") or "One player"), "values": own} if own else None}
        u = {"name": str(o.get("wears") or "Uniform"), "values": {k: v for k, v in o["uniform"].items() if k not in R.PLAYER}}
        same = next((r for r in out if r["png"] == o["png"] and all(r[k] == n[k] for k in KEYS) and
                     all(r["target"][k] == t[k] for k in t) and u not in r["target"]["uniforms"]), None)
        if same:
            same["target"]["uniforms"].append(u)
        else:
            out.append(dict(n, png=o["png"], picture=picture(o["png"]), n=len(out) + 1, target=dict(t, uniforms=[u])))
    for r in out:
        del r["png"]
    return out


def shapes(which, body="MaleAverage", cut="Classic", helmet="01_Left", assets=None):
    """For the 3D view: (the shape's name for bake(), its (pos, uv, tri), the player round it as (pos, tri)). The uvs point
    into bake()'s picture turned upright (FLIP_TOP_BOTTOM)."""
    sex = "Female" if body.startswith("Female") else "Male"
    b = f"Player_{sex}_{body[len(sex):]}"
    jersey, arms, pants = f"{b}_Jersey_{cut}", [b + "_Arm_Right", b + "_Arm_Left"], b + "_Pants_BootCut"
    shape, near = {"jersey": (jersey, [*arms, pants, f"Head_{sex}_01"]), "pants": (pants, [jersey, *arms]),
                   "cap": (HEAD + "_Hat", [HEAD]), "helmet": (f"{HEAD}_Helmet_{helmet}", [HEAD])}[which]
    return shape, gear3d._mesh(shape, assets), gear3d.joined(near + ([f"Player_{sex}_Cleats_MidCut_01"] if which in ("jersey", "pants") else []), assets)
