"""A jersey with its top two buttons open (knowledge-base/formats/clothes.md): the game's own cloth, cut along the flap's edge and pulled
apart, with the chest or undershirt behind it. Used by clothes.py; its frame (metres, Y up, the player's left is +x).

The buttons are painted on the jersey, so the flap gets plain cloth and buttonholes over them, and the edge underneath gets
raised buttons with the painted ones' colour.
"""
import functools

from . import partmesh as PM
from .clothes import _ease

import numpy as np

STYLES = (0, 1, 2, 3, 4, 5, 8, 10, 14, 15, 16, 17, 20, 21, 23, 24, 25)       # JerseyStyle with buttons; the others are pullovers
# where the pictures have the flap's edge (x), the first button (x, y) and the second; measured on every body and cut
PAINTED = {
    "Female_Athletic_Classic": (-.0314, -.0008, 1.4907, -.0015, 1.4560), "Female_Athletic_Sleeveless": (-.0231, -.0013, 1.4834, -.0020, 1.4463),
    "Female_Petite_Classic": (-.0222, -.0003, 1.4902, -.0013, 1.4486), "Female_Petite_Sleeveless": (-.0231, -.0008, 1.4852, -.0010, 1.4494),
    "Female_Beefy_Classic": (-.0268, -.0013, 1.4962, -.0003, 1.4662), "Female_Beefy_Sleeveless": (-.0212, -.0033, 1.4888, -.0045, 1.4592),
    "Male_Skinny_Classic": (-.0332, .0016, 1.4962, -.0010, 1.4533), "Male_Skinny_Sleeveless": (-.0314, -.0005, 1.4878, -.0020, 1.4452),
    "Male_Average_Classic": (-.0258, -.0012, 1.4974, .0002, 1.4612), "Male_Average_Sleeveless": (-.0286, -.0073, 1.4952, -.0073, 1.4653),
    "Male_Beefy_Classic": (-.0258, .0020, 1.4943, -.0010, 1.4546), "Male_Beefy_Sleeveless": (-.0212, .0035, 1.4819, .0015, 1.4430),
    "Male_Ripped_Classic": (-.0222, .0016, 1.4998, .0001, 1.4616), "Male_Ripped_Sleeveless": (-.0194, -.0008, 1.5008, -.0013, 1.4643)}
OPEN = (.030, .050)                      # how far the collar's ends move aside: the lower half's, the flap's
WIDE = .029                              # the lower half's strip with the buttons
WAVE = .0055                             # half the plain cloth between two buttons
STEP, X0, Y0, NX, NY = .002, -.16, 1.30, 161, 141        # the grid of Front
NECK_Z = -.005                           # the neck's middle


def _gap(h):
    """How far the two edges have moved at height h (0 = still buttoned, 1 = the collar)."""
    return OPEN[0] * (.62 * h ** .9 + .38 * h ** 2), OPEN[1] * (.45 * h + .55 * h ** 2.4)


def _lines(name):
    """(x of the cut, y where it starts, first button, second button)"""
    x, *b = PAINTED[name]
    return x - .0045, min(b[3], 1.460) - .030, tuple(b[:2]), tuple(b[2:])


class Front:
    """A jersey seen from the front, on a grid: how far out it reaches (z) and its place in the picture (uv) at (x, y)."""

    def __init__(self, l):
        c = l.P[l.T]
        T = l.T[(c[:, :, 2].mean(1) > -.01) & (c[:, :, 1].max(1) > Y0) & (np.abs(c[:, :, 0]).min(1) < .17)]
        Z, UV = np.full((NY, NX), -9.0), np.full((NY, NX, 2), np.nan)
        for q in T:
            a = (l.P[q, :2] - (X0, Y0)) / STEP
            lo = np.maximum(np.ceil(a.min(0) - 1e-6), 0).astype(int)
            hi = np.minimum(np.floor(a.max(0) + 1e-6), (NX - 1, NY - 1)).astype(int)
            d1, d2 = a[1] - a[0], a[2] - a[0]
            det = d1[0] * d2[1] - d2[0] * d1[1]
            if (hi < lo).any() or abs(det) < 1e-9:
                continue
            x, y = np.meshgrid(np.arange(lo[0], hi[0] + 1) - a[0, 0], np.arange(lo[1], hi[1] + 1) - a[0, 1])
            v, w = (x * d2[1] - d2[0] * y) / det, (d1[0] * y - x * d1[1]) / det
            k = np.stack([1 - v - w, v, w], -1)
            z, at = k @ l.P[q, 2], np.s_[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1]
            m = (k > -1e-6).all(-1) & (z > Z[at])
            Z[at][m], UV[at][m] = z[m], (k @ l.UV[q])[m]
        there = Z > -1
        jump = np.abs(np.diff(UV, axis=0)).max(-1)           # where another piece of the picture starts: the collar's rim
        jump[:round((1.47 - Y0) / STEP)] = 0
        jump = np.nan_to_num(jump, nan=1) > .012
        self._uv, self._seam = UV, np.where(jump.any(0), jump.argmax(0), NY - 1) * STEP + Y0
        top = np.array([np.flatnonzero(c).max() if c.any() else 0 for c in there.T]) - 1
        for j in range(NX):                                  # above the collar and in gaps: as the column's nearest cloth
            k = np.flatnonzero(there[:, j])
            if len(k):
                k = k[k <= max(top[j] - 1, k[0])]
                Z[:, j] = np.interp(np.arange(NY), k, Z[k, j])
        full = np.flatnonzero(there.any(0))                  # beside an armhole there is no cloth: as next to it
        near = full[np.abs(np.arange(NX)[:, None] - full).argmin(1)]
        Z, self._seam = Z[:, near], self._seam[near]
        self._top = np.convolve(np.pad(top[near] * STEP + Y0, 4, "edge"), np.ones(9) / 9, "valid")
        self._z = Z.copy()
        for _ in range(14):                                  # smooth, so that cloth pulled along it shows no old corners
            Z = np.pad(Z, 1, "edge")
            Z = (Z[:-2, 1:-1] + Z[2:, 1:-1] + Z[1:-1, :-2] + Z[1:-1, 2:] + 4 * Z[1:-1, 1:-1]) / 8
        self._smooth = Z

    @staticmethod
    def _at(grid, x, y):
        i, j = np.clip((np.asarray(y, float) - Y0) / STEP, 0, NY - 1.001), np.clip((np.asarray(x, float) - X0) / STEP, 0, NX - 1.001)
        a, b = i.astype(int), j.astype(int)
        u, v = i - a, j - b
        if grid.ndim == 3:
            u, v = u[..., None], v[..., None]
        return (grid[a, b] * (1 - v) + grid[a, b + 1] * v) * (1 - u) + (grid[a + 1, b] * (1 - v) + grid[a + 1, b + 1] * v) * u

    def cloth(self, x, y, off=0.0):
        """Points on the cloth, `off` metres in front of it."""
        return np.stack([x, y, self._at(self._z, x, y) + off], -1).reshape(-1, 3)

    def z(self, x, y):
        return self._at(self._smooth, x, y)

    def normal(self, x, y, e=.003):
        return PM.unit(np.stack([(self.z(x - e, y) - self.z(x + e, y)) / (2 * e), (self.z(x, y - e) - self.z(x, y + e)) / (2 * e),
                                 np.ones(np.shape(x))], -1).reshape(-1, 3))

    def uv(self, x, y):
        near = self._uv[tuple(np.clip(np.round((np.asarray(v, float) - o) / STEP), 0, n - 1).astype(int) for v, o, n in ((y, Y0, NY), (x, X0, NX)))]
        out = self._at(self._uv, x, y)
        return np.where(np.abs(out - near).max(-1, keepdims=True) < .012, out, near).reshape(-1, 2)     # never between two pieces

    def _columns(self, row, x):
        return np.interp(x, X0 + STEP * np.arange(NX), row)

    def top(self, x):
        return self._columns(self._top, x)

    def seam(self, x):
        return self._columns(self._seam, x)


def _angle(P):
    return np.arctan2(P[:, 0], P[:, 2] - NECK_Z)


def rim(l):
    """The collar's upper edge as a smooth ring: angle round the neck -> place."""
    P = l.P[np.unique(l.T)]
    P = P[(P[:, 1] > 1.47) & (np.hypot(P[:, 0], P[:, 2] - NECK_Z) < .10)]
    k = np.round(_angle(P) / .12).astype(int)
    top = np.array([P[k == v][P[k == v, 1].argmax()] for v in np.unique(k)])
    f = lambda a: np.stack([np.ones_like(a), np.cos(a), np.sin(a), np.cos(2 * a), np.sin(2 * a)], -1)
    m = np.linalg.lstsq(f(_angle(top)), top, rcond=None)[0]
    return lambda a: f(a) @ m


def _split(l, T, pick):
    """The picked triangles of T in four, and their neighbours to fit. Points in one place count as one, so nothing tears."""
    same = np.unique(np.round(l.P, 6), axis=0, return_inverse=True)[1].ravel()
    E = np.stack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]], 1)
    K = np.sort(same[E], 2)
    key = K[..., 0].astype(np.int64) * (same.max() + 1) + K[..., 1]
    cut = np.isin(key, key[pick])
    (a, b), back = (lambda k, i: (k.T, i))(*np.unique(np.sort(E[cut], 1), axis=0, return_inverse=True))
    n, mix = len(l.P), lambda v: (v[a] + v[b]) / 2
    l.P, l.UV, l.W = (np.r_[v, mix(v)] for v in (l.P, l.UV, l.W))
    l.N, l.TAN = np.r_[l.N, PM.unit(mix(l.N))], np.r_[l.TAN, np.c_[PM.unit(mix(l.TAN[:, :3])), l.TAN[a, 3]]]
    l.rest = {j: np.r_[v, mix(v)] for j, v in l.rest.items()}
    M, out = np.full(cut.shape, -1), []
    M[cut] = n + back.ravel()
    for t, m in zip(T, M):
        c = int((m >= 0).sum())
        r = {0: 0, 1: int(np.argmax(m >= 0)), 2: (int(np.argmin(m >= 0)) + 1) % 3, 3: 0}[c]
        (p, q, o), (x, y, z) = np.roll(t, -r), np.roll(m, -r)
        out += [[(p, q, o)], [(p, x, o), (x, q, o)], [(x, q, y), (p, x, y), (p, y, o)], [(p, x, z), (x, q, y), (z, y, o), (x, y, z)]][c]
    return np.array(out)


def _grid(rows, cols):
    k = np.arange(rows * cols).reshape(rows, cols)
    i, j, p, q = k[:-1, :-1].ravel(), k[:-1, 1:].ravel(), k[1:, 1:].ravel(), k[1:, :-1].ravel()
    return np.r_[np.c_[i, j, p], np.c_[i, p, q]]


def _cut(l, T, height):
    l.T = T
    l.clip(height)
    return l.T


def _wave(y):
    """Plain cloth from between the two buttons, there and back again."""
    return np.abs((y - WAVE) % (4 * WAVE) - 2 * WAVE) - WAVE


def _button(l, F, at, painted, rank):
    """A raised button on the cloth at `at` with the colour of the painted one."""
    rings = np.array((0, .42, .55, .80, .94, 1) if rank == 0 else (0, .6, .92, 1))[:, None]
    high = np.where(rings < 1, .0030 - .0007 * (rings < .5) - .0022 * np.maximum(0, (rings - .8) / .2) ** 2, .0002)
    a = np.linspace(0, 2 * np.pi, (18, 12, 7)[rank] + 1)[None]
    x, y = .0082 * rings * np.cos(a), .0082 * rings * np.sin(a)
    P, T = F.cloth(at[0] + x, at[1] + y, high), _grid(*(rings * a).shape)
    if np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])[:, 2].sum() < 0:
        T = T[:, ::-1]
    return T + l.add(P, PM.soft(P, T), F.uv(painted[0] + x * .45, painted[1] + y * .45), T)


def areas(box):
    """What the free square of a jersey's picture is used for."""
    u0, u1, v0, v1 = box
    d, e = u1 - u0, v1 - v0
    return {"chest": (u0, u0 + .22 * d, v0, v0 + .60 * e), "hole": (u0, u0 + .22 * d, v0 + .70 * e, v1), "necklace": (u0 + .30 * d, u1, v0, v1)}


def _chest(F, name, x, y):
    """How far out the chest reaches, a little behind the jersey; at the top it meets the neck of the head's shape."""
    out, bend = (.0275, 5.0) if name.startswith("Female") else (.0420, 3.4)
    neck = out - bend * x ** 2 - .42 * (y - 1.490) + .001
    k = _ease(y, 1.452, 1.492)
    z = np.minimum(F.z(x, np.minimum(y, F.top(x) - .012)) - .0095, neck + .004) * (1 - k) + neck * k
    z = z - .0022 * np.exp(-(x / .010) ** 2) * (1 - _ease(y, 1.470, 1.488))                          # between the chest muscles
    return z - .0022 * np.exp(-(x / .013) ** 2 - ((y - 1.484) / .008) ** 2) + \
        .0028 * np.exp(-((y - 1.4815 - .22 * np.abs(x)) / .0055) ** 2) * _ease(np.abs(x), .010, .022)     # pit of the throat, collarbones


def _crew(x):
    return 1.4975 + 2.6 * x ** 2         # an undershirt ends here


def shades(shirt, size=(256, 192)):
    """The painted shadows on the chest or undershirt: see-through black, rows from the bottom up, for every body."""
    from PIL import Image
    t, u = np.meshgrid((np.linspace(0, 1, size[1]) - .05) / .9, np.linspace(-.6, 1.6, size[0]), indexing="ij")
    left, right = _gap(np.clip(t * 1.1 - .1, 0, 1))
    wide = np.maximum(left + right, .004)
    down = (1 - t) * .095                                    # metres below the undershirt's edge
    a = .42 * np.exp(-np.maximum(np.minimum(u, 1 - u) * wide, 0) / .005)
    if shirt:
        for more in (.38 * np.exp(-((down - .0125) / .0011) ** 2), .10 * (down < .0125), .35 * np.exp(-np.maximum(down, 0) / .001)):
            a = np.maximum(a, more)
    else:
        middle = .16 * np.exp(-((u * wide - left - .032) / .0035) ** 2) * _ease(t, .15, .35) * (1 - _ease(t, .62, .80))
        a = (1 - _ease(t, .68, .92)) * np.maximum(a, middle)
    out = np.zeros((*a.shape, 4), "u1")
    out[..., 3] = (a * 255).round()
    return Image.fromarray(out)


def unbutton(part, name, box):
    """Open the top two buttons. name: a key of PAINTED; box: the free square of the jersey's picture.
    -> how the chest lies: ((x, y) -> z, x of the cut, y of the lowest point of the opening)"""
    at, (xc, low, b1, b2), chest = areas(box), _lines(name), None
    spot = lambda n: np.repeat([[(at["hole"][0] + at["hole"][1]) / 2, (at["hole"][2] + at["hole"][3]) / 2]], n, 0)
    for rank, l in enumerate(part.levels):
        F, ring = Front(l), rim(l)
        if chest is None:
            chest = functools.partial(_chest, F, name)
        for r in ((.105, .080), (.085,), (), ())[rank]:      # finer cloth where it moves
            c = l.P[l.T].mean(1)
            l.T = _split(l, l.T, (c[:, 2] > -.005) & (c[:, 1] > low - .05) & (np.abs(c[:, 0] - xc) < r))
        c, stock = l.P[l.T], len(l.P)
        m = (c[:, :, 2].mean(1) > -.005) & (c[:, :, 1].max(1) > low)
        rest, front = l.T[~m], l.T[m]
        under, above = _cut(l, front, lambda P: low - P[:, 1]), _cut(l, front, lambda P: P[:, 1] - low)
        A, B = _cut(l, above, lambda P: xc - P[:, 0]), _cut(l, above, lambda P: P[:, 0] - xc)
        both = np.intersect1d(A, B)                          # points on the cut: one for each half
        if len(both):
            first = l.add(l.P[both], l.N[both], l.UV[both], np.zeros((0, 3), int), weights=l.W[both])
            k = np.isin(B, both)
            B[k] = first + np.searchsorted(both, B[k])
        plain = []
        if rank < 3:                                         # far away the painted buttons stay
            mid, kink = (b1[1] + b2[1]) / 2, b2[1] - .006
            shift = WIDE + min(b1[0], b2[0]) - .0135 - xc    # from the strip on the lower half to the same strip on the flap
            end = min(F.seam(np.linspace(xc - WIDE, xc + shift, 30)).min() - .003, b1[1] + .0128)
            wide = lambda y: WIDE * np.clip((y - low) / (kink - low), 0, 1)
            beside = lambda P: xc - wide(P[:, 1]) - P[:, 0]
            # the lower half: its edge makes room for the strip with the buttons
            face = PM.unit(np.cross(l.P[A[:, 1]] - l.P[A[:, 0]], l.P[A[:, 2]] - l.P[A[:, 0]]))[:, 2] > .35
            out = np.r_[_cut(l, A[face], lambda P: P[:, 1] - kink), _cut(l, A[face], lambda P: kink - P[:, 1])]
            A = np.r_[A[~face], _cut(l, out, beside), _cut(l, _cut(l, out, lambda P: -beside(P)), lambda P: P[:, 1] - end)]
            l.T = np.r_[rest, under, A, B]
            rows, cols = (24, 9, 5)[rank], (8, 5, 3)[rank]
            y = np.unique(np.r_[np.linspace(low, end, rows), kink])
            x, y = (xc - wide(y)[:, None] * (1 - np.linspace(0, 1, cols))), np.repeat(y[:, None], cols, 1)
            P, T = F.cloth(x, y), _grid(*x.shape)
            A = np.r_[A, T + l.add(P, PM.soft(P, T), F.uv(x + shift, mid + (_wave(y - mid) if rank == 0 else (y - mid) * .12)), T)]
            for b in (b1, b2):
                A = np.r_[A, _button(l, F, (b[0] - shift, b[1]), b, rank)]
                # the flap: plain cloth over the painted button, and a buttonhole
                x, y = np.meshgrid(b[0] + np.linspace(-.0118, .0118, 5), b[1] + np.array([-.0130, -WAVE, 0, WAVE, .0130]))
                T = _grid(5, 5)
                plain.append(l.add(F.cloth(x, y, .0004), F.normal(x, y), F.uv(x, mid + _wave(y - b[1])), T) + np.arange(25))
                x, y = np.array([[-.0010, .0010]] * 2) + b[0], np.array([[-.0052] * 2, [.0052] * 2]) + b[1]
                hole = l.add(F.cloth(x, y, .0015), F.normal(x, y), spot(4), _grid(2, 2))
                B = np.r_[B, T + plain[-1][0], _grid(2, 2) + hole]
        l.T = np.r_[rest, under, A, B]
        A, B = _pull(l, F, ring, A, -1, xc, low, stock), _pull(l, F, ring, B, 1, xc, low, stock, plain)
        rows, cols = (20, 11, 6, 4)[rank], (17, 9, 5, 4)[rank]
        t = np.linspace(0, 1, rows)[:, None] * np.ones(cols)
        x = xc + .004 + (.022 + .055 * t) * np.linspace(-1, 1, cols)
        y = low - .016 + (_crew(x) - low + .016) * t
        left, right = _gap(np.clip((y - low) / .10, 0, 1))
        u = np.clip((x - xc + left) / np.maximum(left + right, .004), -.55, 1.55)
        P, T, a = np.stack([x, y, _chest(F, name, x, y)], -1).reshape(-1, 3), _grid(rows, cols), at["chest"]
        uv = np.stack([a[0] + (a[1] - a[0]) * (u + .6) / 2.2, a[2] + (a[3] - a[2]) * (.05 + .9 * t)], -1).reshape(-1, 2)
        l.T = np.r_[rest, under, A, B, T + l.add(P, PM.soft(P, T), uv, T)]
    return chest, xc, low


def _pull(l, F, ring, T, side, xc, low, stock, plain=()):
    """Move one half to its place on the open jersey; returns its triangles with the inside of the cloth and its cut edge.
    side: -1 the lower half, 1 the flap; stock: the points from here on are new; plain: the patches over painted buttons."""
    ids = np.unique(T)
    P, N = l.P[ids], l.N[ids]
    s = (P[:, 0] - xc) * side                                # metres of cloth from the edge
    h = np.clip((P[:, 1] - low) / (F.top(P[:, 0]) - low), 0, 1.1)
    a, r = _angle(P), np.hypot(P[:, 0], P[:, 2] - NECK_Z)
    go = _gap(np.minimum(h, 1))[side > 0] * ((P[:, 2] > NECK_Z) | (r > .05))      # not what closes the neck hole, unseen
    # on the chest: aside, along the cloth
    x = P[:, 0] + side * go * (1 - _ease(s, .012, .150))
    y = P[:, 1] + (F.top(x) - F.top(P[:, 0])) * _ease(h, .35, 1)
    z = P[:, 2] + np.clip(F.z(x, np.minimum(y, F.top(x) - .004)) - F.z(P[:, 0], np.minimum(P[:, 1], F.top(P[:, 0]) - .004)), -.04, .04)     # not over the shoulder's edge
    # the collar: round the neck
    past = np.maximum((a - np.arctan2(xc, float(F.z(xc, F.top(xc) - .006)) - NECK_Z)) * side, 0)
    round_ = ring(a + side * go / .078 * (1 - _ease(past, .1, 1.75))) - ring(a)
    inner = (P[:, 0] * N[:, 0] + (P[:, 2] - NECK_Z) * N[:, 2] < 0) & (ids < stock) & (r < .085)
    k = (np.where(inner, _ease(h, .25, .55), _ease(h, .50, .92)) * (r < .13))[:, None]
    # loose cloth: the edge stands off the chest, more towards the collar, and soft folds run from the last closed button
    lift = (.0070 if side > 0 else .0040) * _ease(h, .15, .9) * (1 - _ease(s, 0, .042))
    if side > 0:
        lift = lift + .0022 * (1 - _ease(s, .03, .06)) * _ease(h, 0, .08)
    d = np.hypot(x - xc, P[:, 1] - low)
    fold = np.sin(np.arctan2(np.abs(x - xc), P[:, 1] - low + 1e-6) * 8 + (.4 if side > 0 else 2.0))
    lift = lift + .0019 * fold * _ease(d, .012, .045) * (1 - _ease(d, .075, .13)) * _ease(h, 0, .25) * (1 - _ease(h, .45, .8)) * _ease(s, .012, .035)
    l.P[ids] = P + (np.c_[x, y, z] - P) * (1 - k) + round_ * k + F.normal(x, y) * lift[:, None]
    k = ((1 - _ease(np.abs(x - xc), .10, .135)) * _ease(h, 0, .12))[:, None]
    l.N[ids] = PM.unit(N * (1 - k) + PM.soft(l.P, T)[ids] * k)
    if len(plain):                                           # shaded as the cloth round them
        o = np.setdiff1d(ids, np.concatenate(plain))
        o = o[l.N[o, 2] > .2]
        for q in plain:
            w = 1 / (((l.P[q][:, None] - l.P[o][None]) ** 2).sum(2) + 4e-6) ** 2
            l.N[q], l.TAN[q] = PM.unit(w @ l.N[o]), l.TAN[o[w.argmax(1)]]
    seen = T[(s[np.searchsorted(ids, T)].min(1) < .030) & (l.N[T].mean(1)[:, 2] > 0)]
    use, back = np.unique(seen, return_inverse=True)
    back, i = back.reshape(-1, 3), np.searchsorted(ids, use)
    inside = l.P[use] - l.N[use] * (.0024 * (1 - _ease(h[i], .90, .99))[:, None] + .0001)
    none = np.zeros((0, 3), int)
    b = l.add(inside, -l.N[use], l.UV[use], none, weights=l.W[use])
    E = np.r_[back[:, [0, 1]], back[:, [1, 2]], back[:, [2, 0]]]
    p, q = E[(np.abs(s[i][E]) < 1e-5).all(1)].T
    out = np.repeat(PM.unit(np.float64([[-side, 0, .4]])), len(use), 0)
    e, f = (l.add(v, out, l.UV[use], none, weights=l.W[use]) for v in (l.P[use], inside))
    return np.r_[T, back[:, ::-1] + b, np.c_[q + e, p + e, p + f], np.c_[q + e, p + f, q + f]]
