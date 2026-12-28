# The pro guards (gear styles srz, srz2; smb4/guardshape.py). Loaded into run.py: test, need_game, smb4, os are its names.

@test
def pro_guards_every_file():
    # every style written into the game's own part file: same size and tables, real numbers, bones it already has, every point
    # on the area of one of the style's own parts, faces that agree with their normals. Two of the 14 files per style, both
    # sides and sexes (Female_Beefy has the smallest middle detail level); all of them: lab/gear/guard_poke.py
    import phyretex
    from smb4 import gearlook as GL, gearshape as GS, guardshape as G
    import numpy as np
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    for piece, style in (('elbow_guard', 'srz'), ('elbow_guard', 'srz2'), ('ankle_guard', 'srz')):
        own, files = GL.parts(piece, style), GS.files(piece, style)
        areas = [G.AREAS[piece][k] for k in own]
        assert len(files) == 14 and {'cover', 'panel', 'edge', 'straps', 'tabs', 'pad'} <= set(own)
        for i, a in enumerate(areas):                                     # a colour is painted 6 of 1024 dots past its area
            for b in areas[i + 1:]:
                assert a[0] - .0117 > b[1] or b[0] - .0117 > a[1] or a[2] - .0117 > b[3] or b[2] - .0117 > a[3], (piece, a, b)
        for f in [f for f in files if any(x in f for x in ('Female_Beefy_', 'Male_Average_')) and ('Beefy' in f) == ('_Left.' in f)]:
            old = phyretex.inflate(open(os.path.join(A, f), 'rb').read())
            new = GS.restyle(old, style, f)
            assert len(new) == len(old) and GS._levels(new) == GS._levels(old), f
            for k, (n, icount, ioff, at) in enumerate(GS._levels(new)):
                get = lambda b, k, t, c: np.frombuffer(b, t, c * n, at[k]).reshape(-1, c).astype(float)
                p, nn, uv, w = get(new, 0, '<f4', 3), get(new, 1, '<f2', 4)[:, :3], get(new, 2, '<f2', 4)[:, :2], get(new, 4, '<f4', 4)
                tri = np.frombuffer(new, '<u2', icount, ioff).reshape(-1, 3)
                assert np.isfinite(p).all() and np.isfinite(nn).all() and tri.max() < n and np.abs(w.sum(1) - 1).max() < 1e-4, (f, k)
                assert np.abs(np.linalg.norm(nn, axis=1) - 1).max() < .01 and get(new, 5, 'u1', 4).max() <= get(old, 5, 'u1', 4).max(), (f, k)
                face = np.cross(p[tri[:, 1]] - p[tri[:, 0]], p[tri[:, 2]] - p[tri[:, 0]])
                assert ((face * nn[tri].mean(1)).sum(1) > -1e-9).mean() > .97, (f, k)
                assert np.any([(uv[:, 0] > a - .001) & (uv[:, 0] < b + .001) & (uv[:, 1] > c - .001) & (uv[:, 1] < d + .001) for a, b, c, d in areas], 0).all(), (f, k)
                q = get(old, 0, '<f4', 3)
                more = .065 if piece == 'elbow_guard' else .025           # the elbow guards reach higher up, over the jersey sleeve
                assert (p.min(0) > q.min(0) - more).all() and (p.max(0) < q.max(0) + more).all(), (f, k)
                assert k or len(np.unique(p, axis=0)) > 600, f


@test
def pro_guards_fit_the_body():
    # looking out from the middle of the arm or shin: wherever there is guard, it is outside the skin or the trousers
    from smb4 import gear3d, guardshape as G
    import numpy as np
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    for piece, style, body, side in (('elbow_guard', 'srz', 'Male_Beefy', 'Right'), ('elbow_guard', 'srz2', 'Female_Petite', 'Left'),
                                     ('elbow_guard', 'srz2', 'Male_Average', 'Left'), ('ankle_guard', 'srz', 'Male_Beefy', 'Right'), ('ankle_guard', 'srz', 'Female_Petite', 'Left')):
        b, s = f'Player_{body}', 1 if side == 'Left' else -1
        P, _, T = gear3d._mesh(f'{b}_{G.FILES[piece]}_{side}', A)
        if piece == 'elbow_guard':
            limb, skin = G._Limb(np.float64(P), T, (.86 * s, -.51, 0), (0, 0, -1), s), f'{b}_Arm_{side}'
        else:
            limb, skin = G._leg_limbs(np.float64(P), np.asarray(T), s)[0], f'{b}_Pants_BootCut_WithGuard_{side}'
        Q = np.float64(gear3d._mesh(skin, A)[0])
        f = (Q @ limb.axis - limb.s0) / limb.len
        out = Q - limb.middle(f)
        r = np.linalg.norm(out, axis=1)
        near = (f > .16) & (f < .97) & (r < limb.radius(f, np.degrees(np.arctan2(out @ limb.side, out @ limb.front))) + .03)
        assert near.sum() > 80, (body, near.sum())
        for k, (p, _, _, tri, _) in enumerate(G.build(piece, style, body, side, A)[:2]):
            last = G._hits(p, tri, limb.middle(f[near]), out[near] / r[near][:, None])[1]
            on = ~np.isnan(last)
            assert on.mean() > .3 and np.percentile((last - r[near])[on], 2) > -.0015, (piece, style, body, k, on.mean(), np.percentile((last - r[near])[on], 2))


@test
def pro_guards_shape():
    # the elbow guards have the outline of the real ones on every body: at least 1.5 times as tall as wide, the top's two corners
    # above its middle, full depth above and a slant to the tip below, over the jersey sleeve; the file gets the same shape as
    # the tool shows, and without the sleeve's file there still is a shape
    import phyretex
    from smb4 import gear3d, gearshape as GS, guardshape as G
    import numpy as np
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    room = [(1347, 1652), (884, 988), (543, 548)]                             # the smallest files
    for body in (b[7:] for b in GS.BODIES):
        name = f'Player_{body}_ElbowGuard_Left'
        P, _, T = gear3d._mesh(name, A)
        limb = G._Limb(np.float64(P), np.asarray(T), (.86, -.51, 0), (0, 0, -1), 1)
        for style in ('srz', 'srz2'):
            sizes = G.build('elbow_guard', style, body, 'Left', A)
            assert all(len(x[0]) <= n and len(x[3]) <= t for x, (n, t) in zip(sizes, room)), (body, style)
            p, _, uv = sizes[0][:3]
            on = lambda *names: p[np.any([(uv[:, 0] > a - .001) & (uv[:, 0] < b + .001) & (uv[:, 1] > c - .001) & (uv[:, 1] < d + .001)
                                          for a, b, c, d in (G.AREAS['elbow_guard'][k] for k in names)], 0)]
            q = on('cover', 'panel', 'lower')
            wide, tall = np.ptp(q @ limb.side), np.ptp(q @ limb.axis)
            assert tall > 1.5 * wide, (body, style, tall / wide)
            q = on('cover', 'panel')                                          # the shell: x across, y down, z away from the arm's middle
            x, y, z = q @ limb.side, q @ limb.axis, q @ limb.front
            x, y, tall = x - (x.min() + x.max()) / 2, y - y.min(), np.ptp(y)
            z, deep = z - z.min(), np.ptp(z)
            left, mid, right = (y[m].min() for m in (x < -.35 * wide, np.abs(x) < .1 * wide, x > .35 * wide))
            assert .05 * tall < mid - max(left, right) < .13 * tall, (body, style, left, mid, right)
            rear = lambda lo, hi: z[(y > lo * tall) & (y < hi * tall)].min() / deep
            assert rear(.2, .4) < .12 and rear(.9, 1) > rear(.65, .75) + .1 > .3, (body, style, rear(.2, .4), rear(.65, .75), rear(.9, 1))
    f = GS.files('elbow_guard', 'srz')
    f = next(x for x in f if 'Male_Average_ElbowGuard_Left' in x and 'Female' not in x)
    new = GS.restyle(phyretex.inflate(open(os.path.join(A, f), 'rb').read()), 'srz', f)
    n, _, _, at = GS._levels(new)[0]
    want = G.build('elbow_guard', 'srz', 'Male_Average', 'Left', A)[0][0]
    got = np.frombuffer(new, '<f4', 3 * n, at[0]).reshape(-1, 3)[:len(want)]
    assert np.abs(np.c_[got[:, 0], got[:, 2], -got[:, 1]] - want).max() < 1e-4
    P, _, T = gear3d._mesh('Player_Male_Average_ElbowGuard_Left', A)
    bare = G.shapes('elbow_guard', P, T, 'Left', 'No_Such_Body', 'srz', A)
    assert all(np.isfinite(x[0]).all() for x in bare) and np.abs(bare[0][0] - want).max() > .005


@test
def pro_elbow_guard_stays_stiff():
    # the one-piece elbow guard is one hard piece: in every file and size all its points follow the same bones by the same share,
    # the forearm's bones by next to nothing (under 2%), so it can't bend with the elbow (seen in game 2026-12-28, before the fix)
    import phyretex
    from smb4 import gearshape as GS
    import numpy as np
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    for f in GS.files('elbow_guard', 'srz'):
        old = phyretex.inflate(open(os.path.join(A, f), 'rb').read())
        new = GS.restyle(old, 'srz', f)
        axis = np.float64([.86 if '_Left.' in f else -.86, 0, -.51])                         # down the arm, in the file's own frame
        for k, (n, _, _, at) in enumerate(GS._levels(new)):
            get = lambda b, i, t, c: np.frombuffer(b, t, c * n, at[i]).reshape(-1, c)
            w, bones = get(new, 4, '<f4', 4), get(new, 5, 'u1', 4)
            assert np.ptp(w, 0).max() < 1e-6 and np.ptp(bones, 0).max() == 0, (f, k, 'bends')
            s = get(old, 0, '<f4', 3) @ axis
            far = s > s.min() + .9 * np.ptp(s)                                               # the wrist end of the game's guard
            forearm = set(get(old, 5, 'u1', 4)[far][get(old, 4, '<f4', 4)[far] > .3].tolist())
            assert forearm and w[0][np.isin(bones[0], list(forearm))].sum() < .02, (f, k, 'follows the forearm')


def _posed(p, foot, toe, up, toes):
    """Points (gear3d frame, left leg) as the game bends them: the foot turned `up` degrees at the ankle, the toes `toes` more; foot, toe
    = how much each point goes with those bones, the rest stays with the shin. The joints are read from the game's own skeleton."""
    import numpy as np
    ankle, ball = np.float64([.124, .080, -.093]), np.float64([.150, .029, .004])
    turn = lambda q, c, d: (q - c) @ np.float64([[1, 0, 0], [0, np.cos(d), -np.sin(d)], [0, np.sin(d), np.cos(d)]]) + c
    f = turn(p, ankle, np.radians(up))
    t = turn(turn(p, ball, np.radians(toes)), ankle, np.radians(up))
    return p + (f - p) * foot[:, None] + (t - p) * toe[:, None]


@test
def pro_leg_guard_clears_the_shoes():
    # none of the game's shoes comes through the leg guard's foot piece, on any body, flat or bent (seen in game 2026-12-28, before the fix):
    # looking down on the instep, the piece is above every shoe point under it
    import phyretex
    from smb4 import gear3d, gearuv, gearshape as GS, guardshape as G
    from smb4.partmesh import Part
    import numpy as np
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    a, b, c, d = G.AREAS['ankle_guard']['foot']
    name = lambda x: x.decode('latin1') if isinstance(x, bytes) else x

    def share(l, bone):
        return l.W[:, [i for i, x in enumerate(l.bones) if name(x) == bone]].sum(1)
    shoes = {}
    for sex in ('Male', 'Female'):
        for cut in G.CLEATS:
            l = Part(bytes(gear3d._part(gearuv.BODY + f'Player_{sex}_Cleats_{cut}.DAE', A))).levels[0]
            k = np.unique(l.T[(l.P[l.T][:, :, 0] > 0).all(1)])
            k = k[(l.P[k, 1] > .05) & (l.P[k, 2] > -.06)]
            shoes[sex, cut] = l.P[k], share(l, 'LFoot')[k], share(l, 'LToe')[k]
    down = np.float64([0, .72, .69]) / np.hypot(.72, .69)                                   # the instep's own way out, and two ways along it
    x, y = np.float64([1, 0, 0]), np.cross(down, [1, 0, 0])
    for f in [n for n in GS.files('ankle_guard', 'srz') if '_Left.' in n]:
        part = Part(GS.restyle(phyretex.inflate(open(os.path.join(A, f), 'rb').read()), 'srz', f))
        for k, l in enumerate(part.levels[:2]):
            on = (l.UV[:, 0] > a - .001) & (l.UV[:, 0] < b + .001) & (l.UV[:, 1] > c - .001) & (l.UV[:, 1] < d + .001)
            T = l.T[on[l.T].all(1)]
            assert len(T) > 20, (f, k)
            for up, toes in ((0, 0), (-35, 0), (-20, 40), (0, 30), (25, 0)):
                P = _posed(l.P, share(l, 'LFoot'), share(l, 'LToe'), up, toes)
                t = np.radians(-up - toes / 2)                                             # look along the piece as it stands now
                out, along = down * np.cos(t) - y * np.sin(t), y * np.cos(t) + down * np.sin(t)
                p, h = np.c_[P @ x, P @ along], P @ out
                for cut in G.CLEATS:
                    q = _posed(*shoes['Female' if 'Female' in f else 'Male', cut], up, toes)
                    q, z = np.c_[q @ x, q @ along], q @ out
                    top = np.full(len(q), -9.)                                             # the piece's highest place over each shoe point
                    for i in T:
                        e, g, r = p[i[1]] - p[i[0]], p[i[2]] - p[i[0]], q - p[i[0]]
                        area = e[0] * g[1] - e[1] * g[0]
                        if abs(area) < 1e-10:
                            continue
                        u, v = (r[:, 0] * g[1] - r[:, 1] * g[0]) / area, (e[0] * r[:, 1] - e[1] * r[:, 0]) / area
                        m = (u >= 0) & (v >= 0) & (u + v <= 1)
                        top[m] = np.maximum(top[m], (h[i[0]] + u * (h[i[1]] - h[i[0]]) + v * (h[i[2]] - h[i[0]]))[m])
                    high = (z - top)[top > -9].max()
                    assert high < .0005, (f[43:], k, cut, up, toes, f'{high * 1000:.1f} mm')
