"""Clothing looks for players: short pants, an elastic waistband, an undershirt collar, necklaces (knowledge-base/formats/clothes.md). The shapes; no window code.

Each look changes the game's own part file of a body, read from the player's install: cloth is cut and own geometry is added
that moves with the cloth next to it (partmesh.py). Colours come from own layers of the player's material, on a small area
of the part's picture that shows nowhere (the lid inside the waist, or a free corner).

Frame: gear3d's (metres, Y up, the player looks at +z, their left is +x).
"""
import functools
import hashlib
import json
import re

from . import charrules as R, gear3d, partmesh as PM  # gear3d adds the user site-packages: numpy

import numpy as np  # noqa: E402

PIECES = {
    "pants": {"label": "Pants", "note": "Cut off above the knee, for every pants length. Knee bare, in compression wear, or the socks pulled up.",
              "styles": [("game", "The game's own"), ("short", "Above the knee"), ("short_tights", "Above the knee, compression"),
                         ("short_socks", "Above the knee, socks up")],
              "parts": [("under", "Compression", "short_tights")]},
    "waistband": {"label": "Waistband", "team_only": True,
                  "note": "A ribbed 1980s elastic band instead of the belt, for the whole team. Add one for each uniform that needs its own colours.",
                  "styles": [("game", "Belt (the game's own)"), ("elastic", "Elastic band")],
                  "parts": [("band", "Band", None), ("stripe1", "Outer stripes", None), ("stripe2", "Middle stripe", None)]},
    "neck": {"label": "Undershirt collar", "note": "A ribbed collar on the neck, under the jersey, made to the measure of each head.",
             "styles": [("game", "None (the game's own)"), ("mock", "Mock neck"), ("turtle", "Turtleneck")],
             "parts": [("cloth", "Cloth", None), ("edge", "Top edge", None)]},
    "necklace": {"label": "Necklace", "note": "Over the jersey, or under it: then it shows on the neck, and on the chest when the top buttons are open.",
                 "styles": [("game", "None (the game's own)"), ("chain", "Thin chain"), ("rope", "Thick rope chain"),
                            ("cord", "Braided cord"), ("pearls", "Pearls"),
                            ("chain_under", "Thin chain, under the jersey"), ("rope_under", "Thick rope chain, under the jersey"),
                            ("cord_under", "Braided cord, under the jersey"), ("pearls_under", "Pearls, under the jersey")],
                 "parts": [("main", "Colour", None), ("second", "Second colour", None)]},
    "jersey": {"label": "Jersey buttons", "note": "The top two buttons open. Shows the undershirt when the player wears one, else the chest. Only for jerseys with buttons.",
               "styles": [("game", "Buttoned (the game's own)"), ("open", "Top two open")], "parts": []},
}
SAMPLE = {"necklace": {"main": "#C79A45"}, "waistband": {"band": "#F2F2F2"}, "neck": {"cloth": "#1B1D22"}}
LEGS = ("pants", "waistband")                            # looks in the same shape file
TOPS = ("jersey", "necklace")
HEX = re.compile(r"#[0-9A-Fa-f]{6}")
BODY = "characters/baseball/Bodies/export/meshes/"
EXT = ".DAE.mt.stream"
BODIES = ("Female_Athletic", "Female_Petite", "Female_Beefy", "Male_Skinny", "Male_Average", "Male_Beefy", "Male_Ripped")
LENGTHS = ("BootCut", "AnkleCut", "ShinCut", "KneeCut")
KNEE = .555                                              # the knee joint, the same for every body
HEM = .618                                               # short pants end here, just above the kneecap
SOCK_TOP = {"short": .490, "short_tights": .490, "short_socks": HEM + .035}    # below the knee / pulled up under the pants
CUFF = .955                                              # men's sock picture: from here on a painted cuff seam, a dark line on a taller sock
UNDER = .460                                             # compression wear reaches down into the socks
AROUND = (24, 16, 12, 8)                                 # points round a leg per detail level


def _ease(x, a, b):
    x = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def _part(name, assets=None):
    return PM.Part(gear3d._part(BODY + name + ".DAE", assets or gear3d.T.smb4paths.ASSETS))


# ---------- the leg under the pants ----------
_ANGLES = np.radians(np.arange(0, 360, 10))
_HEIGHTS = np.arange(.36, .701, .01)


def _section(P, T, y, c):
    """How far the shape reaches from c = (x, z) at height y, for each of _ANGLES (0 = front, 90 = +x); nan = nothing there."""
    h = P[T, 1] - y
    seg = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        m = h[:, i] * h[:, j] < 0
        t = (h[:, i] / np.where(m, h[:, i] - h[:, j], 1))[:, None]
        q = P[T[:, i]] * (1 - t) + P[T[:, j]] * t
        seg.append(np.where(m[:, None], q[:, [0, 2]], np.nan))
    s = np.stack(seg, 1)
    s = s[np.isfinite(s[..., 0]).sum(1) == 2]
    ok = np.isfinite(s[..., 0])
    s = s[ok].reshape(-1, 2, 2) - c
    a, d = s[:, 0], s[:, 1] - s[:, 0]
    u = np.stack([np.sin(_ANGLES), np.cos(_ANGLES)], 1)
    cross = lambda p, q: p[..., 0] * q[..., 1] - p[..., 1] * q[..., 0]
    det = cross(u[:, None], d[None])
    with np.errstate(divide="ignore", invalid="ignore"):
        r, t = cross(a[None], d[None]) / det, cross(a[None], u[:, None]) / det
    r = np.where((t >= -1e-6) & (t <= 1 + 1e-6) & (r > 0), r, -1)
    out = r.max(1) if r.shape[1] else np.full(len(u), -1.0)
    return np.where(out > 0, out, np.nan)


class _Leg:
    """One bare leg from the middle of the calf to the thigh: the game's knee sock below, room under all four pants above."""

    def __init__(self, body, side, assets):
        half = lambda l: (l.P, l.T[(l.P[l.T][:, :, 0] * side > .004).all(1)])
        sock = half(_part(f"Player_{body}_Socks_KneeCut", assets).levels[0])
        pants = [half(l) for n in LENGTHS for l in _part(f"Player_{body}_Pants_{n}", assets).levels[:2]]
        self.boot = _part(f"Player_{body}_Pants_BootCut", assets).levels[0]
        ring = lambda P, y: P[np.abs(P[:, 1] - y) < .02][:, [0, 2]]
        low, high = ring(sock[0][np.unique(sock[1])], .43), ring(pants[0][0][np.unique(pants[0][1])], .66)
        self.c0, self.c1 = ((q.min(0) + q.max(0)) / 2 for q in (low, high))
        top = np.nanmin([_section(*p, .66, self.middle(.66)) for p in pants], 0) - .010
        self.sewn = max(.435, sock[0][np.unique(sock[1]), 1].max() - .045)       # the game's sock is used up to here
        R = []
        for y in _HEIGHTS:
            c = self.middle(y)
            r = _section(*sock, min(y, self.sewn), self.middle(min(y, self.sewn))) - .0025
            k = float(_ease(y, self.sewn, .66))
            r = r * (1 - k) + top * k
            deg = np.degrees(_ANGLES)
            front = np.exp(-(np.minimum(deg, 360 - deg) / 42) ** 2)
            back = np.exp(-((deg - 180) / 45) ** 2)
            r = r + front * (.007 * np.exp(-((y - .552) / .030) ** 2) - .003 * np.exp(-((y - .497) / .016) ** 2)) - \
                back * .006 * np.exp(-((y - .555) / .035) ** 2)
            if y >= HEM - .02:                           # always inside the cloth
                r = np.minimum(r, np.nanmin([_section(*p, min(y, .69), c) for p in pants], 0) - .005)
            R.append(r)
        R = np.array(R)
        R = np.where(np.isnan(R), np.nanmean(R, 1, keepdims=True), R)
        self.R = (np.roll(R, 1, 1) + 2 * R + np.roll(R, -1, 1)) / 4

    def middle(self, y):
        k = (np.asarray(y, float)[..., None] - .43) / .23
        return self.c0 * (1 - k) + self.c1 * k

    def radius(self, y, a):
        i = np.clip((np.asarray(y, float) - _HEIGHTS[0]) / .01, 0, len(_HEIGHTS) - 1.001)
        j = np.degrees(np.asarray(a, float)) % 360 / 10
        i0, j0 = i.astype(int), j.astype(int) % 36
        u, v, j1 = i - i0, j - np.floor(j), (j0 + 1) % 36
        R = self.R
        return (R[i0, j0] * (1 - v) + R[i0, j1] * v) * (1 - u) + (R[i0 + 1, j0] * (1 - v) + R[i0 + 1, j1] * v) * u

    def polar(self, P):
        q = P[:, [0, 2]] - self.middle(P[:, 1])
        return np.arctan2(q[:, 0], q[:, 1]), np.linalg.norm(q, axis=1)

    def at(self, y, a, r):
        """Points at height y, angle a, r metres from the middle."""
        c = self.middle(y)
        return np.stack([c[..., 0] + np.sin(a) * r, np.asarray(y, float) + 0 * r, c[..., 1] + np.cos(a) * r], -1)


@functools.lru_cache(32)
def _legs(body, assets=None):
    return _Leg(body, 1, assets), _Leg(body, -1, assets)


def _shares(level, source, at):
    """Bone shares for `level` at places, as another part (source level) moves there."""
    w, out = source.follow(at), np.zeros((len(at), level.W.shape[1]))
    for k, name in enumerate(source.bones):
        if name in level.bones:
            out[:, level.bones.index(name)] += w[:, k]
    return out / np.maximum(out.sum(1, keepdims=True), 1e-9)


# ---------- the lid inside the waist: a flat, evenly lit area of the pants picture ----------
def lid(level):
    """(u0, u1, v0, v1) inside the picture area of the lid that closes the pants at the top."""
    P, T = level.P, level.T
    top = P[:, 1].max()
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    n = PM.unit(n)
    c = P[T].mean(1)
    seed = (np.abs(n[:, 1]) > .8) & (c[:, 1] > top - .08) & (np.abs(c[:, 0]) < .05) & (np.abs(c[:, 2]) < .05)
    if not seed.any():
        raise ValueError("these pants have no lid at the waist")
    uv = level.UV[np.unique(T[seed])]
    lab = np.arange(len(P))
    while True:                                          # the whole island
        new = lab.copy()
        np.minimum.at(new, T.ravel(), np.repeat(lab[T].min(1), 3))
        if (new == lab).all():
            break
        lab = new
    same = lab == np.bincount(lab[T[seed][:, 0]]).argmax()
    uv = level.UV[same]
    a, b = uv.min(0), uv.max(0)
    m, h = (a + b) / 2, (b - a) / 2 * .66
    return tuple(float(round(x, 4)) for x in (m[0] - h[0], m[0] + h[0], m[1] - h[1], m[1] + h[1]))


# shares of the lid's width and height: the bare skin's, the compression wear's, the waistband's
SHARES = {"skin": (0, .16, 0, .36), "under": (0, .16, .64, 1), "band": (.24, 1, 0, 1)}


def _areas(box):
    u0, u1, v0, v1 = box
    return {k: (u0 + (u1 - u0) * a, u0 + (u1 - u0) * b, v0 + (v1 - v0) * c, v0 + (v1 - v0) * d) for k, (a, b, c, d) in SHARES.items()}


# ---------- short pants ----------
def shorten(part, body, style, assets=None, box=None):
    """Pants of any length cut off above the knee, with a snug turned-in hem and what shows below it: bare skin, compression wear."""
    legs, areas = _legs(body, assets), _areas(box or lid(part.levels[0]))
    for rank, l in enumerate(part.levels):
        y = l.P[:, 1]
        for leg, side in zip(legs, (1, -1)):             # snug: the last bit follows the leg
            m = (l.P[:, 0] * side > 0) & (y < HEM + .09) & (y > HEM - .05)
            a, r = leg.polar(l.P[m])
            snug = np.minimum(r, leg.radius(y[m], a) + .009)
            k = 1 - _ease(y[m], HEM, HEM + .09)
            l.P[m] = leg.at(y[m], a, r * (1 - k) + snug * k)
        edges = l.clip(lambda P: P[:, 1] - HEM)

        def rings(P):
            out = [P.copy() for _ in range(4 if rank < 2 else 2)]
            steps = [(-.0015, .0012), (-.0055, .0009), (-.0055, -.0016), (.018, -.0030)] if rank < 2 else [(-.005, .001), (.015, -.003)]
            for leg, side in zip(legs, (1, -1)):
                m = P[:, 0] * side > 0
                a, r = leg.polar(P[m])
                for q, (dy, dr) in zip(out, steps):
                    q[m] = leg.at(P[m, 1] + dy, a, np.maximum(r + dr, leg.radius(P[m, 1] + dy, a) + .0015))
            return out
        l.extrude(edges, rings)

        def tube(area, low, off):
            """A layer round both legs from low up into the pants, off metres over the skin."""
            high, n = HEM + .012, AROUND[rank]
            ys = np.linspace(low, high, (13, 8, 5, 4)[rank])
            for leg in legs:
                g, a = np.meshgrid(ys, np.linspace(0, 2 * np.pi, n + 1), indexing="ij")
                P = leg.at(g, a, leg.radius(g, a) + off).reshape(-1, 3)
                k = np.arange(len(P)).reshape(g.shape)
                i, j, p, q = k[:-1, :-1].ravel(), k[:-1, 1:].ravel(), k[1:, 1:].ravel(), k[1:, :-1].ravel()
                T = np.r_[np.c_[i, j, p], np.c_[i, p, q]]
                uv = np.stack([area[0] + (area[1] - area[0]) * (.3 + .4 * np.abs(np.cos(a / 2))), area[2] + (area[3] - area[2]) * (.3 + .4 * (g - low) / (high - low))], -1)
                l.add(P, PM.soft(P, T), uv.reshape(-1, 2), T, weights=_shares(l, leg.boot, P))
        if style == "short":
            tube(areas["skin"], SOCK_TOP[style] - .030, 0)
        if style == "short_tights":
            tube(areas["under"], UNDER, .0008)
    return part


def sock(part, body, style, assets=None):
    """The game's knee sock (so the team's stripes and stirrups stay) with its top at SOCK_TOP[style]."""
    legs, top = _legs(body, assets), SOCK_TOP[style]
    cut = min(top - .012, legs[0].sewn)
    for rank, l in enumerate(part.levels):
        bottom, was, edge = l.P[:, 1].min(), l.P[:, 1].max(), l.UV[:, 1].max()
        near = (l.P[:, 1] > cut - .13) & (l.P[:, 1] < cut + .005)    # below the lid
        rise = np.polyfit(l.P[near, 1], l.UV[near, 1], 1)[0]
        edges = l.clip(lambda P: cut - P[:, 1])
        ys = np.r_[np.linspace(cut, top, (11, 7, 5, 3)[rank] if top - cut > .05 else 4)[1:]]

        def rings(P):
            out = [P.copy() for _ in range(len(ys) + 1)]
            for leg, side in zip(legs, (1, -1)):
                m = P[:, 0] * side > 0
                a, r = leg.polar(P[m])
                off = r - leg.radius(P[m, 1], a)
                for q, y in zip(out, ys):
                    k = _ease(y, cut, cut + .04)
                    q[m] = leg.at(np.full(m.sum(), y), a, leg.radius(np.full(m.sum(), y), a) + off * (1 - k) + .0030 * k)
                q = out[-1]                              # the top edge turns in
                q[m] = leg.at(np.full(m.sum(), top - .002), a, leg.radius(np.full(m.sum(), top - .002), a) - .001)
            return out

        def level(uv, y):                                # new stripes run level, whatever the seam did below
            k = _ease(y, cut, cut + .05) * (np.ptp(uv[:, 1]) < .06)      # (women's stripes are drawn askew to fit theirs)
            return np.c_[uv[:, 0], uv[:, 1] * (1 - k) + np.median(uv[:, 1]) * k + rise * (y - cut)]
        l.extrude(edges, rings, lambda uv: [level(uv, y) for y in (*ys, top)],
                  lambda P: _shares(l, legs[0].boot, P))
        # the picture covers bottom..was: stretched so that it covers bottom..top and no more
        v0 = l.UV[np.abs(l.P[:, 1] - bottom) < .01, 1].mean()
        if top > was:
            l.UV[:, 1] = v0 + (l.UV[:, 1] - v0) * (was - bottom) / (top - bottom)
        edge = CUFF if body.startswith("Male") else edge
        l.UV[:, 1] = np.minimum(l.UV[:, 1], edge)        # past the picture's edge the game draws black
    return part


# ---------- the elastic waistband ----------
BAND_TALL = .052


def _round(x, n=17):
    """A smoother closed ring (first point = last point)."""
    k = n // 2
    return np.convolve(np.r_[x[-k - 1:-1], x, x[1:k + 1]], np.ones(n) / n, "valid")


def waistband(part, box=None):
    """The pants end under a soft ribbed band: belt, loops, buckle and the lid above them go."""
    box = _areas(box or lid(part.levels[0]))["band"]
    base = part.levels[0]
    BP, BT = base.P.copy(), base.T[_no_buckle(base)]
    turn = np.linspace(0, 2 * np.pi, 73)
    ys = np.arange(BP[:, 1].max(), BP[:, 1].max() - .16, -.003)
    ring = lambda r: np.interp(turn, np.r_[_ANGLES, 2 * np.pi], np.r_[r, r[:1]])
    raw = [_section(BP, BT, y, np.zeros(2)) for y in ys]
    R, seen = np.array([ring(_fill(r)) for r in raw]), np.array([ring(np.nan_to_num(r)) for r in raw])
    # the lid's edge: from here down the shape is wall, no longer flat
    rim = _round(ys[np.argmax((seen[:-1] > .05) & (np.abs(np.diff(seen, axis=0)) < .003), 0)]) + .002
    at_y = lambda y, a: np.array([np.interp(-yy, -ys, [np.interp(b, turn, r) for r in R]) for yy, b in zip(y, a)])
    r0, r1 = _round(at_y(rim - .004, turn), 5), at_y(rim - BAND_TALL, turn)
    for rank, l in enumerate(part.levels):
        l.T = l.T[_no_buckle(l)]
        follow = PM.Level()                              # the band moves as the uncut pants did there
        follow.P, follow.W, follow.T = l.P, l.W, l.T
        height = lambda P: np.interp(np.arctan2(P[:, 0], P[:, 2]) % (2 * np.pi), turn, rim) - BAND_TALL + .006 - P[:, 1]
        l.clip(height)
        n = (48, 32, 16, 10)[rank]
        prof = [(0, -.006), (.001, .001), (.010, .0040), (.026, .0050), (.042, .0045), (.050, .0025), (BAND_TALL, -.004)]
        prof = prof if rank < 2 else [prof[k] for k in (0, 2, 4, 6)]
        at = np.linspace(0, 2 * np.pi, n + 1)
        top, a0, a1 = (np.interp(at, turn, x) for x in (rim, r0, r1))
        rows = []
        for down, h in prof:
            f = min(down / BAND_TALL, 1) ** 1.5
            r = a0 * (1 - f) + a1 * f + h
            rows.append(np.stack([np.sin(at) * r, top - down, np.cos(at) * r], 1))
        rows.insert(0, np.repeat([[0, top.mean() - .004, 0]], n + 1, 0))      # a lid, for looks from above
        P = np.array(rows)
        k = np.arange((n + 1) * len(rows)).reshape(len(rows), n + 1)
        i, j, p, q = k[:-1, :-1].ravel(), k[:-1, 1:].ravel(), k[1:, 1:].ravel(), k[1:, :-1].ravel()
        T = np.r_[np.c_[q, p, j], np.c_[q, j, i]]
        s = (np.arange(n + 1) % 2) * np.ones((len(rows), 1))                 # ribs: the picture runs to and fro
        v = np.clip(np.array([0] + [d for d, _ in prof]) / BAND_TALL, 0, 1)[:, None] * np.ones(n + 1)
        uv = np.stack([box[0] + (box[1] - box[0]) * (.08 + .84 * s), box[2] + (box[3] - box[2]) * (.05 + .9 * v)], -1).reshape(-1, 2)
        P = P.reshape(-1, 3)
        l.add(P, PM.soft(P, T), uv, T, weights=follow.follow(P))
    return part


def band_picture(colours, size=(64, 256)):
    """The waistband's cloth: ribs across, two or three stripes round. colours: {"band", "stripe1", "stripe2"} as #RRGGBB."""
    from PIL import Image
    w, h = size
    rgb = lambda c: np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], float)
    x, y = (np.arange(w) + .5) / w, (np.arange(h) + .5) / h
    pic = np.ones((h, w, 1)) * rgb(colours["band"])
    for a, b, c in ((.20, .36, "stripe1"), (.42, .58, "stripe2"), (.64, .80, "stripe1")):
        if colours.get(c):
            pic[(y > a) & (y < b)] = rgb(colours[c])
    pic *= (.90 + .10 * np.cos(x * 6 * np.pi))[None, :, None]
    pic *= (1 - .25 * np.exp(-np.minimum(y, 1 - y) / .03))[:, None, None]
    return Image.fromarray(pic.clip(0, 255).round().astype("u1"))


def _fill(r):
    """A closed ring without holes."""
    ok = ~np.isnan(r)
    return np.interp(np.arange(len(r)), np.flatnonzero(ok), r[ok], period=len(r)) if ok.any() else np.zeros(len(r))


def _no_buckle(l):
    """Which triangles are cloth: the buckle is loose pieces at the front of the waist."""
    _, w = np.unique(np.round(l.P, 4), axis=0, return_inverse=True)
    T = w.ravel()[l.T]
    lab = np.arange(w.max() + 1)
    while True:
        new = lab.copy()
        np.minimum.at(new, T.ravel(), np.repeat(lab[T].min(1), 3))
        if (new == lab).all():
            break
        lab = new
    of, keep = lab[T[:, 0]], np.ones(len(T), bool)
    for k in np.unique(of):
        q = l.P[l.T[of == k]].reshape(-1, 3)
        if q[:, 1].min() > .95 and np.abs(q[:, 0]).max() < .06 and q[:, 2].min() > .05:
            keep[of == k] = False
    return keep


# ---------- the undershirt's collar ----------
HEAD = "characters/baseball/Heads/export/"
HEADS = ([f"Head_Male_{n:02d}" for n in range(1, 33)] + [f"Head_Female_{n:02d}" for n in range(1, 13)] +
         [f"Head_Male_C{n:03d}" for n in range(1, 15)])
NECK_BOX = (.737, .823, .137, .223)                      # free in the picture of every head
AXIS = np.array([0, -.02])                               # the neck's middle (x, z)
NECK_TOP = {"mock": (1.553, 1.583, 1.606), "turtle": (1.597, 1.630, 1.648)}      # front, side, back
OUTSIDE = {"mock": (1.533, 1.563, 1.581), "turtle": (1.520, 1.551, 1.573)}       # where the part that shows starts; a roll goes into the jersey
RIB = .0041                                              # metres from rib to rib
EDGE = .002                                              # cloth round a logo in its own piece of the picture


def _ring(front, side, back, a):
    c = np.cos(a)
    return np.where(c > 0, side + (front - side) * c, side + (side - back) * c)


def logos(ops_):
    """Collar patches (patches.py, places collar_...) as collar() and collar_picture() take them: {"at": radians round the neck,
    "across", "up", "w", "h": metres, "pic": upright RGBA, "key": the same for equal pictures}."""
    from PIL import Image
    from . import patches as P
    out = []
    for o in ops_:
        with (o["png"].copy() if hasattr(o["png"], "convert") else Image.open(o["png"])) as im:
            im = im.convert("RGBA")
        im.thumbnail((512, 512), Image.LANCZOS)
        scale = P.size(o) / max(im.size)
        if o.get("turn"):
            im = im.convert("RGBa").rotate(-o["turn"], Image.BICUBIC, expand=True).convert("RGBA")
        w, h = (n * scale for n in im.size)
        key = hashlib.sha1(json.dumps([im.size, round(w, 5)]).encode() + im.tobytes()).hexdigest()[:8]
        out.append({"at": np.radians(P.PLACES[o["place"]][3][0]), "across": o.get("across", 0), "up": o.get("up", 0), "w": w, "h": h, "pic": im, "key": key})
    return out


def _slots(logos_):
    """{key: its piece of NECK_BOX as shares (u0, u1, v0, v1)}: the plain cloth keeps the left quarter."""
    keys = list(dict.fromkeys(g["key"] for g in logos_))
    return {k: (.30, 1, i / len(keys), (i + 1) / len(keys)) for i, k in enumerate(keys)}


def collar(part, style, logos_=()):
    """A ribbed collar round the neck of a head, from under the jersey up to NECK_TOP but never into the jaw. A turtleneck is a
    thick soft roll, folded down to the jersey. logos_: from logos(); each lies on the outside, smaller where it wouldn't fit."""
    ys, turn = np.arange(1.494, 1.66, .004), np.linspace(0, 2 * np.pi, 37)
    ring = lambda r: np.r_[r, r[:1]]
    skin = [np.array([ring(_section(l.P, l.T, y, AXIS)) for y in ys]) for l in part.levels]
    R0, roll = skin[0], style == "turtle"
    top, low = _ring(*NECK_TOP[style], turn), np.empty(37)
    for j in range(37):
        ok = np.flatnonzero(~np.isnan(R0[:, j]))
        low[j] = max(ys[ok[0]] + .004, _ring(1.500, 1.543, 1.562, turn[j]))
        jaw = np.flatnonzero((np.diff(R0[:, j]) > .0048) & (ys[1:] > _ring(1.545, 1.575, 1.6, turn[j])))
        if len(jaw):
            top[j] = min(top[j], ys[jaw[0]] - (.003 if roll else .006))
    wide = np.min([np.roll(top[:-1], k) for k in range(-2, 3)], 0)       # a dip for the jaw is a curve, not a notch
    top = _round(np.r_[wide, wide[:1]], 9)
    # (metres above the start, off the skin), the outside as (share of its height, off), (metres from the top, off)
    under = [(0, .0040), (.006, .0065)] if roll else [(0, .0006), (.012, .0022)]
    face = [(0, .0064), (.15, .0086), (.45, .0112), (.8, .0112), (1, .0094)] if roll else [(0, .0027), (.6, .0032), (1, .0034)]
    rim = [(-.0028, .0070), (.0004, .0038), (-.0010, .0010), (-.005, -.0012)] if roll else [(-.001, .0028), (.0004, .0010), (-.004, -.0012)]
    start = np.minimum(np.maximum(_ring(*OUTSIDE[style], turn), low + .008), top - .014)      # where the outside begins
    end = top - (.007 if roll else .004)
    slots = _slots(logos_)

    def radius(rank, y, at):
        r = np.zeros(len(at))
        for R_ in {id(x): x for x in (R0, skin[rank])}.values():
            r = np.fmax(r, [np.interp(b, turn, [np.interp(yy, ys[g], R_[g, j]) if (g := ~np.isnan(R_[:, j])).any() else 0
                                                for j in range(37)]) for yy, b in zip(y, at % (2 * np.pi))])
        return r
    put = []                                             # (key, its angles, its shares of the outside's height)
    for g in logos_:
        t = np.array([g["at"]])
        for _ in range(2):                               # across moves it round the neck
            y0, y1 = (float(np.interp(t[0] % (2 * np.pi), turn, x)) for x in (start, end))
            r = float(radius(0, [(y0 + y1) / 2], t)[0]) + face[1][1]
            t = np.array([g["at"] + g["across"] / r])
        w, h = g["w"] + 2 * EDGE, g["h"] + 2 * EDGE
        k = min(1, (y1 - y0) * .98 / h, 2 * r / w)
        mid, half = np.clip(.5 + g["up"] / (y1 - y0), k * h / (y1 - y0) / 2 + .01, .99 - k * h / (y1 - y0) / 2), k * h / (y1 - y0) / 2
        put.append((g["key"], (t[0] - k * w / 2 / r, t[0] + k * w / 2 / r), (mid - half, mid + half)))
    for rank, l in enumerate(part.levels):
        n = (36, 24, 14, 9)[rank]
        grid = np.linspace(0, 2 * np.pi, n + 1)
        far = [min([abs((c - sum(a) / 2 + np.pi) % (2 * np.pi) - np.pi) - (a[1] - a[0]) / 2 for _, a, _ in put], default=0) for c in grid]
        at0 = grid[int(np.argmax(far))]                  # the ring closes away from the logos
        at = at0 + grid
        a0, a1, b0, b1 = (np.interp(at % (2 * np.pi), turn, x) for x in (low, top, start, end))
        shares, off = np.array(face if rank < 2 else face[::2]).T
        soft = 1 + (.10 * np.sin(3 * at + .8) + .06 * np.sin(5 * at)) * roll        # no roll of cloth is even all round
        thin = lambda f: 1 - roll * (.26 * (1 - np.cos(at)) + .14 * (1 + np.cos(at))) * max(0, 1 - f / .4)      # inside the jersey, which lies close at the back and the front
        rows = [(np.minimum(a0 + up, b0), o * thin(0)) for up, o in (under if rank < 2 else under[:1])]
        first = len(rows)
        rows += [(b0 + (b1 - b0) * f, o * soft * thin(f)) for f, o in zip(shares, off)]
        last = len(rows) - 1
        rows += [(a1 + up, o + 0 * at) for up, o in (rim if rank < 2 else rim[1::2])]
        P, v = [], []
        for y, o in rows:
            r = (radius(rank, y, at) + o) / np.where(o > .001, np.cos(np.pi / n), 1) + .0015 * (rank > 1) * (o > .001)      # its flat sides stay off the skin too
            P.append(np.stack([AXIS[0] + np.sin(at) * r, y, AXIS[1] + np.cos(at) * r], 1))
            v.append(np.clip((y.mean() - a0.mean()) / (a1 - a0).mean(), 0, 1))
        P = np.array(P)
        P[:, -1] = P[:, 0]
        k = np.arange(P.shape[0] * P.shape[1]).reshape(P.shape[:2])
        a, b, c, d = k[:-1, :-1].ravel(), k[:-1, 1:].ravel(), k[1:, 1:].ravel(), k[1:, :-1].ravel()
        N = PM.soft(P.reshape(-1, 3), np.r_[np.c_[a, b, c], np.c_[a, c, d]]).reshape(P.shape)
        # the edges of the logos cut the finished cloth: new rows and columns lie on it, so the light doesn't show them
        rows_ = np.unique(np.round(np.r_[np.arange(len(P)), first + np.interp([e for _, _, f in put for e in f], shares, np.arange(len(shares)))], 4))
        cols_ = np.unique(np.round(np.r_[np.arange(n + 1), [(e - at0) % (2 * np.pi) / (2 * np.pi / n) for _, a, _ in put for e in a]], 4))

        def cut(A):
            for axis, x in ((0, rows_), (1, cols_)):
                i = np.minimum(x.astype(int), A.shape[axis] - 2)
                f = (x - i).reshape((1, -1, 1) if axis else (-1, 1, 1))
                A = np.take(A, i, axis) * (1 - f) + np.take(A, i + 1, axis) * f
            return A
        P, N, v, at = cut(P), cut(N), np.interp(rows_, np.arange(len(v)), v), at0 + cols_ * (2 * np.pi / n)
        shares = np.interp(rows_, first + np.arange(len(shares)), shares)
        first, last = np.searchsorted(rows_, (first, last))
        k = np.arange(P.shape[0] * P.shape[1]).reshape(P.shape[:2])
        owner = np.full((len(rows_) - 1, len(at) - 1), -1)
        cu, cs = (at[1:] + at[:-1]) / 2, (shares[first + 1:last + 1] + shares[first:last]) / 2
        for i, (_, a, f) in enumerate(put):
            owner[first:last][np.ix_((cs > f[0]) & (cs < f[1]), (cu - a[0]) % (2 * np.pi) < a[1] - a[0])] = i
        wave = np.abs((cols_ + 1) % 2 - 1)        # the picture runs to and fro: no seams
        Q, QN, UV, T = [], [], [], []
        for i in range(-1, len(put)):
            ci, cj = np.nonzero(owner == i)
            if not len(ci):
                continue
            a, b, c, d = k[ci, cj], k[ci, cj + 1], k[ci + 1, cj + 1], k[ci + 1, cj]
            used, t = np.unique(np.r_[np.c_[a, b, c], np.c_[a, c, d]], return_inverse=True)
            ri, rj = np.unravel_index(used, k.shape)
            if i < 0:
                u, w, box = .06 + .88 * wave[rj], .05 + .9 * np.array(v)[ri], (0, .25 if put else 1, 0, 1)
            else:
                key, ang, f = put[i]
                box = slots[key]
                u = .03 + .94 * (((at[rj] - ang[0] + 1e-3) % (2 * np.pi) - 1e-3) / (ang[1] - ang[0]))
                w = .03 + .94 * (shares[ri] - f[0]) / (f[1] - f[0])
            u, w = box[0] + (box[1] - box[0]) * u, box[3] - (box[3] - box[2]) * w
            T.append(t.reshape(-1, 3) + sum(map(len, Q)))
            Q.append(P.reshape(-1, 3)[used])
            QN.append(N.reshape(-1, 3)[used])
            UV.append(np.c_[NECK_BOX[0] + (NECK_BOX[1] - NECK_BOX[0]) * u, NECK_BOX[2] + (NECK_BOX[3] - NECK_BOX[2]) * w])
        Q, QN, UV, T = map(np.concatenate, (Q, QN, UV, T))
        on = PM.Level()                                  # moves with the neck, not with hair or shoulders near it
        near = np.linalg.norm(l.P[:, [0, 2]] - AXIS, axis=1) < .125
        near &= (l.P[:, 1] < 1.70)
        on.P, on.W, on.T = l.P, l.W, l.T[near[l.T].all(1)]
        l.add(Q, PM.unit(QN), UV, T, weights=on.follow(Q))
    return part


def collar_picture(colours, size=(96, 96), logos_=()):
    """Ribbed cloth, the top edge in its own colour if one is asked; with logos the cloth of each beside it (_slots)."""
    from PIL import Image
    w, h = size
    rgb = lambda c: np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], float)

    def cloth(w, h, ribs, edge=None):
        x, y = (np.arange(w) + .5) / w, 1 - (np.arange(h) + .5) / h
        pic = np.ones((h, w, 1)) * rgb(colours["cloth"])
        if edge:
            pic[y > .93] = rgb(edge)
        pic *= (.86 + .14 * np.cos(x * ribs * 2 * np.pi))[None, :, None]
        return Image.fromarray(pic.clip(0, 255).round().astype("u1"))
    if not logos_:
        return cloth(w, h, 3, colours.get("edge"))
    w, h = 4 * w, 4 * h
    out = Image.new("RGB", (w, h), colours["cloth"])
    out.paste(cloth(w // 4, h, 3, colours.get("edge")), (0, 0))
    out.paste(out.crop((w // 4 - 1, 0, w // 4, h)).resize((w // 40, h)), (w // 4, 0))
    boxes = _slots(logos_)
    for g in logos_:
        x0, x1, y0, y1 = (round(q * n) for q, n in zip(boxes[g["key"]], (w, w, h, h)))
        W, H = g["w"] + 2 * EDGE, g["h"] + 2 * EDGE
        piece = cloth(x1 - x0, y1 - y0, W / .94 / RIB).convert("RGBA")
        sx, sy = (x1 - x0) * .94 / W, (y1 - y0) * .94 / H
        pic = g["pic"].convert("RGBa").resize((max(1, round(g["w"] * sx)), max(1, round(g["h"] * sy))), Image.LANCZOS).convert("RGBA")
        piece.alpha_composite(pic, ((piece.width - pic.width) // 2, (piece.height - pic.height) // 2))
        out.paste(piece.convert("RGB"), (x0, y0))
    return out


# ---------- necklaces ----------
JERSEYS = [f"Player_{b}_Jersey_{v}" for b in BODIES for v in ("Classic", "Sleeveless")] + \
          [f"Player_{b}_Jersey_Classic_WithGuard_{s}" for b in BODIES if b.startswith("Male") for s in ("Left", "Right")]
DROP = {"chain": .105, "rope": .080, "cord": .045, "pearls": .055}       # how far below the collar it hangs
THICK = {"chain": .0021, "rope": .0046, "cord": .0036, "pearls": .0046}  # radius
METAL = ("chain", "rope")
UNDER_IT = "_under"                                      # ending of the styles worn under the jersey
HOLE = "#34363B"                                         # a buttonhole


def _free(level, size=256):
    """The biggest square of the picture that no triangle uses: (u0, u1, v0, v1), a little inside."""
    from PIL import Image, ImageDraw
    im = Image.new("L", (size, size))
    d = ImageDraw.Draw(im)
    for t in level.UV[level.T] * size:
        d.polygon([tuple(q) for q in t], fill=1, outline=1)
    total = np.pad(np.asarray(im, np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    lo, hi, at = 0, size, None
    while hi - lo > 1:
        n = (lo + hi) // 2
        free = np.argwhere(total[n:, n:] - total[:-n, n:] - total[n:, :-n] + total[:-n, :-n] == 0)
        if len(free):
            lo, at = n, free[0]
        else:
            hi = n
    if lo < 7:
        raise ValueError("no room in the jersey's picture")
    return tuple(float(x) for x in ((at[1] + 2) / size, (at[1] + lo - 2) / size, (at[0] + 2) / size, (at[0] + lo - 2) / size))


@functools.lru_cache(8)
def _neck(heads, assets):
    """How thick the neck is: (heights, radius for each of the 73 directions of a necklace's line); heads: the usual one of them."""
    ys, R = np.arange(1.49, 1.601, .01), []
    for h in heads:
        l = PM.Part(gear3d._part(HEAD + h + ".DAE", assets or gear3d.T.smb4paths.ASSETS)).levels[0]
        R.append([_section(l.P, l.T, y, AXIS) for y in ys])
    R = np.where(np.isnan(R), .05, R)
    r = np.sort(R, 0)[int(len(R) * .7)]                  # rather a little off a thin neck than inside a thick one
    turn = np.r_[_ANGLES, 2 * np.pi]
    return ys, np.array([np.interp(np.linspace(0, 2 * np.pi, 73), turn, np.r_[q, q[:1]]) for q in r])


def _under(l, heads, assets, chest=None):
    """The line of a necklace worn under the jersey: round the neck just above the collar, then down inside it. chest: from
    unbutton(), for the part that shows in the opening."""
    from .unbutton import _gap, rim
    turn = np.linspace(0, 2 * np.pi, 73)
    ring, off = rim(l)(np.where(turn > np.pi, turn - 2 * np.pi, turn)), np.degrees(np.minimum(turn, 2 * np.pi - turn))
    top_ = ring[:, 1] + .010
    low = chest[2] + .032 if chest else top_[0] - .06
    y = low + (top_ - low) * _ease(off, 8, 78)
    ys, R = _neck(heads, assets)
    r = np.array([np.interp(v, ys, R[:, j]) for j, v in enumerate(y)])
    r = np.minimum(r, np.hypot(*(ring[:, [0, 2]] - AXIS).T) - .007 + 2 * np.maximum(y - ring[:, 1] - .003, 0))      # inside the collar
    P, out = np.stack([AXIS[0] + np.sin(turn) * r, y, AXIS[1] + np.cos(turn) * r], 1), PM.unit(np.stack([np.sin(turn), 0 * turn + .25, np.cos(turn)], 1))
    if not chest:
        return P, out
    on, e, k = chest[0], .003, _ease(np.cos(turn), .45, .75)[:, None]
    x = P[:, 0] - .004 * k[:, 0]
    skin = PM.unit(np.stack([(on(x - e, y) - on(x + e, y)) / (2 * e), (on(x, y - e) - on(x, y + e)) / (2 * e), np.ones(73)], 1))
    left, right = _gap(np.clip((y - low + .032) / .10, 0, 1))
    past = np.maximum(chest[1] - left - x, x - chest[1] - right)         # metres behind the cloth
    return P * (1 - k) + np.stack([x, y, on(x, y) - .008 * _ease(past, .002, .012)], 1) * k, PM.unit(out * (1 - k) + skin * k)


def _loop(l, style):
    """The necklace's line on a jersey (first point = last point) and the way off the cloth at each point."""
    turn, ys = np.linspace(0, 2 * np.pi, 73), np.arange(1.36, 1.62, .004)
    R = np.array([np.r_[r, r[:1]] for r in (np.interp(turn[:-1], np.r_[_ANGLES, 2 * np.pi], np.r_[r, r[:1]]) for r in
                                            (_section(l.P, l.T, y, AXIS) for y in ys))])
    edge = np.empty(73)
    for j in range(73):                                  # just outside the collar's edge: 7 mm down, or 10 mm out where it's flat
        k = np.flatnonzero(R[:, j] < .16)[-1]
        out_ = [i for i in range(k, 0, -1) if R[i - 1, j] >= R[k, j] + .010]
        i = out_[0] if out_ else k
        t = (R[k, j] + .010 - R[i, j]) / (R[i - 1, j] - R[i, j]) if out_ else 1
        edge[j] = max(ys[i] - .004 * t, ys[k] - .007)
    y = _round(edge, 5) - DROP[style] * np.maximum(np.cos(turn), 0) ** 1.6
    r = np.array([np.interp(yy, ys[g], R[g, j]) for j, yy in enumerate(y) for g in [~np.isnan(R[:, j])]])
    r = np.maximum(_round(r, 7), r - .002)
    P = np.stack([AXIS[0] + np.sin(turn) * r, y, AXIS[1] + np.cos(turn) * r], 1)
    c, area = l.P[l.T].mean(1), np.cross(l.P[l.T[:, 1]] - l.P[l.T[:, 0]], l.P[l.T[:, 2]] - l.P[l.T[:, 0]])
    d = np.linalg.norm(c[None] - P[:, None], axis=2)
    out = PM.unit((area[None] / (d[..., None] + .004) ** 3).sum(1))
    return P, out


def necklace(part, style, box=None, line=None):
    """A chain, rope chain, braided cord or string of pearls on a jersey. line: its place, when it is not on top."""
    style = style.removesuffix(UNDER_IT)
    box, (P, out) = box or _free(part.levels[0]), line or _loop(part.levels[0], style)
    for rank, l in enumerate(part.levels):
        R = THICK[style] * (1 + .15 * rank)
        s = np.r_[0, np.linalg.norm(np.diff(P, axis=0), axis=1).cumsum()]
        long = s[-1]
        n = {"chain": (120, 60, 30, 16), "rope": (168, 72, 32, 16), "cord": (120, 60, 30, 16), "pearls": (int(long / (R * 2.02)), 40, 30, 16)}[style][rank]
        round_ = (6, 5, 4, 3)[rank] if style == "chain" else (9, 6, 4, 3)[rank]
        at = np.linspace(0, long, n + 1)
        mid = np.stack([np.interp(at, s, P[:, k]) for k in range(3)], 1)
        off = PM.unit(np.stack([np.interp(at, s, out[:, k]) for k in range(3)], 1))
        way = PM.unit(np.gradient(np.r_[mid[-2:-1], mid, mid[1:2]], axis=0)[1:-1])
        off = PM.unit(off - way * (off * way).sum(1, keepdims=True))
        side = np.cross(way, off)
        mid = mid + off * R * .85                        # lies on the cloth, a little pressed in
        if style == "pearls" and rank < 2:               # balls
            balls, rows, m = n, (6, 4)[rank], (8, 5)[rank]
            th, ph = np.meshgrid(np.linspace(0, np.pi, rows), np.linspace(0, 2 * np.pi, m + 1), indexing="ij")
            unit = np.stack([np.cos(th), np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph)], -1).reshape(-1, 3)
            k = np.arange(rows * (m + 1)).reshape(rows, m + 1)
            one = np.concatenate([np.c_[k[:-1, :-1].ravel(), k[1:, 1:].ravel(), k[:-1, 1:].ravel()], np.c_[k[:-1, :-1].ravel(), k[1:, :-1].ravel(), k[1:, 1:].ravel()]])
            size = long / n / 2 * .99 if rank == 0 else long / n / 2 * .9
            M = np.stack([way[:-1], off[:-1], side[:-1]], 1)
            Q = (mid[:-1, None] + size * np.einsum("ij,njk->nik", unit, M)).reshape(-1, 3)
            N = np.einsum("ij,njk->nik", unit, M).reshape(-1, 3)
            T = (one[None] + len(unit) * np.arange(balls)[:, None, None]).reshape(-1, 3)
            uv = np.tile(np.stack([(th / np.pi).ravel(), (np.abs(ph / np.pi - 1)).ravel()], 1), (balls, 1))
            ride = np.repeat(mid[:-1], len(unit), 0)
        else:
            a = np.linspace(0, 2 * np.pi, round_ + 1)
            g, t = np.meshgrid(a, at, indexing="xy")
            turns = np.round(long / .0125)
            bulge = {"rope": .24 * np.cos(2 * (g - np.pi * turns * t / long)), "cord": .10 * np.cos(3 * g) * np.cos(2 * np.pi * np.round(long / .011) * t / long),
                     "chain": .30 * np.cos(np.pi * np.arange(n + 1))[:, None] * np.cos(2 * g), "pearls": 0 * g}[style] * (rank < 2)
            r = R * (1 + bulge)
            Q = (mid[:, None] + r[..., None] * (np.cos(g)[..., None] * off[:, None] + np.sin(g)[..., None] * side[:, None])).reshape(-1, 3)
            k = np.arange(len(Q)).reshape(g.shape)
            i, j, p, q = k[:-1, :-1].ravel(), k[:-1, 1:].ravel(), k[1:, 1:].ravel(), k[1:, :-1].ravel()
            T = np.r_[np.c_[i, j, p], np.c_[i, p, q]]
            Q[k[-1]] = Q[k[0]]
            N = PM.soft(Q, T)
            if (N * (Q - np.repeat(mid, round_ + 1, 0))).sum() < 0:
                T, N = T[:, ::-1], -N
            wave = np.abs((t / long * np.round(long / .0125) + (g / np.pi if style == "rope" else 0)) % 2 - 1)
            uv = np.stack([wave.ravel(), np.abs(g / np.pi - 1).ravel()], 1)
            ride = np.repeat(mid, round_ + 1, 0)
        if (N[T[:, 0]] * np.cross(Q[T[:, 1]] - Q[T[:, 0]], Q[T[:, 2]] - Q[T[:, 0]])).sum() < 0:
            T = T[:, ::-1]
        uv = np.stack([box[0] + (box[1] - box[0]) * (.06 + .88 * uv[:, 0]), box[2] + (box[3] - box[2]) * (.06 + .88 * uv[:, 1])], 1)
        l.add(Q, N, uv, T, weights=l.follow(ride))
    return part


def top(part, name, looks, box=None, head=None, assets=None):
    """A jersey with open buttons and/or a necklace. name: its file; looks: {piece: style}; head: the player's, when it is for one."""
    from . import unbutton as U
    box, chest, style = box or _free(part.levels[0]), None, looks.get("necklace")
    under, stock = style and style.endswith(UNDER_IT), part.levels[0]
    collar_ = PM.Level()                                 # the collar as it was: the opening moves its points
    collar_.P, collar_.T = stock.P.copy(), stock.T
    line = _loop(stock, style) if style and not under else None
    if "jersey" in looks:
        chest = U.unbutton(part, re.sub(r"^Player_|_Jersey|_WithGuard_\w+$", "", name), box)
        box = U.areas(box)["necklace"]
        if line:                                         # on the loose cloth, straight across the opening
            P, out = line
            k = _ease(np.cos(np.linspace(0, 2 * np.pi, 73)), .5, .8)
            on = U.Front(stock).cloth(P[:, 0], P[:, 1])[:, 2]
            on = np.max([np.roll(on, i) for i in (-2, -1, 0, 1, 2)], 0)
            line = np.c_[P[:, :2], P[:, 2] * (1 - k) + np.maximum(_round(on, 7), P[:, 2]) * k], out
    if not style:
        return part
    sex = name.split("_")[1]
    heads = (head,) if head else tuple(f"Head_{sex}_{n:02d}" for n in range(1, 13, 2))
    return necklace(part, style, box, _under(collar_, heads, assets, chest) if under else line)


def buttons(uniform):
    """Does this uniform's jersey have buttons?"""
    from .unbutton import STYLES
    return int(uniform["JerseyStyle"]) in STYLES


def necklace_picture(style, colours, size=(64, 64)):
    """The necklace's surface: links, strands or a plain ball; the second colour alternates with the first. Metal is painted
    dark (about 100 of 255 on average, as the game's own cage and helmet metals): the game adds the reflection on top."""
    from PIL import Image
    style = style.removesuffix(UNDER_IT)
    w, h = size
    rgb = lambda c: np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], float)
    x, y = np.meshgrid((np.arange(w) + .5) / w, (np.arange(h) + .5) / h)
    one, two = rgb(colours["main"]), rgb(colours.get("second") or colours["main"])
    if style == "cord":                                  # crossed strands
        a, b = (x * 2 + y * 2) % 1, (x * 2 - y * 2) % 1
        over = ((np.floor(x * 2 + y * 2) + np.floor(x * 2 - y * 2)) % 2).astype(bool)
        pic, shade = np.where(over[..., None], one, two), np.where(over, .72 + .28 * np.sin(a * np.pi), .72 + .28 * np.sin(b * np.pi))
    elif style == "pearls":
        pic, shade = np.ones((h, w, 1)) * one, .93 + .07 * np.sin(x * np.pi)
        pic = np.where((x < .10)[..., None] | (x > .90)[..., None], two if colours.get("second") else one * .8, pic)
    else:
        pic, shade = np.where((x < .5)[..., None], one, two), .25 + .6 * np.abs(np.sin(x * np.pi * (2 if style == "chain" else 1))) ** 1.5
    return Image.fromarray((pic * shade[..., None]).clip(0, 255).round().astype("u1"))


# ---------- the looks as mod steps ----------
def check(op):
    """What is wrong with a clothes op of a mod, or None."""
    p = PIECES.get(op["piece"]) if isinstance(op["piece"], str) else None
    if not p:
        return f"'piece' must be one of {', '.join(PIECES)}"
    if op["style"] not in [s for s, _ in p["styles"]]:
        return f"'style' must be one of {', '.join(s for s, _ in p['styles'])}"
    c, may = op.get("colours", {}), [x for x, _, _ in p["parts"]]
    if not isinstance(c, dict) or not set(c) <= set(may) or not all(isinstance(v, str) and HEX.fullmatch(v) for v in c.values()):
        return f"'colours' must give #RRGGBB colours for {', '.join(may) or 'nothing'}"
    return None


def ops(rec):
    t, seen, out = rec["target"], [], []
    who = t.get("player")
    for u in t["uniforms"]:
        values = {**u["values"], **(who["values"] if who else {})}
        if values in seen or (rec["style"] == "game" and not who):
            continue
        seen.append(values)
        out.append(dict({"op": "clothes", "piece": rec["piece"], "style": rec["style"], "colours": dict(rec["colours"]),
                         "uniform": values, "team": t["team"], "wears": u["name"]}, **({"player": who["name"]} if who else {})))
    return out


def records(ops_):
    """Records of a pack's clothes ops (the reverse of ops()), as gearlook's."""
    out = []
    for o in ops_:
        r = {"piece": o["piece"], "style": o["style"], "colours": dict(o.get("colours", {}))}
        own = {k: v for k, v in o["uniform"].items() if k in R.PLAYER}
        t = {"team": str(o.get("team") or "One team"),
             "player": {"name": str(o.get("player") or "One player"), "values": own} if own else None}
        u = {"name": str(o.get("wears") or "Uniform"), "values": {k: v for k, v in o["uniform"].items() if k not in R.PLAYER}}
        same = next((x for x in out if all(x[k] == r[k] for k in r) and all(x["target"][k] == t[k] for k in t)), None)
        if same:
            same["target"]["uniforms"].append(u)
        else:
            out.append(dict(r, n=len(out) + 1, target=dict(t, uniforms=[u])))
    return out


# ---------- the tool's 3D view ----------
def _shown(rec):
    """(body, head, pants) the 3D view shows a look on: the picked player's, else an average man's."""
    from . import gearlook
    who = (rec.get("target") or {}).get("player")
    body = BODIES[who["values"]["Body"]] if who else "Male_Average"
    return body, (gearlook.head(who) if who else None) or f"Head_{body.split('_')[0]}_02", f"Player_{body}_Pants_BootCut"


def picture(rec, read, size=1024, logos_=()):
    """Upright RGB picture for the shapes of places(). read(game file) -> PIL image; logos_: from logos(), for a collar."""
    from PIL import Image
    body, _, pants = _shown(rec)
    c, piece, style = colours(rec), rec["piece"], rec["style"]
    if piece == "jersey":
        from . import unbutton as U
        out, add = Image.new("RGBA", (size, size), "#C9CCD2"), []
        if style != "game":
            area = U.areas(_free(_part(f"Player_{body}_Jersey_Classic").levels[0]))
            chest = Image.new("RGBA", (256, 192), "#B98563")
            chest.alpha_composite(U.shades(False))
            add = [(area["chest"], chest), (area["hole"], Image.new("RGB", (8, 8), HOLE))]
    elif piece in LEGS:
        area = _areas(lid(_part(pants).levels[0]))
        out = read(f"characters/baseball/Bodies/maps/{pants}_AO.png.mt.stream").convert("L").resize((size, size)).convert("RGBA")
        add = ([(area["skin"], Image.new("RGB", (8, 8), "#B98563"))] if style == "short" else []) + \
              ([(area["under"], Image.new("RGB", (8, 8), c.get("under", "#2F5F86")))] if style == "short_tights" else []) + \
              ([(area["band"], band_picture(c))] if style == "elastic" else [])
    else:
        out, add = Image.new("RGBA", (size, size), "#808080"), []
        if style != "game":
            add = [(NECK_BOX, collar_picture(c, logos_=logos_))] if piece == "neck" else \
                  [(_free(_part(f"Player_{body}_Jersey_Classic").levels[0]), necklace_picture(style, c))]
    for box, pic in add:
        out.alpha_composite(_fill_box(size, box, pic, 2))
    return out.convert("RGB").transpose(Image.FLIP_TOP_BOTTOM)


def places(rec, assets=None, logos_=()):
    """([(pos, uv, tri)], player round it as (pos, tri)) for the 3D view, as gearlook.places."""
    body, head, pants = _shown(rec)
    sex, piece, style = body.split("_")[0], rec["piece"], rec["style"]
    jersey, extra = f"Player_{body}_Jersey_Classic", []
    mesh = lambda l, first=0: (l.P.astype("f4"), np.c_[l.UV[:, 0], 1 - l.UV[:, 1]].astype("f4"), l.T[(l.T >= first).all(1)].astype("u4"))
    if piece in LEGS:
        p, around = _part(pants, assets), [jersey, f"Player_{sex}_Cleats_MidCut_01"]
        if piece == "pants" and style != "game":
            shorten(p, body, style, assets)
            s = sock(_part(f"Player_{body}_Socks_KneeCut", assets), body, style, assets).levels[0]
            extra = [(s.P.astype("f4"), s.T.astype("u4"))]
        elif style != "game":
            waistband(p)
        shapes = [mesh(p.levels[0])]
    elif piece == "jersey":
        around, p = [head], _part(jersey, assets)
        p.levels = p.levels[:1]
        shapes = [mesh((top(p, jersey, {"jersey": style}) if style != "game" else p).levels[0])]
    else:
        around = [head, jersey]
        p = PM.Part(gear3d._part(HEAD + head + ".DAE", assets or gear3d.T.smb4paths.ASSETS)) if piece == "neck" else _part(jersey, assets)
        n = len(p.levels[0].P)
        if style != "game":
            collar(p, style, logos_) if piece == "neck" else top(p, jersey, {piece: style}, head=head, assets=assets)
        shapes = [mesh(p.levels[0], n)] if style != "game" else []
    pos, tri = gear3d.joined(around, assets)
    for q, t in extra:
        pos, tri = np.r_[pos, q], np.r_[tri, t + len(pos)]
    return shapes, (pos, tri)


def _tag(*what):
    return hashlib.sha1(json.dumps(what, sort_keys=True).encode()).hexdigest()[:4].upper()


def _boxes(files, wide=.048, tall=.036):
    """{file: the area its own cloth may use}: files whose areas overlap well share one, so they share pictures."""
    groups = []
    for f, b in files.items():
        for g in groups:
            c = (max(g[0][0], b[0]), min(g[0][1], b[1]), max(g[0][2], b[2]), min(g[0][3], b[3]))
            if c[1] - c[0] > wide and c[3] - c[2] > tall:
                g[0] = c
                g[1].append(f)
                break
        else:
            groups.append([b, [f]])
    return {f: b for b, fs in groups for f in fs}


def _fill_box(size, box, pic, grow=6):
    """A see-through picture (as the game stores it) with pic in an area, its edges drawn out a little."""
    from PIL import Image, ImageOps
    x0, y0 = int(np.floor(box[0] * size)), int(np.floor(box[2] * size))
    w, h = int(np.ceil(box[1] * size)) - x0, int(np.ceil(box[3] * size)) - y0
    pic = np.asarray(pic.resize((w, h), Image.LANCZOS).convert("RGBA"))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(Image.fromarray(np.pad(pic, ((grow, grow), (grow, grow), (0, 0)), "edge")), (x0 - grow, y0 - grow))
    return out


def colours(rec):
    return {**SAMPLE.get(rec["piece"], {}), **rec.get("colours", {})}


def _with_logos(mm, ops_, stuck):
    """The neck ops with the logos their players wear ("logos": patch ops). A patch for one player of a team whose collar is the
    team's gives that player a collar op of his own."""
    from . import patches as P
    ids, necks = {id(o): mid for mid, o in stuck}, {}
    for mid, o in ops_:
        if o["piece"] == "neck":
            necks[json.dumps(o["uniform"], sort_keys=True)] = (mid, o)
    unis = {k: o["uniform"] for k, (_, o) in necks.items()}
    for mid, o in stuck:
        u, k = o["uniform"], json.dumps(o["uniform"], sort_keys=True)
        wide = [w for w in unis if unis[w].items() <= u.items()]
        if not wide:
            mm.say(f"{mid}: a logo for a turtleneck or mock neck, but {mm._who(o)} wears none: left out")
        elif k not in necks:
            of = necks[max(wide, key=lambda w: len(unis[w]))]
            necks[k] = (of[0], dict(of[1], uniform=u))
    out = [(mid, o) for mid, o in ops_ if o["piece"] != "neck"]
    for mid, o in necks.values():
        on = {}                                          # place -> patch; the narrower uniform's wins, then the later one
        for p in sorted((p for _, p in stuck if p["uniform"].items() <= o["uniform"].items()), key=lambda p: len(p["uniform"])):
            on[p["place"], len(p["uniform"])] = on.get((p["place"], len(p["uniform"])), []) + [p]
        best = {pl: max(n for q, n in on if q == pl) for pl, _ in on}
        out.append((mid, dict(o, logos=[p for (pl, n), ps in on.items() if best[pl] == n for p in ps])))
    return out


def apply(mm, rules, ops_, added, stuck=()):
    """The clothes ops of a build: new shapes and pictures into `added`, the rules for them into Characters.mac.
    ops_: [(mod id, op)], the last one wins; stuck: the patch ops on collars, "png" as a full path."""
    ops_ = _with_logos(mm, ops_, stuck) if stuck else ops_
    uniforms = {json.dumps(o["uniform"], sort_keys=True): o["uniform"] for _, o in ops_}
    for group, wear in ((LEGS, _legwear), (("neck",), _neckwear), (TOPS, _topwear)):
        mine = [(mid, o) for mid, o in ops_ if o["piece"] in group]
        if group == TOPS:                                # a mock neck or turtleneck shows in the opening
            opened = [o["uniform"] for _, o in mine if o["piece"] == "jersey"]
            mine += [(mid, o) for mid, o in ops_ if o["piece"] == "neck" and any(o["uniform"].items() <= u.items() or u.items() <= o["uniform"].items() for u in opened)]
        asked = [u for u in uniforms.values() if any(o["uniform"] == u for _, o in mine)]
        shapes = {}                                      # shape file and look -> its new content, the same for every uniform
        for u in sorted(asked, key=len):
            looks = {}                                   # what this uniform wears: its own, else what its team wears
            for mid, o in sorted(mine, key=lambda x: len(x[1]["uniform"])):
                if o["uniform"].items() <= u.items():
                    looks[o["piece"]] = (mid, o)
            looks = {p: x for p, x in looks.items() if x[1]["style"] != "game"}
            if "jersey" in looks and not buttons(u):
                mm.say(f"{looks.pop('jersey')[0]}: open buttons, but {mm._who({'uniform': u})} wears a jersey without buttons: left out")
            if looks.keys() & set(group):
                wear(mm, rules, u, looks, [v for v in asked if v.items() > u.items()], shapes, added)
                mm.say(f"{next(x for p, x in looks.items() if p in group)[0]}: {' and '.join(PIECES[p]['label'].lower() for p in looks if p in group)} for {mm._who({'uniform': u})}")


def _read(mm, rel):
    import phyretex
    return phyretex.inflate(open(mm.original_path(rel), "rb").read())


def _put_shape(mm, mid, stock, new, blob, added):
    import phyretex
    mm._new_file(new, mid)
    cut = -len(R.STREAM)
    added[new] = phyretex.deflate(blob.replace(stock[:cut].encode(), new[:cut].encode()))
    return "assets/" + stock, "assets/" + new


def _put_picture(mm, mid, like, new, img, added):
    import phyretex
    from . import logoagx
    tpl = _read(mm, like)
    t = phyretex.parse(tpl)
    added[mm._new_file(new, mid)] = phyretex.deflate(logoagx.texture_cluster(tpl, "assets/" + new[:-len(R.STREAM)], mm._pixels(t, img, mid)))
    return "assets/" + new


CLEAR = "characters/baseball/Heads/maps/Head_Male_InnerMouth.png.mt.stream"             # see-through, 1024
MASK = "characters/baseball/Heads/maps/Head_Female_01_Eyeblack_01_MSK.png.mt.stream"    # where a colour goes, 1024
RELIEF = "characters/baseball/Bodies/maps/Player_Male_Arm_WristTape_WristOnly_NRM.png.mt.stream"


def _layer(mesh, n, cond, options):
    p = f"Layer{n}_"
    return [("Int32", p + "UVSet", mesh, cond, 1), ("Int32", p + "BlendMode", mesh, cond, 0),
            ("Int32", f"_switchUseLayer{n}", mesh, cond, 1), ("Int32", p + "LayerOptions", mesh, cond, options),
            ("Float", p + "UOffset", mesh, cond, 0.0)]


def _legwear(mm, rules, uniform, looks, but, shapes, added):
    from PIL import Image
    mid = next(iter(looks.values()))[0]
    short = looks["pants"][1]["style"] if "pants" in looks else ""
    own = colours(looks["pants"][1]).get("under") if short == "short_tights" else None      # None: the uniform's own sock colour
    band = "waistband" in looks
    one = R.body(rules, uniform)                         # one player: only that player's body
    bodies = [b for b in BODIES if one in (None, "Player_" + b)]
    tag, team = _tag(short, band, uniform), R._without(rules, R._team(rules, uniform), but)
    assets = mm.assets
    names = [(b, n) for b in bodies for n in (*LENGTHS, "BootCut_WithGuard_Left", "BootCut_WithGuard_Right")]
    if (short, band) not in shapes:
        shapes[short, band] = {}
    made = shapes[short, band]
    boxes = _boxes({(b, n): lid(_part(f"Player_{b}_Pants_{n}", assets).levels[0]) for b, n in
                    [(b, n) for b in BODIES for n in (*LENGTHS, "BootCut_WithGuard_Left", "BootCut_WithGuard_Right")]})
    pairs, socks = [], []
    for b, n in names:
        mm._cancel_point()
        stock = f"{BODY}Player_{b}_Pants_{n}{EXT}"
        if stock not in made:
            p = _part(f"Player_{b}_Pants_{n}", assets)
            if short:
                shorten(p, b, short, assets, boxes[b, n])
            if band:
                waistband(p, boxes[b, n])
            made[stock] = p.save()
        pairs.append(_put_shape(mm, mid, stock, stock.replace("_Pants_", f"_P{tag}_"), made[stock], added))
    if short:
        for b in bodies:
            stock = f"{BODY}Player_{b}_Socks_KneeCut{EXT}"
            if stock not in made:
                made[stock] = sock(_part(f"Player_{b}_Socks_KneeCut", assets), b, short, assets).save()
            socks.append(_put_shape(mm, mid, stock, stock.replace("_Socks_", f"_S{tag}_"), made[stock], added))
    when = R.shape_conditions(rules, [s for s, _ in pairs])
    R.team_shapes(rules, pairs, uniform, but)
    if socks:
        R.team_shapes(rules, socks, uniform, but, only=("Body",), rest="Socks")
    rows, done = [], {}
    if short == "short":                                 # the bare knee: the player's skin colour where the mask says
        rows += _layer("Pants", 4, team, 580) + [("Float", "Layer4_Roughness", "Pants", team, .6), ("Float", "Layer4_Skinness", "Pants", team, 1.0),
                                                 ("ColorID", "Layer4_ColorID", "Pants", team, "SkinColor"),
                                                 ("ColorRgba", "Layer4_Albedo", "Pants", team, "SkinColor")]
    if short == "short_tights":                                   # smooth stretch cloth, a little shiny
        rows += _layer("Pants", 6, team, 261 if own else 516) + [("Float", "Layer6_Roughness", "Pants", team, .42)]
        if not own:
            rows += [("ColorID", "Layer6_ColorID", "Pants", team, "SockBody"), ("ColorRgba", "Layer6_Albedo", "Pants", team, "SockBody")]
    if band:
        rows += _layer("Pants", 5, team, 257)
        cloth = band_picture(colours(looks["waistband"][1]))
    for (b, n), (stock, _) in zip(names, pairs):         # one picture per area, used by all pants that have it
        box = boxes[b, n]
        if box not in done:
            area, k = _areas(box), sorted(set(boxes.values())).index(box)
            new = f"characters/baseball/Bodies/maps/Pants_{tag}_%s{k}_%s.png.mt.stream"
            done[box] = []
            plain = lambda where, c: _fill_box(1024, area[where], Image.new("RGB", (8, 8), c), 5)
            if short == "short":
                done[box].append(("Layer4_LayerMaskMap", _put_picture(mm, mid, MASK, new % ("Skin", "MSK"), plain("skin", "white").getchannel("A").convert("RGB"), added)))
            if short == "short_tights":
                done[box].append(("Layer6_AlbedoMap", _put_picture(mm, mid, CLEAR, new % ("Under", "ALB"), plain("under", own), added)) if own else
                                 ("Layer6_LayerMaskMap", _put_picture(mm, mid, MASK, new % ("Under", "MSK"), plain("under", "white").getchannel("A").convert("RGB"), added)))
            if band:
                done[box].append(("Layer5_AlbedoMap", _put_picture(mm, mid, CLEAR, new % ("Band", "ALB"),
                                                                  _fill_box(1024, area["band"], cloth, 4), added)))
        rows += [("Texture2D", param, "Pants", R._all([when[stock], team]), pic) for param, pic in done[box]]
    R.add_rules(rules, rows)


def _neckwear(mm, rules, uniform, looks, but, shapes, added):
    mid, op = looks["neck"]
    one = R.head(rules, uniform)
    heads = [h for h in HEADS if one in (None, h)]
    if not heads:
        raise ValueError(f"no collar for {one}")
    on = logos(op.get("logos", ()))
    look = json.dumps([op["style"], [[g["key"], round(float(g["at"]), 4), g["across"], g["up"]] for g in on]])
    tag, team, pairs = _tag(look if on else op["style"], uniform), R._without(rules, R._team(rules, uniform), but), []
    for h in heads:
        mm._cancel_point()
        stock = f"{HEAD}{h}{EXT}"
        if (stock, look) not in shapes:
            shapes[stock, look] = collar(PM.Part(gear3d._part(HEAD + h + ".DAE", mm.assets)), op["style"], on).save()
        pairs.append(_put_shape(mm, mid, stock, stock.replace("/Head_", f"/{tag}_"), shapes[stock, look], added))
    R.team_shapes(rules, pairs, uniform, but)
    pic = _put_picture(mm, mid, CLEAR, f"characters/baseball/Heads/maps/Collar_{tag}_ALB.png.mt.stream",
                       _fill_box(1024, NECK_BOX, collar_picture(colours(op), logos_=on), 3), added)
    R.add_rules(rules, _layer("HeadMesh", 7, team, 325) + [("Texture2D", "Layer7_AlbedoMap", "HeadMesh", team, pic),
                                                           ("Float", "Layer7_Roughness", "HeadMesh", team, .85),
                                                           ("Float", "Layer7_Skinness", "HeadMesh", team, 0.0)])


def _topwear(mm, rules, uniform, looks, but, shapes, added):
    """Open buttons and the necklace: the jersey."""
    from PIL import Image
    from . import unbutton as U
    mid = next(x for p, x in looks.items() if p in TOPS)[0]
    wear = {p: looks[p][1]["style"] for p in TOPS if p in looks}
    one, head = R.body(rules, uniform), R.head(rules, uniform) if wear.get("necklace", "").endswith(UNDER_IT) else None
    look = json.dumps([wear, head])
    names = [n for n in JERSEYS if one is None or n.startswith(one + "_")]
    under = colours(looks["neck"][1])["cloth"] if "neck" in looks else None
    tag, team = _tag(wear, uniform), R._without(rules, R._team(rules, uniform), but)
    if "boxes" not in shapes:
        shapes["boxes"] = _boxes({n: _free(_part(n, mm.assets).levels[0]) for n in JERSEYS}, .02, .02)
    pairs, boxes = [], shapes["boxes"]
    for n in names:
        mm._cancel_point()
        stock = f"{BODY}{n}{EXT}"
        if (stock, look) not in shapes:
            shapes[stock, look] = top(_part(n, mm.assets), n, wear, boxes[n], head, mm.assets).save()
        pairs.append(_put_shape(mm, mid, stock, stock.replace("_Jersey_", f"_J{tag}N_"), shapes[stock, look], added))
    when = R.shape_conditions(rules, [s for s, _ in pairs])
    R.team_shapes(rules, pairs, uniform, but)
    rows, pics, plain = [], {}, lambda c: Image.new("RGB", (8, 8), c)
    bare, shirt = R.undershirt(rules)
    bare, shirt = R._all([team, bare]), R._all([team, shirt])
    if "necklace" in wear:
        style = wear["necklace"].removesuffix(UNDER_IT)
        rows += _layer("JerseyMesh", 9, team, 341) + [("Float", "Layer9_Roughness", "JerseyMesh", team, .85 if style == "cord" else .2),
                                                      ("Float", "Layer9_Metalness", "JerseyMesh", team, 1.0 if style in METAL else 0.0),
                                                      ("Float", "Layer9_Skinness", "JerseyMesh", team, 0.0)]
    if "jersey" in wear:                                 # layer 10: the chest or undershirt, 11: its shadows and the buttonholes
        if under:
            rows += _layer("JerseyMesh", 10, team, 645) + [("Float", "Layer10_Roughness", "JerseyMesh", team, .85)]
        else:
            for cond, colour, options in ((bare, "SkinColor", 708), (shirt, "UndershirtColor", 644)):
                rows += _layer("JerseyMesh", 10, cond, options) + [
                    ("Float", "Layer10_Roughness", "JerseyMesh", cond, .6 if colour == "SkinColor" else .85),
                    ("ColorID", "Layer10_ColorID", "JerseyMesh", cond, colour), ("ColorRgba", "Layer10_Albedo", "JerseyMesh", cond, colour)]
            rows.append(("Float", "Layer10_Skinness", "JerseyMesh", bare, 1.0))
        rows += _layer("JerseyMesh", 11, team, 257)
        flat = _put_picture(mm, mid, RELIEF, f"characters/baseball/Bodies/maps/Chest_{tag}_NRM.png.mt.stream", Image.new("RGB", (512, 512), "#8080FF"), added)      # no creases of the jersey
        rows.append(("Texture2D", "Layer10_NormalMap", "JerseyMesh", team, flat))

    def put(kind, like, img):
        return _put_picture(mm, mid, like, f"characters/baseball/Bodies/maps/{kind}_{tag}_{k}_{'MSK' if like == MASK else 'ALB'}.png.mt.stream", img, added)
    for n, (stock, _) in zip(names, pairs):              # one picture per area, used by all jerseys that have it
        box = boxes[n]
        if box not in pics:
            k, area, pics[box] = sorted(set(boxes.values())).index(box), U.areas(box), []
            if "necklace" in wear:
                pics[box].append(("Layer9_AlbedoMap", team, put("Necklace", CLEAR, _fill_box(
                    1024, area["necklace"] if "jersey" in wear else box, necklace_picture(style, colours(looks["necklace"][1])), 2))))
            if "jersey" in wear:
                pics[box].append(("Layer10_LayerMaskMap", team, put("Chest", MASK, _fill_box(1024, area["chest"], plain("white"), 2).getchannel("A").convert("RGB"))))
                if under:
                    pics[box].append(("Layer10_AlbedoMap", team, put("Chest", CLEAR, _fill_box(1024, area["chest"], plain(under), 2))))
                for cond, has in ((team, True),) if under else ((bare, False), (shirt, True)):
                    img = _fill_box(1024, area["chest"], U.shades(has), 2)
                    img.alpha_composite(_fill_box(1024, area["hole"], plain(HOLE), 2))
                    pics[box].append(("Layer11_AlbedoMap", cond, put("Shirt" if has else "Skin", CLEAR, img)))
        rows += [("Texture2D", param, "JerseyMesh", R._all([when[stock], cond]), pic) for param, cond, pic in pics[box]]
    R.add_rules(rules, rows)
