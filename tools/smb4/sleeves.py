"""Sleeve logos: the player's PNG wrapped on a jersey sleeve, baked into one see-through picture per body type.

The jersey shapes are read from the player's own install (smb4/gear3d.py); nothing of the game ships. Metres, Y up, the
player looks at +z, so their left arm is at +x. In the resting pose the arms hang about 30 degrees below level.

    bake([{"side": "left", "png": path or PIL image, "size": 0.1, "up": 0, "across": 0, "turn": 0}], body) -> RGBA picture, laid
    out as the game stores it (upside down), SIZE x SIZE.  size = the logo's longer side; up = towards the shoulder.
"""
import math

from . import gear3d

import numpy as np  # noqa: E402  (gear3d adds the user site-packages)

BODIES = ("MaleAverage", "MaleBeefy", "MaleRipped", "MaleSkinny", "FemalePetite", "FemaleAthletic", "FemaleBeefy")
SIDES = ("left", "right")
SIZE = 1024
LOGO = 0.10                                       # default size of the logo, metres
ARM = np.float32([0.86, -0.51, 0])                # down the left arm, resting pose (from the cuffs' own planes)


def _mesh_name(body):
    sex = "Female" if body.startswith("Female") else "Male"
    return f"Player_{sex}_{body[len(sex):]}_Jersey_Classic"


def sleeve(body, side, assets=None):
    """(pos, uv, tri) of one sleeve: the biggest piece of cloth of the jersey out at that arm."""
    P, UV, T = gear3d._mesh(_mesh_name(body), assets)
    _, weld = np.unique(np.round(np.c_[P, UV], 4), axis=0, return_inverse=True)
    lab, tri = np.arange(weld.max() + 1), weld.ravel()[T]
    while True:                                   # spread the lowest label over connected triangles
        low = lab[tri].min(1)
        new = lab.copy()
        np.minimum.at(new, tri.ravel(), np.repeat(low, 3))
        if (new == lab).all():
            break
        lab = new
    part, sign = lab[tri[:, 0]], 1 if side == "left" else -1
    out = [T[part == k] for k in np.unique(part)]
    return P, UV, max((t for t in out if sign * P[t][..., 0].mean() > 0.15), key=len)


def _frame(P, tri, side):
    """(middle, down the arm, outwards, to the right as seen from outside, radius)"""
    m = np.float32([1 if side == "left" else -1, 1, 1])
    down = ARM * m
    out = np.float32([-ARM[1], ARM[0], 0]) * m
    right = np.cross(out, down)                   # = forward x up of a viewer facing the sleeve
    v = P[np.unique(tri)]
    mid = (v.min(0) + v.max(0)) / 2
    t = (v - mid) @ down
    mid = mid + down * (t.min() + t.max()) / 2
    r = (v - mid) @ out
    return mid, down, out, right, float(r[r > 0].max())


def lay(logo, body, assets=None):
    """(pos, uv, all the sleeve's triangles, those to draw on, flat) of a logo on its sleeve: flat = each point of the cloth in
    metres from the logo's middle, to the right and up as seen from outside."""
    P, UV, cloth = sleeve(body, logo["side"], assets)
    mid, down, out, right, radius = _frame(P, cloth, logo["side"])
    q = P - mid
    a, b = q @ right, q @ out
    # wrapped round the arm: angle x radius across, distance along the arm up
    flat = np.c_[np.arctan2(a, b) * radius - logo.get("across", 0), -(q @ down) - logo.get("up", 0)]
    flat = turned(flat, logo.get("turn", 0))
    n = np.cross(P[cloth[:, 1]] - P[cloth[:, 0]], P[cloth[:, 2]] - P[cloth[:, 0]])
    c = q[cloth].mean(1)
    c -= (c @ down)[:, None] * down                      # from the arm's middle line to the cloth
    tri = cloth[((n * c).sum(1) > 0) & (c @ out > 0)]      # the outer half, not the hem folded inside the cuff
    return P, UV, cloth, tri[np.ptp(flat[tri][..., 0], 1) <= radius * 3], flat      # nor across the seam under the arm


def turned(flat, turn):
    """turn > 0: clockwise as seen from outside."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return flat @ np.float32([[c, s], [-s, c]])


def paint(canvas, png, size, P, UV, cloth, tri, flat, pads=(0.6,)):
    """Draw a PNG (path or PIL image; its longer side = size) into a see-through picture (colour x alpha, alpha). pads: how
    many pixels past each triangle's edge, one round after the other (a wide first one hides the seams of the cloth)."""
    from PIL import Image
    px = np.c_[UV[:, 0], 1 - UV[:, 1]] * SIZE
    with (png.copy() if hasattr(png, "convert") else Image.open(png)) as im:
        im = im.convert("RGBA")
        e = cloth[:, [0, 1]].reshape(-1, 2)
        density = np.median(np.linalg.norm(px[e[:, 0]] - px[e[:, 1]], axis=1) /
                            np.maximum(np.linalg.norm(P[e[:, 0]] - P[e[:, 1]], axis=1), 1e-6))
        k = min(1.0, 2 * density * size / max(im.size))      # no finer than twice the cloth's picture: no shimmer
        im = np.asarray(im.convert("RGBa").resize([max(1, round(n * k)) for n in im.size], Image.LANCZOS),
                        np.float32) / 255
    h, w = im.shape[:2]
    im = np.pad(im, ((1, 1), (1, 1), (0, 0)))
    scale = max(w, h) / size                                 # picture pixels per metre
    near = tri[~(np.abs(flat[tri]).max(2) > size * 1.5).all(1)]
    for pad in pads:
        for t in near:
            p = px[t]
            x0, y0 = np.maximum(np.floor(p.min(0)).astype(int) - math.ceil(pad), 0)
            x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int) + math.ceil(pad) + 1, SIZE)
            X, Y = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
            M = np.linalg.det(np.c_[p, np.ones(3)])
            if abs(M) < 1e-6:
                continue
            w3 = np.stack([X + .5, Y + .5, np.ones(X.shape)], -1) @ np.linalg.inv(np.c_[p, np.ones(3)])
            inside = w3.min(-1) > -pad / math.sqrt(abs(M))   # about half a pixel over the edge: no gaps
            f = w3 @ flat[t]
            u, v = f[..., 0] * scale + w / 2 + .5, h / 2 - f[..., 1] * scale + .5
            inside &= (u > 0) & (u < w + 1) & (v > 0) & (v < h + 1)
            if not inside.any():
                continue
            u, v = u[inside], v[inside]
            i, j = np.minimum(u.astype(int), w), np.minimum(v.astype(int), h)
            fu, fv = (u - i)[:, None], (v - j)[:, None]
            got = ((im[j, i] * (1 - fu) + im[j, i + 1] * fu) * (1 - fv) +
                   (im[j + 1, i] * (1 - fu) + im[j + 1, i + 1] * fu) * fv)
            canvas[Y[inside], X[inside]] = got


def finish(canvas):
    """The canvas as a picture; where nothing is drawn it has the logos' mean colour, unseen, so edges don't darken."""
    from PIL import Image
    alpha = canvas[..., 3:]
    seen = alpha[..., 0] > 0
    rgb = np.where(alpha > 0, canvas[..., :3] / np.maximum(alpha, 1e-6),
                   canvas[..., :3].sum((0, 1)) / max(alpha.sum(), 1e-6) if seen.any() else 0)
    return Image.fromarray((np.concatenate([rgb, alpha], -1).clip(0, 1) * 255 + .5).astype(np.uint8), "RGBA")


def bake(logos, body, assets=None):
    canvas = np.zeros((SIZE, SIZE, 4), np.float32)          # colour x alpha, alpha (0..1)
    for logo in logos:
        paint(canvas, logo["png"], logo.get("size", LOGO), *lay(logo, body, assets))
    return finish(canvas)


# ---------- the Texture Tool's records (one PNG, one or both sleeves, one or more uniforms of a team) ----------
# {"picture": PIL image, "sides": ["left", "right"], "size", "up", "front": metres towards the player's front, "turn":
#  degrees clockwise as seen from outside (the left sleeve when on both; the right one is its mirror image),
#  "target": {"team": name, "uniforms": [{"name", "values"}]} or None}
RANGES = {"size": (0.01, 0.3), "up": (-0.2, 0.2), "front": (-0.2, 0.2), "turn": (-360, 360)}


def placed(rec):
    """[(side, {"size", "up", "across", "turn"})] of a record, as bake() and the sleeve_logo op take them."""
    both = len(rec["sides"]) == 2
    return [(s, {"size": rec["size"], "up": rec["up"], "across": rec["front"] if s == "right" else -rec["front"],
                 "turn": -rec["turn"] if both and s == "right" else rec["turn"]}) for s in SIDES if s in rec["sides"]]


def ops(rec, png):
    """The sleeve_logo ops of a record whose picture is saved in the pack as `png`."""
    seen, out = [], []
    for u in rec["target"]["uniforms"]:
        if u["values"] in seen:                          # home and alternate can be the same uniform to the game
            continue
        seen.append(u["values"])
        out += [dict({"op": "sleeve_logo", "side": s, "png": png, "uniform": u["values"]}, **at,
                     team=rec["target"]["team"], wears=u["name"]) for s, at in placed(rec)]
    return out


def records(ops_, picture):
    """Records of a pack's sleeve_logo ops (the reverse of ops()); picture(png) -> PIL image."""
    by = {}                                              # (png, uniform) -> {side: op}
    for o in ops_:
        by.setdefault((o["png"], tuple(sorted(o["uniform"].items()))), {})[o["side"]] = o
    out = []
    for (png, _), sides in by.items():
        val = lambda s, k: float(sides[s].get(k, LOGO if k == "size" else 0))
        num = lambda s: {"size": val(s, "size"), "up": val(s, "up"), "turn": val(s, "turn"),
                         "front": (val(s, "across") if s == "right" else -val(s, "across")) + 0.0}
        rows = [([s], num(s)) for s in SIDES if s in sides]
        if len(rows) == 2 and rows[0][1] == dict(rows[1][1], turn=-rows[1][1]["turn"]):
            rows = [(list(SIDES), rows[0][1])]
        for sd, n in rows:
            o = sides[sd[0]]
            u = {"name": str(o.get("wears") or "Uniform"), "values": dict(o["uniform"])}
            team = str(o.get("team") or "One team")
            same = next((r for r in out if (r["png"], r["sides"], r["target"]["team"]) == (png, sd, team)
                         and all(r[k] == n[k] for k in RANGES)), None)
            if same:
                same["target"]["uniforms"].append(u)
            else:
                out.append(dict(n, png=png, picture=picture(png), sides=sd, target={"team": team, "uniforms": [u]}))
    for i, r in enumerate(out, 1):
        r["n"] = i
        del r["png"]
    return out


def shapes(body, assets=None):
    """The jersey for the 3D view: ([right sleeve, left sleeve, the rest], player round it), as gear3d.places / body."""
    P, UV, T = gear3d._mesh(_mesh_name(body), assets)
    arms = [sleeve(body, s, assets)[2] for s in ("right", "left")]
    keys = lambda t: t[:, 0].astype(np.int64) * len(P) ** 2 + t[:, 1].astype(np.int64) * len(P) + t[:, 2]
    rest = T[~np.isin(keys(T), np.concatenate([keys(t) for t in arms]))]
    b = _mesh_name(body)[:-len("_Jersey_Classic")]
    sex = "Female" if body.startswith("Female") else "Male"
    round_it = gear3d.joined([b + "_Arm_Right", b + "_Arm_Left", b + "_Pants_BootCut", f"Player_{sex}_Cleats_MidCut_01",
                              f"Head_{sex}_01"], assets)
    return [gear3d._compact(P, UV, t) for t in arms + [rest]], round_it
