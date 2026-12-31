"""The op "stains": the uniform stains add-on as an ordinary mod (smb4/addonop.py). A made-up game folder with made-up files; preparing is faked."""
import json, shutil, tempfile, zipfile
from contextlib import contextmanager

DLL = b'MZ the stains add-on'
PARK, CLOTHES, PICTURE = 'Stadium05A.mt.index', 'characters/baseball/Bodies/export/meshes/X_Jersey.DAE.mt.stream', 'characters/baseball/Props/maps/X.png.mt.stream'

class Fake:
    """What compose() gives is set by hand (self.out: rel -> bytes): the add-on part is tested here."""
    def __init__(self, tmp):
        from smb4 import staindata
        self.tmp, self.root, self.home = tmp, os.path.join(tmp, 'game'), os.path.join(tmp, 'home')
        self.assets, self.out, self.prepared, self.during, self.running = os.path.join(self.root, 'D3D12', 'assets'), {}, [], None, False
        for rel in (PARK, CLOTHES, PICTURE):
            self.put(os.path.join(self.assets, rel), b'stock ' + rel.encode())
        for n in ('game.cfg', 'steam_api64.dll'):
            self.put(os.path.join(self.root, n), b'x')
        self.program(5)
        self.numbers, self.id = dict.fromkeys(staindata.NUMBERS, 1), staindata.game_id(self.path('supermegabaseball.exe'))
        self.pristine = self.tree()
    def program(self, stamp):
        self.put(self.path('supermegabaseball.exe'), b'MZ'.ljust(60, b'\0') + (64).to_bytes(4, 'little') + b'PE\0\0' + bytes(4) + stamp.to_bytes(4, 'little') + bytes(50))
    def path(self, *p): return os.path.join(self.root, *p)
    def put(self, path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)
    def tree(self):
        return {os.path.relpath(os.path.join(a, x), self.root): open(os.path.join(a, x), 'rb').read() if x in fs else None for a, ds, fs in os.walk(self.root) for x in ds + fs}
    def op(self, **change): return {'op': 'stains', 'file': 'version.dll', 'numbers': self.numbers, 'game': self.id, **change}
    def zip(self, mid='stains', dll=DLL, ops=None):
        path = os.path.join(self.tmp, mid + '.zip')
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('mod.json', json.dumps({'id': mid, 'name': 'Uniform stains', 'version': '1', 'ops': ops or [self.op()]}))
            z.writestr('version.dll', dll)
            z.writestr('x.png', b'')
        return path
    def manager(self):
        from smb4.modmgr import Manager
        mm = Manager(home=self.home, assets=self.assets, manifest=os.path.join(self.tmp, 'acf'), check_running=False, on_log=None, saves=False)
        def compose(targets):
            assert not any(k[0] == 'addon' for k in targets)
            for rel in self.out:
                if rel in mm.state['files'] or os.path.exists(mm.game(rel)) and rel not in mm.state['added']:
                    mm.original(rel)
            return {r: b for r, b in self.out.items() if r in mm.state['files']}, {r: b for r, b in self.out.items() if r not in mm.state['files']}
        mm.compose = compose
        return mm
    def on(self, *ids):
        mm = self.manager(); mm.state['enabled'][:] = ids; mm.save()
    def apply(self):
        mm = self.manager(); mm.apply()
        return mm
    def refused(self, text, do=None):
        from smb4.modmgr import ModError
        before = self.tree()
        try:
            (do or self.apply)()
        except ModError as e:
            assert text in str(e), e
        else:
            raise AssertionError('not refused: ' + text)
        now = self.tree()
        assert now == before, (text, {k for k in now.keys() | before.keys() if now.get(k) != before.get(k)})
    def seen(self):
        """(banner of the page, extras, the add-on's line in status)"""
        mm = self.manager()
        return mm.online_state(), mm.extras(), dict(mm.status()).get('version.dll (uniform stains)')

@contextmanager
def fake():
    import hexbox
    from smb4 import addonop, staindata, stainmod
    was = hexbox.game_running, stainmod.prepare, stainmod.CACHE, stainmod.KEEP, addonop.DLLS
    tmp = tempfile.mkdtemp(prefix='smb4mm_stains_')
    try:
        t = Fake(tmp)
        stainmod.CACHE, stainmod.KEEP, addonop.DLLS = os.path.join(tmp, 'cache'), os.path.join(tmp, 'keep'), {hashlib.sha256(DLL).hexdigest()}
        hexbox.game_running = lambda: t.running
        def prepare(path, folder, numbers, game, progress):
            t.prepared.append({r: open(os.path.join(t.assets, r), 'rb').read() for r in (PARK, CLOTHES)})
            for i in range(26):
                if t.during and i == 20:
                    t.during()
                progress(i, 25)
            staindata.write(path, game, numbers, [], {})
        stainmod.prepare = prepare
        yield t
    finally:
        hexbox.game_running, stainmod.prepare, stainmod.CACHE, stainmod.KEEP, addonop.DLLS = was
        shutil.rmtree(tmp, ignore_errors=True)

def other_mod(t, mid='other'):
    t.put(os.path.join(t.home, 'mods', mid, 'x.png'), b'')
    t.put(os.path.join(t.home, 'mods', mid, 'mod.json'), json.dumps({'id': mid, 'name': mid, 'version': '1', 'ops': [{'op': 'loose', 'path': PICTURE, 'png': 'x.png'}]}).encode())


@test
def stains_mod_on_and_off():
    from smb4 import modmgr as M
    with fake() as t:
        assert t.manager().add(t.zip()) == 'stains'
        m = M.load_mod(t.manager().mod_dir('stains'))
        assert M.looks_only(m) and M.mod_category(m) == 'Team' and not M.is_pack(m)
        t.on('stains'); mm = t.apply()
        assert set(t.tree()) - set(t.pristine) == {'version.dll', 'smb4stains', r'smb4stains\stains.bin', r'smb4stains\state.json'}
        assert open(t.path('version.dll'), 'rb').read() == DLL and t.seen() == ('looks', [], 'added')
        assert sum('of 25' in l for l in mm.log) == 6, mm.log
        assert t.apply().log[-1].startswith('nothing to do') and len(t.prepared) == 1
        other_mod(t)
        for out in (lambda: t.on(), lambda: t.manager().restore(), lambda: t.manager().switch_profile('none')):       # off, restore, another profile
            t.on('stains'); t.apply()
            assert t.seen()[2] == 'added'
            if 'none' not in t.manager().profiles():
                t.manager().new_profile('none')
            out(); t.apply() if not t.manager().state['enabled'] else None
            assert t.tree() == t.pristine and t.seen() == ('original', [], None), out
        # out of the library, and the game updated in the meantime
        t.manager().use_profile('Default'); t.on('stains'); t.apply()
        t.program(6)
        assert t.seen()[2] == 'OUT OF DATE'
        import smb4mm_api
        assert 'no longer fit' in smb4mm_api.status_of(t.manager())[1]
        t.refused('get a newer version of the mod')
        shutil.rmtree(t.manager().mod_dir('stains'))
        t.manager().restore(); t.program(5)
        assert t.tree() == t.pristine and t.seen() == ('original', [], None)
        # a build of the mod manager's own list: nothing next to the program, nothing prepared
        t.manager().add(t.zip()); n = len(t.prepared)
        t.manager().apply(out_dir=os.path.join(t.tmp, 'out'))
        assert t.tree() == t.pristine and len(t.prepared) == n


@test
def stains_mod_only_our_program():
    # A downloaded mod never brings its own program; the op's file, numbers and game are what the add-on expects.
    with fake() as t:
        mm = t.manager()
        t.refused('not an add-on this mod manager knows', lambda: mm.add(t.zip('evil', b'MZ evil')))
        t.refused('unknown op', lambda: mm.add(t.zip('evil', ops=[{'op': 'addon', 'file': 'version.dll'}])))
        for text, change in (("'file' must", dict(file='../version.dll')), ("'file' must", dict(file='a/version.dll')), ("'file' must", dict(file=r'..\version.dll')), ("'file' must", dict(file='C:version.dll')),
                             ("'file' must", dict(file=7)), ("'file' must", dict(file='mod.json')), ('not in mod', dict(file='other.dll')),
                             ("'numbers' must", dict(numbers={**t.numbers, 'more': 1})), ("'numbers' must", dict(numbers={k: 1 for k in list(t.numbers)[1:]})), ("'numbers' must", dict(numbers=[1])),
                             *(("'numbers' must", dict(numbers={**t.numbers, 'a_dive': v})) for v in (-1, 2**31, 1.0, True, '1', None)),
                             ("'game' must", dict(game={'size': 5})), ("'game' must", dict(game={'size': 0, 'stamp': 1})), ("'game' must", dict(game={'size': 5, 'stamp': 2**32})), ("'game' must", dict(game=None))):
            t.refused(text, lambda: mm.add(t.zip('evil', ops=[t.op(**change)])))
        t.refused('only one', lambda: mm.add(t.zip('evil', ops=[t.op(), t.op()])))
        for path in ('version.dll', 'x/a.EXE', 'version.dll. '):
            t.refused("can't change programs", lambda: mm.add(t.zip('evil', ops=[{'op': 'loose', 'path': path, 'png': 'x.png'}])))
        assert os.listdir(os.path.join(t.home, 'mods')) == []
        # swapped in the library after it was added: before the list is read, and between that and the copying
        mm.add(t.zip()); t.on('stains')
        inside = os.path.join(mm.mod_dir('stains'), 'version.dll')
        t.put(inside, b'MZ evil')
        t.refused('not an add-on')
        t.put(inside, DLL)
        mm = t.manager(); plan = mm.plan
        def late():
            r = plan(); t.put(inside, b'MZ evil'); return r
        mm.plan = late
        t.refused('not an add-on', mm.apply)
        t.put(inside, DLL)
        t.during = lambda: t.put(inside, b'MZ evil')          # while it prepares: the checked bytes go in
        t.apply()
        assert open(t.path('version.dll'), 'rb').read() == DLL
        # two of them
        t.put(inside, DLL); mm.add(t.zip('second')); t.on('stains', 'second')
        t.refused('both bring the uniform stains')


@test
def stains_mod_other_addons():
    # Somebody else's version.dll is never touched, and named; nothing of the other mods goes in either.
    with fake() as t:
        t.manager().add(t.zip()); other_mod(t)
        t.out = {PICTURE: b'painted'}
        t.on('stains', 'other')
        t.put(t.path('version.dll'), b'MZ hex'); os.mkdir(t.path('smb4hexbox'))
        t.refused('the hex colour box. Take that one out first')
        assert t.seen()[:2] == ('offline', ['version.dll'])
        t.on('other'); t.apply()
        assert open(t.path('version.dll'), 'rb').read() == b'MZ hex' and t.seen()[1] == ['version.dll']
        t.manager().restore()
        assert open(t.path('version.dll'), 'rb').read() == b'MZ hex'
        os.rmdir(t.path('smb4hexbox')); os.remove(t.path('version.dll'))
        # ours was in, then another add-on was put over it: our folder goes, the file stays
        t.on('stains', 'other'); t.apply(); t.put(t.path('version.dll'), b'MZ hex')
        assert t.seen()[1:] == (['version.dll'], 'MISSING')
        t.manager().restore()
        assert t.tree() == {**t.pristine, 'version.dll': b'MZ hex'} and t.seen()[2] is None
        os.remove(t.path('version.dll'))
        # put in by hand: shown as looks; the list without the mod takes it out; also when its record is lost, or it was built here
        from smb4 import stainmod
        for data, lost, seen in ((DLL, False, ('looks', [], 'added')), (DLL, True, ('looks', [], 'added')), (b'MZ own build', False, ('offline', ['version.dll'], None))):
            for out in (t.apply, lambda: t.manager().restore()):
                t.put(os.path.join(t.tmp, 'made.dll'), data)
                stainmod.install(t.root, os.path.join(t.tmp, 'made.dll'), t.numbers, t.id, lambda *a: None)
                if lost:
                    os.remove(t.path('smb4stains', 'state.json'))
                assert t.seen() == seen, t.seen()
                t.out = {}; t.on(); out()
                assert t.tree() == t.pristine and t.seen() == ('original', [], None)


@test
def stains_mod_prepares_when_needed():
    with fake() as t:
        t.manager().add(t.zip()); other_mod(t); t.on('stains', 'other')
        def times():
            n = len(t.prepared); t.apply(); return len(t.prepared) - n
        t.out = {PICTURE: b'painted'}
        assert times() == 1 and times() == 0
        t.out = {PICTURE: b'painted again'}
        assert times() == 0, 'a picture is not a shape'
        for rel in (PARK, CLOTHES):
            t.out = {PICTURE: b'p', rel: b'changed'}
            assert times() == 1 and t.prepared[-1][rel] == b'changed', 'made from the installed files'
            assert times() == 0
            t.out = {PICTURE: b'p'}
            assert times() == 1 and times() == 0 and t.prepared[-1][rel] == b'stock ' + rel.encode()
        os.remove(t.path('version.dll'))
        assert t.seen()[2] == 'MISSING' and times() == 1 and t.seen()[2] == 'added'
        t.numbers['a_dive'] = 2; t.manager().add(t.zip())
        assert times() == 1 and times() == 0, 'the mod changed'
        t.put(os.path.join(t.tmp, 'acf'), b'"buildid" "2"')
        assert times() == 1 and times() == 0, 'the game was updated'


@test
def stains_mod_all_or_nothing():
    # A failure, a cancel or a started game while it prepares: the game's files, the add-on and the state are as before.
    from smb4 import stainmod
    new = 'Stadium05A.new.mt'
    with fake() as t:
        t.manager().add(t.zip()); other_mod(t)
        def fail(): raise stainmod.StainsError("can't read the game's park 07")
        def start(): t.running = True
        def full(): raise OSError(28, 'No space left on device')
        for first in ((), ('other',), ('stains', 'other')):      # from an empty game, one with other mods, and one that has the add-on
            t.out = {PICTURE: b'one', 'old.mt': b'chunk'} if first else {}
            t.on(*first); t.apply()
            state = {k: v for k, v in t.manager().state.items() if k not in ('enabled', 'profiles')}
            files = {r: h for r, h in state.pop('files').items() if h['orig'] != h['written']}
            t.out = {PARK: b'changed', new: b'new chunk', **({PICTURE: b'two'} if 'other' in first else {})}
            t.on('stains', 'other')
            for do, text in ((fail, 'park 07'), (start, 'close the game'), (full, 'No space left'), (None, 'Cancelled')):
                mm = t.manager()
                t.during = do or mm.cancel_event.set
                t.refused(text, mm.apply)
                t.running = False
                assert not mm.writing and not os.path.exists(os.path.join(t.home, 'before'))
                now = {k: v for k, v in t.manager().state.items() if k not in ('enabled', 'profiles')}
                assert {r: h for r, h in now.pop('files').items() if h['orig'] != h['written']} == files and now == state, (now, state)
            t.during = None
            t.apply()
            assert t.tree()['version.dll'] == DLL and open(os.path.join(t.assets, PARK), 'rb').read() == b'changed' and not os.path.exists(os.path.join(t.assets, 'old.mt'))
            t.manager().restore()
            assert t.tree() == t.pristine
        # killed halfway: the next start still knows its own files
        t.on('stains', 'other')
        def killed(): raise SystemExit
        mm = t.manager(); mm._put_back = lambda *a: None; t.during = killed
        try:
            mm.apply()
        except SystemExit:
            pass
        t.during = None
        t.manager().restore()
        assert t.tree() == t.pristine
        # the game is running: nothing at all happens
        mm = t.manager()
        from smb4.modmgr import ModError
        def closed(): raise ModError('the game is running')
        mm.ensure_closed = closed
        t.refused('the game is running', mm.apply)


@test
def stains_mod_leaves_a_bare_copy_alone():
    # assets without a game around them (tests, --assets): a folder "smb4stains" above them is not ours.
    with fake() as t:
        from smb4.modmgr import Manager
        bare = os.path.join(t.tmp, 'x', 'assets'); os.makedirs(bare); os.makedirs(os.path.join(t.tmp, 'smb4stains'))
        mm = Manager(home=os.path.join(t.tmp, 'home2'), assets=bare, check_running=False, on_log=None, saves=False)
        mm.apply(); mm.restore()
        assert os.path.isdir(os.path.join(t.tmp, 'smb4stains')) and not dict(mm.status())


def _stains_again(t):
    """The add-on is in, with one mod; the next Apply has to prepare again and to change two game files. -> the game folder now"""
    t.manager().add(t.zip()); other_mod(t); t.on('stains', 'other')
    t.out = {PICTURE: b'one'}; t.apply()
    t.out = {PICTURE: b'two', PARK: b'changed', 'Stadium05A.new.mt': b'new chunk'}
    return t.tree()

def _said(kind, f):
    try:
        f()
    except kind as e:
        return str(e)
    raise AssertionError('nothing was raised')


@test
def stains_mod_swapped_while_preparing():
    # Another add-on put over ours during that minute, or right after the copying: never written over, never deleted.
    from smb4 import stainmod
    from smb4.modmgr import ModError
    with fake() as t:
        before = _stains_again(t)
        t.during = lambda: t.put(t.path('version.dll'), b'MZ hex')
        assert 'something else' in _said(ModError, t.apply)
        assert t.tree() == {**before, 'version.dll': b'MZ hex'}
    with fake() as t:
        before = _stains_again(t)
        real = stainmod.install
        def swapped(*a): real(*a); t.put(t.path('version.dll'), b'MZ hex')
        stainmod.install = swapped
        try:
            assert 'version.dll was changed' in _said(ModError, t.apply)
        finally:
            stainmod.install = real
        assert t.tree() == {**before, 'version.dll': b'MZ hex'}


@test
def stains_mod_full_disk():
    # Every write and every save of the Apply fails once: all is put back, or the next Restore still finds the originals.
    import builtins
    from smb4 import modmgr as M, stainmod
    full = OSError(28, 'No space left on device')
    def nth(f, n):
        count = [0]
        def g(*a, **k):
            count[0] += 1
            if count[0] == n:
                raise full
            return f(*a, **k)
        return g
    def fail(): raise stainmod.StainsError('park 07')
    for what in ('_write', 'save'):
        for during in (None, fail):
            for n in range(1, 9):
                with fake() as t:
                    before = _stains_again(t); t.during = during
                    mm = t.manager()
                    setattr(mm, what, nth(getattr(mm, what), n))
                    try:
                        mm.apply()
                    except (M.ModError, OSError) as e:
                        assert not (what == 'save' and during and n > 1) or 'park 07' in str(e), (n, e)
                        now = t.tree()                         # all old; or all new, when only the last saves fail
                        done = not during and what == 'save' and n > 1 and all(now[os.path.join('D3D12', 'assets', *r.split('/'))] == b for r, b in t.out.items())
                        assert now == before or done, (what, n, during, now.keys() ^ before.keys())
                    else:
                        assert not during
                    t.during = None
                    t.manager().restore()
                    assert t.tree() == t.pristine, (what, n, during)
    # half written: the temporary file goes at once
    with fake() as t:
        before = _stains_again(t); mm = t.manager()
        class Half:
            def __init__(self, f): self.f = f
            def __enter__(self): return self
            def __exit__(self, *a): self.f.close()
            def write(self, b): self.f.write(b[:2]); raise full
        M.open = lambda p, *a, **k: Half(builtins.open(p, *a, **k)) if str(p).endswith('.smb4mm.tmp') else builtins.open(p, *a, **k)
        try:
            _said(OSError, lambda: mm._write(PICTURE, b'xxxx'))
        finally:
            del M.open
        assert t.tree() == before


@test
def stains_mod_log_held_open():
    # The game was started while it prepares: the running add-on holds its log. The game's files go back all the same.
    from smb4.modmgr import ModError
    with fake() as t:
        before = _stains_again(t)
        log = t.path('smb4stains', 'stains.log'); t.put(log, b'one line'); held = []
        def start():
            import ctypes
            t.put(log, b'another start')
            h = ctypes.windll.kernel32.CreateFileW(log, 0x40000000, 1, None, 3, 0, None)      # as the C add-on: others may only read
            assert h != -1; held.append(h); t.running = True
        t.during = start
        try:
            assert 'close the game' in _said(ModError, t.apply)
            assert t.tree() == {**before, r'smb4stains\stains.log': b'another start'}
        finally:
            __import__('ctypes').windll.kernel32.CloseHandle(held[0])
        t.running, t.during = False, None
        t.manager().restore()
        assert t.tree() == t.pristine


@test
def stains_mod_power_loss():
    # The power goes while it prepares: the saved state no longer says what the data was made from. A failure brings that back.
    with fake() as t:
        _stains_again(t)
        on_disk = lambda: json.load(open(os.path.join(t.home, 'state.json'))).get('stains')
        key, seen = on_disk(), []
        def look(): seen.append(on_disk()); raise SystemExit
        t.during = look
        _said(SystemExit, t.apply)
        assert key and seen == [None] and on_disk() == key
        mm = t.manager(); mm._put_back = lambda *a: None          # nothing after that moment happens
        _said(SystemExit, mm.apply)
        t.during = None
        t.out = {PICTURE: b'one'}
        n = len(t.prepared); t.apply()
        assert len(t.prepared) == n + 1 and on_disk() == key


@test
def stains_mod_shareable():
    # smb4mm check and the catalog take this one program, and no other in any package.
    from smb4 import catalog, modcheck
    from smb4.modmgr import ModError
    with fake() as t:
        def get(path, **more):
            data = open(path, 'rb').read()
            mid = os.path.basename(path)[:-4]
            return catalog.get(t.manager(), {'id': mid, 'kind': 'mod', 'url': path, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}, say=lambda s: None)
        def report(path):
            d = path[:-4]
            with zipfile.ZipFile(path) as z:
                z.extractall(d)
            return modcheck.check(d)
        good = t.zip()
        r = report(good)
        assert r.shareable and get(good) == 'stains', r.lines()
        loose = [{'op': 'loose', 'path': PICTURE, 'png': 'x.png'}]
        more = t.zip('more')
        with zipfile.ZipFile(more, 'a') as z:
            z.writestr('sub/version.dll', DLL)
        for path in (t.zip('unused', ops=loose), more, t.zip('evil', b'MZ evil')):
            assert not report(path).shareable, path
            _said(ModError, lambda: get(path))
        assert os.listdir(os.path.join(t.home, 'mods')) == ['stains']


@contextmanager
def _replace_fails(when):
    """os.replace says no where when(source, target); gives the list of (source, target) it was asked for."""
    real, asked = os.replace, []
    def replace(a, b, **k):
        asked.append((str(a), str(b)))
        if when(str(a), str(b)):
            raise OSError(28, 'No space left on device')
        return real(a, b, **k)
    os.replace = replace
    try:
        yield asked
    finally:
        os.replace = real

def _fails_preparing(t, then=lambda: None):
    from smb4 import stainmod
    def during(): then(); raise stainmod.StainsError('park 07')
    t.during = during


@test
def stains_mod_put_back_troubles():
    from smb4.modmgr import ModError
    old = os.sep + 'before' + os.sep
    with fake() as t:                                          # nothing in the way: written anew, so the files get the game folder's permissions
        before = _stains_again(t); _fails_preparing(t)
        with _replace_fails(lambda a, b: False) as asked:
            assert 'park 07' in _said(ModError, t.apply)
        assert t.tree() == before and [a for a, b in asked if old in a and not a.endswith('state.json')] == [], asked
    with fake() as t:                                          # nothing can be moved out of "before"
        before = _stains_again(t); _fails_preparing(t)
        with _replace_fails(lambda a, b: old in a):
            assert 'park 07' in _said(ModError, t.apply)
        assert t.tree() == before
        t.during = None; t.manager().restore()
        assert t.tree() == t.pristine
    with fake() as t:                                          # one file of the game is held open
        before = _stains_again(t); late = []; _fails_preparing(t, lambda: late.append(1))
        with _replace_fails(lambda a, b: late and b.endswith('Stadium05A.mt.index')):
            assert 'Not everything' in _said(ModError, t.apply)
        now, park = t.tree(), os.path.join('D3D12', 'assets', PARK)
        assert now.pop(park) == b'changed' and now.pop(os.path.join('D3D12', 'assets', 'Stadium05A.new.mt')) == b'new chunk'
        assert now == {k: v for k, v in before.items() if k != park} and not os.path.exists(os.path.join(t.home, 'before'))
        t.during = None; t.manager().restore()
        assert t.tree() == t.pristine


@test
def stains_mod_keeps_the_real_original():
    # A mod is turned off in the Apply that fails, and the saved state can't be put back at once: its file must never count as the game's own.
    from smb4.modmgr import ModError
    for saves_fail in (False, True):
        with fake() as t:
            _stains_again(t)
            t.on('stains'); t.out = {PARK: b'changed'}
            late = []; _fails_preparing(t, lambda: late.append(1))
            state = lambda b: b.endswith(os.sep + 'state.json')
            with _replace_fails(lambda a, b: late and (state(a) or saves_fail and state(b) or b.endswith('Stadium05A.mt.index'))):
                assert 'Not everything' in _said(ModError, t.apply)
            t.during = None
            if saves_fail:                                     # then nothing was moved: the saved state fits the folder
                assert open(os.path.join(t.assets, PICTURE), 'rb').read() == t.pristine[os.path.join('D3D12', 'assets', *PICTURE.split('/'))]
            t.manager().restore()
            assert t.tree() == t.pristine, saves_fail
            t.on('stains', 'other'); t.out = {PICTURE: b'three'}; t.apply()
            assert open(os.path.join(t.home, 'originals', *PICTURE.split('/')), 'rb').read() == b'stock ' + PICTURE.encode(), saves_fail
            t.manager().restore()
            assert t.tree() == t.pristine


@test
def stains_mod_copies_never_stay():
    # The copies in "before" must not keep a full disk full.
    full = OSError(28, 'No space left on device')
    with fake() as t:
        before, old = _stains_again(t), os.path.join(t.home, 'before')
        real = shutil.copyfile
        def half(a, b, **k):
            real(a, b, **k)
            if str(b).startswith(old):
                raise full
        shutil.copyfile = half
        try:
            _said(OSError, t.apply)
        finally:
            shutil.copyfile = real
        assert t.tree() == before and not os.path.exists(old), 'the copying failed'
        mm = t.manager()
        def save(): raise full
        mm.save = save
        _said(OSError, mm.apply)
        assert t.tree() == before and not os.path.exists(old), 'the saving failed'
        t.put(os.path.join(old, 'x'), b'from a killed Apply')
        mm, seen = t.manager(), []
        mm.backup_saves = lambda label: seen.append(os.path.exists(old))
        mm.restore()
        assert seen == [False] and t.tree() == t.pristine, 'Restore needs the room for its save backup'


@test
def stains_mod_cancel_says_what_is_true():
    # While the stains are prepared the game's files are already in: they are put back, so "nothing was written" would be wrong.
    import smb4mm_api as A
    from smb4.modmgr import Cancelled
    with fake() as t:
        t.manager().add(t.zip()); other_mod(t)
        t.out = {PARK: b'changed'}; t.on('stains', 'other')
        api, said = A.MmApi(home=t.home, game=t.root), []
        api._emit = lambda k, d=None: said.append(d)
        def cancel(mm):
            api._busy, api._job_mm = True, mm
            assert api.cancel() == {'ok': True}
        def run(mm):
            try:
                mm.apply(); raise AssertionError('not cancelled')
            except Cancelled as e:
                return str(e)
        mm = t.manager(); t.during = lambda: cancel(mm)
        assert run(mm) == 'Cancelled: your game is as it was before.'
        assert said.pop() == 'Cancelling... (your game is put back as it was before)'
        mm = t.manager(); cancel(mm)                          # before anything is written
        assert run(mm) == 'Cancelled: nothing was written to the game.'
        assert said.pop() == 'Cancelling... (stops before anything is written to the game)'
        # a restore can't be cancelled, so the window must not say it stops
        t.during = None; t.apply(); mm = t.manager(); was = mm._restore_one
        def restoring(rel):
            api._busy, api._job_mm = True, mm
            assert api.cancel() == {'ok': False} and api.close_request() == {'ok': 'busy_writing'}
            was(rel)
        mm._restore_one = restoring; mm.restore()
        assert said and all(s.startswith('Already writing') for s in said) and not mm.writing and t.tree() == t.pristine


@test
def stains_mod_progress_line_is_whole():
    # The step line under the job's name showed the first 69 characters.
    import re, subprocess
    node = shutil.which('node')
    if not node:
        raise Skip('node not found')
    with fake() as t:
        t.manager().add(t.zip('uniform-stains')); t.on('uniform-stains')
        line = next(l for l in t.apply().log if '10 of 25' in l)
    fn = re.search(r'function humanizeStep.*?\n}', open(os.path.join(ROOT, 'tools', 'ui', 'mm.js'), encoding='utf-8').read(), re.S)[0]
    got = json.loads(subprocess.run([node, '-e', fn + ';console.log(JSON.stringify(humanizeStep(process.argv[1])))', line], capture_output=True, text=True, check=True).stdout)
    assert got == line and 'about a minute' in got, got


@test
def stains_mod_cancel_during_the_save_backup():
    # Nothing is written yet then: the window says so, and the cancel counts, for Apply and Restore.
    import smb4mm_api as A
    from smb4.modmgr import Cancelled
    with fake() as t:
        t.manager().add(t.zip()); other_mod(t); t.on('other')
        api, said = A.MmApi(home=t.home, game=t.root), []
        api._emit = lambda k, d=None: said.append(d)
        def go(what):
            before, mm = t.tree(), t.manager()
            def backup(label):
                api._busy, api._job_mm = True, mm
                assert api.close_request() == {'ok': 'ask_cancel'} and api.cancel() == {'ok': True}
            mm.backup_saves = backup
            try:
                getattr(mm, what)(); raise AssertionError('not cancelled')
            except Cancelled as e:
                assert str(e) == 'Cancelled: nothing was written to the game.', e
            assert said.pop() == 'Cancelling... (stops before anything is written to the game)' and t.tree() == before and not mm.writing
        t.out = {PICTURE: b'one'}; go('apply')
        t.apply(); assert t.tree() != t.pristine; go('restore')
        t.manager().restore(); assert t.tree() == t.pristine


@test
def stains_mod_cancel_is_never_lost():
    # The window's thread asks while the job's thread starts writing: either the cancel counts or the window says no.
    import threading
    from smb4.modmgr import Cancelled
    with fake() as t:
        won = set()
        for i in range(400):
            mm, gate, got = t.manager(), threading.Barrier(2), []
            def ask():
                gate.wait(); got.append(mm.request_cancel())
            th = threading.Thread(target=ask); th.start(); gate.wait()
            for _ in range(i % 20): pass
            try:
                mm.start_writing(); stopped = False
            except Cancelled:
                stopped = True
            th.join(); assert got == [stopped] and mm.writing != stopped, (got, stopped)
            won.add(stopped)
        # a cancel in the add-on's last step, and one after the job is through
        t.manager().add(t.zip()); t.on('stains'); mm = t.manager(); answers = []
        said = mm.say
        def say(line):
            if '25 of 25' in line: answers.append(mm.request_cancel())
            said(line)
        mm.say = say; mm.apply()
        assert answers == [False] and mm.request_cancel() is False and not mm.writing
        mm = t.manager(); mm._applied = lambda *a: answers.append(mm.request_cancel()); mm.apply()      # nothing to do
        assert answers == [False, False]
