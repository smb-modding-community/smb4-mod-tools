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
