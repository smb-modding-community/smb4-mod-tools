# Matte batting helmets (gear_style batting_helmet; smb4/gearshape.py). Loaded into run.py: test, need_game, smb4, os are its names.

@test
def helmet_finish():
    # on a copy: a matte team with one shiny and one matte player. Everybody gets exactly one roughness picture per helmet, the
    # right one; paint is matte, the metal guard and the padding as they were; the shine of nothing else changes; restore = every byte back.
    import json, shutil, tempfile, mtarchive, phyretex
    import numpy as np
    from smb4 import gearlook as GL, gearshape as GS, player3d as P
    from smb4 import charrules as R
    from smb4.modmgr import Manager, is_texture_pack, load_mod, looks_only, parse_index
    need_game()
    tmp = tempfile.mkdtemp(prefix='smb4mm_helmet_')
    try:
        fake, home, mod = (os.path.join(tmp, n) for n in ('assets', 'home', 'mod'))
        os.makedirs(mod)
        idx, rgh = 'FrontEndShared.mt.index', GS.files('batting_helmet', 'matte')
        assert len(rgh) == 2
        for rel in [idx, GS.HELMET_METAL, *rgh] + parse_index(open(stock_file(idx), 'rb').read()):
            os.makedirs(os.path.dirname(os.path.join(fake, rel)), exist_ok=True)
            shutil.copyfile(stock_file(rel), os.path.join(fake, rel))
        snap = lambda: {os.path.relpath(os.path.join(d, f), fake).replace(os.sep, '/'): open(os.path.join(d, f), 'rb').read()
                        for d, _, fs in os.walk(fake) for f in fs}
        pristine = snap()
        uni = dict(JerseyStyle=1, PantPattern=0, SockPattern=0, Stirrups=0, HomePark=2)
        who = lambda n, head: {'name': n, 'values': dict({c: 1 for c in GL.WHO}, Gender=0, HeadShape=head)}
        team = {'team': 'Reds', 'uniforms': [{'name': 'Home', 'values': uni}], 'player': None}
        looks = [{'n': 1, 'piece': 'batting_helmet', 'style': 'matte', 'colours': {}, 'target': team},
                 {'n': 2, 'piece': 'batting_helmet', 'style': 'game', 'colours': {}, 'target': dict(team, player=who('Shiny', 3))},
                 {'n': 3, 'piece': 'batting_helmet', 'style': 'matte', 'colours': {}, 'target': dict(team, player=who('Matte', 40))}]
        assert all(GL.problem(r, looks) is None for r in looks), 'special heads wear the same helmets'
        ops = [o for r in looks for o in GL.ops(r)]
        assert GL.records(ops) == looks
        json.dump({'id': 't-helmet', 'name': 't', 'version': '0', 'ops': ops}, open(os.path.join(mod, 'mod.json'), 'w'))
        assert looks_only(load_mod(mod)) and is_texture_pack(load_mod(mod))
        mm = Manager(home=home, assets=fake, check_running=False)
        mm.add(mod); mm.enable('t-helmet'); mm.apply()
        now = snap()
        new = [r for r in now if r not in pristine and r.startswith('characters/')]
        assert len(new) == 4 and all(now[r] == pristine[r] for r in rgh)          # two helmets, for the team and for one player

        blob = mtarchive.inflate_archive('FrontEndShared', fake)
        o, n = next((o, n) for o, n, nm in mtarchive.clusters(blob) if nm == R.ASSET)
        rules = P._parse(blob[o:o + n])
        w = P.Wardrobe.__new__(P.Wardrobe)
        w.rules = rules
        def worn(values, helmet, tar=0):
            ok = w._holds({**dict.fromkeys((o[0] for o in rules['options']), 0), **values, 'Helmet': helmet, 'HelmetTar': tar})
            return {s: {p: v for m, p, v, c in rules['args'] if m == s and 'RoughnessMap' in p and ok(c)} for s in ('HelmetLeft', 'HelmetRight')}, \
                [sum(1 for m, p, _, c in rules['args'] if m == s and p == 'Layer0_RoughnessMap' and ok(c)) for s in ('HelmetLeft', 'HelmetRight')]
        base = lambda v, h: worn(v, h)[0]['HelmetLeft']['Layer0_RoughnessMap']
        me = lambda k: {**uni, **looks[k]['target']['player']['values']}
        anyone = {**uni, **who('x', 7)['values']}
        for h in (0, 1):
            stock = 'assets/' + rgh[h]
            for v in (anyone, me(1), me(2), dict(anyone, HomePark=5)):
                got, count = worn(v, h, 1)
                assert count == [1, 1] and got['HelmetLeft'] == got['HelmetRight'], (h, v, count)
                assert 'PineTar' in got['HelmetLeft'].get('Layer4_RoughnessMap', ''), got
            assert base(me(1), h) == stock == base(dict(anyone, HomePark=5), h)
            mine = {base(anyone, h), base(me(2), h)}
            assert len(mine) == 2 and stock not in mine and all(m[len('assets/'):] in new for m in mine), mine

        grey = lambda files, rel: np.asarray(phyretex.to_image(phyretex.parse(phyretex.inflate(files[rel]))).convert('L')).astype(int)
        metal = grey(pristine, GS.HELMET_METAL) > 127
        for h in (0, 1):
            a, b = grey(pristine, rgh[h]), grey(now, base(anyone, h)[len('assets/'):])
            keep = metal if h else np.zeros_like(metal)
            assert (b[~keep] >= GS.MATTE - 6).all() and (b >= a - 8).all(), 'matte paint; padding never gets smoother'
            assert np.abs(b - a)[keep].size == 0 or np.percentile(np.abs(b - a)[keep], 99) <= 8, 'the guard stays metal'
            assert b[~keep].std() > 3, 'wear marks still there'
        mm.restore()
        assert snap() == pristine
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
