"""Clothing looks: resizable player part files, short pants, waistband (loaded by run.py)."""


@test
def part_files_can_grow():
    # a player part read into levels and written back is the same shape; a cut keeps the rest untouched; a level that needs
    # more room grows and its counts, both buffers and their copies at the end of the file still agree
    import struct
    import numpy as np
    from smb4 import clusterwrite as W, gear3d, partmesh as PM
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    read = lambda n: gear3d._part(f'characters/baseball/{n}.DAE', A)
    for n in ('Bodies/export/meshes/Player_Male_Average_Pants_KneeCut', 'Bodies/export/meshes/Player_Male_Average_Jersey_Classic',
              'Bodies/export/meshes/Player_Female_Beefy_Pants_BootCut', 'Heads/export/Head_Male_02'):
        b = read(n)
        a, c = PM.Part(b), PM.Part(s := PM.Part(b).save())
        assert len(b) == len(s) and [l.bones for l in a.levels] == [l.bones for l in c.levels] and a.levels[0].bones[0] in ('Pelvis', 'Spine3'), n
        for x, y in zip(a.levels, c.levels):
            X, Y = (np.c_[l.P, l.N, l.UV, l.W][l.T] for l in (x, y))
            assert len(x.T) - len(y.T) < 40 and (len(X) != len(Y) or np.abs(X - Y).max() < 2e-3), n
        p = PM.Part(b)
        l = p.levels[0]
        mid = l.P[:, 1].mean()
        cut = l.clip(lambda P: P[:, 1] - mid)
        assert cut and l.P[np.unique(l.T), 1].min() > mid - 1e-5
        a.levels[0].add(np.random.default_rng(1).random((3000, 3)), np.tile([0, 0, 1.], (3000, 1)), np.zeros((3000, 2)), np.arange(3000).reshape(-1, 3))
        d = W.decode(g := a.save())
        assert len(g) > len(b) and W.write(d, reuse_tables=True) == g
        li = {x.class_name: i for i, x in enumerate(d.lists)}
        cpu, idx = (d.lists[li[k]] for k in ('CPUDataBlock', 'CPUDataMeshDatablock'))
        size = sum(struct.unpack_from('<I', cpu.objects, 9 * k)[0] for k in range(cpu.count))
        assert size == len(cpu.arrays) == d.header[19] and d.gpu.endswith(bytes(cpu.arrays)), n
        assert abs(d.header[18] - len(idx.arrays)) < 8 and 0 <= len(np.unique(a.levels[0].T)) - PM.Part(g).levels[0].room < 40, n


class _Build:
    """Just enough of the mod manager for clothes.apply: reads the install, keeps the new files."""
    def __init__(self):
        from smb4.modmgr import Manager
        need_game()
        self.assets, self.state, self.lines = os.path.join(smb4.GAME, 'D3D12', 'assets'), {'added': {}}, []
        self.original_path, self.say, self._cancel_point = stock_file, self.lines.append, lambda: None
        self._pixels = lambda *a: Manager._pixels(self, *a)
        self._new_file = lambda new, mid: Manager._new_file(self, new, mid)
        self.game, self._who = lambda rel: os.path.join(self.assets, rel), Manager._who

    def rules(self, ops, keep):
        """(files added, the rules, words(option values), shown(who, part of a file name) -> files the game picks) for clothes
        ops. keep: the files to look at (regex)."""
        import re
        from smb4 import charrules as R, clothes as C, clusterwrite as W
        from smb4.charmac import CharMac
        with open(lab('lab/structure/Characters.mac.phyre'), 'rb') as f:
            d, added = W.decode(f.read()), {}
        opt, name = R.options(d), R._strings(d, R._list(d, 'Option'), 5)
        C.apply(self, d, [('t', x) for x in ops], added)
        rules = [r for r in CharMac(W.write(d)).rules() if re.search(keep, r['extra'])]
        for r in rules:                                           # 'state:' leaves say what must NOT be so
            s = re.sub(r'(state:)?(\w+)=([^\s()]+)', lambda m: f' (w.get("{m[2]}") {"!=" if m[1] else "=="} "{m[3]}") ', r['condition'])
            r['holds'] = eval('lambda w: ' + s.replace('ALWAYS', 'True').replace('AND', 'and').replace('OR', 'or').replace('NOT', 'not '))
        words = lambda u: {c: name[opt[c, v]] for c, v in u.items()}
        return added, rules, words, lambda who, key: [r['extra'].rsplit('/', 1)[-1] for r in rules if key in r['extra'] and r['holds'](who)]


_TEAM = dict(JerseyStyle=0, PantPattern=0, SockPattern=3, Stirrups=0)


@test
def clothes_pants_rules():
    # short pants + waistband: everybody gets exactly one pair of pants and (short ones) the tall sock whatever their pants
    # length; the player with looks of his own gets those, another team the game's own; compression wear in the uniform's sock
    # colour or a picked one; real Characters.mac
    import re
    from smb4 import clothes as C
    keep, C.BODIES = C.BODIES, ('Male_Average', 'Female_Beefy')
    try:
        one = dict(_TEAM, Gender=0, HeadShape=25, HairStyle=18, FacialHairStyle=2, Body=4)
        op = lambda piece, style, u, **c: {'op': 'clothes', 'piece': piece, 'style': style, 'colours': c, 'uniform': u}
        ops = [op('pants', 'short', _TEAM), op('waistband', 'elastic', _TEAM, stripe1='#FF0000'), op('pants', 'game', one)]
        added, rules, words, shows = _Build().rules(ops, r'Player_\w+_(Pants|Socks|[PS][0-9A-F]{4})_\w+\.DAE|/maps/Pants_|SkinColor')
        away = dict(_TEAM, JerseyStyle=1)
        comp = _Build().rules([op('pants', 'short_tights', _TEAM), op('pants', 'short_tights', away, under='#101010')], r'/maps/Pants_|SkinColor|SockBody')
    finally:
        C.BODIES = keep
    base = dict(PlayerState='Offense_Batting', AnkleGuard='No', IsMapBakedown='False')
    for u, pics, own in ((_TEAM, ['Under'], 1), (away, ['Under'], 0)):
        w = dict(base, **comp[2](dict(one, **u)), PantLength='ShinCut')
        assert sorted(re.search(r'_(Skin|Under|Band)', f)[1] for f in comp[3](w, '/maps/Pants_')) == pics, u
        cols = [r for r in comp[1] if r['name'] == 'Pants' and r['extra'] == 'SockBody' and r['holds'](w)]
        assert len(cols) == 2 * own, (u, cols)
    me, rival = dict(base, **words(one)), dict(base, **words(dict(one, SockPattern=0)))
    mate = dict(me, **words(dict(HairStyle=2)))
    for length in C.LENGTHS:
        for body in ('MaleAverage', 'FemaleBeefy'):
            shown = {}
            for k, w in dict(me=me, mate=mate, rival=rival).items():
                w = dict(w, PantLength=length, Body=body if k != 'me' else 'MaleAverage')
                pants, socks = ([f for f in shows(w, 'Player_') if re.search(rf'_({x}|{x[0]}[0-9A-F]{{4}})_\w+\.DAE', f)] for x in ('Pants', 'Socks'))
                assert len(pants) == 1 and len(socks) == (length != 'BootCut' or k == 'mate'), (k, length, pants, socks)
                shown[k] = pants[0], (socks or [''])[0], shows(w, '/maps/Pants_')
            assert '_Pants_' + length in shown['rival'][0] and '_Pants_' not in shown['mate'][0] and '_Pants_' not in shown['me'][0]
            assert '_Socks_KneeCut' not in shown['mate'][1] and shown['mate'][1].endswith('_KneeCut.DAE.mt.stream') and shown['me'][0] != shown['mate'][0]
            assert (length == 'BootCut') == (shown['rival'][1] == shown['me'][1] == '')        # the player alone: the game's socks
            assert [len(shown[k][2]) for k in ('me', 'mate', 'rival')] == [1, 2, 0], shown     # band; knee mask + band
            # while the game bakes a player's picture every shape counts as shown: still only his own length's pictures
            assert shows(dict(mate, PantLength=length, Body=body, IsMapBakedown='True'), '/maps/Pants_') == shown['mate'][2]
    catcher = dict(mate, PantLength='BootCut', PlayerState='Defense', FieldingPosition='C', Body='MaleAverage')
    assert len([f for f in shows(catcher, 'Player_') if re.search('_S[0-9A-F]{4}_KneeCut', f)]) == 1
    assert sum('SkinColor' in str(r) and 'Pants' in str(r) for r in rules) == 2 and len(added) > 20


@test
def clothes_ops_and_shapes():
    # the window's records and the mod's steps say the same; every pair of pants is cut above the knee with a bare knee below,
    # sewn cloth moves with the leg, no buckle left; wrong steps are refused
    import numpy as np
    from smb4 import clothes as C, partmesh as PM
    from smb4.modmgr import looks_only
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    who = {'name': 'Al', 'values': dict(Gender=0, HeadShape=1, HairStyle=1, FacialHairStyle=0, Body=4)}
    for rec in ({'piece': 'waistband', 'style': 'elastic', 'colours': {'band': '#112233'}}, {'piece': 'pants', 'style': 'game', 'colours': {}},
                {'piece': 'pants', 'style': 'short_tights', 'colours': {'under': '#112233'}}):
        rec = dict(rec, n=1, target={'team': 'Moose', 'uniforms': [{'name': 'Home', 'values': _TEAM}], 'player': who})
        o = C.ops(rec)
        assert C.records(o) == [rec] and not any(C.check(x) for x in o) and looks_only({'ops': o})
        assert C.check(dict(o[0], style='x')) and C.check(dict(o[0], colours={'band': 'red'})) and C.check(dict(o[0], piece='hat'))
    import phyretex
    read = lambda rel: phyretex.to_image(phyretex.parse(phyretex.inflate(open(stock_file(rel), 'rb').read())))
    for piece, style in (('pants', 'short'), ('pants', 'short_tights'), ('waistband', 'elastic'), ('neck', 'turtle'), ('necklace', 'pearls'), ('necklace', 'chain_under'), ('jersey', 'open')):      # the 3D view
        for t in (None, {'team': 'x', 'uniforms': [], 'player': {'name': 'B', 'values': dict(who['values'], Gender=1, Body=1)}}):
            rec = {'piece': piece, 'style': style, 'colours': {}, 'target': t}
            [(pos, uv, tri)], (around, at) = C.places(rec, A)
            pic = np.asarray(C.picture(rec, read, 512))
            q = (np.c_[uv[:, 0], uv[:, 1]][tri[-1]].mean(0) * 511).astype(int)
            assert len(tri) > 100 and at.max() < len(around) and pic[q[1], q[0]].max() > 25 and pic.shape == (512, 512, 3), piece
    for body, length in (('Male_Average', 'BootCut'), ('Male_Beefy', 'ShinCut'), ('Female_Athletic', 'KneeCut')):
        stock = C._part(f'Player_{body}_Pants_{length}', A)
        p = C._part(f'Player_{body}_Pants_{length}', A)
        C.shorten(p, body, 'short', A)
        C.waistband(p)
        got = PM.Part(p.save())
        for l, s in zip(got.levels, stock.levels):
            P, W_ = l.P[np.unique(l.T)], l.W[np.unique(l.T)]
            assert C.SOCK_TOP['short'] - .04 < P[:, 1].min() < C.SOCK_TOP['short'] and P[:, 1].max() < s.P[:, 1].max() + .006
            assert np.abs(W_.sum(1) - 1).max() < 1e-3 and len(l.T) < 1.6 * max(len(s.T), 700)
            calf = W_[:, [i for i, b in enumerate(l.bones) if b.endswith('Calf')]].sum(1)
            assert calf[P[:, 1] < .48].min() > .5 and calf[P[:, 1] > .75].max() < .05
        k = C._part(f'Player_{body}_Socks_KneeCut', A)
        C.sock(k, body, 'short', A)
        P = k.levels[0].P[np.unique(k.levels[0].T)]
        assert abs(P[:, 1].max() - C.SOCK_TOP['short']) < .003 and k.levels[0].UV[:, 1].min() > -.02
    assert [s for s, _ in C.PIECES['pants']['styles']] == ['game', 'short', 'short_tights', 'short_socks']
    for body in ('Male_Average', 'Female_Athletic'):     # compression wear: from inside the pants into the socks, the same for men and women
        p, q = (C.shorten(C._part(f'Player_{body}_Pants_BootCut', A), body, s, A) for s in ('short_tights', 'short_socks'))
        for l, plain in zip(p.levels, q.levels):
            P, T, uv = l.P[len(plain.P):], l.T[len(plain.T):], l.UV[len(plain.P):]
            a = C._areas(C.lid(C._part(f'Player_{body}_Pants_BootCut', A).levels[0]))['under']
            cloth = P[((uv > (a[0], a[2])) & (uv < (a[1], a[3]))).all(1)]
            assert len(T) and abs(cloth[:, 1].min() - C.UNDER) < .002 and cloth[:, 1].max() > C.HEM and len(cloth) == len(P), body
    for body in ('Male_Beefy', 'Female_Petite'):         # past the edge of the socks' picture the game draws a black line
        for style in C.SOCK_TOP:
            s, k = (C._part(f'Player_{body}_Socks_KneeCut', A) for _ in range(2))
            for l, was in zip(C.sock(k, body, style, A).levels, s.levels):
                assert l.UV[:, 1].max() <= was.UV[:, 1].max() + 1e-6, (body, style, l.UV[:, 1].max())


@test
def clothes_socks_without_the_seam():
    # the game paints a cuff seam near the top of the men's sock picture; on short pants' taller socks it showed as a dark line.
    # The wall of the sock (y over .44) meets no dark texel at any detail level, and the picture's stripes (up to v .922) stay
    import numpy as np
    import phyretex
    from smb4 import clothes as C
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    rel = 'characters/baseball/Bodies/maps/Player_Male_Socks_ALB.png.mt.stream'
    pic = np.asarray(phyretex.to_image(phyretex.parse(phyretex.inflate(open(stock_file(rel), 'rb').read()))).convert('L')).astype(int)
    assert pic[int(.9795 * len(pic))].mean() < 200           # the seam is there
    b = np.array([(i, j, 12 - i - j) for i in range(13) for j in range(13 - i)]) / 12      # places in each triangle
    bad = []
    for body in ('Male_Skinny', 'Male_Average', 'Male_Beefy', 'Male_Ripped'):
        for style in ('short', 'short_tights'):
            stock = C._part(f'Player_{body}_Socks_KneeCut', A)
            for rank, (l, was) in enumerate(zip(C.sock(C._part(f'Player_{body}_Socks_KneeCut', A), body, style, A).levels, stock.levels)):
                P, uv, n = (np.einsum('kc,tcd->tkd', b, v[l.T]).reshape(-1, v.shape[1]) for v in (l.P, l.UV, l.N))
                on = (P[:, 1] > .44) & (np.abs(n[:, 1]) < .8)
                x, y = (np.clip((uv[on] * len(pic)).astype(int), 0, len(pic) - 1)).T
                if pic[y, x].min() < 200:
                    bad.append((body, style, rank, int(pic[y, x].min())))
                # below the cut the picture keeps its place, but for the stretch to the new top
                old, top = was.P[:, 1], C.SOCK_TOP[style]
                low = np.flatnonzero((old < .38) & (was.UV[:, 1] < .922))
                v0 = was.UV[np.abs(old - old.min()) < .01, 1].mean()
                k = min(1, (old.max() - old.min()) / (top - old.min()))
                assert np.abs(l.UV[low, 1] - v0 - (was.UV[low, 1] - v0) * k).max() < .002, (body, style, rank)
                assert uv[on, 1].max() > .9, (body, style, rank)
    assert not bad, bad


@test
def clothes_collars():
    # a collar sits on the neck of every kind of head: closed, off the skin, under the jaw, moving with the neck; one free
    # place in the heads' pictures holds its cloth; a team and a player in it each get one head and one picture
    import re
    import numpy as np
    from smb4 import clothes as C, gear3d, partmesh as PM
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    u0, u1, v0, v1 = C.NECK_BOX
    for h, style in (('Head_Male_02', 'turtle'), ('Head_Male_C001', 'turtle'), ('Head_Female_05', 'mock')):
        p = PM.Part(gear3d._part(C.HEAD + h + '.DAE', A))
        for l in p.levels:
            mid = l.UV[l.T].mean(1)
            assert not ((mid > (u0, v0)) & (mid < (u1, v1))).all(1).any(), h
        was = [(len(l.P), l.P) for l in p.levels]
        for (n, P), l in zip(was, C.collar(p, style).levels):
            Q, uv = l.P[n:], l.UV[n:]
            assert np.isfinite(Q).all() and 1.49 < Q[:, 1].min() and Q[:, 1].max() < 1.655 and len(Q) > 30, h
            assert ((uv > (u0, v0)) & (uv < (u1, v1))).all() and np.linalg.norm(Q[:, [0, 2]] - C.AXIS, axis=1).min() > .03
            hair = [i for i, b in enumerate(l.bones) if re.fullmatch(r'Head_\w+_\d\d', b)]
            assert np.abs(l.W[n:].sum(1) - 1).max() < 1e-2 and l.W[n:][Q[:, 1] < 1.55][:, hair].sum(1).max() < .5, h
    # logos: upright and not mirrored where they were put, one piece of the picture for equal ones, on every detail level; a
    # player's own logo gives him a collar of his own, one without a collar is left out
    from PIL import Image
    im = Image.new('RGBA', (100, 100), (255, 0, 0, 255))
    im.paste((0, 255, 0, 255), (50, 0, 100, 50))
    im.paste((0, 0, 255, 255), (0, 50, 50, 100))
    stick = lambda place, u=_TEAM, **k: dict({'op': 'patch', 'place': place, 'png': im, 'size': .03, 'uniform': u}, **k)
    for style, stuck in (('turtle', ['collar_left', 'collar_back']), ('mock', ['collar_right']), ('turtle', ['collar_front'])):
        on = C.logos([stick(p) for p in stuck])
        assert len({g['key'] for g in on}) == 1
        pic = np.asarray(C._fill_box(1024, C.NECK_BOX, C.collar_picture({'cloth': '#000000'}, logos_=on), 3).convert('RGB'), int)
        p = PM.Part(gear3d._part(C.HEAD + 'Head_Male_02.DAE', A))
        n = [len(l.P) for l in p.levels]
        for k, l in zip(n, C.collar(p, style, on).levels):
            T = l.T[(l.T >= k).all(1)]
            w = np.random.default_rng(1).dirichlet((1, 1, 1), 200)
            pos, uv = np.einsum('kc,tcd->tkd', w, l.P[T]).reshape(-1, 3), np.einsum('kc,tcd->tkd', w, l.UV[T]).reshape(-1, 2)
            px = pic[(uv[:, 1] * 1024).astype(int), (uv[:, 0] * 1024).astype(int)]
            for g in on:
                way = np.array([np.sin(g['at']), 0, np.cos(g['at'])])
                near = (pos - [C.AXIS[0], 0, C.AXIS[1]]) @ way > .02
                at = [pos[near & (px[:, c] > 150)].mean(0) for c in (0, 1, 2)]
                assert (at[1] - at[2]) @ np.cross((0, 1, 0), way) > .003 and at[1][1] - at[2][1] > .002, (style, stuck, at)
    keep, C.HEADS = C.HEADS, ['Head_Male_26', 'Head_Male_03']
    try:
        one = dict(_TEAM, Gender=0, HeadShape=25, HairStyle=18, FacialHairStyle=2, Body=4)
        op = lambda style, u, c: {'op': 'clothes', 'piece': 'neck', 'style': style, 'colours': {'cloth': c}, 'uniform': u}
        added, _, words, shows = _Build().rules([op('turtle', _TEAM, '#FF0000'), op('mock', one, '#00FF00')], r'Heads/export/\w+_Male_(26|03)\.DAE|/Collar_')
        b, said = _Build(), []
        b.say = said.append
        ops, u2 = [('t', op('turtle', _TEAM, '#FF0000'))], dict(_TEAM, SockPattern=1)
        got = [o for _, o in C._with_logos(b, ops, [('t', stick('collar_left')), ('t', stick('collar_left', one, size=.02)), ('t', stick('collar_back', u2))])]
        assert [(len(o['uniform']), [p['size'] for p in o['logos']]) for o in got] == [(4, [.03]), (len(one), [.02])] and len(said) == 1
    finally:
        C.HEADS = keep
    me = dict(words(one), PlayerState='Offense_Batting', IsMapBakedown='False')
    mate, rival = dict(me, **words(dict(HairStyle=2))), dict(me, **words(dict(SockPattern=0)))
    got = {k: (shows(w, '.DAE'), shows(w, '/Collar_')) for k, w in dict(me=me, mate=mate, rival=rival).items()}
    assert [(len(a), len(b)) for a, b in got.values()] == [(1, 1), (1, 1), (1, 0)] and len({a[0] for a, _ in got.values()}) == 3, got
    assert got['rival'][0] == ['Head_Male_26.DAE.mt.stream'] and got['me'][1] != got['mate'][1] and len(added) == 5


@test
def clothes_necklaces():
    # a necklace lies on every jersey: a closed string round the neck just off the cloth, its cloth in a free part of the
    # picture, no number printed on it, moving with the jersey; a team and a player in it each get one jersey and one picture
    import numpy as np
    from smb4 import clothes as C, partmesh as PM
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    for name, style in (('Player_Male_Beefy_Jersey_Classic', 'rope'), ('Player_Female_Petite_Jersey_Sleeveless', 'pearls'), ('Player_Male_Average_Jersey_Classic_WithGuard_Left', 'chain')):
        p = C._part(name, A)
        n, box = [len(l.P) for l in p.levels], C._free(p.levels[0])
        stock = p.levels[0].P
        got = PM.Part(C.necklace(p, style, box).save())
        assert len(got.levels) == 4
        for k, l in zip(n, p.levels):
            Q, uv = l.P[k:], l.UV[k:]
            assert len(Q) > 40 and ((uv > (box[0], box[2])) & (uv < (box[1], box[3]))).all() and np.abs(l.W[k:].sum(1) - 1).max() < 1e-2
            a = np.degrees(np.arctan2(Q[:, 0], Q[:, 2] - C.AXIS[1]))
            assert np.histogram(a, 12, (-180, 180))[0].min() > 0 and Q[:, 1].min() > 1.33 and np.ptp(Q[:, 1]) < .26, name
            rest = [v[k:] for j, v in l.rest.items() if l.kinds[j][0] == PM.HALF4 and l.kinds[j][1] in (3, 4) and j < l.at['TAN']]
            assert len(rest) == 2 and all(((v[:, :2] < 0) | (v[:, :2] > 1)).any(1).all() for v in rest), name
    keep, C.JERSEYS = C.JERSEYS, ['Player_Male_Average_Jersey_Classic', 'Player_Male_Average_Jersey_Sleeveless']
    try:
        one = dict(_TEAM, Gender=0, HeadShape=25, HairStyle=18, FacialHairStyle=2, Body=4)
        op = lambda style, u, c: {'op': 'clothes', 'piece': 'necklace', 'style': style, 'colours': {'main': c}, 'uniform': u}
        added, _, words, shows = _Build().rules([op('cord', _TEAM, '#FF0000'), op('chain', one, '#00FF00')], r'Male_Average_J\w+\.DAE|/Necklace_')
    finally:
        C.JERSEYS = keep
    me = dict(words(one), PlayerState='Defense', FieldingPosition='SS', ElbowGuard='No', JerseyCut='Classic', IsMapBakedown='False')
    mate, rival = dict(me, **words(dict(HairStyle=2))), dict(me, **words(dict(SockPattern=0)))
    # metal is painted dark, as the game's own; pearls keep their colour
    mean = lambda style, c: np.asarray(C.necklace_picture(style, {'main': c}), float).mean()
    assert all(70 < mean(s, c) < 125 for s in C.METAL for c in (C.SAMPLE['necklace']['main'], '#C9CED6')) and mean('pearls', '#F4EFE4') > 200
    got = {k: (shows(w, '.DAE'), shows(w, '/Necklace_')) for k, w in dict(me=me, mate=mate, rival=rival).items()}
    assert [(len(a), len(b)) for a, b in got.values()] == [(1, 1), (1, 1), (1, 0)] and len({a[0] for a, _ in got.values()}) == 3, got


@test
def clothes_open_jersey():
    # the top two buttons open, on every body and cut and all four detail levels: whole shapes, chest and buttonholes in their part of the
    # picture; the undershirt's colour for players who wear one, else skin, or the cloth of a mock neck; pullovers stay as they are
    import numpy as np
    from smb4 import clothes as C, partmesh as PM, unbutton as U
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    for name, neck in (('Player_Male_Beefy_Jersey_Classic', 'rope_under'), ('Player_Female_Petite_Jersey_Sleeveless', None), ('Player_Male_Average_Jersey_Classic_WithGuard_Left', 'chain')):
        p = C._part(name, A)
        n, box = [len(l.P) for l in p.levels], C._free(p.levels[0])
        got = PM.Part(C.top(p, name, dict({'jersey': 'open'}, **({'necklace': neck} if neck else {})), box).save())
        a = U.areas(box)['chest']
        assert len(got.levels) == 4 and len(got.levels[0].P) < 65536
        for k, l in zip(n, p.levels):
            assert np.isfinite(l.P).all() and np.isfinite(l.UV).all() and np.abs(l.W[k:].sum(1) - 1).max() < 1e-2, name
            assert np.abs(np.linalg.norm(l.N[np.unique(l.T)], axis=1) - 1).max() < 1e-2 and np.ptp(l.P[l.T], 1).max() < .5, name
            on = ((l.UV[k:] >= (a[0], a[2])) & (l.UV[k:] <= (a[1], a[3]))).all(1)
            assert on.sum() >= 16, name
    assert set(U.PAINTED) == {f'{b}_{c}' for b in C.BODIES for c in ('Classic', 'Sleeveless')}
    keep, C.JERSEYS = C.JERSEYS, ['Player_Male_Average_Jersey_Classic']
    try:
        one = dict(_TEAM, JerseyStyle=0, Gender=0, HeadShape=25, HairStyle=18, FacialHairStyle=2, Body=4)
        op = lambda piece, style, u, c={}: {'op': 'clothes', 'piece': piece, 'style': style, 'colours': c, 'uniform': u}
        team = dict(_TEAM, JerseyStyle=0)
        asks = [r'Male_Average_J\w+\.DAE|/(Chest|Skin|Shirt|Necklace)_']
        added, _, words, shows = _Build().rules([op('jersey', 'open', team), op('necklace', 'chain_under', one)], *asks)
        over = _Build().rules([op('jersey', 'open', team), op('neck', 'mock', team, {'cloth': '#112233'})], *asks)
        pullover = _Build().rules([op('jersey', 'open', dict(team, JerseyStyle=6))], *asks)
    finally:
        C.JERSEYS = keep
    mate = dict(words(dict(one, HairStyle=2)), PlayerState='Defense', FieldingPosition='SS', ElbowGuard='No', JerseyCut='Classic', IsMapBakedown='False')
    for shirt, has in (('None', '/Skin_'), ('WristLength', '/Shirt_')):
        w = dict(mate, Undershirt=shirt)
        assert len(shows(w, has)) == 1 and not shows(w, {'/Skin_': '/Shirt_', '/Shirt_': '/Skin_'}[has]) and not shows(w, '/Necklace_'), (shirt, shows(w, '_'))
        assert len(shows(dict(w, **words(one)), '/Necklace_')) == 1 and len(shows(dict(w, **words(one)), has)) == 1
        assert over[3](w, '/Shirt_') and not over[3](w, '/Skin_')
    assert not pullover[0] and pullover[3](dict(mate, JerseyStyle='Style07'), '.DAE') == ['Player_Male_Average_Jersey_Classic.DAE.mt.stream']


@test
def clothes_none_for_one_player():
    # the team wears a necklace and one player "None": that player keeps the game's own jersey; "None" alone adds nothing to the game
    from smb4 import clothes as C
    keep, C.JERSEYS = C.JERSEYS, ['Player_Male_Average_Jersey_Classic']
    try:
        one = dict(_TEAM, Gender=0, HeadShape=25, HairStyle=18, FacialHairStyle=2, Body=4)
        op = lambda style, u: {'op': 'clothes', 'piece': 'necklace', 'style': style, 'colours': {}, 'uniform': u}
        added, _, words, shows = _Build().rules([op('chain', _TEAM), op('game', one)], r'Male_Average_J\w+\.DAE|/Necklace_')
        alone = _Build().rules([op('game', one)], r'/Necklace_')
    finally:
        C.JERSEYS = keep
    me = dict(words(one), PlayerState='Defense', FieldingPosition='SS', ElbowGuard='No', JerseyCut='Classic', IsMapBakedown='False')
    mate = dict(me, **words(dict(HairStyle=2)))
    assert shows(me, '.DAE') == ['Player_Male_Average_Jersey_Classic.DAE.mt.stream'] and not shows(me, '/Necklace_'), shows(me, '.DAE')
    assert 'Jersey' not in shows(mate, '.DAE')[0] and len(shows(mate, '/Necklace_')) == 1, shows(mate, '.DAE')
    assert not alone[0] and not alone[1]


@test
def clothes_rules_same_bytes_every_time():
    # the same looks give the same Characters.mac in every process (else FrontEndShared's file name changes on each apply): settings no
    # stock rule touches were added in a set's order, which Python shuffles per process. No -I here: it ignores PYTHONHASHSEED
    import subprocess
    code = '''if 1:
        import hashlib, sys
        sys.path.insert(0, sys.argv[1])
        import phyretex
        from smb4 import charrules as R, clothes as C, clusterwrite as W
        d = W.decode(open(sys.argv[2], 'rb').read())
        team = R._team(d, dict(JerseyStyle=0, PantPattern=0, SockPattern=3, Stirrups=0))
        R.add_rules(d, C._layer('JerseyMesh', 9, team, 341) + [('Float', 'Layer9_' + p, 'JerseyMesh', team, .2) for p in ('Roughness', 'Metalness', 'Skinness')])   # a necklace
        print(hashlib.sha1(W.write(d)).hexdigest())'''
    args = [sys.executable, '-c', code, os.path.join(ROOT, 'tools'), lab('lab/structure/Characters.mac.phyre')]
    runs = [subprocess.Popen(args, env=dict(os.environ, PYTHONHASHSEED=str(s)), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for s in range(4)]
    out = [(*p.communicate(), p.returncode) for p in runs]
    assert all(code == 0 for *_, code in out), out
    assert len({sha for sha, *_ in out}) == 1, [sha.strip() for sha, *_ in out]
