"""Gear per player and per uniform, hidden uniform changes in a save, and looks shared with an opponent (loaded by run.py)."""


def _tag_league(folder, opts=None, players=None, franchise=False, name='Tag League'):
    """A made-up custom league save with the tables uniformtag reads. opts: {team name: {uniform: values}}."""
    import sqlite3, zlib
    from smb4 import teams as T
    gid = '0A1B2C3D-0000-4000-8000-%012X' % (sum(name.encode()) + franchise)
    c = sqlite3.connect(':memory:')
    c.executescript('''create table t_leagues(GUID blob, originalGUID blob, name text, allowedTeamType int);
        create table t_teams(GUID blob primary key, originalGUID blob, teamName text, isBuiltIn int, isHistorical int);
        create table t_team_local_ids(localID integer primary key, GUID blob);
        create table t_team_attributes(teamLocalID int, optionKey int, colorKey int, optionValueInt int, optionValueFloat float,
            optionValueText text, optionType int not null);
        create unique index o on t_team_attributes(teamLocalID, optionKey); create unique index c on t_team_attributes(teamLocalID, colorKey);
        create table t_franchise(GUID blob); create table t_seasons(GUID blob); create table t_playoffs(GUID blob);
        create table t_stats(n int); pragma user_version = 1625;''')
    c.execute('insert into t_leagues values(?, null, ?, 1)', (bytes.fromhex(gid.replace('-', '')), name))
    base = dict(JerseyStyle=0, PantPattern=0, SockPattern=0, Stirrups=0, JerseyLabelFont=7, JerseyLabelOutlineStyle=3, FrontNumberLoc=1)
    for i, (team, unis) in enumerate((opts or {'Reds': {'Home': {}, 'Away': {}, 'Alternate 1': {}}, 'Blues': {'Home': {'JerseyStyle': 4}}}).items(), 1):
        c.execute('insert into t_teams values(?, null, ?, 0, 0)', (bytes([i] * 16), team))
        c.execute('insert into t_team_local_ids values(?, ?)', (i, bytes([i] * 16)))
        add = lambda kind, key, v, ty: c.execute(f'insert into t_team_attributes(teamLocalID, {kind}, optionValueInt, optionType) values(?, ?, ?, ?)', (i, key, v, ty))
        for k, v in zip(T.TEAM_KEYS, (i, 14, 28)):
            add('optionKey', k, v, 0)
        for uni, values in unis.items():
            for k, v in zip(T.SLOTS[uni], {**base, **values}.values()):
                add('optionKey', k, v, 0)
            for n, k in enumerate(T.COLOURS[uni].values()):
                add('colorKey', k, 4278190080 + n if n % 2 else n % 5, 3 if n % 2 else 1)
    if franchise:
        c.execute("insert into t_franchise values(x'01')")
    c.commit()
    os.makedirs(folder, exist_ok=True)
    p = os.path.join(folder, f'league-{gid}.sav')
    with open(p, 'wb') as f:
        f.write(zlib.compress(c.serialize(), 1))
    open(p[:-4] + '.hash', 'wb').write(b'\1\2\3\4')
    return p


def _tag_mm(tmp, saves):
    from smb4.modmgr import Manager
    return Manager(home=os.path.join(tmp, 'home'), assets=os.path.join(tmp, 'assets'), check_running=False, on_log=None,
                   saves=saves, save_backups=os.path.join(tmp, 'backups'))


def _save_edit(path, sql, *a):
    """What the game or the team editor would do to the save."""
    import sqlite3, zlib
    c = sqlite3.connect(':memory:'); c.deserialize(zlib.decompress(open(path, 'rb').read()))
    c.execute(sql, a); c.commit()
    open(path, 'wb').write(zlib.compress(c.serialize(), 1))


def _raises(fn, *words):
    from smb4.modmgr import ModError
    try:
        fn()
    except ModError as e:
        assert all(w in str(e) for w in words), e
        return str(e)
    raise AssertionError('no error: ' + ' '.join(words))


@test
def uniform_colour_keys():
    # The colour rows a hidden change paints: teams.COLOURS against the names and ids in the game's own rulebook.
    import struct
    from smb4 import teams as T
    from smb4.charmac import CharMac
    m = CharMac(open(lab('lab/structure/Characters.mac.phyre'), 'rb').read())
    l = m.c.list_of('ColorOption'); size = (l.arrays - l.objects) // l.count
    ids = {v.decode(): struct.unpack_from('<I', m.d, l.objects + size * k + 27)[0] for (k, s), v in m.strings(l.index).items() if s == 26}
    for uni, keys in T.COLOURS.items():
        end = {'Home': '', 'Away': '_Away'}.get(uni) if uni in ('Home', 'Away') else '_Alt_' + uni[-1]
        assert {n: ids[n + end] for n in keys} == keys, (uni, keys)


@test
def uniform_tag_round_trip():
    # plan -> apply -> played on -> undo on a made-up save: only the named rows change, everything else and the .hash stay,
    # the saves are zipped first, and a crash at any point leaves a whole save.
    import json, tempfile, zipfile
    from smb4 import teams as T, uniformtag as U
    with tempfile.TemporaryDirectory() as tmp:
        saves = os.path.join(tmp, 'saves'); p = _tag_league(saves); mm = _tag_mm(tmp, saves)
        lid, reds, raw = os.path.basename(p), (bytes([1]) * 16).hex(), open(p, 'rb').read()
        pl = U.plan(lid, reds, ['Home', 'Away'], saves)
        assert pl['ok'] and [x['uniform'] for x in pl['changes']] == ['Home', 'Away'], pl            # Alternate 1 looks like both
        pl = U.plan(lid, reds, ['Home', 'Away', 'Alternate 1'], saves)
        assert [(x['uniform'], x['seen']) for x in pl['changes']] == [('Away', 'no'), ('Alternate 1', 'no')] and 'backed up' in pl['question']
        assert pl['changes'][0]['rows'][0] == {'kind': 'optionKey', 'key': 80, 'old': [0, 0], 'new': [1, 0]}
        assert [(r['key'], r['new']) for r in pl['changes'][0]['rows'][1:]] == [(54, [4278190089, 3]), (55, [4278190089, 3])], pl['changes'][0]
        assert json.loads(json.dumps(pl)) == pl and open(p, 'rb').read() == raw
        assert len({json.dumps(v, sort_keys=True) for v in pl['after'].values()}) == 3
        _raises(lambda: U.apply(pl, mm, saves=saves), 'Change the save?')                     # not without the player's yes
        # a crash while writing: the save is whole, nothing is noted
        real = os.replace
        def broken(a, b):
            if str(b).endswith('.sav'):
                raise OSError('power cut')
            return real(a, b)
        os.replace = broken
        try:
            _raises(lambda: U.apply(pl, mm, True, saves), 'It is as it was')
        finally:
            os.replace = real
        assert open(p, 'rb').read() == raw and U.tags(mm) == [] and sorted(os.listdir(saves)) == sorted([lid, lid[:-4] + '.hash'])
        # the game is open, no backup possible, a save outside the backed-up folder: not touched
        def running():
            raise U.ModError('the game is running')
        mm.ensure_closed = running; _raises(lambda: U.apply(pl, mm, True, saves), 'running'); del mm.ensure_closed
        mm.backup_saves = lambda label: None; _raises(lambda: U.apply(pl, mm, True, saves), 'backed up'); del mm.backup_saves
        mm.saves = os.path.join(tmp, 'home'); _raises(lambda: U.apply(pl, mm, True, saves), 'not in the folder'); mm.saves = saves
        assert open(p, 'rb').read() == raw and U.tags(mm) == []
        rec = U.apply(pl, mm, True, saves)
        z = os.path.join(tmp, 'backups', rec['backup'])
        assert zipfile.ZipFile(z).read(lid) == raw and open(p[:-4] + '.hash', 'rb').read() == b'\1\2\3\4'
        got = {u['name']: u['values'] for u in T._league(p)['teams'][1]['uniforms']}
        assert got == pl['after'] and T._league(p)['teams'][0]['name'] == 'Blues' and U.plan(lid, reds, list(got), saves)['changes'] == []
        _raises(lambda: U.apply(pl, mm, True, saves), 'changed since')
        # played on, one tagged uniform restyled in the editor, the other's sock colour changed: undo leaves the player's own changes
        _save_edit(p, 'insert into t_stats values(7)')
        _save_edit(p, 'update t_team_attributes set optionValueInt = 5 where teamLocalID = 1 and optionKey = 118')
        r = U.undo(rec['id'], mm, saves)
        assert r['restored'] == ['Away'] and r['left'] == ['Alternate 1'] and U.tags(mm) == []
        assert r['after']['Away'] == pl['before']['Away'] and r['after']['Alternate 1']['SockPattern'] == 5
        # a clean round: undo gives back every row
        p = _tag_league(saves); one = U._tables(U._open(p)[1])
        rec = U.apply(U.plan(lid, reds, ['Home', 'Away', 'Alternate 1'], saves), mm, True, saves)
        assert U._tables(U._open(p)[1]) != one
        U.undo(rec['id'], mm, saves)
        assert U._tables(U._open(p)[1]) == one
        _raises(lambda: U.undo(rec['id'], mm, saves), 'not in the list')


@test
def uniform_tag_refuses():
    # Saves that are never written, uniforms that can't be told apart, and another team's values are not taken.
    import tempfile
    from smb4 import uniformtag as U
    reds, twin = (bytes([1]) * 16).hex(), {'Home': {}, 'Away': {}}
    why = lambda s, p, n=('Home', 'Away'): U.plan(os.path.basename(p), reds, list(n), s)['why'] or ''
    with tempfile.TemporaryDirectory() as tmp:
        assert 'franchise' in why(tmp, _tag_league(tmp, franchise=True))
        p = _tag_league(tmp)
        for sql, word in (("insert into t_seasons values(x'01')", 'season'), ('pragma user_version = 1700', 'format changed')):
            _save_edit(p, sql); assert word in why(tmp, p), (sql, why(tmp, p)); p = _tag_league(tmp)
        _save_edit(p, 'update t_teams set isBuiltIn = 1'); assert "game's own" in why(tmp, p); p = _tag_league(tmp)
        assert 'no uniform called' in why(tmp, p, ['Alternate 6'])
        for bad in ('season-1.sav', '../x.sav', 'master.sav', None):
            _raises(lambda: U.plan(bad, reds, ['Home'], tmp), 'pick a league')
        p = _tag_league(tmp, {'Reds': {k: {'SockPattern': 2} for k in ('Home', 'Away', 'Alternate 1')}})
        assert "can't be told apart" in why(tmp, p, ('Home', 'Away', 'Alternate 1'))
        # Blues already wear stripes 1 with everything else the same: the Reds get stripes 2
        p = _tag_league(tmp, {'Reds': twin, 'Blues': {'Home': {'SockPattern': 1}}})
        _save_edit(p, 'update t_team_attributes set optionValueInt = 1 where optionKey = 2')
        assert U.plan(os.path.basename(p), reds, ['Home', 'Away'], tmp)['after']['Away']['SockPattern'] == 2


@test
def uniform_tag_test_league_copy():
    # The same on a copy of the real test league: every team with look-alikes gets a plan; one is written and undone.
    import shutil, tempfile
    from smb4 import teams as T, uniformtag as U
    src = test_league()
    with tempfile.TemporaryDirectory() as tmp:
        saves = os.path.join(tmp, 'saves'); os.makedirs(saves)
        p = shutil.copy2(src, saves); mm = _tag_mm(tmp, saves); lid = os.path.basename(p); done = 0
        one = U._tables(U._open(p)[1])
        for t in T._league(p)['teams']:
            names = [u['name'] for u in t['uniforms']]
            pl = U.plan(lid, t['id'], names, saves)
            assert pl['ok'], pl['why']
            assert all(list(pl['after'].values()).count(v) == 1 for v in pl['after'].values())
            if pl['changes'] and not done:
                rec = U.apply(pl, mm, True, saves); done = 1
                assert {u['name']: u['values'] for x in T._league(p)['teams'] if x['id'] == t['id'] for u in x['uniforms']} == pl['after']
                assert U.undo(rec['id'], mm, saves)['left'] == [] and U._tables(U._open(p)[1]) == one
        if not done:
            raise Skip('no look-alike uniforms in the test league')


@test
def uniform_tag_updates_packs():
    # A pack made for the old values: found, and rewritten in the library and in its zip; a shared look becomes one each.
    import json, tempfile, zipfile
    from smb4 import uniformtag as U
    u = lambda sock, **k: dict(JerseyStyle=0, PantPattern=0, SockPattern=sock, Stirrups=0, HomePark=2, **k)
    look = lambda uni, wears, colour='#112233': {'op': 'gear_colour', 'piece': 'elbow_guard', 'colours': {'base': colour}, 'uniform': uni, 'team': 'Reds', 'wears': wears}
    change = {'team': 'Reds', 'before': {'Home': u(0), 'Away': u(0), 'Alternate 1': u(3)}, 'after': {'Home': u(0), 'Away': u(1), 'Alternate 1': u(3)}}
    ops = [look(u(0), 'Home'), look(u(0, HeadShape=4), 'Away'), look(u(3), 'Alternate 1'), dict(look(dict(u(0), HomePark=3), 'Home'), team='Blues')]
    new, n = U.retarget(ops, change)
    assert n == 2 and [(o['wears'], o['uniform']['SockPattern'], 'HeadShape' in o['uniform'], o['team']) for o in new] == [
        ('Home', 0, False, 'Reds'), ('Away', 1, False, 'Reds'), ('Home', 0, True, 'Reds'), ('Away', 1, True, 'Reds'), ('Alternate 1', 3, False, 'Reds'), ('Home', 0, False, 'Blues')]
    split, n = U.retarget(ops, change, keep=False)
    assert n == 1 and [(o['wears'], o['uniform']['SockPattern']) for o in split] == [('Home', 0), ('Away', 1), ('Alternate 1', 3), ('Home', 0)]
    back, _ = U.retarget(new, {'team': 'Reds', 'before': change['after'], 'after': change['before']})
    assert len(back) == 4 and all(o['uniform']['SockPattern'] in (0, 3) for o in back)
    with tempfile.TemporaryDirectory() as tmp:
        old = os.environ.get('SMB4_TEXTURE_PACKS'); os.environ['SMB4_TEXTURE_PACKS'] = os.path.join(tmp, 'packs')
        try:
            os.makedirs(os.path.join(tmp, 'packs'))
            z = os.path.join(tmp, 'packs', 'Reds.zip')
            with zipfile.ZipFile(z, 'w') as f:
                f.writestr('mod.json', json.dumps({'id': 'reds', 'name': 'Reds', 'version': '1.0.4', 'ops': ops[:3]})); f.writestr('note.txt', 'x')
            mm = _tag_mm(tmp, None); mm.set_texture_packs(['reds'])
            assert U.packs_for(mm, change) == [{'id': 'reds', 'name': 'Reds', 'looks': 2, 'on': True}]
            assert U.update_pack(mm, 'reds', change) == 2 and U.packs_for(mm, change) == []          # doing it twice changes nothing
            with zipfile.ZipFile(z) as f:
                m = json.loads(f.read('mod.json')); assert f.read('note.txt') == b'x'
            assert m['version'] == '1.0.5' and m['ops'] == U.retarget(ops[:3], change)[0] == mm.library()['reds']['ops']
            sig = dict(mm.state['texture_packs']['reds']); mm.set_texture_packs(['reds']); assert mm.state['texture_packs']['reds'] == sig
        finally:
            os.environ.pop('SMB4_TEXTURE_PACKS') if old is None else os.environ.update(SMB4_TEXTURE_PACKS=old)


def _truth(ops, team_uniforms, players):
    """Runs gear ops through the real rule writer and answers: {(uniform, player): (elbow guard shape files, colour pictures)}
    the finished Characters.mac gives a right-handed batter at the plate."""
    from smb4 import charrules as R
    from smb4.charmac import CharMac
    from smb4.modmgr import Manager
    need_game()
    raw = open(lab('lab/structure/Characters.mac.phyre'), 'rb').read()
    mm, added = Manager(assets=smb4paths.ASSETS, check_running=False, on_log=None, saves=False), {}
    mm.original_path = stock_file
    _, new = mm._team_edit([('m', o, '.') for o in ops], bytearray(raw), {R.ASSET: [(0, len(raw))]}, {}, added)[0]
    m = CharMac(new)
    def true(i, state):
        code, _ = m.nodes[i]
        if code in (6, 7):
            o = m.options[m.leaf[i]]
            return state.get(o['category'], 0) == o['option_id']
        if code == 5:
            return not true(i + 1, state)
        a = i + 1; b = a + m.nodes[a][1]
        return (true(a, state) and true(b, state)) if code == 3 else (true(a, state) or true(b, state))
    rows = []                                                  # (is a shape, file, first node of its condition)
    for name, src in (('CharacterPartMesh', 2), ('Texture2DCharacterMaterialArgument', 15)):
        li = m.c.list_of(name).index
        cond, text = m.condition_of(li), m.strings(li)
        for (k, s), t in text.items():                         # the left guard: the one he wears
            if s == src and text.get((k, 0)) == b'ElbowGuardLeft' and (name == 'CharacterPartMesh' or b'Gear_elbow_guard' in t):
                rows.append((name == 'CharacterPartMesh', t.decode(), cond[k][0]))
    names = {(o['category'], o['option']): o['option_id'] for o in m.options}
    at_bat = {'PlayerState': names['PlayerState', 'Offense_Batting'], 'HeadGear': names['HeadGear', 'Helmet'],
              'ElbowGuard': 1, 'CurrentBattingHand': 1, 'IsMapBakedown': names['IsMapBakedown', 'False']}
    out = {}
    for u, uv in team_uniforms.items():
        for w, wv in players.items():
            hit = [r for r in rows if true(r[2], {**at_bat, **uv, **wv})]
            out[u, w] = sorted(r[1] for r in hit if r[0]), sorted(r[1] for r in hit if not r[0])
    return out, added


@test
def uniform_player_truth_table():
    # Player X in uniform A, another look for X in B, a team look in B, one for player Y in A and D, nothing in C: the finished
    # rules, evaluated for every uniform x player, give exactly that and never two shapes or two colour pictures at once.
    from smb4 import gearlook as GL
    base = dict(JerseyStyle=2, PantPattern=3, Stirrups=0, JerseyLabelFont=7, JerseyLabelOutlineStyle=3, FrontNumberLoc=1, HomePark=9, AudioStrikeout=14, AudioCrossingHome=28)
    uni = {n: dict(base, SockPattern=k) for k, n in enumerate(('A', 'B', 'C', 'D'))}
    who = lambda head, body=4: dict({c: 1 for c in GL.WHO}, Gender=0, HeadShape=head, Body=body)
    men = {'X': who(3), 'Y': who(4), 'Z': who(5), 'X-lookalike': dict(who(3), HairStyle=2)}
    def rec(style, colour, unis, player=None):
        t = {'team': 'Reds', 'uniforms': [{'name': n, 'values': uni[n]} for n in unis], 'player': player and {'name': player, 'values': men[player]}}
        return {'piece': 'elbow_guard', 'style': style, 'colours': {'shell' if style == 'shell' else 'base': colour} if colour else {}, 'target': t}
    recs = [rec('shell', '#FF0000', 'A', 'X'), rec('game', '#00FF00', 'B', 'X'), rec('shell', '#0000FF', 'B'), rec('game', None, 'B', 'Y'), rec('shell', None, 'AD', 'Y')]
    assert not [GL.problem(r, recs) for r in recs if GL.problem(r, recs)]
    ops = [o for r in recs for o in GL.ops(r)]
    other = {**uni, 'other team': dict(uni['B'], HomePark=3)}
    got, added = _truth(ops, other, men)
    pics = {}                                                  # which op made which picture: by applying its tag
    from smb4.modmgr import sha1
    import json
    for o in ops:
        if o['op'] == 'gear_colour' and o['colours']:
            pics[sha1(json.dumps(o['uniform'], sort_keys=True).encode())[:6]] = o['colours']
    look = {}
    for k, (shapes, colours) in got.items():
        assert len(shapes) == 1 and len(colours) <= 1, (k, shapes, colours)
        mine = shapes[0][len('assets/'):] in added
        look[k] = 'shell' if mine else 'game', next(iter(next(v for t, v in pics.items() if t in colours[0]).values())) if colours else None
    want = {(u, w): ('game', None) for u in other for w in men}
    want.update({('A', 'X'): ('shell', '#FF0000'), ('A', 'Y'): ('shell', None), ('D', 'Y'): ('shell', None), ('B', 'X'): ('game', '#00FF00'),
                 ('B', 'Z'): ('shell', '#0000FF'), ('B', 'X-lookalike'): ('shell', '#0000FF')})
    assert look == want, {k: (look[k], want[k]) for k in want if look[k] != want[k]}


def _look_mod(mm, mid, ops, pics=(), **more):
    import json
    d = mm.mod_dir(mid); os.makedirs(d, exist_ok=True)
    for name, data in pics:
        open(os.path.join(d, name), 'wb').write(data)
    json.dump({'id': mid, 'name': mid, 'version': '1.2.0', 'ops': ops, **more}, open(os.path.join(d, 'mod.json'), 'w'))
    mm.enable(mid)


def _look_png(colour, text=None):
    import io
    from PIL import Image, PngImagePlugin
    b, info = io.BytesIO(), PngImagePlugin.PngInfo()
    if text:
        info.add_text('Author', text)
    Image.new('RGBA', (16, 16), colour).save(b, 'PNG', pnginfo=info)
    return b.getvalue()


@test
def team_look_share():
    # One file with a team's looks: only that team's ops, no names or picture notes in it, the same check code on both PCs,
    # one library entry that is on or off as a whole, and my own look wins on a uniform both dress.
    import json, tempfile, zipfile
    from smb4 import teamlook as L
    u = lambda sock=0, **k: dict(JerseyStyle=0, PantPattern=0, SockPattern=sock, Stirrups=0, HomePark=2, **k)
    lab_ = dict(team='Reds', wears='Home')
    ops = [{'op': 'gear_colour', 'piece': 'elbow_guard', 'colours': {'base': '#112233'}, 'uniform': u(), **lab_},
           {'op': 'gear_colour', 'piece': 'elbow_guard', 'colours': {'base': '#445566'}, 'uniform': u(1, HeadShape=4), 'player': 'Secret Name', **lab_, 'wears': 'Away'},
           {'op': 'sleeve_logo', 'side': 'left', 'png': 'secret-folder-name.png', 'uniform': u(), 'size': .1, **lab_}]
    away = dict(ops[0], team='Blues', uniform=dict(u(), HomePark=3))
    with tempfile.TemporaryDirectory() as tmp:
        me, you = _tag_mm(os.path.join(tmp, 'me'), None), _tag_mm(os.path.join(tmp, 'you'), None)
        _look_mod(me, 'my-pack', ops + [away], [('secret-folder-name.png', _look_png((9, 8, 7, 200), 'Secret Name'))], author='Secret Name')
        _look_mod(me, 'old', [dict(ops[0], colours={'base': '#000000'})]); me.state['enabled'].reverse()          # my-pack is later: it wins
        r = L.export(me, 'Reds', tmp, leagues=[])
        f = r['file']
        assert os.path.basename(f) == 'Reds.smb4look' and r['looks'] == 3 and [m['id'] for m in r['mods']] == ['old', 'my-pack']
        with zipfile.ZipFile(f) as z:
            everything = b''.join(z.read(n) for n in z.namelist())
            assert sorted(z.namelist()) == ['001.png', 'look.json', 'mod.json'] and b'ecret' not in everything and b'Blues' not in everything
        data = open(f, 'rb').read(); L.export(me, 'Reds', tmp, leagues=[]); assert open(f, 'rb').read() == data
        import re
        assert re.fullmatch(r'[0-9A-Z]{4}-[0-9A-Z]{4}', r['code']) and L.read(f)['code'] == r['code'] == L.code(me, 'Reds', [])['mine']
        got = L.install(you, f, leagues=[])
        assert got['replaced'] is None and got['notes'] == [] and L.code(you, 'Reds', [])['theirs'][0]['code'] == r['code'] and not L.looks(you)[0]['on']
        you.enable(got['id']); assert len(you.plan()[0]) == 3
        assert L.code(you, 'Reds', [])['mine'] is None                                 # theirs is not mine, and is not passed on
        _raises(lambda: L.export(you, 'Reds', tmp, leagues=[]), 'none of your mods')
        # my own look for the same uniform (Home) wins there whatever it dresses; the Away one stays
        _look_mod(you, 'mine', [{'op': 'gear_style', 'piece': 'ankle_guard', 'style': 'shell', 'uniform': u(), 'team': 'Twins', 'wears': 'Home'}])
        assert sorted((m, o['op'], o['uniform']['SockPattern']) for m, o, _ in you.plan()[0].values()) == [(got['id'], 'gear_colour', 1), ('mine', 'gear_style', 0)]
        c = L.looks(you)[0]['clash']; assert 'Home' in c and 'mine' in c and 'Yours wins' in c and '2 of its 3' in c, c
        # a newer file of the same team replaces it and it stays on; another code
        m = json.load(open(os.path.join(me.mod_dir('my-pack'), 'mod.json'))); m['ops'][0]['colours']['base'] = '#112234'
        json.dump(m, open(os.path.join(me.mod_dir('my-pack'), 'mod.json'), 'w'))
        L.export(me, 'Reds', f, leagues=[]); again = L.install(you, f, leagues=[])
        assert again['replaced'] == r['code'] != again['code'] and again['id'] == got['id'] and len(L.looks(you)) == 1 and L.looks(you)[0]['on']
        _raises(lambda: L.remove(you, 'Reds'), 'disable'); you.disable(got['id']); L.remove(you, 'Reds'); assert L.looks(you) == []
        # the window's page: my teams that are on, the others' looks, a closed dialog, and a file added switched off
        import smb4mm_api as A
        assert [(x['team'], x['looks']) for x in L.mine(me)] == [('Blues', 1), ('Reds', 3)] and L.mine(me)[1]['code'] == again['code']
        api = A.MmApi(home=you.home, game=None); api._manager = lambda: you
        assert [x['team'] for x in api.looks_list()['ok']['mine']] == ['Twins'] and api.looks_list()['ok']['theirs'] == []
        api._dialog = lambda *a, **k: None; assert api.looks_add() == {'ok': None} == api.looks_export('Twins')
        api._dialog = lambda *a, **k: f; got = api.looks_add()['ok']
        assert got['team'] == 'Reds' and 'mine' in got['clash'] and not api.looks_list()['ok']['theirs'][0]['on']
        # more than looks: not shared
        _look_mod(me, 'fence', [ops[0], {'op': 'fence', 'stadium': 'Stadium01', 'distances_ft': {'left': 338, 'center': 417, 'right': 320}}])
        _raises(lambda: L.export(me, 'Reds', tmp, leagues=[]), 'more than looks')


@test
def team_look_untrusted():
    # A look file from a stranger: every broken or hostile one gives a sentence, and nothing gets into the library.
    import io, json, tempfile, zipfile
    from smb4 import teamlook as L
    u = dict(JerseyStyle=0, PantPattern=0, SockPattern=0, Stirrups=0)
    op = {'op': 'sleeve_logo', 'side': 'left', 'png': '001.png', 'uniform': u, 'team': 'Reds', 'wears': 'Home'}
    pic = _look_png((1, 2, 3, 255))
    def file(ops=None, extra=(), look=None, fix=True, raw=None):
        ops = [op] if ops is None else ops
        try:
            code = L._code(ops, {'001.png': pic}.get)
        except Exception:
            code = 'XXXX-XXXX'
        lk = {'kind': 'smb4look', 'format': 1, 'team': 'Reds', 'code': code if fix else 'AAAA-AAAA', 'mods': [], **(look or {})}
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
            for n, d in [('look.json', json.dumps(lk)), ('mod.json', raw or json.dumps({'id': 'x', 'ops': ops})), ('001.png', pic), *extra]:
                z.writestr(n, d)
        return b.getvalue()
    with tempfile.TemporaryDirectory() as tmp:
        mm, p = _tag_mm(tmp, None), os.path.join(tmp, 'a.smb4look')
        def no(data, *words):
            open(p, 'wb').write(data)
            _raises(lambda: L.install(mm, p, leagues=[]), *words)
            assert os.listdir(os.path.join(mm.home, 'mods')) == [], words
        no(b'nope'); no(file()[:-40]); no(file(fix=False), 'check code')
        for name in ('../../evil.png', 'C:/x.png', '/x.png', 'run.exe', 'sub/001.png', 'mod.json/x', '1.png'):
            no(file(extra=[(name, b'x')]), "doesn't belong")
        no(file(extra=[('002.png', b'MZ not a picture')]), 'picture')
        no(file(extra=[('002.png', _png_huge())]), 'picture')
        no(file(raw='[' * 100000)); no(file(raw=' ' * (L.MAX_JSON + 1)), 'too large')
        no(file(look={'format': 2}), 'newer'); no(file(look={'kind': 'x'})); no(file(look={'mods': [{'id': 'C:/Users/x'}]}))
        for team in ('../x', '', 'a' * 41, 7, 'x\ny'):
            no(file(look={'team': team}))
        for bad in ([], [op] * 401, ['x'], [None], [{**op, 'op': 'texture', 'archive': 'a', 'asset': 'b'}], [{**op, 'op': 'fence'}], [{**op, 'op': ['x']}],
                    [{**op, 'extra': 1}], [{**op, 'png': '../001.png'}], [{**op, 'png': ['001.png']}], [{**op, 'png': '009.png'}], [{**op, 'side': 'up'}],
                    [{**op, 'size': 1e9}], [{**op, 'size': float('nan')}], [{**op, 'uniform': {**u, 'JerseyStyle': 26}}], [{**op, 'uniform': {**u, 'JerseyStyle': True}}],
                    [{**op, 'uniform': {**u, 'Hat': 1}}], [{**op, 'uniform': {'JerseyStyle': 1}}], [{**op, 'uniform': 3}],
                    [{'op': 'gear_colour', 'piece': 'hat', 'colours': {}, 'uniform': u}], [{'op': 'gear_colour', 'piece': 'elbow_guard', 'colours': {'base': 'red'}, 'uniform': u}],
                    [{'op': 'gear_style', 'piece': 'catcher_mask', 'style': 'hockey', 'uniform': {**u, 'Gender': 0, 'HeadShape': 40}}],
                    [{'op': 'team_picture', 'path': 'characters/baseball/Heads/maps/Head_Male_01_ALB.png.mt.stream', 'png': '001.png', 'uniform': u}]):
            no(file(bad))
        open(p, 'wb').write(file()); assert L.install(mm, p, leagues=[])['looks'] == 1        # the same file without the tricks


def _png_huge():
    import struct, zlib
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 60000, 60000, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(b'0')) + chunk(b'IEND', b'')


@test
def look_values_match_the_game():
    # teamlook.VALUES (what a stranger's look may name) = the values the game's rulebook has; every op for one uniform can be shared.
    from smb4 import teamlook as L
    from smb4.modmgr import OPS
    assert set(L.OPS) == {k for k, v in OPS.items() if 'uniform' in v}
    assert all(set(OPS[k]) - {'uniform'} <= set(v) for k, v in L.OPS.items())
    from smb4.charmac import CharMac
    have = {}
    for o in CharMac(open(lab('lab/structure/Characters.mac.phyre'), 'rb').read()).options:
        have.setdefault(o['category'], set()).add(o['option_id'])
    for k, v in L.VALUES.items():
        assert have[k] == set(range(v) if isinstance(v, int) else v), k
