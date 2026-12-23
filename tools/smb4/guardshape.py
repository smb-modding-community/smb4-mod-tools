"""Moulded guards for batters: an elbow shell and a leg guard, wrapped round the limb of each body (original shapes).

ride = the place of the game's guard each point moves with (gearshape.write copies its bones).
Everything is measured on the game's own guard of that body (the points gear3d reads): it lies on the sleeve or the trouser
leg, so a shape that lies on it fits the player too. Frame = gear3d's: metres, Y up, the player looks at +z, their left is +x.

    build("elbow_guard", "shell", "Male_Average", "Left") -> [(pos, normal, uv, tri, ride)] big, small
    shapes(piece, stock points, stock triangles, side, body)   -> the same, from a mesh already read

A place on a limb is (f, a): f = 0 at the top of the game's guard .. 1 at its bottom end, a = degrees round the limb, 0 = the
middle of the guard (elbow: the back of the arm; leg: the shin), + = towards the player's outer side.
"""
from . import gear3d  # adds the user site-packages: numpy

import numpy as np  # noqa: E402

STYLES = {"elbow_guard": "shell", "ankle_guard": "shell"}
# own areas of the game's guard pictures (0..1, v down), one per part, so each can get its own colour (gearshape.PIECES)
AREAS = {"elbow_guard": {"shell": (.49, .71, .60, .85), "cap": (.46, .62, .13, .31), "edge": (.125, .22, .81, .95), "straps": (.228, .27, .49, .77)},
         "ankle_guard": {"shell": (.115, .345, .645, .765), "edge": (.165, .585, .53, .585), "straps": (.72, .785, .07, .60)}}
FILES = {"elbow_guard": "ElbowGuard", "ankle_guard": "AnkleGuard"}


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def _hits(P, T, o, d):
    """(first, last) distance along each ray (origins o, directions d) to the triangles, nan = none."""
    a, e1, e2 = P[T[:, 0]], P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]
    first, last = np.full(len(o), np.nan), np.full(len(o), np.nan)
    for i in range(len(o)):
        h = np.cross(d[i], e2)
        det = (e1 * h).sum(1)
        ok = np.abs(det) > 1e-14
        inv = 1 / np.where(ok, det, 1)
        s = o[i] - a
        u = (s * h).sum(1) * inv
        q = np.cross(s, e1)
        v, t = (q @ d[i]) * inv, (e2 * q).sum(1) * inv
        t = t[ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > .01)]
        if len(t):
            first[i], last[i] = t.min(), t.max()
    return first, last


def _smooth(R, n, wrap=True):
    for _ in range(n):
        up, dn = np.vstack([R[:1], R[:-1]]), np.vstack([R[1:], R[-1:]])
        l, r = (np.roll(R, 1, 1), np.roll(R, -1, 1)) if wrap else (np.c_[R[:, :1], R[:, :-1]], np.c_[R[:, 1:], R[:, -1:]])
        R = (R * 2 + up + dn + l + r) / 6
    return R


def _fill(R):
    """nan cells from their neighbours, spreading."""
    R = R.copy()
    while np.isnan(R).any():
        near = np.stack([np.vstack([R[:1], R[:-1]]), np.vstack([R[1:], R[-1:]]), np.roll(R, 1, 1), np.roll(R, -1, 1)])
        n = (~np.isnan(near)).sum(0)
        new = np.where(np.isnan(R) & (n > 0), np.nansum(near, 0) / np.maximum(n, 1), R)
        if np.array_equal(np.isnan(new), np.isnan(R)):
            raise ValueError("this is not a guard that goes round a limb")
        R = new
    return R


class _Limb:
    """The surface the guard lies on, as a radius round the limb's middle line."""
    F, A = np.linspace(0, 1, 41), np.arange(0, 360, 6)

    def __init__(self, P, T, axis, front, sign, under=None):
        self.axis, self.front, self.sign = _unit(np.float64(axis)), _unit(np.float64(front)), sign
        self.side = np.cross(self.axis, self.front)
        if self.side[0] * sign < 0 or (abs(self.side[0]) < 1e-9 and self.side[1] < 0):
            self.side = -self.side                              # + = the player's outer side (or up)
        s = P @ self.axis
        self.s0, self.len = s.min(), np.ptp(s)
        # middle line: a straight line through the middles of slices that go all the way round (or `under` metres below a flap)
        x, y, rows = P @ self.front, P @ self.side, []
        for f in np.linspace(.02, .98, 25):
            m = np.abs((s - self.s0) / self.len - f) < .035
            if m.sum() < 12:
                continue
            c = np.array([x[m].min() + x[m].max(), y[m].min() + y[m].max()]) / 2
            if under is not None:
                near = m & (np.abs(y - c[1]) < .02)
                if near.any():
                    rows.append((f, x[near].min() - under, c[1]))
                continue
            ang = np.sort(np.degrees(np.arctan2(y[m] - c[1], x[m] - c[0])))
            if np.diff(np.r_[ang, ang[0] + 360]).max() < 60:
                rows.append((f, *c))
        r = np.array(rows)
        self.line = [np.polyfit(r[:, 0], r[:, k], 1) for k in (1, 2)]
        g, a = np.meshgrid(self.F, self.A, indexing="ij")
        first, last = _hits(P, T, self.middle(g.ravel()), self.way(a.ravel()))
        self.R, self.out = (_smooth(_fill(v.reshape(g.shape)), 4) for v in (first, last))

    def middle(self, f):
        f = np.asarray(f, float)
        return ((self.s0 + f * self.len)[..., None] * self.axis + np.polyval(self.line[0], f)[..., None] * self.front +
                np.polyval(self.line[1], f)[..., None] * self.side)

    def way(self, a):
        a = np.radians(np.asarray(a, float))
        return np.cos(a)[..., None] * self.front + np.sin(a)[..., None] * self.side

    def radius(self, f, a, grid=None):
        R = self.R if grid is None else grid
        i, j = np.clip(np.asarray(f, float), 0, 1) * (len(self.F) - 1), (np.asarray(a, float) % 360) / 6
        i0, j0 = np.minimum(i.astype(int), len(self.F) - 2), j.astype(int) % 60
        u, v, j1 = i - i0, j - np.floor(j), (j0 + 1) % 60
        return (R[i0, j0] * (1 - u) + R[i0 + 1, j0] * u) * (1 - v) + (R[i0, j1] * (1 - u) + R[i0 + 1, j1] * u) * v

    def at(self, f, a, h):
        """Points h metres above the surface."""
        return self.middle(f) + self.way(a) * (self.radius(f, a) + h)[..., None]


def _sheet(P):
    """Triangles of a grid of points (rows x columns x 3)."""
    n, m = P.shape[:2]
    k = np.arange(n * m).reshape(n, m)
    a, b, c, d = k[:-1, :-1].ravel(), k[:-1, 1:].ravel(), k[1:, 1:].ravel(), k[1:, :-1].ravel()
    return P.reshape(-1, 3), np.concatenate([np.c_[a, b, c], np.c_[a, c, d]])


def _part(P, T, out, area, st=None):
    """(pos, normal, uv, tri): triangles turned so they face along `out` (one direction per point), soft normals."""
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    wrong = (n * out[T].mean(1)).sum(1) < 0
    T, n = np.where(wrong[:, None], T[:, ::-1], T), np.where(wrong[:, None], -n, n)
    _, w = np.unique(np.round(P, 6), axis=0, return_inverse=True)
    w = w.ravel()
    N = np.zeros((w.max() + 1, 3))
    np.add.at(N, w[T].ravel(), np.repeat(n, 3, 0))
    u0, u1, v0, v1 = area
    st = np.full((len(P), 2), .5) if st is None else np.clip(st, 0, 1)
    return P, _unit(N[w]), np.c_[u0 + (u1 - u0) * st[:, 0], v0 + (v1 - v0) * st[:, 1]], T


def _ride(parts, at):
    """Stiff parts: every point moves with this one place of the game's guard."""
    return [(*p, np.broadcast_to(at, p[0].shape)) for p in parts]


def _join(parts):
    P, N, UV, T, R, at = [], [], [], [], [], 0
    for p, n, uv, t, ride in parts:
        t = t[np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1) > 1e-10]     # folded ones
        P.append(p), N.append(n), UV.append(uv), T.append(t + at), R.append(ride)
        at += len(p)
    return tuple(np.concatenate(x) for x in (P, N, UV, T, R))


class _Shell:
    """A shell on a limb: top(u) and bottom(u) = f of its ends, sides(v) = degrees of its (inner, outer) side edges, height(u, v,
    f, a) = metres above the surface; u -1..1 across (+ = outer), v 0..1 down."""

    def __init__(self, limb, top, bottom, sides, height, round=.12):
        self.round, self.limb, self.top, self.bottom, self.sides, self.height = round, limb, top, bottom, sides, height

    def place(self, u, v):
        inner, outer = self.sides(v)
        top, bottom = self.top(u), self.bottom(u)
        f, a = top * (1 - v) + bottom * v, np.where(u < 0, u * inner, u * outer)
        k = self.round * (np.abs(u) * np.abs(2 * v - 1)) ** 4                   # rounded corners
        return f + (top + bottom - 2 * f) * k * .5, a * (1 - k)

    def over(self, f, a):
        """How high its outside is at a place, 0 beyond it."""
        a = (np.asarray(a, float) + 180) % 360 - 180
        f = np.broadcast_to(np.asarray(f, float), a.shape)
        u = np.zeros(a.shape)
        for _ in range(6):
            v = np.clip((f - self.top(u)) / (self.bottom(u) - self.top(u)), 0, 1)
            inner, outer = self.sides(v)
            raw = np.where(a < 0, a / inner, a / outer)
            u = np.clip(raw, -1, 1)
        return self.height(u, v, f, a) * _ease(1.14 - np.abs(raw), 0, .14)

    def sheet(self, area, rows, cols):
        v, u = np.meshgrid(np.linspace(0, 1, rows), np.linspace(-1, 1, cols), indexing="ij")
        f, a = self.place(u, v)
        P, T = _sheet(self.limb.at(f, a, self.height(u, v, f, a)))
        return _part(P, T, self.limb.way(a).reshape(-1, 3), area, np.c_[(u.ravel() + 1) / 2, v.ravel()])

    def parts(self, area, rows, cols, bead, sink=-.005):
        """The shell itself and the round bead along its edge."""
        limb = self.limb
        v, u = np.meshgrid(np.linspace(0, 1, rows), np.linspace(-1, 1, cols), indexing="ij")
        f, a = self.place(u, v)
        out = [self.sheet(area["shell"], rows, cols)]
        top = out[0][0].reshape(rows, cols, 3)
        ring = np.r_[[(0, k) for k in range(cols)], [(k, cols - 1) for k in range(1, rows)],
                     [(rows - 1, k) for k in range(cols - 2, -1, -1)], [(k, 0) for k in range(rows - 2, -1, -1)]]     # closed
        i, j = ring.T
        e, up = top[i, j], limb.way(a[i, j])
        along = _unit(np.gradient(e, axis=0))
        along[0] = along[-1] = _unit(along[0] + along[-1])
        off = _unit(np.cross(along, up))
        off = off * np.sign((off * (e - top.mean((0, 1)))).sum())                             # away from the shell
        low = limb.at(f[i, j], a[i, j], np.full(len(e), sink))
        prof = [(-.7, .15), (.2, .95), (1.0, -.2)] if rows > 8 else [(-.6, .3), (.8, .3)]
        rim = np.stack([e + off * x * bead + up * y * bead for x, y in prof] + [low + off * bead * .3], 1)
        P, T = _sheet(rim)
        way = (rim - (e - up * bead)[:, None]).reshape(-1, 3)
        st = np.stack(np.meshgrid(np.linspace(0, 1, len(ring)), np.linspace(0, 1, rim.shape[1]), indexing="ij"), -1).reshape(-1, 2)
        return out + [_part(P, T, way, area["edge"], st)]


def _strap(limb, area, f, tilt, wide, n, over, thick, reach=180):
    """A flat band round the limb at f (reach = degrees either side); over(f, a) = how high it lies above the surface there."""
    a = np.linspace(-reach, reach, n + 1)
    rows = []
    for x, h in ((-1, -.5), (-.92, 1), (.92, 1), (1, -.5)):
        g = f + tilt * np.cos(np.radians(a)) + x * wide / 2
        rows.append(limb.at(g, a, np.maximum.reduce([np.maximum(over(f + tilt * np.cos(np.radians(a)) + s * wide / 2, a), over(f + tilt * np.cos(np.radians(a)) + s * wide / 2, a + d))
                                                           for s in (-1, 0, 1) for d in (-180 / n, 180 / n)]) + h * thick + .0012))
    P = np.stack(rows, 1)
    out = limb.way(np.repeat(a[:, None], 4, 1)) + limb.axis * np.float64([-1.5, -.2, .2, 1.5])[None, :, None]
    st = np.stack(np.meshgrid(np.linspace(0, 1, n + 1), [0, .1, .9, 1], indexing="ij"), -1)[..., ::-1].reshape(-1, 2)
    P, T = _sheet(P)
    return _part(P, T, out.reshape(-1, 3), area["straps"], st)


def _ease(x, a, b):
    x = np.clip((x - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def _elbow(P, T, side, big, e):
    """Stiff pieces with elastic under them, as the arm is bent while batting: a plate on the upper arm, a cap on the elbow, a
    plate on the forearm. e = f of the elbow joint."""
    s = 1 if side == "Left" else -1
    limb, area = _Limb(P, T, (.86 * s, -.51, 0), (0, 0, -1), s), AREAS["elbow_guard"]
    wide = lambda a, b: lambda v: (a + (b - a) * v,) * 2
    dome = lambda u: 1 - np.abs(u) ** 3

    def above(u, v, f, a):
        room = limb.radius(f, a, limb.out) - limb.radius(f, a)                  # clear of the jersey sleeve: inside the game's guard
        return np.minimum(.006 + .009 * dome(u) * (1 - _ease(v, .7, 1)), np.maximum(room - .004, .001) + .03 * _ease(f, .34, .42))

    def sides(v):
        w = 88 - 30 * _ease(v, .30, 1)
        return w, w
    upper = _Shell(limb, lambda u: .05 + .035 * u ** 2, lambda u: e - .085 + .045 * u ** 2, wide(104, 96), above, .08)
    lower = _Shell(limb, lambda u: e + .085 - .075 * u ** 2, lambda u: 1.0 - .16 * np.abs(u) ** 2.4, sides,
                   lambda u, v, f, a: .006 + .011 * dome(u) * _ease(v, -.05, .35) * (1 - .5 * _ease(v, .4, 1)), .08)
    cap = _Shell(limb, lambda u: e - .125 + .055 * u ** 2, lambda u: e + .14 - .06 * u ** 2, lambda v: (50 - 50 * (v - .45) ** 2,) * 2,
                 lambda u, v, f, a: .0105 + .008 * (1 - u ** 2) * (1 - (2 * v - 1) ** 2), .10)
    elastic = _Shell(limb, lambda u: e - .16 + 0 * u, lambda u: e + .16 + 0 * u, wide(80, 80), lambda u, v, f, a: .001 + 0 * u, 0)
    n, rings = 22 if big else 14, (e - .19, e + .215)
    top = upper.parts(area, 9 if big else 5, 13 if big else 7, .0042) + [_strap(limb, area, rings[0], .006, .10, n, upper.over, .003)]
    low = lower.parts(area, 9 if big else 5, 13 if big else 7, .0042) + [_strap(limb, area, rings[1], -.008, .09, n, lower.over, .003)]
    mid = cap.parts({**area, "shell": area["cap"]}, 7 if big else 4, 9 if big else 5, .0036, 0)
    mid.append(elastic.sheet(area["straps"], 8 if big else 5, 9 if big else 5))
    joint = lambda p: limb.at((p @ limb.axis - limb.s0) / limb.len, np.full(len(p), 90.0), 0)     # bends like the side of the elbow
    return _join(_ride(top, limb.at(.22, 0, .02)) + _ride(low, limb.at(.9, 0, .02)) + [(*p, joint(p[0])) for p in mid])


def _leg(P, T, side, big, _):
    s, area = 1 if side == "Left" else -1, AREAS["ankle_guard"]
    P0, w = np.unique(np.round(P, 5), axis=0, return_inverse=True)
    lab, W = np.arange(len(P0)), w.ravel()[T]
    while True:                                                                 # its two loose pieces: shin and foot flap
        new = lab.copy()
        np.minimum.at(new, W.ravel(), np.repeat(lab[W].min(1), 3))
        if np.array_equal(new, lab):
            break
        lab = new
    of = lab[W[:, 0]]
    top = of == lab[P0[:, 1].argmax()]
    def part(keep):
        k, i = np.unique(T[keep], return_inverse=True)
        return P[k], i.reshape(-1, 3)
    limb = _Limb(*part(top), (0, -1, 0), (0, 0, 1), s)
    foot = _Limb(*part(~top), (0, -.72, .69), (0, .69, .72), s, under=.05)

    def height(u, v, f, a):
        return .005 + .010 * (1 - np.abs(u) ** 3)
    def bottom(u):                                                              # up over the instep, a round lobe over the outer ankle bone
        lobe = .95 - .16 * (1 - np.sqrt(np.clip(1 - ((u - .70) / .34) ** 2, 0, 1)))
        return np.where(u < .36, .705 + .05 * np.clip(-u, 0, 1) - .06 * np.clip(-u, 0, 1) ** 4 + .085 * _ease(u, .02, .36), lobe)
    shell = _Shell(limb, lambda u: .045 - .04 * u + .03 * u ** 2,
                   bottom,
                   lambda v: (92 - 8 * v, 104 + 6 * v), height)
    flap = _Shell(foot, lambda u: .03 + .16 * u ** 2, lambda u: .97 - .12 * u ** 2, lambda v: (58 - 4 * v, 58 - 4 * v),
                  lambda u, v, f, a: .005 + .006 * (1 - np.abs(u) ** 3), .16)
    over, n = shell.over, 26 if big else 12
    shin = shell.parts(area, 17 if big else 7, 15 if big else 8, .0042)
    toes = flap.parts(area, 7 if big else 4, 9 if big else 5, .0038) + [_strap(foot, area, .50, 0, .26, 10 if big else 4, flap.over, .003, 62)]
    straps = [(.155, 0, .125), (.52, 0, .125)]
    shin += [_strap(limb, area, f, tilt, wide, n, over, .003) for f, tilt, wide in straps]
    a, v = np.meshgrid([-20, 0, 20], np.linspace(0, 1, 4))                       # the elastic between shin and flap
    low = np.full(a.shape, .003)
    Q, K = _sheet(limb.at(np.full(a.shape, .68), a, low) * (1 - v)[..., None] + foot.at(np.full(a.shape, .12), a, low) * v[..., None])
    link = _part(Q, K, limb.way(a).reshape(-1, 3), area["straps"], np.stack([a / 40 + .5, v], -1).reshape(-1, 2))
    knee, toe = limb.at(.4, 0, .01), foot.at(.6, 0, .01)
    link = (*link, np.where(v.reshape(-1, 1) < .5, knee, toe))
    return _join(_ride(shin, knee) + _ride(toes, toe) + [link])


def shapes(piece, P, T, side, body):
    P, T = np.float64(P), np.asarray(T)
    make = {"elbow_guard": _elbow, "ankle_guard": _leg}[piece]
    e = .68 if "Female" in body else .62                                        # where the bones of the game's guards bend
    return [make(P, T, side, True, e), make(P, T, side, False, e)]


def build(piece, style, body, side, assets=None):
    if STYLES.get(piece) != style:
        raise ValueError(f"no style {style!r}")
    pos, _, tri = gear3d._mesh(f"Player_{body}_{FILES[piece]}_{side}", assets)
    return shapes(piece, pos, tri, side, body)
