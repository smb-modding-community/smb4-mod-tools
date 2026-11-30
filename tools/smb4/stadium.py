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
linear in angle between them.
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


def factor_fn(R, target):
    """-> f(deg array) -> scale factor. target: {"scale": k} | {"distances_ft": {...}}."""
    if "scale" in target:
        k = float(target["scale"])
        return lambda deg: np.full(np.shape(deg), k)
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


def edit_physics(b, R, f):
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
        nb[m["vtx_off"]: m["vtx_off"] + 12 * len(V)] = _scaled(V, f).astype("<f4").tobytes()
        moved.append(nm)
    return bytes(nb), moved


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
    """PMatrix4x3 packed order -> (R 3x3, t); convention (0,1) proven on Motor Yard (2026-11-25)."""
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


def edit_visual(b, R, f):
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
        W2[sel] = _scaled(W[sel], f)
        local = (W2 - t) @ np.linalg.inv(Rm).T
        nb[o: o + 12 * n] = local.astype("<f4").tobytes()
        moved += len(sel)
        before.append(W[sel]); after.append(W2[sel])
    return bytes(nb), moved, (np.concatenate(before) if before else np.zeros((0, 3)),
                              np.concatenate(after) if after else np.zeros((0, 3)))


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
    R = profile(phyrephys.parse(phys_b))
    f = factor_fn(R, target)
    p2, moved_p = edit_physics(phys_b, R, f)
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
            p2, moved_p = edit_physics(phys_b, R, f)
    d2, moved_d = edit_physics(dup_b, R, f) if dup_b else (None, [])
    v2, moved_v, (wb, wa) = edit_visual(vis_b, R, f) if vis_b else (None, 0, (None, None))
    after = distances_ft(profile(phyrephys.parse(p2)))
    return dict(phys=p2, dup=d2, vis=v2, before=distances_ft(R), after=after, shapes=moved_p, dup_shapes=moved_d,
                vis_vertices=moved_v, vis_before=wb, vis_after=wa, R=R)


def coverage(vis_after):
    """Share of the outfield (0-90 deg, 2-degree bins) where visible wall pieces were moved."""
    if vis_after is None or not len(vis_after):
        return 0.0
    deg = np.degrees(np.arctan2(vis_after[:, 1], vis_after[:, 0]))
    return float(np.isin(np.arange(0, 90, 2), np.unique(np.clip(deg, 0, 89.9) // 2 * 2)).mean())
