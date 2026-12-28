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

STYLES = {"elbow_guard": ("shell", "srz", "srz2"), "ankle_guard": ("shell", "srz")}
# own areas of the game's guard pictures (0..1, v down), one per part, so each can get its own colour (gearshape.PIECES).
# shell + cap: the smooth pads; the pro guards' cover, panel, lower and foot: the matte woven cloth, as on the real ones
AREAS = {"elbow_guard": {"shell": (.49, .71, .60, .85), "cap": (.46, .62, .13, .31), "edge": (.125, .22, .81, .95), "straps": (.228, .27, .49, .77),
                         "cover": (.172, .215, .42, .79), "panel": (.285, .328, .42, .65), "lower": (.285, .328, .67, .93),
                         "tabs": (.73, .88, .62, .84), "pad": (.02, .14, .19, .36)},
         "ankle_guard": {"shell": (.115, .345, .645, .765), "edge": (.165, .585, .53, .585), "straps": (.72, .785, .07, .60),
                         "cover": (.155, .32, .815, .87), "panel": (.34, .475, .815, .87), "foot": (.495, .63, .815, .87),
                         "tabs": (.38, .60, .645, .765), "pad": (.87, .965, .07, .30)}}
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


def _leg_limbs(P, T, s):
    """The game's leg guard is two loose pieces: the surfaces of the shin and of the foot flap."""
    P0, w = np.unique(np.round(P, 5), axis=0, return_inverse=True)
    lab, W = np.arange(len(P0)), w.ravel()[T]
    while True:
        new = lab.copy()
        np.minimum.at(new, W.ravel(), np.repeat(lab[W].min(1), 3))
        if np.array_equal(new, lab):
            break
        lab = new
    top = lab[W[:, 0]] == lab[P0[:, 1].argmax()]

    def part(keep):
        k, i = np.unique(T[keep], return_inverse=True)
        return P[k], i.reshape(-1, 3)
    return _Limb(*part(top), (0, -1, 0), (0, 0, 1), s), _Limb(*part(~top), (0, -.72, .69), (0, .69, .72), s, under=.05)


def _leg(P, T, side, big, _):
    s, area = 1 if side == "Left" else -1, AREAS["ankle_guard"]
    limb, foot = _leg_limbs(P, T, s)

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


# ---------- the pro guards: padded cloth shells with a taped edge, a sewn-on panel and wide pull-tab straps ----------
def _wave(x, n):
    """0..1 back and forth n times while x goes 0..1: the cloth keeps its size on a small area of the picture."""
    return 1 - np.abs((x * n) % 2 - 1)


def _steps(n, m, e):
    """n steps before a seam (which is 1), m after it (up to 2), with a step of e on both sides of it."""
    return np.r_[np.linspace(0, 1 - e, n), 1, np.linspace(1 + e, 2, m)] if e else np.r_[np.linspace(0, 1, n + 1), np.linspace(1, 2, m)[1:]]


class _Pad(_Shell):
    """A padded shell: u, v = the grid's places, seam = the points on the seam, panel = the cells that are the other part."""

    def cloth(self, area, u, v, seam, panel, names, folds, lip=0.0, deep=.0022):
        f, a = self.place(u, v)
        h = self.height(u, v, f, a) + lip * _ease(1 - v, .86, 1) - deep * seam * (1 - _ease(np.abs(u), .8, .97))
        P, T = _sheet(self.limb.at(f, a, h))
        P, N, _, T = _part(P, T, self.limb.way(a).reshape(-1, 3), (0, 1, 0, 1))
        self.edge, out, k = (P.reshape(*u.shape, 3), f, a), [], np.tile(panel.ravel(), 2)
        flat = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) < 1e-10     # rows that end in one point
        st = np.c_[_wave((u.ravel() + 1) / 2, folds[0]), _wave(v.ravel(), folds[1])]
        for name, keep in zip(names, (~k & ~flat, k & ~flat)):
            if keep.any():
                i, t = np.unique(T[keep], return_inverse=True)
                u0, u1, v0, v1 = area[name]
                out.append((P[i], N[i], np.c_[u0 + (u1 - u0) * st[i, 0], v0 + (v1 - v0) * st[i, 1]], t.reshape(-1, 3)))
        return out

    def tape(self, area, prof, skip=1, sink=-.004):
        """The wide tape sewn round the edge: prof = (metres outward, metres up) from the edge, from the inside out. sink = where
        its underside ends, metres above the surface (None: just under the edge, for a shell with a lining)."""
        top, f, a = self.edge
        n, m = f.shape
        rows, cols = [*range(0, n - 1, skip), n - 1], [*range(0, m - 1, skip), m - 1]
        ring = np.r_[[(0, k) for k in cols], [(k, m - 1) for k in rows[1:]], [(n - 1, k) for k in cols[-2::-1]], [(k, 0) for k in rows[-2::-1]]]
        far = np.linalg.norm(np.diff(top[tuple(ring.T)], axis=0), axis=1) > 1e-6
        i, j = ring[np.r_[True, far]].T
        e, up = top[i, j], self.limb.way(a[i, j])
        step = _unit(np.roll(e[:-1], -1, 0) - e[:-1])
        along = _unit(step + np.roll(step, 1, 0))
        along = np.vstack([along, along[:1]])
        off = _unit(np.cross(along, up))
        off = off * np.sign((off * (e - top.mean((0, 1)))).sum())
        low = e - up * .0055 - off * .004 if sink is None else self.limb.at(f[i, j], a[i, j], np.full(len(e), sink))
        rim = np.stack([e + off * x + up * y for x, y in prof] + [low + off * prof[-1][0] * .5], 1)
        P, T = _sheet(rim)
        way = (rim - (e - up * (.004 if sink is not None else .003) - off * (.002 if sink is not None else .005))[:, None]).reshape(-1, 3)
        st = np.stack(np.meshgrid(_wave(np.linspace(0, 1, len(e)), 4), np.linspace(0, 1, rim.shape[1]), indexing="ij"), -1).reshape(-1, 2)
        return _part(P, T, way, area["edge"], st[:, ::-1] if area["edge"][1] - area["edge"][0] < .2 else st)


def _slab(limb, box, f, a, h, thick, sink=.003, folds=(1, 1), floor=None):
    """A flat strip of cloth or rubber: f, a, h = grids of its top (h = metres above the surface), its edges turned down (the
    lower one as far as `floor` metres above the surface)."""
    pad = lambda x: np.pad(x, 1, mode="edge")
    F, A, Q = pad(f), pad(a), pad(h + thick)
    rim = np.ones(F.shape, bool)
    rim[1:-1, 1:-1] = False
    Q = np.where(rim, Q - thick - sink, Q)
    if floor is not None:
        Q[-1] = np.minimum(Q[-1], floor)
    P, T = _sheet(limb.at(F, A, Q))
    way = limb.way(A) * 1.0
    way[0] -= limb.axis * 1.5
    way[-1] += limb.axis * 1.5
    s, t = np.meshgrid(np.linspace(0, 1, F.shape[0]), np.linspace(0, 1, F.shape[1]), indexing="ij")
    return _part(P, T, way.reshape(-1, 3), box, np.c_[_wave(s.ravel(), folds[0]), _wave(t.ravel(), folds[1])])


def _band(limb, area, f, wide, over, n, gap, slant, tab=0.0, thick=.0028, reach=180, lift=.0008, floor=None):
    """A wide elastic strap round the limb that ends in front, `gap` degrees either side of the middle, both ends cut at the
    same slant, each with a rubber pull tab `tab` degrees long. floor: a strap that hangs over the end of a sleeve, its upper and
    lower half each as wide as what is under them, its lower edge closed down to `floor` above the surface."""
    x = np.float64([-1, 1])[:, None]
    lift = lift + limb.R.mean() * (1 - np.cos(np.radians((reach - gap) / (n if reach == 180 else n // 4 * 2))))     # few steps cut corners

    def grid(a, lean):
        a = a + slant * x * lean
        g = f + x * wide / 2 + 0 * a
        if floor is not None:
            r = [limb.radius(f + d * x * wide / 2 + 0 * a, a + e) + over(f + d * x * wide / 2 + 0 * a, a + e) for d in (0, .5, 1) for e in (-5, 0, 5)]
            return g, a, np.maximum.reduce(r) - limb.radius(g, a) + lift
        return g, a, np.maximum.reduce([over(f + d * wide / 2 + 0 * a, a + e) for d in (-1, -.5, 0, .5, 1) for e in (-5, 0, 5)]) + lift
    if reach == 180:
        t = np.linspace(0, 1, n + 1)
        out = [_slab(limb, area["straps"], *grid(gap + (360 - 2 * gap) * t, np.clip(np.abs(2 * t - 1) * 4 - 3, 0, 1)), thick, folds=(1, 4), floor=floor)]
    else:
        t = np.linspace(0, 1, n // 4 + 1)
        out = [_slab(limb, area["straps"], *grid(m * (gap + (reach - gap) * t), 1 - t), thick) for m in (1, -1)]
    if tab:
        for m in (1, -1):
            q = np.sort(m * np.float64([gap - tab, gap + .4]))
            out.append(_slab(limb, area["tabs"], *grid(q, np.ones(2)), thick * .75))
    return out


def _lining(pad, area, cols, deep, h=.0015, rows=2):
    """The black inside you see at the open top: from the edge's inner side down to the surface (h None: along the whole inside)."""
    u, t = np.meshgrid(np.linspace(-.97, .97, cols), np.linspace(0, 1, rows), indexing="ij")
    v = t * deep
    f, a = pad.place(u, v)
    lift = pad.height(u, v, f, a) - .0045 if h is None else np.where(t > 0, h, pad.height(u, v, f, a))
    P, T = _sheet(pad.limb.at(f, a, lift))
    return _part(P, T, -pad.limb.way(a).reshape(-1, 3) - pad.limb.axis, area["pad"], np.c_[(u.ravel() + 1) / 2, t.ravel()])


TAPE = [(-.0085, .0008), (-.0035, .0033), (.0022, .0014), (.0026, -.0045)]
#         rows above / below the seam, step at the seam, columns, tape points and step, strap steps, lower piece rows / columns
SIZES = [(7, 6, .05, 15, TAPE, 1, 22, 7, 13), (5, 4, 0, 11, TAPE[:3], 1, 14, 5, 9), (3, 3, 0, 9, [TAPE[0], TAPE[2]], 1, 10, 3, 7)]
FLAT = [(-.0085, .0004), (-.0070, .0025), (.0014, .0019)]
# the elbow guards, one per detail level: rows above / below the seam, step at the seam, columns of the one-piece and of the two-piece (degrees
# from the middle), tape points, strap steps, forearm piece rows / columns, lining rows / columns
ELBOW = [(7, 5, .06, (0, 12, 25, 36, 45, 52, 60, 70, 80, 89, 96, 101, 105, 107), (0, 13, 27, 41, 51, 60, 72, 83, 93, 101, 107), FLAT, 22,
          5, (0, 18, 36, 50, 64, 76, 83, 87), 5, 11),
         *[(4, 3, 0, *[(0, 24, 45, 60, 78, 93, 102, 107)] * 2, [FLAT[0], (-.002, .0026), (.0018, 0)], 14, 4, (0, 28, 54, 76, 87), 4, 7),
           (3, 2, 0, *[(0, 45, 60, 86, 107)] * 2, [(-.0085, .0012), (.0018, 0)], 10, 3, (0, 45, 87), 3, 5)]]
# the pro elbow guards' outlines off photos of the real ones: (degrees from the middle, share of the piece's height)
TOP = [(0, .085), (30, .075), (50, .045), (68, .008), (80, 0), (90, .010), (97, .035), (102, .070), (105, .105), (107, .15)]      # two round lobes
ONE = {"end": [(0, 1), (25, .975), (45, .915), (60, .835), (70, .765), (82, .675), (96, .565), (107, .44)],
       "seam": [(0, .59), (25, .60), (45, .645), (60, .835)], "strap": (.255, .515)}
TWO = {"end": [(0, 1), (25, .985), (45, .94), (60, .86), (70, .78), (82, .685), (96, .575), (107, .47)],
       "seam": [(0, .65), (25, .66), (45, .70), (60, .86)], "strap": (.30, .585)}
FOREARM = {"top": [(0, .64), (36, .645), (50, .665), (64, .72), (76, .785), (83, .83), (87, .87)],                       # shares of both pieces together
           "end": [(0, 1), (50, .99), (76, .975), (83, .96), (87, .93)], "strap": (.725, .90)}

ROWS = np.linspace(-.25, 1.1, 55)                                                 # f, past both ends of the game's guard


def _worn(limb, body, side, assets=None):
    """(arm, jersey sleeve): what lies under a guard worn over the sleeve, from the installed game, as radius: rows f = ROWS, columns
    0..354 degrees; 0 = nothing there (also when a part can't be read)."""
    f, a = np.meshgrid(ROWS, limb.A, indexing="ij")
    out = []
    for name in (f"Arm_{side}", "Jersey_Classic" + ("" if "Female" in body else f"_WithGuard_{side}")):      # the men's sleeves have a wider cut for a guard
        out.append(np.zeros(f.shape))
        try:
            P, _, T = gear3d._mesh(f"Player_{body}_{name}", assets)
        except (OSError, ValueError):
            continue
        P, T = np.float64(P), np.asarray(T)
        g = (P @ limb.axis - limb.s0) / limb.len
        near = ((np.linalg.norm(P - limb.middle(g), axis=1) < .13) & (g > ROWS[0] - .1))[T].all(1)          # not the chest
        if near.any():
            out[-1] = np.nan_to_num(_hits(P, T[near], limb.middle(f.ravel()), limb.way(a.ravel()))[1].reshape(f.shape))
    arm, sleeve = out
    near = np.pad(np.pad(sleeve, ((1, 1), (0, 0))), ((0, 0), (1, 1)), mode="wrap")           # the highest of a place and those next to it
    return arm, np.max([near[1 + i:len(near) - 1 + i, 1 + j:61 + j] for i in (-1, 0, 1) for j in (-1, 0, 1)], 0)


def _at(R, f, a):
    """R (rows ROWS, columns every 6 degrees) at places f, a."""
    f, a = np.broadcast_arrays(np.asarray(f, float), np.asarray(a, float) % 360)
    i = np.clip((f - ROWS[0]) / (ROWS[1] - ROWS[0]), 0, len(ROWS) - 1.001)
    i0, j0 = i.astype(int), (a / 6).astype(int) % 60
    u, v, j1 = i - i0, a / 6 - np.floor(a / 6), (j0 + 1) % 60
    return (R[i0, j0] * (1 - u) + R[i0 + 1, j0] * u) * (1 - v) + (R[i0, j1] * (1 - u) + R[i0 + 1, j1] * u) * v


def _taut(R, first, last):
    """Per column (degrees) the tightest line over R from f = first to last that is nowhere hollow."""
    out = R.copy()
    for k in range(R.shape[1]):
        i, j = np.searchsorted(ROWS, first[k]) - 1, min(np.searchsorted(ROWS, last[k]) + 1, len(ROWS))
        hull = []
        for n in range(max(i, 0), j):
            while len(hull) > 1 and (R[hull[-1], k] - R[hull[-2], k]) * (n - hull[-1]) <= (R[n, k] - R[hull[-1], k]) * (hull[-1] - hull[-2]):
                hull.pop()
            hull.append(n)
        out[hull[0]:j, k] = np.interp(np.arange(hull[0], j), hull, R[hull, k])
    return out


def _pro_elbow(limb, worn, side, level, e, two):
    """Worn over the jersey sleeve: a tall shell whose sides end in a slant to a round tip below the elbow. e = f of the elbow joint."""
    s, area = 1 if side == "Left" else -1, AREAS["elbow_guard"]
    before, after, step, *half, prof, turn, rows2, half2, rows3, cols3 = ELBOW[level]
    half = half[two]
    look = TWO if two else ONE
    arm, sleeve = worn
    room = np.maximum(_at(sleeve, .1, limb.A), _at(arm, .1, limb.A) + .012) + .005
    sleeve = np.where(ROWS[:, None] < .1, np.minimum(sleeve, room), sleeve)      # at the armpit it bags out: the lobe goes under
    half_wide = np.max(np.maximum(_at(sleeve, .1, limb.A) + .003, limb.radius(.1, limb.A) + .012) * np.abs(np.sin(np.radians(limb.A))))
    long = 1.15 if two else np.clip(1.68 * 2 * half_wide / limb.len, .90, 1.07)  # top and height, both pieces together: as tall for its width as a real one
    head = -.08 if two else e - .725 * long
    size = long * .71 if two else long                                          # the shell's own height
    curve = lambda table: (lambda a: np.mean([np.interp(np.abs(a) + d, *np.transpose(table)) for d in (-3, 0, 3)], 0))          # no sharp corners
    top, end, seam = ((lambda a, c=curve(t): head + size * c(a)) for t in (TOP, look["end"], look["seam"]))
    wide, wide2 = half[-1], half2[-1]
    over = lambda R: (lambda f, a: _at(R, f, a) - limb.radius(f, a))            # radius -> height above the game's guard
    turnd = (limb.A + 180) % 360 - 180
    base = limb.radius(ROWS[:, None], limb.A[None, :])                          # what the game's guard lies on; it ends at the wrist
    base = np.where((ROWS[:, None] > .9) & (arm > 0), arm, base)
    skin = np.maximum(np.maximum(base, arm), sleeve)
    need = np.maximum(np.maximum(base, arm) + .0085 + .004 * (1 - np.minimum(np.abs(turnd) / wide, 1) ** 3), sleeve + .0025 + .002 * level)                 # few points cut corners
    last = np.where(np.abs(turnd) > wide, top(turnd) + .5 * size, end(turnd)) + .10 * _ease(np.abs(turnd), 60, 90)
    full = need + .021 * (1 - .4 * _ease(ROWS[:, None], last - .12 * size, last))            # the padded cup: keeps the sides nearly straight down to the elbow
    shell = _taut(np.maximum(need, np.minimum(full, _at(need, top(turnd) + .1 * size, turnd))), top(turnd), last)
    shell = np.maximum(_smooth(shell, 2), need - .001)
    high = over(shell)
    pad = _Pad(limb, lambda u: top(u * wide), lambda u: end(u * wide), lambda v: (wide + 0 * v,) * 2,
               lambda u, v, f, a: high(f, a) + .0035 * _ease((f - seam(a)) / size, 0, .03) * _ease((end(a) - f) / size, 0, .06), 0)
    k, u = np.meshgrid(_steps(before, after, step), np.r_[-np.float64(half[:0:-1]), half] / wide, indexing="ij")
    vs = np.minimum((seam(u * wide) - pad.top(u)) / (pad.bottom(u) - pad.top(u)), 1)            # the sewn arch over the elbow
    v = np.where(k <= 1, k * vs, vs + (k - 1) * (1 - vs))
    parts = pad.cloth(area, u, v, (k == 1) & (vs < .99), k[:-1, :-1] >= 1, ("cover", "panel"), (3, 1)) + [pad.tape(area, prof, sink=None), _lining(pad, area, cols3, 1, None, rows3)]
    bare = over(skin)

    def under(cover, reach):                                                    # what a strap lies on: the shell and its tape, beyond it the sleeve
        def at(f, a):
            a = (a + 180) % 360 - 180
            return np.where(np.abs(a) < reach + 12, np.maximum(cover(f, a) + .002 * (np.abs(a) > reach - 9), bare(f, a)), bare(f, a))
        return at
    band = lambda share, tall, cover, reach: _band(limb, area, head + tall * sum(share) / 2, tall * (share[1] - share[0]),
                                                   under(cover, reach), turn, 16, 9.5 * s, 8, floor=.001)
    parts += band(look["strap"], size, high, wide)
    if two:
        first, last = ((lambda a, c=curve(FOREARM[t]): head + long * c(a)) for t in ("top", "end"))
        low = _taut(need, first(turnd), last(turnd)) + .015
        low = np.maximum(low, _at(low, first(turnd), turnd) - .016)                     # straight, though the arm gets thin
        tuck = over(np.minimum(low, shell - .010 * (1 - _ease(ROWS, head + size, head + size + .03))[:, None]))     # its top under the shell's tip
        fore = _Pad(limb, lambda u: first(u * wide2), lambda u: last(u * wide2), lambda v: (wide2 + 0 * v,) * 2, lambda u, v, f, a: tuck(f, a), 0)
        v, u = np.meshgrid(np.linspace(0, 1, rows2), np.r_[-np.float64(half2[:0:-1]), half2] / wide2, indexing="ij")
        parts += fore.cloth(area, u, v, u > 2, u[:-1, :-1] > 2, ("lower", "lower"), (3, 1)) + [fore.tape(area, prof, sink=None), _lining(fore, area, len(half2), 1, None, 3)]
        parts += band(FOREARM["strap"], long, tuck, wide2)
        for m in (1, -1) if level < 2 else ():                                   # the two elastics that hold the pieces together
            f, a = np.meshgrid(np.linspace(e - .14, e + .17, 5 - level), m * np.float64([66, 82]), indexing="ij")
            parts.append(_slab(limb, area["straps"], f, a, 0 * f + .002, .002, .002))
    if not two:                                                                 # one hard piece: all of it goes with the upper arm under the strap
        return _join(_ride(parts, limb.at(head + size * sum(look["strap"]) / 2, 0, .02)))
    out = []
    for p in parts:
        f = (p[0] @ limb.axis - limb.s0) / limb.len
        q = p[0] - limb.middle(f)
        a = np.degrees(np.arctan2(q @ limb.side, q @ limb.front))
        out.append((*p, limb.at(np.clip(f, 0, 1), np.maximum(np.abs(a), 90), 0 * f)))         # bends evenly, like the outer side of the sleeve
    return _join(out)


CLEATS = [f"{cut}Cut_{i:02d}" for cut, n in (("High", 3), ("Low", 2), ("Mid", 3)) for i in range(1, n + 1)]
# how a shoe bends under the foot piece, about the same for all eight: how much it goes with the (foot, toes), the rest with the shin. Rows: f = 0,
# .2 .. 1 down the instep, columns: -50, -17, 17, 50 degrees round it
FLEX = {"Male": [[(.53, 0), (.48, 0), (.50, 0), (.52, 0)], [(.54, 0), (.52, 0), (.51, 0), (.56, 0)], [(.53, .02), (.53, .06), (.52, .10), (.54, .12)],
                 [(.51, .11), (.47, .15), (.46, .18), (.44, .31)], [(.45, .31), (.39, .34), (.35, .42), (.35, .47)], [(.35, .53), (.27, .63), (.21, .68), (.23, .66)]],
        "Female": [[(.40, .28), (.47, .23), (.51, .14), (.53, .04)], [(.45, .19), (.53, .11), (.53, .11), (.55, .05)], [(.49, .25), (.51, .26), (.55, .22), (.55, .22)],
                   [(.49, .40), (.45, .48), (.46, .50), (.50, .46)], [(.47, .52), (.38, .62), (.35, .65), (.42, .58)], [(.40, .60), (.28, .72), (.22, .78), (.29, .71)]]}


def _shoes(foot, sex, s, assets=None):
    """How high the highest of the game's shoes stands over the foot flap's surface at (foot.F, foot.A), 0 where none does (or none can be read)."""
    top = np.zeros((len(foot.F), len(foot.A)))
    mix = np.float64([(i, j, 4 - i - j) for i in range(5) for j in range(5 - i)]) / 4
    for name in CLEATS:
        try:
            P, _, T = gear3d._mesh(f"Player_{sex}_Cleats_{name}", assets)
        except (OSError, ValueError):
            continue
        P = np.float64(P)
        f = (P @ foot.axis - foot.s0) / foot.len
        t = np.asarray(T)[((P[:, 0] * s > 0) & (f > -.15) & (f < 1.15))[T].all(1)]
        q = np.einsum("km,nmx->nkx", mix, P[t]).reshape(-1, 3)
        f = (q @ foot.axis - foot.s0) / foot.len
        q = q - foot.middle(f)
        a, r = np.degrees(np.arctan2(q @ foot.side, q @ foot.front)), np.linalg.norm(q, axis=1)
        k = (f > -.012) & (f < 1.012) & (np.abs(a) < 80)
        np.maximum.at(top, (np.rint(f[k] * (len(foot.F) - 1)).astype(int).clip(0, len(foot.F) - 1), np.rint(a[k] / 6).astype(int) % 60), (r - foot.radius(f, a))[k])
    near = np.pad(np.pad(top, ((1, 1), (0, 0)), mode="edge"), ((0, 0), (1, 1)), mode="wrap")
    return np.max([near[1 + i:len(near) - 1 + i, 1 + j:61 + j] for i in (-1, 0, 1) for j in (-1, 0, 1)], 0)


def _flexed(foot, sex, p):
    """(calf, foot, toe) of points that bend like the shoe under them."""
    f = np.clip((p @ foot.axis - foot.s0) / foot.len, 0, 1)
    q = p - foot.middle(f)
    a, w = np.degrees(np.arctan2(q @ foot.side, q @ foot.front)), np.float64(FLEX[sex])
    i, j = f * 5, np.interp(a, [-50, -17, 17, 50], [0, 1, 2, 3])
    i0, j0 = np.minimum(i.astype(int), 4), np.minimum(j.astype(int), 2)
    u, v = (i - i0)[:, None], (j - j0)[:, None]
    w = (w[i0, j0] * (1 - u) + w[i0 + 1, j0] * u) * (1 - v) + (w[i0, j0 + 1] * (1 - u) + w[i0 + 1, j0 + 1] * u) * v
    return np.c_[1 - w.sum(1), w]


def _pro_leg(limb, foot, side, level, sex="Male", assets=None):
    """The shin shell is highest on the outer side below the knee and goes down over the outer ankle bone; the foot piece lies over the
    highest of the game's shoes and bends as the shoe does."""
    s, area = 1 if side == "Left" else -1, AREAS["ankle_guard"]
    before, after, step, cols, prof, skip, turn, rows2, cols2 = SIZES[level]
    hump = lambda u, m, w: np.exp(-((u - m) / w) ** 2)

    def bottom(u):
        front = .725 + .04 * np.clip(-u, 0, 1) - .09 * np.clip(-u, 0, 1) ** 4
        return front + (.975 - front) * np.clip(1 - np.abs((u - .68) / .46) ** 2.6, 0, 1) ** .7
    pad = _Pad(limb, lambda u: .135 - .125 * hump(u, .72, .42) - .035 * hump(u, -.75, .3), bottom, lambda v: (92 - 6 * v, 108 + 6 * v),
               lambda u, v, f, a: .0075 + .0085 * (1 - np.abs(u) ** 3), .06)
    k, j = np.meshgrid(_steps(before - 1, after + 2, step), _steps(cols - 6 + level, 5 - level, step), indexing="ij")
    vs = .36
    v = np.where(k <= 1, k * vs, vs + (k - 1) * (1 - vs))
    us = .56 + .38 * _ease(v, .34, 1)                                           # the seam goes round the shin, then down the outer side
    u = np.where(j <= 1, -1 + j * (1 + us), us + (j - 1) * (1 - us))
    seam = ((k == 1) & (j <= 1)) | ((j == 1) & (k >= 1))
    shin = pad.cloth(area, u, v, seam, (k[:-1, :-1] >= 1) & (j[:-1, :-1] < 1), ("cover", "panel"), (3, 4), .004) + [pad.tape(area, prof, skip)]
    shin.append(_lining(pad, area, cols, .10)) if level < 2 else None
    for f in (.275, .60):
        shin += _band(limb, area, f, .135, pad.over, turn, 15, -5 * s, 7, lift=.005)
    shoes = _shoes(foot, sex, s, assets)
    flap = _Pad(foot, lambda u: .02 + .17 * u ** 2, lambda u: .99 - .16 * u ** 2, lambda v: (50 + 14 * _ease(v, 0, .7),) * 2,
                lambda u, v, f, a: np.maximum(.0065 + .0065 * (1 - np.abs(u) ** 3), foot.radius(f, a, shoes) + .004 + .0015 * level), .12)
    v, u = np.meshgrid(np.linspace(0, 1, rows2), np.linspace(-1, 1, cols2), indexing="ij")
    toes = flap.cloth(area, u, v, u > 2, u[:-1, :-1] > 2, ("foot", "foot"), (3, 4)) + [flap.tape(area, prof, skip)]
    toes += _band(foot, area, .52, .27, flap.over, turn, 7, -4 * s, reach=66, lift=.002)
    a, v = np.meshgrid([-20, 0, 20], np.linspace(0, 1, 4 - level), indexing="xy")             # the wide elastic between shin and foot piece
    low = np.full(a.shape, .002)
    Q, K = _sheet(limb.at(np.full(a.shape, .66), a, low) * (1 - v)[..., None] + foot.at(np.full(a.shape, .15), a, low) * v[..., None])
    link = _part(Q, K, limb.way(a).reshape(-1, 3), area["straps"], np.stack([a / 40 + .5, v], -1).reshape(-1, 2))
    knee, own = np.r_[limb.at(.4, 0, .01), [np.nan] * 3], lambda p: np.c_[p, _flexed(foot, sex, p)]
    return _join([(*p, np.broadcast_to(knee, (len(p[0]), 6))) for p in shin] + [(*p, own(p[0])) for p in toes] +
                 [(*link, np.where(v.reshape(-1, 1) < .5, knee, own(link[0])))])


def shapes(piece, P, T, side, body, style="shell", assets=None):
    """The style's sizes for the game's detail levels, biggest first."""
    P, T = np.float64(P), np.asarray(T)
    e = .68 if "Female" in body else .62                                        # where the bones of the game's guards bend
    if style != "shell":
        s = 1 if side == "Left" else -1
        if piece == "ankle_guard":
            shin, foot = _leg_limbs(P, T, s)
            return [_pro_leg(shin, foot, side, k, "Female" if "Female" in body else "Male", assets) for k in range(3)]
        limb = _Limb(P, T, (.86 * s, -.51, 0), (0, 0, -1), s)
        worn = _worn(limb, body.rpartition("Player_")[2].partition("_ElbowGuard")[0], side, assets)      # restyle gives the file's path
        return [_pro_elbow(limb, worn, side, k, min(e, .645), style == "srz2") for k in range(3)]
    make = {"elbow_guard": _elbow, "ankle_guard": _leg}[piece]
    return [make(P, T, side, True, e), make(P, T, side, False, e)]


def build(piece, style, body, side, assets=None):
    if style not in STYLES.get(piece, ()):
        raise ValueError(f"no style {style!r}")
    pos, _, tri = gear3d._mesh(f"Player_{body}_{FILES[piece]}_{side}", assets)
    return shapes(piece, pos, tri, side, body, style, assets)
