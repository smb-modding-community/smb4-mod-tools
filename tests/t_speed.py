"""Apply is quick when little changed (smb4/applycache.py), and never at the cost of a wrong file."""
import json, shutil, tempfile
from contextlib import contextmanager

MAPS = 'assets/characters/baseball/Props/maps/'
IDX = 'StaticAssetsStadiumShared.mt.index'
TAPE = 'characters/baseball/Props/maps/Bat_HandleTape_01_MSK.png.mt.stream'
NOTHING = 'nothing to do: the game already has these mods'

class FakeGame:
    """A copy of one archive and one loose picture, with two mods: 'arch' (a picture in the archive), 'tape' (the loose one)."""
    def __init__(self, tmp):
        import mtarchive
        from PIL import Image
        from smb4.modmgr import parse_index
        need_game()
        self.tmp, self.fake, self.home = tmp, os.path.join(tmp, 'assets'), os.path.join(tmp, 'home')
        os.makedirs(os.path.dirname(os.path.join(self.fake, TAPE)))
        idx = open(stock_index('StaticAssetsStadiumShared'), 'rb').read()
        open(os.path.join(self.fake, IDX), 'wb').write(idx)
        for n in parse_index(idx):
            shutil.copyfile(os.path.join(smb4paths.ASSETS, n), os.path.join(self.fake, n))
        shutil.copyfile(stock_file(TAPE), os.path.join(self.fake, TAPE))
        blob = mtarchive.inflate_archive('StaticAssetsStadiumShared', self.fake)
        ao = next(blob[o:o + n] for o, n, nm in mtarchive.clusters(blob) if nm == MAPS + 'Bat_Wood_AO.png')
        t, u = phyretex.parse(ao), phyretex.parse(phyretex.inflate(self.game(TAPE)))
        self.size = {'arch': (t['width'], t['height']), 'tape': (u['width'], u['height'])}
        ops = {'arch': {'op': 'texture', 'archive': 'StaticAssetsStadiumShared', 'asset': MAPS + 'Bat_Wood_AO.png'},
               'tape': {'op': 'loose', 'path': TAPE}}
        for mid, op in ops.items():
            d = os.path.join(self.home, 'mods', mid); os.makedirs(d)
            json.dump({'id': mid, 'name': mid, 'version': '1', 'ops': [dict(op, png='x.png')]}, open(os.path.join(d, 'mod.json'), 'w'))
            self.paint(mid, 77)
        self.pristine = self.snap()
        self.composed = []
    def paint(self, mid, grey):
        from PIL import Image
        Image.new('L' if mid == 'arch' else 'RGBA', self.size[mid], grey if mid == 'arch' else (grey, 0, 0, 255)).save(
            os.path.join(self.home, 'mods', mid, 'x.png'))
    def game(self, rel): return open(os.path.join(self.fake, rel), 'rb').read()
    def snap(self): return {os.path.relpath(os.path.join(d, f), self.fake): open(os.path.join(d, f), 'rb').read()
                            for d, _, fs in os.walk(self.fake) for f in fs}
    def manager(self, on=None):
        from smb4.modmgr import Manager
        mm = Manager(home=self.home, assets=self.fake, manifest=os.path.join(self.tmp, 'acf'), check_running=False, on_log=None, saves=False)
        if on is not None:
            mm.state['enabled'][:] = on
        real = mm._compose_group
        def counted(g, *a): self.composed.append(g[1]); return real(g, *a)
        mm._compose_group = counted
        return mm
    def apply(self, on=None):
        """-> (the files composed, not from the cache; the last log line)"""
        self.composed.clear()
        mm = self.manager(on); mm.apply()
        assert 'writing' not in json.load(open(mm.state_path))
        return sorted(self.composed), mm.log[-1]

@contextmanager
def fake_game():
    tmp = tempfile.mkdtemp(prefix='smb4mm_speed_')
    try:
        yield FakeGame(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

BOTH = ['StaticAssetsStadiumShared', TAPE]

@test
def speed_nothing_changed_does_nothing():
    with fake_game() as g:
        assert g.apply(['arch', 'tape'])[0] == BOTH
        modded = g.snap()
        assert modded != g.pristine
        st = os.path.join(g.home, 'state.json'); before = os.stat(st).st_mtime_ns
        mm = g.manager(); mm.backup_saves = mm._write = None      # neither may be called
        g.composed.clear(); mm.apply()
        assert not g.composed and mm.log == [NOTHING], mm.log
        assert os.stat(st).st_mtime_ns == before and g.snap() == modded
        # without the cache folder it composes again, and finds the game right all the same
        shutil.rmtree(os.path.join(g.home, 'cache'))
        assert g.apply() == (BOTH, NOTHING) and g.snap() == modded
        # one mod off and on again: nothing is composed (its chunk waited in the cache), the same bytes come back
        assert g.apply(['tape']) [0] == [] and g.game(IDX) == g.pristine[IDX]
        assert g.apply(['arch', 'tape'])[0] == [] and g.snap() == modded
        g.manager().restore()
        assert g.snap() == g.pristine
        assert g.apply()[0] == [] and g.snap() == modded, 'after Restore'

@test
def speed_only_what_changed_is_composed():
    from smb4 import applycache
    with fake_game() as g:
        g.apply(['arch', 'tape']); modded = g.snap()
        g.paint('tape', 200)                                                    # one mod's picture changed
        assert g.apply()[0] == [TAPE]
        t = phyretex.parse(phyretex.inflate(g.game(TAPE)))
        assert t['pixels'] == phyretex.from_image(t, os.path.join(g.home, 'mods', 'tape', 'x.png'))
        g.paint('tape', 77)
        assert g.apply()[0] == [TAPE] and g.snap() == modded
        real, applycache.code = applycache.code, lambda: 'another version of the program'
        try:
            assert g.apply()[0] == BOTH, 'new code composes everything again'
        finally:
            applycache.code = real
        open(os.path.join(g.tmp, 'acf'), 'w').write('"buildid" "2"')            # a game update: everything is composed once more
        assert g.apply()[0] == BOTH and g.apply()[1] == NOTHING and g.snap() == modded
        assert g.manager().state['build'] == '2'

@test
def speed_game_file_changed_is_put_right():
    with fake_game() as g:
        g.apply(['arch', 'tape']); modded = g.snap()
        p = os.path.join(g.fake, TAPE)
        open(p, 'wb').write(g.pristine[os.path.normpath(TAPE)])                 # Steam 'verify' put the original back
        assert g.apply()[1] != NOTHING and g.snap() == modded
        chunk = next(iter(g.manager().state['added']))
        os.remove(os.path.join(g.fake, chunk))                                  # a file of ours is gone
        assert ('MISSING' in dict(g.manager().status()).values()) and g.apply()[1] != NOTHING and g.snap() == modded
        c = os.path.join(g.fake, chunk); b = bytearray(g.game(chunk)); b[len(b) // 2] ^= 1
        open(c, 'wb').write(b)                                                  # same size, one bit
        assert g.apply()[1] != NOTHING and g.snap() == modded
        # an update changes a file we only READ: a new original picture under the mod's own one
        newer = open(stock_file(TAPE.replace('_01_', '_02_')), 'rb').read()
        open(p, 'wb').write(newer)
        assert g.apply()[0] == [TAPE]
        assert phyretex.parse(phyretex.inflate(g.game(TAPE)))['header'] == phyretex.parse(phyretex.inflate(newer))['header']
        g.manager().restore()
        assert g.game(TAPE) == newer
        # a stock chunk that is damaged is noticed, not taken from the cache
        stock = os.path.join(g.fake, next(n for n in g.pristine if n.startswith('StaticAssetsStadiumShared.') and n.endswith('.mt')))
        open(stock, 'r+b').write(b'\x00\x01\x02\x03')
        try:
            g.apply(); raise AssertionError('a damaged game file went unnoticed')
        except Exception as e:
            assert not isinstance(e, AssertionError), e

@test
def speed_damaged_cache_is_not_used():
    with fake_game() as g:
        g.apply(['arch', 'tape']); modded = g.snap(); g.manager().restore()
        for sub in ('blobs', 'entries'):
            d = os.path.join(g.home, 'cache', sub)
            assert os.listdir(d), sub
            for f in os.listdir(d):
                b = bytearray(open(os.path.join(d, f), 'rb').read()); b[len(b) // 2] ^= 1
                open(os.path.join(d, f), 'wb').write(b)
            assert g.apply()[0] == BOTH and g.snap() == modded, sub
            g.manager().restore(); assert g.snap() == g.pristine
        open(os.path.join(g.home, 'cache', 'hashes.json'), 'w').write('{"x": 3')
        from smb4 import applycache; applycache._HASHES.clear()
        assert g.apply()[0] == [] and g.snap() == modded

@test
def speed_crash_between_writes_recovers():
    class Crash(BaseException): pass
    with fake_game() as g:
        g.apply(['arch', 'tape']); modded = g.snap(); g.manager().restore()
        for start in ([], ['tape']):                      # from the plain game, and from one mod already in
            for stop in range(3):                         # die before / after each of the three files
                for after in (False, True):
                    for then in ('restore', 'apply')[bool(start):]:
                        g.apply(start); g.paint('tape', 100 + stop)
                        mm, n = g.manager(['arch', 'tape']), []
                        real = mm._write
                        def write(rel, data):
                            if len(n) == stop and not after:
                                open(mm.game(rel) + '.smb4mm.tmp', 'wb').write(data[:9]); raise Crash
                            real(rel, data); n.append(rel)
                            if len(n) == stop + 1: raise Crash
                        mm._write = write
                        try:
                            mm.apply(); raise AssertionError(f'no crash: {start} {stop}')
                        except Crash:
                            pass
                        g.paint('tape', 77)
                        if then == 'restore':
                            g.manager().restore()
                        else:
                            g.apply(['arch', 'tape']); assert g.snap() == modded, (start, stop, after)
                            g.manager().restore()
                        assert g.snap() == g.pristine, (start, stop, after, then, set(g.snap()) ^ set(g.pristine))

@test
def speed_cancel_keeps_the_game_as_it_was():
    from smb4 import modmgr as M
    with fake_game() as g:
        mm = g.manager(['arch', 'tape']); real = mm._compose_group
        def first_then_cancel(group, *a):
            mm.cancel_event.set(); return real(group, *a)
        mm._compose_group = first_then_cancel
        try:
            mm.apply(); raise AssertionError('not cancelled')
        except M.Cancelled:
            pass
        assert g.snap() == g.pristine and not mm.writing
        assert g.apply(['arch', 'tape'])[1].startswith('applied') and g.snap() != g.pristine
        g.manager().restore(); assert g.snap() == g.pristine

@test
def speed_trace_hears_every_read():
    from smb4 import applycache as C
    from PIL import Image
    import numpy as np, wave
    tmp = tempfile.mkdtemp(prefix='smb4mm_trace_')
    try:
        mods = os.path.join(tmp, 'mods', 'm'); os.makedirs(mods); p = lambda f: os.path.join(mods, f)
        Image.new('L', (4, 4)).save(p('a.png')); open(p('b.txt'), 'w').write('x'); open(p('c.bin'), 'wb').write(b'1234')
        with C.Trace({'mod': os.path.join(tmp, 'mods'), 'game': os.path.join(tmp, 'game')}) as t:
            Image.open(p('a.png')).load(); open(p('b.txt')).read(); np.fromfile(p('c.bin'), np.uint8)
            open(p('out.txt'), 'w').write('y'); os.listdir(mods)
            f = os.open(p('b.txt'), os.O_RDONLY); os.close(f)
        assert set(t.deps) == {'mod m/a.png', 'mod m/b.txt', 'mod m/c.bin', 'list mod m'}, t.deps
        open(p('b.txt')).read()
        assert len(t.deps) == 4 and C.trace() is None
        h = C.Hashes(os.path.join(tmp, 'h.json')); old = time.time() - 60
        os.utime(p('b.txt'), (old, old)); a = h.sha(p('b.txt'))
        h.d = {k: v[:4] + ['remembered'] for k, v in h.d.items()}
        assert h.sha(p('b.txt')) == 'remembered', 'an unchanged file is not read again'
        open(p('b.txt'), 'w').write('z'); os.utime(p('b.txt'), (old, old))        # same size and time, rewritten in place
        os.replace(p('b.txt'), p('d.txt')); open(p('b.txt'), 'w').write('z'); os.utime(p('b.txt'), (old, old))
        assert h.sha(p('b.txt')) not in ('remembered', a), 'another file under that name'
        assert h.sha(p('gone')) is None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
