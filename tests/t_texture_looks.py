# Clothes, patches and "make these uniforms different" in the Texture Tool's equipment packs (loaded into run.py: test, need_game, os are its names).
import contextlib as _ctx


@_ctx.contextmanager
def _looks_api(make_saves):
    """(new api + its events, temp folder, what make_saves(saves folder) gave) with its own packs, saves and home folder."""
    import shutil, tempfile
    import smb4texture_api as A
    tmp = tempfile.mkdtemp(prefix='texlooks_')
    env = {k: os.environ.get(k) for k in ('SMB4_TEXTURE_PACKS', 'SMB4_SAVES')}
    os.environ['SMB4_TEXTURE_PACKS'], os.environ['SMB4_SAVES'] = os.path.join(tmp, 'packs'), os.path.join(tmp, 'saves')

    def make():
        api, ev = A.TextureApi(home=os.path.join(tmp, 'home'), game=os.path.dirname(os.path.dirname(smb4paths.ASSETS))), []
        api._emit = lambda k, d=None: ev.append((k, d))
        api._manager = lambda: _tag_mm(tmp, os.path.join(tmp, 'saves'))       # never the real saves, whatever is running
        return api, ev
    try:
        yield make, tmp, make_saves(os.path.join(tmp, 'saves'))
    finally:
        for k, v in env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        shutil.rmtree(tmp, ignore_errors=True)


def _logo(tmp):
    from PIL import Image
    im = Image.new('RGBA', (300, 200), (0, 0, 0, 0)); im.paste((200, 30, 30, 255), (50, 50, 250, 150))
    im.save(os.path.join(tmp, 'logo.png'))
    return os.path.join(tmp, 'logo.png')


def _saved(api, ev, name='Looks'):
    r = api.save_pack(name, 'me')
    assert r == {'ok': True}, r
    _texapi_wait(api, ev)
    return [d for k, d in ev if k == 'saved'][-1]


@test
def texapi_clothes_and_patches():
    # every shape of the clothes and a patch on each part: made, shown in 3D, saved, opened again the same, saved again with the same
    # ops; what stops a save; a pack with something the tool can't show is refused
    import json
    from smb4 import clothes as CL, packs, patches as PT, teams
    from smb4.modmgr import load_mod, looks_only, is_texture_pack
    need_game()
    who = [{66: 'Bo', 67: 'Test', 54: 3, 20: 1, 0: 0, 12: 4, 15: 2, 16: 0, 14: 0, 22: 4, 4: 1, 5: 1}, {66: 'Cy', 67: 'Test', 54: 2, 20: 2, 0: 0, 12: 5, 15: 3, 16: 0, 14: 0, 22: 4, 4: 1, 5: 1}]
    with _looks_api(lambda d: os.path.basename(_fake_league(d, players={1: who}))) as (make, tmp, lid):
        reds, png = (bytes([1]) * 16).hex(), _logo(tmp)
        api, ev = make()
        assert 'error' in api.add_patch('nape', png)
        api.set_mode('equipment')
        groups = [p['group'] for p in api.look_pieces()['ok']]
        assert groups == sorted(groups, reverse=True) and set(groups) == {'Gear', 'Clothes'} and groups.count('Clothes') == len(CL.PIECES)
        # clothes: all pieces and shapes
        look = lambda r, n: next(x for x in r['ok']['looks'] if x['n'] == n)
        assert look(api.add_look('pants'), 1)['style'] == 'short' and not look(api.state(), 1)['parts'] and look(api.state(), 1)['clothes']
        assert 'pick the team' in api.save_pack('x')['error']
        ids = {p['name'].split()[0]: p['id'] for p in api.list_players(lid, reds)['ok']}
        api.set_look_team(1, lid, reds, ['Home'])
        for n, piece in enumerate(list(CL.PIECES)[1:], 2):
            r = look(api.add_look(piece), n)
            assert r['target']['team'] == 'Reds' and (piece == 'jersey' or r['parts'] and r['parts'][0]['usual'][0] == '#'), r
        for n, piece in enumerate(CL.PIECES, 1):
            seen = set()
            for s, _ in CL.PIECES[piece]['styles']:
                api.update_look(n, {'style': s})
                d = api.look3d(n)['ok']
                assert d['body']['tri'] and (d['places'] or s == 'game'), (piece, s)
                seen.add(json.dumps(d['places']))
            assert len(seen) == len(CL.PIECES[piece]['styles']), piece
        # a pullover stays closed in the picture, and it says so
        mine, n = api._looks[-1], len(CL.PIECES)
        api.update_look(n, {'style': 'open'})
        shown = lambda style: (mine['target'].update(uniforms=[{'name': 'Home', 'values': dict(mine['target']['uniforms'][0]['values'], JerseyStyle=style)}]),
                               json.dumps(api.look3d(n)['ok']))[1]
        assert mine['piece'] == 'jersey' and shown(6) != shown(0) and shown(0) == shown(2)
        shown(6)
        assert look(api.state(), n)['closed'] and any('no buttons' in w for w in look(api.state(), n)['target']['warn'])
        assert list(CL.PIECES)[-1] == 'jersey' and 'error' not in api.remove_look(len(CL.PIECES))
        part = look(api.state(), 3)['parts'][0]['id']
        for bad in ({'style': 'shell'}, {'colours': {part: 'red'}}, {'colours': {'hat': '#112233'}}):
            assert 'error' in api.update_look(3, bad), bad
        api.update_look(3, {'colours': {part: '#ff6a00'}})
        api.set_look_player(4, ids['Cy'])
        api.add_look('necklace'); api.update_look(5, {'style': 'cord'})
        n0 = len(ev)
        api.add_look('necklace'); api.save_pack('x')
        try:
            _texapi_wait(api, ev); assert False, 'saved'
        except AssertionError:
            assert any(k == 'error' and 'two looks for the necklace' in d for k, d in ev[n0:]), ev[n0:]
        api.remove_look(6)
        api.update_look(5, {'style': 'game'})
        api.update_look(5, {'style': 'cord'}); api.update_look(4, {'style': 'game'})      # the team wears it, one player doesn't
        api.add_look('elbow_guard'); api.update_look(6, {'style': 'srz2'})
        # patches
        assert {p['group'] for p in api.patch_places()['ok']} == set(PT.PARTS.values()) and len(api.patch_places()['ok']) == len(PT.PLACES)
        assert 'error' in api.add_patch('knee', png) and 'error' in api.update_patch(1, {'size': .1})
        for n, place in enumerate(('chest_left', 'sleeve_right', 'cap_front', 'helmet_left', 'thigh_left'), 1):
            r = api.add_patch(place, png)['ok']['patches'][-1]
            assert r['n'] == n and r['target']['team'] == 'Reds' and r['size'] == PT.PLACES[place][4] and r['can_hide'] == (r['part'] != 'pants')
            d = api.patch3d(n, 'MaleAverage')['ok']
            assert len(d['places']) == 2 and all(x['tri'] for x in d['places']) and len(d['view']) == 2 and d['body']['tri'], place
        for bad in ({'size': 5}, {'up': float('nan')}, {'turn': 'x'}, {'place': 'knee'}, {'across': 1}):
            assert 'error' in api.update_patch(1, bad), bad
        assert 'no team logo' in api.update_patch(5, {'hide_logo': True})['error']
        # a logo on the turtleneck: for whoever wears it, its shape comes with every change; without a collar the row says so
        assert look(api.state(), 3)['piece'] == 'neck' and look(api.state(), 3)['style'] == 'turtle'
        r = api.add_patch('collar_left', png, 3)['ok']['patches'][-1]
        assert (r['n'], r['target']['team'], r['can_hide'], 'turtleneck' in str(r['target']['warn'])) == (6, 'Reds', False, False), r
        a, b = api.patch3d(6, 'MaleAverage')['ok'], api.patch3d(6, 'MaleAverage', False, {'across': .02})['ok']
        assert len(a['places']) == 1 and a['places'] != b['places'] and a['image'] == b['image'] and len(a['view']) == 2 and a['body']['tri']
        assert api.look3d(3)['ok']['image'] == a['image']
        api.update_look(3, {'style': 'game'})
        assert 'turtleneck' in str(api.state()['ok']['patches'][-1]['target']['warn'])
        api.update_look(3, {'style': 'turtle'}); api.remove_patch(6)
        r = api.update_patch(1, {'size': .12, 'up': .02, 'turn': 10, 'hide_logo': True})['ok']['patches'][0]
        assert (r['size'], r['up'], r['across'], r['turn'], r['hide_logo']) == (.12, .02, 0, 10, True)
        a = api.patch3d(1, 'MaleAverage', False)['ok']; b = api.patch3d(1, 'MaleAverage', False, {'size': .2})['ok']
        assert set(a) == {'image'} and a != b and api._pat[0]['size'] == .12
        r = api.update_patch(3, {'place': 'cap_back'})['ok']['patches'][2]
        assert (r['label'], r['size']) == (PT.PLACES['cap_back'][1], PT.PLACES['cap_back'][4])
        api.set_patch_player(2, ids['Cy'])
        assert api.patch_picture(2, png)['ok'] and len(api.undo_patch()['ok']['patches']) == 5
        api.add_patch('chest_left', png); api.update_patch(6, {'up': .02})
        n0 = len(ev)
        api.save_pack('x')
        try:
            _texapi_wait(api, ev); assert False, 'saved'
        except AssertionError:
            assert any(k == 'error' and 'two patches on the same spot' in d for k, d in ev[n0:]), ev[n0:]
        api.remove_patch(6)
        # the pack: looks only, the same after opening, the same ops when it is saved again
        assert api.has_changes()['ok']
        sv = _saved(api, ev)
        assert not sv['warn'] and not api.has_changes()['ok'], sv
        folder = packs.extract(sv['zip'], os.path.join(tmp, 'x'))
        m = load_mod(folder)
        assert looks_only(m) and is_texture_pack(m)
        count = lambda k: sum(o['op'] == k for o in m['ops'])
        assert count('patch') == 5 and count('clothes') >= 5, [o['op'] for o in m['ops']]
        api2, ev2 = make()
        api2.open_pack(sv['zip']); _texapi_wait(api2, ev2)
        op = [d for k, d in ev2 if k == 'opened'][-1]
        assert (op['look'], op['patch'], op['sleeve']) == (1, 1, None) and not api2.has_changes()['ok']

        def bare(rows):
            name = lambda t: dict(t, player=t['player'] and t['player']['name'])
            return sorted((dict(r, n=0, target=name(r['target'])) for r in rows), key=lambda r: json.dumps(r, sort_keys=True))
        for k in ('looks', 'patches'):
            assert bare(api2.state()['ok'][k]) == bare(api.state()['ok'][k]), k
        api2.update_patch(1, {'turn': 11}); api2.update_patch(1, {'turn': 10})
        again = load_mod(packs.extract(_saved(api2, ev2, 'Looks')['zip'], os.path.join(tmp, 'y')))
        assert again['ops'] == m['ops']
        # what the tool can't show is not opened, so nothing gets lost: another kind of mod, a picture op it doesn't know, a new setting
        from smb4 import modmgr, texturetool as T
        mod = json.load(open(os.path.join(folder, 'mod.json'), encoding='utf-8'))
        T.read_pack(folder, smb4paths.ASSETS)
        names = {'op': 'strings', 'path': 'localization/localization.en-US.mt', 'set': {'A': 'b'}}
        json.dump(dict(mod, ops=mod['ops'] + [names]), open(os.path.join(folder, 'mod.json'), 'w', encoding='utf-8'))
        opened = lambda: _value_error(lambda: T.read_pack(folder, smb4paths.ASSETS))
        assert 'more than pictures' in opened()
        old, modmgr.TEXTURE_PACK_OPS = modmgr.TEXTURE_PACK_OPS, modmgr.TEXTURE_PACK_OPS | {'strings'}
        try:
            assert "can't show yet (strings)" in opened() and 'would lose it' in opened()
        finally:
            modmgr.TEXTURE_PACK_OPS = old
        op = dict(op='patch', place='nape', team='Reds')
        T._nothing_lost([dict(op, turn=0)], [op])
        assert 'a patch for Reds' in _value_error(lambda: T._nothing_lost([dict(op, glow=1)], [op]))


def _value_error(fn):
    try:
        fn()
    except ValueError as e:
        return str(e)
    raise AssertionError('no error')


@test
def texapi_team_colours_and_waistband():
    # the team's own five colours to pick from, for every look; a waistband goes uniform by uniform, never to one player
    from smb4 import clothes as CL
    need_game()
    who = [{66: 'Bo', 67: 'Test', 54: 3, 20: 1, 0: 0, 12: 4, 15: 2, 16: 0, 14: 0, 22: 4, 4: 1, 5: 1}]
    with _looks_api(lambda d: os.path.basename(_fake_league(d, players={1: who}))) as (make, tmp, lid):
        reds, blues = (bytes([1]) * 16).hex(), (bytes([2]) * 16).hex()
        api, ev = make()
        api.set_mode('equipment')
        new = lambda r: r['ok']['looks'][-1]
        assert new(api.add_look('waistband'))['target'] is None
        r = new(api.set_look_team(1, lid, reds, ['Home', 'Away']))           # a team picked: one uniform to begin with
        assert r['target']['uniforms'] == ['Home'] and r['team_only'], r
        assert r['target']['colours'] == [{'hex': '#FFFFFF', 'name': 'Team colour 1, home cloth'}, {'hex': '#005881', 'name': 'Team colour 2'},
                                          {'hex': '#FFBA00', 'name': 'Team colour 3'}, {'hex': '#7F7F7F', 'name': 'Away cloth'}], r['target']['colours']
        assert new(api.update_look(1, {'colours': {'band': r['target']['colours'][2]['hex']}}))['colours'] == {'band': '#FFBA00'}
        assert new(api.add_look('waistband'))['target']['uniforms'] == ['Away']        # the next one: the next uniform
        assert new(api.set_look_team(2, lid, reds, ['Home', 'Away']))['target']['uniforms'] == ['Home', 'Away']      # ticked by hand
        api.remove_look(2)
        bo = api.list_players(lid, reds)['ok'][0]['id']
        assert 'whole team' in api.set_look_player(1, bo)['error'] and new(api.state())['target']['player'] is None
        r = new(api.add_look('pants'))
        assert not r['team_only'] and r['target']['uniforms'] == ['Home', 'Away'] and new(api.set_look_player(2, bo))['target']['player']['name'] == 'Bo Test'
        # a pack from 2.14.0 with one player's band: shown as it is, not saved again until it is the team's
        api._looks[0]['target']['player'] = api._looks[1]['target']['player']
        assert 'whole team' in api.save_pack('x')['error']
        assert api.set_look_player(1, None)['ok']['looks'][0]['target']['player'] is None
        assert 'whole team' not in str(api.save_pack('x')); _texapi_wait(api, ev)


@test
def texapi_uniform_tag():
    # "Make them different for me": the question, the change to a made-up league, the pack and its undo steps follow, another pack is
    # updated, undo; franchises are refused in plain words
    from smb4 import packs, teams
    from smb4.modmgr import load_mod
    need_game()

    def saves(d):
        return [os.path.basename(_tag_league(d)), os.path.basename(_tag_league(d, franchise=True, name='Career'))]
    with _looks_api(saves) as (make, tmp, (lid, career)):
        reds, path = (bytes([1]) * 16).hex(), os.path.join(tmp, 'saves', '')
        same = open(path + lid, 'rb').read()
        # a pack made earlier, installed in the manager, for the same uniform
        api, ev = make()
        api.set_mode('equipment')
        api.add_look('catcher_mask'); api.set_look_team(1, lid, reds, ['Away'])
        mm = api._manager(); mm.add(_saved(api, ev, 'Older')['zip'])
        api, ev = make()
        api.set_mode('equipment')
        api.add_look('waistband')
        t = api.set_look_team(1, lid, reds, ['Away'])['ok']['looks'][0]['target']
        assert sorted(t['twins']) == ['Alternate 1', 'Home'] and t['warn'] and 'To keep them apart' not in ' '.join(t['warn']), t
        api.add_patch('nape', _logo(tmp))
        assert api.state()['ok']['tags'] == [] and 'error' in api.tag_apply(True)
        why = api.tag_plan(career, reds, ['Away'])['error']
        assert 'franchise' in why.lower(), why
        q = api.tag_plan(lid, reds, ['Away'])['ok']['question']
        assert 'backed up' in q and 'Away' in q and open(path + lid, 'rb').read() == same
        assert 'error' in api.tag_apply() and open(path + lid, 'rb').read() == same, 'never without a yes'
        r = api.tag_apply(True)['ok']
        assert open(path + lid, 'rb').read() != same and os.listdir(os.path.join(tmp, 'backups'))
        assert r['looks'][0]['target']['twins'] == [] == r['looks'][0]['target']['warn'] and r['patches'][0]['target']['twins'] == []
        assert [p['name'] for p in r['packs']] == ['Older'] and r['tag_warn'] is None
        now = {u['name']: u['values'] for u in api._team(lid, reds)['uniforms']}
        assert api._looks[0]['target']['uniforms'][0]['values'] == now['Away'] != now['Home']
        assert all(u['values'] == now['Away'] for h in api._looks_hist for x in h if x['target'] for u in x['target']['uniforms'])
        assert api.tag_update_packs([p['id'] for p in r['packs']]) == {'ok': 1}
        m = load_mod(packs.extract(_saved(api, ev, 'Newer')['zip'], os.path.join(tmp, 'x')))
        assert {o['op'] for o in m['ops']} == {'clothes', 'patch'}
        # already different: nothing to ask, the pack takes the uniforms as they are
        assert api.tag_plan(lid, reds, ['Away'])['ok']['question'] is None
        tag = api.state()['ok']['tags'][0]
        assert (tag['team'], tag['uniforms']) == ('Reds', ['Away']) and tag['text']
        assert 'back' in api.tag_undo(tag['id'])['ok']['question'] and len(api.state()['ok']['tags']) == 1
        r = api.tag_undo(tag['id'], True)['ok']
        assert r['tags'] == [] == r['left'] and sorted(r['looks'][0]['target']['twins']) == ['Alternate 1', 'Home']
        assert {u['name']: u['values'] for t in teams.read(path) for x in [t] if t['id'] == lid for y in x['teams'] if y['id'] == reds for u in y['uniforms']}['Away'] == now['Home']
        assert 'error' in api.tag_undo(tag['id'], True)


@test
def open_buttons_need_a_buttoned_jersey():
    # a pullover: refused in the tool; a team with both kinds: said, and only the buttoned ones get it
    from smb4 import clothes as CL
    from smb4texture_api import NO_BUTTONS, TextureApi as Api
    u = lambda name, style: {'name': name, 'values': {'JerseyStyle': style}}
    r = lambda *us: {'n': 1, 'piece': 'jersey', 'style': 'open', 'colours': {}, 'target': {'team': 'T', 'player': None, 'uniforms': list(us)}}
    me = type('A', (), {'_looks': [], '_players': lambda *a: [], '_pullover': staticmethod(Api._pullover)})()
    assert Api._look_problem(me, r(u('Home', 6))) == NO_BUTTONS and Api._look_problem(me, r(u('Home', 6), u('Away', 0))) is None
    assert 'Home' in Api._look_warnings(me, r(u('Home', 6), u('Away', 0)))[0] and not Api._look_warnings(me, r(u('Away', 0)))
    assert Api._look_warnings(me, r(u('Home', 6))) == [NO_BUTTONS] and not Api._look_warnings(me, dict(r(u('Home', 6)), style='game'))
    assert not Api._pullover(r()) and not Api._pullover(dict(r(), target=None))          # no uniform or team picked yet is another message
    assert CL.buttons({'JerseyStyle': '25'}) and not CL.buttons({'JerseyStyle': 22})


@test
def texapi_none_takes_a_necklace_off():
    # a player's necklace set to "None" with none on the team: saved (it was refused), nothing is worn, and the pack opens again with it
    from smb4 import packs
    from smb4.modmgr import load_mod
    need_game()
    who = [{66: 'Bo', 67: 'Test', 54: 3, 20: 1, 0: 0, 12: 4, 15: 2, 16: 0, 14: 0, 22: 4, 4: 1, 5: 1}]
    with _looks_api(lambda d: os.path.basename(_fake_league(d, players={1: who}))) as (make, tmp, lid):
        reds = (bytes([1]) * 16).hex()
        api, ev = make()
        api.set_mode('equipment')
        api.add_look('necklace'); api.set_look_team(1, lid, reds, ['Home'])
        api.set_look_player(1, api.list_players(lid, reds)['ok'][0]['id'])
        chain = _saved(api, ev)['zip']
        api, ev = make()
        api.open_pack(chain); _texapi_wait(api, ev)
        api.update_look(1, {'style': 'game'})
        m = load_mod(packs.extract(_saved(api, ev)['zip'], os.path.join(tmp, 'x')))
        assert [(o['piece'], o['style'], o['player']) for o in m['ops']] == [('necklace', 'game', 'Bo Test')], m['ops']
        assert "the game's own necklace for Bo Test" in m['description'], m['description']
        # nothing but the whole team's "None": no pack to make, and it says what to do
        api.set_look_player(1, None)
        n0 = len(ev)
        api.save_pack('Looks')
        try:
            _texapi_wait(api, ev); assert False, 'saved'
        except AssertionError:
            assert any(k == 'error' and 'Turn the pack off' in d for k, d in ev[n0:]), ev[n0:]


@test
def player3d_reads_the_games_own_files():
    # with a pack on in the game the view starts from the game's own rules and pictures, else a chain taken out of the pack stays on
    from smb4 import player3d as D, texturetool as T
    need_game()
    asked, orig = [], T._orig
    T._orig = lambda a, rel: asked.append(rel) or stock_file(rel)
    try:
        w = D.Wardrobe(smb4paths.ASSETS)
        assert {a + '.mt.index' for a in D.ARCHIVES} <= set(asked), asked
        worn = {p[1] for p in w.rules['parts']}
        assert not [f for f in worn if __import__("re").search(r'_[PSJ][0-9A-F]{4}N?_|G[0-9A-F]{4}_', f)]
        pic = next(a[2] for a in w.rules['args'] if a[1] == 'Layer1_AlbedoMap' and a[2] not in w._packed)
        w.picture(pic)
        assert asked[-1] == pic[len('assets/'):]
    finally:
        T._orig = orig


@test
def player3d_wears_clothes_and_patches():
    # the whole player with a pack's clothes and patches: short pants bring the knee sock, the right parts change and no others,
    # a player's patch replaces the team's on that spot
    from smb4 import clothes as CL, patches as PT, player3d as D
    from PIL import Image
    need_game()
    w, who = D.Wardrobe(smb4paths.ASSETS), D.sample()
    st = w.state(who, 'fielding')
    everyone = {'team': 'T', 'uniforms': [{'name': 'Home', 'values': {}}], 'player': None}
    me = dict(everyone, player={'name': 'A', 'values': {'Body': st['Body']}})
    look = lambda piece, style, t=everyone: {'piece': piece, 'style': style, 'colours': {}, 'target': t}
    patch = lambda place, colour, t=everyone: {'picture': Image.new('RGBA', (64, 64), colour), 'place': place, 'size': .1, 'up': 0, 'across': 0, 'turn': 0,
                                               'hide_logo': False, 'target': t}
    wear = lambda **k: {p['name']: p for p in w.dress(st, who['colours'], who['slot'], D.changes(st, **k))}
    plain = wear()
    pieces = {'pants': 'short', 'waistband': 'elastic', 'neck': 'turtle', 'necklace': 'chain_under', 'jersey': 'open'}
    for piece, style in pieces.items():
        got = wear(looks=[look(piece, style)])
        new = {n for n in got if n not in plain or got[n]['id'] != plain[n]['id']}
        assert new == {'pants': {'Pants', 'Socks'}, 'waistband': {'Pants'}, 'neck': {'HeadMesh'}, 'necklace': {'JerseyMesh'}, 'jersey': {'JerseyMesh'}}[piece], (piece, new)
        assert any(got[n]['image'] != plain.get(n, {}).get('image') for n in new), piece
    assert {n: p['id'] for n, p in wear(looks=[look('pants', 'short'), look('pants', 'game', me)]).items()} == {n: p['id'] for n, p in plain.items()}
    pull = dict(st, JerseyStyle=6)                   # a pullover stays as it is in the picture too, before and after a team is picked
    nobody = look('jersey', 'open', None)
    assert D.changes(st, looks=[nobody])['clothes'] and not D.changes(pull, looks=[nobody])['clothes'] and not D.changes(pull, looks=[look('jersey', 'open')])['clothes']
    opened = [{p['name']: p['id'] for p in w.dress(dict(st, Undershirt=v), who['colours'], who['slot'], D.changes(st, looks=[look('jersey', 'open')]))}['JerseyMesh'] for v in (0, 4)]
    assert opened[0] != opened[1]                    # skin or the undershirt shows in the opening
    got = wear(patches=[patch('nape', (255, 0, 0, 255)), patch('cap_front', (255, 0, 0, 255)), patch('thigh_left', (255, 0, 0, 255))])
    assert {n for n in got if got[n]['id'] != plain[n]['id']} == {'JerseyMesh', 'Hat', 'Pants'}
    both = D.changes(st, patches=[patch('nape', (255, 0, 0, 255)), patch('nape', (0, 255, 0, 255), me)])['patches']
    assert len(both) == 1 and both[0][1]['png'].getpixel((0, 0)) == (0, 255, 0, 255)
