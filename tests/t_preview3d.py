# The Texture Tool's whole-player and whole-park views (smb4/player3d.py, park3d.whole). Loaded into run.py: test, need_game, smb4, os are its names.
import tempfile as _tmp


@test
def player3d_layers_and_colours():
    # layers of a made-up part: tint through a mask, overlay with grey changes nothing, multiply, the picture's own cover, a pack's
    # picture on top, game-drawn layers left out; colours: a team colour, a palette pick, a uniform's own variant
    from smb4 import player3d as D
    import numpy as np
    from PIL import Image
    flat = lambda *c: Image.new('RGBA', (4, 4), c)
    half = Image.new('L', (4, 4), 0); half.paste(255, (0, 0, 2, 4))
    pics = {'grey': flat(188, 188, 188, 255), 'mask': half, 'cover': flat(255, 255, 255, 0)}
    red, dark = np.float32([1, 0, 0]), np.float32([.5, .5, .5])
    args = {'Layer0_Albedo': 'Base', 'Layer0_LayerOptions': 0,
            '_switchUseLayer1': 1, 'Layer1_Albedo': 'Red', 'Layer1_LayerOptions': 512, 'Layer1_LayerMaskMap': 'mask', 'Layer1_BlendMode': 0,
            '_switchUseLayer2': 1, 'Layer2_AlbedoMap': 'grey', 'Layer2_LayerOptions': 1, 'Layer2_BlendMode': 1,
            '_switchUseLayer3': 1, 'Layer3_AlbedoMap': 'cover', 'Layer3_LayerOptions': 1 | 256, 'Layer3_BlendMode': 0,
            '_switchUseLayer4': 1, 'Layer4_Albedo': 'Red', 'Layer4_LayerOptions': 2048, 'Layer4_BlendMode': 0}
    tint = {'Base': dark, 'Red': red}.__getitem__
    out, bumps = D.paint(args, tint, pics.__getitem__, 4)
    assert bumps is None and np.allclose(out[0, 0], red, atol=.01) and np.allclose(out[0, 3], dark, atol=.01), out[0]
    assert np.allclose(D.paint(args, tint, pics.__getitem__, 4, [flat(0, 255, 0, 255)])[0][0, 3], [0, 1, 0], atol=.01)
    w = D.Wardrobe.__new__(D.Wardrobe)
    w.rules = {'colours': {'Cap': [10, []], 'Cap_Away': [11, []], 'Hair': [18, [[.1, .2, .3], [.4, .5, .6]]]}}
    cols = {0: (3, 0xFFFF0000), 1: (3, 0xFF0000FF), 10: (1, 0), 11: (1, 1), 18: (2, 1)}
    assert w.colour('Cap', cols).tolist() == [1, 0, 0] and w.colour('Cap', cols, '_Away').tolist() == [0, 0, 1]
    assert np.allclose(w.colour('Hair', cols), [.4, .5, .6]) and np.allclose(w.colour('Hair', cols, '_Away'), [.4, .5, .6])


@test
def player3d_pack_changes_go_to_the_right_player():
    # a version for one team beats everyone's, a player's look beats the team's, other teams and players get nothing
    from smb4 import player3d as D
    from PIL import Image
    st = {'JerseyStyle': 4, 'Body': 4, 'JerseyCut': 0}
    mine, other = [{'name': 'Home', 'values': {'JerseyStyle': 4}}], [{'name': 'Home', 'values': {'JerseyStyle': 5}}]
    me, him = {'name': 'A', 'values': {'Body': 4}}, {'name': 'B', 'values': {'Body': 5}}
    fit = lambda u, p=None: D._fits({'uniforms': u, 'player': p}, st)
    assert (fit(mine), fit(other), fit(mine, me), fit(mine, him), D._fits(None, st)) == (2, 0, 3, 0, 1)
    look = lambda style, u, p=None: {'piece': 'elbow_guard', 'style': style, 'colours': {}, 'target': {'team': 'T', 'uniforms': u, 'player': p}}
    got = lambda *looks: D.changes(st, looks=looks)['styles']
    assert got(look('game', mine, me), look('shell', mine)) == {'elbow_guard': 'game'} and got(look('shell', other), look('shell', mine, him)) == {}
    zone = lambda v: ([Image.new('L', (8, 8), v)] * 3, Image.new('L', (8, 8), 255))
    team = {'team': 'T', 'uniforms': mine}
    p = D.changes(st, [('chest_protector', team, *zone(200)), ('chest_protector', None, *zone(90))])['pictures']
    masks = {k: v[1](None) for k, v in p.items() if '_msk' in k}
    assert masks and all(im.getpixel((0, 0)) == 200 for im in masks.values()), list(p)


@test
def player3d_dressed_from_the_install():
    # the game's rules on the made-up player: helmet and bat at bat, cap and glove in the field, mask and pads catching; shapes the page
    # can draw; "is not" conditions (code 7) pick exactly one arm and one pair of pants; parts the page has come without their data
    from smb4 import player3d as D
    import smb4paths
    need_game()
    w, who = D.Wardrobe(smb4paths.ASSETS), D.sample()
    names, first = {}, None
    for s in D.SITUATIONS:
        out = w.dress(w.state(who, s), who['colours'], who['slot'], have=first or ())
        names[s] = {p['name'] for p in out}
        for p in out:
            if 'pos' in p:
                assert p['tri'].max() < len(p['pos']) == len(p['uv']) and p['image'].startswith('data:image/jpeg'), p['name']
                assert -.3 < p['pos'][:, 1].min() and p['pos'][:, 1].max() < 2.6, (s, p['name'])
        assert sum(n in names[s] for n in ('ArmLeft', 'ArmLeftGlove')) == 1 and {'HeadMesh', 'JerseyMesh', 'Pants'} <= names[s], names[s]
        if first is not None:
            assert any('pos' not in p for p in out)
        first = {p['id'] for p in out}
    assert 'Bat' in names['batting'] and {'Hat', 'FieldersGlove'} <= names['fielding'] and 'Bat' not in names['fielding']
    assert {'CatchersMask', 'ChestProtector', 'ShinGuard', 'CatchersGlove'} <= names['catching']


@test
def park3d_field_picture_and_page_pictures():
    # grass see-through where none grows and lighter where mown light; the page gets JPEG unless something is see-through
    from smb4 import park3d as K
    from PIL import Image
    m = Image.new('RGBA', (3, 1)); m.putdata([(255, 0, 255, 255), (255, 0, 120, 255), (255, 0, 255, 0)])
    g = K.field_picture(m, 'Grass')
    a, b, c = (g.getpixel((x, 0)) for x in range(3))
    assert a[1] > b[1] + 10 and a[3] == 255 and c[3] == 0, (a, b, c)
    assert K.field_picture(m, 'Dirt').mode == 'RGB' and K.packed(Image.new('RGB', (4, 4)))[0] == 'jpeg' and K.packed(g)[0] in ('webp', 'png')


@test
def park3d_whole_park_and_its_cache():
    # Motor Yard: every group drawable and textured where it must be, no parked traffic on the infield, the cache gives the same back
    from smb4 import park3d as K
    import smb4paths, numpy as np
    need_game()
    with _tmp.TemporaryDirectory() as t:
        d = K.whole(5, smb4paths.ASSETS, t)
        e = K.whole(5, smb4paths.ASSETS, t)
        assert len(os.listdir(t)) == 1
    assert d['groups'] == e['groups'] and d['pictures'] == e['pictures'] and all((x == y).all() for s, u in zip(d['shapes'], e['shapes']) for x, y in zip(s, u))
    tris = sum(len(s[2]) for s in d['shapes'])
    assert 500_000 < tris < 900_000 and sum(a.nbytes for s in d['shapes'] for a in s) < 30e6 and sum(map(len, d['pictures'])) < 12e6
    for g, (p, uv, tri) in zip(d['groups'], d['shapes']):
        assert tri.max() < len(p) == len(uv) and np.isfinite(p).all()
        assert g['tex'] is not None or g['mode'] in ('solid', 'glow'), g
    assert {t_['field'] for t_ in d['textures']} >= {'Grass', 'Dirt'} and not any('car' in g['name'] and
        ((np.abs(s[0][:, [0, 2]]) < 8).all(1) & (s[0][:, 1] > 0.3)).any() for g, s in zip(d['groups'], d['shapes']))
