"""Whose saves apply and restore back up: the real ones only with the real game and the normal home. A made-up PC in temp folders."""
import shutil, tempfile, zipfile
from contextlib import contextmanager

@contextmanager
def pc(**env):
    """A PC with the game in a Steam library, its saves and the normal home, all in a temp folder. env: settings of this test."""
    from smb4 import modmgr as M
    tmp = tempfile.mkdtemp(prefix='smb4mm_pc_')
    p = lambda *a: os.path.join(tmp, *a)
    keys = ('SMB4_GAME', 'SMB4_SAVES', 'SMB4MM_SAVE_BACKUPS')
    was, old = [(M, k, getattr(M, k)) for k in ('GAME', 'MANIFEST', 'SAVE_BASE', 'default_home', 'default_save_backups')], {k: os.environ.get(k) for k in keys}
    was.append((smb4paths, 'LOCAL_CONFIG', smb4paths.LOCAL_CONFIG)); smb4paths.LOCAL_CONFIG = p('smb4.local.json')
    was.append((M.Manager, 'ensure_closed', M.Manager.ensure_closed))
    try:
        for d in ('steam/steamapps/common/smb4', 'copy'):
            os.makedirs(p(d, 'D3D12', 'assets'))
        for f, b in (('real/7656/a.sav', b'real'), ('own/a.sav', b'own'), ('steam/steamapps/appmanifest_1487210.acf', b'"buildid" "1"')):
            os.makedirs(os.path.dirname(p(f)), exist_ok=True); open(p(f), 'wb').write(b)
        M.GAME, M.MANIFEST, M.SAVE_BASE = p('steam/steamapps/common/smb4'), p('steam/steamapps/appmanifest_1487210.acf'), p('real')
        M.default_home, M.default_save_backups, M.Manager.ensure_closed = lambda: p('home'), lambda: p('backups'), lambda self: None
        for k in keys:
            os.environ.pop(k, None)
            if k in env: os.environ[k] = p(env[k])
        yield p
    finally:
        for o, k, v in was: setattr(o, k, v)
        for k, v in old.items():
            os.environ.pop(k, None)
            if v is not None: os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)

def press(p, home, game, *buttons):
    """The window's buttons -> what it said."""
    import smb4mm_api as A
    api, ev = A.MmApi(home=p(home), game=p(game)), []
    api._emit = lambda k, d=None: ev.append((k, d))
    for b in buttons:
        n = len(ev); assert 'error' not in getattr(api, b)()
        for _ in range(500):
            if any(k in ('done', 'error') for k, _ in ev[n:]) and not api._busy: break
            time.sleep(0.02)
        assert ev[-1][0] == 'done', ev
    return [str(d) for _, d in ev]

def zips(folder):
    return {f.rsplit('_', 1)[1]: {n: z.read(n) for n in z.namelist()} for f in sorted(os.listdir(folder)) for z in [zipfile.ZipFile(os.path.join(folder, f))]} if os.path.isdir(folder) else {}

REAL = 'steam/steamapps/common/smb4'

@test
def save_backup_window_real_game():
    with pc() as p:
        press(p, 'home', REAL, 'apply', 'restore')
        assert zips(p('backups')) == dict.fromkeys(('before-apply.zip', 'before-restore.zip'), {'7656/a.sav': b'real'}), zips(p('backups'))
    with pc(SMB4MM_SAVE_BACKUPS='mine') as p:
        press(p, 'home', REAL, 'apply')
        assert set(zips(p('mine'))) == {'before-apply.zip'} and not os.path.exists(p('backups'))

@test
def save_backup_failing_stops_apply_not_restore():
    # window and command line alike: no backup, no install; Restore doesn't touch the saves, so it goes on and says so
    from smb4 import modmgr as M
    import smb4mm_api as A
    with pc(SMB4MM_SAVE_BACKUPS='own/a.sav') as p:                      # a file, so no folder can be made there
        for mm in (A.make_manager(p('home'), p(REAL)), M.Manager(home=p('home'), on_log=None)):
            try:
                mm.apply(); raise AssertionError('went on without a backup')
            except M.ModError as e:
                assert 'could not back up your saves' in str(e) and 'nothing was changed' in str(e), e
            mm.log.clear(); assert mm.restore() is None
            assert any('could not be backed up' in l and 'Restore goes on' in l for l in mm.log) and mm.log[-1].startswith('restored'), mm.log
            assert not any('nothing was changed' in l for l in mm.log), mm.log
        press(p, 'home', REAL, 'restore')

@test
def save_backup_restore_only_says_when_there_is_none():
    import tkinter as tk
    from tkinter import messagebox
    import smb4mm_api as A
    was, said = [(tk, 'Tk', tk.Tk), (messagebox, 'showinfo', messagebox.showinfo), (messagebox, 'showerror', messagebox.showerror),
                 (A, 'default_home', A.default_home), (A, 'load_game_dir', A.load_game_dir)], []
    class Root:
        def withdraw(self): pass
        destroy = withdraw
    try:
        tk.Tk = Root; messagebox.showinfo = messagebox.showerror = lambda title, text: said.append(text)
        for env, none in (({}, False), ({'SMB4MM_SAVE_BACKUPS': 'own/a.sav'}, True)):
            with pc(**env) as p:
                A.default_home, A.load_game_dir = lambda: p('home'), lambda home: p(REAL)
                assert A.restore_only() == 0, said
                assert said[-1].startswith('Done:') and ('No backup of your saves was made' in said[-1]) == none, said
    finally:
        for o, k, v in was: setattr(o, k, v)

@test
def save_backup_zip_troubles():
    from smb4 import modmgr as M
    with pc() as p:
        os.utime(p('real/7656/a.sav'), (0, 0))                          # 1970: a zip's dates start in 1980
        mm = M.Manager(home=p('home'), on_log=None)
        assert mm.backup_saves('old') and set(zips(p('backups'))) == {'old.zip'}
        real_write, real_remove = zipfile.ZipFile.write, os.remove
        for err in (PermissionError(13, 'locked'), FileNotFoundError(2, 'gone'), OSError(28, 'No space left on device'), ValueError('odd')):
            def write(self, *a, **k): raise err
            zipfile.ZipFile.write = write
            try:
                mm.apply(); raise AssertionError('went on without a backup')
            except M.ModError as e:
                assert 'could not back up your saves' in str(e) and 'nothing was changed' in str(e), e
            finally:
                zipfile.ZipFile.write = real_write
            assert len(os.listdir(p('backups'))) == 1, os.listdir(p('backups'))
        for _ in range(M.KEEP_SAVE_BACKUPS + 1): mm.backup_saves('more')
        def held(path, **k):
            if str(path).endswith('.zip'): raise PermissionError(32, 'held open')
            return real_remove(path, **k)
        os.remove = held
        try:
            assert mm.backup_saves('last')                              # an old zip that can't go now goes next time
        finally:
            os.remove = real_remove
        mm.backup_saves('last'); assert len(os.listdir(p('backups'))) == M.KEEP_SAVE_BACKUPS

@test
def save_backup_uniform_change_needs_only_the_normal_home():
    # The hidden uniform change and `smb4mm saves` are about the saves: a game Steam doesn't find, or a folder set by hand, is fine.
    import contextlib as CL, io
    from smb4 import modmgr as M, uniformtag as U
    import smb4mm as C, smb4texture_api as A
    def cli(*a):
        out = io.StringIO()
        with CL.redirect_stdout(out): C.main(list(a))
        return out.getvalue()
    for env in ({}, {'SMB4_GAME': 'copy'}):
        with pc(**env) as p:
            os.remove(M.MANIFEST)
            saves = p('real/7656'); path = _tag_league(saves); raw = open(path, 'rb').read(); lid, reds = os.path.basename(path), (bytes([1]) * 16).hex()
            tool = lambda home: A.TextureApi(home=p(home), game=p(REAL))._manager()
            plan = lambda: U.plan(lid, reds, ['Home', 'Away', 'Alternate 1'], saves)
            _raises(lambda: U.apply(plan(), tool('testhome'), True, saves), 'not the usual mod manager folder')
            assert open(path, 'rb').read() == raw and not os.path.exists(p('testhome/save-backups'))
            rec = U.apply(plan(), tool('home'), True, saves)
            assert open(path, 'rb').read() != raw and os.path.exists(p('backups', rec['backup']))
            _raises(lambda: U.undo(rec['id'], tool('testhome'), saves), 'not in the list')
            U.undo(rec['id'], tool('home'), saves)
            assert plan()['changes'], 'undone'
            # the command line
            assert 'saves backed up' in cli('--home', p('home'), 'saves') and len(zips(p('backups'))) == 3
            out = cli('--home', p('testhome'), 'saves')
            assert 'not the usual mod manager folder' in out and 'no save folder' not in out, out
            assert M.Manager(home=p('home'), on_log=None).saves is None, 'Apply and Restore still need the real game'

@test
def save_backup_never_for_a_test_home_or_a_copy():
    from smb4 import modmgr as M
    for home, game in (('testhome', REAL), ('home', 'copy'), ('testhome', 'copy')):
        with pc() as p:
            said = press(p, home, game, 'apply', 'restore')
            assert not any(z for _, _, fs in os.walk(p()) for z in fs if z.endswith('.zip')), (home, game)
            assert any('not backed up' in s for s in said), said
    with pc() as p:                                                     # the command line's way: no game folder given
        assert M.Manager(home=p('testhome'), on_log=None).saves is None and M.Manager(home=p('home'), on_log=None).saves == p('real')
        os.remove(M.MANIFEST)                                           # not known to Steam: not certain
        assert M.Manager(home=p('home'), on_log=None).saves is None
    with pc(SMB4_GAME=REAL) as p:                                       # a folder somebody set may be a copy
        assert M.Manager(home=p('home'), on_log=None).saves is None

@test
def save_backup_test_with_its_own_saves():
    # a trial on a game copy: SMB4_SAVES + SMB4MM_SAVE_BACKUPS; without the second the zips go into the test home
    with pc(SMB4_SAVES='own', SMB4MM_SAVE_BACKUPS='mine') as p:
        press(p, 'testhome', 'copy', 'apply', 'restore')
        assert zips(p('mine')) == dict.fromkeys(('before-apply.zip', 'before-restore.zip'), {'a.sav': b'own'})
    with pc(SMB4_SAVES='own') as p:
        press(p, 'testhome', 'copy', 'apply')
        assert set(zips(p('testhome/save-backups'))) == {'before-apply.zip'} and not os.path.exists(p('backups'))
    for real in ('real', 'real/7656', ''):                              # the real saves, one account of them, a folder around them
        with pc(SMB4_SAVES=real) as p:
            press(p, 'testhome', 'copy', 'apply')
            assert not any(z for _, _, fs in os.walk(p()) for z in fs if z.endswith('.zip')), real
    with pc(SMB4_SAVES='own') as p:                                     # the real game keeps backing up the real saves
        press(p, 'home', REAL, 'apply')
        assert zips(p('backups')) == {'before-apply.zip': {'7656/a.sav': b'real'}}

@test
def save_backup_cancelled_restore_keeps_the_window_open():
    # "Restore and close", then Cancel: the mods are still in, so the window must not just disappear. "Cancel and close" still closes.
    import smb4mm_api as A
    from smb4 import modmgr as M
    for then, closed in (('cancel', False), (None, True)):
        with pc() as p:
            api, ev, gone, was = A.MmApi(home=p('home'), game=p(REAL)), [], [], M.Manager.backup_saves
            api._emit = lambda k, d=None: ev.append(k)
            api._destroy = lambda: gone.append(1)
            M.Manager.backup_saves = lambda self, label: api.cancel() if then else api.close_answer('cancel')
            try:
                assert 'error' not in api.close_answer('restore')
                for _ in range(500):
                    if 'cancelled' in ev and not api._busy: break
                    time.sleep(0.02)
            finally:
                M.Manager.backup_saves = was
            time.sleep(0.05)
            assert 'cancelled' in ev and bool(gone) == closed, (then, ev, gone)
