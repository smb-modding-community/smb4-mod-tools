"""Stadium fence edits for any park (StadiumNN): move the home-run line, foul poles, padded walls and the visible
outfield wall together, in place (same cluster sizes). Used by smb4mm's "fence" op; generalised from the
in-game-proven Motor Yard edit (lab/stadium/fence/fence.py, 2026-11-25).

Coordinates: world metres, z up, home plate at the origin, 1B line along +x (angle 0 = right field line),
3B line along +y (angle 90 = left field line), angle 45 = straight-away center.

What moves (every vertex by a factor s(angle) of its distance from home plate; z unchanged):
  physics (`StadiumNN_Physics.DAE` and `_Physics_Duplicate.DAE`): P_Homerun*, *FoulPole*, and every other shape
    whose vertices ALL lie on the fence line (within -IN/+OUT m of the home-run line, fair territory, low);
  visual (`StadiumNN.DAE`): every connected piece whose vertices all lie on that band (stands, track and anything
    that also reaches elsewhere stay put, so nothing is stretched).
Target: {"scale": k} or {"distances_ft": {"left": ft, "center": ft, "right": ft}} -> factors at 0.5/45/89.5 deg,
linear in angle between them; or {"profile_ft": [[deg, ft], ...]} -> a whole outline (any number of points, game
angles, linear between them), factor per degree.
"""
import math
import site
import struct
import sys

sys.path.append(site.getusersitepackages())
import numpy as np  # noqa: E402

import phyrephys  # noqa: E402
from .cluster import lists, namespace  # noqa: E402

FEET = phyrephys.FEET
IN, OUT, ZMAX, ZPOLE = 1.5, 1.2, 7.5, 36.0
STEP = 0.25                         # profile resolution, degrees
ANCHORS = (("right", 0.5), ("center", 45.0), ("left", 89.5))
SHAPE_SHARE = 0.75                  # physics shape = fence if >= this share of its vertices is on the line
MIN_COVER = 0.75                    # visible wall must follow over >= this share of the outfield (2-degree bins)
MIN_SAFE_FT = 300                   # outfielders' Normal depth is compiled (knowledge-base/limits.md)
SKIP_NAMES = phyrephys.NOT_FENCE    # ground, bases, mound, clips ... never moved by the band rule


# ---------------------------------------------------------------- physics
def _tri_edges(P, rx):
    a, b = [], []
    for m in P["meshes"]:
        if rx.search(m["name"]):
            v, i = np.asarray(m["verts"], np.float64), np.asarray(m["indices"]).reshape(-1, 3)
            for p, q in ((0, 1), (1, 2), (2, 0)):
                a.append(v[i[:, p], :2]); b.append(v[i[:, q], :2])
    if not a:
        raise ValueError("no P_Homerun shape in this park's physics")
    return np.concatenate(a), np.concatenate(b)


def profile(P):
    """Home-run line distance (m) at angles 0..90 deg in STEP steps (nearest crossing of the HR shapes)."""
    A, B = _tri_edges(P, phyrephys.HOMERUN)
    E = B - A
    out = []
    for deg in np.arange(0, 90 + 1e-9, STEP):
        ang = math.radians(min(max(deg, 0.2), 89.8))
        dx, dy = math.cos(ang), math.sin(ang)
        den = dx * E[:, 1] - dy * E[:, 0]
        ok = np.abs(den) > 1e-9
        s = np.where(ok, (A[:, 0] * E[:, 1] - A[:, 1] * E[:, 0]) / np.where(ok, den, 1), -1)
        u = np.where(ok, (A[:, 0] * dy - A[:, 1] * dx) / np.where(ok, den, 1), -1)
        hit = s[ok & (s > 1) & (u >= 0) & (u <= 1)]
        out.append(hit.min() if hit.size else np.nan)
    R = np.asarray(out)
    if np.isnan(R).any():
        idx = np.arange(len(R))
        good = ~np.isnan(R)
        R = np.interp(idx, idx[good], R[good])
    return R


def r_at(R, deg):
    return np.interp(np.clip(deg, 0, 90), np.arange(len(R)) * STEP, R)


def distances_ft(R):
    return {k: float(r_at(R, a)) * FEET for k, a in ANCHORS}


PROFILE_STEP = 1.0                  # profile_ft: factor grid, degrees


def want_profile_m(target):
    """profile_ft [[deg, ft], ...] (game angles: 0 = right-field line) -> (grid deg, wanted metres on the grid)."""
    pts = sorted((float(a), float(ft)) for a, ft in target["profile_ft"])
    g = np.arange(0, 90 + 1e-9, PROFILE_STEP)
    return g, np.interp(g, [a for a, _ in pts], [ft for _, ft in pts]) / FEET


def profile_error_ft(R, target):
    """Largest |home-run line - wanted| in feet over the profile grid."""
    g, w = want_profile_m(target)
    return float(np.abs(r_at(R, g) - w).max()) * FEET


def factor_fn(R, target):
    """-> f(deg array) -> scale factor. target: {"scale": k} | {"distances_ft": {...}} | {"profile_ft": [...]}."""
    if "scale" in target:
        k = float(target["scale"])
        return lambda deg: np.full(np.shape(deg), k)
    if "profile_ft" in target:
        g, w = want_profile_m(target)
        ys = w / r_at(R, g)
        return lambda deg: np.interp(np.clip(deg, 0, 90), g, ys)
    cur = distances_ft(R)
    xs = [a for _, a in ANCHORS]
    ys = [float(target["distances_ft"][k]) / cur[k] for k, _ in ANCHORS]
    return lambda deg: np.interp(np.clip(deg, 0, 90), xs, ys)


def in_band(W, R):
    """W: [n,3] world points -> bool[n]: on the fence line (fair, near the HR line, low; poles may be tall)."""
    deg = np.degrees(np.arctan2(W[:, 1], W[:, 0]))
    r = np.hypot(W[:, 0], W[:, 1])
    Rf = r_at(R, deg)
    pole = (deg < 3) | (deg > 87)
    return ((deg >= -2) & (deg <= 92) & (r >= Rf - IN) & (r <= Rf + OUT) & (W[:, 2] > -0.1)
            & (W[:, 2] <= np.where(pole, ZPOLE, ZMAX)))


def _scaled(W, f):
    deg = np.degrees(np.arctan2(W[:, 1], W[:, 0]))
    k = f(deg)
    out = W.copy()
    out[:, 0] *= k
    out[:, 1] *= k
    return out


def wall_ranges(target, P, R):
    """target["wall_ft"] = [{"from": deg, "to": deg, "height": ft}, ...] -> [(from, to, new m, old m, top)]. The old
    height is the top of the park's own padded wall (physics shapes on the fence line) inside that range; top(deg) is
    that wall's own height at each angle (Motor Yard's 0-35 deg: 7.3 m tall wall, then 3.2 m), so a range is
    scaled to the new height everywhere, not by its tallest part."""
    out = []
    for w in target.get("wall_ft", []):
        a, b = float(w["from"]), float(w["to"])
        top = 0.0
        bins = {}
        for m in P["meshes"]:
            nm = m["name"]
            if phyrephys.HOMERUN.search(nm) or "FoulPole" in nm or SKIP_NAMES.search(nm) or not len(m["verts"]):
                continue
            V = np.asarray(m["verts"], np.float64)
            ok = in_band(V, R)
            if ok.mean() < SHAPE_SHARE:
                continue
            d = np.degrees(np.arctan2(V[:, 1], V[:, 0]))
            k = ok & (d >= a) & (d <= b) & (V[:, 2] <= ZMAX)
            if k.any():
                top = max(top, float(V[k, 2].max()))
                for d_, z_ in zip(np.floor(d[k]).astype(int), V[k, 2]):
                    bins[d_] = max(bins.get(d_, 0.0), float(z_))
        if top < 1.0:
            raise ValueError(f"no padded wall found between {a:g} and {b:g} degrees")
        bx = np.array(sorted(bins), float) + 0.5
        by = np.array([bins[k_] for k_ in sorted(bins)])
        keep = by >= 1.0                                    # bins holding only low trim keep the range's top
        bx, by = (bx[keep], by[keep]) if keep.any() else (np.array([a, b]), np.array([top, top]))
        out.append((a, b, float(w["height"]) / FEET, top,
                    (lambda xs, ys: (lambda deg: np.interp(deg, xs, ys)))(bx, by)))
    return out


def _zscale(W, walls):
    """Raise wall points (world [n,3]) inside each wall range: z * new/old for points up to the old wall top."""
    if not walls:
        return W
    out = W.copy()
    deg = np.degrees(np.arctan2(W[:, 1], W[:, 0]))
    for a, b, new, old, top in walls:
        loc = top(deg)
        k = (deg >= a - 1e-6) & (deg <= b + 1e-6) & (W[:, 2] <= loc * 1.3 + 0.05)
        out[k, 2] = W[k, 2] * new / loc[k]
    return out


def _columns(V):
    """Home-run shape vertices -> (columns: lists of vertex ids sharing one angle, their angles)."""
    deg = np.degrees(np.arctan2(V[:, 1], V[:, 0]))
    order = np.argsort(deg)
    cols, cur = [], [order[0]]
    for a, b_ in zip(order[:-1], order[1:]):
        if deg[b_] - deg[a] > 0.5:
            cols.append(cur); cur = []
        cur.append(b_)
    cols.append(cur)
    return cols, np.array([np.median(deg[c]) for c in cols])


STEP_IN = 1.0                       # degrees: second column inside a raised wall range


def _shared(walls, x, eps=1e-6):
    """True if two wall ranges meet at angle x (one ends there, another starts there)."""
    return any(abs(w[1] - x) < eps for w in walls) and any(abs(w[0] - x) < eps for w in walls)
LIP_M = 0.25                        # height of the home-run trigger's flattened lip band
LIP_UNDER = 0.6                     # m: in a wall range, the trigger's low edge at most this far under the wall top


def set_homerun_lows(b, orig, walls, tol=0.3, pin_deg=2.0):
    """Give each home-run column the low edge the park's own line had at its (new) angle, plus the wall raise inside
    a wall range (a column on a range's inner end stays low: the panel behind the tall wall then slopes up, still
    behind the wall, and the panel on the other side keeps the normal height). Tops (100 m) stay."""
    Po, P = phyrephys.parse(orig), phyrephys.parse(b)
    nb = bytearray(b)
    for mo, m in zip(Po["meshes"], P["meshes"]):
        if not phyrephys.HOMERUN.search(m["name"]):
            continue
        Vo, V = np.asarray(mo["verts"], np.float64), np.asarray(m["verts"], np.float64)
        co, ao = _columns(Vo)
        lo = np.array([Vo[c, 2].min() for c in co])    # Motor Yard: 6.64 m (RF, tall wall) .. 2.68 m (LF)
        cols, ang = _columns(V)
        for c, a in zip(cols, ang):
            orig = float(np.interp(a, ao, lo))
            lows = []
            for wa, wb, new, old, top in walls:
                if not wa - tol <= a <= wb + tol:
                    continue
                # inside a range the trigger's low edge sits just under the NEW wall top: as far under it as the park's
                # own edge sat under its own wall (Motor Yard LF 0.52 m), at most LIP_UNDER, never above the top
                # (Motor Yard RF: the old edge was on the 7 m stand front, above the 3.2 m padded wall)
                low = new - min(max(float(top(a)) - orig, 0.0), LIP_UNDER)
                inner_a = wa > pin_deg and abs(a - wa) <= tol and not _shared(walls, wa)
                inner_b = wb < 90 - pin_deg and abs(a - wb) <= tol and not _shared(walls, wb)
                lows.append(min(orig, low) if inner_a or inner_b else low)
            # a column shared by two ranges takes the lower wall (the taller side's wall stands in front of it)
            want = min(lows) if lows else orig
            k = np.array(c)[V[c, 2] < 50]
            z = V[k, 2]
            span = z.max() - z.min()
            # the lower vertices (lip and panel bottoms) go into a thin band at `want`, order kept, so every panel's
            # low edge follows the wall (Motor Yard's own line has an 8.9 m gap behind its RF ad panel otherwise)
            V[k, 2] = want + (LIP_M * (z - z.min()) / span if span > 1e-6 else 0.0)
        nb[m["vtx_off"]: m["vtx_off"] + 12 * len(V)] = V.astype("<f4").tobytes()
    return bytes(nb)


def edit_physics(b, R, f, walls=None):
    """-> (new bytes, [moved shape names]). Same size, vertices rewritten in place."""
    P = phyrephys.parse(b)
    nb = bytearray(b)
    moved = []
    for m in P["meshes"]:
        nm = m["name"]
        V = np.asarray(m["verts"], np.float64)
        take = bool(phyrephys.HOMERUN.search(nm)) or "FoulPole" in nm
        if not take and not SKIP_NAMES.search(nm) and len(V):
            take = float(in_band(V, R).mean()) >= SHAPE_SHARE   # walls may wrap past the pole (Motor Yard 79-84%)
        if not take:
            continue
        W = _scaled(V, f)
        if walls and not phyrephys.HOMERUN.search(nm) and "FoulPole" not in nm:
            W = _zscale(W, walls)
        nb[m["vtx_off"]: m["vtx_off"] + 12 * len(V)] = W.astype("<f4").tobytes()
        moved.append(nm)
    return bytes(nb), moved


def _chord_err(g, w):
    """E[i, j] (i < j): largest |chord - outline| in metres between grid angles g[i] and g[j], where the chord is the
    straight line (in plan) from the outline point at g[i] to the one at g[j]."""
    n = len(g)
    rad = np.radians(g)
    X, Y = w * np.cos(rad), w * np.sin(rad)
    E = np.full((n, n), np.inf)
    for i in range(n - 1):
        for j in range(i + 1, n):
            k = np.arange(i, j + 1)
            ex, ey = X[j] - X[i], Y[j] - Y[i]
            dx, dy = np.cos(rad[k]), np.sin(rad[k])
            den = dx * ey - dy * ex
            with np.errstate(divide="ignore", invalid="ignore"):
                r = (X[i] * ey - Y[i] * ex) / den
            r = np.where(np.abs(den) > 1e-12, r, w[k])
            E[i, j] = float(np.abs(r - w[k]).max())
    return E


def refit_homerun(b, target, pin_deg=2.0, step=0.5, force=()):
    """profile_ft: the home-run shapes are a few vertical columns joined by flat panels, so scaling per angle keeps
    their straight panels. Re-place each column (all vertices at one angle) at a new angle on the wanted outline,
    same order and counts; the columns near the poles (within pin_deg) keep their angle. Angles are picked so the
    panels (straight chords) follow the outline as closely as possible (minimax). -> (bytes, max chord error ft)."""
    P = phyrephys.parse(b)
    nb = bytearray(b)
    pts = sorted((float(a), float(ft) / FEET) for a, ft in target["profile_ft"])
    want = lambda deg: np.interp(deg, [a for a, _ in pts], [r for _, r in pts])
    worst = 0.0
    for m in P["meshes"]:
        if not phyrephys.HOMERUN.search(m["name"]):
            continue
        V = np.asarray(m["verts"], np.float64)
        deg = np.degrees(np.arctan2(V[:, 1], V[:, 0]))
        r = np.hypot(V[:, 0], V[:, 1])
        order = np.argsort(deg)
        cols, cur = [], [order[0]]
        for a, b_ in zip(order[:-1], order[1:]):
            if deg[b_] - deg[a] > 0.5:
                cols.append(cur); cur = []
            cur.append(b_)
        cols.append(cur)
        ca = np.array([np.median(deg[c]) for c in cols])
        free = [k for k in range(len(cols)) if pin_deg < ca[k] < 90 - pin_deg]
        lo_pin = [k for k in range(len(cols)) if ca[k] <= pin_deg]
        hi_pin = [k for k in range(len(cols)) if ca[k] >= 90 - pin_deg]
        if not lo_pin or not hi_pin or len(lo_pin) + len(free) + len(hi_pin) != len(cols):
            raise ValueError(f"{m['name']}: home-run columns not pinned at both poles ({np.round(ca, 1).tolist()})")
        a0, a1 = ca[lo_pin[-1]], ca[hi_pin[0]]
        g = np.concatenate([[a0], np.arange(math.ceil((a0 + step) / step) * step, a1 - step / 2, step), [a1]])
        fs = sorted({round(F / step) * step for F in force if a0 + step <= F <= a1 - step})
        if fs:
            g = np.unique(np.concatenate([g, fs]))
        E = _chord_err(g, want(g))
        for F in fs:                       # a column must stand at F (e.g. where a tall wall section ends)
            E[np.ix_(g < F - 1e-6, g > F + 1e-6)] = np.inf
        n, K = len(g), len(free)
        # D[j]: best worst-error so far with the latest free column at grid j; back[k][j]: where column k-1 was
        if K:
            D, back = E[0].copy(), []
            for _ in range(K - 1):
                M = np.maximum(D[:, None], E)
                arg = np.argmin(M, axis=0)
                back.append(arg)
                D = M[arg, np.arange(n)]
            M = np.maximum(D, E[:, n - 1])
            j = int(np.argmin(M[:-1]))
            best = float(M[j])
            picks = [j]
            for arg in reversed(back):
                j = int(arg[j]); picks.append(j)
            picks = picks[::-1]
        else:
            best = float(E[0, n - 1])
        if not np.isfinite(best):
            raise ValueError(f"{m['name']} has {K} movable columns, too few for the wall_ft breaks at "
                             f"{', '.join(f'{x:g}' for x in fs)} deg plus the outline: use fewer wall_ft ranges "
                             f"(ranges that meet share one column)")
        new_ang = dict(zip(free, (g[p] for p in picks))) if K else {}
        for k in range(len(cols)):
            na = new_ang.get(k, ca[k])
            for v in cols[k]:
                rr = r[v] * want(na) / r_at_col(r, cols[k])
                V[v, 0], V[v, 1] = rr * math.cos(math.radians(na)), rr * math.sin(math.radians(na))
        nb[m["vtx_off"]: m["vtx_off"] + 12 * len(V)] = V.astype("<f4").tobytes()
        worst = max(worst, best * FEET)
    return bytes(nb), worst


def r_at_col(r, col):
    """A column's reference radius: its most common (median) distance from home."""
    return float(np.median(r[col]))


# ---------------------------------------------------------------- visual
def load_visual(b):
    """Decode StadiumNN.DAE: position blocks, segments (index ranges), instance matrices and bounds."""
    types, cls, mem, s = namespace(b)
    names = [s(c[2]) for c in cls]
    L, _ = lists(b)

    def get(w):
        return [x for x in L if names[x["cid"] - 1] == w][0]

    ib_size, vb_size, _, tex_size = struct.unpack_from("<4I", b, 0x48)
    vb0 = len(b) - tex_size - vb_size
    ib0 = vb0 - ib_size
    db, vs = get("PDataBlock"), get("PVertexStream")
    blocks = []
    for k in range(db["count"]):
        o = db["objects"] + 27 * k
        n = struct.unpack_from("<I", b, o + 4)[0]
        off = struct.unpack_from("<I", b, o + 19)[0]
        blocks.append(dict(count=n, off=off, dtype=b[vs["objects"] + 7 * k + 5], set=b[vs["objects"] + 7 * k + 6]))
    sg = get("PMeshSegment")
    segs = []
    for k in range(sg["count"]):
        o = sg["objects"] + 49 * k
        maxi, icount = struct.unpack_from("<II", b, o + 26)
        ioff = struct.unpack_from("<I", b, o + 41)[0]
        segs.append(dict(maxi=maxi, icount=icount, ioff=ioff))
    wm = get("PWorldMatrix")
    mats = [struct.unpack_from("<12f", b, wm["objects"] + 48 * k) for k in range(wm["count"])]
    bd = get("PMeshInstanceBounds")
    lo, hi = [], []
    for k in range(bd["count"]):
        o = bd["objects"] + 26 * k
        mn, sz = struct.unpack_from("<3f", b, o), struct.unpack_from("<3f", b, o + 13)
        lo.append(mn); hi.append([mn[a] + sz[a] for a in range(3)])
    return dict(vb0=vb0, ib0=ib0, blocks=blocks, segs=segs, mats=mats, blo=np.asarray(lo), bhi=np.asarray(hi))


def _mat(f):
    """PMatrix4x3 packed order -> (R 3x3, t); convention (0,1) proven on Motor Yard (2026-11-25).
    shortcut: the OLD slot order (f11/f4 swapped, see stadiumvis.Visual.matrix): right for walls turned about the
    vertical axis only. Kept so the in-game-proven fence edits stay byte-identical (the correct order would also pull
    Motor Yard's foul-side wall 'WallLow' into the fence band); switch with an in-game check of the fence mods."""
    R = np.array([[f[3], f[0], f[11]], [f[7], f[1], f[5]], [f[4], f[2], f[6]]], np.float64)
    return R, np.array(f[8:11], np.float64)


def _components(n, idx):
    par = np.arange(n)

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a

    for t in range(0, len(idx) - 2, 3):
        a = find(idx[t])
        par[find(idx[t + 1])] = a
        par[find(idx[t + 2])] = a
    roots = np.array([find(i) for i in range(n)])
    return [np.flatnonzero(roots == r) for r in np.unique(roots)]


def edit_visual(b, R, f, walls=None):
    """-> (new bytes, moved vertex count, list of moved world points before/after for checks)."""
    V = load_visual(b)
    nb = bytearray(b)
    by_count = {}
    for sg in V["segs"]:
        by_count.setdefault(sg["maxi"] + 1, []).append(sg)
    idx_cache = {}
    moved, before, after = 0, [], []
    for bl in V["blocks"]:
        if bl["dtype"] != 2 or bl["set"] != 0 or not bl["count"]:
            continue
        o = V["vb0"] + bl["off"]
        P = np.frombuffer(b, "<f4", 3 * bl["count"], o).reshape(-1, 3).astype(np.float64)
        lo, hi = P.min(0), P.max(0)
        fit = np.all((V["blo"] - 0.02 <= lo) & (hi <= V["bhi"] + 0.02), axis=1)
        if not fit.any():
            continue
        slack = ((V["bhi"] - V["blo"]) - (hi - lo)).sum(1)
        j = int(np.flatnonzero(fit)[np.argmin(slack[fit])])
        Rm, t = _mat(V["mats"][j])
        if abs(np.linalg.det(Rm)) < 1e-9:          # degenerate placement (zero-scaled instance): leave it alone
            continue
        W = P @ Rm.T + t
        ok = in_band(W, R)
        if not ok.any():
            continue
        n = len(P)
        sel = None
        for sg in by_count.get(n, []):
            if sg["ioff"] not in idx_cache:
                idx_cache[sg["ioff"]] = np.frombuffer(b, "<u2", sg["icount"], V["ib0"] + sg["ioff"])
            s_ = set()
            for comp in _components(n, idx_cache[sg["ioff"]]):
                if ok[comp].all():
                    s_.update(comp.tolist())
            sel = s_ if sel is None else (sel & s_)
        if not sel:
            continue
        sel = np.fromiter(sel, int)
        W2 = W.copy()
        W2[sel] = _zscale(_scaled(W[sel], f), walls)
        local = (W2 - t) @ np.linalg.inv(Rm).T
        nb[o: o + 12 * n] = local.astype("<f4").tobytes()
        moved += len(sel)
        before.append(W[sel]); after.append(W2[sel])
    return bytes(nb), moved, (np.concatenate(before) if before else np.zeros((0, 3)),
                              np.concatenate(after) if after else np.zeros((0, 3)))


# ---------------------------------------------------------------- one physics shape
HIDE_DROP_M = 500.0                 # a hidden shape keeps its geometry, this far under the park


def edit_physics_shape(b, name, P=None, T=None, hide=False, cut=None):
    """Replace (P world metres (n,3), T (m,3)) or hide one collision shape, in place (same cluster size): the shape
    keeps its vertex and index counts, the new geometry must fit (unused vertices = copies of vertex 0, unused
    triangles = copies of triangle 0). hide: every vertex drops HIDE_DROP_M (no degenerate triangles).
    -> (bytes, report)."""
    Pp = phyrephys.parse(b)
    hits = [m for m in Pp["meshes"] if m["name"] == name]
    if len(hits) != 1:
        raise ValueError(f"physics shape {name!r} found {len(hits)} times")
    m = hits[0]
    nv, ni = m["count"], len(m["indices"])
    nb = bytearray(b)
    if cut is not None:
        from .stadiumvis import in_region
        V = np.asarray(m["verts"], np.float64)
        I = np.asarray(m["indices"], np.int64).reshape(-1, 3)
        gone = in_region(V[I].mean(1), cut)
        if gone.all():
            raise ValueError(f"{name}: the cut region holds the whole shape (use hide)")
        I[gone] = I[np.flatnonzero(~gone)[0]]          # cut triangles become copies of a kept one
        nb[m["idx_off"]: m["idx_off"] + I.size * (2 if m["idx_fmt"] == "H" else 4)] = I.reshape(-1).astype(
            "<u2" if m["idx_fmt"] == "H" else "<u4").tobytes()
        return bytes(nb), dict(shape=name, hidden=False, cut=(int(gone.sum()), len(I)))
    if hide:
        V = np.asarray(m["verts"], np.float64)
        V[:, 2] -= HIDE_DROP_M
        nb[m["vtx_off"]: m["vtx_off"] + 12 * nv] = V.astype("<f4").tobytes()
        return bytes(nb), dict(shape=name, hidden=True, vertices=nv, triangles=ni // 3)
    P = np.asarray(P, np.float64)
    T = np.asarray(T, np.int64).reshape(-1, 3)
    if len(P) > nv or 3 * len(T) > ni:
        raise ValueError(f"{name}: new shape has {len(P)} vertices / {len(T)} triangles, room for {nv} / {ni // 3}")
    if T.min() < 0 or T.max() >= len(P):
        raise ValueError(f"{name}: triangle index out of range")
    V = np.concatenate([P, np.repeat(P[:1], nv - len(P), 0)])
    I = np.concatenate([T, np.repeat(T[:1], ni // 3 - len(T), 0)]).reshape(-1)
    if m["idx_fmt"] == "H" and nv > 65535:
        raise ValueError(f"{name}: too many vertices for 16-bit indices")
    nb[m["vtx_off"]: m["vtx_off"] + 12 * nv] = V.astype("<f4").tobytes()
    nb[m["idx_off"]: m["idx_off"] + ni * (2 if m["idx_fmt"] == "H" else 4)] = I.astype(
        "<u2" if m["idx_fmt"] == "H" else "<u4").tobytes()
    return bytes(nb), dict(shape=name, hidden=False, vertices=(len(P), nv), triangles=(len(T), ni // 3))


# ---------------------------------------------------------------- whole park
def cluster_names(stadium, names):
    """-> (physics, physics duplicate, visual) asset names among `names` (asset names of the park's archive)."""
    def one(suffix):
        hits = [n for n in names if n.endswith(suffix)]
        return hits[0] if len(hits) == 1 else None
    phys, dup = one(f"/{stadium}_Physics.DAE"), one(f"/{stadium}_Physics_Duplicate.DAE")
    vis = one(f"/{stadium}.DAE") or one(f"/{stadium}.agx")   # park 23 keeps its visual model in an .agx
    return phys, dup, vis


def edit_park(phys_b, dup_b, vis_b, target):
    """target as in the op. -> dict(phys=bytes, dup=bytes|None, vis=bytes|None, before/after ft, stats)."""
    P0 = phyrephys.parse(phys_b)
    R = profile(P0)
    walls = wall_ranges(target, P0, R)
    # a column on each inner end of a wall range, plus one STEP_IN inside it (raised), so the home-run trigger steps
    # up there instead of sloping across a whole panel
    # where two ranges meet, one shared column is enough (Motor Yard's line has only 5 free columns)
    force = sorted({x for a, b, *_ in walls
                    for x in ((a,) + (() if _shared(walls, a) else (a + STEP_IN,)) if a > 2 else ())
                    + ((b,) + (() if _shared(walls, b) else (b - STEP_IN,)) if b < 88 else ())})
    f = factor_fn(R, target)
    p2, moved_p = edit_physics(phys_b, R, f, walls)
    if "distances_ft" in target:
        # long HR-line triangles span several angles, so the line at an anchor moves a little less or more than
        # its factor: measure and correct the anchor factors (converges in 2-3 rounds, physics only, ms each)
        want = {k: float(v) for k, v in target["distances_ft"].items()}
        cur = distances_ft(R)
        ys = {k: want[k] / cur[k] for k, _ in ANCHORS}
        xs = [a for _, a in ANCHORS]
        for _ in range(6):
            got = distances_ft(profile(phyrephys.parse(p2)))
            if all(abs(got[k] - want[k]) < 0.5 for k in want):
                break
            ys = {k: ys[k] * want[k] / got[k] for k in ys}
            f = (lambda yv: (lambda deg: np.interp(np.clip(deg, 0, 90), xs, yv)))([ys[k] for k, _ in ANCHORS])
            p2, moved_p = edit_physics(phys_b, R, f, walls)
    hr_err = None
    if "profile_ft" in target:
        # the home-run panels can only bend at their columns: fit them first, then move the walls (physics and
        # visible) onto the fitted line, so the wall you see and the home-run line agree everywhere
        p2, hr_err = refit_homerun(phys_b, target, force=force)
        grid = np.arange(len(R)) * STEP
        k = profile(phyrephys.parse(p2)) / R
        f = (lambda kk: (lambda deg: np.interp(np.clip(deg, 0, 90), grid, kk)))(k)
        p2, moved_p = edit_physics(phys_b, R, f, walls)
        p2, _ = refit_homerun(p2, target, force=force)
    d2, moved_d = edit_physics(dup_b, R, f, walls) if dup_b else (None, [])
    if "profile_ft" in target and d2 is not None:
        d2, _ = refit_homerun(d2, target, force=force)
    if walls or "profile_ft" in target:
        p2 = set_homerun_lows(p2, phys_b, walls)
        d2 = set_homerun_lows(d2, dup_b, walls) if d2 is not None else None
    v2, moved_v, (wb, wa) = edit_visual(vis_b, R, f, walls) if vis_b else (None, 0, (None, None))
    R2 = profile(phyrephys.parse(p2))
    after = distances_ft(R2)
    return dict(phys=p2, dup=d2, vis=v2, before=distances_ft(R), after=after, R_after=R2, hr_chord_err_ft=hr_err, walls=walls, shapes=moved_p, dup_shapes=moved_d,
                vis_vertices=moved_v, vis_before=wb, vis_after=wa, R=R)


def coverage(vis_after):
    """Share of the outfield (0-90 deg, 2-degree bins) where visible wall pieces were moved."""
    if vis_after is None or not len(vis_after):
        return 0.0
    deg = np.degrees(np.arctan2(vis_after[:, 1], vis_after[:, 0]))
    return float(np.isin(np.arange(0, 90, 2), np.unique(np.clip(deg, 0, 89.9) // 2 * 2)).mean())
