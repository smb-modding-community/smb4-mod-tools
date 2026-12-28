"""New shapes for player gear, written into a copy of the game's own part (catcher's mask here, batters' guards: guardshape.py).

A part file (Heads/export/*_CatchersMask.DAE) holds 3 or 4 detail levels, each with a fixed number of points and triangles.
write() puts a new shape inside those numbers and folds the unused ones into one point, so the file keeps its size and
structure. Frame here = gear3d's: metres, Y up, the player looks at +z, their left is +x. UVs are the game's (v down).

    shapes = [hockey(fit, k) for k in range(4)]      # (pos, normal, uv, tri) per detail level
    new = write(blob, shapes)
"""
import functools
import struct

from . import gear3d  # noqa: F401  (adds the user site-packages: numpy)
from . import guardshape  # noqa: E402
from .cluster import lists, namespace

import numpy as np  # noqa: E402


def _levels(b):
    """[(point count, index count, index offset, [6 stream offsets])] biggest first. Streams: position 3f, normal, uv,
    tangent 4e each, weights 4f, bones 4B."""
    _, cls, _, s = namespace(b)
    names, L = [s(c[2]) for c in cls], lists(b)[0]
    get = lambda w: next(x for x in L if names[x["cid"] - 1] == w)
    db, cpu, sg, ib = get("PDataBlock"), get("CPUDataBlock"), get("PMeshSegment"), get("CPUDataMeshDatablock")
    out, k = [], 0
    for i in range(sg["count"]):
        o = sg["objects"] + 49 * i
        n = b[o + 17]
        if n != 6:
            raise ValueError("not a part with six point streams")
        icount, ioff = struct.unpack_from("<I", b, o + 30)[0], struct.unpack_from("<I", b, o + 41)[0]
        at = [struct.unpack_from("<I", b, db["objects"] + 27 * (k + j) + 19)[0] + cpu["arrays"] for j in range(n)]
        out.append((struct.unpack_from("<I", b, db["objects"] + 27 * k + 4)[0], icount, ib["arrays"] + ioff, at))
        k += n
    return sorted(out, reverse=True)


def _follow(old, weights, bones, new, near=6):
    """(weights, bones) for new points: a blend of what the nearest old points follow, the four strongest bones."""
    mix = np.zeros((len(old), 256), np.float32)
    np.add.at(mix, (np.arange(len(old))[:, None], bones), weights)
    d = np.linalg.norm(old[None] - new[:, None], axis=2)
    k = np.argpartition(d, near, 1)[:, :near]
    w = 1 / (np.take_along_axis(d, k, 1) + .002) ** 2
    m = (mix[k] * w[..., None]).sum(1)
    top = np.argsort(-m, 1, kind="stable")[:, :4]
    w = np.take_along_axis(m, top, 1)
    return w / w.sum(1, keepdims=True), np.where(w > 0, top, 0)


def _joints(blob):
    """Per detail level the numbers its points use for the leg's own bones: [[calf, foot, toe]]."""
    from .partmesh import Part
    name = lambda x: x.decode("latin1") if isinstance(x, bytes) else x
    return [[[name(x)[1:] for x in l.bones].index(n) for n in ("Calf", "Foot", "Toe")] for l in Part(blob).levels]


def write(blob, shapes):
    """ride (after the triangles, optional): per point the place of the old part it moves with; six numbers = also how much it goes
    with the calf, the foot and the toes instead (nan: with the place)."""
    b = bytearray(blob)
    levels = _levels(blob)
    if len(levels) != len(shapes):
        raise ValueError(f"{len(levels)} detail levels, {len(shapes)} shapes")
    for k, ((n, icount, ioff, at), (P, N, UV, T, *ride)) in enumerate(zip(levels, shapes)):
        if len(P) > n or T.size > icount:
            raise ValueError(f"shape too big: {len(P)} points / {len(T)} triangles, room for {n} / {icount // 3}")
        game = lambda v: np.c_[v[:, 0], -v[:, 2], v[:, 1]]
        up = np.where(np.abs(N[:, 1:2]) > 0.9, np.float32([[1, 0, 0]]), np.float32([[0, 1, 0]]))
        tan = np.cross(up, N)                                 # our parts of the pictures have no relief: any tangent will do
        tan /= np.linalg.norm(tan, axis=1, keepdims=True)
        pad = lambda a: np.concatenate([a, np.repeat(a[:1], n - len(a), 0)])
        zero, one = np.zeros((len(P), 1)), np.ones((len(P), 1))
        for o, a, t in ((at[0], game(P), "<f4"), (at[1], np.c_[game(N), zero], "<f2"),
                        (at[2], np.c_[UV, zero, zero], "<f2"), (at[3], np.c_[game(tan), one], "<f2")):
            raw = pad(a).astype(t).tobytes()
            b[o:o + len(raw)] = raw
        bones = np.frombuffer(blob, "u1", 4 * n, at[5]).reshape(-1, 4)
        if bones.any():                                       # a part that bends (the mask hangs on one bone)
            old, weights = (np.frombuffer(blob, "<f4", c * n, at[j]).reshape(-1, c) for j, c in ((0, 3), (4, 4)))
            place = ride[0] if ride else P
            w, go = _follow(old, weights, bones, game(place[:, :3]))
            if place.shape[1] == 6:
                own = ~np.isnan(place[:, 3])
                w[own], go[own] = np.c_[place[own, 3:], np.zeros(own.sum())], [*_joints(blob)[k], 0]
            for o, a, t in zip(at[4:], (w, go), ("<f4", "u1")):
                raw = pad(a).astype(t).tobytes()
                b[o:o + len(raw)] = raw
        idx = np.concatenate([T.ravel(), np.zeros(icount - T.size, T.dtype)]).astype("<u2").tobytes()
        b[ioff:ioff + len(idx)] = idx
    return bytes(b)


# ---------- the hockey-style catcher's mask ----------
# UV areas of the game's mask pictures (0..1, v down): cap colour (right / left half), pads, bare metal
CAP = {-1: (0.395, 0.615, 0.05, 0.17), 1: (0.945, 0.725, 0.05, 0.17)}         # clear of the shadow painted in the corners
PAD, METAL = (0.03, 0.21, 0.50, 0.55), (0.52, 0.95, 0.53, 0.57)
# own corners of the cap, metal and strap webbing areas, so these can get a colour of their own (PIECES)
PLATE, CLIP, STRAP = (0.51, 0.83, 0.185, 0.235), (0.72, 0.95, 0.34, 0.40), (0.02, 0.66, 0.885, 0.935)
DARK = (0.08, 0.36, 0.955, 0.985)                                         # black webbing no colour reaches: what shows in a vent
# per detail level: shell around / behind the brow front to back, points along half a wire, its sides, small parts,
# back plate across / up, a pad's own grid
DETAIL = [(88, 10, 14, 5, True, 18, 12, 3), (40, 5, 7, 4, True, 10, 6, 1), (24, 3, 4, 3, False, 6, 4, 1), (14, 4, 0, 0, False, 4, 2, 1)]
# All measured on the reference head from front and side photos of real helmets; metres here, mm in the lists of points.
CENTRE = np.float64([0, 1.745, -0.02])
# The shell, height by height: half as wide as / front at / back at / widest at
WIDE = [(1.550, .040), (1.560, .058), (1.575, .069), (1.600, .079), (1.630, .091), (1.704, .124), (1.757, .145), (1.790, .151),
        (1.850, .152), (1.894, .147), (1.930, .133), (1.950, .119), (1.972, .097), (1.990, .069), (2.000, .043), (2.005, .004)]
FRONT = [(1.550, .176), (1.560, .194), (1.575, .203), (1.590, .206), (1.623, .203), (1.653, .197), (1.700, .190), (1.780, .183),
         (1.850, .179), (1.900, .166), (1.938, .145), (1.972, .108), (1.990, .072), (2.000, .035), (2.005, -.030)]
BEHIND = [(1.550, -.160), (1.700, -.196), (1.800, -.212), (1.890, -.216), (1.930, -.210), (1.960, -.196), (1.980, -.172),
          (1.992, -.135), (2.000, -.090), (2.005, -.040)]
MIDDLE = [(1.550, .080), (1.630, .050), (1.700, .000), (1.800, -.012), (1.950, -.020), (2.005, -.034)]
SQUARE = [(1.550, 3.0), (1.650, 2.7), (1.750, 2.5), (2.005, 2.4)]          # 2 = an oval, more = squarer corners
# Points are ("front", x, height), ("side", forward, height), ("rear", x, height) on the shell, or (x, height, forward) in the air.
OPENING = [*(("front", x, 1843) for x in (0, 12, 24, 36, 48, 60, 75, 90, 105)), ("side", 60, 1844), ("side", 28, 1838), ("side", 14, 1822),
           ("side", 12, 1797), ("side", 24, 1777), ("side", 48, 1762), ("side", 98, 1737), ("side", 148, 1697), ("side", 178, 1657),
           ("front", 62, 1630), ("front", 42, 1617), ("front", 0, 1614)]              # the face opening's edge
REAR = [(-150, 1992), (-166, 1950), (-172, 1890), (-165, 1800), (-155, 1760), (-135, 1727), (-100, 1707), (-53, 1683), (31, 1632),
        (95, 1595), (128, 1572)]                                          # the shell's open rear edge: forward, height
# the brow's two steps: distance behind the opening's edge / height over the shell
BROW = [(0, .0075), (.016, .0090), (.0195, .0030), (.036, .0045), (.041, 0)]
# the cage, from the side to the middle (or to where it ends)
WIRES = [[("side", -40, 1838), ("side", -36, 1866), ("side", -14, 1882), ("side", 60, 1889), ("side", 125, 1888), ("front", 80, 1883),
          ("front", 57, 1853), ("front", 48, 1849), ("front", 0, 1848)],
         [(129, 1764, 38), (113, 1763, 100), (80, 1760, 162), (45, 1757, 194), (0, 1756, 204)],
         [(100, 1692, 140), (74, 1690, 184), (40, 1688, 205), (0, 1688, 211)],
         [(52, 1757, 191), (46, 1688, 204), (40, 1630, 210), (34, 1573, 216), (27, 1564, 217), (0, 1563, 217)],
         [(131, 1846, 58), (117, 1800, 96), (107, 1763, 113)],
         [(129, 1773, 38), (113, 1772, 100), (80, 1769, 162), (45, 1766, 194), (0, 1765, 204)]]                       # close up only
CROWN = [("side", *p) for p in ((95, 1938), (20, 1928), (-60, 1926), (-112, 1933), (-134, 1950), (-126, 1967), (-80, 1974),
                                (20, 1971), (80, 1954))]                  # the raised panel over the temple
JAW = [("side", *p) for p in ((96, 1674), (74, 1645), (20, 1668), (-80, 1719), (-98, 1738), (-82, 1776), (-44, 1770), (34, 1712))]  # and on the jaw
HOLES = [[("front", *p) for p in ((52, 1942), (38, 1939), (28, 1970), (41, 1975))],                                   # vents
         [("side", *p) for p in ((92, 1937), (18, 1934), (4, 1946), (68, 1948))],
         [("side", *p) for p in ((-34, 1934), (-94, 1938), (-112, 1952), (-50, 1950))],
         [("side", *p) for p in ((-90, 1862), (-110, 1862), (-112, 1822), (-97, 1822))],
         [("side", *p) for p in ((82, 1661), (36, 1693), (39, 1661), (70, 1650))],
         [("side", *p) for p in ((15, 1708), (5, 1713), (6, 1685), (15, 1680))],
         [("side", *p) for p in ((-48, 1762), (-76, 1766), (-88, 1734), (-60, 1722))]]
CLIPS = [("side", *p) for p in ((-12, 1842), (-39, 1842), (-42, 1801), (-36, 1794), (-18, 1794), (-12, 1801))]
# the back plate, seen from behind: x, height. Its outline, a slot, a corner vent, and a side strap up to the plate's edge
BACK = [(82, 1688), (92, 1698), (97, 1716), (100, 1760), (100, 1806), (96, 1850), (86, 1892), (70, 1926), (50, 1947), (26, 1958), (9, 1961)]
SLOT = [(56, 1868), (50, 1874), (43, 1846), (35, 1806), (39, 1798), (48, 1813), (54, 1840)]
CORNER = [(83, 1822), (67, 1822), (63, 1804), (69, 1802)]
SIDE_STRAP = [(17, 1785), (48, 1766), (74, 1749), (95, 1735)]


def _grid(pts, uv):
    """(P, N, UV, T) of a (rows, columns, 3) sheet, smooth normals, seen from outside the mask (_facing turns it)."""
    r, c = pts.shape[:2]
    i = np.arange(r * c).reshape(r, c)
    a, b, d, e = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel()
    T = np.r_[np.c_[a, d, b], np.c_[b, d, e]]
    P = pts.reshape(-1, 3)
    area = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    keep = np.linalg.norm(area, axis=1) > 1e-10
    T, area = T[keep], area[keep]
    _, weld = np.unique(np.round(P, 5), axis=0, return_inverse=True)      # seams share their normals
    N = np.zeros((weld.max() + 1, 3))
    np.add.at(N, weld.ravel()[T].ravel(), np.repeat(area, 3, 0))
    N = N[weld.ravel()]
    return _facing((P, N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12), uv.reshape(-1, 2), T), CENTRE)


def _facing(part, point, towards=False):
    """Turned so it is seen from the side away from point (or from point)."""
    P, N, UV, T = part
    return part if ((N * (P - point)).sum() > 0) ^ towards else (P, -N, UV, T[:, ::-1])


def _join(parts):
    out, base = [[], [], [], []], 0
    for P, N, UV, T in parts:
        for l, a in zip(out, (P, N, UV, T + base)):
            l.append(a)
        base += len(P)
    return tuple(np.concatenate(l) for l in out)


def _box(s, t, box):
    u0, u1, v0, v1 = box
    return np.stack([u0 + (u1 - u0) * s, v0 + (v1 - v0) * t], -1)


def _unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def _mesh(s, t):
    return np.meshgrid(s, t, indexing="ij")


def _tube(path, radius, sides):
    d = np.gradient(path, axis=0)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    side = np.cross(d, [0, 0, 1.0])
    side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-9)
    nrm = np.cross(side, d)
    a = np.linspace(0, 2 * np.pi, sides + 1)
    ring = np.cos(a)[None, :, None] * side[:, None] + np.sin(a)[None, :, None] * nrm[:, None]
    s, t = _mesh(np.linspace(0, 1, len(path)), np.linspace(0, 1, sides + 1))
    P, N, UV, T = _grid(path[:, None] + radius * ring, _box(s, t, METAL))
    return (P, N, UV, T) if (N * ring.reshape(-1, 3)).sum() > 0 else (P, -N, UV, T[:, ::-1])


def _smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _curve(pts, n):
    """n+1 points along a soft curve through pts, evenly spaced."""
    p = np.asarray(pts, float)
    q = np.concatenate([2 * p[:1] - p[1:2], p, 2 * p[-1:] - p[-2:-1]])
    t = np.linspace(0, 1, 12, endpoint=False)[:, None]
    c = [0.5 * (2 * q[i] + (q[i + 1] - q[i - 1]) * t + (2 * q[i - 1] - 5 * q[i] + 4 * q[i + 1] - q[i + 2]) * t ** 2 +
                (3 * q[i] - q[i - 1] - 3 * q[i + 1] + q[i + 2]) * t ** 3) for i in range(1, len(p))]
    return _even(np.concatenate(c + [p[-1:]]), n)


def _even(c, n):
    """n+1 points evenly along the straight lines through c."""
    c = np.asarray(c, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    at = np.linspace(0, d[-1], n + 1)
    return np.stack([np.interp(at, d, c[:, k]) for k in range(c.shape[1])], 1)


def _table(rows):
    c = _curve(rows, 120)
    return np.maximum.accumulate(c[:, 0]), c[:, 1]


_WIDE, _FRONT, _BEHIND, _MIDDLE, _SQUARE = (_table(t) for t in (WIDE, FRONT, BEHIND, MIDDLE, SQUARE))


def _plain(psi, alpha):
    """(direction, distance from the centre) of the plain shell: psi round the face axis (0 = their left, 90 = up), alpha
    away from straight ahead."""
    psi, alpha = np.broadcast_arrays(np.asarray(psi, float), np.asarray(alpha, float))
    d = np.stack([np.sin(alpha) * np.cos(psi), np.sin(alpha) * np.sin(psi), np.cos(alpha)], -1)
    lo, hi = np.full(psi.shape, .02), np.full(psi.shape, .40)
    for _ in range(24):
        t = (lo + hi) / 2
        x, y, z = np.moveaxis(CENTRE + d * t[..., None], -1, 0)
        mid = np.interp(y, *_MIDDLE)
        deep = np.where(z > mid, np.interp(y, *_FRONT) - mid, mid - np.interp(y, *_BEHIND))
        n = np.interp(y, *_SQUARE)
        out = (np.abs(x) / np.interp(y, *_WIDE)) ** n + (np.abs(z - mid) / np.maximum(deep, 1e-4)) ** n
        inside = (out < 1) & (y < _WIDE[0][-1]) & (y > _WIDE[0][0])
        lo, hi = np.where(inside, t, lo), np.where(inside, hi, t)
    return d, lo


def _find(view, a, b):
    """(psi, alpha) of the shell point seen from the front / side / rear at a, b (mm; b = height)."""
    a, b = np.broadcast_arrays(np.float64(a) / 1000, np.float64(b) / 1000 - CENTRE[1])
    side, back = view == "side", -1 if view == "rear" else 1
    a = a - CENTRE[2] if side else a
    far = np.full(a.shape, .14)
    for _ in range(40):
        x, z = (far, a) if side else (a, back * far)
        psi, alpha = np.arctan2(b, x), np.arctan2(np.hypot(x, b), z)
        d, r = _plain(psi, alpha)
        far = 0.5 * far + 0.5 * np.maximum(np.abs(d[..., 0 if side else 2]) * r, .003)
    return psi, alpha


def _by_psi(psi, alpha):
    k = np.argsort(psi)
    return lambda p: np.interp(np.arcsin(np.clip(np.sin(p), -1, 1)), np.asarray(psi)[k], np.asarray(alpha)[k])


_port = _by_psi(*_curve([np.ravel(_find(*p)) for p in OPENING], 90).T)
_back = _by_psi(*_find("side", *np.transpose(REAR)))


def _around(n):
    """n+1 places round the left half, bottom to top: half even in angle, half even along the opening's edge."""
    p = np.linspace(-np.pi / 2, np.pi / 2, 181)
    d, r = _plain(p, _port(p))
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(d * r[:, None], axis=0), axis=1))]
    return np.interp(np.linspace(0, 1, n + 1), 0.4 * np.linspace(0, 1, 181) + 0.6 * s / s[-1], p)


def _shell(psi, alpha, grow=0.0):
    """Points of the shell: plain, plus the stepped brow and the raised middle over the top."""
    d, far = _plain(psi, alpha)
    psi, alpha = np.broadcast_arrays(np.asarray(psi, float), np.asarray(alpha, float))
    off = np.degrees(np.abs(np.angle(np.exp(1j * (psi - np.pi / 2)))))
    a = np.degrees(alpha)
    brow = np.interp((alpha - _port(psi)) * far, *np.transpose(BROW)) * _smooth((70 - off) / 14)
    ridge = 0.004 * _smooth((17 - off) / 8) * _smooth((a - 48) / 16) * _smooth((112 - a) / 20)
    return CENTRE + d * (far + grow + brow + ridge)[..., None]


def _at(points, grow=0.0):
    """3D points of a list like CROWN or WIRES."""
    return np.array([_shell(*_find(*p), grow) if isinstance(p[0], str) else np.float64(p) / 1000 for p in points])


def _plate(x, height, grow=0.0):
    """The back plate, seen from behind: a dome inside the shell's rear, middle panel raised, lip at the bottom."""
    x, height = np.broadcast_arrays(np.asarray(x, float), np.asarray(height, float))

    def z(x, h):
        slot = np.interp(h, [1802, 1870], [41, 54])
        return (-0.174 + 0.034 * np.abs(x / 100) ** 2.4 + 0.026 * np.maximum((h - 1800) / 160, 0) ** 2.2 +
                0.022 * np.maximum((1800 - h) / 110, 0) ** 2 - 0.014 * _smooth((1712 - h) / 24) -
                0.004 * _smooth((slot - np.abs(x)) / 9 + 0.5) * _smooth((1952 - h) / 50))
    out = _unit(np.stack([(z(x + 1, height) - z(x - 1, height)) * 500, (z(x, height + 1) - z(x, height - 1)) * 500, 0 * x - 1], -1))
    return np.stack([x / 1000, height / 1000, z(x, height)], -1) + out * np.asarray(grow)[..., None]


def _shape(at, loop, edge, box, fill=None, rings=2):
    """A raised or cut-in shape along a closed line on a surface: at(x, y, height) -> points; edge = [(degrees outside the
    line, height)] from the outside in, fill = the middle's box (None = open)."""
    loop = np.asarray(loop, float)
    d = np.roll(loop, -1, 0) - np.roll(loop, 1, 0)
    n = np.c_[d[:, 1], -d[:, 0]] / np.linalg.norm(d, axis=1, keepdims=True)
    mid = loop.mean(0)
    n *= np.sign((n * (loop - mid)).sum())
    close = lambda a: np.concatenate([a, a[:1]])
    sheet = lambda lines, b: _grid(np.stack([at(*close(l).T, h) for l, h in lines], 1),
                                   _box(*_mesh(np.linspace(0, 1, len(loop) + 1), np.linspace(0, 1, len(lines))), b))
    parts = [sheet([(loop + n * o, h) for o, h in edge], box)]
    if fill:
        o, h = edge[-1]
        parts.append(sheet([(mid + (loop + n * o - mid) * k, h) for k in np.linspace(1, 0, rings + 1)], fill))
    return parts


def _ribbon(q, half, box):
    """A flat strip along the points q."""
    x = np.cross(q - CENTRE, np.gradient(q, axis=0))
    k = np.linspace(0, 1, len(q))
    x *= half / np.linalg.norm(x, axis=1, keepdims=True)
    return _grid(np.stack([q - x, q + x], 1), _box(*_mesh(k, [0, 1]), box))


def _rear(level):
    """The back: a plate of its own with slots and a lip, separate pads in the gap round it, three straps with buckles."""
    small, across, high, cut = DETAIL[level][4:]
    line = _curve(BACK, 60)
    up = np.interp(np.linspace(0, 1, high + 1), np.linspace(0, 1, 61), line[:, 1])
    s, t = _mesh(np.linspace(-1, 1, across + 1), np.linspace(0, 1, high + 1))
    parts = [_grid(_plate(s * np.interp(up, line[:, 1], line[:, 0]), np.broadcast_to(up, s.shape)), _box((s + 1) / 2, t, PLATE))]

    # from just inside the shell's rear edge to under the plate's edge: the shell's lining, and on it the pads
    e = line[line[:, 1] > 1716]
    e = np.concatenate([e, [[0, e[-1, 1] + 1]]])
    p = _plate(*e.T, -0.004)
    k = np.arctan2(e[:, 1] - 1000 * CENTRE[1], e[:, 0])

    def gap(q, t, h):
        """q: degrees round, -10 to 190; t: 0 at the shell, 1 at the plate; h: metres out to the rear."""
        psi = np.radians(q)
        near = np.arcsin(np.sin(psi))
        a = _shell(psi, _back(psi) - np.radians(3), -0.012)
        b = np.stack([np.interp(near, k, p[:, i]) for i in range(3)], -1) * np.stack([np.sign(np.cos(psi)), 1 + 0 * q, 1 + 0 * q], -1)
        c = a + (b - a) * t[..., None]
        way = _unit(c - CENTRE) + [0, 0, -1]
        return c + _unit(way) * np.asarray(h)[..., None]

    rear = lambda part: _facing(part, [0, 1.8, 1.0])                     # seen from behind
    q, t = _mesh(np.linspace(-10, 190, (32, 20, 12, 8)[level] + 1), [0, 1])
    parts.append(rear(_grid(gap(q, t, 0 * t - .003), _box((q + 10) / 200, t, CAP[1] if small else PAD))))
    if not small:
        return parts
    for a in (-9, 6, 21, 36, 50, 64):                                    # pillows: rounded corners, highest in the middle
        for m in (1, -1):
            u, t = _mesh(np.linspace(-1, 1, cut + 3), np.linspace(-1, 1, cut + 1))
            q = a + 7 + 6.8 * u * (1 - .15 * t ** 4)
            t1 = .50 + .50 * t * (1 - .20 * u ** 4)
            hump = ((1 - u ** 4) * (1 - .9 * t ** 4)) ** 0.5
            parts.append(rear(_grid(gap(q if m > 0 else 180 - q, t1, .011 * hump - .003), _box((u + 1) / 2, (t + 1) / 2, PAD))))
    u, t = _mesh(np.linspace(0, 1, 4), np.linspace(0, 1, 4))             # the block the top strap runs over
    parts.append(rear(_grid(gap(80 + 20 * u, .04 + .8 * t, .012 * ((u % 1 > 0) & (t % 1 > 0)) - .002), _box(u, t, PLATE))))

    # the plate's edge, and its inside as seen from below
    half = line[::4 if level else 2]
    rim = np.concatenate([half, half[::-1] * [-1, 1], half[:1]])
    u, t = _mesh(np.linspace(0, 1, len(rim)), [0, 1])
    parts.append(_facing(_grid(np.stack([_plate(*rim.T), _plate(*rim.T, -0.005)], 1), _box(u, t, PLATE)), _plate(0, 1800, -0.01)))
    s, t = _mesh(np.linspace(-1, 1, 7), np.linspace(1688, 1840, 4))
    parts.append(_facing(_grid(_plate(s * np.interp(t, line[:, 1], line[:, 0]), t, -0.005),
                               _box((s + 1) / 2, (t - 1688) / 152, PLATE)), CENTRE, True))

    def strap(points, half):
        return _ribbon(_curve(points, 8 if not level else 4), half, STRAP)

    def buckle(mid, turn, long, wide):
        c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn))
        box = np.float64([(-1, -.8), (-1, .8), (-.8, 1), (.8, 1), (1, .8), (1, -.8), (.8, -1), (-.8, -1)]) * [long, wide]
        return _shape(_plate, box @ [[c, s], [-s, c]] + mid, [(2.5, .006), (1.2, .0095), (0, .006)], METAL)

    top = _shell(np.pi / 2, _back(np.pi / 2) - .06, -0.006)
    parts.append(strap([*_plate([0, 0, 0], [1889, 1917, 1951], .0035), (_plate(0, 1958) + top) / 2 + [0, .004, -.016], top], 0.0145))
    parts += buckle((0, 1915), 0, 19, 10)
    for m in (1, -1):
        for hole in (SLOT, CORNER):
            parts += _shape(_plate, np.float64(hole) * [m, 1], [(4.5, .0008), (1.8, .005), (-1.5, .0032)][level:], PLATE, DARK,
                            1 if level else 2)
        on = _plate(*(np.float64(SIDE_STRAP) * [m, 1]).T, .0045)
        parts.append(strap([*on, on[-1] + [m * .018, -.008, .024], on[-1] + [m * .030, -.012, .066]], 0.0135))
        parts += buckle((50 * m, 1763), -33 * m, 10, 18)
        if not level:                                                    # the loop at the plate's edge
            parts += buckle((77 * m, 1745), -33 * m, 4.5, 17.5)
    return parts


@functools.lru_cache(None)
def _reference(level):
    """The whole mask on the reference head."""
    around, rows, seg, sides, small = DETAIL[level][:5]
    parts, ring = [], _around(around // 2)
    steps = [[0, .004, .016, .0195, .036, .041], [0, .016, .0195, .038], [0, .018], [0]][level]
    for side in (-1, 1):                                                 # right half, left half
        psi = np.pi - ring if side < 0 else ring
        a0, a1 = _port(psi)[:, None], _back(psi)[:, None]
        near = a0 + np.float64(steps) / _plain(psi, _port(psi))[1][:, None]
        t = np.linspace(0, 1, rows + 1)[None, 1:]
        a = np.concatenate([near, near[:, -1:] + (a1 - near[:, -1:]) * t], 1)
        s, tt = _mesh(np.linspace(0, 1, len(psi)), np.linspace(0, 1, a.shape[1]))
        P, UV = _shell(psi[:, None], a, (0, 0, .003, .009)[level]), _box(s, tt, CAP[side])
        cuts = [0, *([2, 3, 4], [1], [], [])[level], a.shape[1] - 1]                     # the brow's edges stay sharp
        half = [_grid(P[:, i:j + 1], UV[:, i:j + 1]) for i, j in zip(cuts, cuts[1:])]
        for p, n, _, _ in half:
            n[np.abs(p[:, 0]) < 1e-6, 0] = 0                             # no crease where the halves meet
        parts += half
        if small:                                                        # its inside: the shell's own colour
            k = (1, 2)[level]
            s, t = _mesh(np.linspace(0, 1, len(psi[::2 * k])), np.linspace(0, 1, 2 + level))
            parts.append(_facing(_grid(_shell(psi[::2 * k, None], a0[::2 * k] + (a1 - a0)[::2 * k] * t, -0.010),
                                       _box(s, t, CAP[side])), CENTRE, True))
    if small:
        for at in (_port, _back):                                        # rims: close the wall between both sheets
            psi = np.concatenate([ring, np.pi - ring[-2::-1]])
            s, t = _mesh(np.abs(np.linspace(-1, 1, len(psi))), [0.9, 1.0])
            P, N, UV, T = _grid(np.stack([_shell(psi, at(psi)), _shell(psi, at(psi), -0.010)], 1), _box(s, t, CAP[1]))
            d = _plain(psi, at(psi) - 0.1)[0] - _plain(psi, at(psi))[0]                  # towards the opening
            ahead = (N * np.repeat(d, 2, 0)).sum() > 0
            parts.append((P, N, UV, T) if ahead == (at is _port) else (P, -N, UV, T[:, ::-1]))
    if seg:
        both = lambda half: np.concatenate([half * [-1, 1, 1], half[-2::-1]])
        lines = [_at(w, .004) for w in WIRES[:6 if level == 0 else 5]]
        edge = _around(40)[::-1]
        lines.append(_shell(edge, _port(edge) + .012, .004))              # the frame round the opening
        for line in lines:
            loose = line[-1, 0] > .01                                     # ends before the middle: a short bar on each side
            half = _curve(line, seg // 3 if loose else seg + 8 * (len(line) > 30))
            ends = [half * [m, 1, 1] for m in (-1, 1)] if loose else [both(half)]
            parts += [_tube(path, 0.0038, sides) for path in ends]
    if small:
        def shape(points, m, *how):
            """_shape in mm along the shell: the points' own view, mirrored for the right half."""
            view, pts = points[0][0], np.float64([p[1:] for p in points])
            mirror = np.float64([m, 1, 1])
            return _shape(lambda a, b, h: _shell(*_find(view, a, b), h) * mirror, pts, *how)
        for m in (1, -1):
            parts += shape(CROWN, m, [(4, -.001), (-1.5, .0050)], CAP[m], CAP[m], 1 if level else 3)
            parts += shape(JAW, m, [(3, -.001), (-1.5, .0035)], CAP[m], CAP[m], 1 if level else 2)
            for k, hole in enumerate(HOLES):
                on = (0, .0062, .0062, 0, .0045, .0045, .0045)[k]          # how far the raised panels lift them
                parts += shape(hole, m, [(2.2, .0004 + on), (0, .0020 + on), (-2.2, .0012 + on)][level:], CAP[m], DARK, 1)
            parts += shape(CLIPS, m, [(1.5, 0), (0, .009)], CLIP, CLIP, 1)
        chin = lambda x, y, h: _shell(*_find("front", x, y), h)
        front = lambda x, y, h: np.stack([np.float64(x) / 1000, np.float64(y) / 1000, 0 * x + chin(0, 1588, h + .002)[2]], -1)
        box = [(-21, 1610), (21, 1610), (25, 1605), (23, 1572), (18, 1567), (-18, 1567), (-23, 1572), (-25, 1605)]
        parts += _shape(front, box, [(1.5, -.006), (1, .004), (-1.5, .006)], CLIP, CLIP, 1)
        if level == 0:                                                   # its screw
            parts += _shape(front, [(-5, 1588), (-2, 1593), (3, 1593), (5, 1588), (3, 1583), (-2, 1583)], [(.5, .006), (0, .0085)],
                            METAL, METAL, 1)
            for m in (1, -1):
                hole = np.float64([(41, 1607), (55, 1614), (53, 1592), (46, 1585)]) * [m, 1]
                parts += _shape(chin, hole, [(1, .0004), (-1, .0012)], CAP[m], DARK, 1)
    return _join(parts + _rear(level))


def hockey(fit, level=0):
    """The hockey-style mask for one head. fit = (scale x, y, z, offset y, z) from the reference head (Head_Male_02)."""
    P, N, UV, T = _reference(level)
    sx, sy, sz, oy, oz = fit
    P = P * [sx, sy, sz] + [0, oy, oz]
    N = N / [sx, sy, sz]
    return P, N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9), UV, T


REF = ((-0.13814375, 1.5424595, -0.21297532), (0.13820148, 1.9923308, 0.22594512))     # the reference head's own mask


# the game's own masks sit loose, with room for hair; ours has none under it. Per head: width/height/depth in % of the stock
# mask's, found by shrinking until the shell is about 10 mm off the ears, 12 above them, 8 at the jaw and 17 on top, with the
# chin no lower than the chin cup
SNUG = """
    87/93/93 87/87/92 87/90/89 87/87/87 91/91/92 87/97/96 91/92/94 87/93/93 87/93/93 87/93/93 87/93/93
    89/90/92 100/93/94 98/96/90 106/103/100 102/96/100 104/100/100 93/95/100 95/95/100 91/92/100 96/96/100 99/99/100
    96/96/100 103/102/100 88/96/99 100/99/100 98/98/100 98/99/100 90/99/99 92/90/100 93/89/91 88/89/99 108/106/100
    93/91/93 89/91/97 91/93/100 99/93/100 92/99/97 99/97/97 92/96/100 98/97/95 93/95/100 90/98/98 93/93/100""".split()


def fit_to(pos, head=None):
    """hockey()'s fit from the points (gear3d frame) of a head's stock mask, and its name (Head_Male_02)."""
    a, b = pos.min(0), pos.max(0)
    ra, rb = np.float64(REF)
    s = (b - a) / (rb - ra)
    o = np.array([0, b[1] - rb[1] * s[1], a[2] - ra[2] * s[2]])
    if head in REGULAR:
        k = np.array([int(x) for x in SNUG[REGULAR.index(head)].split("/")]) / 100
        o, s = o + CENTRE * s * (1 - k), s * k
    return s[0], s[1], s[2], o[1], o[2]


HEADS = "characters/baseball/Heads/export/"
REGULAR = [f"Head_Female_{i:02d}" for i in range(1, 13)] + [f"Head_Male_{i:02d}" for i in range(1, 33)]


BODIES = [f"Player_{b}" for b in ("Female_Athletic", "Female_Petite", "Female_Beefy", "Male_Skinny", "Male_Average", "Male_Beefy", "Male_Ripped")]


def files(piece, style):
    if style in guardshape.STYLES.get(piece, ()):
        return [f"characters/baseball/Bodies/export/meshes/{b}_{guardshape.FILES[piece]}_{side}.DAE.mt.stream"
                for b in BODIES for side in ("Left", "Right")]
    if (piece, style) == ("batting_helmet", "matte"):                      # no shape: its two roughness pictures (matte())
        return [f"{_HELMET}{n}_RGH{_S}" for n in ("01", "02")]
    if (piece, style) != ("catcher_mask", "hockey"):
        raise ValueError(f"no style {style!r}")
    return [f"{HEADS}{h}_CatchersMask.DAE.mt.stream" for h in REGULAR]     # the 14 special heads keep the game's mask


def renamed(path, tag):
    """Same length: the names inside a shape file and in the rules are swapped in place."""
    return path.replace("CatchersMask.DAE", f"Catchers{tag}.DAE").replace("Guard_", f"G{tag}_")


def restyle(blob, style, path):
    levels = _levels(blob)
    n, icount, ioff, at = levels[0]
    p = np.frombuffer(blob, "<f4", 3 * n, at[0]).reshape(-1, 3)
    p = np.c_[p[:, 0], p[:, 2], -p[:, 1]]
    piece = next((k for k, name in guardshape.FILES.items() if name in path), None)
    if piece:
        tri = np.frombuffer(blob, "<u2", icount, ioff).reshape(-1, 3).astype(np.int64)
        sizes = guardshape.shapes(piece, p, tri, "Left" if "_Left." in path else "Right", path, style)
        return write(blob, [next((x for x in sizes if len(x[0]) <= n and x[3].size <= i), sizes[-1]) for n, i, _, _ in levels])
    fit = fit_to(p, path[len(HEADS):path.index("_CatchersMask")])
    return write(blob, [hockey(fit, k) for k in range(4)])


# ---------- exact colours ----------
_H, _B = "characters/baseball/Heads/maps/Head_CatchersMask_", "characters/baseball/Bodies/maps/Player_"
_S = ".png.mt.stream"
# parts: name -> the game's picture of where it is (white = there), later ones on top; None = everywhere; four numbers = an
# area of the picture that only the hockey mask uses this way (left out, it goes with the part it lies on).
# shortcut: nothing stops plate / clips on the game's own mask, where they are odd patches; check it in the tool's page
_HELMET = "characters/baseball/Heads/maps/Head_Helmet_"                    # 01 = one ear flap, 02 = two
HELMET = {"detail": _HELMET + "01_ALB" + _S, "parts": {"cap": _HELMET + "01_Body_MSK" + _S, "bill": _HELMET + "01_Bill_MSK" + _S}}
PIECES = {
    "batting_helmet": {"meshes": ["HelmetLeft", "HelmetRight"], "detail": HELMET["detail"], "parts": {}},    # a finish, no colours
    "catcher_mask": {"meshes": ["CatchersMask"], "layer": 6, "detail": _H + "ALB" + _S, "parts": {
        "cage": _H + "MTL" + _S, "pads": _H + "Padding_MSK" + _S, "cap": _H + "Helmet_Col1_MSK" + _S,
        "bill": _H + "Helmet_Col2_MSK" + _S, "plate": PLATE, "clips": CLIP, "straps": STRAP}},
    "chest_protector": {"meshes": ["ChestProtector"], "layer": 6, "detail": _B + "CatchersGear_ChestProtector_ALB" + _S,
                        "parts": {f"part{i}": _B + f"CatchersGear_ChestProtector_Col{i}_MSK" + _S for i in (1, 2, 3)}},
    "shin_guards": {"meshes": ["ShinGuard"], "layer": 6, "detail": _B + "CatchersGear_ShinGuard_ALB" + _S,
                    "parts": {f"part{i}": _B + f"CatchersGear_ShinGuard_Col{i}_MSK" + _S for i in (1, 2, 3)}},
    "elbow_guard": {"meshes": ["ElbowGuardLeft", "ElbowGuardRight"], "layer": 6, "detail": _B + "ElbowGuard_ALB" + _S,
                    "parts": {"base": None, "part1": _B + "ElbowGuard_Col1_MSK" + _S, **guardshape.AREAS["elbow_guard"]}},
    "ankle_guard": {"meshes": ["AnkleGuardLeft", "AnkleGuardRight"], "layer": 6, "detail": _B + "AnkleGuard_ALB" + _S,
                    "parts": {"base": None, "part1": _B + "AnkleGuard_Col1_MSK" + _S, **guardshape.AREAS["ankle_guard"]}}}


# ---------- the batting helmet's finish ----------
HELMET_METAL = _HELMET + "02_MTL" + _S                                     # white = the face guard's bars
MATTE = 150                                                                # of 255; the game's own paint: 37 (one flap), 19 (two)
ROUGH = {"game": 0.12, "matte": 0.65}                                      # for the tool's 3D views


def matte(rough, metal=None):
    """The game's roughness picture of a helmet with matte paint. The wear marks stay a little visible; padding is rougher
    than this already, the metal (white in `metal`) stays as it is."""
    from PIL import Image
    a = np.asarray(rough.convert("L"), np.float32)
    out = np.maximum(a, MATTE + 0.4 * a)
    if metal:
        out = np.where(np.asarray(metal.convert("L").resize(rough.size)) > 127, a, out)
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


def colour_picture(piece, colours, read, size=1024):
    """RGBA picture (as the game stores it): each picked part in its colour, with the game's own shading of that part
    evened out so the colour comes out as picked; parts nobody picked stay see-through."""
    from PIL import Image
    extra = set(colours) - set(piece["parts"])
    if extra or not colours:
        raise ValueError(f"no part {sorted(extra)}" if extra else "no colours")
    grey = lambda rel: np.asarray(read(rel).convert("L").resize((size, size), Image.LANCZOS), np.float32) / 255
    detail, rgb, alpha = grey(piece["detail"]), np.zeros((size, size, 3), np.float32), np.zeros((size, size), np.float32)
    for part, where in piece["parts"].items():
        if isinstance(where, tuple):
            if part not in colours:
                continue
            m = np.zeros((size, size), np.float32)
            u0, u1, v0, v1 = (int(x * size) for x in where)
            m[v0 - 6:v1 + 6, u0 - 6:u1 + 6] = 1                          # a little over: small copies of the picture blur
        else:
            m = np.ones((size, size), np.float32) if where is None else grey(where)
        if part not in colours:
            alpha *= 1 - m                                              # the game's colour stays on top here
            continue
        c = colours[part].lstrip("#")
        c = np.float32([int(c[i:i + 2], 16) for i in (0, 2, 4)]) / 255
        flat = detail[m > 0.5] if (m > 0.5).any() else detail
        shade = np.clip(detail / max(float(np.median(flat)), 0.02), 0.6, 1.25)[..., None]
        rgb = rgb * (1 - m[..., None]) + c * shade * m[..., None]
        alpha = np.maximum(alpha * (1 - m), m)
    return Image.fromarray((np.concatenate([rgb.clip(0, 1), alpha[..., None]], -1) * 255 + 0.5).astype(np.uint8), "RGBA")
