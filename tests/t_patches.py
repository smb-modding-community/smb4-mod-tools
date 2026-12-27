"""Uniform patches (tools/smb4/patches.py, op "patch")."""
import json, os


def _uni(**k):
    return dict(dict(JerseyStyle=4, PantPattern=1, SockPattern=2, Stirrups=0), **k)


def _png(folder, name='logo.png'):
    import numpy as np
    from PIL import Image
    a = np.zeros((200, 200, 4), np.uint8)
    a[..., 3] = 255
    a[:100, :100], a[:100, 100:], a[100:, :100], a[100:, 100:] = (255, 0, 0, 255), (0, 255, 0, 255), (0, 0, 255, 255), (255, 255, 0, 255)
    p = os.path.join(folder, name)
    Image.fromarray(a, 'RGBA').save(p)
    return p


@test
def patches_lie_flat_on_every_place():
    # Every place on jerseys (both cuts, both sexes), cap, helmets and pants: upright, not mirrored, its real size, drawn once.
    import tempfile
    import numpy as np
    need_game()
    from smb4 import gear3d, patches as X
    shapes = {'jersey': ['Player_Male_Average_Jersey_Classic', 'Player_Female_Beefy_Jersey_Classic', 'Player_Female_Petite_Jersey_Sleeveless'],
              'cap': ['Head_Male_02_Hat'], 'helmet': ['Head_Male_02_Helmet_01_Left', 'Head_Male_02_Helmet_01_Right', 'Head_Male_02_Helmet_02'],
              'pants': ['Player_Male_Average_Pants_KneeCut']}
    with tempfile.TemporaryDirectory() as tmp:
        png = _png(tmp)
        for place, (part, _, way, _, size, _) in X.PLACES.items():
            if part == 'collar':                         # t_clothes: they are part of the collar's own shape
                continue
            for mesh in shapes[part]:
                im = np.asarray(X.bake([dict(op='patch', place=place, png=png)], mesh), np.int16)
                if place.startswith('sleeve_') and mesh.endswith('Sleeveless'):
                    assert not im[..., 3].any()
                    continue
                P, UV, T = gear3d._mesh(mesh)
                area = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) / 2
                w = np.random.default_rng(1).dirichlet((1, 1, 1), 80)        # points all over each triangle
                pos, uv = np.einsum('kc,tcd->tkd', w, P[T]), np.einsum('kc,tcd->tkd', w, UV[T])
                px = im[((1 - uv[..., 1]) * 1024).astype(int).clip(0, 1023), (uv[..., 0] * 1024).astype(int).clip(0, 1023)]
                on = px[..., 3] > 128
                got = (on.mean(1) * area).sum()
                assert .8 < got / size ** 2 < 1.2, (place, mesh, got / size ** 2)
                middle = lambda *rgb: pos[on & (np.abs(px[..., :3] - rgb).max(-1) < 60)].mean(0)
                red, green, blue = middle(255, 0, 0), middle(0, 255, 0), middle(0, 0, 255)
                up = np.float64((0, 0, -1) if way is X.TOP else (0, 1, 0))
                if part != 'jersey' or not place.startswith('sleeve_'):
                    assert (green - red) @ np.cross(up, way) > size * .3 and (red - blue) @ up > size * .2, (place, mesh)
                else:
                    assert (green - red) @ np.cross(up, way) > size * .3 and red[1] > blue[1], (place, mesh)


@test
def patches_offset_turn_and_layers():
    # Moved patches go where asked along the cloth; later ones lie on top; all caps and helmets have the usual head's picture layout.
    import tempfile
    import numpy as np
    need_game()
    from smb4 import gear3d, patches as X
    mesh = 'Player_Male_Average_Jersey_Classic'
    P, UV, T = gear3d._mesh(mesh)
    with tempfile.TemporaryDirectory() as tmp:
        op = dict(op='patch', place='chest_left', png=_png(tmp), size=.05)
        at = lambda *o: P[T].mean(1)[np.asarray(X.bake(o, mesh))[
            ((1 - UV[T].mean(1)[:, 1]) * 1024).astype(int), (UV[T].mean(1)[:, 0] * 1024).astype(int), 3] > 128].mean(0)
        a, b = at(op), at(dict(op, up=-.1, across=-.08))
        assert abs(a[1] - b[1] - .1) < .025 and abs(a[0] - b[0] - .08) < .025, (a, b)
        assert at(dict(op, up=.3, across=.3)) is not None                    # past the edge: stays on the cloth
        from PIL import Image
        top = Image.new('RGBA', (50, 50), (0, 0, 0, 255))
        both = np.asarray(X.bake([op, dict(op, png=top, size=.02)], mesh))
        alone, black = (np.asarray(X.bake([o], mesh))[..., 3] > 250 for o in (op, dict(op, png=top, size=.02)))
        assert (both[black][:, :3] < 40).all() and (both[..., 3] > 250).sum() == (alone | black).sum()
    ref = gear3d._mesh('Head_Male_02_Hat')[1]
    for h in ('Male_13', 'Male_31', 'Female_05'):
        assert np.abs(gear3d._mesh(f'Head_{h}_Hat')[1] - ref).max() < .002, h


@test
def patches_rules_and_records():
    # The rules: one picture per body for the jersey, one cap, three helmets, 28 pants; a player keeps the team's patches but
    # for his own place; with hide_logo exactly one rule decides about the game's logo; old sleeve logos share the picture.
    import tempfile
    need_game()
    from smb4 import clusterwrite as W, patches as X
    from smb4.charmac import CharMac
    from smb4.modmgr import Manager, ModError, load_mod, looks_only, is_texture_pack
    f = lab('lab/structure/Characters.mac.phyre')
    team, player = _uni(), _uni(Gender=0, HeadShape=1, Body=4, JerseyNumber=8)
    with tempfile.TemporaryDirectory() as tmp:
        png = _png(tmp)
        op = lambda place, u=team, **k: dict(k, op='patch', place=place, png=png, uniform=u)
        logo = dict(op='sleeve_logo', side='left', png=png, uniform=team)
        items = [('m', o) for o in (logo, op('chest_left'), op('nape'), op('cap_front', hide_logo=True), op('helmet_left'), op('hip_left'),
                                    op('chest_left', player), op('cap_front', _uni(JerseyStyle=0)))]
        groups = {(w, len(u)): ([X.place(o) for o in worn], len(but)) for w, u, worn, but in X.plan([o for _, o in items]) if u != _uni(JerseyStyle=0)}
        assert groups['jersey', 4] == (['sleeve_left', 'chest_left', 'nape'], 1) and groups['jersey', 8] == (['sleeve_left', 'nape', 'chest_left'], 0)
        d, added = W.decode(open(f, 'rb').read()), {}
        mgr = Manager(home=os.path.join(tmp, 'h'), assets=smb4paths.ASSETS, check_running=False, on_log=None, saves=False)
        X.apply(mgr, d, items, added)
        rows = [r for r in CharMac(W.write(d)).rules() if 'Patch_' in r['extra']]
        n = lambda s: (sum(s in r['extra'] for r in rows), sum(s in r for r in added))
        assert (n('_Jersey_'), n('_Hat_'), n('_Helmet_'), n('_Pants_')) == ((8, 8), (2, 1), (4, 3), (28, 28)), [n(s) for s in ('_Jersey_', '_Hat_', '_Helmet_', '_Pants_')]   # two uniforms, one cap picture
        cap = [r['condition'] for r in CharMac(W.write(d)).rules() if r['name'] == 'Hat' and 'NOT(' in r['condition']]
        assert len(cap) == 1, cap
        m = {'id': 't', 'name': 't', 'version': '0'}
        good = dict(op('cap_left'), png='logo.png')
        for o, ok in ((good, 1), (dict(good, uniform=player), 1), (dict(good, place='ear'), 0), (dict(good, size=9), 0), (dict(good, turn='x'), 0),
                      (dict(good, place='hip_left', hide_logo=True), 0), (dict(good, png='no.png'), 0)):
            json.dump(dict(m, ops=[o]), open(os.path.join(tmp, 'mod.json'), 'w'))
            try:
                mod = load_mod(tmp)
                assert ok and looks_only(mod) and is_texture_pack(mod), o
            except ModError:
                assert not ok, o
    rec = {'place': 'cap_left', 'size': .05, 'up': .01, 'across': 0.0, 'turn': 15.0, 'hide_logo': False, 'n': 1, 'picture': 'x.png', 'target': {
        'team': 'Reds', 'player': {'name': 'A B', 'values': {'Body': 4}}, 'uniforms': [{'name': 'Home', 'values': team}, {'name': 'Away', 'values': _uni(JerseyStyle=0)}]}}
    assert X.records(X.ops(rec, 'x.png'), lambda p: p) == [rec]
    for which in set(X.PARTS) - {'collar'}:
        name, (pos, uv, tri), (bp, bt) = X.shapes(which, 'FemalePetite')
        assert tri.max() < len(pos) == len(uv) and bt.max() < len(bp), name
