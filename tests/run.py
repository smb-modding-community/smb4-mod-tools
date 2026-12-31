"""SMB4 regression tests. Read-only: they read the installed game and lab copies, never write to the game.
Run: python -I tests/run.py            (all, up to 8 at once)    python -I tests/run.py physics   (names containing 'physics')
     python -I tests/run.py --quick    (session start, seconds: the game build, and whether this exact code already passed)
     python -I tests/run.py --serial   (all, one after another)
More tests can live next to this file as t_<topic>.py: they are loaded into this one (same @test, Skip, lab(), ...).
Each test states a verified fact. If one fails after a game update, the fact (and the docs) need re-checking.
Missing inputs SKIP instead of failing: no game found, no test league ("Mega Baseball League", or SMB4_TEST_LEAGUE),
or a lab file not extracted yet (run `python -I tools/setup_lab.py` once). Paths: tools/smb4paths.py."""
import hashlib, os, struct, sys, time, traceback
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import smb4  # noqa: E402
import smb4paths  # noqa: E402
import phyretex  # noqa: E402,F401  (puts the user's numpy and PIL on the path, for every test)
from smb4.cluster import Cluster  # noqa: E402
import atexit, shutil as _sh, tempfile as _tf  # noqa: E402
# Never the real mod manager state: a Manager built without home= (tests that only read originals) gets a temp one.
os.environ['SMB4MM_HOME'] = _tf.mkdtemp(prefix='smb4mm_home_')
atexit.register(_sh.rmtree, os.environ['SMB4MM_HOME'], True)
TESTS = []
def test(fn): TESTS.append(fn); return fn
class Skip(Exception): pass
def lab(p):
    q = os.path.join(ROOT, p)
    if not os.path.exists(q):
        raise Skip(f'{p} missing (run: python -I tools/setup_lab.py)')
    return q
def lab_pkg(p):
    """A file of a private lab package (mods/packages/lab-*): not in the public copy -> skip."""
    q = os.path.join(ROOT, p)
    if not os.path.exists(q):
        raise Skip(f'{p} missing (private lab package, not in the public copy)')
    return q
def need_game():
    if not smb4paths.ASSETS or not os.path.isdir(smb4paths.ASSETS):
        raise Skip('game not found (set SMB4_GAME)')
def stock_index(name):
    """The game's own .mt.index of an archive, also while the player has a mod on it."""
    return stock_file(name + '.mt.index')
def stock_file(rel):
    """The game's own copy of any asset file, also while the player has a mod on it (their real smb4mm state, only read)."""
    from smb4.modmgr import Manager
    home = os.path.join(os.path.expanduser('~'), 'SMB4 Mod Manager', 'state')
    if not os.path.isfile(os.path.join(home, 'state.json')):
        return os.path.join(smb4paths.ASSETS, rel)
    return Manager(home=home, assets=smb4paths.ASSETS, check_running=False, on_log=None, saves=False).original_path(rel)
def test_league():
    f = smb4paths.find_test_league()
    if not f:
        raise Skip('test league not found (league named "Mega Baseball League", or set SMB4_TEST_LEAGUE)')
    return f

@test
def build_id_is_known():
    need_game()
    bid = smb4paths.build_id(smb4paths.MANIFEST)
    assert bid == '17068112', f'game build changed: {bid} (re-verify docs, then update this test)'

@test
def physics_reader_motor_yard():
    import phyrephys
    b = open(lab('lab/stadium/geo/phys05.phyre'), 'rb').read()
    P = phyrephys.parse(b)
    names = [m['name'] for m in P['meshes']]
    assert len(names) == 70 and names[0] == 'P_HomePlate' and names[5] == 'P_Homerun', names[:6]
    hr = [t for m in P['meshes'] if m['name'] == 'P_Homerun' for t in phyrephys.tris(m)]
    import math
    d = min(s for s, _ in phyrephys.ray_hits(hr, math.radians(45))) * phyrephys.FEET
    assert 400 < d < 410, d   # Motor Yard dead centre ~405 ft (game chart 413/414 at the alleys)

@test
def physics_live_matches_lab_copy():
    import phyrephys
    need_game()
    assert phyrephys.read_src('Stadium05') == open(lab('lab/stadium/geo/phys05.phyre'), 'rb').read(), \
        'installed Stadium05 physics differs from the pristine lab copy (mod installed or game update?)'

@test
def phyretex_mips_odd_sizes():
    """A level whose side isn't a multiple of 4 (3072x1112 -> 768x278) is padded to whole 4x4 blocks, the size
    the game's layout (level_size) expects, for every block format (Mysto Field pack crash, 2026-12-12)."""
    import site; sys.path.append(site.getusersitepackages())
    from PIL import Image
    import phyretex
    img = Image.new('RGBA', (24, 10), (200, 40, 10, 255))
    for fmt, bpp in (('BC7', 1), ('BC3', 1), ('BC5', 1), ('BC4', 0.5)):
        out = phyretex.build_mips(img, fmt)
        assert len(out) == phyretex.mip_chain_size(24, 10, bpp), (fmt, len(out), phyretex.mip_chain_size(24, 10, bpp))

@test
def cluster_parser_visual_stadium():
    c = Cluster(open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read())
    assert c.list_of('PMesh').count == 299 and c.list_of('PMeshInstance').count == 299
    assert [m[0] for m in c.members('PVertexStream')][:2] == ['m_type', 'm_offset']

@test
def character_part_decodes():
    from smb4 import charmesh
    need_game()
    segs = charmesh.parse(charmesh.load('characters/baseball/Bodies/export/meshes/Player_Male_Average_Pants_BootCut.DAE'))
    assert sorted(len(s['P']) for s in segs) == [121, 405, 1507, 1670]
    zs = [p[2] for s in segs for p in s['P']]
    assert -0.05 < min(zs) and max(zs) < 1.2   # model space: metres, z up, feet at 0

@test
def characters_mac_shape():
    p = lab('lab/structure/Characters.mac.phyre')
    c = Cluster(open(p, 'rb').read())
    assert c.list_of('CharacterPartMesh').count == 4480
    assert [m[0] for m in c.members('ConditionExpressionNode')] == ['code', 'size', 'option']

@test
def save_roundtrip_test_league():
    import smb4sav, glob, sqlite3, tempfile
    f = test_league()
    raw = open(f, 'rb').read()
    import zlib; db = zlib.decompress(raw)
    assert db[:16] == b'SQLite format 3\x00'

@test
def characters_mac_options_are_save_keys():
    p = lab('lab/structure/Characters.mac.phyre')
    c = Cluster(open(p, 'rb').read()); d = c.data; O = c.list_of('Option')
    cat = [struct.unpack_from('<I', d, O.objects + 28 * k + 1)[0] for k in range(O.count)]
    assert O.count == 1177 and cat[0] == 0                      # Gender first
    runs = []
    for x in cat:
        if not runs or runs[-1][0] != x: runs.append([x, 0])
        runs[-1][1] += 1
    sizes = dict((k, n) for k, n in runs)
    assert sizes[12] == 46 and sizes[22] == 7 and sizes[20] == 101 and sizes[8] == 7 and sizes[2] == 23

@test
def characters_mac_fixups_and_rules():
    from smb4.charmac import CharMac
    m = CharMac(open(lab('lab/structure/Characters.mac.phyre'), 'rb').read())   # decode() checks exact table sizes
    assert sum(map(len, m.P)) == 1124635 and sum(map(len, m.A)) == 104488
    assert m.options[0]['category'] == 'Gender' and len(m.options) == 1177
    conds = [v for li in range(len(m.c.lists)) for v in m.condition_of(li).values()]
    assert all(m.nodes[a][1] == n for a, n in conds) and sum(n for _, n in conds) == len(m.nodes)
    r = next(m.rules())
    assert r['extra'].endswith('Head_Female_01.DAE.mt.stream') and r['condition'] == '(Gender=Female AND HeadShape=Shape01)'

@test
def fixup_encoder_roundtrip():
    from smb4 import fixups as F
    c = Cluster(open(lab('lab/structure/Characters.mac.phyre'), 'rb').read())
    for t, size_off in (('pointer_array', 0x24), ('pointer', 0x1C), ('array', 0x14)):
        a = F.decode(c, t)
        blob = F.encode(c, t, a)
        assert F.decode_bytes(c, t, blob) == a, t
        print(f'    {t}: game {struct.unpack_from("<I", c.data, size_off)[0]} B, ours {len(blob)} B')

@test
def team_key2_is_home_park():
    # Each of the test league's 20 teams has its own park: key 2 is a bijection onto 0-19; key 23 repeats.
    import glob, zlib, sqlite3, tempfile
    f = test_league()
    tmp = os.path.join(tempfile.gettempdir(), 'smb4_test_league.sqlite')
    open(tmp, 'wb').write(zlib.decompress(open(f, 'rb').read()))
    c = sqlite3.connect(tmp)
    def vals(k):
        return [r[0] for r in c.execute(
            "select a.optionValueInt from t_team_attributes a join t_team_local_ids l on l.localID=a.teamLocalID "
            "join t_teams t on t.GUID=l.GUID where a.optionKey=? and a.colorKey is null and t.teamType=1", (k,))]
    k2, k23 = vals(2), vals(23)
    c.close()
    assert sorted(k2) == list(range(20)), k2
    assert len(set(k23)) < len(k23)

@test
def modmgr_compose_install_restore():
    # smb4mm on a COPY of the touched game files: bat package == the in-game-tested BatMod files byte for byte;
    # two mods compose in one archive; later mod wins a conflict; disable = recompose; a file the "game" replaced
    # becomes the new original; restore = pristine and no leftover chunks.
    import json, shutil, tempfile, zlib, mtarchive, phyretex
    from smb4.modmgr import Manager, parse_index
    import site; sys.path.append(site.getusersitepackages())
    from PIL import Image
    need_game()
    if not os.path.exists(os.path.join(ROOT, 'mods/packages/aluminum-bat/textures/Bat_Wood_ALB.png')):
        raise Skip('aluminum-bat package not present (its art starts from game files: not in the public copy)')
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    pack = lab('mods/legacy/aluminum-bat-pack')
    rows = [l.split(',') for l in open(os.path.join(pack, 'files.csv')).read().split('\n')[1:] if l]
    tmp = tempfile.mkdtemp(prefix='smb4mm_test_')
    try:
        fake, home = os.path.join(tmp, 'assets'), os.path.join(tmp, 'home')
        os.makedirs(os.path.join(fake, 'characters/baseball/Props/maps')); os.makedirs(os.path.join(fake, 'audio/wwise'))
        idx = 'StaticAssetsStadiumShared.mt.index'
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()) + [r[1] for r in rows if r[2] == '0']:
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))
        def snap(): return {os.path.relpath(os.path.join(d, f), fake): open(os.path.join(d, f), 'rb').read()
                            for d, _, fs in os.walk(fake) for f in fs}
        pristine = snap()
        def ff(rel): return open(os.path.join(fake, rel), 'rb').read()
        def cl(name):
            blob = mtarchive.inflate_archive('StaticAssetsStadiumShared', fake)
            return {nm: blob[o:o + n] for o, n, nm in mtarchive.clusters(blob) if name in nm}
        # second mod: Bat_Wood_AO (same archive) + a conflicting Bat_Wood_RGH, both flat grey
        t = phyretex.parse(list(cl('Bat_Wood_AO.png').values())[0])
        m2 = os.path.join(tmp, 'test-two'); os.makedirs(m2)
        Image.new('L', (t['width'], t['height']), 77).save(os.path.join(m2, 'grey.png'))
        maps = 'assets/characters/baseball/Props/maps/'
        json.dump({'id': 'test-two', 'name': 'test', 'version': '0', 'ops': [
            {'op': 'texture', 'archive': 'StaticAssetsStadiumShared', 'asset': maps + 'Bat_Wood_AO.png', 'png': 'grey.png'},
            {'op': 'texture', 'archive': 'StaticAssetsStadiumShared', 'asset': maps + 'Bat_Wood_RGH.png', 'png': 'grey.png'}]},
            open(os.path.join(m2, 'mod.json'), 'w'))
        mm = Manager(home=home, assets=fake, check_running=False)
        mm.add(lab('mods/packages/aluminum-bat')); mm.add(m2)
        # 1) bat alone == the in-game-tested BatMod output (pack/m: game-derived, only on the author's PC);
        #    elsewhere: every file the pack lists was changed
        mm.enable('aluminum-bat'); mm.apply()
        bat_out = {rel: ff(rel) for _, rel, _ in rows}
        for name, rel, added in rows:
            ref = os.path.join(pack, 'm', name)
            if os.path.exists(ref):
                assert bat_out[rel] == open(ref, 'rb').read(), rel
            elif added == '0':
                assert bat_out[rel] != pristine[os.path.normpath(rel)], rel
        bat_alb = cl('Bat_Wood_ALB.png')
        # 2) + test-two: composed in one archive, test-two wins RGH
        mm.enable('test-two'); mm.apply()
        assert cl('Bat_Wood_ALB.png') == bat_alb
        grey = phyretex.from_image(t, os.path.join(m2, 'grey.png'))
        assert list(cl('Bat_Wood_AO.png').values())[0].endswith(grey)
        assert list(cl('Bat_Wood_RGH.png').values())[0].endswith(grey)
        assert len(mm.state['added']) >= 1
        # 3) disable the bat: loose files + bank back to original, archive keeps only test-two
        mm.disable('aluminum-bat'); mm.apply()
        for _, rel, added in rows:
            if added == '0' and rel != idx:
                assert ff(rel) == pristine[os.path.normpath(rel)], rel
        assert cl('Bat_Wood_ALB.png') != bat_alb
        # 4) "game update" replaces a modded file: it becomes the new original
        mm.enable('aluminum-bat'); mm.apply()
        tape = 'characters/baseball/Props/maps/Bat_HandleTape_01_MSK.png.mt.stream'
        newer = pristine[os.path.normpath('characters/baseball/Props/maps/Bat_HandleTape_02_MSK.png.mt.stream')]
        open(os.path.join(fake, tape), 'wb').write(newer)
        mm.apply()
        want = phyretex.parse(phyretex.inflate(bat_out[tape]))
        got = phyretex.parse(phyretex.inflate(ff(tape)))  # the new original's header + the mod's pixels
        assert got['header'] == phyretex.parse(phyretex.inflate(newer))['header'] and got['pixels'] == want['pixels']
        mm.restore()
        assert ff(tape) == newer
        open(os.path.join(fake, tape), 'wb').write(pristine[os.path.normpath(tape)])
        # 5) restore = pristine, nothing left over
        assert snap() == pristine, set(snap()) ^ set(pristine)
        assert not mm.state['files'] and not mm.state['added']
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def lab_clusters():
    """Every Phyre cluster file under lab/ (lab/work excluded: scratch)."""
    out = []
    for r, ds, fs in os.walk(lab('lab')):
        ds[:] = sorted(d for d in ds if not (r == lab('lab') and d == 'work'))
        for f in sorted(fs):
            p = os.path.join(r, f)
            with open(p, 'rb') as h:
                if h.read(4) == b'RYHP': out.append(p)
    return out

@test
def cluster_writer_roundtrip_lab():
    # decode(write(decode(x))) == decode(x) for every lab cluster (header, namespace, list headers/objects/arrays,
    # user fixups, class ids/children, GPU data, all three fixup tables); with the game's own tables reused the output
    # is byte-identical. Our re-encoded tables are larger (pack type 5 only), so default output is never byte-identical.
    from smb4 import clusterwrite as W
    ps = lab_clusters()
    if not ps:
        raise Skip('no clusters under lab/ (run: python -I tools/setup_lab.py)')
    assert len(ps) >= 4, len(ps)          # setup_lab.py gives 4 (lab/work excluded); the author's lab has 58
    for p in ps:
        b = open(p, 'rb').read()
        o = W.write(W.decode(b))
        diffs = W.compare(W.decode(b), W.decode(o))
        assert not diffs, (p, diffs)
        assert len(o) >= len(b)
        assert W.write(W.decode(b), reuse_tables=True) == b, p
    print(f'    {len(ps)} clusters round-trip')

@test
def cluster_writer_longer_string():
    # Size-changing edit on the English localization (read from the game, read-only): Motor Yard's name gets longer;
    # the bytes are spliced in place, later array offsets shift by the delta, everything else is unchanged.
    from smb4 import clusterwrite as W, localization as L
    need_game()
    raw = open(os.path.join(smb4.GAME, 'D3D12', 'assets', 'localization', 'localization.en-US.mt'), 'rb').read()
    b = L.inflate(raw)
    a = W.decode(b)
    s0, obj = L.strings(a)
    key, new = 'StadiumNames/Stadium05', 'MOTOR YARD XL WRITER TEST'
    assert s0[key] == 'Motor Yard' and len(s0) == 7364
    d = W.decode(b)
    assert L.set_strings(d, {key: new}) == {key: 'in place'}
    out = W.write(d)
    e = W.decode(out)
    s1, _ = L.strings(e)
    assert s1[key] == new and {k: v for k, v in s1.items() if k != key} == {k: v for k, v in s0.items() if k != key}
    li = L.kv_list(a)
    f0 = W.find_array_fixup(a, li, obj[key], L.VALUE)
    off, delta = f0['offset'], len(new) - len('Motor Yard')
    extra = delta % 2                                   # STRING_ALIGN: string starts stay even (game blanks odd ones)
    delta += extra
    A0, A1 = a.lists[li].arrays, e.lists[li].arrays
    pad = len(A1) - len(A0) - delta                     # realign(): zero padding so the next list stays aligned
    assert 0 <= pad < 32 and A1 == A0[:off] + new.encode() + bytes(extra) + A0[off + 10:] + bytes(pad)
    assert all(f['offset'] % 2 == 0 for f in e.fixups['array'][li])
    pos = 0
    for l, al in zip(e.lists, W.class_alignments(e)):
        assert pos % al == 0, (pos, al); pos += len(l.objects) + len(l.arrays)
    for i, (x, y) in enumerate(zip(a.lists, e.lists)):
        assert x.objects == y.objects
        want = list(x.header)
        if i == li: want[2] += delta + pad; want[4] += delta + pad
        assert y.header == want, (i, x.header, y.header)
    for k in ('pointer', 'pointer_array'):
        assert a.fixups[k] == e.fixups[k]
    for i, (x, y) in enumerate(zip(a.fixups['array'], e.fixups['array'])):
        for f, g in zip(x, y):
            sh = delta if (i == li and f['offset'] > off) else 0
            assert g == dict(f, offset=f['offset'] + sh), (f, g)
    assert e.header[0x38 // 4] == a.header[0x38 // 4] + delta + pad
    assert (a.user, a.user_data, a.class_ids, a.children, a.gpu, a.namespace) == \
           (e.user, e.user_data, e.class_ids, e.children, e.gpu, e.namespace)

@test
def cluster_writer_agx_rename():
    # Same on TeamLogoComponents.agx (a list with pointer arrays too): LogoComponent 'Alien' -> a longer name.
    from smb4 import clusterwrite as W
    b = open(lab('lab/logo/agx.phyre'), 'rb').read()
    a, d = W.decode(b), W.decode(b)
    names = lambda x: {f['object']: W.string_at(x, 0, f['offset']) for f in x.fixups['array'][0]}
    n0 = names(a); obj = next(o for o, s in n0.items() if s == 'Alien')
    W.set_string(d, 0, obj, 5, 'Alien Invader From Outer Space')
    e = W.decode(W.write(d))
    n1 = names(e)
    assert n1[obj] == 'Alien Invader From Outer Space' and {**n1, obj: 'Alien'} == n0
    for k in ('pointer', 'pointer_array'):
        assert a.fixups[k] == e.fixups[k]
    assert [l.objects for l in a.lists] == [l.objects for l in e.lists]
    assert [l.arrays for l in a.lists[1:]] == [l.arrays for l in e.lists[1:]]

@test
def modmgr_strings_op():
    # smb4mm 'strings' op on a copy of the localization file: build -> our writer's .mt with the new text; empty set
    # = unchanged content (re-pack); restore = original bytes.
    import json, shutil, tempfile
    from smb4.modmgr import Manager
    from smb4 import clusterwrite as W, localization as L
    need_game()
    rel = 'localization/localization.en-US.mt'
    src = os.path.join(smb4.GAME, 'D3D12', 'assets', *rel.split('/'))
    tmp = tempfile.mkdtemp(prefix='smb4mm_strings_')
    try:
        fake, home = os.path.join(tmp, 'assets'), os.path.join(tmp, 'home')
        os.makedirs(os.path.join(fake, 'localization'))
        shutil.copyfile(src, os.path.join(fake, rel))
        orig = open(src, 'rb').read()
        for pid, mapping in (('t-repack', {}), ('t-long', {'StadiumNames/Stadium05': 'MOTOR YARD XL WRITER TEST',
                                                            'StadiumNames/Stadium01': 'Apple'})):
            m = os.path.join(tmp, pid); os.makedirs(m)
            json.dump({'id': pid, 'name': pid, 'version': '0', 'ops': [{'op': 'strings', 'path': rel, 'set': mapping}]},
                      open(os.path.join(m, 'mod.json'), 'w'))
        mm = Manager(home=home, assets=fake, check_running=False, on_log=lambda s: None)
        mm.add(os.path.join(tmp, 't-repack')); mm.add(os.path.join(tmp, 't-long'))
        mm.enable('t-repack'); mm.apply()
        got = open(os.path.join(fake, rel), 'rb').read()
        assert got != orig and not W.compare(W.decode(L.inflate(orig)), W.decode(L.inflate(got)))
        mm.enable('t-long'); mm.apply()
        s, _ = L.strings(W.decode(L.inflate(open(os.path.join(fake, rel), 'rb').read())))
        s0, _ = L.strings(W.decode(L.inflate(orig)))
        assert s['StadiumNames/Stadium05'] == 'MOTOR YARD XL WRITER TEST' and s['StadiumNames/Stadium01'] == 'Apple'
        assert sum(s[k] != s0[k] for k in s0) == 2
        mm.restore()
        assert open(os.path.join(fake, rel), 'rb').read() == orig
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def odd_strings(d):
    # PString (count-0 array) offsets must be even: the game shows odd ones blank (B1, in game). Returns the odd ones.
    return [(li, f) for li, fl in enumerate(d.fixups['array']) for f in fl if f['count'] == 0 and f['offset'] % 2]

@test
def cluster_insert_logo_component():
    # New objects: a LogoComponent + LogoComponentEntry (+ a PAssetReferenceImport for a new texture) appended to
    # TeamLogoComponents.agx, the set's PArray grown; every original object/fixup/user fixup unchanged, the result
    # self-consistent and list-aligned.
    from smb4 import clusterwrite as W, clusterinsert as I, logoagx as G
    b = open(lab('lab/logo/agx.phyre'), 'rb').read()
    a, d = W.decode(b), W.decode(b)
    c0 = G.components(a)
    assert len(c0) == 452 and [x['type'] for x in c0].count(3) == 13
    fz = next(x for x in c0 if x['name'] == 'Fuzzy')
    assert fz['entries'][0]['texture'].endswith('CreatorLogos001_L01.png')   # user fixup = BE u16 import index
    new_tex = 'assets/gui/baseball/logoeditor/CreatorLogos/LogoEditorLayer_Mod_Test_L01.png'
    i = G.add_component(d, 'B3 Writer Test', 'prop', [dict(texture=fz['entries'][0]['texture'])])
    j = G.add_component(d, 'B3 New Texture', 'prop', [dict(texture=new_tex, team_tint='TeamColor1')])
    e = W.decode(W.write(d))
    assert not W.compare(e, W.decode(W.write(e)))
    c1 = G.components(e)
    assert c1[:452] == c0 and (i, j) == (452, 453)
    assert c1[i]['name'] == 'B3 Writer Test' and c1[i]['type'] == 1 and c1[i]['entries'][0]['texture'] == fz['entries'][0]['texture']
    assert c1[j]['entries'][0]['texture'] == new_tex and c1[j]['entries'][0]['team_tint'] == 'TeamColor1'
    assert not I.check_unchanged(a, e, {0: [452, 453], 1: [817, 818], 4: [817]}, {(2, 0)})
    assert struct.unpack_from('<I', e.lists[2].objects, 0)[0] == 454
    assert not odd_strings(a) and not odd_strings(e)
    assert all(f['offset'] % 2 == 0 for f in e.fixups['array'][1])     # team-tint IStrings: even like the game's
    assert [f['target'] for f in sorted(e.fixups['pointer'][2], key=lambda f: f['array_index'])] == list(range(454))
    al, pos = W.class_alignments(e), 0
    for k, l in enumerate(e.lists):
        assert pos % al[k] == 0, (k, pos); pos += len(l.objects) + len(l.arrays)

@test
def cluster_insert_middle_and_value_array():
    # Insert in the middle renumbers later objects and every pointer to them (agx); a by-value PArray grows
    # (localization: LocalizedKeyValue copy inside the run, count in array_index and m_count).
    from smb4 import clusterwrite as W, clusterinsert as I, logoagx as G, localization as L
    b = open(lab('lab/logo/agx.phyre'), 'rb').read()
    a, d = W.decode(b), W.decode(b)
    k = I.insert_object(d, 0, 206, at=10)
    I.insert_pointer_element(d, 2, 0, 4, 0, k, index=10)
    e = W.decode(W.write(d))
    assert not I.check_unchanged(a, e, {0: [10]}, {(2, 0)})
    assert I.check_unchanged(a, e, {0: [11]}, {(2, 0)})                # the checker does catch a wrong claim
    names = [x['name'] for x in G.components(e)]
    assert names[9:12] == ['Beaver', 'Fuzzy', 'Beewolves'] and names.count('Fuzzy') == 2
    o = open(lab('lab/work/b1/orig.phyre'), 'rb').read()
    a, d = W.decode(o), W.decode(o)
    I.insert_value_element(d, 0, 0, 4, template=5, at=100)
    e = W.decode(W.write(d))
    assert not W.compare(e, W.decode(W.write(e))) and not I.check_unchanged(a, e, {1: [100]}, {(0, 0)})
    assert not odd_strings(e)
    assert struct.unpack_from('<I', e.lists[0].objects, 0)[0] == 7365 and L.strings(e)[0] == L.strings(a)[0]

@test
def localization_add_key():
    # LocalizedKeyValue: hashedKey = FNV-1a 32 of the key (7,364/7,364, en-US and ja-JP, same keys), list strictly
    # sorted by it, the 2 pointer-slot bytes 0; LocalizationDatabase m_count + pointer array_index = the only counts.
    # add_key inserts at the sorted position (also before the first element), all old strings unchanged.
    from smb4 import clusterwrite as W, clusterinsert as I, localization as L
    need_game()
    keys = {}
    for fn in ('localization.en-US.mt', 'localization.ja-JP.mt'):
        b = L.inflate(open(os.path.join(smb4.GAME, 'D3D12', 'assets', 'localization', fn), 'rb').read())
        a, d = W.decode(b), W.decode(b)
        s0, o0 = L.strings(a); keys[fn] = set(s0)
        h0 = L.hashes(a)
        assert len(s0) == 7364 and all(x < y for x, y in zip(h0, h0[1:]))
        assert all(h0[o0[k]] == L.fnv1a(k) for k in s0)
        assert {bytes(a.lists[1].objects[6 * i + 4:6 * i + 6]) for i in range(7364)} == {b'\0\0'}
        assert struct.unpack_from('<I', a.lists[0].objects, 0)[0] == 7364 and len(a.lists[0].objects) == 5
        new = {'LogoEditor/LogoComponent/Prop/B3 Writer Test': 'B3 Writer Test',
               'LogoEditor/LogoComponent/Prop/B3 New Texture': 'B3 New Texture odd',
               'B3/日本': '日本語'}
        for k, v in new.items():
            L.add_key(d, k, v)
        for bad in ('StadiumNames/Stadium05', 'LogoEditor/LogoComponent/Prop/Balloon'):
            try: L.add_key(d, bad, 'x'); assert False, bad
            except KeyError: pass
        e = W.decode(W.write(d))
        assert not W.compare(e, W.decode(W.write(e)))
        s1, o1 = L.strings(e)
        h1 = L.hashes(e)
        assert {k: v for k, v in s1.items() if k not in new} == s0 and all(s1[k] == v for k, v in new.items())
        assert all(x < y for x, y in zip(h1, h1[1:])) and all(h1[o1[k]] == L.fnv1a(k) for k in s1)
        assert struct.unpack_from('<I', e.lists[0].objects, 0)[0] == 7367
        (p,) = e.fixups['pointer'][0]
        assert (p['target'], p['array_index'], p['list']) == (0, 7367, 1)
        assert not I.check_unchanged(a, e, {1: sorted(o1[k] for k in new)}, {(0, 0)})
        assert not odd_strings(e)
        pos = 0
        for l, al in zip(e.lists, W.class_alignments(e)):
            assert pos % al == 0, (pos, al); pos += len(l.objects) + len(l.arrays)
        # a key hashing below every existing one goes to object 0; the array pointer keeps targeting object 0
        k0 = next(f'X{i}' for i in range(10 ** 6) if L.fnv1a(f'X{i}') < h0[0])
        assert L.add_key(d, k0, 'first') == 0
        e = W.decode(W.write(d))
        assert L.strings(e)[0][k0] == 'first' and L.hashes(e)[:2] == [L.fnv1a(k0), h0[0]]
        assert e.fixups['pointer'][0][0]['target'] == 0 and e.fixups['pointer'][0][0]['array_index'] == 7368
    assert keys['localization.en-US.mt'] == keys['localization.ja-JP.mt']

@test
def mtedit_size_changing_rebuild():
    # Archive rebuild with a grown cluster, a shrunk range across a chunk boundary and an appended cluster:
    # untouched chunks keep their names, the new list inflates to the edited stream.
    import random
    from smb4 import mtedit
    rnd = random.Random(4)
    data = bytes(rnd.getrandbits(8) for _ in range(30000))
    cuts = [0, 9000, 18000, 30000]
    raws, names = [], []
    for k in range(3):
        part = data[cuts[k]:cuts[k + 1]]
        raws.append(mtedit.deflate_chunk(part, k == 2)); names.append(mtedit.chunk_name('T', part))
    r = mtedit.rebuild('T', names, raws, {100: (50, b'X' * 500)}, [b'APPENDED'])
    assert r.blob == data[:100] + b'X' * 500 + data[150:] + b'APPENDED'
    assert r.names[1] == names[1] and r.names[0] != names[0] and r.names[2] != names[2]
    r = mtedit.rebuild('T', names, raws, {8000: (2000, b'Y')})       # straddles 9000: chunks 0+1 merge
    assert len(r.names) == 2 and r.names[1] == names[2] and r.blob == data[:8000] + b'Y' + data[10000:]

@test
def logo_texture_cluster_clone():
    # A new logo texture = CreatorLogos001's cluster under a new asset path (4 strings) with new pixels.
    import mtarchive, phyretex
    from smb4 import clusterwrite as W, logoagx as G
    need_game()
    blob = mtarchive.inflate_archive('FrontEndShared')
    (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm == G.TEMPLATE_TEXTURE]
    t = blob[o:o + n]
    new = 'assets/gui/baseball/logoeditor/CreatorLogos/LogoEditorLayer_Mod_Some_Longer_Test_Name_L01.png'
    x = G.texture_cluster(t, new, bytes(range(256)) * (349552 // 256) + bytes(349552 % 256))
    X = W.decode(x)
    assert not W.compare(X, W.decode(W.write(X))) and not odd_strings(X)
    assert [nm for _, _, nm in mtarchive.clusters(x)] == [new]
    p = phyretex.parse(x)
    assert (p['name'], p['format'], p['width'], p['height'], p['mips']) == (new, 'BC7_SRGB', 512, 512, 10)
    assert p['pixels'][:3] == b'\x00\x01\x02'

@test
def modmgr_reports_extras_next_to_exe():
    # S1: smb4mm status warns about anything next to the exe the game doesn't ship (runtime add-ons), so
    # "restore before online play" can't miss a proxy version.dll.
    import tempfile, shutil
    from smb4.modmgr import Manager
    tmp = tempfile.mkdtemp(prefix='smb4mm_extras_')
    try:
        g = os.path.join(tmp, 'game'); a = os.path.join(g, 'D3D12', 'assets'); os.makedirs(a)
        for f in ('game.cfg', 'steam_api64.dll', 'supermegabaseball.exe'):
            open(os.path.join(g, f), 'wb').close()
        mm = Manager(home=os.path.join(tmp, 'home'), assets=a, check_running=False, on_log=lambda s: None)
        assert mm.extras() == []
        open(os.path.join(g, 'version.dll'), 'wb').close(); os.makedirs(os.path.join(g, 'smb4addon'))
        open(os.path.join(g, '.other-tool.lock'), 'wb').close(); os.makedirs(os.path.join(g, 'other-backup'))
        assert mm.extras() == ['version.dll']   # only code the game can load counts; lock files/folders don't
        if smb4paths.GAME:   # the real game folder right now
            real = Manager(home=os.path.join(tmp, 'home2'), check_running=False, on_log=lambda s: None).extras()
            print(f'    real game folder extras: {real or "none"}')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_online_safety_by_op():
    # Texture packs T1: looks-only mods (textures, sounds, text, logos) get the online-OK state; anything else, or
    # any file next to the exe, stays offline-only.
    import tempfile, shutil, json, smb4mm_api
    from smb4 import modmgr as M
    tmp = tempfile.mkdtemp(prefix='smb4mm_online_')
    try:
        g = os.path.join(tmp, 'game'); a = os.path.join(g, 'D3D12', 'assets'); os.makedirs(a)
        for f in ('game.cfg', 'steam_api64.dll', 'supermegabaseball.exe'):
            open(os.path.join(g, f), 'wb').close()
        home = os.path.join(tmp, 'home')
        mm = M.Manager(home=home, assets=a, check_running=False, on_log=lambda s: None)
        ops = {'tex': {'op': 'texture', 'archive': 'A', 'asset': 'x.png', 'png': 'x.png'},
               'logo': {'op': 'logo_component', 'component': 'Fuzzy', 'png': 'x.png'},
               'fence': {'op': 'fence', 'stadium': 'Stadium05', 'scale': 1.0}}
        for mid, op in ops.items():
            d = os.path.join(home, 'mods', mid); os.makedirs(d)
            open(os.path.join(d, 'x.png'), 'wb').close()
            json.dump({'id': mid, 'name': mid, 'version': '1', 'ops': [op]}, open(os.path.join(d, 'mod.json'), 'w'))
        loaded = {mid: M.load_mod(mm.mod_dir(mid)) for mid in ops}
        assert [M.looks_only(loaded[m]) for m in ('tex', 'logo', 'fence')] == [True, True, False]
        mm.state['applied'] = []
        assert mm.online_state() == 'original'
        mm.state['applied'] = ['tex', 'logo']
        assert mm.online_state() == 'looks'
        mm.state['applied'] = ['tex', 'logo', 'fence']
        assert mm.online_state() == 'offline'
        mm.state['applied'] = ['tex', 'gone']          # a mod that no longer loads counts as offline
        assert mm.online_state() == 'offline'
        mm.state['applied'] = ['tex', 'logo']
        # final review (2026-12-11): the bar only fails toward red. apply() records whether what it applied was
        # looks-only; editing the library afterwards (a looks-only copy over an applied fence mod) changes nothing
        mm.compose = lambda targets: ({}, {})        # no stadium in this fake game: compose nothing, keep the flow
        mm.state['enabled'][:] = ['tex', 'fence']
        mm.apply()
        assert mm.state['applied_looks'] is False and mm.online_state() == 'offline' and not mm.looks_outdated()
        json.dump({'id': 'fence', 'name': 'fence', 'version': '2', 'ops': [ops['tex']]},
                  open(os.path.join(home, 'mods', 'fence', 'mod.json'), 'w'))
        assert M.looks_only(M.load_mod(mm.mod_dir('fence')))
        assert mm.online_state() == 'offline', 'library edited after apply must not turn the bar green'
        assert M.Manager(home=home, assets=a, check_running=False, on_log=lambda s: None).online_state() == 'offline'
        assert mm.looks_outdated() and smb4mm_api.status_of(mm)[0::2] == ('offline', True), 'red, but Apply is offered'
        mm.apply()
        assert mm.online_state() == 'looks' and not mm.looks_outdated() and not smb4mm_api.status_of(mm)[2]
        mm.state['enabled'][:] = ['tex', 'logo']
        mm.apply()
        assert mm.state['applied_looks'] is True and mm.online_state() == 'looks'
        mm.state['enabled'][:] = ['tex', 'gone']
        mm.compose = lambda targets: ({}, {})
        mm.plan = lambda: ({}, [])                   # a mod that doesn't load: applied_looks False
        mm.apply()
        assert mm.state['applied_looks'] is False and mm.online_state() == 'offline'
        mm.restore()
        assert 'applied_looks' not in mm.state and mm.online_state() == 'original'
        mm.state['applied'] = ['tex', 'logo']
        open(os.path.join(g, 'version.dll'), 'wb').close()
        assert mm.online_state() == 'offline'
        os.remove(os.path.join(g, 'version.dll'))
        # 2026-12-12: Cancel stops apply before anything is written (window's Cancel / close while busy)
        c = M.Manager(home=home, assets=a, check_running=False, on_log=lambda s: None)
        c.state['enabled'][:] = ['tex', 'fence']
        before = json.dumps(c.state, sort_keys=True)
        c.plan = lambda: ({}, [])
        c.cancel_event.set()
        try:
            c.apply(); raise AssertionError('apply ran although cancelled')
        except M.Cancelled:
            pass
        assert not c.writing and json.loads(before)['applied'] == c.state['applied']
        seen = []
        c.plan = lambda: ({('loose', 'p', 'x'): ('tex', {'op': 'loose', 'path': 'p'}, '')}, [])
        c.original = lambda rel: seen.append(rel)
        try:
            c.apply(); raise AssertionError('apply ran although cancelled')
        except M.Cancelled:
            pass
        assert seen == [], 'compose must stop before reading the first target'
        c.cancel_event.clear(); c.compose = lambda t: ({}, {}); c.plan = lambda: ({}, [])
        c.apply()
        assert c.state['applied'] == ['tex', 'fence'] and not c.writing
        # Texture Tool's Save and add names the profile and the other mods it would install with the pack
        json.dump({'id': 'fence', 'name': 'fence', 'version': '3', 'ops': [ops['fence']]},
                  open(os.path.join(home, 'mods', 'fence', 'mod.json'), 'w'))   # a gameplay mod again
        from smb4 import texturetool as T
        prof, others = T.manager_profile(home=home, skip='tex')
        assert prof == c.active_profile() and dict(others) == {'fence': False}, (prof, others)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_save_snapshots():
    # S2: apply/restore snapshot the save folder first (real game only; a test copy of assets turns it off unless
    # saves= is given); zip == folder content; only the newest KEEP_SAVE_BACKUPS stay.
    import tempfile, shutil, zipfile
    from smb4 import modmgr as M
    tmp = tempfile.mkdtemp(prefix='smb4mm_saves_')
    try:
        sv = os.path.join(tmp, 'saves', '76561190000000000'); os.makedirs(sv)
        files = {'master.sav': b'm' * 100, 'league-X.sav': b'l' * 50}
        for f, b in files.items(): open(os.path.join(sv, f), 'wb').write(b)
        open(os.path.join(tmp, 'saves', 'Config.ini'), 'wb').write(b'c')
        a = os.path.join(tmp, 'assets'); os.makedirs(a)
        off = M.Manager(home=os.path.join(tmp, 'h0'), assets=a, check_running=False, on_log=lambda s: None,
                        save_backups=os.path.join(tmp, 'b0'))
        off.restore(); assert off.save_snapshots() == []
        mm = M.Manager(home=os.path.join(tmp, 'h'), assets=a, check_running=False, on_log=lambda s: None,
                       saves=os.path.join(tmp, 'saves'), save_backups=os.path.join(tmp, 'b'))
        mm.apply(); mm.restore()
        snaps = mm.save_snapshots()
        assert len(snaps) == 2 and 'before-restore' in snaps[0] and 'before-apply' in snaps[1], snaps
        with zipfile.ZipFile(snaps[0]) as z:
            got = {n.replace(chr(92), '/'): z.read(n) for n in z.namelist()}
        assert got == {'Config.ini': b'c', **{f'76561190000000000/{f}': b for f, b in files.items()}}, got.keys()
        for i in range(M.KEEP_SAVE_BACKUPS + 3): mm.backup_saves(f't{i}')
        named = [z for z in mm.save_snapshots() if '_before-' not in z]
        assert len(named) == M.KEEP_SAVE_BACKUPS
        for i in range(M.KEEP_SAVE_BACKUPS + 2): mm.backup_saves('before-apply')     # the automatic ones never push out a named one
        snaps = mm.save_snapshots()
        assert set(named) < set(snaps) and len(snaps) == 2 * M.KEEP_SAVE_BACKUPS, len(snaps)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_save_waits_for_a_held_file():
    # Windows can hold state.json for a moment (virus scanner): saving waits and tries again instead of stopping an apply
    import tempfile
    from unittest import mock
    from smb4 import modmgr
    real, calls = os.replace, []
    def busy(a, b):
        calls.append(b)
        if len(calls) < 3:
            raise PermissionError(5, 'Access is denied')
        return real(a, b)
    with tempfile.TemporaryDirectory() as tmp:
        m = modmgr.Manager.__new__(modmgr.Manager)
        m.state, m.state_path = {'enabled': ['x']}, os.path.join(tmp, 'state.json')
        with mock.patch.object(modmgr.os, 'replace', busy):
            m.save()
        assert len(calls) == 3 and 'x' in open(m.state_path).read()


@test
def modmgr_one_state_home():
    # S3: one state for the CLI (Store Python: AppData virtualized), the window/exe and the Logo Tool, in
    # %USERPROFILE%\SMB4 Mod Manager\state; old %LOCALAPPDATA%\smb4mm states adopted once, by hash; old states
    # that disagree about installed files are refused untouched. Temp folders only.
    import tempfile, shutil, json, hashlib
    from smb4 import modmgr as M
    sha = lambda b: hashlib.sha1(b).hexdigest()
    assert M.default_home().endswith(os.path.join('SMB4 Mod Manager', 'state')) and 'AppData' not in M.default_home()
    assert M.state_home(olds=[]) == os.environ['SMB4MM_HOME']           # an override is used as is, no migration
    tmp = tempfile.mkdtemp(prefix='smb4mm_home_')
    def old(name, files=None, mods=(), settings=None, enabled=()):
        h = os.path.join(tmp, name); os.makedirs(os.path.join(h, 'mods'))
        st = {'enabled': list(enabled), 'files': {}, 'added': {}, 'applied': [], 'build': '1'}
        for rel, (orig, written) in (files or {}).items():
            st['files'][rel] = {'orig': sha(orig), 'written': sha(written)}
            p = os.path.join(h, 'originals', *rel.split('/')); os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, 'wb').write(orig)
        for m in mods:
            os.makedirs(os.path.join(h, 'mods', m, 'tex'))
            json.dump({'id': m}, open(os.path.join(h, 'mods', m, 'mod.json'), 'w'))
            open(os.path.join(h, 'mods', m, 'tex', 'a.png'), 'wb').write(m.encode() * 10)
        if settings: json.dump({'game': settings}, open(os.path.join(h, 'settings.json'), 'w'))
        json.dump(st, open(os.path.join(h, 'state.json'), 'w'))
        return h
    tree = lambda h: {k: v for k, v in M._tree(h).items()}
    try:
        inst = {'FrontEndShared.mt.index': (b'orig', b'modded')}
        # 1. one old state (the exe's) with an install: adopted whole, originals checked against the record
        a = old('exe', inst, mods=['bat'], settings='C:/Game', enabled=['bat'])
        new = os.path.join(tmp, 'new1', 'state')
        msg = M.migrate_home(new, [(a, False), (os.path.join(tmp, 'missing'), False)], say=None)
        assert msg and a in msg, msg
        assert tree(new) == tree(a) and json.load(open(os.path.join(new, 'state.json'))) == json.load(open(os.path.join(a, 'state.json')))
        assert M.migrate_home(new, [(old('later', mods=['x']), False)], say=None) is None   # once only
        assert not os.path.exists(os.path.join(new, 'mods', 'x'))
        # 2. two old states, nothing installed in either (the user's case): base = first, other mods join, off
        b = old('real', mods=['bat'], enabled=['bat'])
        v = old('virt', mods=['bat', 'apple-short'], settings='D:/Game', enabled=['apple-short'])
        new = os.path.join(tmp, 'new2', 'state')
        msg = M.migrate_home(new, [(b, False), (v, False)], say=None)
        st = json.load(open(os.path.join(new, 'state.json')))
        assert st['enabled'] == ['bat'] and 'apple-short' in msg, (st, msg)
        assert sorted(os.listdir(os.path.join(new, 'mods'))) == ['apple-short', 'bat']
        assert tree(new)['mods/bat/tex/a.png'] == tree(b)['mods/bat/tex/a.png']
        assert json.load(open(os.path.join(new, 'settings.json')))['game'] == 'D:/Game'
        # same old folder read by a child process (how a Store Python reads the real %LOCALAPPDATA%), via robocopy
        new = os.path.join(tmp, 'new3', 'state')
        M.migrate_home(new, [(a, True)], say=None)
        assert tree(new) == tree(a) and not [d for d in os.listdir(os.path.join(tmp, 'new3')) if 'migrate' in d]
        # 3. they disagree about installed files: refused, nothing written
        c = old('virt2', mods=['bat'])
        new = os.path.join(tmp, 'new4', 'state')
        try:
            M.migrate_home(new, [(a, False), (c, False)], say=None); raise AssertionError('conflict not refused')
        except M.ModError as e:
            assert 'Restore' in str(e) and a in str(e) and c in str(e), e
        assert not os.path.exists(os.path.join(new, 'state.json')) and not os.path.exists(os.path.join(new, 'mods'))
        # 4. an install whose backup does not match its record: refused, no state.json
        d = old('bad', inst); open(os.path.join(d, 'originals', 'FrontEndShared.mt.index'), 'wb').write(b'other')
        new = os.path.join(tmp, 'new5', 'state')
        try:
            M.migrate_home(new, [(d, False)], say=None); raise AssertionError('bad backup not refused')
        except M.ModError as e:
            assert 'does not match' in str(e), e
        assert not os.path.exists(os.path.join(new, 'state.json'))
        # 5. a Manager on the adopted home sees the install
        mm = M.Manager(home=os.path.join(tmp, 'new1', 'state'), assets=os.path.join(tmp, 'assets'),
                       check_running=False, on_log=lambda s: None)
        assert list(mm.state['files']) == ['FrontEndShared.mt.index'] and mm.state['enabled'] == ['bat']
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_edit_steps_build_from_original():
    # F2: ops with "edit" build the result from the player's own original (no game bytes in the mod):
    # archive texture (hsv + masked fill), loose texture (multiply + overlay), sound (gain + lowpass + mix).
    # The installed result == the edit steps applied to the original (texture: after BC re-encode; sound: exact PCM).
    import json, shutil, tempfile, mtarchive, phyretex, wwbank, wwpatch
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from PIL import Image
    from smb4.modmgr import Manager, parse_index
    from smb4 import edits as E
    need_game()
    try:
        E.find_vgmstream()
    except E.EditError:
        raise Skip('vgmstream not found (ext/vgmstream/bin or SMB4_VGMSTREAM)')
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    maps = 'characters/baseball/Props/maps/'
    idx = 'StaticAssetsStadiumShared.mt.index'
    loose = maps + 'Bat_HandleTape_01_ALB.png.mt.stream'
    bank_rel, media = 'audio/wwise/sb_sfx_foley.bnk', 75067524
    tmp = tempfile.mkdtemp(prefix='smb4mm_edit_')
    try:
        fake = os.path.join(tmp, 'assets')
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()) + [loose, bank_rel]:
            os.makedirs(os.path.dirname(os.path.join(fake, rel)), exist_ok=True)
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))

        def tex(name):
            blob = mtarchive.inflate_archive('StaticAssetsStadiumShared', fake)
            (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm.endswith(name)]
            return phyretex.parse(blob[o:o + n])

        def tape():
            return phyretex.parse(phyretex.inflate(open(os.path.join(fake, loose), 'rb').read()))

        im0 = phyretex.to_image(tex('/Bat_Wood_ALB.png'))
        tim0 = phyretex.to_image(tape())
        m = os.path.join(tmp, 'edit-test')
        os.makedirs(m)
        w, h = im0.size
        mask = np.zeros((h, w), np.uint8)
        mask[:, : w // 2] = 255
        Image.fromarray(mask, 'L').save(os.path.join(m, 'left.png'))
        ov = np.zeros((tim0.size[1], tim0.size[0], 4), np.uint8)
        ov[:8, :, :] = (0, 255, 0, 255)
        Image.fromarray(ov, 'RGBA').save(os.path.join(m, 'stripe.png'))
        sr = 48000
        tt = np.arange(int(0.1 * sr)) / sr
        E.write_wav(os.path.join(m, 'ping.wav'), (0.3 * np.sin(2 * np.pi * 1600 * tt))[:, None].astype(np.float32), sr)
        steps_alb = [{'hsv': {'h': 30, 's': 1.5, 'v': 1.1}}, {'fill': [255, 0, 255], 'mask': 'left.png'}]
        steps_tape = [{'multiply': [255, 128, 0]}, {'overlay': 'stripe.png'}]
        steps_snd = [{'gain_db': -6}, {'lowpass': 3000}, {'mix': 'ping.wav', 'gain_db': -3, 'at': 0.01}]
        json.dump({'id': 'edit-test', 'name': 'edit test', 'version': '0', 'format': 1, 'ops': [
            {'op': 'texture', 'archive': 'StaticAssetsStadiumShared', 'asset': 'assets/' + maps + 'Bat_Wood_ALB.png',
             'edit': steps_alb},
            {'op': 'loose', 'path': loose, 'edit': steps_tape},
            {'op': 'wwise', 'bank': bank_rel, 'media': media, 'edit': steps_snd}]}, open(os.path.join(m, 'mod.json'), 'w'))
        mm = Manager(home=os.path.join(tmp, 'home'), assets=fake, check_running=False, on_log=lambda s: None)
        mm.add(m)
        mm.enable('edit-test')
        mm.apply()

        def diff(got, want):   # mean abs channel difference (BC re-encode adds a little)
            a = np.asarray(got.convert('RGBA'), np.float32)
            b = np.asarray(want.convert('RGBA'), np.float32)
            return float(np.abs(a - b).mean())

        got = phyretex.to_image(tex('/Bat_Wood_ALB.png'))
        want = E.apply_texture(im0, steps_alb, m)
        assert diff(got, want) < 4 and diff(got, im0) > 20, (diff(got, want), diff(got, im0))
        tgot, twant = phyretex.to_image(tape()), E.apply_texture(tim0, steps_tape, m)
        assert diff(tgot, twant) < 4 and diff(tgot, tim0) > 5, (diff(tgot, twant), diff(tgot, tim0))
        print(f'    texture error vs expected: archive {diff(got, want):.2f}, loose {diff(tgot, twant):.2f} (0-255)')
        b0 = wwbank.parse(open(os.path.join(A, bank_rel), 'rb').read())
        x, xsr = E.decode_wem(wwbank.media(b0, media))
        y = E.apply_audio(x, xsr, steps_snd, m)
        exp = os.path.join(tmp, 'exp.wav')
        E.write_wav(exp, y, xsr)
        b1 = wwbank.parse(open(os.path.join(fake, bank_rel), 'rb').read())
        assert wwbank.media(b1, media) == wwpatch.pcm_wem(exp)
        assert len(y) >= len(x)
        mm.restore()
        for rel in (loose, bank_rel, idx):
            assert open(os.path.join(fake, rel), 'rb').read() == open(os.path.join(A, rel), 'rb').read(), rel
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def texturetool_reads_originals_while_modded():
    # Texture Tool bug 2026-12-16: with a pack applied, the tool took the modded archive as "the original", so a
    # reopened pack showed its edits laid over the old picture (and saves diffed against it). It must read smb4mm's backup.
    import json, shutil, tempfile
    import site; sys.path.append(site.getusersitepackages())
    from smb4.modmgr import Manager, parse_index
    from smb4 import texturetool as T
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    idx = 'StaticAssetsStadiumShared.mt.index'
    ref = {'container': 'StaticAssetsStadiumShared', 'asset': 'assets/characters/baseball/Props/maps/Bat_Wood_ALB.png'}
    tmp = tempfile.mkdtemp(prefix='smb4tt_orig_')
    old = os.environ.get('SMB4MM_HOME')
    try:
        fake, home = os.path.join(tmp, 'assets'), os.path.join(tmp, 'home')
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()):
            os.makedirs(os.path.dirname(os.path.join(fake, rel)), exist_ok=True)
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))
        os.environ['SMB4MM_HOME'] = home
        before = T._decode(ref, fake).convert('RGBA')
        m = os.path.join(tmp, 'tt-orig')
        os.makedirs(m)
        json.dump({'id': 'tt-orig', 'name': 't', 'version': '0', 'format': 1, 'ops': [
            {'op': 'texture', 'archive': ref['container'], 'asset': ref['asset'], 'edit': [{'multiply': [255, 0, 0]}]}]},
            open(os.path.join(m, 'mod.json'), 'w'))
        mm = Manager(home=home, assets=fake, check_running=False, on_log=lambda s: None)
        mm.add(m)
        mm.enable('tt-orig')
        mm.apply()
        assert open(os.path.join(fake, idx), 'rb').read() != open(os.path.join(A, idx), 'rb').read()   # really modded
        assert not T.differs(before, T._decode(ref, fake)), 'Texture Tool read the modded picture as the original'
    finally:
        if old is None:
            os.environ.pop('SMB4MM_HOME', None)
        else:
            os.environ['SMB4MM_HOME'] = old
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modjson_format_and_source_rules():
    # F2: "format" (missing = 1, higher than smb4mm knows = refused); texture/loose/wwise need exactly one of
    # png|edit / wav|edit; edit steps are validated and their files must be in the mod.
    import json, tempfile, shutil
    from smb4 import modmgr as M
    tmp = tempfile.mkdtemp()
    try:
        open(os.path.join(tmp, 'a.png'), 'wb').write(b'x')

        def chk(mod):
            json.dump(dict({'id': 't', 'name': 't', 'version': '0'}, **mod), open(os.path.join(tmp, 'mod.json'), 'w'))
            try:
                M.load_mod(tmp)
                return 'ok'
            except M.ModError as e:
                return str(e)

        tex = {'op': 'loose', 'path': 'x/y.png.mt.stream'}
        assert chk({'ops': [dict(tex, png='a.png')]}) == 'ok'
        assert chk({'format': 1, 'ops': [dict(tex, edit=[{'fill': [1, 2, 3]}])]}) == 'ok'
        assert 'newer smb4mm' in chk({'format': M.FORMAT + 1, 'ops': []})
        assert 'exactly one' in chk({'ops': [tex]})
        assert 'exactly one' in chk({'ops': [dict(tex, png='a.png', edit=[{'fill': [1, 2, 3]}])]})
        assert 'file not in mod' in chk({'ops': [dict(tex, edit=[{'overlay': 'missing.png'}])]})
        assert 'bad value' in chk({'ops': [dict(tex, edit=[{'hsv': {'q': 1}}])]})
        assert 'exactly one' in chk({'ops': [{'op': 'wwise', 'bank': 'audio/wwise/x.bnk', 'media': 1}]})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modcheck_shareability():
    # F2: smb4mm check. A clean package (own overlay art via edit steps, own synthetic sound, a blank mask over a
    # mostly-empty original, README) is SHAREABLE; a bad one is refused for each reason: game texture copied as PNG,
    # the original sound shipped as WAV, a Phyre cluster file, a disallowed file type, a user path + Steam ID.
    import json, shutil, tempfile, zlib, mtarchive, phyretex, wwbank
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from PIL import Image
    from smb4.modmgr import Manager
    from smb4 import edits as E, modcheck as C
    need_game()
    try:
        E.find_vgmstream()
    except E.EditError:
        raise Skip('vgmstream not found')
    maps = 'characters/baseball/Props/maps/'
    loose = maps + 'Bat_HandleTape_01_ALB.png.mt.stream'
    brand = maps + 'Bat_Branding_Chumpton_MSK.png.mt.stream'
    bank, media = 'audio/wwise/sb_sfx_foley.bnk', 75067524
    mm = Manager(check_running=False, on_log=lambda s: None, saves=False)
    tape = phyretex.to_image(phyretex.parse(phyretex.inflate(mm.original_readonly(loose))))
    bimg = phyretex.to_image(phyretex.parse(phyretex.inflate(mm.original_readonly(brand))))
    x, sr = E.decode_wem(wwbank.media(wwbank.parse(mm.original_readonly(bank)), media))
    tmp = tempfile.mkdtemp(prefix='smb4_check_')
    try:
        good, bad = os.path.join(tmp, 'good'), os.path.join(tmp, 'bad')
        os.makedirs(good); os.makedirs(bad)
        ov = np.zeros((tape.size[1], tape.size[0], 4), np.uint8); ov[:6] = (255, 0, 0, 255)
        Image.fromarray(ov, 'RGBA').save(os.path.join(good, 'stripe.png'))
        Image.new(bimg.mode, bimg.size, 0).save(os.path.join(good, 'blank.png'))
        t = np.arange(int(0.2 * sr)) / sr
        E.write_wav(os.path.join(good, 'ping.wav'), (0.3 * np.sin(2 * np.pi * 1500 * t))[:, None].astype(np.float32), sr)
        open(os.path.join(good, 'README.md'), 'w').write('My mod. Contact: me@example.com\n')
        json.dump({'id': 'good', 'name': 'good', 'version': '1', 'format': 1, 'ops': [
            {'op': 'loose', 'path': loose, 'edit': [{'overlay': 'stripe.png'}]},
            {'op': 'loose', 'path': brand, 'png': 'blank.png'},
            {'op': 'wwise', 'bank': bank, 'media': media, 'wav': 'ping.wav'}]}, open(os.path.join(good, 'mod.json'), 'w'))
        r = C.check(good, mm)
        assert r.shareable, r.lines()
        assert any('e-mail' in w for w in r.warnings)
        tape.save(os.path.join(bad, 'copy.png'))
        E.write_wav(os.path.join(bad, 'orig.wav'), x, sr)
        open(os.path.join(bad, 'stolen.phyre'), 'wb').write(b'RYHP' + bytes(60))
        open(os.path.join(bad, 'tool.exe'), 'wb').write(b'MZ')
        json.dump({'id': 'bad', 'name': 'bad', 'version': '1',
                   'description': 'made in C:\\\\Users\\\\Someone\\\\mods by 76561190000000000', 'ops': [
                       {'op': 'loose', 'path': loose, 'png': 'copy.png'},
                       {'op': 'wwise', 'bank': bank, 'media': media, 'wav': 'orig.wav'}]},
                  open(os.path.join(bad, 'mod.json'), 'w'))
        r = C.check(bad, mm)
        e = '\n'.join(r.errors)
        assert not r.shareable
        for want in ("identical to the game's own texture", "contains the game's own sound", 'Phyre cluster',
                     'file type .exe', 'Windows user folder', 'Steam ID'):
            assert want in e, (want, r.errors)
        r = C.check(good, None)
        assert r.shareable and any('game not checked' in w for w in r.warnings)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def fence_edit_matches_proven_motor_yard():
    # F3: smb4.stadium (generic, numpy) at scale 0.7 reproduces the in-game-proven Motor Yard edit (2026-11-25):
    # visible wall byte-identical; physics identical except P_WallAd (the ad panel now moves with its wall).
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4 import stadium as S
    p = open(lab('lab/stadium/geo/phys05.phyre'), 'rb').read()
    v = open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read()
    if not os.path.exists(os.path.join(ROOT, 'lab/stadium/fence/out/vis05_mod.phyre')):
        raise Skip("needs the 2026-11-25 in-game reference edit (author's lab only)")
    ref_v = open(lab('lab/stadium/fence/out/vis05_mod.phyre'), 'rb').read()
    ref_p = open(lab('lab/stadium/fence/out/phys05_mod.phyre'), 'rb').read()
    r = S.edit_park(p, None, v, {'scale': 0.7})
    assert r['vis'] == ref_v and r['vis_vertices'] == 9074
    assert r['shapes'] == ['P_Homerun', 'P_RightFoulPole', 'P_LeftFoulPole', 'P_FieldWallPadded02',
                           'P_FieldWallPadded03', 'P_FieldWallPadded04', 'P_WallAd'], r['shapes']
    a, b = np.frombuffer(r['phys'], '<f4', len(p) // 4), np.frombuffer(ref_p, '<f4', len(p) // 4)
    assert (a != b).sum() == 10          # P_WallAd: 5 vertices x (x, y)
    assert {k: round(x) for k, x in r['before'].items()} == {'right': 350, 'center': 405, 'left': 349}
    assert {k: round(x) for k, x in r['after'].items()} == {'right': 245, 'center': 283, 'left': 245}
    assert 0.75 <= S.coverage(r['vis_after']) <= 0.8

@test
def fence_profile_outline():
    # P1 (2026-12-02): fence "profile_ft" = a whole outline. Motor Yard's home-run line has only a few corner
    # columns, so they are re-placed on the outline (same counts, same order); walls follow the fitted line.
    import json
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np, phyrephys
    from smb4 import stadium as S
    p = open(lab('lab/stadium/geo/phys05.phyre'), 'rb').read()
    v = open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read()
    op = json.load(open(lab_pkg('mods/packages/lab-fenway-shape/mod.json')))['ops'][0]
    hr_of = lambda b: np.asarray([m for m in phyrephys.parse(b)['meshes'] if m['name'] == 'P_Homerun'][0]['verts'])
    # P2 (in game 2026-12-03): 37 ft Monster from 54 deg to the LF pole only: padded wall + visible wall 3.2 -> 11.28 m,
    # home-run trigger's low edge 0.52 m under the new top there, center field keeps Motor Yard's 2.7 m; columns
    # forced at 54 and 55 deg
    r = S.edit_park(p, None, v, {'profile_ft': op['profile_ft'], 'wall_ft': [{'from': 54, 'to': 90, 'height': 37}]})
    assert len(r['phys']) == len(p) and len(r['vis']) == len(v)
    (a, b, new, old, _), = r['walls']
    assert (a, b) == (54, 90) and abs(new - 37 / S.FEET) < 1e-6 and abs(old - 3.2) < 0.05, r['walls']
    Wv = r['vis_after']; dv = np.degrees(np.arctan2(Wv[:, 1], Wv[:, 0]))
    assert abs(Wv[(dv > 56) & (dv < 85), 2].max() - new) < 0.05 and Wv[(dv > 38) & (dv < 52), 2].max() < 3.3
    hv = hr_of(r['phys']); hd = np.degrees(np.arctan2(hv[:, 1], hv[:, 0]))
    assert any(abs(hd - 54) < 0.1) and any(abs(hd - 55) < 0.1)
    assert abs(hv[hd > 56, 2].min() - (2.68 + new - old)) < 0.05 and abs(hv[(hd > 30) & (hd < 54.5), 2].min() - 2.7) < 0.1
    # F2 (2026-12-04): the reference outline with three wall ranges that meet (6 ft 0-35, 17 ft 35-49, 37 ft 49-90).
    # Meeting ranges share ONE home-run column (Motor Yard's line has only 5 movable columns; two each left none for
    # the outline and the fit failed); each range is scaled by the park's own wall height at each angle (Motor Yard
    # 0-35: 3.2 m padded wall with a 7.26 m ad panel, so one ratio made the 3.2 m parts 0.81 m tall); the trigger's
    # low edge sits at most 0.6 m under each new top (RF: the old edge was on the 7 m stand front -> 1.83 m now)
    r = S.edit_park(p, None, v, {'profile_ft': op['profile_ft'], 'wall_ft': op['wall_ft']})
    assert [(w[0], w[1]) for w in r['walls']] == [(0, 35), (35, 49), (49, 90)], r['walls']
    assert S.profile_error_ft(r['R_after'], op) < 13, S.profile_error_ft(r['R_after'], op)
    Wv = r['vis_after']; dv = np.degrees(np.arctan2(Wv[:, 1], Wv[:, 0]))
    assert abs(Wv[(dv > 51) & (dv < 86), 2].max() - 37 / S.FEET) < 0.05
    assert abs(Wv[(dv > 37) & (dv < 47), 2].max() - 17 / S.FEET) < 0.05
    for lo_, hi_ in ((27, 29.9), (33, 34.9)):
        assert abs(Wv[(dv > lo_) & (dv < hi_), 2].max() - 6 / S.FEET) < 0.05, (lo_, Wv[(dv > lo_) & (dv < hi_), 2].max())
    hv = hr_of(r['phys']); cols, ang = S._columns(hv)
    low = {round(float(a_)): float(hv[c, 2][hv[c, 2] < 50].min()) for c, a_ in zip(cols, ang)}
    assert 35 in low and 49 in low and not ({34, 36, 48, 50} & set(low)), sorted(low)
    assert abs(low[0] - 6 / S.FEET) < 0.05 and abs(low[49] - (17 / S.FEET - 0.5)) < 0.1, low
    assert abs(low[90] - (37 / S.FEET - 0.52)) < 0.05 and min(low.values()) > 1.0, low
    assert r['hr_chord_err_ft'] < 12.5 and r['vis_vertices'] == 9074 and S.coverage(r['vis_after']) >= 0.75
    assert len(hv) == 28
    # the visible wall stands on the new home-run line (within the band) wherever it was moved
    W = r['vis_after']
    deg = np.degrees(np.arctan2(W[:, 1], W[:, 0]))
    off = np.hypot(W[:, 0], W[:, 1]) - S.r_at(r['R_after'], deg)
    assert np.percentile(np.abs(off), 95) < 2.0, np.percentile(np.abs(off), 95)
    # too many separate ranges: a clear error instead of a broken line (F2 first try: CF ended up at 218 ft)
    try:
        S.edit_park(p, None, v, {'profile_ft': op['profile_ft'], 'wall_ft': [
            {'from': f, 'to': f + 10, 'height': 12} for f in (10, 30, 60)]})
        raise AssertionError('impossible wall_ft breaks accepted')
    except ValueError as e:
        assert 'too few' in str(e), e

@test
def fenway_own_wall_and_trigger():
    # F2b (2026-12-04): lab-fenway-wall builds Fenway's wall, collision and home-run trigger from layout.json instead
    # of bending Motor Yard's (5 movable columns -> 12 ft error, sloped 17 ft wall in game). The trigger (P_Homerun,
    # 28 v / 28 t) must stay just behind the wall's back face everywhere (ray from home through every 0.25 deg),
    # with its low edge under the wall top (a ball that clears the wall must reach it) and steps at the height breaks.
    import json, math
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    lay = json.load(open(lab_pkg('lab/parks/fenway/layout.json')))
    V = []; F = []
    for l in open(lab_pkg('mods/packages/lab-fenway-wall/geo/homerun.obj')):
        if l.startswith('v '):
            x, y, z = map(float, l.split()[1:4]); V.append((x, -z, y))
        elif l.startswith('f '):
            F.append([int(i) - 1 for i in l.split()[1:]])
    V = np.array(V)
    assert len(V) <= 28 and len(F) <= 28
    pts = sorted((90 - a, ft * 0.3048) for a, ft in lay['fence_ft'])
    gx, gr = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
    segs = [(90 - w['to'], 90 - w['from'], w['height_ft'] * 0.3048) for w in lay['wall_segments']]
    low, top = V[0::2], V[1::2]
    ang = np.degrees(np.arctan2(low[:, 1], low[:, 0]))
    assert np.all(np.diff(ang) > 0) and ang[0] < 0.5 and ang[-1] > 89.5 and np.all(top[:, 2] >= 99)
    for g in np.arange(0.5, 89.5, 0.25):
        i = int(np.searchsorted(ang, g)) - 1
        (x0, y0), (x1, y1) = low[i, :2], low[i + 1, :2]
        dx, dy = math.cos(math.radians(g)), math.sin(math.radians(g))
        ex, ey = x1 - x0, y1 - y0
        r = (x0 * ey - y0 * ex) / (dx * ey - dy * ex)            # where the ray from home meets this panel
        front = float(np.interp(g, gx, gr))
        assert front + 0.6 < r < front + 0.6 + 1.5, (g, r - front)  # behind the 0.6 m wall, within 1.5 m of its back
        if any(abs(g - b) < 0.1 for a, b, h in segs):
            continue                                                 # the step panel itself (0.1 deg wide)
        wall = max(h for a, b, h in segs if a - 1e-9 <= g <= b + 1e-9)
        f_ = math.hypot(r * dx - x0, r * dy - y0) / math.hypot(ex, ey)
        z = low[i, 2] + f_ * (low[i + 1, 2] - low[i, 2])
        assert wall - 0.6 < z < wall + 1e-6, (g, z, wall)          # under the top, never more than 0.6 m
    print(f'  trigger: {len(ang)} columns, behind the wall within 1.5 m and under its top at every 0.25 deg')

@test
def mesh_hide_and_segment():
    # P3a (2026-12-02): hide_mesh turns every segment of a multi-segment park mesh into one 1 mm triangle; the
    # cluster still parses (all 299 Motor Yard meshes readable), and replace_mesh refuses a multi-segment mesh
    # without 'segment' but takes one with it.
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4 import stadiumvis as SV
    b = open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read()
    b2, r = SV.hide_mesh(b, 'Railings_RailingsR005')
    assert r['segments'] == [0, 1, 2] and len(b2) < len(b)
    V = SV.Visual(b2)
    m = V.find_mesh('Railings_RailingsR005')
    assert [sg['icount'] for sg in V.segments(m)] == [3, 3, 3]
    for nm in V.mesh_names():
        for sg in V.segments(V.find_mesh(nm)):
            V.read(sg)
    tri = SV.Geometry([(110, 30, 8), (111, 30, 8), (110, 31, 8)], [[0, 1, 2]])
    try:
        SV.replace_mesh(b, 'StairsLower_StairsLowerR004', tri)
        raise AssertionError('multi-segment mesh accepted without segment')
    except ValueError as e:
        assert 'segment' in str(e)
    b3, r3 = SV.replace_mesh(b, 'StairsLower_StairsLowerR004', tri, segment=1, max_edge=0, bake='vertex')
    assert r3['segment'] == SV.Visual(b).segment_ids(SV.Visual(b).find_mesh('StairsLower_StairsLowerR004'))[1]
    # P4 (2026-12-03): a mesh hidden by an earlier package (blank park template) is replaced with lighting borrowed
    # from the ORIGINAL cluster (bake_from): same UVs as replacing the untouched mesh; chart bake on the hidden
    # 1 mm triangle instead splits every triangle into its own chart.
    sq = SV.Geometry([(110, 30, 8), (114, 30, 8), (114, 34, 8), (110, 34, 8)], [[0, 1, 2], [0, 2, 3]])
    bh, _ = SV.hide_mesh(b, 'StairsLower_StairsLowerR004')
    want, rw = SV.replace_mesh(b, 'StairsLower_StairsLowerR004', sq, segment=0, grow_bounds=True)
    got, rg = SV.replace_mesh(bh, 'StairsLower_StairsLowerR004', sq, segment=0, grow_bounds=True, bake_from=b)
    assert rg['sampled_triangles'] == rw['sampled_triangles'] and rg['used'] == rw['used']
    Vw, Vg = SV.Visual(want), SV.Visual(got)
    sw = Vw.read(Vw.segments(Vw.find_mesh('StairsLower_StairsLowerR004'))[0])[0]
    sg0 = Vg.read(Vg.segments(Vg.find_mesh('StairsLower_StairsLowerR004'))[0])[0]
    assert all(np.array_equal(sw[k], sg0[k]) for k in sw)
    assert [s['icount'] for s in Vg.segments(Vg.find_mesh('StairsLower_StairsLowerR004'))][1] == 3   # seg 1 stays hidden

@test
def crowd_seats_decode_and_edit():
    # P3d (2026-12-03): the park crowd = Seat list in StadiumNNExtras.agx (Motor Yard 14,467 seats, 100 B each:
    # position at tread height, back direction away from the field) + 417 light-cull cubes of 8 m. The crowd op
    # parks removed seats 500 m down, fills parked slots, rebuilds the cubes; same size; every seat in its cube.
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4 import crowd as CR
    b = open(lab('lab/stadium/crowd/extras05.phyre'), 'rb').read()
    C = CR.Crowd(b)
    assert len(C.pos) == 14467 and len(C.vmin) == 417 and not C.parked.any()
    assert np.allclose(np.linalg.norm(C.back, axis=1), 1, atol=1e-4) and np.all(C.back[:, 2] == 0)
    to_home = -C.pos[:, :2] / np.linalg.norm(C.pos[:, :2], axis=1)[:, None]
    assert np.median((to_home * C.back[:, :2]).sum(1)) < -0.8          # backs point away from the field
    assert np.all((C.pos >= C.vmin[C.vol] - 1e-3) & (C.pos <= C.vmax[C.vol] + 1e-3))
    seats = CR.read_seats(lab_pkg('mods/packages/lab-fenway-bleachers/crowd/seats.json'))
    out, r = CR.edit(b, remove={'angles': [-45, 60], 'r': [45, 200]}, add=seats)
    assert len(out) == len(b) and r['removed'] == 3818 and r['added'] == len(seats) == 2932   # bleachers 0.8.0 (F2)
    D = CR.Crowd(out)
    u = ~D.parked
    assert u.sum() == 14467 - 3818 + 2932
    assert np.all((D.pos[u] >= D.vmin[D.vol[u]] - 1e-3) & (D.pos[u] <= D.vmax[D.vol[u]] + 1e-3))
    assert np.all(D.pos[D.parked, 2] == CR.PARK_Z)
    try:
        CR.edit(b, add=seats)
        raise AssertionError('seats added without free slots')
    except ValueError as e:
        assert 'free slots' in str(e)
    out2, r2 = CR.edit(out, remove='all')
    assert r2['after'] == 0 and CR.Crowd(out2).parked.all()

@test
def modmgr_crowd_ops_of_two_mods_both_run():
    # P4e (2026-12-03): two park packages with the same crowd op text ({"seats": "crowd/seats.json"}) used to share
    # one conflict key, so only the later mod's fans were placed. Every mod's crowd op must be planned.
    import json, tempfile
    from smb4.modmgr import Manager
    tmp = tempfile.mkdtemp(prefix='smb4mm_crowd_')
    os.makedirs(os.path.join(tmp, 'assets'))
    mm = Manager(home=os.path.join(tmp, 'home'), assets=os.path.join(tmp, 'assets'), check_running=False)
    for mid in ('crowd-one', 'crowd-two'):
        d = os.path.join(tmp, mid)
        os.makedirs(os.path.join(d, 'crowd'))
        json.dump({'seats': [[50, 50, 5, 1, 1]]}, open(os.path.join(d, 'crowd/seats.json'), 'w'))
        json.dump({'id': mid, 'name': mid, 'version': '0', 'format': 1, 'ops': [
            {'op': 'crowd', 'stadium': 'Stadium05', 'seats': 'crowd/seats.json'}]}, open(os.path.join(d, 'mod.json'), 'w'))
        mm.add(d)
        mm.enable(mid)
    targets, conflicts = mm.plan()
    assert sorted(v[0] for v in targets.values() if v[1]['op'] == 'crowd') == ['crowd-one', 'crowd-two'], targets
    assert not conflicts, conflicts

@test
def physics_shape_replace_and_hide():
    # P3b (2026-12-02): one collision shape replaced in place (fits its counts: padding = copies of vertex 0 and
    # triangle 0) or hidden (dropped 500 m); cluster size and every other shape unchanged.
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np, phyrephys
    from smb4 import stadium as S, stadiumvis as SV
    p = open(lab('lab/stadium/geo/phys05.phyre'), 'rb').read()
    geo = SV.read_obj(lab_pkg('mods/packages/lab-fenway-bleachers/geo/collision.obj'))
    name = 'P_StandSeatingOutfield01_P_StandSeatingOutfield004'
    b, r = S.edit_physics_shape(p, name, geo.P, geo.T)
    assert len(b) == len(p) and r['vertices'] == (135, 228) and r['triangles'] == (176, 190)
    P0, P1 = phyrephys.parse(p)['meshes'], phyrephys.parse(b)['meshes']
    m = [x for x in P1 if x['name'] == name][0]
    assert np.allclose(np.asarray(m['verts'])[:135], geo.P, atol=1e-4)
    assert list(m['indices'][:3 * 176]) == geo.T.reshape(-1).tolist()
    assert all(a['verts'] == c['verts'] for a, c in zip(P0, P1) if a['name'] != name)
    b2, r2 = S.edit_physics_shape(b, 'P_RailingsR3_P_RailingsR004', hide=True)
    h0 = [x for x in P1 if x['name'] == 'P_RailingsR3_P_RailingsR004'][0]
    h1 = [x for x in phyrephys.parse(b2)['meshes'] if x['name'] == 'P_RailingsR3_P_RailingsR004'][0]
    assert np.allclose(np.asarray(h1['verts'])[:, 2], np.asarray(h0['verts'])[:, 2] - 500, atol=1e-3)
    assert h1['indices'] == h0['indices']

@test
def mesh_and_physics_cut():
    # P3b (2026-12-02): cut a sector out of Motor Yard's stadium shell (visual: index block only, vertices kept) and
    # out of its collision P_Structure (cut triangles -> copies of a kept one, same size).
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np, phyrephys
    from smb4 import stadium as S, stadiumvis as SV
    rg = {'angles': [0.5, 40], 'r': [100, 170]}
    v = open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read()
    v2, r = SV.cut_mesh(v, 'StadiumShellGeo', rg)
    assert r['segments'] == [(0, 130, 1696), (1, 10, 14)], r
    V = SV.Visual(v2)
    P, T = V.world(V.find_mesh('StadiumShellGeo'))
    assert not SV.in_region(P[T].mean(1), rg).any() and len(T) == 1696 - 130 + 4
    p = open(lab('lab/stadium/geo/phys05.phyre'), 'rb').read()
    p2, rp = S.edit_physics_shape(p, 'P_Structure', cut=rg)
    assert len(p2) == len(p) and rp['cut'] == (157, 529)
    m = [x for x in phyrephys.parse(p2)['meshes'] if x['name'] == 'P_Structure'][0]
    Vp, Ip = np.asarray(m['verts']), np.asarray(m['indices']).reshape(-1, 3)
    assert not SV.in_region(Vp[Ip].mean(1), rg).any()

@test
def modmgr_fence_op():
    # F3: smb4mm "fence" op on a copy of Stadium05: distances_ft lands within 1.5 ft at the three anchors, the
    # physics duplicate gets the same edit, the visible wall moves, restore = original bytes.
    import json, shutil, tempfile, mtarchive, phyrephys
    import site; sys.path.append(site.getusersitepackages())
    from smb4.modmgr import Manager, parse_index
    from smb4 import stadium as S
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    idx = 'Stadium05.mt.index'
    tmp = tempfile.mkdtemp(prefix='smb4mm_fence_')
    try:
        fake = os.path.join(tmp, 'assets'); os.makedirs(fake)
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()):
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))
        before = {f: open(os.path.join(fake, f), 'rb').read() for f in os.listdir(fake)}
        m = os.path.join(tmp, 'fence-test'); os.makedirs(m)
        want = {'left': 330, 'center': 395, 'right': 330}
        json.dump({'id': 'fence-test', 'name': 'fence test', 'version': '0', 'format': 1,
                   'ops': [{'op': 'fence', 'stadium': 'Stadium05', 'distances_ft': want}]},
                  open(os.path.join(m, 'mod.json'), 'w'))
        log = []
        mm = Manager(home=os.path.join(tmp, 'home'), assets=fake, check_running=False, on_log=log.append)
        mm.add(m); mm.enable('fence-test'); mm.apply()
        blob = mtarchive.inflate_archive('Stadium05', fake)
        where = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob)}
        ph, du, vi = S.cluster_names('Stadium05', list(where))
        g = lambda k: blob[where[k][0]: where[k][0] + where[k][1]]
        got = S.distances_ft(S.profile(phyrephys.parse(g(ph))))
        assert all(abs(got[k] - want[k]) < 1.5 for k in want), got
        assert S.distances_ft(S.profile(phyrephys.parse(g(du)))) == got
        assert g(vi) != open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read() if os.path.exists(
            os.path.join(ROOT, 'lab/stadium/fence/vis05.phyre')) else True
        assert any('fence L/C/R' in s for s in log), log
        mm.restore()
        after = {f: open(os.path.join(fake, f), 'rb').read() for f in os.listdir(fake)}
        assert after == before
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def stadium_visual_mesh_graph_and_replace():
    # 2026-11-30 (offline 🔬): Stadium05.DAE mesh graph through the fixup tables; the jumbotron body
    # (JumbotronBigSurface) = mesh 10, one segment, 8 streams; replacing it keeps every other mesh's data
    # byte-identical: same-size (V1) and grown (V2, more vertices/indices; GPU offsets shift, no object added).
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4 import stadiumvis as SV, clusterwrite as W
    b = open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read()
    V = SV.Visual(b)
    m = V.find_mesh('JumbotronBigSurface')
    assert m == 10 and V.instances_of(m) == [10] and len(V.mesh_names()) == 299
    seg, = V.segments(m)
    assert [(bl['semantic'], bl['set'], bl['type'], bl['stride']) for bl in seg['blocks']] == [
        ('Vertex', 0, 2, 12), ('Normal', 0, 7, 8), ('ST', 1, 7, 8), ('ST', 2, 7, 8), ('Tangent', 1, 7, 8),
        ('Tangent', 2, 7, 8), ('Binormal', 2, 2, 12), ('ST', 5, 5, 4)], seg['blocks']
    assert seg['blocks'][0]['count'] == 215 and seg['icount'] == 264 and seg['nvd'] == 8 and SV.material_uv_set(seg) == 1
    s, idx = V.read(seg)
    P = s[('Vertex', 0)]
    T = idx.reshape(-1, 3)
    fn = SV._unit(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]))
    assert np.allclose((fn * s[('Normal', 0)][T[:, 0], :3]).sum(1), 1, atol=0.01)   # CCW = front, normals = faces
    blocks = [b[V.vb0 + bl['off']:V.vb0 + bl['off'] + bl['size']] for bl in seg['blocks']]
    assert SV._splice(V, seg, blocks, b[V.ib0 + seg['ioff']:V.ib0 + seg['ioff'] + seg['isize']], 215, 264) == b
    W0 = W.decode(b)
    for v, same, nv, ni in (('v1', True, 215, 264), ('v2', False, 1223, 6624)):
        obj = lab_pkg(f'mods/packages/lab-jumbotron-{v}/geo/jumbotron.obj')
        g = SV.read_obj(obj)
        try:
            SV.replace_mesh(b, 'JumbotronBigSurface', g, same_size=same, max_edge=0, bake='vertex')
            raise AssertionError('leaving the culling box must be refused without grow_bounds')
        except ValueError as e:
            assert 'bounds' in str(e)
        out, rep = SV.replace_mesh(b, 'JumbotronBigSurface', g, same_size=same, grow_bounds=True, max_edge=0,
                                   bake='vertex')         # the T3 rule (tested in game 2026-12-01)
        assert SV.check(b, out, 'JumbotronBigSurface') == [], v
        assert rep['vertices'] == (215, nv) and rep['indices'] == (264, ni), rep
        assert (len(out) == len(b)) == same
        B = SV.Visual(out)
        Wp, Tn = B.world(B.find_mesh('JumbotronBigSurface'))
        assert np.abs(Wp[:len(g.P)] - g.P).max() < 1e-3
        bmin, bsize = B.bounds(10)
        assert np.all(bmin - 1e-3 <= (g.P - B.matrix(10)[1]) @ np.linalg.inv(B.matrix(10)[0]).T) and \
            np.all((g.P - B.matrix(10)[1]) @ np.linalg.inv(B.matrix(10)[0]).T <= bmin + bsize + 1e-3)
        diffs = W.compare(W0, W.decode(out))
        allowed = {'gpu', 'list 9 objects'} | (set() if same else {'header[0x48] 3696152 != 3708872',
                                                                   'header[0x4c] 140516280 != 140584824',
                                                                   'list 2 objects', 'list 12 objects'})
        assert set(diffs) <= allowed, diffs
    lv = open(lab('lab/stadium/fence/lvl05A.phyre'), 'rb').read()
    (k, bo, R, t, (bmin, bsize)), = SV.level_instances(lv, 'JumbotronBigSurface')
    assert k == 10 and np.allclose(bmin, V.bounds(10)[0]) and np.allclose(R, V.matrix(10)[0])
    out, rep = SV.grow_level_bounds(lv, 'JumbotronBigSurface', g)
    assert len(out) == len(lv) and sum(x != y for x, y in zip(lv[bo:bo + 26], out[bo:bo + 26])) > 0
    assert out[:bo] == lv[:bo] and out[bo + 26:] == lv[bo + 26:]
    (_, _, _, _, (nmin, nsize)), = SV.level_instances(out, 'JumbotronBigSurface')
    assert np.allclose(nmin + nsize, rep[0]['new'][1], atol=1e-3)

@test
def stadium_visual_lighting_fix():
    # 2026-12-01 (offline 🔬): T4 + the lighting fix. Texture region of a park cluster = full mip chains in
    # PTexture2D order (sizes add up); BakedAO_<m_enlightenLightmapId> is the instance's AO lightmap. subdivide() is
    # crack-free (closed box stays closed) and keeps every edge <= max_edge. On the Statue (T4 baseball package),
    # chart sampling keeps every new triangle's lightmap footprint on the original's islands; the T3 per-vertex rule
    # smears about 40% of them across gutter. The jumbotron packages pin the T3 rule and rebuild what was tested.
    import json
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4 import stadiumvis as SV
    b = open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read()
    tx = SV.textures(b)
    assert len(tx) == 654 and tx['BakedAO_0103_512x512']['fmt'] == 'BC4' and tx['BakedAO_0103_512x512']['levels'] == 10
    V = SV.Visual(b)
    m = V.find_mesh('Statue')
    assert m == 111 and V.instances_of(m) == [111] and V.lightmap_id(111) == 103
    ao = V.baked_ao(111)
    assert ao.shape == (512, 512) and 0.2 < ao.mean() < 0.6
    # subdivide: a closed 10 m box, max_edge 1 m -> still closed (every edge shared by exactly 2 triangles)
    P = np.array([[x, y, z] for x in (0, 10) for y in (0, 10) for z in (0, 10)], float)
    T = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6],
                  [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    P2, T2, _, _ = SV.subdivide(P, T, 1.0)
    E = np.concatenate([np.linalg.norm(P2[T2[:, i]] - P2[T2[:, (i + 1) % 3]], axis=1) for i in range(3)])
    assert E.max() <= 1.0 + 1e-9 and len(T2) > 12 * 100
    edges = {}
    for t in T2:
        for i in range(3):
            k = tuple(sorted((tuple(P2[t[i]].round(6)), tuple(P2[t[(i + 1) % 3]].round(6)))))
            edges[k] = edges.get(k, 0) + 1
    assert set(edges.values()) == {2}
    fn = np.cross(P2[T2[:, 1]] - P2[T2[:, 0]], P2[T2[:, 2]] - P2[T2[:, 0]])
    assert abs(np.linalg.norm(fn, axis=1).sum() / 2 - 600) < 1e-6        # area kept, no flipped triangles
    assert np.all((fn * (P2[T2].mean(1) - 5)).sum(1) > 0)                 # winding kept (outward)
    # T4 package: statue -> baseball on a plinth
    pk = os.path.dirname(lab_pkg('mods/packages/lab-t4-statue-ball/mod.json'))
    ops = json.load(open(os.path.join(pk, 'mod.json')))['ops']
    assert [(o['op'], o['archive']) for o in ops] == [('mesh', 'Stadium05'), ('mesh_bounds', 'Stadium05A'),
                                                       ('mesh_bounds', 'Stadium05B'), ('mesh_bounds', 'Stadium05C')]
    g = SV.read_obj(os.path.join(pk, 'geo', 'shape.obj'))
    s, idx = V.read(V.segments(m)[0])
    OUVT = s[('ST', 2)][:, :2][idx.reshape(-1, 3)]
    inside = {}
    for me, bake in ((0, 'vertex'), (None, 'chart')):
        out, rep = SV.replace_mesh(b, 'Statue', g, grow_bounds=True, max_edge=me, bake=bake)
        assert SV.check(b, out, 'Statue') == [], bake
        B = SV.Visual(out)
        ns, nidx = B.read(B.segments(B.find_mesh('Statue'))[0])
        UV, Tn = ns[('ST', 2)][:, :2], nidx.reshape(-1, 3)
        Q = (SV._PROBE[None, :, :, None] * UV[Tn][:, None, :, :]).sum(2).reshape(-1, 2)
        inside[bake] = SV._in_uv_tris(Q, OUVT, eps=0.2).reshape(-1, 7).all(1).mean()   # eps: half-float UVs
        if bake == 'chart':
            Pn = ns[('Vertex', 0)]
            E = np.concatenate([np.linalg.norm(Pn[Tn[:, i]] - Pn[Tn[:, (i + 1) % 3]], axis=1) for i in range(3)])
            assert E.max() <= rep['max_edge'] + 1e-3 and 0.6 < rep['max_edge'] < 0.65, (E.max(), rep['max_edge'])
            assert rep['vertices'] == (15510, 11517) and rep['indices'] == (51894, 30144), rep
            assert len(out) - len(b) == -538632 and rep['bounds_grown']
    assert inside['chart'] == 1.0 and inside['vertex'] < 0.7, inside
    # the jumbotron lab packages pin the T3 rule; v1fix uses the defaults
    for v, pinned in (('v1', True), ('v2', True), ('v1fix', False)):
        op = json.load(open(lab_pkg(f'mods/packages/lab-jumbotron-{v}/mod.json')))['ops'][0]
        assert (op.get('max_edge') == 0 and op.get('bake') == 'vertex') == pinned, v

@test
def bc6h_bc4_lightmap_codecs():
    # T5 (2026-12-01, offline 🔬): our BC6H_UF16 decoder (all 14 modes) equals Pillow's (8-bit, clipped) on the
    # park's own lightmaps; our encoder (one-region modes 11-14 + two-region 1/2/10) round-trips the statue's
    # BakedDirect_0103 within 0.2 % RMS, keeps the chain size, and Pillow decodes what we write. BC4 AO chain too.
    import io
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np, phyretex
    from PIL import Image
    from smb4 import stadiumvis as SV, bc6h, lightmap as LMP
    b = open(lab('lab/stadium/fence/lvl05A.phyre'), 'rb').read()
    tx = SV.textures(b)
    seen = np.zeros(15, np.int64)
    for i, (n, t) in enumerate((n, t) for n, t in tx.items() if t['fmt'] == 'BC6'):
        if i >= 40 and n != 'BakedDirect_0103_512x512':
            continue
        top = b[t['off']:t['off'] + SV.chain_size('BC6', t['w'], t['h'], 1)]
        seen += np.bincount(bc6h.modes(top), minlength=15)
        ours = (np.clip(bc6h.decode(top, t['w'], t['h']), 0, 1) * 255).astype(int)
        ref = np.asarray(Image.open(io.BytesIO(phyretex._dds_header(t['w'], t['h'], 95, len(top)) + top)).convert('RGB'))
        assert np.abs(ours - ref.astype(int)).max() <= 1, n
    assert (seen[1:] > 0).all(), seen          # every BC6H mode occurs (and decodes like Pillow)
    t = tx['BakedDirect_0103_512x512']
    assert t['size'] == 349552 and t['levels'] == 10
    lv = bc6h.decode_chain(b[t['off']:t['off'] + t['size']], 512, 512, 10)
    enc = bc6h.encode_chain(lv[0], 10)
    assert len(enc) == t['size']
    back = bc6h.decode_chain(enc, 512, 512, 10)
    rms = float(np.sqrt(((back[0] - lv[0]) ** 2).mean()))
    assert rms < 2e-3 and lv[0].mean() > 0.1, rms
    pil = np.asarray(Image.open(io.BytesIO(phyretex._dds_header(512, 512, 95, 262144) + enc[:262144])).convert('RGB'))
    assert np.abs(pil.astype(int) - (np.clip(back[0], 0, 1) * 255).astype(int)).max() <= 1
    # mips: coverage-weighted (non-zero texels only) matches the game's mip 1 far better than a plain box filter
    m1 = np.sqrt(((bc6h.downsample(lv[0], masked=True) - lv[1]) ** 2).mean())
    b1 = np.sqrt(((bc6h.downsample(lv[0], masked=False) - lv[1]) ** 2).mean())
    assert m1 < 0.5 * b1, (m1, b1)
    a = tx['BakedAO_0103_512x512']
    ao = LMP.bc4_decode_chain(b[a['off']:a['off'] + a['size']], 512, 512, 10)
    enc4 = LMP.bc4_chain(ao[0], 10)
    assert len(enc4) == a['size'] == 174776
    assert np.abs(LMP.bc4_decode_chain(enc4, 512, 512, 10)[0] - ao[0]).mean() < 0.01

@test
def own_lightmap_package_t5():
    # T5 (2026-12-01, offline 🔬): a mesh gets its OWN lightmap. Package lab-t5-statue-ball-lit: the T4 shape with a
    # second OBJ of the same mesh whose vt are non-overlapping lightmap UVs (mesh op "lightmap_uv" -> ST 2) and its
    # Cycles bakes as PNGs (lightmap op -> BakedDirect_0103 BC6H in 05A/B/C, BakedAO_0103 BC4 in the DAE + levels).
    # PMeshInstance.m_enlightenLightmapId is 103 in the DAE and in every level; levels keep a copy of BakedAO.
    # smb4mm builds it into a temp folder (game untouched): every texture keeps its size and order, the levels keep
    # their size, only the two lightmaps (+ culling box) change, and the built textures decode back to the PNGs.
    import json, shutil, tempfile, zlib, mtarchive
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4 import stadiumvis as SV, lightmap as LMP, bc6h, modcheck
    from smb4.modmgr import Manager, parse_index, load_mod, ModError
    pk = os.path.join(ROOT, 'mods', 'packages', 'lab-t5-statue-ball-lit')
    if not os.path.exists(os.path.join(pk, 'mod.json')):
        raise Skip("lab-t5-statue-ball-lit package not present (author's lab only: not in the public copy)")
    m = load_mod(pk)
    assert [(o['op'], o['archive']) for o in m['ops']] == [('mesh', 'Stadium05'), ('lightmap', 'Stadium05')] + \
        [(op, f'Stadium05{L}') for L in 'ABC' for op in ('mesh_bounds', 'lightmap')]
    assert modcheck.check(pk).shareable, modcheck.check(pk).lines()
    g = SV.read_obj(os.path.join(pk, 'geo', 'shape.obj'), lightmap=os.path.join(pk, 'geo', 'shape_lm.obj'))
    rep = LMP.uv_report(g.LM, g.T, 512)
    assert rep['inside_0_1'] and rep['overlap'] == 0 and rep['covered'] > 0.3, rep
    vis = open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read()
    lv = open(lab('lab/stadium/fence/lvl05A.phyre'), 'rb').read()
    assert LMP.lightmap_id(vis, 'Statue') == 103 == LMP.lightmap_id(lv, 'Statue')
    new, r = SV.replace_mesh(vis, 'Statue', g, grow_bounds=True)
    B = SV.Visual(new)
    s, idx = B.read(B.segments(B.find_mesh('Statue'))[0])
    assert r['own_lightmap_set'] == 2 and len(new) == 291120224 and SV.check(vis, new, 'Statue') == []
    assert LMP.uv_report(s[('ST', 2)][:, :2], idx.reshape(-1, 3), 512)['covered'] > 0.3
    # a lightmap OBJ of another mesh is refused
    tmp = tempfile.mkdtemp(prefix='smb4_t5_')
    try:
        bad = os.path.join(tmp, 'bad.obj')
        lines = open(os.path.join(pk, 'geo', 'shape_lm.obj')).read().splitlines()
        open(bad, 'w').write('\n'.join(l for l in lines if not l.startswith('f ')) + '\nf 1/1/1 2/2/2 3/3/3\n')
        try:
            SV.read_obj(os.path.join(pk, 'geo', 'shape.obj'), lightmap=bad); assert False
        except ValueError:
            pass
        # load_mod: a lightmap op needs direct and/or ao, PNGs, a positive scale
        md = os.path.join(tmp, 'lm-bad'); shutil.copytree(pk, md)
        for o in ({'direct_scale': 0}, {'direct': 'light/x.png'}, {'ao': 'geo/shape.obj'}):
            mj = json.load(open(os.path.join(pk, 'mod.json')))
            mj['ops'][3].update(o)
            json.dump(mj, open(os.path.join(md, 'mod.json'), 'w'))
            try:
                load_mod(md); assert False, o
            except ModError:
                pass
        # PNG 16-bit RGB round trip (own writer/reader)
        a = np.random.default_rng(5).random((8, 12, 3))
        LMP.write_png(os.path.join(tmp, 'x.png'), a, 16)
        assert np.abs(LMP.read_png(os.path.join(tmp, 'x.png')) - a).max() <= 0.5 / 65535 + 1e-12
        need_game()
        mm = Manager(home=os.path.join(tmp, 'home'), check_running=False, on_log=lambda s: None, saves=False)
        mm.add(pk); mm.enable('lab-t5-statue-ball-lit')
        files, added = mm.apply(out_dir=os.path.join(tmp, 'out'))
        A = mm.assets

        def built(arch, asset):
            names = parse_index(files[f'{arch}.mt.index'])
            dz = zlib.decompressobj(-15)
            blob = b''.join(dz.decompress(added[n] if n in added else open(os.path.join(A, n), 'rb').read())
                            for n in names) + dz.flush()
            (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm == asset]
            return blob[o:o + n]
        dae = built('Stadium05', 'assets/scenes/baseball/Stadium05/export/Stadium05.DAE')
        assert len(dae) == 291120224
        ta, tb = SV.textures(vis), SV.textures(dae)
        assert [(n, t['size']) for n, t in ta.items()] == [(n, t['size']) for n, t in tb.items()]
        ao_png = LMP.from_blender_rows(LMP.read_png(os.path.join(pk, 'light', 'ao.png'))[..., 0])
        t = tb['BakedAO_0103_512x512']
        assert np.abs(LMP.bc4_decode_chain(dae[t['off']:t['off'] + t['size']], 512, 512, 1)[0] - ao_png).mean() < 0.01
        b2 = built('Stadium05A', 'assets/LevelEditor/baseball/Levels/Stadium05A.plv')
        assert len(b2) == len(lv)
        tl, tn = SV.textures(lv), SV.textures(b2)
        changed = {n for n, t in tl.items() if lv[t['off']:t['off'] + t['size']] != b2[t['off']:t['off'] + t['size']]}
        assert changed == {'BakedDirect_0103_512x512', 'BakedAO_0103_512x512'}, changed
        diff = np.nonzero(np.frombuffer(lv, np.uint8) != np.frombuffer(b2, np.uint8))[0]
        outside = [x for x in diff if not any(tn[n]['off'] <= x < tn[n]['off'] + tn[n]['size'] for n in changed)]
        assert 0 < len(outside) <= 24, len(outside)                   # the culling box (mesh_bounds) only
        op = [o for o in m['ops'] if o['op'] == 'lightmap' and o['archive'] == 'Stadium05A'][0]
        want = LMP.from_blender_rows(LMP.read_png(os.path.join(pk, op['direct'])))[..., :3] * op['direct_scale']
        t = tn['BakedDirect_0103_512x512']
        got = bc6h.decode(b2[t['off']:t['off'] + 262144], 512, 512)
        lit = want.max(-1) > 1e-3
        assert np.abs(got - want)[lit].mean() < 0.01 * want[lit].mean() + 1e-3
        # smb4mm check refuses a package that ships the game's own lightmap (here: 05A BakedDirect_0103 itself)
        md = os.path.join(tmp, 'lm-copy'); shutil.copytree(pk, md)
        own = bc6h.decode(lv[tl['BakedDirect_0103_512x512']['off']:][:262144], 512, 512)
        LMP.write_png(os.path.join(md, op['direct']), own[::-1] / op['direct_scale'], 16)
        r = modcheck.check(md, manager=mm)
        assert not r.shareable and any("game's own direct lightmap" in e for e in r.errors), r.lines()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_mesh_op():
    # smb4mm "mesh" op (2026-11-30, offline 🔬): an OBJ replaces a park mesh with MORE vertices; the archive is
    # rebuilt around the grown cluster, the result equals stadiumvis.replace_mesh, restore = original bytes.
    import json, shutil, tempfile, mtarchive
    import site; sys.path.append(site.getusersitepackages())
    from smb4.modmgr import Manager, parse_index, load_mod
    from smb4 import stadiumvis as SV, modcheck
    need_game()
    if not os.path.exists(os.path.join(ROOT, 'mods', 'packages', 'lab-jumbotron-v2', 'mod.json')):
        raise Skip("lab-jumbotron packages not present (author's lab only: not in the public copy)")
    for v in ('v1', 'v2'):
        pk = os.path.join(ROOT, 'mods', 'packages', f'lab-jumbotron-{v}')
        m = load_mod(pk)
        assert [o['op'] for o in m['ops']] == ['mesh', 'mesh_bounds', 'mesh_bounds', 'mesh_bounds']
        assert modcheck.check(pk).shareable, modcheck.check(pk).lines()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    idx = 'Stadium05.mt.index'
    tmp = tempfile.mkdtemp(prefix='smb4mm_mesh_')
    try:
        fake = os.path.join(tmp, 'assets'); os.makedirs(fake)
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()):
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))
        before = {f: open(os.path.join(fake, f), 'rb').read() for f in os.listdir(fake)}
        md = os.path.join(tmp, 'mesh-test'); os.makedirs(os.path.join(md, 'geo'))
        shutil.copyfile(os.path.join(ROOT, 'mods', 'packages', 'lab-jumbotron-v2', 'geo', 'jumbotron.obj'),
                        os.path.join(md, 'geo', 'ball.obj'))
        asset = 'assets/scenes/baseball/Stadium05/export/Stadium05.DAE'
        json.dump({'id': 'mesh-test', 'name': 'mesh test', 'version': '0', 'format': 1,
                   'ops': [{'op': 'mesh', 'archive': 'Stadium05', 'asset': asset, 'mesh': 'JumbotronBigSurface',
                            'obj': 'geo/ball.obj', 'grow_bounds': True, 'max_edge': 0, 'bake': 'vertex'}]},
                  open(os.path.join(md, 'mod.json'), 'w'))
        log = []
        mm = Manager(home=os.path.join(tmp, 'home'), assets=fake, check_running=False, on_log=log.append)
        mm.add(md); mm.enable('mesh-test'); mm.apply()
        blob = mtarchive.inflate_archive('Stadium05', fake)
        (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm == asset]
        orig = open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read()
        want, _ = SV.replace_mesh(orig, 'JumbotronBigSurface', SV.read_obj(os.path.join(md, 'geo', 'ball.obj')),
                                  grow_bounds=True, max_edge=0, bake='vertex')
        assert blob[o:o + n] == want and n == len(orig) + 81264, (n, len(orig))
        assert any('215 -> 1223 vertices' in s for s in log), log
        mm.restore()
        assert {f: open(os.path.join(fake, f), 'rb').read() for f in os.listdir(fake)} == before
        # smb4mm check: an OBJ that is the game's own mesh is not shareable; our own geometry is
        assert modcheck.check(md, manager=mm).shareable
        Vo = SV.Visual(orig)
        SV.write_obj(os.path.join(md, 'geo', 'ball.obj'), [('copy',) + Vo.world(Vo.find_mesh('JumbotronBigSurface'))])
        r = modcheck.check(md, manager=mm)
        assert not r.shareable and any("game's own JumbotronBigSurface" in e for e in r.errors), r.lines()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_logo_slot_op():
    # F3: "logo_slot" = the proven logoimport route (2026-11-24) as an op: trim, fit, centre, flip, encode into
    # CreatorLogosNNN. Installed pixels == logoimport's pipeline for the same PNG; upside down as stored; restore exact.
    import json, shutil, tempfile, mtarchive, phyretex
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from PIL import Image
    from smb4.modmgr import Manager, parse_index, fit_logo, logo_slot_asset
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    idx = 'FrontEndShared.mt.index'
    tmp = tempfile.mkdtemp(prefix='smb4mm_logoslot_')
    try:
        fake = os.path.join(tmp, 'assets'); os.makedirs(fake)
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()):
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))
        before = {f: open(os.path.join(fake, f), 'rb').read() for f in os.listdir(fake)}
        m = os.path.join(tmp, 'logo-slot-test'); os.makedirs(m)
        art = np.zeros((300, 200, 4), np.uint8); art[:150] = (255, 0, 0, 255); art[150:] = (0, 0, 255, 255)
        Image.fromarray(art, 'RGBA').save(os.path.join(m, 'logo.png'))      # red on top, blue below
        json.dump({'id': 'logo-slot-test', 'name': 't', 'version': '0', 'format': 1,
                   'ops': [{'op': 'logo_slot', 'slot': 3, 'png': 'logo.png'}]}, open(os.path.join(m, 'mod.json'), 'w'))
        mm = Manager(home=os.path.join(tmp, 'home'), assets=fake, check_running=False, on_log=lambda s: None)
        mm.add(m); mm.enable('logo-slot-test'); mm.apply()
        blob = mtarchive.inflate_archive('FrontEndShared', fake)
        (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm == logo_slot_asset(3)]
        t = phyretex.parse(blob[o:o + n])
        assert t['pixels'] == phyretex.from_image(t, fit_logo(os.path.join(m, 'logo.png'), t['width'], t['height']))
        img = np.asarray(phyretex.to_image(t).convert('RGBA'))
        h, w = img.shape[:2]
        top, bottom = img[h // 4, w // 2], img[3 * h // 4, w // 2]
        assert top[2] > 200 and top[0] < 50 and bottom[0] > 200 and bottom[2] < 50, (top, bottom)  # stored flipped
        assert img[h // 2, 2, 3] < 10                                                               # padded sides
        mm.restore()
        assert {f: open(os.path.join(fake, f), 'rb').read() for f in os.listdir(fake)} == before
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_profiles():
    # Profiles (2026-12-11): one library, an on/off list per profile; state["enabled"] mirrors the active list (old exes).
    # Switching = ensure_closed + apply (files no longer wanted are restored first); restore() is byte-exact.
    import json, shutil, tempfile
    import site; sys.path.append(site.getusersitepackages())
    from PIL import Image
    from smb4.modmgr import Manager, ModError
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    maps = 'characters/baseball/Props/maps/'
    files = {'a': maps + 'Bat_HandleTape_01_ALB.png.mt.stream', 'b': maps + 'Bat_Branding_Chumpton_MSK.png.mt.stream'}
    tmp = tempfile.mkdtemp(prefix='smb4mm_profiles_')
    try:
        fake = os.path.join(tmp, 'assets')
        for rel in files.values():
            os.makedirs(os.path.dirname(os.path.join(fake, *rel.split('/'))), exist_ok=True)
            shutil.copyfile(os.path.join(A, *rel.split('/')), os.path.join(fake, *rel.split('/')))
        snap = lambda: {rel: open(os.path.join(fake, *rel.split('/')), 'rb').read() for rel in files.values()}
        orig = snap()
        home = os.path.join(tmp, 'home')
        mk = lambda **k: Manager(home=home, assets=fake, check_running=k.get('check_running', False), on_log=lambda s: None)
        mm = mk()
        for mid, rel in files.items():          # two tiny mods on different loose textures (solid colour at the texture's size)
            import phyretex
            t = phyretex.parse(phyretex.inflate(mm.original_readonly(rel)))
            d = os.path.join(tmp, 'src_' + mid); os.makedirs(d)
            Image.new('RGBA', (t['width'], t['height']), (255, 0, 0, 255) if mid == 'a' else (0, 0, 255, 255)).save(
                os.path.join(d, 'x.png'))
            json.dump({'id': mid, 'name': mid, 'version': '1', 'format': 1,
                       'ops': [{'op': 'loose', 'path': rel, 'png': 'x.png'}]}, open(os.path.join(d, 'mod.json'), 'w'))
            mm.add(d)
        # old-style state (no profiles) migrates to "Default"
        mm.enable('a'); mm.apply()
        s = json.load(open(os.path.join(home, 'state.json')))
        for k in ('profiles', 'profile'):
            s.pop(k, None)
        json.dump(s, open(os.path.join(home, 'state.json'), 'w'))
        mm = mk()
        assert mm.profiles() == ['Default'] and mm.active_profile() == 'Default'
        assert mm.state['profiles'] == {'Default': ['a']} and mm.state['enabled'] == ['a']
        after_a = snap()
        assert after_a[files['a']] != orig[files['a']] and after_a[files['b']] == orig[files['b']]
        # a new empty profile; enabling acts on it, Default keeps its list
        mm.new_profile('Testing')
        for bad in (lambda: mm.new_profile('Testing'), lambda: mm.new_profile('  '), lambda: mm.new_profile('x', 'Nope'),
                    lambda: mm.use_profile('Nope'), lambda: mm.delete_profile('Nope'), lambda: mm.rename_profile('Nope', 'y'),
                    lambda: mm.rename_profile('Testing', 'Default')):
            try:
                bad(); raise AssertionError('should raise')
            except ModError:
                pass
        mm.use_profile('Testing')
        assert mm.state['enabled'] == [] and mm.active_profile() == 'Testing'
        mm.enable('b')
        assert mm.state['enabled'] == ['b'] and mm.state['profiles'] == {'Default': ['a'], 'Testing': ['b']}
        assert json.load(open(os.path.join(home, 'state.json')))['enabled'] == ['b']      # old exes read this
        try:
            mm.delete_profile('Testing'); raise AssertionError('deleting the active profile must fail')
        except ModError:
            pass
        mm.apply()
        assert snap()[files['b']] != orig[files['b']] and snap()[files['a']] == orig[files['a']]
        # switching = apply of the other list alone
        mm.switch_profile('Default')
        assert mm.state['applied'] == ['a'] and snap() == after_a
        # game running: switch is refused and nothing changes
        mm2 = mk(check_running=True)
        def running():
            raise ModError('the game is running')
        mm2.ensure_closed = running
        try:
            mm2.switch_profile('Testing'); raise AssertionError('switch must be refused')
        except ModError:
            pass
        assert mm2.active_profile() == 'Default' and mm2.state['enabled'] == ['a'] and snap() == after_a
        assert mk().active_profile() == 'Default'
        # final review (2026-12-11): an older exe (<= 1.7.0) changed and applied "enabled" only -> kept on load,
        # written into the active profile (the same list object)
        st = json.load(open(os.path.join(home, 'state.json')))
        st['enabled'] = ['a', 'b']
        json.dump(st, open(os.path.join(home, 'state.json'), 'w'))
        old_exe = mk()
        assert old_exe.state['profiles']['Default'] == ['a', 'b'] and old_exe.state['enabled'] is old_exe.state['profiles']['Default']
        st['enabled'] = ['a']
        json.dump(st, open(os.path.join(home, 'state.json'), 'w'))
        mm = mk()
        assert mm.state['profiles']['Default'] == ['a'] and mm.state['profiles']['Testing'] == ['b']
        # copy, rename, delete
        mm.new_profile('Both', copy_from='Default'); assert mm.state['profiles']['Both'] == ['a']
        mm.state['profiles']['Both'].append('b')
        mm.rename_profile('Both', 'Pair'); assert mm.state['profiles']['Pair'] == ['a', 'b'] and 'Both' not in mm.profiles()
        mm.rename_profile('Default', 'Main'); assert mm.active_profile() == 'Main' and mm.state['enabled'] == ['a']
        mm.delete_profile('Pair'); mm.delete_profile('Testing')
        try:
            mm.delete_profile('Main'); raise AssertionError('last/active profile must stay')
        except ModError:
            pass
        # remove() refuses a mod that any profile lists; switch refuses a profile with a missing mod
        mm.new_profile('Other'); mm.state['profiles']['Other'].append('b'); mm.save()
        try:
            mm.remove('b'); raise AssertionError('remove must be refused')
        except ModError as e:
            assert 'Other' in str(e)
        shutil.rmtree(mm.mod_dir('b'))     # simulate a vanished mod
        try:
            mm.switch_profile(' Other '); raise AssertionError('switch must be refused')
        except ModError:
            pass
        assert mm.active_profile() == 'Main' and snap() == after_a
        # apply failing mid-switch: previous profile is put back
        d = os.path.join(tmp, 'src_b'); mm.add(d)
        real = mm.apply
        def boom(*a, **k):
            raise ModError('boom')
        mm.apply = boom
        try:
            mm.switch_profile('Other'); raise AssertionError('must raise')
        except ModError:
            pass
        mm.apply = real
        assert mm.active_profile() == 'Main' and mm.state['enabled'] == ['a'] and snap() == after_a
        assert mk().active_profile() == 'Main' and mk().state['enabled'] == ['a']
        mm.delete_profile(' Other ')
        mm.restore()
        assert snap() == orig
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_logo_component_op():
    # Logo tool (2026-11-28, in game ✅): "logo_component" replaces an editor Mascot/Prop/Shape: first layer = the
    # fitted PNG, other layers transparent, tint "none" switches the first layer's default team tint off in the agx.
    # Everything else in the agx stays as it was; restore is byte-exact. Also: smb4logo CLI package is valid + shareable.
    import json, shutil, tempfile, mtarchive, phyretex
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from PIL import Image
    from smb4.modmgr import Manager, ModError, parse_index, fit_logo, load_mod
    from smb4 import logoagx as L, clusterwrite as W, logotool, modcheck
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    idx = 'FrontEndShared.mt.index'
    tmp = tempfile.mkdtemp(prefix='smb4mm_logocomp_')
    try:
        fake = os.path.join(tmp, 'assets'); os.makedirs(fake)
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()):
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))
        shutil.copytree(os.path.join(A, 'localization'), os.path.join(fake, 'localization'))
        snap = lambda: {os.path.relpath(os.path.join(r, f), fake): open(os.path.join(r, f), 'rb').read()
                        for r, _, fs in os.walk(fake) for f in fs}
        before = snap()
        art = np.zeros((300, 200, 4), np.uint8); art[:150] = (255, 0, 0, 255); art[150:] = (0, 0, 255, 255)
        png = os.path.join(tmp, 'logo.png'); Image.fromarray(art, 'RGBA').save(png)   # red on top, blue below
        # the CLI's package, its ops put back to the "png" form of packs made before 2026-12-29 (they must keep working as they
        # were: logos saved with them have no colour row): Toilet own colours, Pixel Shades team tint
        import smb4logo
        pkg = os.path.join(tmp, 'pkg')
        assert smb4logo.main(['--assets', fake, 'new', 'Test logos', png + '=toilet=Test Crest', png, '--out', pkg,
                              '--tint', 'none']) == 0
        m = load_mod(pkg)
        assert [(o['op'], o['component']) for o in m['ops']] == [('logo_component', 'Toilet'),
                                                                 ('logo_component', 'Birthday Cake')], m['ops']
        assert not modcheck.check(pkg).errors
        assert m['ops'][0]['label'] == 'Test Crest' and 'label' not in m['ops'][1]
        for i, (o, comp) in enumerate(zip(m['ops'], ('Toilet', 'Pixel Shades'))):
            del o['layers']
            o.update(component=comp, png=f'logos/raw{i}.png'); shutil.copyfile(png, os.path.join(pkg, 'logos', f'raw{i}.png'))
        m['ops'][1]['tint'] = 'team'
        json.dump({k: v for k, v in m.items() if not k.startswith('_')}, open(os.path.join(pkg, 'mod.json'), 'w'))
        # bad names / duplicates are refused before anything is written
        for bad in ([{'png': png, 'component': 'Nope'}], [{'png': png, 'component': 'Toilet'}] * 2,
                    [{'png': png, 'component': 'We Got Ice'}]):
            try:
                logotool.assign(bad, logotool.picker_roles(assets=fake)); raise AssertionError(bad)
            except ValueError:
                pass
        blob0 = mtarchive.inflate_archive('FrontEndShared', fake)
        w0 = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob0)}
        c0 = {c['name']: c for c in L.components(W.decode(blob0[w0[L.AGX][0]:sum(w0[L.AGX])]))}
        mm = Manager(home=os.path.join(tmp, 'home'), assets=fake, check_running=False, on_log=lambda s: None)
        mm.add(pkg); mm.enable('test-logos'); mm.apply()
        blob = mtarchive.inflate_archive('FrontEndShared', fake)
        w = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob)}
        assert set(w) == set(w0)
        c1 = {c['name']: c for c in L.components(W.decode(blob[w[L.AGX][0]:sum(w[L.AGX])]))}
        assert logotool.picker_roles(assets=fake)['Toilet'] == ['colour1', 'keep']     # with such a pack in the game too
        for name, c in c0.items():   # only Toilet's first layer changed its tint flags
            for e0, e1 in zip(c['entries'], c1[name]['entries']):
                want = dict(e0, has_team=0, has_explicit=0) if (name, e0 is c['entries'][0]) == ('Toilet', True) else e0
                assert {k: e1[k] for k in want} == want, (name, e0, e1)
        tex = lambda a: phyretex.parse(blob[w[a][0]:sum(w[a])])
        t = tex(c0['Toilet']['entries'][0]['texture'])
        assert t['pixels'] == phyretex.from_image(t, fit_logo(png, t['width'], t['height']))
        img = np.asarray(phyretex.to_image(t).convert('RGBA'))
        h, wd = img.shape[:2]
        assert img[h // 4, wd // 2][2] > 200 and img[3 * h // 4, wd // 2][0] > 200      # stored upside down
        assert np.asarray(phyretex.to_image(tex(c0['Toilet']['entries'][1]['texture'])).convert('RGBA'))[..., 3].max() < 8
        t = tex(c0['Pixel Shades']['entries'][0]['texture'])
        assert t['pixels'] == phyretex.from_image(t, fit_logo(png, t['width'], t['height']))
        beer = c0['Beer']['entries'][0]['texture']                                       # untouched component
        assert blob[w[beer][0]:sum(w[beer])] == blob0[w0[beer][0]:sum(w0[beer])]
        from smb4 import localization as Lz
        for lang in ('en-US', 'ja-JP'):                       # label = the piece's text in every game language
            raw = open(os.path.join(fake, 'localization', f'localization.{lang}.mt'), 'rb').read()
            txt, _ = Lz.strings(W.decode(Lz.inflate(raw)))
            assert txt['LogoEditor/LogoComponent/Prop/Toilet'] == 'Test Crest', lang
            txt0, _ = Lz.strings(W.decode(Lz.inflate(before[os.path.join('localization', f'localization.{lang}.mt')])))
            assert {k: v for k, v in txt.items() if not k.endswith('/Prop/Toilet')} ==                 {k: v for k, v in txt0.items() if not k.endswith('/Prop/Toilet')}, lang
        mm.restore()
        assert snap() == before
        # the op refuses creator logos (not in the picker) at build time
        json.dump({'id': 'bad', 'name': 'b', 'version': '0', 'ops': [
            {'op': 'logo_component', 'component': 'Fuzzy', 'png': 'logos/01.png'}]}, open(os.path.join(pkg, 'mod.json'), 'w'))
        mm.disable('test-logos'); mm.add(pkg); mm.enable('bad')
        try:
            mm.apply(); raise AssertionError('creator component accepted')
        except ModError as e:
            assert 'logo_slot' in str(e)
        assert snap() == before
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def logotool_own_colours_keep_the_colour_row():
    # In game 2026-12-29: a piece whose colour layer lost its team tint is saved without a colour row (colorKey 74). With
    # the mod out of the game, opening that team's logo editor crashes. So the Logo Tool leaves the tints alone: own-colour
    # art goes in the piece's untinted layer, its colour layers stay empty. Pieces without an untinted layer are refused.
    import json, shutil, tempfile, mtarchive, phyretex
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from PIL import Image
    from smb4.modmgr import Manager, parse_index, fit_logo
    from smb4 import logoagx as L, logotool, modcheck
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    idx = 'FrontEndShared.mt.index'
    tmp = tempfile.mkdtemp(prefix='smb4mm_logoown_')
    try:
        fake = os.path.join(tmp, 'assets'); os.makedirs(fake)
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()):
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))
        art = np.zeros((300, 200, 4), np.uint8); art[:150] = (255, 0, 0, 255); art[150:] = (0, 0, 255, 255)
        png = os.path.join(tmp, 'logo.png'); Image.fromarray(art, 'RGBA').save(png)
        roles = logotool.picker_roles(assets=fake)
        assert all('keep' in roles[n] for n in logotool.SUGGESTED)
        for comp in ('Pixel Shades', 'Rectangle 3'):
            try:
                logotool.assign([{'png': png, 'component': comp}], roles); raise AssertionError(comp)
            except ValueError as e:
                assert 'own colours' in str(e), e
            for ok in ({'tint': 'team'}, {'areas': None}):       # coloured by the game: any piece will do
                logotool.assign([dict(ok, png=png, component=comp)], roles)
        pkg = os.path.join(tmp, 'pkg')
        logotool.make_package(pkg, 'own', 'Own', logotool.assign(
            [{'png': png, 'component': 'Toilet'}, {'png': png, 'component': 'Birthday Cake'}], roles))
        ops = json.load(open(os.path.join(pkg, 'mod.json')))['ops']
        assert [o['layers'] for o in ops] == [[None, 'logos/01.png'], [None, None, 'logos/02.png']], ops
        assert not modcheck.check(pkg).errors
        blob0 = mtarchive.inflate_archive('FrontEndShared', fake)
        w0 = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob0)}
        mm = Manager(home=os.path.join(tmp, 'home'), assets=fake, check_running=False, on_log=lambda s: None)
        mm.add(pkg); mm.enable('own'); mm.apply()
        blob = mtarchive.inflate_archive('FrontEndShared', fake)
        w = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob)}
        agx = blob[w[L.AGX][0]:sum(w[L.AGX])]
        assert agx == blob0[w0[L.AGX][0]:sum(w0[L.AGX])]                  # the pieces' tints are the game's own
        from smb4 import clusterwrite as W
        for c in L.components(W.decode(agx)):
            if c['name'] in ('Toilet', 'Birthday Cake'):
                *colour, keep = [phyretex.parse(blob[w[e['texture']][0]:sum(w[e['texture']])]) for e in c['entries']]
                assert all(np.asarray(phyretex.to_image(t).convert('RGBA'))[..., 3].max() < 8 for t in colour), c['name']
                assert keep['pixels'] == phyretex.from_image(keep, fit_logo(png, keep['width'], keep['height'])), c['name']
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_logo_component_game_colours():
    # "colour it in the game": the logo is split into the piece's own layers (Colour 1 mask, Colour 2 mask, kept
    # layer) and the game's tints stay, so the logo editor colours it like a built-in piece (save colorKey 74/75).
    import json, shutil, tempfile, mtarchive, phyretex
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from PIL import Image
    from smb4.modmgr import Manager, parse_index, load_mod
    from smb4 import logoagx as L, clusterwrite as W, logotool, modcheck
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    idx = 'FrontEndShared.mt.index'
    tmp = tempfile.mkdtemp(prefix='smb4mm_logogc_')
    try:
        fake = os.path.join(tmp, 'assets'); os.makedirs(fake)
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()):
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))
        before = {f: open(os.path.join(fake, f), 'rb').read() for f in os.listdir(fake)}
        art = np.zeros((300, 300, 4), np.uint8)
        art[:100] = (220, 30, 30, 255); art[100:200] = (30, 60, 220, 255); art[200:] = (10, 10, 10, 255)
        png = os.path.join(tmp, 'logo.png'); Image.fromarray(art, 'RGBA').save(png)   # red / blue / black bands
        cols, _ = logotool.palette(png)
        areas = logotool.default_areas(cols)
        got = {tuple(c['rgb']): a for c, a in zip(cols, areas)}
        assert sorted(got.values()) == ['colour1', 'colour2', 'keep'], got          # red, blue -> colours; black kept
        import smb4logo
        pkg = os.path.join(tmp, 'pkg')
        assert smb4logo.main(['--assets', fake, 'new', 'GC', png + '=Birthday Cake', '--game-colours', '--out', pkg]) == 0
        m = load_mod(pkg)
        op, = m['ops']
        assert op['layers'] == ['logos/01_colour1.png', 'logos/01_colour2.png', 'logos/01_keep.png'], op
        assert m['format'] == 2                     # older smb4mm (format 1) says 'needs a newer smb4mm'
        assert not modcheck.check(pkg).errors
        blob0 = mtarchive.inflate_archive('FrontEndShared', fake)
        w0 = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob0)}
        c0 = {c['name']: c for c in L.components(W.decode(blob0[w0[L.AGX][0]:sum(w0[L.AGX])]))}
        mm = Manager(home=os.path.join(tmp, 'home'), assets=fake, check_running=False, on_log=lambda s: None)
        mm.add(pkg); mm.enable('gc'); mm.apply()
        blob = mtarchive.inflate_archive('FrontEndShared', fake)
        w = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob)}
        assert blob[w[L.AGX][0]:sum(w[L.AGX])] == blob0[w0[L.AGX][0]:sum(w0[L.AGX])]   # tints untouched: agx as is
        for e, rel in zip(c0['Birthday Cake']['entries'], op['layers']):
            t = phyretex.parse(blob[w[e['texture']][0]:sum(w[e['texture']])])
            want = Image.open(os.path.join(pkg, rel)).convert('RGBA').resize((t['width'], t['height']), Image.LANCZOS)
            assert t['pixels'] == phyretex.from_image(t, want.transpose(Image.FLIP_TOP_BOTTOM)), rel
        c1 = np.asarray(Image.open(os.path.join(pkg, op['layers'][0])).convert('RGBA'))
        keep = np.asarray(Image.open(os.path.join(pkg, op['layers'][2])).convert('RGBA'))
        ys = np.nonzero(c1[..., 3] > 200)[0]; yk = np.nonzero(keep[..., 3] > 200)[0]
        assert c1[ys[0] + 5, 256, :3].min() > 230 and len(ys) and len(yk) and yk.min() > ys.max()   # white mask on top, black kept below
        mm.restore()
        assert {f: open(os.path.join(fake, f), 'rb').read() for f in os.listdir(fake)} == before
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def asset_catalog_and_export():
    # F4: smb4assets scan (partial, fast) lists each moddable thing with its op; export writes the originals + ops
    # that load as a valid mod.json; smb4mm check refuses the exported originals (reference only, never ship them).
    import json, shutil, tempfile
    import smb4assets as SA
    from smb4 import modcheck as C, edits as E
    from smb4.modmgr import Manager, load_mod
    need_game()
    try:
        E.find_vgmstream()
    except E.EditError:
        raise Skip('vgmstream not found')
    rows = SA.scan(only=r'^StaticAssetsStadiumShared$|Props/maps/Bat_HandleTape_01_ALB|sb_sfx_foley|localization|parks|logo',
                   say=lambda s: None)
    by = lambda pred: [r for r in rows if pred(r)]
    alb = by(lambda r: r['asset'].endswith('/Bat_Wood_ALB.png'))
    assert len(alb) == 1 and alb[0]['op'] == 'texture' and alb[0]['container'] == 'StaticAssetsStadiumShared'
    assert alb[0]['detail'].startswith('BC'), alb[0]
    tape = by(lambda r: r['asset'].endswith('Bat_HandleTape_01_ALB.png.mt.stream'))
    assert len(tape) == 1 and tape[0]['op'] == 'loose'
    snd = by(lambda r: r['op'] == 'wwise' and r['asset'] == '75067524')
    assert len(snd) == 1 and snd[0]['container'] == 'audio/wwise/sb_sfx_foley.bnk'
    txt = by(lambda r: r['asset'] == 'StadiumNames/Stadium05')
    assert len(txt) == 1 and txt[0]['detail'] == 'Motor Yard' and txt[0]['op'] == 'strings'
    assert len(by(lambda r: r['kind'] == 'park')) == 23 and len(by(lambda r: r['kind'] == 'logo slot')) == 13
    assert all(r['op'] in ('', 'texture', 'loose', 'wwise', 'strings', 'fence', 'logo_slot') for r in rows)
    tmp = tempfile.mkdtemp(prefix='smb4_assets_')
    try:
        cat = os.path.join(tmp, 'cat.csv')
        SA.write_catalog(rows, cat)
        assert len(SA.read_catalog(cat)) == len(rows)
        pick = alb + tape + snd + txt + by(lambda r: r['kind'] == 'logo slot')[:1] + by(lambda r: r['asset'] == 'Stadium01')
        out = os.path.join(tmp, 'export')
        snips = SA.export(pick, out, say=lambda s: None)
        assert len(snips) == 6 and os.path.exists(os.path.join(out, 'mod_snippets.json'))
        for f in ('Bat_Wood_ALB.png', 'Bat_HandleTape_01_ALB.png', '75067524.wav', 'text.json'):
            assert os.path.exists(os.path.join(out, f)), f
        json.dump({'id': 'from-export', 'name': 'x', 'version': '0', 'format': 1, 'ops': snips},
                  open(os.path.join(out, 'mod.json'), 'w'))
        load_mod(out)                                     # the snippets are valid ops as they stand
        rep = C.check(out, Manager(check_running=False, on_log=lambda s: None, saves=False))
        e = '\n'.join(rep.errors)
        assert not rep.shareable and "identical to the game's own texture" in e and "own sound" in e, rep.lines()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_stream_op():
    # F3b: "stream" op replaces a streamed sound (loose <id>.wem) with PCM and points every bank source that streams
    # it at PCM (Sound and MusicTrack). Music tracks keep the original length. Only those 4-byte plugin ids change in
    # the banks; restore = original bytes. ids: 650896689 = title UI tick (sb_sfx_ui Sound), 221634016 = main menu
    # music (sb_music MusicTrack), both seen opening in the C1 add-on log.
    import json, shutil, tempfile, wwbank, wwpatch
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4.modmgr import Manager
    from smb4 import edits as E
    need_game()
    try:
        E.find_vgmstream()
    except E.EditError:
        raise Skip('vgmstream not found')
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    tick, music = 650896689, 221634016
    rels = ['audio/wwise/sb_sfx_ui.bnk', 'audio/wwise/sb_music.bnk', f'audio/wwise/{tick}.wem', f'audio/wwise/{music}.wem']
    tmp = tempfile.mkdtemp(prefix='smb4mm_stream_')
    try:
        fake = os.path.join(tmp, 'assets')
        os.makedirs(os.path.join(fake, 'audio', 'wwise'))
        for r in rels:
            shutil.copyfile(os.path.join(A, r), os.path.join(fake, r))
        before = {r: open(os.path.join(fake, r), 'rb').read() for r in rels}
        m = os.path.join(tmp, 'stream-test'); os.makedirs(m)
        sr = 48000
        t = np.arange(int(0.5 * sr)) / sr
        E.write_wav(os.path.join(m, 'tone2k.wav'), (0.4 * np.sin(2 * np.pi * 2000 * t))[:, None].astype(np.float32), sr)
        E.write_wav(os.path.join(m, 'tone1k.wav'), (0.4 * np.sin(2 * np.pi * 1000 * t))[:, None].astype(np.float32), sr)
        json.dump({'id': 'stream-test', 'name': 't', 'version': '0', 'format': 1, 'ops': [
            {'op': 'stream', 'media': tick, 'wav': 'tone2k.wav'},
            {'op': 'stream', 'media': music, 'wav': 'tone1k.wav'}]}, open(os.path.join(m, 'mod.json'), 'w'))
        log = []
        mm = Manager(home=os.path.join(tmp, 'home'), assets=fake, check_running=False, on_log=log.append)
        refs = mm.stream_refs()
        assert {b for b, _, _ in refs[tick]} == {'audio/wwise/sb_sfx_ui.bnk'} and any(ty == 11 for _, ty, _ in refs[music])
        mm.add(m); mm.enable('stream-test'); mm.apply()
        assert any('music track: fitted' in s for s in log), log
        x0, sr0 = E.decode_wem(before[f'audio/wwise/{music}.wem'])
        x1, sr1 = E.decode_wem(open(os.path.join(fake, f'audio/wwise/{music}.wem'), 'rb').read())
        assert (len(x1), sr1, x1.shape[1]) == (len(x0), sr0, x0.shape[1])            # same length as the original
        spec = np.abs(np.fft.rfft(x1[: sr1 // 4, 0]))
        assert abs(np.argmax(spec) * sr1 / (2 * (len(spec) - 1)) - 1000) < 10       # our 1 kHz tone, then silence
        assert np.abs(x1[sr1:, :]).max() < 1e-3
        y, ysr = E.decode_wem(open(os.path.join(fake, f'audio/wwise/{tick}.wem'), 'rb').read())
        spec = np.abs(np.fft.rfft(y[:, 0]))
        assert abs(np.argmax(spec) * ysr / (2 * (len(spec) - 1)) - 2000) < 10 and abs(len(y) / ysr - 0.5) < 0.01
        for r in rels[:2]:
            new = open(os.path.join(fake, r), 'rb').read()
            assert len(new) == len(before[r])
            diff = np.flatnonzero(np.frombuffer(new, np.uint8) != np.frombuffer(before[r], np.uint8))
            srcs = {so: sid for ty, so, plug, st, sid in wwpatch.stream_sources(wwbank.parse(before[r]))}
            assert diff.size and all(any(so <= d < so + 4 and srcs[so] in (tick, music) for so in srcs) for d in diff), r
        mm.restore()
        assert {r: open(os.path.join(fake, r), 'rb').read() for r in rels} == before
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def example_mods_check_and_build():
    # F5: the example mods and the template are SHAREABLE and build against the real install into a temp folder
    # (game untouched): bat-stripes darkens 8 of 16 bands of the bat wood; short-porch puts Apple Field's right-field
    # line at 314 ft (left/center unchanged) and renames the park.
    import shutil, tempfile, mtarchive, phyretex, phyrephys
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4.modmgr import Manager, parse_index
    from smb4 import modcheck as C, stadium as S, clusterwrite as W, localization as L, edits as E
    need_game()
    try:
        E.find_vgmstream()
    except E.EditError:
        raise Skip('vgmstream not found')
    ex = os.path.join(ROOT, 'mods', 'examples')
    tmp = tempfile.mkdtemp(prefix='smb4_examples_')
    try:
        mm = Manager(home=os.path.join(tmp, 'home'), check_running=False, on_log=lambda s: None, saves=False)
        for d in ('bat-stripes', 'short-porch', '../template'):
            r = C.check(os.path.join(ex, d), mm)
            assert r.shareable, (d, r.lines())
            mm.add(os.path.join(ex, d))
        mm.enable('bat-stripes'); mm.enable('short-porch')
        out = os.path.join(tmp, 'out')
        files, added = mm.apply(out_dir=out)
        A = mm.assets
        # bat: rebuild the archive view from the original chunks + our new index/chunks
        names = parse_index(files['StaticAssetsStadiumShared.mt.index'])
        raws = [added[n] if n in added else open(os.path.join(A, n), 'rb').read() for n in names]
        import zlib
        dz = zlib.decompressobj(-15)
        blob = b''.join(dz.decompress(x) for x in raws) + dz.flush()
        (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm.endswith('/Bat_Wood_ALB.png')]
        img = np.asarray(phyretex.to_image(phyretex.parse(blob[o:o + n])).convert('L'), np.float32)
        orig_blob = mtarchive.inflate_archive('StaticAssetsStadiumShared', A)
        (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(orig_blob) if nm.endswith('/Bat_Wood_ALB.png')]
        img0 = np.asarray(phyretex.to_image(phyretex.parse(orig_blob[o:o + n])).convert('L'), np.float32)
        band = [float((img[b * 64 + 8: b * 64 + 56] / np.maximum(img0[b * 64 + 8: b * 64 + 56], 1)).mean())
                for b in range(16)]                       # stripes.png: 64-px bands, odd ones white = darkened
        assert all(0.25 < band[b] < 0.45 for b in range(1, 16, 2)) and all(0.95 < band[b] < 1.05 for b in range(0, 16, 2)), band
        assert 'audio/wwise/sb_sfx_foley.bnk' in files
        # park: Stadium01 physics in the new archive
        names = parse_index(files['Stadium01.mt.index'])
        raws = [added[n] if n in added else open(os.path.join(A, n), 'rb').read() for n in names]
        dz = zlib.decompressobj(-15)
        blob = b''.join(dz.decompress(x) for x in raws) + dz.flush()
        where = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob)}
        ph, _, _ = S.cluster_names('Stadium01', list(where))
        o, n = where[ph]
        d = S.distances_ft(S.profile(phyrephys.parse(blob[o:o + n])))
        assert abs(d['right'] - 314) < 1 and abs(d['left'] - 338) < 1.5 and abs(d['center'] - 417) < 1.5, d
        s, _ = L.strings(W.decode(L.inflate(files['localization/localization.en-US.mt'])))
        assert s['StadiumNames/Stadium01'] == 'Apple Field (Short Porch)'
        assert not os.path.exists(os.path.join(A, '..', '..', 'smb4mm_tmp'))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test
def mod_manager_polish_offline():
    # D4/E1: --help works anywhere, a mod.json typo gives a plain message (no traceback), a BOM is accepted,
    # the icon builds (all sizes), and the GUI's "installed" check counts only files smb4mm wrote.
    import subprocess, tempfile, shutil, json as _j
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    mm = os.path.join(ROOT, 'tools', 'smb4mm.py')
    r = subprocess.run([sys.executable, '-I', mm, 'check', '--help'], capture_output=True, text=True)
    assert r.returncode == 0 and 'Usage' in r.stdout, r.stdout + r.stderr
    d = tempfile.mkdtemp(prefix='smb4_polish_')
    try:
        bad = os.path.join(d, 'bad'); os.makedirs(bad)
        open(os.path.join(bad, 'mod.json'), 'w').write('{"id": "bad", "ops": [1,],}')
        r = subprocess.run([sys.executable, '-I', mm, 'check', bad], capture_output=True, text=True)
        assert r.returncode == 1 and 'not valid JSON' in r.stdout and 'line 1' in r.stdout, r.stdout + r.stderr
        assert 'Traceback' not in r.stdout + r.stderr
        from smb4.modmgr import load_mod
        bom = os.path.join(d, 'bom'); os.makedirs(bom)
        open(os.path.join(bom, 'mod.json'), 'wb').write(bytes([0xEF, 0xBB, 0xBF]) + _j.dumps(
            {"id": "bom", "name": "b", "version": "1", "ops": []}).encode())
        assert load_mod(bom)['id'] == 'bom'
        from smb4.icon import write_ico
        from PIL import Image
        ico = write_ico(os.path.join(d, 'i.ico'))
        assert (256, 256) in Image.open(ico).info['sizes'] and (16, 16) in Image.open(ico).info['sizes']
        import smb4mm_api as G

        class FakeMM:
            def status(self):
                return [('a', 'modded'), ('b', 'original'), ('c', 'CHANGED BY GAME'), ('d', 'added')]

            def extras(self):
                return []
        assert G.installed(FakeMM()) == (['a', 'd'], [])
        tgt, args = G.restore_shortcut_cmd()
        assert '--restore' in args and os.path.isfile(tgt)
    finally:
        shutil.rmtree(d, ignore_errors=True)


@test
def mm_opens_tool_windows():
    # 2.2: one exe. The mod manager's tool buttons open the Texture Tool / Logo Tool as more windows of the same
    # program, each with its own API; the exe's --texture / --logo flags run them alone.
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import smb4mm_api as G, smb4mm_gui as W, smb4texture_api as TA, smb4logo_api as LA
    opened, real = [], W.open_window
    W.open_window = lambda api, page, *a: opened.append((type(api), page, getattr(api, '_open_at_start', None)))
    home = os.path.join(ROOT, 'build', 'nohome')
    real_t, real_l = TA.TextureApi.__init__, LA.LogoApi.__init__
    TA.TextureApi.__init__ = lambda self: real_t(self, home=home, game=None)
    LA.LogoApi.__init__ = lambda self: real_l(self, home=home, game=None)
    try:
        api = G.MmApi.__new__(G.MmApi)
        G.Bridge.__init__(api, 'test')
        assert api.open_tool('SMB4TextureTool', ['--open', 'C:/x.zip']) == {'ok': True}
        assert api.open_tool('SMB4LogoTool', []) == {'ok': True}
        assert 'error' in api.open_tool('Nope', [])
    finally:
        W.open_window = real
        TA.TextureApi.__init__, LA.LogoApi.__init__ = real_t, real_l
    assert opened == [(TA.TextureApi, 'texture.html', 'C:/x.zip'), (LA.LogoApi, 'logo.html', None)], opened
    src = open(W.__file__, encoding='utf-8').read()
    assert '["--texture"]' in src and '["--logo"]' in src



# ---- released-mods catalog + smb4mm get (H8, 2026-12-11) ----
@test
def mods_catalog_and_get_offline():
    # mods/catalog.json: every entry valid + shareable; zips are reproducible; `smb4mm catalog` / `get` download from a
    # (local) catalog, verify size + sha256 + the package check, add to the library; a tampered zip and a non-https
    # url are refused, nothing added.
    import subprocess, tempfile, shutil, json as _j, hashlib
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import modcatalog
    assert modcatalog.check(quiet=True) == [], modcatalog.check(quiet=True)
    cat = modcatalog.read()
    assert {'short-porch', 'bat-stripes', 'hexbox'} <= {e['id'] for e in cat['mods']}
    d = tempfile.mkdtemp(prefix='smb4_catalog_')
    try:
        mods = [e for e in cat['mods'] if e['kind'] == 'mod' and 'source' in e]     # not the ready zips: tests/t_catalog_zip.py
        for e in mods:
            z1, z2 = os.path.join(d, 'a.zip'), os.path.join(d, e['id'] + '.zip')
            files = modcatalog.folder_files(os.path.join(ROOT, e['source']))
            modcatalog.zip_files(z1, files); modcatalog.zip_files(z2, files)
            data = open(z2, 'rb').read()
            assert data == open(z1, 'rb').read(), 'zip not reproducible'
            if e.get('sha256'):   # the committed catalog matches what build makes
                assert hashlib.sha256(data).hexdigest() == e['sha256'], e['id']
            e.update(url=e['id'] + '.zip', sha256=hashlib.sha256(data).hexdigest(), size=len(data))
        local = os.path.join(d, 'catalog.json')
        _j.dump({'mods': mods + [e for e in cat['mods'] if e['kind'] == 'addon']}, open(local, 'w'))
        home = os.path.join(d, 'home')
        mm = [sys.executable, '-I', os.path.join(ROOT, 'tools', 'smb4mm.py'), '--home', home, '--assets',
              os.path.join(d, 'nogame')]
        env = dict(os.environ, SMB4MM_CATALOG=local)
        run = lambda *a: subprocess.run(mm + list(a), capture_output=True, text=True, env=env)
        r = run('catalog')
        assert r.returncode == 0 and 'short-porch' in r.stdout and 'add-on, installed by hand' in r.stdout, r.stdout + r.stderr
        r = run('get', 'short-porch', 'bat-stripes')
        assert r.returncode == 0 and 'added short-porch 1.0.0' in r.stdout and 'added bat-stripes' in r.stdout, r.stdout + r.stderr
        assert '[have]' in run('catalog').stdout
        r = run('get', 'hexbox')
        assert r.returncode == 1 and 'not a mod-manager mod' in r.stderr, r.stdout + r.stderr
        # tampered zip: one byte changed -> refused, not added (to a fresh library)
        home = mm[4] = os.path.join(d, 'home2')
        z = os.path.join(d, 'bat-stripes.zip')
        b = bytearray(open(z, 'rb').read()); b[-30] ^= 1; open(z, 'wb').write(bytes(b))
        r = run('get', 'bat-stripes')
        assert r.returncode == 1 and 'sha256 does not match' in r.stderr, r.stdout + r.stderr
        assert not os.path.exists(os.path.join(home, 'mods', 'bat-stripes'))
        from smb4 import catalog
        try:
            catalog.load('http://example.invalid/catalog.json'); assert False
        except catalog.CatalogError as e:
            assert 'only https' in str(e)
        assert catalog.state_of({'id': 'x', 'version': '1.10.0'}, {'x': {'version': '1.9.2'}}) == 'update'
    finally:
        shutil.rmtree(d, ignore_errors=True)

# ---- public hex colour box add-on (H8, 2026-12-11) ----
@test
def hexbox_addon_offline():
    # addon/hexbox: the hex box alone as a proxy version.dll (no hooks, nothing from the exe). A dummy host imports
    # version.dll like the game, plants a picker widget + copies + decoys, drives the box; same checks as H6.
    import subprocess, tempfile, shutil, re
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import hexbox
    from smb4 import hexcolour
    try:
        zig = hexbox.find_zig()
    except SystemExit:
        raise Skip('zig not installed (winget install zig.zig)')
    tmp = tempfile.mkdtemp(prefix='hexbox_test_')
    try:
        b, home = os.path.join(tmp, 'bin'), os.path.join(tmp, 'home')
        os.makedirs(b); os.makedirs(home)
        for cmd in (hexbox.build_cmd(zig, os.path.join(b, 'version.dll')),
                    [zig, 'cc', '-target', 'x86_64-windows-gnu', '-O1', '-o', os.path.join(b, 'testhost.exe'),
                     os.path.join(hexbox.SRC, 'testhost.c'), '-lversion', '-luser32']):
            r = subprocess.run(cmd, capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
        r = subprocess.run([os.path.join(b, 'testhost.exe')], cwd=b, capture_output=True, text=True,
                           env=dict(os.environ, SMB4HEXBOX_DIR=home), timeout=60)
        out = r.stdout
        assert int(re.search(r'versize (\d+)', out).group(1)) > 0 and 'done' in out, out
        assert [int(x) for x in re.search(r'^lin (.*)$', out, re.M).group(1).split()] == [
            hexcolour.linear(c) for c in range(256)], out
        assert [int(x) for x in re.search(r'^shown (.*)$', out, re.M).group(1).split()] == [
            hexcolour.shown(c) for c in range(256)], out
        assert hexcolour.stored(hexcolour.parse('#1E5AA8')) == 0xFF031A64   # H5, in game
        assert 'hexbox found' in out and 'hexvisible 1 0' in out, out
        assert re.search(r'^status1 Type a colour', out, re.M), out
        assert re.search(r'^status2 Replaced 10 of 10 copies of the pick \(#AB5CF2\) with #1E5AA8 '
                         r'\(the game shows #1C5AA8\)', out, re.M), out
        assert 'hexcopies 10 swatch 5 unaligned 1' in out, out
        assert re.search(r'^status3 No pick found that is safe to change', out, re.M), out
        g = hexcolour.display(0xFF4C4C4C)
        assert re.search(rf'^status4 Replaced 7 of 7 copies of the pick \(#{g:06X}\) with #C8102E '
                         r'\(the game shows #C80D2E\)', out, re.M), out
        assert 'greypick 7 greys 27' in out, out
        # H10: a fresh pick above the band (bright orange, 59 copies) is refused with the reason, nothing written
        assert re.search(r'^status5 Your pick \(#[0-9A-F]{6}\) is in game memory 59 times: too common', out, re.M), out
        assert 'common 59' in out, out
        log = open(os.path.join(home, 'hexbox.txt'), encoding='utf-8').read()
        assert 'hex colour box 1.0.1 loaded (offline only); real version.dll ok' in log, log
        assert 'chosen the only non-grey' in log and 'chosen the new one' in log and 'HEX look (box shown)' in log, log
        assert 'HEX box ready; hotkey Ctrl+Shift+H' in log and 'game closed' in log, log
        # the source holds no exe-derived numbers and hooks nothing
        src = open(os.path.join(hexbox.SRC, 'hexbox.c'), encoding='utf-8').read() + open(
            os.path.join(hexbox.SRC, 'hexbox_core.h'), encoding='utf-8').read()
        assert 'swap_slot' not in src and 'classes.txt' not in src and 'rva' not in src.lower(), 'private parts in hexbox'
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

# ---- Fenway rebuild feasibility (2026-12-04) ----
def _need_gen(f):
    """The private Fenway generators are not in the public copy: skip their tests there."""
    if not os.path.exists(os.path.join(ROOT, 'mods', 'packages', f)):
        raise Skip(f'mods/packages/{f} missing (private Fenway build)')

def _fenway_lab(f):
    return lab('lab/parks/fenway/crowd/' + f)

@test
def cluster_header_classes_rule():
    # The header class-id table = one entry per list of a dynamic-layout class (PParameterBuffer, PStateObjects,
    # PAnimationClipBinding), in list order, each the number of 16-byte children (field records) of that object.
    from smb4 import clusterwrite as W, clustergraph as G
    ps = lab_clusters()
    if not ps:
        raise Skip('no clusters under lab/')
    n = 0
    for p in ps:
        d = W.decode(open(p, 'rb').read())
        dyn = G.header_class_lists(d)                     # raises if the rule fails
        for li in dyn:
            assert all(c[1] < len(d.lists[li].objects) for c in G.children_of(d, li)), p
        n += bool(dyn)
    print(f'    {len(ps)} clusters, {n} with header classes')

@test
def clustergraph_new_mesh_instance_shape():
    # Check 1: a NEW mesh in the park .DAE (copy of WallHigh_02 incl. own GPU data), reshaped by replace_mesh; a
    # NEW level instance with its own material + albedo; a NEW collision shape. Originals unchanged.
    import struct
    from smb4 import clusterwrite as W, clusterinsert as I, clustergraph as G, stadiumvis as SV
    import numpy as np, phyrephys
    b = open(_fenway_lab('Stadium05.DAE'), 'rb').read()
    nb, rep = G.add_mesh(b, 'WallHigh_02', 'T_NewPole')
    V0, V = SV.Visual(b), SV.Visual(nb)
    for x, y in zip(V0.segments(V0.find_mesh('WallHigh_02')), V.segments(V.find_mesh('T_NewPole'))):
        (sa, ia), (sb, ib) = V0.read(x), V.read(y)
        assert (ia == ib).all() and all((sa[k] == sb[k]).all() for k in sa)
    a, d = W.decode(b), W.decode(nb)
    added = {li: list(range(a.lists[li].count, d.lists[li].count)) for li in range(len(a.lists))
             if d.lists[li].count != a.lists[li].count}
    assert not I.check_unchanged(a, d, added)
    assert d.gpu[:a.header[18]] == a.gpu[:a.header[18]] and d.gpu[-a.header[21]:] == a.gpu[-a.header[21]:]
    P = np.array([[0, 94, 0], [1, 94, 0], [0, 95, 0], [0, 94, 10.0]])
    nb2, _ = SV.replace_mesh(nb, 'T_NewPole', SV.Geometry(P, [[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]),
                             segment=0, max_edge=0, bake='vertex', grow_bounds=True)
    V2 = SV.Visual(nb2)
    st, idx = V2.read(V2.segments(V2.find_mesh('T_NewPole'))[0])
    R, t = V2.matrix(V2.instances_of(V2.find_mesh('T_NewPole'))[0])
    assert len(idx) == 12 and abs((st[('Vertex', 0)] @ R.T + t)[:, 2].max() - 10) < 1e-3
    lb = open(_fenway_lab('Stadium05A.plv'), 'rb').read()
    alb = 'assets/maps/stadiums/_Test/Test_ALB.png'
    nl, lrep = G.add_level_instance(lb, 'WallHigh_02', 'T_NewPole', albedo=alb)
    ld = W.decode(nl)
    assert len(ld.lists) == len(W.decode(lb).lists) + 2 and len(lrep['albedo_slots']) == 2
    G.header_class_lists(ld)
    ids = G._id_strings(ld, G._cls(ld, 'PAssetReferenceImport'))
    for li, src in lrep['albedo_slots']:
        (f,) = [f for f in ld.fixups['pointer'][li] if f['source'] == src and f['user'] is not None]
        assert ids[struct.unpack('>H', I.user_data(ld, f['user']))[0]][2] == alb
    assert [k for k, *_ in SV.level_instances(nl, 'T_NewPole')] == [lrep['new_instance']]
    pb = open(_fenway_lab('Stadium05_Physics.DAE'), 'rb').read()
    np_, prep = G.add_physics_shape(pb, 'P_FieldWallPadded02', 'P_TestShape')
    n0 = [m['name'] for m in phyrephys.parse(pb)['meshes']]
    m1 = phyrephys.parse(np_)['meshes']
    assert [m['name'] for m in m1] == n0 + ['P_TestShape']
    assert phyrephys.tris(m1[-1]) == phyrephys.tris(m1[n0.index('P_FieldWallPadded02')])

@test
def park_cameras_read_and_move():
    # Check 2: 31 cinematic cameras in StadiumNNExtras.agx; each own clip starts at the rest pose; move() shifts one
    # camera's Translation keys in all 32 clips + rest/node matrices, same size, nothing else changes.
    from smb4 import parkcams as PC
    b = open(_fenway_lab('Stadium05Extras.agx'), 'rb').read()
    cams = PC.read(b)
    assert len(cams) == 31 and all(len(c.channels) == 32 for c in cams.values())
    assert all(max(abs(c.path[0][i] - c.rest[i]) for i in range(3)) < 1e-3 for c in cams.values())
    s6 = cams['Camera_Static06'].rest
    assert abs(s6[0] - 6.0) < 0.01 and abs(s6[1] - 113.13) < 0.01 and abs(s6[2] - 18.0) < 0.01
    nb, rep = PC.move(b, 'Camera_Static08', to=(30.0, 80.0, 15.0))
    assert len(nb) == len(b) and rep['clips'] == 32
    c2 = PC.read(nb)
    assert all(abs(c2['Camera_Static08'].rest[i] - v) < 1e-3 for i, v in enumerate((30, 80, 15)))
    assert all(c2[k].path == cams[k].path for k in cams if k != 'Camera_Static08')
    # fade (lab-fenway-stands 0.2.0, fly-ins): full offset at the clip start, 0 from that share on, same landing
    g = cams['Camera_GameStart03']
    nb, rep = PC.move(b, 'Camera_GameStart03', offset=(-10.0, 8.0, 0.0), fade=0.5)
    assert len(nb) == len(b) and rep['fade'] == 0.5
    p2 = PC.read(nb)['Camera_GameStart03'].path
    n = len(p2)
    assert abs(p2[0][0] - g.path[0][0] + 10) < 1e-3 and abs(p2[0][1] - g.path[0][1] - 8) < 1e-3
    assert all(max(abs(p2[i][j] - g.path[i][j]) for j in range(3)) < 1e-4 for i in range(n // 2 + 1, n))
    q = n // 4                                               # half way through the fade: smoothstep 0.5
    assert abs((p2[q][0] - g.path[q][0]) + 10 * PC.fade_weight(q, n, 0.5)) < 1e-3 and 0.4 < PC.fade_weight(q, n, 0.5) < 0.6

@test
def mesh_gi_uv_flat():
    # lab-fenway-stands 0.2.0 (offline): a new shape on a template samples its Enlighten GI UV set (ST 5) per vertex
    # from the template, so one long face spans a wide GI range (the 0.1.0 sawtooth/red streaks on end walls, 🔬
    # mechanism); gi_uv='flat' writes ONE constant GI UV (a high up-facing template face), the other sets unchanged.
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4 import stadiumvis as SV
    b = open(lab('lab/stadium/fence/vis05.phyre'), 'rb').read()
    V = SV.Visual(b)
    m = V.find_mesh('UpperDeckStructure')
    seg = V.segments(m)[0]
    assert [(x['semantic'], x['set']) for x in seg['blocks'] if x['semantic'] == 'ST'] == [('ST', 1), ('ST', 2), ('ST', 5)]
    R, t = V.matrix(V.instances_of(m)[0])
    s0 = V.read(seg)[0]
    c = (s0[('Vertex', 0)].min(0) + s0[('Vertex', 0)].max(0)) / 2 @ R.T + t
    P = np.array([[x, y, z] for x in (0, 20) for y in (0, 3) for z in (0, 6)], float) + c - [10, 1.5, 3]
    T = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6],
                  [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    got = {}
    for mode in ('sample', 'flat'):
        out, rep = SV.replace_mesh(b, 'UpperDeckStructure', SV.Geometry(P, T), grow_bounds=True, max_edge=0,
                                   bake='vertex', gi_uv=mode)
        W = SV.Visual(out)
        s2, _ = W.read(W.segments(W.find_mesh('UpperDeckStructure'))[0])
        got[mode] = ({k: s2[('ST', k)][:, :2] for k in (1, 2, 5)}, rep)
    (a, ra), (f, rf) = got['sample'], got['flat']
    assert np.ptp(a[5], 0).max() > 0.1 and np.ptp(f[5], 0).max() == 0.0          # streaks vs one texel
    assert np.allclose(a[1], f[1]) and np.allclose(a[2], f[2])                   # material + lightmap sets kept
    k = rf['flat_triangle']
    O, oi = s0[('Vertex', 0)], V.read(seg)[1].reshape(-1, 3)
    assert np.allclose(f[5][0], s0[('ST', 5)][oi[k]][:, :2].mean(0), atol=1e-3)
    n = np.cross(O[oi[k, 1]] - O[oi[k, 0]], O[oi[k, 2]] - O[oi[k, 0]])
    assert n[2] > 0.7 * np.linalg.norm(n)                                       # an up-facing template face
    try:
        SV.replace_mesh(b, 'UpperDeckStructure', SV.Geometry(P, T), grow_bounds=True, gi_uv='even')
        raise AssertionError('bad gi_uv accepted')
    except ValueError:
        pass

@test
def crowd_grow_capacity():
    # Check 4: the Seat list and light-cull cubes grow (new slots parked), originals unchanged, edit fills them.
    from smb4 import stadiumvis  # noqa: F401  (numpy path)
    from smb4 import crowd as CR
    import numpy as np
    b = open(_fenway_lab('Stadium05Extras.agx'), 'rb').read()
    nb, rep = CR.grow(b, seats=10000, cubes=500)
    C0, C1 = CR.Crowd(b), CR.Crowd(nb)
    assert rep['seats'] == (14467, 24467) and rep['cubes'] == (417, 917)
    assert (C1.pos[:14467] == C0.pos).all() and (C1.vol[:14467] == C0.vol).all() and C1.parked[14467:].all()
    g = np.array([[x, y, 10.0, 1.0, 1.0] for x in np.arange(60, 200, 0.7) for y in np.arange(120, 175, 0.9)])
    nb2, r2 = CR.edit(nb, add=g[:10000])
    assert r2['after'] == 24467 and len(nb2) == len(nb)

@test
def modmgr_new_rebuild_ops_validate():
    # mesh_add / camera ops and crowd "capacity" are checked by load_mod (bad values refused).
    import json, tempfile, shutil
    from smb4 import modmgr as M
    tmp = tempfile.mkdtemp()
    try:
        def check(ops):
            json.dump(dict(id='t', name='t', version='1', ops=ops), open(os.path.join(tmp, 'mod.json'), 'w'))
            try:
                M.load_mod(tmp); return None
            except M.ModError as e:
                return str(e)
        dae = 'assets/scenes/baseball/Stadium05/export/Stadium05.DAE'
        assert check([dict(op='mesh_add', archive='Stadium05', asset=dae, template='WallHigh_02', mesh='X_1')]) is None
        assert 'albedo' in check([dict(op='mesh_add', archive='Stadium05', asset=dae, template='A', mesh='B',
                                       albedo='x.png')])
        assert 'name' in check([dict(op='mesh_add', archive='Stadium05', asset=dae, template='A', mesh='a b')])
        assert check([dict(op='camera', stadium='Stadium05', camera='Camera_Pan01', offset=[0, 0, 1])]) is None
        assert 'exactly one' in check([dict(op='camera', stadium='Stadium05', camera='Camera_Pan01')])
        assert check([dict(op='camera', stadium='Stadium05', camera='Camera_Pan01', offset=[1, 0, 0], fade=0.5)]) is None
        assert 'fade' in check([dict(op='camera', stadium='Stadium05', camera='Camera_Pan01', offset=[1, 0, 0], fade=0)])
        mesh = dict(op='mesh', archive='Stadium05', asset=dae, mesh='X', obj='x.obj')
        open(os.path.join(tmp, 'x.obj'), 'w').write('v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
        assert check([dict(mesh, gi_uv='flat')]) is None
        assert 'gi_uv' in check([dict(mesh, gi_uv='even')])
        assert 'capacity' in check([dict(op='crowd', stadium='Stadium05', remove='all', capacity=0)])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sticker_texture_add_and_level_albedo():
    # Stickers (lab-sticker-test): texture_add = a copy of a park texture cluster under a new path with our pixels;
    # mesh_add albedo swaps a decal's '_ALBA' slot when it has no '_ALB' one; and a level whose 2nd material buffer
    # lies BEFORE the 1st (Stadium05B, WallHigh_02) no longer paints the template's own concrete (stale list index).
    import json, tempfile, shutil, mtarchive, phyretex
    from PIL import Image
    from smb4 import clustergraph as G, logoagx, modmgr as M
    from smb4.parkexport import Materials
    need_game()
    tpl = 'assets/maps/stadiums/Transparent/Transparent_HomeBase02_ALBA.png'
    blob = mtarchive.inflate_archive('Stadium05')
    (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm == tpl]
    t = phyretex.parse(blob[o:o + n])
    new = 'assets/maps/stadiums/_Mods/Test_Sticker_ALBA.png'
    x = logoagx.texture_cluster(blob[o:o + n], new, phyretex.from_image(t, Image.new('RGBA', (1024, 1024), (255, 0, 255, 128))))
    p = phyretex.parse(x)
    assert [nm for _, _, nm in mtarchive.clusters(x)] == [new]
    assert (p['format'], p['width'], p['height'], p['mips']) == ('BC7_SRGB', 1024, 1024, 11)
    px = phyretex.to_image(p).convert('RGBA').getpixel((500, 500))
    assert all(abs(u - v) <= 3 for u, v in zip(px, (255, 0, 255, 128))), px          # BC7 is lossy

    def albedos(b, mesh):
        m = Materials(b)
        return [m.albedos(i) for i, a, _ in m.instances() if a and a.endswith('#' + mesh + '-mesh')]
    for lv, template, alb in (('B', 'WallHigh_02', 'assets/maps/stadiums/_Mods/T_ALB.png'), ('A', 'HomeBaseDecal', new)):
        lb = mtarchive.inflate_archive('Stadium05' + lv)
        P = f'assets/LevelEditor/baseball/Levels/Stadium05{lv}.plv'
        (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(lb) if nm == P]
        nb, rep = G.add_level_instance(lb[o:o + n], template, 'T_Sticker', albedo=alb)
        assert albedos(nb, template) == albedos(lb[o:o + n], template)          # template's own paint unchanged
        (got,) = albedos(nb, 'T_Sticker')
        assert got == [alb] * len(got) and len(rep['albedo_slots']) == len(got)
    tmp = tempfile.mkdtemp()
    try:
        def check(op):
            json.dump(dict(id='t', name='t', version='1', ops=[op]), open(os.path.join(tmp, 'mod.json'), 'w'))
            try:
                M.load_mod(tmp); return None
            except M.ModError as e:
                return str(e)
        open(os.path.join(tmp, 'a.png'), 'wb').write(b'')
        op = dict(op='texture_add', archive='Stadium05', asset=new, template=tpl, png='a.png')
        assert check(op) is None
        assert "'asset'" in check(dict(op, asset='x.png')) and "'asset'" in check(dict(op, asset='assets/a b.png'))
        assert 'not in mod' in check(dict(op, png='b.png')) and "missing 'png'" in check({k: v for k, v in op.items() if k != 'png'})
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sticker_light_from_surface():
    # Stickers 0.2.0 (lab-sticker-test): "light_from" = a new mesh lit like the surface under it. FieldGrass's lightmap
    # UVs (ST 2) are planar (u = 0.007966 x + 0.1512, v = 0.00799 y + 0.1523 in Stadium05), so a quad sampled from it
    # reads exactly the grass's texels (HomeBaseDecal shares lightmap 0 but its 4 vertices hold home plate's spot);
    # the new instances take FieldGrass's lightmap / Enlighten ids (DAE + level) and its GI maps; "plain" swaps the
    # template's NRM/RGH/AO detail maps for stubs (WallHigh_02's panel normals drew lines across sticker C).
    import mtarchive
    from smb4 import clustergraph as G, clusterwrite as W, clusterinsert as I, stadiumvis as SV
    import numpy as np
    need_game()
    blob = mtarchive.inflate_archive('Stadium05')
    DAE = 'assets/scenes/baseball/Stadium05/export/Stadium05.DAE'
    (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm == DAE]
    dae = bytes(blob[o:o + n])
    b, rep = G.add_mesh(dae, 'HomeBaseDecal', 'T_Sticker', light_from='FieldGrass')
    assert rep['light'] == (0, 0)                                    # lightmap 0, Enlighten system 0 (decal: 38)
    c = (42.43, 42.43, 0.09)
    geo = SV.Geometry(np.array([[c[0] - 4, c[1] - 4, .09], [c[0] + 4, c[1] - 4, .09], [c[0] + 4, c[1] + 4, .09],
                                [c[0] - 4, c[1] + 4, .09]]), np.array([[0, 1, 2], [0, 2, 3]]))
    b2, r2 = SV.replace_mesh(b, 'T_Sticker', geo, grow_bounds=True, max_edge=1, light_from='FieldGrass')
    V = SV.Visual(b2)
    m = V.find_mesh('T_Sticker'); inst = V.instances_of(m)[0]
    st, _ = V.read(V.segments(m)[0])
    R, t = V.matrix(inst)
    P = st[('Vertex', 0)] @ R.T + t
    want = np.c_[0.007966 * P[:, 0] + 0.151159, 0.00799 * P[:, 1] + 0.152286]
    assert np.abs(st[('ST', 2)][:, :2] - want).max() < 1e-3, np.abs(st[('ST', 2)][:, :2] - want).max()
    assert np.allclose(st[('ST', 2)][:, 2], -0.4724, atol=1e-3)     # the decal's own 3rd component is kept
    assert (V.lightmap_id(inst), r2['light_from']['lightmap_id']) == (0, 0)
    V0 = SV.Visual(dae)
    for nm in ('FieldGrass', 'HomeBaseDecal'):                       # the sources stay as they were
        a, z = V0.read(V0.segments(V0.find_mesh(nm))[0]), V.read(V.segments(V.find_mesh(nm))[0])
        assert all(np.array_equal(a[0][k], z[0][k]) for k in a[0]) and np.array_equal(a[1], z[1])
    lb = mtarchive.inflate_archive('Stadium05C')
    P_ = 'assets/LevelEditor/baseball/Levels/Stadium05C.plv'
    (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(lb) if nm == P_]
    nb, rep = G.add_level_instance(lb[o:o + n], 'HomeBaseDecal', 'T_Sticker', light_from='FieldGrass', plain=True)
    assert rep['light'] == (0, 0)
    assert sorted(rep['swapped']) == sorted([('Transparent_HomeBase01_NRM.png', 'Identity_NRM.png'),
                                             ('Stadium05.egx#E3Sys038_GIMap001', 'Stadium05.egx#E3Sys000_GIMap001'),
                                             ('Stadium05.egx#E3Sys038_GIMap000', 'Stadium05.egx#E3Sys000_GIMap000')])
    d = W.decode(nb)
    ids = G._id_strings(d, G._cls(d, 'PAssetReferenceImport'))
    mi = G._cls(d, 'PMeshInstance'); sz = I.object_size(d, mi)
    k, _ = G._level_instance(d, ids, 'T_Sticker')
    assert struct.unpack_from('<ii', d.lists[mi].objects, k * sz + 37) == (0, 0)
    _, rep = G.add_level_instance(lb[o:o + n], 'WallHigh_02', 'T_Panel', albedo='metaltech/media/maps/stubs/White_ALB.png',
                                  plain=True)
    assert {a for a, _ in rep['swapped']} == {'Custom_FieldWall01_NRM.png', 'Custom_FieldWall01_RGH.png',
                                              'Custom_FieldWall01_AO.png', 'Concrete_Solid02_NRM.png',
                                              'Concrete_Solid02_RGH.png'} and rep['light'] is None
    import json, tempfile, shutil
    from smb4 import modmgr as M
    tmp = tempfile.mkdtemp()
    try:
        def check(op):
            json.dump(dict(id='t', name='t', version='1', ops=[op]), open(os.path.join(tmp, 'mod.json'), 'w'))
            try:
                M.load_mod(tmp); return None
            except M.ModError as e:
                return str(e)
        add = dict(op='mesh_add', archive='Stadium05C', asset=P_, template='HomeBaseDecal', mesh='T', light_from='FieldGrass', plain=True)
        assert check(add) is None and check(dict(add, archive='Stadium05', asset=DAE, plain=False)) is None
        assert "'plain'" in check(dict(add, archive='Stadium05', asset=DAE)) and "'light_from'" in check(dict(add, light_from='a b'))
        open(os.path.join(tmp, 'q.obj'), 'w').write('v 0 0 0\n')
        mop = dict(op='mesh', archive='Stadium05', asset=DAE, mesh='T', obj='q.obj', light_from='FieldGrass')
        assert check(mop) is None and "'light_from'" in check(dict(mop, light_from=3))
        assert "'light_from'" in check(dict(mop, op='mesh_bounds', archive='Stadium05C', asset=P_))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sticker_matte_and_opaque_shader():
    # Stickers 0.3.0 (ST3): the decal shader PBR_Lightmapped_AL_SM has no gloss number (tweakables AlphaThreshold +440,
    # EmissiveBoost +444, MaterialColour +448, tonemap +464..492), only a RoughnessMap slot (the Neutral_RGH stub), so
    # matte = mesh_add "maps" {"_RGH.png": a white texture}. "shader" swaps the new material's effect (PMaterial AND
    # its parameter buffer point at it) to another PBR_Lightmapped effect of the same layout, e.g. _AT (alpha-tested,
    # opaque, writes depth), so the grass shells (blended, no depth write) draw over a sticker below them.
    import mtarchive
    from smb4 import clustergraph as G, clusterwrite as W, clusterinsert as I
    need_game()
    lb = mtarchive.inflate_archive('Stadium05B')
    P_ = 'assets/LevelEditor/baseball/Levels/Stadium05B.plv'
    (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(lb) if nm == P_]
    RGH, AT = 'assets/maps/stadiums/_Mods/T_Matte_RGH.png', 'assets/shaders2/PBR_Lightmapped_AT.fx'
    nb, rep = G.add_level_instance(lb[o:o + n], 'HomeBaseDecal', 'T_S', light_from='FieldGrass', plain=True,
                                   maps={'_RGH.png': RGH}, shader=AT)
    assert ('Neutral_RGH.png', 'T_Matte_RGH.png') in rep['swapped']
    assert ('PBR_Lightmapped_AL_SM.fx', 'PBR_Lightmapped_AT.fx') in rep['swapped']
    d = W.decode(nb)
    ids = G._id_strings(d, G._cls(d, 'PAssetReferenceImport'))
    mi, pm, ps = (G._cls(d, c) for c in ('PMeshInstance', 'PMaterial', 'PMaterialSet'))
    src = lambda c, x: G._namespace_member_index(d, c, x)

    def material(name):
        k, _ = G._level_instance(d, ids, name)
        ms = [f['target'] for f in d.fixups['pointer'][mi] if f['object'] == k and f['user'] is None
              and f['source'] == src('PMeshInstance', 'm_materialSet')][0]
        mat = [f['target'] for f in d.fixups['pointer'][ps] if f['object'] == ms and f['user'] is None and f['list'] == pm][0]
        fx = [ids[struct.unpack('>H', I.user_data(d, f['user']))[0]][2] for f in d.fixups['pointer'][pm]
              if f['object'] == mat and f['user'] is not None and f['source'] == src('PMaterial', 'm_effectVariant')]
        bl = [f['list'] for f in d.fixups['pointer'][pm] if f['object'] == mat
              and f['source'] == src('PMaterial', 'm_parameterBuffer')][0]
        return fx, [v for _, v in G._texture_slots(d, ids, bl)], bytes(d.lists[bl].objects)
    fx, slots, buf = material('T_S')
    assert fx == [AT] and AT in slots and RGH in slots and len(buf) == 500
    assert struct.unpack_from('<f', buf, 440)[0] == 0.5                     # AlphaThreshold kept
    fx0, slots0, _ = material('HomeBaseDecal')                              # the template's own material untouched
    assert fx0 == ['assets/shaders2/PBR_Lightmapped_AL_SM.fx'] and 'metaltech/media/maps/stubs/Neutral_RGH.png' in slots0
    for bad in (dict(maps={'_ALBA.png': RGH}), dict(shader='assets/shaders2/PBR_Lightmapped_ME.fx')):
        try:
            G.add_level_instance(lb[o:o + n], 'HomeBaseDecal', 'T_X', **bad)
            raise AssertionError(bad)
        except KeyError:
            pass
    import json, tempfile, shutil
    from smb4 import modmgr as M
    tmp = tempfile.mkdtemp()
    try:
        def check(op):
            json.dump(dict(id='t', name='t', version='1', ops=[op]), open(os.path.join(tmp, 'mod.json'), 'w'))
            try:
                M.load_mod(tmp); return None
            except M.ModError as e:
                return str(e)
        add = dict(op='mesh_add', archive='Stadium05B', asset=P_, template='HomeBaseDecal', mesh='T',
                   maps={'_RGH.png': RGH}, shader=AT)
        assert check(add) is None
        assert "'maps'" in check(dict(add, maps={'_ALB.png': RGH})) and "'shader'" in check(dict(add, shader='x.fx'))
        assert "'maps'" in check(dict(add, archive='Stadium05', asset='assets/scenes/baseball/Stadium05/export/Stadium05.DAE'))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sticker_level_tint():
    # Stickers 0.4.0 (ST4): 1B-foul stickers sit in baked shade in day AND evening, and there the decal shader brightens
    # day -> evening while the grass darkens (the game's own chalk does the same), so the fix is per level: mesh_add
    # "tint" writes the new material's MaterialColour (+448, 500-byte PBR_Lightmapped buffer) in that level only.
    import mtarchive
    from smb4 import clustergraph as G, clusterwrite as W
    need_game()
    lb = mtarchive.inflate_archive('Stadium05C')
    P_ = 'assets/LevelEditor/baseball/Levels/Stadium05C.plv'
    (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(lb) if nm == P_]
    nb, rep = G.add_level_instance(lb[o:o + n], 'HomeBaseDecal', 'T_S', light_from='FieldGrass', plain=True,
                                   tint=(0.37, 0.43, 1.0))
    d0, d = W.decode(bytes(lb[o:o + n])), W.decode(nb)
    (nl,) = rep['new_parameter_buffers']
    buf = bytes(d.lists[nl].objects)
    assert len(buf) == 500 and np_close(struct.unpack_from('<4f', buf, 448), (0.37, 0.43, 1.0, 1.0))
    old = {bytes(l.objects) for l in d0.lists if l.class_name == 'PParameterBuffer'}
    assert all(bytes(l.objects) in old for i, l in enumerate(d.lists) if l.class_name == 'PParameterBuffer'
               and i != nl)                                     # every other material (the template's too) unchanged
    for bad in ((1, 1), (-1, 1, 1), (5, 1, 1)):
        try:
            G.add_level_instance(lb[o:o + n], 'HomeBaseDecal', 'T_X', tint=bad)
            raise AssertionError(bad)
        except KeyError:
            pass
    import json, tempfile, shutil
    from smb4 import modmgr as M
    tmp = tempfile.mkdtemp()
    try:
        def check(op):
            json.dump(dict(id='t', name='t', version='1', ops=[op]), open(os.path.join(tmp, 'mod.json'), 'w'))
            try:
                M.load_mod(tmp); return None
            except M.ModError as e:
                return str(e)
        add = dict(op='mesh_add', archive='Stadium05C', asset=P_, template='HomeBaseDecal', mesh='T', tint=[0.4, 0.4, 0.4])
        assert check(add) is None
        assert "'tint'" in check(dict(add, tint=[1, 1])) and "'tint'" in check(dict(add, tint=[1, True, 1]))
        assert "'tint'" in check(dict(add, archive='Stadium05', asset='assets/scenes/baseball/Stadium05/export/Stadium05.DAE'))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test
def sticker_peril_point_turf():
    # lab-sticker-peril 0.1.0: Peril Point (Stadium21, artificial turf) has Motor Yard's field set-up, so the sticker
    # recipe carries over: FieldGrass = 4 flat shells z 0.015..0.06 (higher only on the mound), planar lightmap UVs
    # (ST 2), lightmap 136 / Enlighten 299 (HomeBaseDecal 113); turf vs dirt = alpha of FieldDirt's AlbedoMult on the
    # planar field UVs u = (x + 30) / 150 (row = v): the P1 (behind home) and P2/P3 (shallow CF) spots are turf.
    import mtarchive, phyretex
    from smb4 import clustergraph as G, stadiumvis as SV
    import numpy as np
    need_game()
    blob = mtarchive.inflate_archive('Stadium21', index=stock_index('Stadium21'))
    get = lambda s: [bytes(blob[o:o + n]) for o, n, nm in mtarchive.clusters(blob) if nm.endswith(s)][0]
    dae = get('Stadium21/export/Stadium21.DAE')
    assert G.add_mesh(dae, 'HomeBaseDecal', 'T_S', light_from='FieldGrass')[1]['light'] == (136, 299)
    assert G.add_mesh(dae, 'HomeBaseDecal', 'T_S', light_from='HomeBaseDecal')[1]['light'] == (136, 113)
    V = SV.Visual(dae)
    m = V.find_mesh('FieldGrass'); R, t = V.matrix(V.instances_of(m)[0]); st, _ = V.read(V.segments(m)[0])
    P = st[('Vertex', 0)] @ R.T + t
    flat = P[:, 2] < 0.07
    assert sorted(set(np.round(P[flat, 2], 3))) == [0.015, 0.03, 0.045, 0.06]
    assert np.hypot(P[~flat, 0] - 13, P[~flat, 1] - 13).max() < 3.5            # the rest is the mound (13, 13)
    X = np.c_[P[:, :2], np.ones(len(P))]
    for c in range(2):
        co = np.linalg.lstsq(X, st[('ST', 2)][:, c], rcond=None)[0]
        assert np.abs(X @ co - st[('ST', 2)][:, c]).max() < 1e-3
    a = np.asarray(phyretex.to_image(phyretex.parse(get('_Wilmington/FieldDirt/AlbedoMult_ALBA.png'))).getchannel('A'))
    dirt = lambda x, y: a[int((y + 30) / 150 * a.shape[0]), int((x + 30) / 150 * a.shape[1])] / 255
    assert dirt(2, 2) > 0.9 and dirt(13, 13) > 0.9                         # home plate circle, mound
    assert max(dirt(x, y) for x, y in ((-8.84, -8.84), (43.84, 43.84), (51.62, 36.06))) < 0.1


def np_close(a, b, tol=1e-6):
    return len(a) == len(b) and all(abs(x - y) < tol for x, y in zip(a, b))


@test
def cut_skinned_prefab_car():
    # Empty-park package (2026-12-04): Motor Yard's cars are skinned prefabs (SkinnableVertex + SkinIndices type 19);
    # mesh_cut of the whole mesh leaves one degenerate triangle and keeps every vertex block.
    import mtarchive
    from smb4 import stadiumvis as SV
    need_game()
    b = bytes(mtarchive.inflate_archive('Stadium05'))
    c = [b[o:o + n] for o, n, nm in mtarchive.clusters(b) if nm.endswith('prefabs/Stadium05_Car001.DAE')][0]
    out, rep = SV.cut_mesh(c, 'XREF_Custom_Car001', {'z': [-10000, 10000]})
    assert rep['segments'] == [(0, 2488, 2488)]
    V = SV.Visual(out)
    seg = V.segments(0)[0]
    st, idx = V.read(seg)
    assert len(idx) == 3 and len(set(idx.tolist())) == 1 and ('SkinIndices', 255) in st

@test
def fenway_field_layout_and_budgets():
    # Fenway field (phase 1 step 2): grass/dirt areas from layout.json, mesh star-shaped around home, collision within
    # Motor Yard's P_FieldGrass (1,020 v / 1,552 t) and P_FieldDirt (1,136 v / 1,720 t) budgets.
    import importlib.util, json
    from smb4 import stadiumvis  # noqa: F401  (adds numpy's site dir)
    import numpy as np
    _need_gen('make_lab_fenway_field.py')
    spec = importlib.util.spec_from_file_location('ff', os.path.join(ROOT, 'mods', 'packages', 'make_lab_fenway_field.py'))
    ff = importlib.util.module_from_spec(spec); spec.loader.exec_module(ff)
    lay = json.load(open(ff.LAYOUT))
    pts = {'infield grass': (9.0, 18.0, True, False), 'mound': (13.0, 13.0, True, True),
           'home circle': (1.0, 2.0, True, True), 'outfield': (60.0, 60.0, True, False),
           'CF track': (81.0, 81.0, True, True), 'beyond wall': (100.0, 100.0, False, False),
           'LF foul grass': (-4.0, 40.0, True, False), 'LF foul track': (-11.5, 40.0, True, True),
           'behind home grass': (-8.0, -8.0, True, False), 'Pesky corner': (91.0, -3.0, False, False)}
    X = np.array([p[0] for p in pts.values()]); Y = np.array([p[1] for p in pts.values()])
    inside, dirt, _ = ff.classify(lay, X, Y)
    for (name, (x, y, i, dd)), a, b in zip(pts.items(), inside, dirt):
        assert (bool(a), bool(b)) == (i, dd), (name, bool(a), bool(b))
    rf, lf = ff.fence_m(lay, 0.0) / ff.FT, ff.fence_m(lay, 90.0) / ff.FT
    assert abs(rf - 302) < 0.5 and abs(lf - 310) < 0.5
    V, T = ff.polar_mesh(lay)
    e1, e2 = V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]
    area = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    assert (area > 0).all() and len(V) < 65535
    (PG, TG), (PD, TD) = ff.physics(lay)
    assert len(PG) <= 1020 and len(TG) <= 1552 and len(PD) <= 1136 and len(TD) <= 1720


@test
def fenway_walls_ring_heights_budgets():
    # Fenway walls (phase 1 step 3): one ring on the field outline; Monster 37 ft runs into foul ground, CF 17 ft,
    # low foul walls; collision pieces fit Motor Yard's padded-wall shapes; triangles face out of the solid.
    import importlib.util, json, sys as _s
    from smb4 import stadiumvis  # noqa: F401
    import numpy as np
    _s.path.insert(0, os.path.join(ROOT, 'mods', 'packages'))
    _need_gen('make_lab_fenway_walls.py')
    spec = importlib.util.spec_from_file_location('fw', os.path.join(ROOT, 'mods', 'packages', 'make_lab_fenway_walls.py'))
    fw = importlib.util.module_from_spec(spec); spec.loader.exec_module(fw)
    lay = json.load(open(fw.F.LAYOUT))
    pts, roles = fw.ring(lay)
    hs = fw.edge_heights(lay, pts, roles)
    top = np.array([max(h) if isinstance(h, tuple) else h for h in hs]) / fw.FT
    nf = sum(r[0] == 'fair' for r in roles)
    assert abs(top[0] - 37) > 1 and abs(top[nf - 2] - 37) < 0.01 and abs(top[nf - 1] - 37) < 0.01   # LF end + LF ext
    assert abs(top[-1] - 3) < 0.01 and {3.0, 4.5, 5.0, 17.0, 37.0} <= set(np.round(top, 2))
    slopes = [h for h in hs if isinstance(h, tuple)]
    assert slopes and 18 < max(max(h) for h in slopes) / fw.FT < 20                     # LF corner wall ~19 ft
    V, T = fw.strip(pts, hs, closed=True)
    V = np.array(V); T = np.array(T)
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    c = V[T].mean(1)
    front = (np.abs(n[:, 2]) < 1e-9) & (np.hypot(c[:, 0], c[:, 1]) < 40)    # near home: backstop/foul fronts or backs
    assert (n[:, 2] >= -1e-9).all() and front.any()      # no face points down (no bottom faces, tops face up)
    cp, cr = fw.ring(lay, step=1.0)
    assert len(cp) <= 400

@test
def fenway_dugouts_pits_spots():
    # Fenway phase 2 (lab-fenway-dugouts 0.1.0, 2026-12-05): pits on the stands_front 4.5 ft dugout runs (3B 65-105 ft,
    # 1B 65-130 ft), ground opened under them, walls 0.5.0 leave those ring edges open; spots.json maps every Motor Yard
    # bench/bullpen role (71 spots) into the pits/pens with Motor Yard's bench-seat offset (seat top = spot + 0.30 m).
    import importlib.util, json, math, sys as _s
    from smb4 import stadiumvis  # noqa: F401
    import numpy as np
    _s.path.insert(0, os.path.join(ROOT, 'mods', 'packages'))
    _need_gen('make_lab_fenway_dugouts.py')
    spec = importlib.util.spec_from_file_location('fd', os.path.join(ROOT, 'mods', 'packages', 'make_lab_fenway_dugouts.py'))
    fd = importlib.util.module_from_spec(spec); spec.loader.exec_module(fd)
    mod = json.load(open(lab_pkg('mods/packages/lab-fenway-dugouts/mod.json')))
    spots = json.load(open(lab_pkg('mods/packages/lab-fenway-dugouts/spots.json')))['spots']
    lay = json.load(open(fd.F.LAYOUT))
    meshes, frames, pens, seat_top, gt, holes = fd.build(lay)
    adds = {(o['archive'], o['mesh']) for o in mod['ops'] if o['op'] == 'mesh_add'}
    assert adds == {(a, m) for m in fd.MESH.values() for a in ('Stadium05', 'Stadium05A', 'Stadium05B', 'Stadium05C')}
    assert any(o['op'] == 'mesh' and o['mesh'] == 'GardenFloor' for o in mod['ops'])
    assert all(len(m.V) < 65535 for m in meshes.values()) and 3 * len(gt) < 65535
    assert fd.bake(meshes, frames)[2] <= (fd.LM_SIZE // fd.LM_BLOCK) ** 2
    assert {s: fr['run'] for s, fr in frames.items()} == {'3B': (65, 105), '1B': (65, 130)}
    for side, fr in frames.items():                       # pit footprint inside its 4.5 ft stands_front run
        rows = {r[0]: r[1] for r in lay['stands_front'][side]}
        for s_ft, tt in ((fr['run'][0], 0.0), (fr['run'][1], fr['L'])):
            p = fd.world(fr, tt, 0.0)
            want = np.array([-rows[s_ft] * fd.FT, s_ft * fd.FT]) if side == '3B' else np.array([s_ft * fd.FT, -rows[s_ft] * fd.FT])
            assert np.linalg.norm(p - want) < 0.01, (side, s_ft)
        for m in meshes.values():
            V = np.array([v for (a, b, c), tag in zip(m.T, m.tag) if tag == ('pit', side) for v in (m.V[a], m.V[b], m.V[c])])
            if len(V):
                d = V[:, :2] - fr['F0']
                t, w = d @ fr['a'], d @ fr['n']
                assert t.min() > -1e-6 and t.max() < fr['L'] + 1e-6 and w.min() > -1e-6
                assert w.max() < fd.DEPTH + fd.BACK_T + 1e-6 and V[:, 2].max() <= fd.ROOF_TOP + 1e-9
    for tr in gt:                                         # no ground over a pit
        c = np.mean(tr, 0)
        for h in holes:
            assert not all((h[(k + 1) % 4][0] - h[k][0]) * (c[1] - h[k][1]) - (h[(k + 1) % 4][1] - h[k][1]) * (c[0] - h[k][0]) > 0
                           for k in range(4))
    got = {}
    for s in spots:
        got.setdefault(s['role'], set()).add(s['index'])
        assert abs(math.hypot(*s['facing']) - 1) < 1e-3
    assert {r: len(i) for r, i in got.items()} == fd.MY_ROLES and all(i == set(range(len(i))) for i in got.values())
    for s in spots:
        r = s['role']
        if r.startswith('dugout_') and not r.endswith('_step'):
            fr = frames[r.split('_')[1].upper()]
            d = np.array(s['pos'][:2]) - fr['F0']
            t, w = d @ fr['a'], d @ fr['n']
            assert 0.3 < t < fr['L'] - 0.3, s
            if r.endswith('_seat'):
                assert abs(w - fd.SEAT_W) < 1e-3 and abs(seat_top - s['pos'][2] - 0.30) < 0.01
            else:
                assert fd.FRONT_T < w < fd.PLATFORM_W and s['pos'][2] + 1.95 < fd.ROOF_TOP - fd.ROOF_T
        elif r.startswith('pen_'):
            assert fd.in_pen(lay, pens[r[:5]], s['pos'][:2], 0.3) and -0.01 < s['pos'][2] < 0.1, s
    fw = importlib.util.module_from_spec(importlib.util.spec_from_file_location(
        'fw2', os.path.join(ROOT, 'mods', 'packages', 'make_lab_fenway_walls.py')))
    fw.__spec__.loader.exec_module(fw)
    pts, roles = fw.ring(lay)
    hs = fw.edge_heights(lay, pts, roles)
    sk = fw.dugout_edges(hs, roles)
    assert len(sk) == 8 + 13                              # 3B 65-105 ft, 1B 65-130 ft in 5 ft rows
    assert len(fw.strip(pts, hs, closed=True)[1]) - len(fw.strip(pts, hs, closed=True, skip=sk)[1]) == 6 * len(sk) + 8   # + the 3/4.5 ft step faces

@test
def fenway_stands_build_budgets():
    # Fenway phase 3 (lab-fenway-stands 0.1.0, 2026-12-05): grandstand/bleachers/Monster Seats rows are exact
    # (mitred, clamped) offsets of their fronts, clear of the field, the dugout pits (seats only on the 1.372 m roof
    # slab) and the pens; meshes < 65,535 vertices; collision refills fit the hidden Motor Yard shapes; fans fit
    # Motor Yard's 14,467 slots; the batter's-eye tarp is the day-only (Stadium05A) LightingAObjects prefab.
    import importlib.util, json, sys as _s
    from smb4 import stadiumvis  # noqa: F401
    import numpy as np
    _s.path.insert(0, os.path.join(ROOT, 'mods', 'packages'))
    _need_gen('make_lab_fenway_stands.py')
    spec = importlib.util.spec_from_file_location('fst', os.path.join(ROOT, 'mods', 'packages', 'make_lab_fenway_stands.py'))
    fs = importlib.util.module_from_spec(spec); spec.loader.exec_module(fs)
    D, W = fs.D, fs.W
    pkg = lab_pkg('mods/packages/lab-fenway-stands')
    mod = json.load(open(os.path.join(pkg, 'mod.json')))
    rep = json.load(open(os.path.join(pkg, 'geo', 'report.json')))
    seats = json.load(open(os.path.join(pkg, 'crowd', 'seats.json')))['seats']
    lay = json.load(open(fs.F.LAYOUT))
    B = fs.build(lay)
    for grp in ('seats', 'concrete', 'trim', 'lamp'):
        assert all(v < 65535 for v, t in rep[grp]['meshes'].values()), grp
    for name, (_, v, vmax, t, tmax) in rep['collision'].items():
        assert v <= vmax and t <= tmax and fs.PHYS[_][0] == name and fs.PHYS[_][1] == (vmax, tmax), name
    assert len(seats) == len(B['seats']) == rep['crowd']['total'] <= fs.CROWD_SLOTS
    tarp = [(o['op'], o['archive']) for o in mod['ops'] if o.get('mesh') == fs.TARP_MESH or 'CitySkirt01_A' in o.get('asset', '')]
    assert sorted(tarp) == [('mesh', 'Stadium05A'), ('texture', 'Stadium05A')]
    for k in ('grandstand', 'BleachersCF', 'BleachersRF', 'monster'):
        st = B['info'][k]
        assert fs.crossing(st['smp'], st['rows'] * fs.TREAD + 2) < 0.4, k       # rows never fold over
    gs = B['info']['grandstand']['smp']
    assert all(x['n'][0] < -0.99 for x in gs if -19 < x['p'][0] < -1 and 5 < x['p'][1] < 30)   # 3B rows square to the line
    ring = np.array(W.ring(lay)[0])
    a, b = ring, np.roll(ring, -1, 0)
    pens = [D.pen_frame(lay, g0, g1) for _, g0, g1 in D.pens(lay)]
    for mat in ('red', 'green', 'concrete', 'roof'):
        V = np.array(B['meshes'][mat].V)[::2]
        x, y = V[:, :1], V[:, 1:2]
        cross = ((a[None, :, 1] > y) != (b[None, :, 1] > y)) & (
            x < (b[None, :, 0] - a[None, :, 0]) * (y - a[None, :, 1]) / (b[None, :, 1] - a[None, :, 1] + 1e-30) + a[None, :, 0])
        assert not (cross.sum(1) % 2).any(), mat                                 # nothing on the field side of the walls
        for fr in D.dugouts(lay).values():
            d = V[:, :2] - fr['F0']
            t, w = d @ fr['a'], d @ fr['n']
            inpit = (t > D.SIDE_T + 0.02) & (t < fr['L'] - D.SIDE_T - 0.02) & (w > 0) & (w < D.DEPTH)
            assert not (inpit & (V[:, 2] < D.ROOF_TOP - 0.03)).any(), mat         # over a pit: only on its roof
            # (0.3.0: a pit-end bisector puts one tread corner 2 cm under the roof edge at the pit's end)
        assert not any(D.in_pen(lay, f, p, 0.05) for f in pens for p in V[::5, :2]), mat
    # 0.2.0 (2026-12-05, offline): one GI texel per mesh (gi_uv flat, not on the lamps); a one-sided soffit faces down
    # just under the roof slab top over the whole roof run; every camera that ran in / under the stands moves (dolly
    # toward home; fly-ins fade the move out) and its whole own-clip path is then clear; crowd unchanged.
    assert mod['version'] == fs.VERSION == '0.3.1'
    meshops = [o for o in mod['ops'] if o['op'] == 'mesh' and o['archive'] == 'Stadium05']
    assert all((o.get('gi_uv') == 'flat') == (o['mesh'] != 'Fenway_Lamps') for o in meshops)
    rf = B['info']['roof']
    R = B['meshes']['roof']
    Vr, Tr = np.array(R.V), np.array(R.T)
    n = np.cross(Vr[Tr[:, 1]] - Vr[Tr[:, 0]], Vr[Tr[:, 2]] - Vr[Tr[:, 0]])
    zc, down = Vr[Tr].mean(1)[:, 2], n[:, 2] < -0.99 * np.linalg.norm(n, axis=1)
    area = lambda z: np.linalg.norm(n[down & (np.abs(zc - z) < 1e-6)], axis=1).sum() / 2
    assert area(rf['z0']) > 4000 and abs(area(rf['z1'] - fs.SOFFIT_GAP) / area(rf['z0']) - 1) < 0.01   # = slab bottom
    assert rep['crowd']['total'] == 10070                 # 0.3.0: 10,381 -> 10,070 (no seats folded onto bisectors)
    moves = rep['camera_moves']
    assert set(moves) == set(rep['cameras_buried']) and not any(m.get('unsolved') for m in moves.values())
    assert all(m['clear_after'] for m in moves.values())
    cam = {o['camera']: o for o in mod['ops'] if o['op'] == 'camera'}
    assert set(cam) == set(moves) and all(cam[k]['offset'] == moves[k]['offset'] for k in cam)
    assert all(('fade' in o) == k.startswith('Camera_GameStart') for k, o in cam.items())

@test
def fenway_stands_albedo_classes_no_folds():
    # lab-fenway-stands 0.3.0 (2026-12-05, offline): the in-game red/white sawtooth 'end walls', flat red
    # 'partitions', teal fascia sawtooth and the smeared CF bleacher end were GEOMETRY, not albedo or GI. Built-archive
    # check (0.2.0 compose): every Fenway mesh's level material samples a uniform fill at every vertex (seats exactly
    # 118,22,30; concrete = the template's own Concrete_Solid02_ALB, grey 102-199 in all mips; roof 70,112,104),
    # Color stream all 1.0. The cause: rows near a concave bend of a stand front were HELD at the bisector crossing
    # (at() clamp) while their z kept rising, so seats and steps folded into vertical walls on the bisector, several
    # coplanar same-facing layers z-fighting (up to ~9 m tall). 0.3.0: past the crossing a row point runs ALONG the
    # bisector (corners()), so the rows meet in a mitre. Per-face albedo classes: red/green only on seat meshes,
    # concrete (template grey) on steps/caps/partitions, teal only on the roof slab.
    import importlib.util, json, sys as _s
    from smb4 import stadiumvis  # noqa: F401
    import numpy as np
    _s.path.insert(0, os.path.join(ROOT, 'mods', 'packages'))
    _need_gen('make_lab_fenway_stands.py')
    spec = importlib.util.spec_from_file_location('fst3', os.path.join(ROOT, 'mods', 'packages', 'make_lab_fenway_stands.py'))
    fs = importlib.util.module_from_spec(spec); spec.loader.exec_module(fs)
    pkg = lab_pkg('mods/packages/lab-fenway-stands')
    mod = json.load(open(os.path.join(pkg, 'mod.json')))
    fill = {o['asset']: o['edit'][0]['fill'] for o in mod['ops'] if o['op'] == 'texture' and o['archive'] == 'Stadium05'}
    def cls(rgb):
        if rgb is None:
            return 'concrete'                              # template UpperDeckStructure's own Concrete_Solid02_ALB
        r, g, b = rgb[:3]
        if r > 2 * g and r > 2 * b: return 'red'
        if min(r, g, b) > 180: return 'white'
        if max(r, g, b) < 30: return 'dark'
        if b > 0.8 * g and g > 1.3 * r: return 'teal'
        if g > r and g > b: return 'green'
        return '?'
    got = {}
    for o in mod['ops']:
        if o['op'] == 'mesh_add' and o['archive'] in ('Stadium05A', 'Stadium05B', 'Stadium05C') and o['mesh'] != 'Fenway_Lamps':
            got.setdefault(o['mesh'], set()).add(cls(fill.get(o['albedo'])) if 'albedo' in o else 'concrete')
    want = {'Fenway_SeatsRed': 'red', 'Fenway_SeatsGreen': 'green', 'Fenway_StandConcrete': 'concrete',
            'Fenway_Roof': 'teal', 'Fenway_Metal': 'green', 'Fenway_Dark': 'dark', 'Fenway_White': 'white'}
    assert got and all(v == {want[k.rsplit('_', 1)[0] if k[-1].isdigit() else k]} for k, v in got.items()), got
    assert fs.MAT['concrete'][1] is None and fs.TEMPLATES['concrete'][0] == 'UpperDeckStructure'
    lay = json.load(open(fs.F.LAYOUT))
    B = fs.build(lay)
    mesh_of = {'red': 'red', 'green': 'green'}
    # seat-class faces never stand up out of the rows; no seat face z-fights a cap; (almost) no coplanar layers
    assert all(v == 0.0 for v in fs.surface_excess(B).values()), fs.surface_excess(B)
    assert fs.seats_on_caps(B) == 0
    cp = fs.coplanar_overlaps(B)
    seat_vs_other = sum(n for (a, b), n in cp.items() if (a in mesh_of) != (b in mesh_of))
    assert seat_vs_other <= 10 and sum(cp.values()) <= 400, cp
    corner = [x for k in fs.STAND_KEYS for x in B['info'][k]['smp'] if x.get('corner') is not None]
    assert len(corner) > 80 and all(abs(np.linalg.norm(fs.at(x, 20.0) - x['corner'][0]) - 20.0 * np.linalg.norm(x['corner'][1])) < 1e-6
                                    for x in corner if x['corner'][2] < 20.0)
    # one baked light per polygon (a quad's two triangles / a cap fan share it)
    m = fs.Mesh(); m.quad([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], (0, 0, 1)); m.poly([(0, 0, 1), (2, 0, 1), (2, 1, 2), (0, 1, 2)], (0, -1, 1))
    L = fs.group_mean(m, {'A': np.array([0.2, 1.0, 0.1, 0.5])})
    assert m.G == [0, 0, 1, 1] and L['A'][0] == L['A'][1] and L['A'][2] == L['A'][3] and m.K[2].endswith(':cap')
    # the 0.2.0 rule (rows held at the crossing) fails the same checks: the test sees the in-game fault
    fs.corners = lambda *a: None
    B0 = fs.build(lay)
    ex0 = fs.surface_excess(B0)
    assert ex0['grandstand'] > 5 and ex0['BleachersCF'] > 5
    cp0 = fs.coplanar_overlaps(B0)
    assert sum(n for (a, b), n in cp0.items() if (a in mesh_of) != (b in mesh_of)) > 3000

@test
def mesh_place_restore_and_move():
    # P4 (2026-12-06): mesh_place puts back a mesh cut by an earlier mod (original vertex + index data, byte for
    # byte) and moves/turns its instance (park + level matrices); a mesh_add copy gets its template's full shape.
    from smb4 import stadiumvis as SV, clustergraph as G
    import numpy as np
    b = open(_fenway_lab('Stadium05.DAE'), 'rb').read()
    lb = open(_fenway_lab('Stadium05A.plv'), 'rb').read()
    cut, _ = SV.cut_mesh(b, 'Buildings_05', {'z': [-10000, 10000]})
    V0 = SV.Visual(b)
    m0 = V0.find_mesh('Buildings_05')
    P0, T0 = V0.world(m0)
    piv = SV.instance_pivot(V0, V0.instances_of(m0)[0])
    out, rep = SV.place_mesh(cut, 'Buildings_05', move=[-300, 100, -10], turn=90, restore_from=b)
    V = SV.Visual(out)
    m = V.find_mesh('Buildings_05')
    (s0, i0), (s1, i1) = V0.read(V0.segments(m0)[0]), V.read(V.segments(m)[0])
    assert (i0 == i1).all() and all((s0[k] == s1[k]).all() for k in s0) and rep['restored'][0][2] == len(T0)
    P1, T1 = V.world(m)
    c = np.array(piv + [0.0])
    a = np.radians(90)
    Rz = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    want = (P0 - c) @ Rz.T + c + np.array([-300, 100, -10])
    assert np.abs(P1 - want).max() < 1e-2 and (T1 == T0).all()
    # a level moves its own instance the same way (same pivot from its own copy of the box)
    nl, lrep = SV.place_level_mesh(lb, 'Buildings_05', move=[-300, 100, -10], turn=90)
    (k, bo, R, t, _), = SV.level_instances(nl, 'Buildings_05')
    R0, t0 = V.matrix(V.instances_of(m)[0])
    assert np.abs(R - R0).max() < 1e-5 and np.abs(t - t0).max() < 1e-3 and len(nl) == len(lb)
    # mesh_add copy of the cut mesh -> full shape of the original template, placed elsewhere
    nb, _ = G.add_mesh(cut, 'Buildings_05', 'T_City05b')
    out2, rep2 = SV.place_mesh(nb, 'T_City05b', move=[0, 400, -10], restore_from=b, source='Buildings_05')
    V2 = SV.Visual(out2)
    P2, T2 = V2.world(V2.find_mesh('T_City05b'))
    assert len(T2) == len(T0) and np.abs(P2 - (P0 + [0, 400, -10])).max() < 1e-2
    assert len(V2.world(V2.find_mesh('Buildings_05'))[1]) == 1      # the template stays cut

@test
def park_reference_export():
    """tools/stadiumexport.py: Lafayette Corner exports whole (every level instance, textures, collision, sheet)."""
    import tempfile
    from smb4 import parkexport as PE
    try:
        import mtarchive
        if not mtarchive.chunk_files('Stadium13A'):
            raise Skip('no game install')
    except ImportError:
        raise Skip('no game install')
    with tempfile.TemporaryDirectory() as d:
        rep = PE.export_park(13, d, max_tex=64)
        assert rep['instances'] == 249 and not rep['skipped'] and rep['vertices'] == 832743, rep
        assert rep['visual_files'] == ['visual.obj']
        assert rep['send_back'] == {'edit': 231, 'move': 0, 'reference': 18}, rep['send_back']
        assert rep['textures'] == 69 and rep['collision_shapes'] == 87
        assert all(os.path.getsize(os.path.join(d, f)) > 0 for f in ('visual.obj', 'visual.mtl', 'collision.obj'))
        assert '| Centre field | 391 |' in open(os.path.join(d, 'dimensions.md'), encoding='utf-8').read()

@test
def polo_layout():
    # Polo Grounds round 1 (2026-12-10): real lines 279/258, CF 483; own trigger behind the wall, low edge 0.3 m
    # (panels up to 4.5 m behind the bathtub wall); poles centred in the wall at the line ends.
    import json, math
    lay = json.load(open(lab_pkg('lab/parks/polo/layout.json')))
    f = dict((a, d) for a, d in lay['fence_ft'])
    assert f[0] == 279.0 and f[90] == 258.0 and abs(f[45] - 483) < 1, (f[0], f[45], f[90])
    assert [w['height_ft'] for w in lay['wall_segments']] == [13, 6, 20, 6, 13]
    # review 2026-12-10: steps must sit on whole degrees, or the 0.5 deg visible ring and the 1 deg collision ring
    # step in different places (a 1.2 m slice of the 20 ft runway wall was only 6 ft high in the collision)
    assert all(float(w[k]).is_integer() for w in lay['wall_segments'] for k in ('from', 'to')), lay['wall_segments']
    rd = lambda n: [tuple(map(float, l.split()[1:4])) for l in open(lab_pkg('mods/packages/lab-polo-walls/geo/' + n))
                    if l.startswith('v ')]
    hr = rd('homerun.obj')                       # v x z -y: game (x, -file z) on the ground plane
    assert len(hr) <= 28 and min(v[1] for v in hr) == 0.3
    for x, z, my in hr[::2]:
        g = math.degrees(math.atan2(-my, x))     # game angle, 0 = RF line
        assert math.hypot(x, my) / 0.3048 > f[round(90 - g)] - 0.5, (g, math.hypot(x, my) / 0.3048)
    for n, line in (('rfpole.obj', 258.0), ('lfpole.obj', 279.0)):
        v = rd(n)
        cx, cy = sum(p[0] for p in v) / 8, sum(-p[2] for p in v) / 8
        assert abs(math.hypot(cx, cy) / 0.3048 - line - 0.98) < 0.1, (n, math.hypot(cx, cy) / 0.3048)
    mods = [json.load(open(lab_pkg(f'mods/packages/{k}/mod.json'))) for k in ('lab-polo-field', 'lab-polo-walls')]
    assert [m['id'] for m in mods] == ['lab-polo-field', 'lab-polo-walls']

@test
def texturetool_park_list_and_upright():
    # Task 4 (2026-12-11): a park's texture list with friendly names, served from a per-build cache; originals upright.
    import tempfile
    import smb4assets, mtarchive, phyretex
    from smb4 import texturetool as T
    need_game()
    assert len(T.PARKS) == 24 and T.PARKS[5] == 'Stadium05'
    assert T.park_names()['Stadium05'] == 'Motor Yard'
    assert T.friendly_name('assets/maps/stadiums/_Detroit/Detroit_FieldWall01_ALB.png') == ('Outfield wall', 'Walls')
    with tempfile.TemporaryDirectory() as cd:
        refs = T.park_textures('Stadium05', cache_dir=cd)
        wall = [r for r in refs if r['label'] == 'Outfield wall']
        assert wall and wall[0]['asset'].endswith('Detroit_FieldWall01_ALB.png'), [r['label'] for r in refs]
        wall = wall[0]
        assert wall['width'] == wall['height'] == 2048 and wall['editable'] and wall['group'] == 'Walls'
        assert not any('_NRM' in r['asset'] for r in refs)
        short = [r for r in refs if r['asset'].endswith('Detroit_FieldWallShort01_ALB.png')]
        assert short and short[0]['label'] == 'Foul-side wall', short
        assert not any('/tools/' in r['asset'] or r['asset'].split('/')[-1].startswith('PT_') for r in refs)
        labels = [r['label'] for r in refs]
        assert len(labels) == len(set(labels)), labels
        orig = smb4assets.scan
        smb4assets.scan = lambda *a, **k: (_ for _ in ()).throw(AssertionError('scan called: not cached'))
        try:
            adv = T.park_textures('Stadium05', cache_dir=cd, advanced=True)
        finally:
            smb4assets.scan = orig
        assert any('_NRM' in r['asset'] for r in adv) and len(adv) > len(refs)
        assert any('/tools/' in r['asset'] for r in adv)
        rows = [r for r in smb4assets.scan(only='^Stadium05$', say=lambda *a: None) if r['kind'] == 'texture']
        assert len(adv) == len(rows)
        assert sum(not r['editable'] for r in adv) == sum(not r['op'] for r in rows)
        img = T.load_original(wall)
        blob = mtarchive.inflate_archive(wall['container'], smb4paths.ASSETS)
        (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm == wall['asset']]
        raw = phyretex.to_image(phyretex.parse(blob[o:o + n])).convert('RGBA')
        from PIL import Image, ImageChops
        assert img.size == (2048, 2048)
        assert ImageChops.difference(img, raw.transpose(Image.FLIP_TOP_BOTTOM)).getbbox() is None
        assert ImageChops.difference(T.to_stored(img, wall), raw).getbbox() is None
        th = dict((r['asset'], im) for r, im in T.thumbnails([wall] + refs[:2], 48))
        assert len(th) == 3 and th[wall['asset']].size == (48, 48)
        assert ImageChops.difference(th[wall['asset']], img.resize((48, 48), Image.LANCZOS)).getbbox() is None

@test
def texturetool_changes_to_steps():
    # Task 5 (2026-12-11): only changed pixels become overlay+mask steps (stored orientation); no game needed.
    import tempfile
    from smb4 import texturetool as T, edits     # edits adds the user site (numpy, PIL) under -I
    import numpy as np
    from PIL import Image
    g = np.zeros((256, 256, 4), np.uint8)
    g[..., 0] = np.arange(256)[None, :]
    g[..., 1] = np.arange(256)[:, None]
    g[..., 2] = 90
    g[..., 3] = 255
    orig = Image.fromarray(g, 'RGBA')
    with tempfile.TemporaryDirectory() as d:
        assert T.changes_to_steps(orig, orig.copy(), d, 'a') is None
        noisy = np.clip(g.astype(int) + np.random.RandomState(1).randint(-1, 2, g.shape), 0, 255).astype(np.uint8)
        noisy[..., 3] = 255
        assert T.changes_to_steps(orig, Image.fromarray(noisy, 'RGBA'), d, 'b') is None
        e = g.copy()
        e[10:30, 10:50] = (255, 0, 0, 255)
        edited = Image.fromarray(e, 'RGBA')
        steps = T.changes_to_steps(orig, edited, d, 'c')
        assert steps == [{'overlay': 'tex/c_overlay.png', 'mask': 'tex/c_mask.png'}], steps
        out = T.to_upright(edits.apply_texture(T.to_stored(orig), steps, d))
        o = np.asarray(out, int)
        assert np.abs(o[10:30, 10:50] - e[10:30, 10:50]).max() <= 1
        m = np.ones((256, 256), bool)
        m[8:32, 8:52] = False
        assert (o[m] == g[m].astype(int)).all()
        ov = np.asarray(Image.open(os.path.join(d, 'tex/c_overlay.png')).convert('RGBA').transpose(Image.FLIP_TOP_BOTTOM))
        assert (ov[..., 3][m] == 0).all() and ov[20, 20, 3] == 255
        assert Image.open(os.path.join(d, 'tex/c_mask.png')).mode == 'L'
        ga = g.copy()
        ga[100:140, 100:140, 3] = 0
        oa = Image.fromarray(ga, 'RGBA')
        def box(arr, ys, xs, v):
            c = arr.copy(); c[ys, xs] = v; return Image.fromarray(c, 'RGBA')
        assert not T.alpha_changed(oa, box(ga, slice(10, 30), slice(10, 50), (255, 0, 0, 255)))
        assert T.alpha_changed(oa, box(ga, slice(110, 130), slice(110, 130), (255, 0, 0, 255)))
        assert T.alpha_changed(oa, box(ga, slice(10, 30), slice(10, 50), (255, 0, 0, 100)))
        assert not T.alpha_changed(oa, oa.copy())
        rel = T.full_replace(edited, d, 'c')
        assert os.path.isfile(os.path.join(d, rel))
        back = Image.open(os.path.join(d, rel)).convert('RGBA').transpose(Image.FLIP_TOP_BOTTOM)
        assert np.array_equal(np.asarray(back), e)
        Image.new('RGB', (100, 50), (1, 2, 3)).save(os.path.join(d, 'rgb.png'))
        im, notes = T.read_work_png(os.path.join(d, 'rgb.png'), (256, 256))
        assert im.mode == 'RGBA' and im.size == (256, 256) and any('resized' in n for n in notes), notes
        assert 'converted from a picture without transparency' in notes, notes
        Image.new('P', (256, 256), 3).save(os.path.join(d, 'pal.png'))
        im, notes = T.read_work_png(os.path.join(d, 'pal.png'), (256, 256))
        assert im.mode == 'RGBA' and im.size == (256, 256) and notes == ['converted from a palette picture'], notes
        Image.new('RGBA', (256, 256), (1, 2, 3, 255)).save(os.path.join(d, 'ok.png'))
        assert T.read_work_png(os.path.join(d, 'ok.png'), (256, 256))[1] == []
        Image.fromarray(np.full((256, 256), 40000, np.uint16)).save(os.path.join(d, 'sx.png'))
        im, notes = T.read_work_png(os.path.join(d, 'sx.png'), (256, 256))
        assert im.mode == 'RGBA' and im.size == (256, 256) and notes == ['converted from a 16-bit picture'], notes
        # final review (2026-12-11): an editor that saves without transparency (MS Paint 24-bit) keeps the alpha of
        # the picture the tool wrote out, so holes stay holes and a colour edit stays an edit step
        rgb = ga[..., :3].copy()
        rgb[10:30, 10:50] = (255, 0, 0)
        Image.fromarray(rgb, 'RGB').save(os.path.join(d, 'paint.png'))
        im, notes = T.read_work_png(os.path.join(d, 'paint.png'), (256, 256), keep_alpha_from=oa)
        assert np.array_equal(np.asarray(im)[..., 3], ga[..., 3]), 'alpha of the written picture not kept'
        assert not T.alpha_changed(oa, im)
        assert T.changes_to_steps(oa, im, d, 'k') is not None
        assert T.read_work_png(os.path.join(d, 'paint.png'), (256, 256))[0].getpixel((120, 120))[3] == 255
        w = T.FileWatcher(os.path.join(d, 'paint.png'), (256, 256), keep_alpha_from=oa)
        assert w.poll() == 'changed' and np.array_equal(np.asarray(w.image)[..., 3], ga[..., 3])
        Image.fromarray(np.dstack([rgb, np.full((256, 256), 200, np.uint8)]), 'RGBA').save(os.path.join(d, 'pa.png'))
        im, _ = T.read_work_png(os.path.join(d, 'pa.png'), (256, 256), keep_alpha_from=oa)
        assert (np.asarray(im)[..., 3] == 200).all(), 'a saved alpha must win'

@test
def texturetool_mowing_pattern():
    # M1 (2026-12-16): the grass mask shows as a grey 'Mowing pattern'; an edit changes only B (R noise, G wear,
    # A grass stay the game's); transparent edit pixels keep the old B. No game needed.
    from smb4 import texturetool as T, edits     # noqa: F401  (edits adds the user site under -I)
    import smb4assets
    import numpy as np
    from PIL import Image
    a = 'assets/maps/stadiums/_Detroit/Detroit_GrassBlend_MSK4.png'
    assert T.friendly_name(a) == ('Mowing pattern', 'Field') and T.is_mow({'asset': a})
    assert not T.is_mow({'asset': 'assets/maps/stadiums/_Detroit/Grass/Grass_Patchy02_ALB.png'})
    assert 'DXT5'.startswith(smb4assets.ENCODABLE)
    rs = np.random.RandomState(2)
    raw = rs.randint(0, 256, (64, 64, 4)).astype(np.uint8)
    raw[..., 3] |= 1
    raw[:, :8, 3] = 0                            # no grass here: shown faintly brown, B never written
    v = np.asarray(T.mow_view(Image.fromarray(raw, 'RGBA')))
    g = raw[..., 3] > 0
    assert (v[g][:, 0] == raw[g][:, 2]).all() and (v[g][:, 2] == raw[g][:, 2]).all() and (v[g][:, 3] == raw[g][:, 3]).all()
    assert (v[~g] == T._MOW_GROUND).all()
    e = np.zeros((64, 64, 4), np.uint8)
    e[:32] = (100, 100, 100, 255)                # painted half; the other half transparent (colour blanked)
    m = np.asarray(T.mow_merge(Image.fromarray(raw, 'RGBA'), Image.fromarray(e, 'RGBA')))
    assert (m[..., [0, 1, 3]] == raw[..., [0, 1, 3]]).all()
    assert (m[:32, 8:, 2] == 100).all() and (m[32:, :, 2] == raw[32:, :, 2]).all()
    assert (m[:, :8, 2] == raw[:, :8, 2]).all()
    assert not T.differs(Image.fromarray(raw, 'RGBA'), T.mow_merge(Image.fromarray(raw, 'RGBA'), T.mow_view(Image.fromarray(raw, 'RGBA'))))

@test
def texturetool_box_maps_pattern():
    # Task 6 (2026-12-11): draw-a-box placement, Motor Yard wall panel map, labelled test pattern; no game needed.
    import json, tempfile
    from smb4 import texturetool as T, edits     # edits adds the user site (numpy, PIL) under -I
    import numpy as np
    from PIL import Image
    with tempfile.TemporaryDirectory() as d:
        pic = os.path.join(d, 'red.png')
        Image.new('RGBA', (100, 50), (255, 0, 0, 255)).save(pic)
        base = Image.new('RGBA', (256, 256), (255, 255, 255, 255))
        def red(im):
            a = np.asarray(im)
            return (a[..., 0] == 255) & (a[..., 1] == 0)
        r = red(T.place_picture(base, pic, (0, 0, 200, 200), 'fit'))
        assert set(np.nonzero(r.any(axis=1))[0]) == set(range(50, 150)), np.nonzero(r.any(axis=1))[0][[0, -1]]
        assert r[50:150, :200].all() and not r[:, 200:].any()      # 100x50 scaled up to 200x100, centred
        assert red(T.place_picture(base, pic, (0, 0, 200, 200), 'fill'))[:200, :200].all()
        assert not red(T.place_picture(base, pic, (0, 0, 200, 200), 'fill'))[200:, :].any()
        assert red(T.place_picture(base, pic, (0, 0, 200, 200), 'stretch'))[:200, :200].all()
        assert T.place_picture(base, pic, (0, 0, 200, 200)).size == (256, 256)
        assert np.asarray(base)[..., 1].min() == 255                 # base untouched
        Image.new('RGBA', (50, 50), (0, 0, 255, 0)).save(pic)      # transparent picture shows the base
        assert not (np.asarray(T.place_picture(base, pic, (0, 0, 200, 200), 'stretch'))[..., 0] < 255).any()
    ref = {'asset': 'x/y/Detroit_FieldWall01_ALB.png', 'container': 'x'}
    m = T.panel_map(ref)
    assert m and m['texture'] == 'Detroit_FieldWall01_ALB.png' and '05' in m['parks']
    # snap maps from the parks' own wall UVs (tools/texmapgen.py, 2026-12-12): every park 01-23 has one
    maps = [json.load(open(os.path.join(T.MAPS, f), encoding='utf-8')) for f in os.listdir(T.MAPS) if f.endswith('.json')]
    assert {p for mm in maps for p in mm['parks']} == {'%02d' % n for n in range(1, 24)}
    for mm in maps:
        W, H = mm['size']
        labels = [p['label'] for p in mm['panels']]
        assert labels and len(set(labels)) == len(labels), mm['texture']
        boxes = [p['box'] for p in mm['panels']]
        for x, y, w, h in boxes:
            assert x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= W and y + h <= H, (mm['texture'], x, y, w, h)
        for i, a in enumerate(boxes):                       # no two panels overlap by more than 20% of the smaller
            for b in boxes[i + 1:]:
                ov = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
                assert ov <= 0.2 * min(a[2] * a[3], b[2] * b[3]) + 1, (mm['texture'], a, b)
    # Motor Yard: the two big ads of row 4 (Pyramid Investments, Bro Boom) are each one panel, half the width
    big = [p['box'] for p in m['panels'] if abs(p['box'][2] - m['size'][0] // 2) <= 2 and p['box'][3] > m['size'][1] // 6]
    assert len(big) == 2, big
    assert T.panel_map({'asset': 'a/Nothing_Here_ALB.png', 'container': 'x'}) is None
    pat = T.test_pattern((2048, 2048))
    assert pat.size == (2048, 2048)
    a = np.asarray(pat.convert('RGB'))
    for r_ in range(8):
        for c_ in range(8):
            cell = a[r_ * 256:(r_ + 1) * 256, c_ * 256:(c_ + 1) * 256].reshape(-1, 3)
            assert len(np.unique(cell, axis=0)) >= 2, (r_, c_)

@test
def texturetool_pack_save_apply_restore():
    # Task 7 (2026-12-11): a pack of edit steps from the player's install: save, zip, add, apply, restore, overlaps.
    import json, shutil, tempfile
    from smb4 import texturetool as T, edits, logotool, modcheck
    from smb4.modmgr import Manager, parse_index, load_mod
    import numpy as np
    from PIL import Image
    need_game()
    A = smb4paths.ASSETS
    tmp = tempfile.mkdtemp(prefix='smb4mm_texpack_')
    try:
        fake = os.path.join(tmp, 'assets'); os.makedirs(fake)
        idx = 'Stadium05.mt.index'
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()):
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))
        snap = lambda: {os.path.relpath(os.path.join(r, f), fake): open(os.path.join(r, f), 'rb').read()
                        for r, _, fs in os.walk(fake) for f in fs}
        before = snap()
        cd = os.path.join(tmp, 'cache')
        refs = T.park_textures('Stadium05', assets=fake, cache_dir=cd)
        wall = [r for r in refs if r['label'] == 'Outfield wall'][0]
        assert T.pack_id('M\u00f6tor Y\u00e4rd! \U0001f389', {'motor-yard'}) == 'motor-yard-2'
        assert T.pack_id('Motor Yard', {'motor-yard', 'motor-yard-2'}) == 'motor-yard-3'
        assert T.pack_id('!!!', set()) == 'texture-pack' and len(T.pack_id('a' * 90, set())) <= 40
        orig = T.load_original(wall, fake)
        pmap = T.panel_map(wall)
        sx, sy = orig.width / pmap['size'][0], orig.height / pmap['size'][1]
        px = lambda b: (round(b[0] * sx), round(b[1] * sy), round(b[2] * sx), round(b[3] * sy))
        painted, other = px(pmap['panels'][0]['box']), px(pmap['panels'][-1]['box'])
        red = os.path.join(tmp, 'red.png'); Image.new('RGBA', (64, 64), (255, 0, 0, 255)).save(red)
        edited = T.place_picture(orig, red, painted, 'stretch')
        work = os.path.join(tmp, 'wall.png'); edited.save(work)
        pack = {'name': 'Mine', 'author': 'me', 'version': '1.0.0', 'kind': 'stadium', 'park': 'Stadium05',
                'items': [{'ref': wall, 'edited': work, 'replace': False, 'zones': None},
                          {'ref': refs[0], 'edited': None, 'replace': False}]}
        out = os.path.join(tmp, 'mine')
        mod = T.save_pack(pack, out, assets=fake)
        m = load_mod(out)
        assert [(o['op'], o['archive'], o['asset']) for o in m['ops']] == [('texture', 'Stadium05', wall['asset'])]
        assert 'edit' in m['ops'][0] and 'png' not in m['ops'][0] and m['id'] == 'mine' and mod['format'] == 1
        assert not modcheck.check(out).errors, modcheck.check(out).errors
        assert os.path.isfile(os.path.join(out, 'preview.png')) and not os.path.exists(os.path.join(out, 'wall.png'))
        assert os.path.isfile(logotool.zip_package(out)) and mod['made_with'] == 'SMB4 Texture Tool'
        zp = os.path.join(tmp, 'packdir', 'Mine.zip'); os.makedirs(os.path.dirname(zp))
        T.save_pack(dict(pack, id='mine'), os.path.join(tmp, 'ed', 'pack'), assets=fake, zip_path=zp)
        assert os.path.isfile(zp) and not os.path.exists(os.path.join(tmp, 'ed', 'pack.zip'))
        assert mod['id'] == 'mine'
        home = os.path.join(tmp, 'home')
        assert T.add_to_manager(out, home=home) == 'mine'
        mm = Manager(home=home, assets=fake, check_running=False, on_log=lambda s: None)
        assert 'mine' in mm.state['enabled']
        mm.apply()
        got = T.load_original(wall, fake)
        a, b = np.asarray(got, int), np.asarray(orig, int)
        x, y, w, h = painted
        assert a[y + 4:y + h - 4, x + 4:x + w - 4, 0].mean() > 200 and a[y + 4:y + h - 4, x + 4:x + w - 4, 1].mean() < 60
        x, y, w, h = other
        assert np.abs(a[y:y + h, x:x + w] - b[y:y + h, x:x + w]).max() <= 2
        mm.restore()
        assert snap() == before
        # nothing changed / not editable
        for bad in ({'items': [{'ref': wall, 'edited': None, 'replace': False}]},
                    {'items': []}):
            try:
                T.save_pack(dict(pack, **bad), os.path.join(tmp, 'bad'), assets=fake); raise AssertionError('no raise')
            except ValueError as e:
                assert 'nothing changed' in str(e)
        same = os.path.join(tmp, 'same.png'); orig.save(same)
        try:
            T.save_pack(dict(pack, items=[{'ref': wall, 'edited': same, 'replace': False}]), os.path.join(tmp, 'bad'), assets=fake)
            raise AssertionError('no raise')
        except ValueError as e:
            assert 'nothing changed' in str(e)
        try:
            T.save_pack(dict(pack, items=[{'ref': dict(wall, editable=False), 'edited': work, 'replace': False}]),
                        os.path.join(tmp, 'bad'), assets=fake)
            raise AssertionError('no raise')
        except ValueError as e:
            assert "can't be edited" in str(e)
        # alpha change -> full replace (png), replace flag -> png
        ga = Image.open(same).convert('RGBA'); arr = np.asarray(ga).copy(); arr[100:140, 100:140, 3] = 0
        alpha = os.path.join(tmp, 'alpha.png'); Image.fromarray(arr, 'RGBA').save(alpha)
        out2 = os.path.join(tmp, 'alphapack')
        T.save_pack(dict(pack, name='Alpha', id=None, items=[{'ref': wall, 'edited': alpha, 'replace': False}]), out2, assets=fake)
        o2 = load_mod(out2)['ops'][0]
        assert 'png' in o2 and 'edit' not in o2 and os.path.isfile(os.path.join(out2, o2['png']))
        out3 = os.path.join(tmp, 'replpack')
        T.save_pack(dict(pack, name='Repl', id=None, items=[{'ref': wall, 'edited': work, 'replace': True}]), out3, assets=fake)
        assert 'png' in load_mod(out3)['ops'][0]
        # ids never collide with library mods; a foreign mod is never replaced; own packs are
        lib = os.path.join(home, 'mods', 'brewers'); os.makedirs(lib)
        json.dump({'id': 'brewers', 'name': 'Brewers', 'version': '1', 'ops': []}, open(os.path.join(lib, 'mod.json'), 'w'))
        pk = dict(pack, name='Brewers', id=None, items=[{'ref': wall, 'edited': work, 'replace': False}])
        ob = os.path.join(tmp, 'brewers-pack')
        assert T.save_pack(pk, ob, assets=fake, home=home)['id'] == 'brewers-2' and pk['id'] == 'brewers-2'
        pk2 = dict(pk, id='brewers'); ob2 = os.path.join(tmp, 'b2')
        T.save_pack(pk2, ob2, assets=fake, home=home)
        mj = open(os.path.join(lib, 'mod.json'), 'rb').read()
        try:
            T.add_to_manager(ob2, home=home); raise AssertionError('no raise')
        except ValueError as e:
            assert "'brewers' is already in your mod manager" in str(e)
        assert open(os.path.join(lib, 'mod.json'), 'rb').read() == mj
        T.save_pack(pk, ob, assets=fake, home=home)
        assert pk['id'] == 'brewers-2' and T.add_to_manager(ob, home=home) == 'brewers-2'
        assert T.add_to_manager(ob, home=home) == 'brewers-2'
        try:
            T.save_pack(dict(pack, items=[{'ref': wall, 'edited': work}] * 2), os.path.join(tmp, 'bad'), assets=fake)
            raise AssertionError('no raise')
        except ValueError as e:
            assert 'twice' in str(e)
        # overlaps
        mm.disable('mine')
        assert T.overlaps(out2, home=home) == []
        T.add_to_manager(out, home=home)
        assert T.overlaps(out2, home=home) == [('mine', wall['asset'])], T.overlaps(out2, home=home)
        assert T.overlaps(out, home=home) == []
        assert T.work_dir('mine').replace('\\', '/').endswith('SMB4 Texture Packs/_editing/mine/work')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def texturetool_watcher():
    # Task 8 (2026-12-11): the photo-editor round trip watches the work PNG; no game needed.
    import tempfile
    from smb4 import texturetool as T, edits     # edits adds the user site (numpy, PIL) under -I
    from PIL import Image
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'work.png')
        w = T.FileWatcher(p)
        assert w.poll() == 'missing'
        Image.new('RGBA', (64, 64), (1, 2, 3, 255)).save(p)
        assert w.poll() == 'changed'
        assert w.poll() == 'unchanged'
        Image.new('RGBA', (64, 32), (9, 9, 9, 255)).save(p)
        os.utime(p, (time.time() + 5, time.time() + 5))
        assert w.poll() == 'changed'
        assert w.poll() == 'unchanged'
        good = open(p, 'rb').read()
        with open(p, 'wb') as f:
            f.write(good[:len(good) // 2])
        os.utime(p, (time.time() + 10, time.time() + 10))
        assert w.poll() == 'unreadable'
        assert w.poll() == 'unreadable'          # retried every poll until it reads
        os.remove(p)
        assert w.poll() == 'missing'
        Image.new('RGBA', (64, 64), (200, 2, 3, 255)).save(p)
        assert w.poll() == 'changed'
        assert w.poll() == 'unchanged'
        assert callable(T.open_in_editor)

@test
def gear_orientation_rules():
    # Task 9 (2026-12-11): gear textures hang upside down like parks (offline, from the models' UVs); none is mirrored.
    from smb4 import texturetool as T, edits     # edits adds the user site (PIL) under -I
    from PIL import Image
    bodies = 'characters/baseball/Bodies/maps/'
    gear = [bodies + 'Player_CatchersGear_ChestProtector_Col1_MSK.png', bodies + 'Player_CatchersGear_ShinGuard_Col1_MSK.png',
            bodies + 'Player_ElbowGuard_Col1_MSK.png', bodies + 'Player_AnkleGuard_Col1_MSK.png',
            bodies + 'Player_Male_Arm_BattingGlove_01_MSK.png', bodies + 'Player_Cleats_LowCut_01_Leather_MSK.png',
            bodies + 'Player_Cleats_MidCut_02_Sole_MSK.png', bodies + 'Player_Cleats_HighCut_03_Laces_MSK.png',
            'characters/baseball/Props/maps/Bat_PaintStyle_01_MSK.png', 'assets/characters/baseball/Props/maps/ball/Ball_ALB.png']
    park = {'op': 'texture', 'container': 'Stadium05', 'asset': 'assets/stadium05/maps/x_ALB.png'}
    for ref in [park] + [{'op': 'loose', 'container': '(loose)', 'asset': a} for a in gear]:
        assert T.stored_flipped(ref) is True, ref['asset']
        assert T.stored_mirrored(ref) is False, ref['asset']
    img = Image.new('RGBA', (4, 2), (0, 0, 0, 255))
    img.putpixel((0, 0), (255, 0, 0, 255))                      # top-left red
    out = T.to_stored(img, {'asset': gear[0]})
    assert out.getpixel((0, 1))[:3] == (255, 0, 0) and out.getpixel((0, 0))[:3] == (0, 0, 0)   # bottom-left, not mirrored
    assert T.to_upright(out, {'asset': gear[0]}).tobytes() == img.tobytes()

@test
def gear_uv_orientation():
    # Task 9 (2026-12-11) 🔬: UV gradients of the gear models (needs the game files).
    need_game()
    import zlib
    import mtarchive
    from smb4 import gearuv

    def body(n):
        raw = open(f'{smb4paths.ASSETS}/{gearuv.BODY}{n}.DAE.mt.stream', 'rb').read()
        return gearuv.body_mesh(zlib.decompressobj(-15).decompress(raw))
    for part in ('CatchersGear_ChestProtector', 'ElbowGuard', 'AnkleGuard'):
        for side, chi in (('Right', 1.0), ('Left', 0.0)):
            o = gearuv.orientation(*body(f'Player_Male_Average_{part}_{side}'))
            assert abs(o['chirality'] - chi) < 0.01, (part, side, o)          # Left pieces share the texture, so show it mirrored
            assert o['top_up'] < 0.4, (part, side, o)               # the image hangs upside down
    P, UV, I = body('Player_Male_Average_CatchersGear_ShinGuard')
    assert gearuv.orientation(P, UV, I, select=lambda c: c[0] > 0)['chirality'] < 0.01     # left leg
    assert gearuv.orientation(P, UV, I, select=lambda c: c[0] < 0)['chirality'] > 0.99     # right leg
    blob = mtarchive.inflate_archive('StaticAssetsStadiumShared')
    cl = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob)}
    o, n = cl['assets/characters/baseball/Props/export/Props_Bat.DAE']
    P, UV, I = gearuv.static_mesh(blob[o:o + n])
    lo = [t[1] for p, t in zip(P, UV) if p[0] < 0]
    hi = [t[1] for p, t in zip(P, UV) if p[0] > 0.9]
    assert sum(lo) / len(lo) < sum(hi) / len(hi)                   # v (image row) grows knob -> barrel: knob at the image top
    ob = gearuv.orientation(P, UV, I, up=(1, 0, 0))                # barrel up
    assert ob['top_up'] < 0.1 and ob['chirality'] > 0.99, ob
    o, n = cl['assets/characters/baseball/Props/export/Props_Ball.DAE']
    assert gearuv.orientation(*gearuv.static_mesh(blob[o:o + n]))['chirality'] > 0.99

@test
def charrules_team_picture():
    # Team-only pictures (2026-12-21): a team's uniform gets its own copy of a player-picture rule, the stock rule a NOT;
    # rules with a condition (jersey), without one (chest protector) and with one kept inline (cleats); two teams.
    f = 'lab/structure/Characters.mac.phyre'
    if not os.path.exists(f):
        raise Skip('no lab copy of Characters.mac')
    from smb4 import charrules as R, clusterwrite as W
    from smb4.charmac import CharMac
    b = open(f, 'rb').read()
    m = 'assets/characters/baseball/Bodies/maps/Player_'
    jersey, chest, shoe = (m + n + '_%s.png.mt.stream' for n in ('Male_Average_Jersey_Classic_Style_01_Col3',
                                                                 'CatchersGear_ChestProtector_Col1', 'Cleats_LowCut_01_Leather'))
    moose = dict(JerseyStyle=0, PantPattern=0, SockPattern=3, Stirrups=0)
    away = dict(moose, PantPattern=1)
    d = W.decode(b)
    for stock in (jersey, chest, shoe):
        assert R.team_picture(d, stock % 'MSK', stock % 'T01', moose) == 1
    assert R.team_picture(d, chest % 'MSK', chest % 'T02', away) == 1
    e, opt = W.decode(b), R.options(W.decode(b))                    # one team only: the uniform plus the team's options
    exact = dict(moose, JerseyLabelFont=12, JerseyLabelOutlineStyle=5, FrontNumberLoc=1, HomePark=15, AudioStrikeout=8, AudioCrossingHome=16)
    assert R.team_picture(e, chest % 'MSK', chest % 'T01', exact) == 1
    mac = CharMac(W.write(e)); used = {(mac.options[o]['category'], mac.options[o]['option_id']) for o in mac.leaf.values()}
    assert set(exact.items()) <= used and all(k in opt for k in exact.items())
    for bad in ((chest % 'nope', chest % 'T03', moose), (chest % 'MSK', chest % 'T01', moose),
                (chest % 'MSK', chest % 'T03', dict(moose, PantPattern=99))):
        try:
            R.team_picture(d, *bad)
            assert False, bad
        except ValueError:
            pass
    was = [tuple(r.values()) for r in CharMac(b).rules()]
    now = [tuple(r.values()) for r in CharMac(W.write(d)).rules()]
    text = lambda p, j=1: ('(((JerseyStyle=ClassicStyle01 AND PantPattern=Style0%d) AND SockPattern=Style03) AND Stirrups=None)' % p)
    new = {r[3].rsplit('_', 1)[0][-22:] + r[3][-17:-14]: r[4] for r in now if r not in was}
    rows = {r[3]: r[4] for r in now if r[0].startswith('Texture2D')}
    own = '(JerseyStyle=ClassicStyle01 AND Body=MaleAverage)'
    assert rows[jersey % 'T01'] == f'({own} AND {text(1)})' and rows[jersey % 'MSK'] == f'({own} AND NOT({text(1)}))', new
    assert rows[shoe % 'T01'] == f'(Cleats=LowCut_01 AND {text(1)})', rows[shoe % 'T01']
    assert rows[shoe % 'MSK'] == f'(Cleats=LowCut_01 AND NOT({text(1)}))'
    assert rows[chest % 'T01'] == text(1) and rows[chest % 'T02'] == f'(NOT({text(1)}) AND {text(2)})'
    assert rows[chest % 'MSK'] == f'(NOT({text(1)}) AND NOT({text(2)}))'
    assert len(now) == len(was) + 4 and len(set(was) - set(now)) == 3, 'only the three stock rules changed'

@test
def hockey_mask_fits():
    # the hockey mask stays inside the point and triangle room of every head's own mask, on all 4 detail levels, and no
    # head comes through its sides or back; a colour for one of its own areas stays in that area
    import phyretex
    from smb4 import gear3d, gearshape as GS
    import numpy as np
    from PIL import Image
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    for f, h in zip(GS.files('catcher_mask', 'hockey'), GS.REGULAR):
        fit = GS.fit_to(gear3d._mesh(h + '_CatchersMask', A)[0], h)
        for (n, icount, _, _), (P, N, UV, T) in zip(GS._levels(phyretex.inflate(open(os.path.join(A, f), 'rb').read())),
                                                   [GS.hockey(fit, k) for k in range(4)]):
            assert len(P) <= n and T.size <= icount, (h, len(P), n, len(T), icount // 3)
            assert T.max() < len(P) and np.isfinite(P).all() and (np.abs(np.linalg.norm(N, axis=1) - 1) < .01).all(), h
            assert UV.min() >= 0 and UV.max() <= 1, h
        d = (gear3d._mesh(h, A)[0] - [0, fit[3], fit[4]]) / fit[:3] - GS.CENTRE
        r, psi = np.linalg.norm(d, axis=1), np.arctan2(d[:, 1], d[:, 0])
        a, e = np.arccos(d[:, 2] / r), np.degrees(np.arcsin(np.sin(psi)))
        side = (e > -50) & (a > GS._port(psi)) & (a < GS._back(psi))
        gap = np.linalg.norm(GS._shell(psi, a) - GS.CENTRE, axis=1) - r
        assert gap[side].min() > .006, (h, gap[side].min())
        q = (d + GS.CENTRE) * 1000                                       # and the back plate stays behind the head
        q = q[(np.abs(q[:, 0]) < 90) & (q[:, 1] > 1700) & (q[:, 1] < 1935) & (q[:, 2] < 0)]
        assert (q[:, 2] / 1000 - GS._plate(q[:, 0], q[:, 1])[:, 2]).min() > .007, h
        c = d + GS.CENTRE                                                # and the chin does not hang out below
        c = c[(np.abs(c[:, 0]) < .012) & (c[:, 1] > 1.45) & (c[:, 1] < 1.72)]
        assert c[c[:, 2] > c[:, 2].max() - .03][:, 1].min() > 1.594, h
    read = lambda rel: Image.new('L', (1024, 1024), 128)
    a = np.asarray(GS.colour_picture(GS.PIECES['catcher_mask'], {'plate': '#00FF00'}, read))
    u0, u1, v0, v1 = (int(1024 * x) for x in GS.PLATE)
    assert (a[v0:v1, u0:u1] == [0, 255, 0, 255]).all() and a[:v0 - 9, :, 3].max() == 0 and a[v1 + 9:, :, 3].max() == 0


@test
def moulded_guards_fit():
    # the moulded elbow and leg guards fit the room of the game's own guard on every body and side: outside the limb, inside the
    # jersey sleeve, their stiff plates follow one set of bones each, and every point keeps to its part's area of the picture
    import phyretex
    from smb4 import gearshape as GS, guardshape as G
    import numpy as np
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    for piece in G.STYLES:
        files, areas = GS.files(piece, 'shell'), list(G.AREAS[piece].values())
        assert len(files) == 14
        for f in files:
            old = phyretex.inflate(open(os.path.join(A, f), 'rb').read())
            new = GS.restyle(old, 'shell', f)
            was, now = GS._levels(old), GS._levels(new)
            assert len(new) == len(old) and was == now and len(now) == 3, f
            for n, icount, ioff, at in now:
                get = lambda b, k, t, c: np.frombuffer(b, t, c * n, at[k]).reshape(-1, c).astype(float)
                p, w, uv, tri = get(new, 0, '<f4', 3), get(new, 4, '<f4', 4), get(new, 2, '<f2', 4)[:, :2], np.frombuffer(new, '<u2', icount, ioff).reshape(-1, 3)
                assert np.isfinite(p).all() and tri.max() < n and np.abs(w.sum(1) - 1).max() < 1e-4, f
                assert get(new, 5, 'u1', 4).max() <= get(old, 5, 'u1', 4).max(), f
                q = get(old, 0, '<f4', 3)
                assert (p.min(0) > q.min(0) - .02).all() and (p.max(0) < q.max(0) + .02).all(), (f, p.min(0) - q.min(0), p.max(0) - q.max(0))
                assert np.any([(uv[:, 0] > a - .001) & (uv[:, 0] < b + .001) & (uv[:, 1] > c - .001) & (uv[:, 1] < d + .001) for a, b, c, d in areas], 0).all(), f
    P, _, T = __import__('smb4.gear3d', fromlist=['x'])._mesh('Player_Male_Average_ElbowGuard_Left', A)
    limb = G._Limb(np.float64(P), T, (.86, -.51, 0), (0, 0, -1), 1)
    p = G.build('elbow_guard', 'shell', 'Male_Average', 'Left', A)[0][0]
    f = (p @ limb.axis - limb.s0) / limb.len
    q = p - limb.middle(f)
    a = np.degrees(np.arctan2(q @ limb.side, q @ limb.front))
    r = np.linalg.norm(q, axis=1)
    assert (r - limb.radius(f, a)).min() > -.008                                # only the turned-in edges go below the sleeve
    under = (f > .06) & (f < .33)
    assert (r - limb.radius(f, a, limb.out))[under].max() < .006, (r - limb.radius(f, a, limb.out))[under].max()


@test
def modmgr_gear_style():
    # smb4mm 'gear_style' + 'gear_colour' on a copy: a hockey mask per head and a colour picture for one uniform only, stock
    # files untouched; every head's new file keeps its point counts and names itself; restore = every byte back.
    import json, shutil, tempfile, mtarchive, phyretex
    from smb4.modmgr import Manager, ModError, looks_only, load_mod, parse_index
    from smb4 import charmesh, charrules as R, gearshape as GS
    from smb4.charmac import CharMac
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    tmp = tempfile.mkdtemp(prefix='smb4mm_gear_')
    try:
        fake, home, mod = (os.path.join(tmp, n) for n in ('assets', 'home', 'mod'))
        os.makedirs(mod)
        idx, mask = 'FrontEndShared.mt.index', GS.PIECES['catcher_mask']
        shapes = GS.files('catcher_mask', 'hockey')
        for rel in [idx, 'characters/baseball/Heads/maps/Head_Male_InnerMouth.png.mt.stream', mask['detail']] + shapes + \
                parse_index(open(stock_file(idx), 'rb').read()) + [p for p in mask['parts'].values() if isinstance(p, str)]:
            os.makedirs(os.path.dirname(os.path.join(fake, rel)), exist_ok=True)
            shutil.copyfile(stock_file(rel), os.path.join(fake, rel))
        os.makedirs(os.path.join(fake, 'characters/baseball/Bodies/maps'))
        snap = lambda: {os.path.relpath(os.path.join(d, f), fake).replace(os.sep, '/'): open(os.path.join(d, f), 'rb').read()
                        for d, _, fs in os.walk(fake) for f in fs}
        pristine = snap()
        uni = dict(JerseyStyle=0, PantPattern=0, SockPattern=3, Stirrups=0)
        json.dump({'id': 't-gear', 'name': 't', 'version': '0', 'ops': [
            {'op': 'gear_style', 'piece': 'catcher_mask', 'style': 'hockey', 'uniform': uni},
            {'op': 'gear_colour', 'piece': 'catcher_mask', 'colours': {'cap': '#FF6A00'}, 'uniform': uni},
            {'op': 'team_picture', 'path': mask['detail'], 'png': 'a.png', 'uniform': uni}]},          # another kind of op beside them
            open(os.path.join(mod, 'mod.json'), 'w'))
        t = phyretex.parse(phyretex.inflate(open(os.path.join(A, mask['detail']), 'rb').read()))
        phyretex.to_image(t).save(os.path.join(mod, 'a.png'))
        assert looks_only(load_mod(mod)), 'fine online (user, 2026-12-23)'
        mm = Manager(home=home, assets=fake, check_running=False)
        mm.add(mod); mm.enable('t-gear'); mm.apply()
        now = snap()
        new = sorted(r for r in now if r not in pristine and r.startswith('characters/'))
        assert len(new) == len(shapes) + 2 and all(now[r] == pristine[r] for r in shapes)
        blob = mtarchive.inflate_archive('FrontEndShared', fake)
        o, n = next((o, n) for o, n, nm in mtarchive.clusters(blob) if nm == R.ASSET)
        rule = {r['extra']: r['condition'] for r in CharMac(blob[o:o + n]).rules() if 'atcher' in r['extra']}
        for stock in shapes:
            own = next(r for r in new if r.startswith(stock[:stock.index('_CatchersMask') + 1]))
            a, b = rule['assets/' + stock], rule['assets/' + own]
            assert 'NOT(' in a and 'SockPattern=Style03' in a and 'SockPattern=Style03' in b and 'NOT(' not in b
        # its catcher wears no hair under it; without a hat, and on heads that keep the game's mask, nothing changes
        hair = {r['extra'].split('/')[-1]: r['condition'] for r in CharMac(blob[o:o + n]).rules() if '_Hair_' in r['extra'] and '.DAE' in r['extra']}
        off = hair['Head_Male_02_Hair_13.DAE.mt.stream']
        assert all(t in off for t in ('NOT(', 'HeadGear=DefensiveHeadGear', 'FieldingPosition=C', 'SockPattern=Style03')), off
        for f, c in hair.items():
            assert ('SockPattern' in c) == ('NoHat' not in f and 'Male_C' not in f), (f, c)
        x, y = phyretex.inflate(pristine[stock]), phyretex.inflate(now[own])
        assert len(x) == len(y) and own[:-len('.mt.stream')].encode() in y and b'CatchersMask.DAE' not in y
        assert [len(l['P']) for l in charmesh.parse(x)] == [len(l['P']) for l in charmesh.parse(y)]
        mm.restore()
        assert snap() == pristine
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test
def gear_one_player():
    # gear for one player: worked out for people on both teams, everyone gets exactly one mask shape and one picture per piece:
    # the player's own, else the team's, else the game's. The real Characters.mac, through smb4mm on a copy.
    import json, re, shutil, tempfile, mtarchive
    from smb4.modmgr import Manager, ModError, load_mod, parse_index
    from smb4 import charrules as R, gearshape as GS
    from smb4.charmac import CharMac
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    tmp = tempfile.mkdtemp(prefix='smb4mm_player_')
    try:
        fake, home, mod = (os.path.join(tmp, n) for n in ('assets', 'home', 'mod'))
        os.makedirs(mod)
        idx = 'FrontEndShared.mt.index'
        pics = [p for k in ('catcher_mask', 'elbow_guard') for p in [GS.PIECES[k]['detail'], *GS.PIECES[k]['parts'].values()] if isinstance(p, str)]
        for rel in [idx, 'characters/baseball/Heads/maps/Head_Male_InnerMouth.png.mt.stream'] + pics + \
                GS.files('catcher_mask', 'hockey') + GS.files('elbow_guard', 'shell') + parse_index(open(stock_file(idx), 'rb').read()):
            os.makedirs(os.path.dirname(os.path.join(fake, rel)), exist_ok=True)
            shutil.copyfile(stock_file(rel), os.path.join(fake, rel))
        os.makedirs(os.path.join(fake, 'characters/baseball/Bodies/maps'), exist_ok=True)
        uni = dict(JerseyStyle=0, PantPattern=0, SockPattern=3, Stirrups=0)
        one = dict(uni, Gender=0, HeadShape=25, HairStyle=18, FacialHairStyle=2, Body=5)
        ops = [{'op': 'gear_style', 'piece': 'catcher_mask', 'style': 'hockey', 'uniform': uni},      # the team's first, on purpose
               {'op': 'gear_style', 'piece': 'catcher_mask', 'style': 'hockey', 'uniform': one},
               {'op': 'gear_style', 'piece': 'elbow_guard', 'style': 'shell', 'uniform': uni},
               {'op': 'gear_style', 'piece': 'elbow_guard', 'style': 'shell', 'uniform': one}]
        ops += [{'op': 'gear_colour', 'piece': p, 'colours': {c: v}, 'uniform': u} for p, c in (('catcher_mask', 'cap'), ('elbow_guard', 'base'))
                for u, v in ((uni, '#FF6A00'), (one, '#00FF40'))]
        write = lambda ops: json.dump({'id': 't-player', 'name': 't', 'version': '0', 'ops': ops}, open(os.path.join(mod, 'mod.json'), 'w'))
        write([dict(ops[0], op='team_picture', path='characters/x/Y_ALB.png.mt.stream', png='x.png', uniform=one)])
        try:
            load_mod(mod)
            raise AssertionError('only gear can be for one player')
        except ModError:
            pass
        write(ops)
        mm = Manager(home=home, assets=fake, check_running=False)
        mm.add(mod); mm.enable('t-player'); mm.apply()
        blob = mtarchive.inflate_archive('FrontEndShared', fake)
        o, n = next((o, n) for o, n, nm in mtarchive.clusters(blob) if nm == R.ASSET)
        rules = [r for r in CharMac(blob[o:o + n]).rules() if re.search(r'Head_Male_(26|03)_(Catchers|Hair_13\.DAE)|/Gear_|_ElbowG\w+\.DAE', r['extra'])]

        def holds(cond, who):                                     # 'state:' leaves say what must NOT be so
            s = re.sub(r'(state:)?(\w+)=([^\s()]+)', lambda m: f' {(who.get(m[2]) == m[3]) != bool(m[1])} ', cond).replace('AND', 'and').replace('OR', 'or')
            return eval(s.replace('NOT', 'not '), {})
        team = dict(JerseyStyle='', PantPattern='', SockPattern='Style03', Stirrups='')
        opt = R.options(d := __import__('smb4.clusterwrite', fromlist=['x']).decode(bytes(blob[o:o + n])))
        name = R._strings(d, R._list(d, 'Option'), 5)
        words = lambda u: {c: name[opt[c, v]] for c, v in u.items()}
        base = dict(HeadGear='DefensiveHeadGear', FieldingPosition='C')
        me = dict(base, **words(one))
        mate = dict(me, **words(dict(HairStyle=2)))                       # same face, other hair
        other = dict(mate, **words(dict(HeadShape=2)))                    # another head
        rival = dict(me, **words(dict(SockPattern=0)))                    # the same looks in another uniform
        shows = lambda who, key: [r['extra'].rsplit('/', 1)[-1] for r in rules if key in r['extra'] and holds(r['condition'], who)]
        got = {k: (shows(w, '_Catchers'), shows(w, 'Gear_catcher'), shows(w, 'Gear_elbow'), shows(w, '_Hair_'))
               for k, w in dict(me=me, mate=mate, other=other, rival=rival).items()}
        for k in ('me', 'mate', 'other', 'rival'):
            shape, mask, elbow, hair = got[k]
            assert len(shape) == 1 and (len(mask), len(elbow)) == ((0, 0) if k == 'rival' else (1, 2)), (k, got[k])   # two elbows, one picture
            assert len(set(elbow)) <= 1 and (hair == []) == (k != 'rival'), (k, got[k])
        assert got['rival'][0] == ['Head_Male_26_CatchersMask.DAE.mt.stream'] and got['other'][0][0].startswith('Head_Male_03_Catchers')
        assert got['me'][0] != got['mate'][0] and 'Mask' not in got['me'][0][0] + got['mate'][0][0] + got['other'][0][0]
        assert got['mate'][1:3] == got['other'][1:3] and not set(got['me'][1] + got['me'][2]) & set(got['mate'][1] + got['mate'][2])
        # their elbow guards at bat: one shape each, of the own body; the rival keeps the game's
        bat = dict(PlayerState='Offense_Batting', CurrentBattingHand='Right', ElbowGuard='Yes')
        guard = {k: shows(dict(w, **bat), '_ElbowG') for k, w in dict(me=me, mate=mate, rival=rival, thin=dict(mate, **words(dict(Body=3)))).items()}
        assert all(len(v) == 1 for v in guard.values()) and guard['rival'] == ['Player_Male_Beefy_ElbowGuard_Left.DAE.mt.stream'], guard
        assert all('ElbowGuard' not in guard[k][0] for k in ('me', 'mate', 'thin')) and guard['me'] != guard['mate'], guard
        assert 'Male_Beefy' in guard['me'][0] and 'Male_Beefy' in guard['mate'][0] and 'Male_Skinny' in guard['thin'][0], guard
        assert sum('_ElbowG' in p for p in mm.state['added']) == 14 + 2
        assert sum(re.search('_Catchers', p) is not None and not p.endswith('CatchersMask.DAE.mt.stream') for p in mm.state['added']) == 45
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test
def modmgr_team_picture():
    # smb4mm 'team_picture' on a copy: a blank jersey layer and a chest protector for one uniform -> new files that
    # carry their own name and picture, rules that point at them, stock files untouched; restore = every byte back.
    import json, shutil, tempfile, mtarchive, phyretex
    from smb4.modmgr import Manager, ModError, looks_only, load_mod, parse_index
    from smb4 import charrules as R
    from smb4.charmac import CharMac
    import site; sys.path.append(site.getusersitepackages())
    from PIL import Image
    need_game()
    A = os.path.join(smb4.GAME, 'D3D12', 'assets')
    m = 'characters/baseball/Bodies/maps/Player_%s_MSK.png.mt.stream'
    blank, like, chest = (m % n for n in ('Male_Average_Jersey_Classic_Style_01_Col1',
                                          'Male_Average_Jersey_Classic_Style_01_Col3', 'CatchersGear_ChestProtector_Col1'))
    tmp = tempfile.mkdtemp(prefix='smb4mm_team_')
    try:
        fake, home, mod = (os.path.join(tmp, n) for n in ('assets', 'home', 'mod'))
        os.makedirs(os.path.join(fake, os.path.dirname(blank))); os.makedirs(mod)
        idx = 'FrontEndShared.mt.index'
        names = parse_index(open(stock_file(idx), 'rb').read())
        for rel in [idx] + names + [blank, like, chest]:
            shutil.copyfile(stock_file(rel), os.path.join(fake, rel))
        snap = lambda: {os.path.relpath(os.path.join(d, f), fake).replace(os.sep, '/'): open(os.path.join(d, f), 'rb').read()
                        for d, _, fs in os.walk(fake) for f in fs}
        pristine = snap()
        Image.new('L', (1024, 1024), 255).save(os.path.join(mod, 'patch.png'))
        uni = dict(JerseyStyle=0, PantPattern=0, SockPattern=3, Stirrups=0)
        ops = [{'op': 'team_picture', 'path': blank, 'like': like, 'uniform': uni, 'edit': [{'overlay': 'patch.png'}]},
               {'op': 'team_picture', 'path': chest, 'uniform': uni, 'edit': [{'fill': [255, 255, 255]}]}]
        def put(o):
            json.dump({'id': 't-team', 'name': 't', 'version': '0', 'ops': o}, open(os.path.join(mod, 'mod.json'), 'w'))
        for bad in (dict(ops[1], uniform={'JerseyStyle': 0}), dict(ops[1], path='../x_MSK.png.mt.stream')):
            put([bad])
            try:
                load_mod(mod); assert False, bad
            except ModError:
                pass
        put(ops)
        assert looks_only(load_mod(mod)), 'fine online (user, 2026-12-23)'
        mm = Manager(home=home, assets=fake, check_running=False)
        mm.add(mod); mm.enable('t-team'); mm.apply()
        now = snap()
        new = sorted(r for r in now if r not in pristine and r.startswith('characters/'))
        assert len(new) == 2 and all(now[r] == pristine[r] for r in (blank, like, chest))
        for rel, size in zip(new, (512, 1024)):
            t = phyretex.parse(phyretex.inflate(now[rel]))
            assert (t['name'], t['width']) == ('assets/' + rel[:-len('.mt.stream')], size), t['name']
            assert phyretex.to_image(t).convert('L').getextrema() == (255, 255)
        blob = mtarchive.inflate_archive('FrontEndShared', fake)
        o, n = next((o, n) for o, n, nm in mtarchive.clusters(blob) if nm == R.ASSET)
        files = {r['extra']: r['condition'] for r in CharMac(blob[o:o + n]).rules() if r['list'].startswith('Texture2D')}
        assert all('PantPattern=Style01' in files['assets/' + r] for r in new)
        mm.apply()
        assert snap() == now, 'a second apply changes nothing'
        mm.restore()
        assert snap() == pristine
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sleeve_logo_bake_and_rules():
    # A PNG on a sleeve (in game 2026-12-21): one upright, readable patch per arm on every body, nothing elsewhere; the
    # jersey's free layer 8 gets the see-through picture for one uniform; bad ops are refused.
    import json, tempfile
    from smb4 import sleeves, charrules as R, clusterwrite as W
    from smb4.charmac import CharMac
    from smb4.modmgr import load_mod, ModError, looks_only
    import numpy as np
    from PIL import Image
    need_game()
    f = 'lab/structure/Characters.mac.phyre'
    if not os.path.exists(f):
        raise Skip('no lab copy of Characters.mac')
    uni = dict(JerseyStyle=4, PantPattern=1, SockPattern=2, Stirrups=0)
    with tempfile.TemporaryDirectory() as tmp:
        png = os.path.join(tmp, 'logo.png')
        a = np.zeros((200, 200, 4), np.uint8); a[...] = (255, 0, 0, 255); a[100:] = (0, 0, 255, 255)   # red over blue
        Image.fromarray(a, 'RGBA').save(png)
        for body in sleeves.BODIES:
            for side in sleeves.SIDES:
                im = np.asarray(sleeves.bake([dict(side=side, png=png)], body), np.int16)
                on = im[..., 3] > 128
                assert 800 < on.sum() < 20000, (body, side, int(on.sum()))
                P, UV, tri = sleeves.sleeve(body, side)
                down = sleeves._frame(P, tri, side)[1]
                px = np.minimum((np.c_[1 - UV[:, 1], UV[:, 0]] * 1024).astype(int), 1023)[tri].mean(1).astype(int)
                c, h = im[px[:, 0], px[:, 1]], P[tri].mean(1) @ down
                red, blue = (c[:, 3] > 200) & (c[:, 0] > 200), (c[:, 3] > 200) & (c[:, 2] > 200)
                assert red.any() and blue.any() and h[red].mean() < h[blue].mean(), (body, side, 'upright')
        d = W.decode(open(f, 'rb').read())
        new = 'assets/characters/baseball/Bodies/maps/SleeveLogo_%s_T1_ALB.png.mt.stream'
        R.sleeve_layer(d, {b: new % b for b in sleeves.BODIES}, uni)
        rows = {r['extra']: r for r in CharMac(W.write(d)).rules() if 'SleeveLogo' in str(r['extra'])}
        assert len(rows) == 7 and all(r['name'] == 'JerseyMesh' for r in rows.values())
        assert rows[new % 'MaleRipped']['condition'].startswith('(Body=MaleRipped AND (((JerseyStyle=ClassicStyle03')
        good = {'op': 'sleeve_logo', 'side': 'left', 'png': 'logo.png', 'uniform': uni}
        for op, ok in ((good, 1), (dict(good, side='top'), 0), (dict(good, size=9), 0), (dict(good, turn='x'), 0)):
            json.dump({'id': 't', 'name': 't', 'version': '0', 'ops': [op]}, open(os.path.join(tmp, 'mod.json'), 'w'))
            try:
                m = load_mod(tmp)
                assert ok and looks_only(m), op
            except ModError:
                assert not ok, op

@test
def gear3d_places():
    # Equipment 3D (2026-12-21): every piece has shapes with UVs in the picture, Y up, facing +z (needs the game files).
    need_game()
    from smb4 import gear, gear3d
    for g in gear.GEAR:
        pl = gear3d.places(g)
        assert pl and all(len(t) and t.max() < len(p) == len(uv) for p, uv, t in pl), g['key']
        for p, uv, t in pl:
            assert uv.min() > -0.05 and uv.max() < 1.05, (g['key'], uv.min(), uv.max())
    p = gear3d.places(gear.ITEMS['chest_protector'])[0][0]
    assert 0.8 < p[:, 1].min() and p[:, 1].max() < 1.8 and p[:, 2].max() > 0.05, 'chest height, in front of the player'
    r, l = gear3d.places(gear.ITEMS['batting_glove_01'])
    assert r[0][:, 0].max() < 0 < l[0][:, 0].min() and abs(r[0][:, 0]).min() > 0.5, 'hands only, right first'
    pos, tri = gear3d.body(gear.ITEMS['chest_protector'])
    assert tri.max() < len(pos) and pos[:, 1].max() > 1.6 and gear3d.body(gear.ITEMS['ball']) is None

@test
def gear_zones_and_pack():
    # Task 10 (2026-12-11): equipment packs. Paint colours -> zone masks; gear items save loose ops (+ flatten steps);
    # the ball is a plain texture op. Applies on a fake copy of the loose files and restores byte-identical.
    import shutil, tempfile
    from smb4 import gear, texturetool as T, edits, modcheck   # edits adds the user site (numpy, PIL) under -I
    from smb4.modmgr import Manager, load_mod
    import numpy as np
    from PIL import Image
    # zones_from_paint: zone k = max(0, c_k - max(other channels)); black/white/grey -> 0
    a = np.zeros((64, 64, 3), np.uint8)
    a[:, :21] = (255, 0, 0); a[:, 21] = (128, 0, 0); a[:, 22:43] = (0, 255, 0); a[:, 43:] = (0, 0, 255)
    a[0, :] = (255, 255, 255); a[1, :] = (90, 90, 90)
    z = [np.asarray(im, int) for im in gear.zones_from_paint(Image.fromarray(a, 'RGB'), 3)]
    assert all(im.mode == 'L' and im.size == (64, 64) for im in gear.zones_from_paint(Image.fromarray(a, 'RGB'), 3))
    assert (z[0][2:, :21] == 255).all() and (z[0][2:, 21] == 128).all() and (z[0][2:, 22:] == 0).all()
    assert (z[1][2:, 22:43] == 255).all() and (z[1][2:, :22] == 0).all() and (z[2][2:, 43:] == 255).all()
    assert (z[0][:2] == 0).all() and (z[1][:2] == 0).all() and (z[2][:2] == 0).all()
    assert (z[0] + z[1] + z[2]).max() <= 255
    assert len(gear.zones_from_paint(Image.fromarray(a, 'RGB'), 1)) == 1
    # transparent paint counts as no colour
    t = Image.new('RGBA', (4, 4), (255, 0, 0, 0))
    assert T.differs(Image.new('RGBA', (4, 4), (0, 0, 0, 255)), Image.new('RGBA', (4, 4), (255, 0, 0, 255)))   # colour only
    assert not T.differs(t, t.copy()) and T.differs(t, Image.new('RGBA', (4, 4), (255, 0, 0, 255)))
    assert np.asarray(gear.zones_from_paint(t, 1)[0]).max() == 0
    # final review ruling (2026-12-11): keep where unpainted. A pixel equal to the guide (tol 2) keeps the game's own
    # mask values in every zone; painted pixels (black included) follow the formula.
    gd = np.full((8, 8), 255, np.uint8); gd[0] = 190
    guide_img = Image.fromarray(gd, 'L')
    game = [Image.fromarray(np.full((8, 8), v, np.uint8), 'L') for v in (40, 90, 160)]
    pt = np.asarray(guide_img.convert('RGBA')).copy()
    pt[2:4, 2:4] = (255, 0, 0, 255); pt[5, 5] = (0, 0, 0, 255); pt[6, 6] = (254, 253, 255, 255)   # last: within tol
    zk = [np.asarray(im, int) for im in gear.zones_from_paint(Image.fromarray(pt, 'RGBA'), 3, guide=guide_img, game=game)]
    pm = np.asarray(gear.painted_mask(Image.fromarray(pt, 'RGBA'), guide_img)) > 0
    assert pm.sum() == 5 and pm[2:4, 2:4].all() and pm[5, 5] and not pm[6, 6]
    for k, v in enumerate((40, 90, 160)):
        assert (zk[k][~pm] == v).all(), 'unpainted pixels must keep the game value of zone %d' % (k + 1)
        assert zk[k][5, 5] == 0, 'black paint clears'
    assert (zk[0][2:4, 2:4] == 255).all() and (zk[1][2:4, 2:4] == 0).all() and (zk[2][2:4, 2:4] == 0).all()
    allred = Image.new('RGBA', (8, 8), (255, 0, 0, 255))
    za = [np.asarray(im, int) for im in gear.zones_from_paint(allred, 3, guide=guide_img, game=game)]
    assert (za[0] == 255).all() and (za[1] == 0).all() and (za[2] == 0).all(), 'all one colour = whole piece that colour'
    # the item list
    keys = [g['key'] for g in gear.GEAR]
    assert len(keys) == len(set(keys))
    for k in ['chest_protector', 'shin_guards', 'elbow_guard', 'ankle_guard', 'ball'] + \
             ['batting_glove_%02d' % i for i in range(1, 7)] + ['bat_paint_%02d' % i for i in range(1, 7)] + \
             ['bat_stripe_01', 'bat_stripe_02', 'bat_grip_01', 'bat_grip_02', 'cleats_lowcut_01', 'cleats_highcut_03',
              'cleats_midcut_02']:
        assert k in gear.ITEMS, k
    for g in gear.GEAR:
        assert set(g) >= {'key', 'label', 'scope', 'zones', 'base_flatten', 'guides', 'fixed'}, g['key']
        assert g['scope'] in ('slot', 'everyone') and g['guides'] in (1, 2)
        assert ('_' not in g['label']) and not any(c.isdigit() for c in g['label'].split(' style ')[0]), g['label']
        if g['scope'] == 'everyone':
            assert g['note'] == 'Every player wears this', g['key']
    cp = gear.ITEMS['chest_protector']
    assert [z_['label'] for z_ in cp['zones']] == ['Colour 1', 'Colour 2', 'Colour 3'] and cp['scope'] == 'everyone'
    assert [z_['label'] for z_ in gear.ITEMS['batting_glove_03']['zones']] == ['Main', 'Fabric', 'Leather']
    assert [z_['label'] for z_ in gear.ITEMS['cleats_lowcut_01']['zones']] == ['Leather', 'Laces', 'Sole']
    assert len(gear.ITEMS['bat_paint_01']['zones']) == 1 and gear.ITEMS['bat_paint_01']['scope'] == 'slot'
    assert all(len(z_['masks']) == 2 for z_ in gear.ITEMS['batting_glove_03']['zones']) and gear.ITEMS['batting_glove_03']['guides'] == 1
    assert len(gear.ITEMS['batting_glove_03']['base_flatten']) == 4 and len(gear.ITEMS['batting_glove_06']['base_flatten']) == 2
    assert cp['base_flatten'] == [] and gear.ITEMS['bat_paint_02']['base_flatten'] == []
    assert gear.ITEMS['cleats_midcut_01']['base_flatten'] and gear.ITEMS['cleats_midcut_01']['mirror_note']
    ball = gear.ITEMS['ball']
    assert ball['fixed'] and ball['zones'] == [] and ball['ref']['op'] == 'texture'
    assert ball['ref']['container'] == 'StaticAssetsStadiumShared' and ball['ref']['asset'].endswith('/Ball_ALB.png')
    need_game()
    A = smb4paths.ASSETS
    paths = sorted({p for g in gear.GEAR for z_ in g['zones'] for p in z_['masks']} |
                   {p for g in gear.GEAR for p in g['base_flatten']})
    missing = [p for p in paths if not os.path.isfile(os.path.join(A, p))]
    assert not missing, missing
    g = gear.guide(cp)
    assert g.size == (512, 512) and g.mode == 'L'
    ga = np.asarray(g)
    assert (ga == 255).mean() > 0.8 and 0 < (ga < 255).mean() < 0.2 and ga.min() > 100     # white, faint outline
    tmp = tempfile.mkdtemp(prefix='smb4mm_gear_')
    try:
        fake = os.path.join(tmp, 'assets')
        for p in paths:
            os.makedirs(os.path.dirname(os.path.join(fake, p)), exist_ok=True)
            shutil.copyfile(os.path.join(A, p), os.path.join(fake, p))
        snap = lambda: {os.path.relpath(os.path.join(r, f), fake): open(os.path.join(r, f), 'rb').read()
                        for r, _, fs in os.walk(fake) for f in fs}
        before = snap()
        # a paint: red top half, green bottom-left, blue bottom-right (upright)
        paint = Image.new('RGB', (300, 300), (0, 0, 0))
        paint.paste((255, 0, 0), (0, 0, 300, 150)); paint.paste((0, 255, 0), (0, 150, 150, 300))
        paint.paste((0, 0, 255), (150, 150, 300, 300))
        def zone_files(item, name):
            out = []
            for i, im in enumerate(gear.zones_from_paint(paint, len(item['zones']))):
                p = os.path.join(tmp, '%s_z%d.png' % (name, i)); im.save(p); out.append(p)
            return out
        prev = gear.preview(cp, [Image.open(p) for p in zone_files(cp, 'cp')])
        assert prev.size == (512, 512) and prev.mode == 'RGBA'
        assert np.asarray(prev)[100, 256, :3].tolist() == list(gear.SAMPLE[0])     # top = colour 1 (navy)
        work = os.path.join(tmp, 'ball.png'); Image.new('RGBA', (512, 512), (255, 120, 0, 255)).save(work)
        pack = {'name': 'Gear', 'author': 'me', 'version': '1.0.0', 'kind': 'equipment',
                'items': [{'ref': gear.ref(cp), 'zones': zone_files(cp, 'cp')},
                          {'ref': gear.ref(gear.ITEMS['batting_glove_03']),
                           'zones': zone_files(gear.ITEMS['batting_glove_03'], 'bg')},
                          {'ref': gear.ref(ball), 'edited': work, 'replace': False}]}
        out = os.path.join(tmp, 'gearpack')
        home = os.path.join(tmp, 'home')
        mod = T.save_pack(pack, out, assets=A, home=home)              # read-only: the ball sits in an archive
        m = load_mod(out)
        assert m['id'] == 'gear' and mod['made_with'] == 'SMB4 Texture Tool'
        loose = [o for o in m['ops'] if o['op'] == 'loose']
        cpo = [o for o in loose if 'ChestProtector' in o['path']]
        assert [o['path'] for o in cpo] == cp['zones'][0]['masks'] + cp['zones'][1]['masks'] + cp['zones'][2]['masks']
        for o in cpo:
            im = Image.open(os.path.join(out, o['png']))
            assert 'png' in o and im.size == (512, 512)
        stored = np.asarray(Image.open(os.path.join(out, cpo[0]['png'])).convert('L'))
        assert stored[-50, 256] == 255 and stored[50, 256] == 0          # red top half, stored upside down
        bg = [o for o in loose if 'BattingGlove_03' in o['path']]
        msk = [o['path'] for o in bg if 'png' in o]
        assert len(msk) == 6 and any('Female' in p for p in msk) and any('Male' in p for p in msk)
        flat = [o for o in bg if 'edit' in o]
        assert sorted(o['path'] for o in flat) == sorted(gear.ITEMS['batting_glove_03']['base_flatten'])
        nrm = [o for o in flat if o['path'].endswith('_NRM.png.mt.stream')][0]
        assert nrm['edit'][0]['fill'] == [128, 128, 255] and 'mask' in nrm['edit'][0]
        tex = [o for o in m['ops'] if o['op'] == 'texture']
        assert [(o['archive'], o['asset']) for o in tex] == [('StaticAssetsStadiumShared', ball['ref']['asset'])]
        assert not modcheck.check(out).errors, modcheck.check(out).errors
        # apply the loose ops on the fake copy (the ball's archive is not in it: a pack without the ball)
        out2 = os.path.join(tmp, 'gearpack2')
        T.save_pack(dict(pack, name='Gear two', id=None, items=pack['items'][:2]), out2, assets=fake, home=home)
        assert T.add_to_manager(out2, home=home) == 'gear-two'
        mm = Manager(home=home, assets=fake, check_running=False, on_log=lambda s: None)
        mm.apply()
        got = T.load_original({'op': 'loose', 'container': '(loose)', 'asset': cp['zones'][0]['masks'][0]}, fake)
        gl = np.asarray(got.convert('L'), int)
        assert gl[100, 256] > 240 and gl[400, 256] < 15                  # upright again: colour 1 on top
        n = T.load_original({'op': 'loose', 'container': '(loose)', 'asset': nrm['path']}, fake)
        assert np.abs(np.asarray(n.convert('RGB'), int)[512, 512] - [128, 128, 255]).max() <= 3   # flattened under paint
        mm.restore()
        assert snap() == before
        # same zones as the game -> nothing changed
        orig_z = []
        for i, z_ in enumerate(cp['zones']):
            p = os.path.join(tmp, 'o%d.png' % i)
            T.load_original({'op': 'loose', 'container': '(loose)', 'asset': z_['masks'][0]}, fake).convert('L').save(p)
            orig_z.append(p)
        try:
            T.save_pack(dict(pack, items=[{'ref': gear.ref(cp), 'zones': orig_z}]), os.path.join(tmp, 'bad'), assets=fake)
            raise AssertionError('no raise')
        except ValueError as e:
            assert 'nothing changed' in str(e)
        # final review (2026-12-11): a failed save leaves the previous pack (folder + zip) as it was
        keep = {os.path.relpath(os.path.join(r, f), out): open(os.path.join(r, f), 'rb').read()
                for r, _, fs in os.walk(out) for f in fs}
        keep_zip = open(out + '.zip', 'rb').read()
        try:
            T.save_pack(dict(pack, items=[{'ref': gear.ref(cp), 'zones': orig_z}]), out, assets=fake)
            raise AssertionError('no raise')
        except ValueError as e:
            assert 'nothing changed' in str(e)
        assert {os.path.relpath(os.path.join(r, f), out): open(os.path.join(r, f), 'rb').read()
                for r, _, fs in os.walk(out) for f in fs} == keep, 'previous pack damaged by a failed save'
        assert open(out + '.zip', 'rb').read() == keep_zip
        assert not [x for x in os.listdir(tmp) if x.endswith(('.saving', '.old', '.zip.saving'))], os.listdir(tmp)
        # one zone painted exactly like the game's, the others new -> no op (and no png) for the unchanged zone's files
        od = os.path.join(tmp, 'partial_ops')
        mixed = [orig_z[0]] + zone_files(cp, 'mx')[1:]
        ops, _pv = gear.pack_ops(cp, mixed, od, 'cp', assets=fake)
        got_paths = {o['path'] for o in ops}
        assert got_paths == set(cp['zones'][1]['masks'] + cp['zones'][2]['masks']), got_paths
        assert not any(p_ in got_paths for p_ in cp['zones'][0]['masks'])
        assert sorted(os.listdir(os.path.join(od, 'tex'))) == sorted(os.path.basename(o['png']) for o in ops), os.listdir(os.path.join(od, 'tex'))
        # all unchanged -> no ops and nothing written
        od2 = os.path.join(tmp, 'same_ops')
        assert gear.pack_ops(cp, orig_z, od2, 'cp', assets=fake) == ([], None) and not os.path.exists(od2)
        # keep where unpainted on the real chest protector: a red box inside zone 1's part; the rest of the work
        # picture is the guide the tool wrote out -> outside the box all three masks keep the game's values
        gz = gear.game_zones(cp, assets=fake)
        gpic = gear.guide(cp, assets=fake)
        z1 = np.asarray(gz[0], int)
        ys, xs = np.nonzero(z1 > 200)
        cy, cx = int(np.median(ys)), int(np.median(xs))
        work_p = np.asarray(gpic.convert('RGBA')).copy()
        work_p[cy - 4:cy + 4, cx - 4:cx + 4] = (0, 0, 0, 255)                           # explicit black: clears
        wimg = Image.fromarray(work_p, 'RGBA')
        kz = gear.zones_from_paint(wimg, 3, guide=gpic, game=gz)
        box = np.zeros(z1.shape, bool); box[cy - 4:cy + 4, cx - 4:cx + 4] = True
        for k in range(3):
            assert np.array_equal(np.asarray(kz[k], int)[~box], np.asarray(gz[k], int)[~box]), k
        assert np.asarray(kz[0])[box].max() == 0
        kfiles = []
        for i, im in enumerate(kz):
            p_ = os.path.join(tmp, 'keep_z%d.png' % i); im.save(p_); kfiles.append(p_)
        kops, _ = gear.pack_ops(cp, kfiles, os.path.join(tmp, 'keep_ops'), 'cp', assets=fake)
        assert {o['path'] for o in kops} == set(cp['zones'][0]['masks']), kops     # only zone 1 really changed
        # gloves: the flatten uses only painted pixels (a box), not every pixel of a changed zone
        gl3k = gear.ITEMS['batting_glove_03']
        gg, gzz = gear.guide(gl3k, assets=fake), gear.game_zones(gl3k, assets=fake)
        gw = np.asarray(gg.convert('RGBA')).copy()
        m1 = np.asarray(gzz[0], int)
        ys, xs = np.nonzero(m1 > 200)
        cy, cx = int(np.median(ys)), int(np.median(xs))
        gw[cy - 10:cy + 10, cx - 10:cx + 10] = (0, 255, 0, 255)
        gwi = Image.fromarray(gw, 'RGBA')
        gfiles = []
        for i, im in enumerate(gear.zones_from_paint(gwi, 3, guide=gg, game=gzz)):
            p_ = os.path.join(tmp, 'gk_z%d.png' % i); im.save(p_); gfiles.append(p_)
        pmask = os.path.join(tmp, 'gk_painted.png'); gear.painted_mask(gwi, gg).save(pmask)
        gops, _ = gear.pack_ops(gl3k, gfiles, os.path.join(tmp, 'gk_ops'), 'bg', assets=fake, painted=pmask)
        fl = [o for o in gops if 'edit' in o][0]
        fm = np.asarray(Image.open(os.path.join(tmp, 'gk_ops', fl['edit'][0]['mask'])).convert('L').transpose(Image.FLIP_TOP_BOTTOM)) > 0
        sy, sx = fm.shape[0] / m1.shape[0], fm.shape[1] / m1.shape[1]
        assert fm.sum() <= (20 * sy + 6) * (20 * sx + 6), ('flatten reaches past the paint', fm.sum())
        assert fm[int(cy * sy), int(cx * sx)]
        # partial paint (top half only) on a glove: the flatten reaches only under the paint
        gl3 = gear.ITEMS['batting_glove_03']
        top = Image.new('RGB', (300, 300), (0, 0, 0)); top.paste((255, 0, 0), (0, 0, 300, 150))
        tz = []
        for i, im in enumerate(gear.zones_from_paint(top, len(gl3['zones']))):
            p_ = os.path.join(tmp, 'top_z%d.png' % i); im.save(p_); tz.append(p_)
        out3 = os.path.join(tmp, 'gloves')
        T.save_pack(dict(pack, name='Half glove', id=None, items=[{'ref': gear.ref(gl3), 'zones': tz}]), out3, assets=fake, home=home)
        nrm_path = gl3['base_flatten'][0]
        assert nrm_path.endswith('_NRM.png.mt.stream') or any(x.endswith('_NRM.png.mt.stream') for x in gl3['base_flatten'])
        nrm_path = [x for x in gl3['base_flatten'] if x.endswith('_NRM.png.mt.stream')][0]
        ref_n = {'op': 'loose', 'container': '(loose)', 'asset': nrm_path}
        n0 = np.asarray(T.load_original(ref_n, fake).convert('RGB'), int)
        assert T.add_to_manager(out3, home=home) == 'half-glove'
        mm = Manager(home=home, assets=fake, check_running=False, on_log=lambda s: None)
        mm.apply()
        n1 = np.asarray(T.load_original(ref_n, fake).convert('RGB'), int)
        h = n0.shape[0]
        # design top half = painted; the shown image is upright, so the paint is rows 0..h/2 of the loaded picture
        assert np.abs(n1[h // 2 + 40:] - n0[h // 2 + 40:]).max() <= 16, 'normal map changed outside the paint'   # BC5 re-encode noise only
        assert np.abs(n1[8:h // 2 - 40] - [128, 128, 255]).max() <= 3 and np.abs(n0[8:h // 2 - 40] - [128, 128, 255]).max() > 3
        mm.restore()
        assert snap() == before
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_add_texture_pack_only():
    # T17 (2026-12-12): the window's 'Add texture pack' takes picture-only packs and refuses anything else.
    import json, shutil, tempfile, zipfile
    from smb4.modmgr import Manager, ModError, is_texture_pack, load_mod
    tmp = tempfile.mkdtemp(prefix='smb4mm_texadd_')
    try:
        ex = os.path.join(ROOT, 'mods', 'examples')
        pack = os.path.join(tmp, 'pics')
        shutil.copytree(os.path.join(ex, 'bat-stripes'), pack)
        m = json.load(open(os.path.join(pack, 'mod.json'), encoding='utf-8'))
        m['id'], m['ops'] = 'pics', [o for o in m['ops'] if o['op'] == 'texture']
        json.dump(m, open(os.path.join(pack, 'mod.json'), 'w', encoding='utf-8'))
        zp = os.path.join(tmp, 'pics.zip')
        with zipfile.ZipFile(zp, 'w') as z:
            for r, _, fs in os.walk(pack):
                for f in fs:
                    z.write(os.path.join(r, f), os.path.relpath(os.path.join(r, f), tmp))
        mm = Manager(home=os.path.join(tmp, 'home'), assets=tmp, check_running=False, on_log=lambda s: None)
        assert mm.add(zp, texture_pack=True) == 'pics' and is_texture_pack(load_mod(mm.mod_dir('pics')))
        for other in ('short-porch', _logo_mod(os.path.join(tmp, 'logo')), 'bat-stripes'):      # park shape, logo, picture + sound
            try:
                mm.add(os.path.join(ex, other), texture_pack=True); raise AssertionError(other + ' accepted')
            except ModError as e:
                assert 'not a texture or sound pack' in str(e) and 'Add mod' in str(e), e
            assert not os.path.isdir(mm.mod_dir(load_mod(os.path.join(ex, other))['id']))
        assert not os.path.exists(os.path.join(mm.home, '_incoming'))
        assert mm.add(os.path.join(ex, 'short-porch')) == load_mod(os.path.join(ex, 'short-porch'))['id']  # Add mod still takes all
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def _logo_mod(folder):
    """Test helper: a small logo mod (id 'logo-own') in `folder`."""
    import json
    from PIL import Image
    os.makedirs(os.path.join(folder, 'logos'))
    Image.new('RGBA', (64, 64), (200, 30, 30, 255)).save(os.path.join(folder, 'logos', '01.png'))
    json.dump({'id': 'logo-own', 'name': 'Own logo', 'version': '1.0.0', 'format': 2, 'ops': [
        {'op': 'logo_component', 'component': 'Toilet', 'layers': [None, 'logos/01.png']}]},
        open(os.path.join(folder, 'mod.json'), 'w', encoding='utf-8'))
    return folder

def _zip_dir(folder, zp, top=''):
    """Test helper: zip a folder's files as zp, optionally under one top folder (GitHub 'Download ZIP' style)."""
    import zipfile
    os.makedirs(os.path.dirname(zp), exist_ok=True)
    with zipfile.ZipFile(zp, 'w') as z:
        for r, _, fs in os.walk(folder):
            for f in fs:
                p = os.path.join(r, f)
                z.write(p, top + os.path.relpath(p, folder).replace(os.sep, '/'))
    return zp

@test
def texturetool_read_stadium_pack():
    # T22 (2026-12-12): an opened stadium pack gives back each piece as saved (painted within 2, whole picture exact).
    import shutil, tempfile
    from smb4 import texturetool as T, edits   # edits adds the user site (numpy, PIL) under -I
    from smb4.modmgr import parse_index
    import numpy as np
    from PIL import Image
    need_game()
    A = smb4paths.ASSETS
    tmp = tempfile.mkdtemp(prefix='readpack_')
    try:
        fake = os.path.join(tmp, 'assets'); os.makedirs(fake)
        idx = 'Stadium05.mt.index'
        for rel in [idx] + parse_index(open(os.path.join(A, idx), 'rb').read()):
            shutil.copyfile(os.path.join(A, rel), os.path.join(fake, rel))
        cd = os.path.join(tmp, 'cache')
        refs = T.park_textures('Stadium05', assets=fake, cache_dir=cd)
        wall = [r for r in refs if r['label'] == 'Outfield wall'][0]
        other = [r for r in refs if r is not wall and r['editable']][0]
        orig = T.load_original(wall, fake)
        painted = orig.copy(); painted.paste((255, 0, 0, 255), (20, 20, 60, 60))
        whole = Image.new('RGBA', (other['width'], other['height']), (0, 0, 255, 255))
        w1, w2 = os.path.join(tmp, 'a.png'), os.path.join(tmp, 'b.png')
        painted.save(w1); whole.save(w2)
        pack = {'id': 'mine', 'name': 'Mine', 'author': 'me', 'version': '1.0.0', 'kind': 'stadium', 'park': 'Stadium05',
                'items': [{'ref': wall, 'edited': w1, 'replace': False}, {'ref': other, 'edited': w2, 'replace': True}]}
        zp = os.path.join(tmp, 'packs', 'Mine.zip')
        T.save_pack(pack, os.path.join(tmp, 'ed', 'pack'), assets=fake, zip_path=zp)
        nested = _zip_dir(os.path.join(tmp, 'ed', 'pack'), os.path.join(tmp, 'packs', 'Nested.zip'), 'mine-main/')
        key = lambda r: r['container'] + '|' + r['asset']
        for path in (zp, nested):
            p = T.read_pack(path, assets=fake, cache_dir=cd)
            assert (p['kind'], p['park'], p['id'], p['version'], p['name'], p['author']) == \
                ('stadium', 'Stadium05', 'mine', '1.0.0', 'Mine', 'me'), p
            assert p['file'] == path and p['advanced'] is False
            got = {key(i['ref']): i for i in p['items']}
            assert set(got) == {key(wall), key(other)}, set(got)
            for k, ed, rep in ((key(wall), painted, False), (key(other), whole, True)):
                d = np.abs(np.asarray(got[k]['image'].convert('RGBA'), np.int16) - np.asarray(ed, np.int16)).max()
                assert d <= 2, (k, d)
                assert got[k]['replace'] is rep
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def gear_read_pack_round_trip():
    # T22: an opened equipment pack gives back paint that makes the same zones, painted only where it was painted;
    # saving it again gives the same ops. Reads the game files only (packs go to a temp folder).
    import shutil, tempfile
    from smb4 import gear, texturetool as T, edits   # noqa: F401
    from smb4.modmgr import load_mod
    import numpy as np
    from PIL import Image
    need_game()
    tmp = tempfile.mkdtemp(prefix='readgear_')
    try:
        glove, bat, ball = gear.ITEMS['batting_glove_01'], gear.ITEMS['bat_paint_01'], gear.ITEMS['ball']
        paints, blocks = {}, {}
        for g, fills in ((glove, [((255, 0, 0, 255), (100, 100, 300, 300)), ((0, 0, 0, 255), (500, 500, 700, 700))]),
                         (bat, [((0, 255, 0, 255), (0, 400, 1024, 480))])):
            p = gear.guide(g).convert('RGBA')
            for col, box in fills:
                p.paste(col, box)
            paints[g['key']], blocks[g['key']] = p, [b for _, b in fills]
        ballp = T.load_original(ball['ref']).copy(); ballp.paste((255, 0, 255, 255), (10, 10, 60, 60))

        def items(ps, folder):
            os.makedirs(folder, exist_ok=True)
            out = []
            for k, p in ps.items():
                g = gear.ITEMS[k]
                gd, gz = gear.guide(g), gear.game_zones(g)
                zs = []
                for i, z in enumerate(gear.zones_from_paint(p, len(g['zones']), guide=gd, game=gz), 1):
                    f = os.path.join(folder, '%s_zone%d.png' % (k, i)); z.save(f); zs.append(f)
                pm = os.path.join(folder, k + '_painted.png'); gear.painted_mask(p, gd).save(pm)
                out.append({'ref': gear.ref(g), 'zones': zs, 'painted': pm})
            bp = os.path.join(folder, 'ball.png'); ballp.save(bp)
            return out + [{'ref': gear.ref(ball), 'edited': bp, 'replace': False}]
        pack = {'id': 'gearpack', 'name': 'Gear', 'author': 'me', 'version': '1.0.0', 'kind': 'equipment'}
        zp = os.path.join(tmp, 'packs', 'Gear.zip')
        m1 = T.save_pack(dict(pack, items=items(paints, os.path.join(tmp, 'w1'))), os.path.join(tmp, 'ed1'), zip_path=zp)
        p = T.read_pack(zp)
        assert p['kind'] == 'equipment' and p['park'] is None and p['id'] == 'gearpack'
        got = {i['key']: i['paint'] for i in p['items']}
        assert set(got) == {'batting_glove_01', 'bat_paint_01', 'ball'}, set(got)
        assert np.abs(np.asarray(got['ball'], np.int16) - np.asarray(ballp, np.int16)).max() <= 2
        for k, paint in paints.items():
            g = gear.ITEMS[k]
            gd, gz = gear.guide(g), gear.game_zones(g)
            a = gear.zones_from_paint(paint, len(g['zones']), guide=gd, game=gz)
            b = gear.zones_from_paint(got[k], len(g['zones']), guide=gd, game=gz)
            for za, zb in zip(a, b):
                assert np.abs(np.asarray(za, np.int16) - np.asarray(zb, np.int16)).max() <= 2, k
            near = np.zeros(paint.size[::-1], bool)
            for x0, y0, x1, y1 in blocks[k]:
                near[max(0, y0 - 3):y1 + 3, max(0, x0 - 3):x1 + 3] = True
            pm = np.asarray(gear.painted_mask(got[k], gd)) > 0
            assert not pm[~near].any(), (k, int(pm[~near].sum()))
        m2 = T.save_pack(dict(pack, items=items({k: v for k, v in got.items() if k != 'ball'}, os.path.join(tmp, 'w2'))),
                         os.path.join(tmp, 'ed2'), zip_path=os.path.join(tmp, 'Gear2.zip'))
        sig = lambda m: sorted((o['op'], o.get('path') or o.get('asset'), 'png' in o) for o in m['ops'])
        assert sig(m1) == sig(m2), (sig(m1), sig(m2))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def texturetool_save_opened_pack():
    # T22: saving an opened pack replaces exactly that zip (renamed or not); another zip with the same id stays.
    import json, shutil, tempfile
    from smb4 import texturetool as T, logotool
    tmp = tempfile.mkdtemp(prefix='saveopen_')
    real = T._build_pack

    def fake_build(pack, items, pid, out_dir, assets):
        m = {'id': pid, 'name': pack['name'], 'version': pack['version'], 'author': pack.get('author', ''),
             'made_with': T.MADE_WITH, 'format': 1, 'ops': []}
        json.dump(m, open(os.path.join(out_dir, 'mod.json'), 'w', encoding='utf-8'))
        return m
    T._build_pack = fake_build
    try:
        assert [T.next_version(v) for v in ('1.0.0', '2.3.9', '1.0', '', 'x', None)] == \
            ['1.0.1', '2.3.10', '1.0.1', '1.0.1', '1.0.1', '1.0.1']
        d = os.path.join(tmp, 'packs')
        mine, other = os.path.join(d, 'Mine.zip'), os.path.join(d, 'Other.zip')
        _texpack(mine, 'p', name='Mine', made_with=T.MADE_WITH)
        _texpack(other, 'p', name='Other', made_with=T.MADE_WITH)
        before = open(other, 'rb').read()
        assert T.opened_zip_path('Mine', mine) == mine and T.opened_zip_path('mine', mine) == mine
        pack = {'id': 'p', 'name': 'Mine', 'version': '1.0.1', 'items': [{'ref': {}, 'edited': 'x'}]}
        T.save_pack(pack, os.path.join(tmp, 'ed', 'pack'), zip_path=mine, replaces=mine)
        assert json.loads(__import__('zipfile').ZipFile(mine).read('mod.json'))['version'] == '1.0.1'
        assert open(other, 'rb').read() == before, 'same-id zip of someone else must stay'
        new = T.opened_zip_path('New name', mine)
        assert new == os.path.join(d, 'New name.zip'), new
        T.save_pack(dict(pack, name='New name'), os.path.join(tmp, 'ed', 'pack'), zip_path=new, replaces=mine)
        assert sorted(os.listdir(d)) == ['New name.zip', 'Other.zip'], os.listdir(d)
        assert open(other, 'rb').read() == before
        assert T.opened_zip_path('Other', new) == os.path.join(d, 'Other (2).zip'), 'never reuse an existing file'
    finally:
        T._build_pack = real
        shutil.rmtree(tmp, ignore_errors=True)

@test
def texture_app_open_arg():
    # T22: `SMB4TextureTool --open <zip>` opens a pack straight away; --selftest stays as it was.
    import smb4texture_app as A, smb4texture_api as TA, smb4logo_app as L, smb4logo_api as LA
    assert A.VERSION == TA.VERSION and L.VERSION == LA.VERSION, '2.1 windows: version in the app = the API\'s'
    api = TA.TextureApi(home=os.path.join(ROOT, 'build', 'nohome'), game=None)
    api._open_at_start = 'x.zip'
    assert api.start_pack() == {'ok': 'x.zip'} and api.start_pack() == {'ok': None}, 'opened once'
    assert api.close_request() == {'ok': 'close'}
    for m in (A, L):
        src = open(m.__file__, encoding='utf-8').read()
        assert 'open_window(' in src and 'webview2_ok' in src
    assert A.parse_args(['--open', 'x.zip']) == {'open': 'x.zip'}
    assert A.parse_args(['--selftest', 'f.txt']) == {'selftest': 'f.txt'}
    assert A.parse_args([]) == {} and A.parse_args(['--open']) == {}

@test
def pack_open_review_fixes():
    # T22 final review: I3 a name of only symbols keeps the opened zip's name; I2 refresh never takes another zip of
    # the same id; I1 a refresh error after a good save still counts as saved (opened pack updated, says why).
    import shutil, tempfile
    from smb4 import texturetool as T
    from smb4.modmgr import Manager
    tmp = tempfile.mkdtemp(prefix='openfix_')
    try:
        d = os.path.join(tmp, 'packs')
        a, b = os.path.join(d, 'A.zip'), os.path.join(d, 'B.zip')
        _texpack(a, 'p', name='A'); _texpack(b, 'p', name='B')
        assert T.opened_zip_path('...', b) == b and T.opened_zip_path('___', b) == b
        home = os.path.join(tmp, 'home')
        mm = Manager(home=home, check_running=False, on_log=lambda s: None)
        mm.set_texture_packs(['p'], folder=d)
        assert T.refresh_if_on('p', a, home=home) is True
        try:
            T.refresh_if_on('p', b, home=home); raise AssertionError('took another zip of the same id')
        except ValueError as e:
            assert 'same pack id' in str(e) and 'A.zip' in str(e), str(e)
        assert T.refresh_if_on('q', b, home=home) is False
        import tkinter as tk
        import smb4texture_app_tk as A
        shown = []
        old = (A.messagebox.showinfo, A.messagebox.showerror, A.os.startfile, A.T.save_pack, A.T.refresh_if_on)
        A.messagebox.showinfo = lambda *x, **k: shown.append(('info', x[1]))
        A.messagebox.showerror = lambda *x, **k: shown.append(('error', x[1]))
        A.os.startfile = lambda *x, **k: None
        A.T.save_pack = lambda *x, **k: None

        def boom(*x, **k):
            raise ValueError('state locked')
        A.T.refresh_if_on = boom
        root = tk.Tk()
        try:
            app = A.App(root)
            app.opened = {'file': b, 'id': 'p', 'version': '1.0.0', 'kind': 'stadium'}
            app.name, app.author = tk.StringVar(value='B'), tk.StringVar(value='')
            app.save_btns, app.btns = [], []
            new = os.path.join(d, 'C.zip')
            app._save_pack({'id': 'p', 'name': 'C'}, os.path.join(tmp, 'out'), False,
                           lambda: app._opened_saved('p', new, '1.0.1'), zip_path=new, replaces=b)
            end = time.time() + 20
            while app.saving and time.time() < end:
                root.update(); time.sleep(0.02)
            root.update()
            assert app.opened['file'] == new and app.opened['version'] == '1.0.1', app.opened
            assert not [m for k, m in shown if k == 'error'], shown
            assert any('state locked' in m for k, m in shown), shown
        finally:
            (A.messagebox.showinfo, A.messagebox.showerror, A.os.startfile, A.T.save_pack, A.T.refresh_if_on) = old
            root.destroy()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def errorlog_reports_button_errors():
    # T25 (2026-12-12): an error inside a button click in the exes (no console) vanished silently; now it is shown in a
    # message box and appended to <SMB4 Mod Manager>\errors.log, for all three tools.
    import shutil, tempfile, tkinter as tk
    from smb4 import errorlog
    tmp = tempfile.mkdtemp(prefix='errlog_')
    root = tk.Tk()
    try:
        shown = []
        log = os.path.join(tmp, 'errors.log')
        errorlog.install(root, 'Tool 9.9', log_path=log, show=lambda title, msg: shown.append((title, msg)))

        def click():
            raise KeyError('opened')
        root.after(0, click)
        for _ in range(20):
            root.update(); time.sleep(0.01)
        text = open(log, encoding='utf-8').read()
        assert 'Tool 9.9' in text and "KeyError: 'opened'" in text and 'in click' in text, text
        assert len(shown) == 1 and shown[0][0] == 'Tool 9.9', shown
        assert "KeyError: 'opened'" in shown[0][1] and log in shown[0][1], shown
        open(log, 'w', encoding='utf-8').write('x' * (errorlog.MAX_BYTES + 10))
        root.report_callback_exception(ValueError, ValueError('second'), None)
        assert os.path.getsize(log) < errorlog.MAX_BYTES, 'log is kept small'
        assert 'second' in open(log, encoding='utf-8').read()
        assert errorlog.default_path().endswith(os.path.join('SMB4 Mod Manager', 'errors.log')), errorlog.default_path()
        for mod in ('smb4texture_app_tk', 'smb4logo_app_tk'):   # every Tk tool's main() installs it
            src = open(os.path.join(ROOT, 'tools', mod + '.py'), encoding='utf-8').read()
            assert 'errorlog.install(root' in src.split('\ndef main(')[1], mod
    finally:
        root.destroy()
        shutil.rmtree(tmp, ignore_errors=True)

@test
def texturetool_read_pack_refusals():
    # T22: packs the Texture Tool can't show are refused with a plain reason (no game needed: park lists faked).
    import json, shutil, tempfile
    from smb4 import texturetool as T, edits   # noqa: F401  (user site for PIL)
    from smb4.modmgr import ModError
    from PIL import Image
    tmp = tempfile.mkdtemp(prefix='readpack_bad_')
    real = T.park_textures
    ref = lambda park, a: dict(op='texture', container=park, asset=a, width=8, height=8, fmt='BC7', label=a,
                               group='Other', editable=True)
    T.park_textures = lambda park, assets=None, cache_dir=None, advanced=False: \
        {'Stadium01': [ref('Stadium01', 'a/one_ALB.png')], 'Stadium02': [ref('Stadium02', 'b/two_ALB.png')]}.get(park, [])
    try:
        assets = os.path.join(tmp, 'assets'); os.makedirs(assets)

        def pack(name, ops):
            d = os.path.join(tmp, 'src', name); os.makedirs(os.path.join(d, 'tex'))
            Image.new('RGBA', (8, 8)).save(os.path.join(d, 'tex', 'x.png'))
            json.dump({'id': name, 'name': name, 'version': '1.0.0', 'format': 1, 'ops': ops},
                      open(os.path.join(d, 'mod.json'), 'w', encoding='utf-8'))
            return _zip_dir(d, os.path.join(tmp, name + '.zip'))
        tex = lambda park, a: {'op': 'texture', 'archive': park, 'asset': a, 'png': 'tex/x.png'}

        def refused(path, words, a=assets):
            try:
                T.read_pack(path, assets=a)
            except (ValueError, ModError) as e:
                assert words in str(e), (words, str(e))
                return
            raise AssertionError('opened: ' + path)
        refused(pack('two', [tex('Stadium01', 'a/one_ALB.png'), tex('Stadium02', 'b/two_ALB.png')]), 'more than one park')
        refused(pack('unknown', [tex('Stadium01', 'a/nope_ALB.png')]), "can't show")
        _texpack(os.path.join(tmp, 'fence.zip'), 'fence', op='fence')
        refused(os.path.join(tmp, 'fence.zip'), 'not a texture pack')
        import zipfile
        with zipfile.ZipFile(os.path.join(tmp, 'empty.zip'), 'w') as z:
            z.writestr('readme.txt', 'x')
        refused(os.path.join(tmp, 'empty.zip'), 'no mod.json')
        refused(pack('nogame', [tex('Stadium01', 'a/one_ALB.png')]), 'game', a=os.path.join(tmp, 'missing'))
        p = T.read_pack(os.path.join(tmp, 'nogame.zip'), assets=assets)      # the good one opens (png op, no decode)
        assert p['park'] == 'Stadium01' and p['items'][0]['replace'] is True
    finally:
        T.park_textures = real
        shutil.rmtree(tmp, ignore_errors=True)

def _texpack(dst, pid, name=None, version='1.0.0', op='texture', nested=False, as_zip=True, made_with=None):
    """Test helper: a picture-only pack (bat-stripes' texture ops) as dst (.zip or folder). op='fence' makes a
    non-texture pack (short-porch's ops). nested: mod.json inside one top folder of the zip."""
    import json, shutil, tempfile, zipfile
    ex = os.path.join(ROOT, 'mods', 'examples')
    tmp = tempfile.mkdtemp(prefix='texpack_')
    src = os.path.join(tmp, pid)
    shutil.copytree(os.path.join(ex, 'bat-stripes' if op == 'texture' else 'short-porch'), src)
    m = json.load(open(os.path.join(src, 'mod.json'), encoding='utf-8'))
    if op == 'texture':
        m['ops'] = [o for o in m['ops'] if o['op'] == 'texture']
    m.update(id=pid, name=name or pid, version=version)
    if made_with:
        m['made_with'] = made_with
    json.dump(m, open(os.path.join(src, 'mod.json'), 'w', encoding='utf-8'))
    if not os.path.isfile(os.path.join(src, 'preview.png')):
        import site
        if site.getusersitepackages() not in sys.path:
            sys.path.append(site.getusersitepackages())
        from PIL import Image
        Image.new('RGB', (8, 8), (255, 0, 0)).save(os.path.join(src, 'preview.png'))
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if as_zip:
        with zipfile.ZipFile(dst, 'w') as z:
            for r, _, fs in os.walk(src):
                for f in fs:
                    full = os.path.join(r, f)
                    z.write(full, os.path.relpath(full, tmp if nested else src))
    else:
        shutil.copytree(src, dst)
    shutil.rmtree(tmp, ignore_errors=True)
    return dst

@test
def packs_scan_folder():
    # T18 Task 1 (2026-12-12): the pack folder lists picture-only packs, skips the rest with a reason.
    import shutil, tempfile
    from smb4 import packs
    tmp = tempfile.mkdtemp(prefix='packs_scan_')
    old = os.environ.get('SMB4_TEXTURE_PACKS')
    try:
        d = os.path.join(tmp, 'packs')
        os.environ['SMB4_TEXTURE_PACKS'] = d
        assert packs.default_dir() == d and packs.scan() == [] and os.path.isdir(d)   # missing folder: created
        _texpack(os.path.join(d, 'A.zip'), 'a', 'Alpha')
        _texpack(os.path.join(d, 'B.zip'), 'b', 'Bravo', nested=True)
        _texpack(os.path.join(d, 'C'), 'c', 'Charlie', as_zip=False)
        _texpack(os.path.join(d, 'D.zip'), 'd', 'Delta', op='fence')
        open(os.path.join(d, 'E.zip'), 'w').write('not a zip')
        _texpack(os.path.join(d, 'F.zip'), 'a', 'Foxtrot')
        _texpack(os.path.join(d, '_editing', 'x'), 'x', as_zip=False)
        got = {os.path.basename(p['file']): p for p in packs.scan()}
        assert {p['id'] for p in got.values() if p['ok']} == {'a', 'b', 'c'}, got
        assert 'not a texture or sound pack' in got['D.zip']['why']
        assert "can't read" in got['E.zip']['why']
        assert not got['F.zip']['ok'] and 'same pack as A.zip' in got['F.zip']['why']
        assert not any('_editing' in p['file'] or p['id'] == 'x' for p in got.values())
        assert got['A.zip']['preview'].startswith(b'\x89PNG') and got['A.zip']['name'] == 'Alpha'
        assert [p['name'] for p in packs.scan() if p['ok']] == ['Alpha', 'Bravo', 'Charlie']
        assert packs.sig(os.path.join(d, 'A.zip')) == packs.sig(os.path.join(d, 'A.zip'))
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
        shutil.rmtree(tmp, ignore_errors=True)

@test
def modmgr_texture_pack_selection():
    # T18 Task 2 (2026-12-12): texture packs chosen per profile from the pack folder; the top one wins.
    import shutil, tempfile, time
    from smb4.modmgr import Manager, ModError, load_mod
    tmp = tempfile.mkdtemp(prefix='packs_sel_')
    old = os.environ.get('SMB4_TEXTURE_PACKS')
    try:
        d = os.path.join(tmp, 'packs'); os.makedirs(d)
        os.environ['SMB4_TEXTURE_PACKS'] = d
        for f, pid in (('A.zip', 'a'), ('B.zip', 'b'), ('C.zip', 'c')):
            _texpack(os.path.join(d, f), pid)
        home = os.path.join(tmp, 'home')
        mk = lambda: Manager(home=home, assets=tmp, check_running=False, on_log=lambda s: None)
        mm = mk()
        porch = os.path.join(ROOT, 'mods', 'examples', 'short-porch')
        sp = mm.add(porch); mm.enable(sp)
        mm.set_texture_packs(['b', 'a'])
        assert mm.state['enabled'] == [sp, 'a', 'b'] and mm.texture_packs() == ['b', 'a']
        assert mm.is_texture_pack_id('a') and not mm.is_texture_pack_id(sp)
        mm.disable(sp); mm.enable(sp)                       # other mods stay below the texture packs
        assert mm.state['enabled'] == [sp, 'a', 'b'], mm.state['enabled']
        mm.new_profile('Online'); mm.use_profile('Online')
        mm.set_texture_packs(['c'])
        assert mm.state['profiles']['Default'] == [sp, 'a', 'b'] and mm.state['enabled'] == ['c']
        time.sleep(0.05)
        _texpack(os.path.join(d, 'A.zip'), 'a', version='2.0.0')
        mm.set_texture_packs(['a', 'c'])
        assert mm.library()['a']['version'] == '2.0.0' and mm.texture_packs() == ['a', 'c']
        os.remove(os.path.join(d, 'C.zip'))
        assert mm.pack_file_missing('c') and not mm.pack_file_missing('a') and mm.texture_packs() == ['a', 'c']
        mm.set_texture_packs(['a', 'c'])                    # a missing file keeps the library copy selected
        assert mm.texture_packs() == ['a', 'c']
        try:
            mm.set_texture_packs(['x']); raise AssertionError('x accepted')
        except ModError as e:
            assert 'not in the pack folder' in str(e)
        mm2 = mk()
        assert mm2.active_profile() == 'Online' and mm2.texture_packs() == ['a', 'c'] and mm2.is_texture_pack_id('b')
        mm2.state['profiles']['Default'].remove('b'); mm2.remove('b')   # V6: removing a pack drops its record too
        assert not mm2.is_texture_pack_id('b') and not mk().is_texture_pack_id('b')
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
        shutil.rmtree(tmp, ignore_errors=True)

@test
def texturetool_pack_file_names():
    # T18 Task 3 (2026-12-12): packs save as <Pack name>.zip in the pack folder, editing files under _editing.
    import shutil, tempfile, zipfile
    from smb4 import texturetool as T, packs
    from smb4.modmgr import Manager
    tmp = tempfile.mkdtemp(prefix='packs_names_')
    old = os.environ.get('SMB4_TEXTURE_PACKS')
    try:
        d = os.path.join(tmp, 'packs'); os.environ['SMB4_TEXTURE_PACKS'] = d
        out, z = T.pack_paths('my-pack', 'My: Pack?')
        assert out == os.path.join(d, '_editing', 'my-pack', 'pack') and z == os.path.join(d, 'My_ Pack_.zip'), (out, z)
        _texpack(z, 'other-id')
        assert T.pack_paths('my-pack', 'My: Pack?')[1] == os.path.join(d, 'My_ Pack_ (2).zip')
        assert T.pack_paths('other-id', 'My: Pack?')[1] == z                 # re-saving the same pack: same file
        assert T.pack_paths('x', '...')[1] == os.path.join(d, 'x.zip')      # nothing left of the name: the id
        assert T.work_dir('my-pack') == os.path.join(d, '_editing', 'my-pack', 'work')
        os.makedirs(os.path.join(d, 'legacy', 'work'))                      # pre-folder location still used
        assert T.work_dir('legacy') == os.path.join(d, 'legacy', 'work')
        # adding a saved pack selects it on top in the active profile
        home = os.path.join(tmp, 'home')
        _texpack(os.path.join(d, 'B.zip'), 'b')
        mm = Manager(home=home, assets=tmp, check_running=False, on_log=lambda s: None)
        mm.set_texture_packs(['b'])
        z2 = os.path.join(d, 'Mine.zip'); _texpack(z2, 'mine')
        o2 = os.path.join(d, '_editing', 'mine', 'pack')
        with zipfile.ZipFile(z2) as zz:
            zz.extractall(o2)
        assert T.add_to_manager(o2, home=home, zip_path=z2) == 'mine'
        mm = Manager(home=home, assets=tmp, check_running=False, on_log=lambda s: None)
        assert mm.texture_packs() == ['mine', 'b']
        assert {p['id'] for p in packs.scan() if p['ok']} == {'b', 'mine', 'other-id'}
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
        shutil.rmtree(tmp, ignore_errors=True)

@test
def packs_migrate_existing():
    # T18 Task 4 (2026-12-12): Texture Tool packs in SMB4 Mods / the library are COPIED into the pack folder once.
    import json, shutil, tempfile
    from smb4 import packs, texturetool as T
    from smb4.modmgr import Manager
    tmp = tempfile.mkdtemp(prefix='packs_mig_')
    old = os.environ.get('SMB4_TEXTURE_PACKS')
    try:
        d = os.path.join(tmp, 'packs'); os.environ['SMB4_TEXTURE_PACKS'] = d
        mods = os.path.join(tmp, 'SMB4 Mods')
        def tool_pack(pid, name):
            f = _texpack(os.path.join(mods, pid), pid, name, as_zip=False)
            mj = os.path.join(f, 'mod.json'); m = json.load(open(mj, encoding='utf-8'))
            m['made_with'] = T.MADE_WITH; json.dump(m, open(mj, 'w', encoding='utf-8'))
            _zip = __import__('smb4.logotool', fromlist=['x']).zip_package(f, f + '.zip')
            return f
        fen = tool_pack('fenway-look', 'Fenway look')                     # saved and turned on in the library
        tool_pack('saved-only', 'Saved only')                             # saved, never added
        home = os.path.join(tmp, 'home')
        mm = Manager(home=home, assets=tmp, check_running=False, on_log=lambda s: None)
        logo = mm.add(_logo_mod(os.path.join(tmp, 'logo')))
        porch = mm.add(os.path.join(ROOT, 'mods', 'examples', 'short-porch'))
        mm.add(fen); mm.enable('fenway-look'); mm.enable(porch); mm.enable(logo)
        c = packs.migration_candidates(mm, mods_dir=mods)
        assert sorted(x['id'] for x in c) == ['fenway-look', 'saved-only'], c
        got = packs.migrate(mm, c)
        assert sorted(os.path.basename(p) for p in got) == ['Fenway look.zip', 'Saved only.zip']
        assert os.path.isfile(fen + '.zip') and os.path.isdir(fen)        # originals stay
        assert {r['id'] for r in packs.scan() if r['ok']} == {'fenway-look', 'saved-only'}
        assert mm.texture_packs() == ['fenway-look'] and mm.state['enabled'] == [porch, logo, 'fenway-look']
        mm2 = Manager(home=home, assets=tmp, check_running=False, on_log=lambda s: None)
        assert mm2.state.get('packs_migration_asked') and packs.migration_candidates(mm2, mods_dir=mods) == []
        assert mm2.texture_packs() == ['fenway-look'] and not mm2.pack_file_missing('fenway-look')
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
        shutil.rmtree(tmp, ignore_errors=True)

@test
def smb4mm_cli_packs():
    # T18 Task 5 (2026-12-12): smb4mm packs list|on|off|folder.
    import shutil, subprocess, tempfile
    tmp = tempfile.mkdtemp(prefix='packs_cli_')
    try:
        d = os.path.join(tmp, 'packs')
        for f, pid in (('A.zip', 'a'), ('B.zip', 'b'), ('C.zip', 'c')):
            _texpack(os.path.join(d, f), pid)
        env = dict(os.environ, SMB4_TEXTURE_PACKS=d)
        def run(*a):
            r = subprocess.run([sys.executable, '-I', os.path.join(ROOT, 'tools', 'smb4mm.py'), '--home',
                                os.path.join(tmp, 'home'), '--assets', tmp, 'packs', *a],
                               capture_output=True, text=True, env=env)
            assert r.returncode == 0, r.stderr
            return r.stdout
        run('on', 'a'); run('on', 'b')
        out = run('list').splitlines()
        assert out[0].split()[:2] == ['[1]', 'b'] and out[1].split()[:2] == ['[2]', 'a'], out
        assert any(l.split()[:2] == ['[', 'c'] or l.split()[:3] == ['[', ']', 'c'] for l in out), out
        run('off', 'a')
        assert '[1]' in run('list').splitlines()[0] and 'a' not in [l.split()[1] for l in run('list').splitlines()
                                                                   if l.startswith('  [1]') or l.startswith('[1]')]
        assert run('folder').strip() == d
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def packs_review_fixes():
    # T18 final review (2026-12-12): I1 bad zips, I2 renamed packs, I3 id clash with a mod, I4 scan reads, not extracts.
    import json, shutil, tempfile, zipfile
    from smb4 import packs, texturetool as T
    from smb4.modmgr import Manager, ModError
    tmp = tempfile.mkdtemp(prefix='packs_rev_')
    old = os.environ.get('SMB4_TEXTURE_PACKS')
    try:
        d = os.path.join(tmp, 'packs'); os.environ['SMB4_TEXTURE_PACKS'] = d
        _texpack(os.path.join(d, 'Good.zip'), 'good')
        with zipfile.ZipFile(os.path.join(d, 'IdNum.zip'), 'w') as z:          # I1: bad mod.json never breaks scan
            z.writestr('mod.json', json.dumps({'id': 5, 'name': 'x', 'version': '1', 'ops': []}))
        with zipfile.ZipFile(os.path.join(d, 'Latin.zip'), 'w') as z:
            z.writestr('mod.json', b'{"id": "l\xe9", "name": "\xe9"}')
        with zipfile.ZipFile(os.path.join(d, 'Ops.zip'), 'w') as z:
            z.writestr('mod.json', json.dumps({'id': 'ops', 'name': 'x', 'version': '1', 'ops': 'nope'}))
        rows = {os.path.basename(r['file']): r for r in packs.scan()}
        assert rows['Good.zip']['ok'] and not any(rows[f]['ok'] for f in ('IdNum.zip', 'Latin.zip', 'Ops.zip')), rows
        assert all("can't read" in rows[f]['why'] for f in ('IdNum.zip', 'Latin.zip', 'Ops.zip'))
        real = zipfile.ZipFile.extractall                                       # I4: scan reads, never extracts
        zipfile.ZipFile.extractall = lambda *a, **k: (_ for _ in ()).throw(AssertionError('extractall'))
        try:
            assert packs.scan()[0]['preview'] is not None or True
            assert {r['id'] for r in packs.scan() if r['ok']} == {'good'}
        finally:
            zipfile.ZipFile.extractall = real
        # I2: saving a pack under a new name drops our older copy of the same pack
        fake = os.path.join(tmp, 'ed', 'pack'); os.makedirs(fake)
        _texpack(os.path.join(d, 'Alpha.zip'), 'alpha', 'Alpha', made_with=T.MADE_WITH)
        _texpack(os.path.join(d, 'Friend.zip'), 'alpha', 'Friend', made_with='someone else')
        T.drop_older_copies('alpha', os.path.join(d, 'Zeta.zip'))
        assert not os.path.exists(os.path.join(d, 'Alpha.zip')) and os.path.exists(os.path.join(d, 'Friend.zip'))
        # I3: a pack never replaces an ordinary mod with the same id
        home = os.path.join(tmp, 'home')
        mm = Manager(home=home, assets=tmp, check_running=False, on_log=lambda s: None)
        sp = mm.add(os.path.join(ROOT, 'mods', 'examples', 'short-porch'))
        _texpack(os.path.join(d, 'Clash.zip'), sp)
        try:
            mm.set_texture_packs([sp]); raise AssertionError('clash accepted')
        except ModError as e:
            assert 'already in your mod manager' in str(e), e
        assert any(o['op'] != 'texture' for o in mm.library()[sp]['ops']) and not mm.is_texture_pack_id(sp)
        # a picture-only library copy (an old Texture Tool pack) may become a pack; other profiles reorder
        oldp = os.path.join(tmp, 'oldpack'); _texpack(oldp, 'oldpack', as_zip=False)
        mm.add(oldp); mm.enable('oldpack'); mm.enable(sp)
        mm.new_profile('Two', 'Default'); mm.use_profile('Two')
        _texpack(os.path.join(d, 'Old.zip'), 'oldpack')
        mm.set_texture_packs(['oldpack'])
        assert mm.state['profiles']['Default'] == [sp, 'oldpack'], mm.state['profiles']
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
        shutil.rmtree(tmp, ignore_errors=True)

def _mkmod(parent, mid, ops, name=None, **extra):
    """Test helper (2.0 window): a mod folder parent/mid with these ops; every png/wav an op names is created."""
    import json
    d = os.path.join(parent, mid)
    os.makedirs(d, exist_ok=True)
    for op in ops:
        for k in ('png', 'wav'):
            if k in op:
                f = os.path.join(d, *op[k].split('/'))
                os.makedirs(os.path.dirname(f), exist_ok=True)
                open(f, 'wb').write(b'x')
    json.dump(dict(id=mid, name=name or mid, version='1.0.0', ops=ops, **extra),
              open(os.path.join(d, 'mod.json'), 'w', encoding='utf-8'))
    return d

@test
def modmgr_category_rules():
    # 2.0 window (Task 1): a mod's category comes from mod.json "category" or from what its ops change.
    from smb4 import modmgr as M
    tex = lambda arc, a='assets/x/A_ALB.png': {'op': 'texture', 'archive': arc, 'asset': a, 'png': 'tex/a.png'}
    cat = lambda ops, **k: M.mod_category(dict(ops=ops, **k))
    assert M.CATEGORIES == ("Stadium", "Team", "Logo", "Equipment", "Sound", "Gameplay", "Texture Pack", "Sound Pack",
                            "Debug", "Other")
    assert cat([tex('Stadium05')], category='Team') == 'Team'
    assert cat([tex('Stadium05')], category='Cars') == 'Stadium'        # unknown override: derived value
    assert M.mod_category(dict(ops=[tex('Stadium05')]), texture_pack=True) == 'Texture Pack'
    assert cat([{'op': 'fence', 'stadium': 'Stadium05'}]) == 'Stadium'
    assert cat([{'op': 'camera', 'stadium': 'Stadium05', 'camera': 'C'}]) == 'Stadium'
    assert cat([tex('Stadium12A')]) == 'Stadium'
    assert cat([{'op': 'logo_slot', 'slot': 1, 'png': 'a.png'}, {'op': 'logo_component', 'component': 'Fuzzy'}]) == 'Logo'
    assert cat([{'op': 'wwise', 'bank': 'b.bnk', 'media': 1, 'wav': 'a.wav'}, {'op': 'stream', 'media': 2}]) == 'Sound'
    assert cat([tex('StaticAssetsStadiumShared'), {'op': 'wwise', 'bank': 'b.bnk', 'media': 1}]) == 'Equipment'
    assert cat([tex('StaticAssetsStadiumShared')]) == 'Equipment'
    assert cat([{'op': 'loose', 'path': 'characters/baseball/Props/maps/X.png.mt.stream'}]) == 'Equipment'
    assert cat([{'op': 'strings', 'path': 'localization/l.mt', 'set': {}}]) == 'Other'
    assert M.FILTER_OF['Stadium'] == 'Stadiums' and M.FILTER_OF['Team'] == M.FILTER_OF['Logo'] == 'Uniforms & Logos'
    assert M.FILTER_OF['Texture Pack'] == M.FILTER_OF['Sound Pack'] == 'Packs'
    assert M.mod_category(dict(made_with='SMB4 Sound Tool', ops=[{'op': 'stream', 'media': 2, 'wav': 'a.wav'}]),
                          texture_pack=True) == 'Sound Pack'
    assert all(M.FILTER_OF[c] == 'Gameplay' for c in ('Equipment', 'Sound', 'Gameplay', 'Debug', 'Other'))
    assert M.stadium_of('Stadium05A') == 'Stadium05' and M.stadium_of('StadiumShared') is None
    assert M.mod_parks(dict(ops=[tex('Stadium05'), tex('Stadium05A'), {'op': 'fence', 'stadium': 'Stadium12'},
                                 tex('StaticAssetsStadiumShared')])) == ['Stadium05', 'Stadium12']

@test
def modmgr_overlaps():
    # 2.0 window (Task 1): enabled mods changing the same thing, per mod, without adding to the log.
    import shutil, tempfile
    from smb4.modmgr import Manager
    tmp = tempfile.mkdtemp(prefix='overlaps_')
    try:
        mm = Manager(home=os.path.join(tmp, 'home'), assets=os.path.join(tmp, 'assets'), check_running=False,
                     on_log=lambda s: None)
        same = {'op': 'texture', 'archive': 'Stadium05', 'asset': 'assets/x/Wall_ALB.png', 'png': 'tex/a.png'}
        other = dict(same, asset='assets/x/Other_ALB.png')
        for mid, ops in (('a', [same]), ('b', [same]), ('c', [other])):
            mm.add(_mkmod(os.path.join(tmp, 'src'), mid, ops))
            mm.enable(mid)
        n = len(mm.log)
        assert mm.overlaps() == {'a': [('b', 'Wall_ALB.png')], 'b': [('a', 'Wall_ALB.png')]}, mm.overlaps()
        assert len(mm.log) == n
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def uiapi_bridge_jobs():
    # 2.0 window (Task 2): page calls give {"ok"} / {"error"}, unexpected errors go to errors.log, one job at a time.
    import json, shutil, tempfile, threading, time
    from smb4 import uiapi
    from smb4.modmgr import Cancelled, ModError
    tmp = tempfile.mkdtemp(prefix='uiapi_')
    try:
        class FakeWindow:
            def __init__(self): self.js = []
            def evaluate_js(self, s): self.js.append(s)
        log = os.path.join(tmp, 'errors.log')
        b = uiapi.Bridge('Tool 9.9', log_path=log)
        w = b._window = FakeWindow()
        assert b._call(lambda: 5) == {'ok': 5}
        def bad(): raise ModError('x')
        assert b._call(bad) == {'error': 'x'}
        def boom(): raise KeyError('opened')
        r = b._call(boom)
        assert 'errors.log' in r['error'] and 'KeyError' in open(log, encoding='utf-8').read(), r
        go, ends = threading.Event(), []
        def job(say):
            say('line 1'); go.wait(5)
        assert b._start_job('Apply', job, on_done=ends.append) == {'ok': True}
        assert 'error' in b._start_job('Apply', job), 'second job refused while busy'
        go.set()
        for _ in range(100):
            if ends: break
            time.sleep(0.05)
        assert ends == ['done'] and not b._busy, ends
        ev = [json.loads(s[len('ui.onEvent('):-1]) for s in w.js]
        assert ev[:2] == [{'kind': 'log', 'data': '--- Apply ---'}, {'kind': 'log', 'data': 'line 1'}], ev
        assert ev[-1]['kind'] == 'done', ev
        def stop(say): raise Cancelled('stopped')
        b._start_job('Apply', stop, on_done=ends.append)
        for _ in range(100):
            if len(ends) == 2: break
            time.sleep(0.05)
        assert ends[-1] == 'cancelled', ends
        b._emit('log', '</script><b>')
        assert json.loads(w.js[-1][len('ui.onEvent('):-1])['data'] == '</script><b>'
        assert not any(n for n in dir(b) if not n.startswith('_')), 'nothing of the bridge itself is exposed to the page'
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def _mmapi_lab(tmp):
    """Test helper (2.0 window): an MmApi over a temp home + empty game folder with a stadium mod 'park', a sound
    mod 'snd', a texture pack 'pk' (all in the library) and a broken folder 'bad'."""
    import json
    import smb4mm_api as A
    from smb4.modmgr import Manager
    game = os.path.join(tmp, 'game'); os.makedirs(os.path.join(game, 'D3D12', 'assets'))
    home = os.path.join(tmp, 'home')
    api = A.MmApi(home=home, game=game)
    mm = Manager(home=home, assets=os.path.join(game, 'D3D12', 'assets'), check_running=False, on_log=None)
    src = os.path.join(tmp, 'src')
    mm.add(_mkmod(src, 'park', [{'op': 'texture', 'archive': 'Stadium05', 'asset': 'assets/x/W_ALB.png',
                                 'png': 'tex/a.png'}], name='<img src=x onerror=alert(1)>', game_build='17068112'))
    mm.add(_mkmod(src, 'snd', [{'op': 'wwise', 'bank': 'b.bnk', 'media': 1, 'wav': 'a.wav'}]))
    mm.add(_mkmod(src, 'pk', [{'op': 'texture', 'archive': 'Stadium05', 'asset': 'assets/x/W_ALB.png',
                               'png': 'tex/a.png'}]))
    mm.state.setdefault('texture_packs', {})['pk'] = {'file': os.path.join(tmp, 'gone.zip'), 'sig': ''}
    mm.save()
    os.makedirs(os.path.join(home, 'mods', 'bad'))
    open(os.path.join(home, 'mods', 'bad', 'mod.json'), 'w').write('{ broken')
    return api

@test
def mmapi_state_rows():
    # 2.0 window (Task 3): one row per library folder (broken ones too), categories, filters, counts, plain text.
    import shutil, tempfile
    tmp = tempfile.mkdtemp(prefix='mmapi_')
    try:
        api = _mmapi_lab(tmp)
        st = api.state()['ok']
        rows = {r['id']: r for r in st['rows']}
        assert set(rows) == {'park', 'snd', 'pk', 'bad'}, rows.keys()
        assert rows['park']['category'] == 'Stadium' and rows['park']['filter'] == 'Stadiums'
        assert rows['park']['parks'] == ['Stadium05']                       # no localization: the id itself
        assert rows['park']['name'] == '<img src=x onerror=alert(1)>'       # plain text, the page sets textContent
        assert rows['snd']['category'] == 'Sound' and rows['snd']['filter'] == 'Gameplay'
        assert rows['pk']['category'] == 'Texture Pack' and rows['pk']['pack'] is True
        assert rows['bad']['compat']['level'] == 'error' and rows['bad']['compat']['text'].startswith("Can't load")
        assert st['counts']['All'] == 4 and st['counts']['Stadiums'] == 1 and st['counts']['Packs'] == 1
        assert st['profile'] == 'Default' and st['banner'] == 'original' and st['game']
        api.toggle('park'); api.toggle('pk'); api.toggle('snd')
        st = api.state()['ok']
        assert [r['id'] for r in st['rows'] if r['on']] == ['park', 'snd', 'pk'], st['rows']   # packs stay last
        rows = {r['id']: r for r in st['rows']}
        assert rows['park']['overlaps'] == [{'with': 'pk', 'what': 'W_ALB.png'}], rows['park']
        assert rows['park']['compat'] == {'level': 'warn', 'text': 'Overlaps pk'}, rows['park']['compat']
        assert rows['snd']['compat'] == {'level': 'ok', 'text': 'Compatible'}
        assert rows['park']['order'] == 1 and rows['pk']['order'] == 3 and rows['bad']['order'] is None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def mmapi_order_rules():
    # 2.0 window (Task 3): texture packs always stay after every mod, whatever order the page sends.
    import shutil, tempfile
    tmp = tempfile.mkdtemp(prefix='mmapi_')
    try:
        api = _mmapi_lab(tmp)
        en = lambda: [r['id'] for r in api.state()['ok']['rows'] if r['on']]
        assert 'error' not in api.enable_all()
        assert en() == ['park', 'snd', 'pk'], en()
        assert api.reorder(['pk', 'snd', 'park']) == {'ok': True}
        assert en() == ['snd', 'park', 'pk'], en()
        api.move('park', 1)
        assert en() == ['snd', 'park', 'pk'], 'a mod never moves past a texture pack'
        api.move('park', -1)
        assert en() == ['park', 'snd', 'pk'], en()
        api.reorder(['snd', 'nope'])
        assert en() == ['snd', 'park', 'pk'], 'ids not sent keep their place after the sent ones'
        api.disable_all()
        assert en() == []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def mmapi_no_game():
    # 2.0 window (Task 3): no game folder -> the window still opens; actions say so plainly.
    import shutil, tempfile
    import smb4mm_api as A
    tmp = tempfile.mkdtemp(prefix='mmapi_')
    try:
        api = A.MmApi(home=os.path.join(tmp, 'home'), game=os.path.join(tmp, 'missing'))
        st = api.state()
        assert st['ok']['game'] is None and st['ok']['rows'] == [], st
        assert 'not found' in api.apply()['error'], api.apply()
        assert 'not found' in api.restore()['error']
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def mmapi_close_decisions():
    # 2.0 window (Task 3): the old close rules, as data for the page's dialog.
    import shutil, tempfile
    import smb4mm_api as A
    tmp = tempfile.mkdtemp(prefix='mmapi_')
    try:
        api = A.MmApi(home=os.path.join(tmp, 'home'), game=None)

        class FakeMM:
            def __init__(self, status, online, extras=()):
                self.s, self.o, self.e, self.writing = status, online, list(extras), False
            def status(self): return self.s
            def extras(self): return self.e
            def online_state(self): return self.o
        def with_mm(fake):
            api._manager = lambda on_log=None: fake
            return api.close_request()['ok']
        assert with_mm(FakeMM([('a', 'modded')], 'offline')) == 'ask_restore'
        assert with_mm(FakeMM([('a', 'modded')], 'looks')) == 'close'
        assert with_mm(FakeMM([], 'original')) == 'close'
        assert with_mm(FakeMM([], 'original', ['version.dll'])) == 'warn_extras'
        api._busy, api._job_mm = True, FakeMM([], 'original')
        api._job_mm.writing = True
        assert api.close_request()['ok'] == 'busy_writing'
        api._job_mm.writing = False
        assert api.close_request()['ok'] == 'ask_cancel'
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def mmapi_launch_only_on_success():
    # 2.0 window (Task 3): Apply & Launch starts Steam only when apply finished.
    import shutil, tempfile, time
    import smb4mm_api as A
    from smb4.modmgr import ModError
    tmp = tempfile.mkdtemp(prefix='mmapi_')
    started, real = [], getattr(A.os, 'startfile', None)
    A.os.startfile = started.append
    try:
        api = A.MmApi(home=os.path.join(tmp, 'home'), game=None)

        class FakeMM:
            writing = False
            def __init__(self, ok): self.ok = ok
            def apply(self):
                if not self.ok:
                    raise ModError('the game is running')
        for ok in (False, True):
            api._manager = lambda on_log=None, ok=ok: FakeMM(ok)
            assert api.apply(True) == {'ok': True}
            for _ in range(100):
                if not api._busy: break
                time.sleep(0.05)
            time.sleep(0.1)
            assert started == ([] if not ok else ['steam://run/1487210']), (ok, started)
    finally:
        if real is None:
            del A.os.startfile
        else:
            A.os.startfile = real
        shutil.rmtree(tmp, ignore_errors=True)

@test
def mmgui_entry():
    # 2.0 window (Task 4): page files found; --restore before pywebview; errors go through uiapi/errorlog.
    import smb4mm_gui as G
    import smb4mm_api as A
    assert os.path.isfile(os.path.join(G.ui_dir(), 'mm.html')), G.ui_dir()
    assert G.VERSION == A.VERSION and G.TITLE == A.TITLE
    src = open(os.path.join(ROOT, 'tools', 'smb4mm_gui.py'), encoding='utf-8').read()
    main = src.split('\ndef main(')[1]
    assert main.index('--restore') < main.index('webview2_ok'), 'restore works without the web view'
    import re
    assert not re.search(r'^(import|from) webview', src, re.M), 'webview is imported only inside functions'
    assert 'errorlog' in src and 'make_closing(api)' in src and 'WebView2' in src

@test
def ui_page_static():
    # 2.0 window (Task 5): the page only calls real API methods, never turns text into markup, ships no pictures.
    import re
    import smb4mm_api as A
    ui = os.path.join(ROOT, 'tools', 'ui')
    names = set(re.findall(r'pywebview\.api\.(\w+)', open(os.path.join(ui, 'mm.js'), encoding='utf-8').read()))
    public = {n for n in dir(A.MmApi) if not n.startswith('_') and callable(getattr(A.MmApi, n))}
    assert names and names <= public, sorted(names - public)
    for f in os.listdir(ui):
        assert not f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp', '.ico')), f'picture in tools/ui: {f}'
        if f.endswith('.js'):
            t = open(os.path.join(ui, f), encoding='utf-8').read()
            for bad in ('innerHTML', 'insertAdjacentHTML', 'outerHTML', 'document.write'):
                assert bad not in t, f'{f} uses {bad}'
    html = open(os.path.join(ui, 'mm.html'), encoding='utf-8').read()
    assert 'mock_api.js' not in re.sub(r'<script>[^<]*\?mock[^<]*</script>', '', html, flags=re.S), \
        'mock_api.js is only loaded behind ?mock'
    for f in ('theme.css', 'ui.js', 'icons.js', 'mm.js', 'wordmark.svg'):
        assert f in html, f
    assert 'Super Mega Baseball' not in open(os.path.join(ui, 'wordmark.svg'), encoding='utf-8').read()

@test
def mmgui_close_no_deadlock():
    # 2.0 window (Task 6, found in the real window): the closing handler runs on the window's UI thread; calling
    # evaluate_js there waits for that same thread -> "Not Responding". The page event must go out from another thread.
    import threading, time
    import smb4mm_gui as G

    class FakeApi:
        _closing_ok = False
        def __init__(self): self.sent = []
        def close_request(self): return {'ok': 'ask_restore'}
        def _emit(self, kind, data=None): self.sent.append((kind, data, threading.get_ident()))
    api = FakeApi()
    closing = G.make_closing(api)
    me = threading.get_ident()
    assert closing() is False
    for _ in range(50):
        if api.sent: break
        time.sleep(0.02)
    assert api.sent and api.sent[0][:2] == ('close', 'ask_restore'), api.sent
    assert api.sent[0][2] != me, 'the close event must not be sent from the closing (UI) thread'
    api.close_request = lambda: {'ok': 'close'}
    assert closing() is True
    api._closing_ok = True
    assert closing() is True

@test
def mmapi_broken_mod_turned_on():
    # 2.0 window (final review I1): a mod that breaks AFTER it was turned on (lab workflow), or a mod.json that is not
    # UTF-8 or has the wrong shapes, must not blank the whole list; Check Compatibility and Enable All keep working.
    import shutil, tempfile
    tmp = tempfile.mkdtemp(prefix='mmapi_')
    try:
        api = _mmapi_lab(tmp)
        home = os.path.join(tmp, 'home', 'mods')
        api.toggle('park'); api.toggle('snd')
        open(os.path.join(home, 'snd', 'mod.json'), 'w').write('{ now broken')
        os.makedirs(os.path.join(home, 'ansi'))
        open(os.path.join(home, 'ansi', 'mod.json'), 'wb').write(b'{"id": "ansi", "name": "Caf\xe9"}')
        os.makedirs(os.path.join(home, 'shape'))
        open(os.path.join(home, 'shape', 'mod.json'), 'w').write('{"id": 5, "name": "x", "version": "1", "ops": ["x"]}')
        st = api.state()
        assert 'ok' in st, st
        rows = {r['id']: r for r in st['ok']['rows']}
        assert {'park', 'snd', 'pk', 'bad', 'ansi', 'shape'} <= set(rows), rows.keys()
        assert rows['snd']['on'] and rows['snd']['compat']['level'] == 'error', rows['snd']
        assert rows['ansi']['compat']['level'] == 'error' and rows['shape']['compat']['level'] == 'error'
        assert rows['park']['compat']['level'] != 'error'
        ck = api.check()
        assert 'ok' in ck and any(i['level'] == 'error' for i in ck['ok']['issues']), ck
        assert 'ok' in api.enable_all(), 'Enable All must skip mods that cannot load'
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def mmapi_selfupdate():
    # U2 (2026-12-16): update check + self-update from a fake local release (no network): version compare, checksum
    # refusal, https-only downloads for the real check, the exe swap + restart, the settings toggle.
    import hashlib, json, shutil, tempfile, time
    import smb4mm_api as A
    from smb4 import selfupdate as U
    from smb4.modmgr import ModError
    tmp = tempfile.mkdtemp(prefix='selfupd_')
    old_env = os.environ.get('SMB4MM_RELEASE')
    try:
        rel = os.path.join(tmp, 'rel'); os.makedirs(rel)
        exe_src = os.path.join(rel, U.EXE); open(exe_src, 'wb').write(b'NEW EXE')
        sums = os.path.join(rel, U.SUMS)
        open(sums, 'w').write(hashlib.sha256(b'NEW EXE').hexdigest() + '  ' + U.EXE + '\n')
        page = 'https://github.com/x/y/releases/tag/v9.0.0'
        api_json = os.path.join(rel, 'latest.json')
        json.dump({'tag_name': 'v9.0.0', 'html_url': page, 'prerelease': False,
                   'assets': [{'name': U.EXE, 'browser_download_url': exe_src},
                              {'name': U.SUMS, 'browser_download_url': sums}]}, open(api_json, 'w'))
        os.environ['SMB4MM_RELEASE'] = api_json
        r = U.latest()
        assert r == {'version': '9.0.0', 'page': page, 'exe': exe_src, 'sums': sums}, r
        assert U.newer(r, '2.3.2') and not U.newer(r, '9.0.0') and not U.newer(None, '1.0')
        assert U.newer({'version': '2.10.0'}, '2.9.1'), 'numeric, not text, compare'
        open(os.path.join(rel, 'bad.json'), 'w').write('{ broken')
        assert U.latest(os.path.join(rel, 'bad.json')) is None and U.latest(os.path.join(rel, 'nope.json')) is None
        # checksum: good file kept, bad file refused and deleted
        dl = os.path.join(tmp, 'dl'); os.makedirs(dl)
        assert open(U.download(r, dl), 'rb').read() == b'NEW EXE'
        open(sums, 'w').write('0' * 64 + '  ' + U.EXE + '\n')
        try:
            U.download(r, dl); raise AssertionError('mismatch accepted')
        except ModError as e:
            assert 'checksum' in str(e)
        assert not os.path.exists(os.path.join(dl, U.EXE)), 'a refused download must not stay'
        open(sums, 'w').write(hashlib.sha256(b'NEW EXE').hexdigest() + ' *' + U.EXE + '\n')   # binary-mode line
        U.download(r, dl)
        # the real check (https API) never reads local files named by a release
        del os.environ['SMB4MM_RELEASE']
        try:
            U._get(exe_src, 100); raise AssertionError('local file read for an https check')
        except ModError:
            pass
        os.environ['SMB4MM_RELEASE'] = api_json
        # swap + cleanup
        app = os.path.join(tmp, 'app'); os.makedirs(app)
        exe = os.path.join(app, U.EXE); open(exe, 'wb').write(b'OLD EXE')
        new = os.path.join(dl, U.EXE)
        U.swap(new, exe)
        assert open(exe, 'rb').read() == b'NEW EXE' and open(U.old_path(exe), 'rb').read() == b'OLD EXE'
        U.cleanup(exe)
        assert not os.path.exists(U.old_path(exe)) and U.writable(app)
        # the window's API: setting off -> no check; source run -> banner without Update; exe -> swap + restart
        open(exe, 'wb').write(b'OLD EXE')
        home = os.path.join(tmp, 'home')
        api = A.MmApi(home=home, game=None)
        A.save_settings(home, game='C:/somewhere')
        assert api.state()['ok']['check_updates'] is True
        assert api.update_setting(False) == {'ok': None} and api.update_check() == {'ok': None}
        assert A.load_settings(home) == {'game': 'C:/somewhere', 'check_updates': False}, 'settings merge, not replace'
        assert api.state()['ok']['check_updates'] is False
        api.update_setting(True)
        assert api.update_check() == {'ok': {'version': '9.0.0', 'can_install': False}}
        api._exe = None
        assert 'source' in api.update_install()['error']
        restarted = []
        api._exe, api._restart = exe, restarted.append
        assert api.update_check()['ok']['can_install'] is True
        assert api.update_install() == {'ok': True}
        end = time.time() + 20
        while api._busy or not restarted:
            assert time.time() < end, 'update job did not finish'
            time.sleep(0.05)
        assert restarted == [exe] and open(exe, 'rb').read() == b'NEW EXE'
        assert open(U.old_path(exe), 'rb').read() == b'OLD EXE'
        # a bad checksum through the window: error, the program stays as it was, no restart
        open(exe, 'wb').write(b'OLD EXE'); os.remove(U.old_path(exe))
        open(sums, 'w').write('0' * 64 + '  ' + U.EXE + '\n')
        events, restarted[:] = [], []
        api._emit = lambda k, d=None: events.append((k, d))
        api.update_install()
        while not any(k in ('done', 'error') for k, _ in events):
            assert time.time() < end + 20, 'update job did not finish'
            time.sleep(0.05)
        assert [k for k, _ in events][-1] == 'error' and not restarted
        assert open(exe, 'rb').read() == b'OLD EXE' and not os.path.exists(U.old_path(exe))
        # the program's own requests: no token, a generic agent
        src = open(os.path.join(ROOT, 'tools', 'smb4', 'selfupdate.py'), encoding='utf-8').read()
        assert '/releases/latest' in src and 'Authorization' not in src and '"User-Agent": "smb4mm"' in src
    finally:
        if old_env is None:
            os.environ.pop('SMB4MM_RELEASE', None)
        else:
            os.environ['SMB4MM_RELEASE'] = old_env
        shutil.rmtree(tmp, ignore_errors=True)

@test
def mmapi_pack_offer_no_game():
    # 2.0 window (final review): no game folder -> the pack-move offer is simply "nothing to ask", not an error box.
    import shutil, tempfile
    import smb4mm_api as A
    tmp = tempfile.mkdtemp(prefix='mmapi_')
    try:
        api = A.MmApi(home=os.path.join(tmp, 'home'), game=os.path.join(tmp, 'missing'))
        assert api.pack_move_offer() == {'ok': None}, api.pack_move_offer()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def ui_page_busy_from_state():
    # 2.0 window (final review I2): a job that fails very fast can send its 'error' event before the page sets busy;
    # the page must take busy from Python's state on every refresh so it can't stay stuck with all buttons off.
    js = open(os.path.join(ROOT, 'tools', 'ui', 'mm.js'), encoding='utf-8').read()
    body = js[js.index('async function refresh()'):]
    body = body[:body.index('\n}\n')]
    assert 'setBusy(' in body and '.busy' in body, 'refresh() must call setBusy with the state\'s busy flag'

def _texapi_wait(api, events, t=120):
    import time
    end = time.time() + t
    while api._busy or getattr(api, '_saving', False):
        assert time.time() < end, 'job did not finish'
        time.sleep(0.05)
    last = [e for e in events if e[0] in ('done', 'error', 'cancelled')][-1]
    assert last[0] == 'done', last
    return last

@test
def texapi_stadium_flow():
    # 2.1 Texture Tool window (Task 1): park, piece, picture into a panel, undo, blank, save, save again, open the
    # pack, save over it (version + 1), test pattern, photo editor round trip, unsaved-changes questions.
    import json, shutil, tempfile, zipfile
    from smb4 import texturetool as T, edits   # noqa: F401  (user site for PIL)
    from smb4.modmgr import parse_index
    from PIL import Image
    import smb4texture_api as A
    need_game()
    tmp = tempfile.mkdtemp(prefix='texapi_')
    old_env, old_editor = os.environ.get('SMB4_TEXTURE_PACKS'), T.open_in_editor
    os.environ['SMB4_TEXTURE_PACKS'] = os.path.join(tmp, 'packs')
    T.open_in_editor = lambda p: None
    try:
        fake = os.path.join(tmp, 'game', 'D3D12', 'assets'); os.makedirs(fake)
        idx = 'Stadium05.mt.index'
        for rel in [idx] + parse_index(open(os.path.join(smb4paths.ASSETS, idx), 'rb').read()):
            shutil.copyfile(os.path.join(smb4paths.ASSETS, rel), os.path.join(fake, rel))
        api = A.TextureApi(home=os.path.join(tmp, 'home'), game=os.path.join(tmp, 'game'))
        ev = []
        api._emit = lambda k, d=None: ev.append((k, d))
        st = api.state()['ok']
        assert st['game'] and st['mode'] is None and len(st['parks']) == 25 and st['changed'] == [], st
        assert 'ok' in api.load_park('Stadium05')
        _texapi_wait(api, ev)
        pieces = [d for k, d in ev if k == 'pieces'][-1]['pieces']
        assert any(k == 'thumb' and d['url'].startswith('data:image/png') for k, d in ev)
        wall = [p for p in pieces if p['label'] == 'Outfield wall'][0]['key']
        other = [p for p in pieces if p['editable'] and p['key'] != wall][0]['key']
        pc = api.select_piece(wall)['ok']
        assert pc['image'].startswith('data:image/png') and pc['panels'] and not pc['modified'], pc['panels']
        box = [p for p in pc['panels'] if p['visible']][0]['box']
        red = os.path.join(tmp, 'red.png'); Image.new('RGBA', (32, 32), (255, 0, 0, 255)).save(red)
        assert 'error' in api.put_picture(wall, [0, 0, 0, 0], 'fit', red)
        assert api.put_picture(wall, box, 'stretch', red)['ok']['modified']
        cx, cy = box[0] + box[2] // 2, box[1] + box[3] // 2
        assert api._image(wall).getpixel((cx, cy))[:3] == (255, 0, 0)
        assert not api.undo_piece(wall)['ok']['modified']
        assert 'error' in api.undo_piece(wall) and 'error' in api.reset_piece(wall)
        api.put_picture(wall, box, 'stretch', red)
        assert api.select_piece(other)['ok'] and api.blank_piece(other)['ok']['edited'] == 2
        assert api.has_changes()['ok'] is True
        assert api.load_park('Stadium00')['ok']['ask'] == 'drop'
        assert api.set_mode('equipment')['ok']['ask'] == 'drop'
        r = api.save_pack('Mine', 'me', add=False)
        assert r == {'ok': True}, r
        _texapi_wait(api, ev)
        sv = [d for k, d in ev if k == 'saved'][-1]
        assert os.path.isfile(sv['zip']) and sv['name'] == 'Mine' and not sv['added'], sv
        assert api.has_changes()['ok'] is False
        # the photo editor round trip: a save in the editor becomes an undoable change
        work = api.edit_outside(wall)['ok']
        assert os.path.isfile(work)
        im = Image.open(work).convert('RGBA'); im.paste((0, 0, 255, 255), (0, 0, 8, 8)); im.save(work)
        api._poll_editor()
        up = [d for k, d in ev if k == 'piece_updated'][-1]
        assert up['key'] == wall and api._image(wall).getpixel((2, 2))[:3] == (0, 0, 255), up['note']
        assert api.has_changes()['ok'] is True
        api.save_pack('Mine', 'me')
        _texapi_wait(api, ev)
        assert [d for k, d in ev if k == 'saved'][-1]['zip'] == sv['zip'], 'saving again keeps the same file'
        lp = api.list_local_packs()['ok']
        assert [p['name'] for p in lp['packs']] == ['Mine'], lp
        # open it again and save over it: same id, version + 1
        api2 = A.TextureApi(home=os.path.join(tmp, 'home'), game=os.path.join(tmp, 'game'))
        ev2 = []
        api2._emit = lambda k, d=None: ev2.append((k, d))
        api2.open_pack(sv['zip'])
        _texapi_wait(api2, ev2)
        op = [d for k, d in ev2 if k == 'opened'][-1]
        assert op['state']['name'] == 'Mine' and sorted(op['state']['changed']) == sorted([wall, other]), op['state']
        assert api2.has_changes()['ok'] is False
        api2.put_picture(wall, box, 'fit', red)
        api2.save_pack('Mine', 'me')
        _texapi_wait(api2, ev2)
        with zipfile.ZipFile(sv['zip']) as z:
            mj = json.loads(z.read([n for n in z.namelist() if n.endswith('mod.json')][0]))
        assert mj['version'] == '1.0.1' and mj['name'] == 'Mine', mj
        assert len([f for f in os.listdir(os.path.join(tmp, 'packs')) if f.endswith('.zip')]) == 1
        # test pattern: a separate pack, own pack untouched
        api2.test_pattern(wall)
        _texapi_wait(api2, ev2)
        assert [d for k, d in ev2 if k == 'saved'][-1]['zip'].endswith('test pattern.zip')
        # no game: the window still opens; parks are refused with the plain message
        api3 = A.TextureApi(home=os.path.join(tmp, 'home'), game=os.path.join(tmp, 'missing'))
        assert api3.state()['ok']['game'] is None and api3.load_park('Stadium05')['error'] == A.NOT_FOUND
        assert 'error' in api3.open_pack(sv['zip'])
    finally:
        T.open_in_editor = old_editor
        if old_env is None: os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else: os.environ['SMB4_TEXTURE_PACKS'] = old_env
        shutil.rmtree(tmp, ignore_errors=True)


@test
def hud_scoreboard_pieces():
    # 2026-12-16 (S1): score bug count dots + jumbotron screens in the Texture Tool ("Score bug & jumbotron" =
    # StadiumShared, proven in game with lab-hud-debug); small RGBA8 mips no longer padded to 4x4; smb4mm patches
    # single-file archives (Root.mt) and restores them byte-identical.
    import json, shutil, tempfile, zipfile, phyretex, mtarchive
    from smb4 import texturetool as T
    from smb4.modmgr import Manager
    from PIL import Image
    import smb4texture_api as A
    for w, h in ((43, 59), (2, 12), (5, 3)):
        assert len(phyretex.build_mips(Image.new('RGBA', (w, h), (1, 2, 3, 4)), 'RGBA8_SRGB')) == \
            phyretex.mip_chain_size(w, h, 4), (w, h)
    need_game()
    A_ = os.path.join(smb4.GAME, 'D3D12', 'assets')
    tmp = tempfile.mkdtemp(prefix='hud_')
    old_env = os.environ.get('SMB4_TEXTURE_PACKS')
    os.environ['SMB4_TEXTURE_PACKS'] = os.path.join(tmp, 'packs')
    try:
        # 1) single-file archive: texture op into Root.mt, then restore
        fake = os.path.join(tmp, 'assets'); os.makedirs(fake)
        shutil.copyfile(os.path.join(A_, 'Root.mt'), os.path.join(fake, 'Root.mt'))
        pristine = open(os.path.join(fake, 'Root.mt'), 'rb').read()
        asset = 'assets/gui/baseball/scenes/ImageSource/GUI_Block01.png'
        m = os.path.join(tmp, 'm'); os.makedirs(m)
        Image.new('RGBA', (64, 64), (255, 0, 0, 255)).save(os.path.join(m, 'red.png'))
        json.dump({'id': 'root-test', 'name': 't', 'version': '0', 'ops': [
            {'op': 'texture', 'archive': 'Root', 'asset': asset, 'png': 'red.png'}]}, open(os.path.join(m, 'mod.json'), 'w'))
        mm = Manager(home=os.path.join(tmp, 'home'), assets=fake, check_running=False, on_log=lambda s: None)
        mm.enable(mm.add(m)); mm.apply()
        blob = phyretex.inflate(open(os.path.join(fake, 'Root.mt'), 'rb').read())
        (o, n), = [(o, n) for o, n, nm in mtarchive.clusters(blob) if nm == asset]
        t = phyretex.parse(blob[o:o + n])
        assert t['pixels'] == phyretex.from_image(t, os.path.join(m, 'red.png'))
        mm.restore()
        assert open(os.path.join(fake, 'Root.mt'), 'rb').read() == pristine
        # 2) the Texture Tool's score bug set (real game read-only; the pack goes to the temp pack folder)
        assert T.SCOREBOARD in T.PIECE_SETS and T.park_names()[T.SCOREBOARD] == T.SCOREBOARD_NAME
        refs = {r['label']: r for r in T.park_textures(T.SCOREBOARD)}
        dots, bg = refs['Count dots (balls, strikes, outs)'], refs['Jumbotron background (batter vs pitcher)']
        assert (dots['width'], dots['height'], dots['fmt']) == (43, 59, 'RGBA8_SRGB') and (bg['width'], bg['height']) == (960, 540)
        assert all(r['group'] in ('Score bug', 'Player cards', 'Jumbotron', 'Jumbotron shows') for r in refs.values()), refs.keys()
        # S2 (2026-12-17): the bug's bar + score boxes are a picture of their own (GUI_HUD_MatchSummary's BG material)
        sbg = refs['Background (bar and score boxes)']
        assert sbg['asset'].endswith('GUI_HUD_MatchSummaryBG.png') and sbg['editable'], sbg
        assert refs['Pressure meter background']['editable']
        api = A.TextureApi(home=os.path.join(tmp, 'home2'), game=smb4.GAME)
        ev = []
        api._emit = lambda k, d=None: ev.append((k, d))
        assert 'ok' in api.load_park(T.SCOREBOARD)
        _texapi_wait(api, ev)
        assert [d for kk, d in ev if kk == 'pieces'][-1]['pieces'][0]['group'] == 'Score bug', 'score bug listed first'
        k = A.key_of(dots)
        assert api.select_piece(k)['ok']
        top = os.path.join(tmp, 'top.png'); im = Image.new('RGBA', (43, 59), (0, 0, 255, 255))
        im.paste((255, 255, 0, 255), (0, 0, 43, 10)); im.save(top)          # yellow band = the top, as drawn
        assert api.put_picture(k, [0, 0, 43, 59], 'stretch', top)['ok']['modified']
        assert 'error' in api.park3d_start()
        assert api.save_pack('My score bug', 'me', add=False) == {'ok': True}
        _texapi_wait(api, ev)
        z = zipfile.ZipFile([d for kk, d in ev if kk == 'saved'][-1]['zip'])
        mod = json.loads(z.read([f for f in z.namelist() if f.endswith('mod.json')][0]))
        (op,) = mod['ops']
        assert (op['op'], op['archive'], op['asset']) == ('texture', 'StadiumShared', dots['asset']), op
        png = Image.open(z.open([f for f in z.namelist() if f.endswith(op['png'])][0])).convert('RGBA')
        assert png.getpixel((20, 58))[:3] == (255, 255, 0), 'stored upside down (proven in game)'
        assert T.pack_park(mod['ops']) == (T.SCOREBOARD, False)
        # 3) S3 (2026-12-17): the score bug background through the photo-editor round trip, saved the way MS Paint
        # saves (no transparency): the bar's see-through corners must stay see-through.
        old_editor, T.open_in_editor = T.open_in_editor, lambda p: None
        try:
            kb = A.key_of(sbg)
            work = api.edit_outside(kb)['ok']
            im = Image.open(work).convert('RGB')
            im.paste((20, 40, 140), (300, 60, 400, 120)); im.save(work)
            api._poll_editor()
            up = [d for kk, d in ev if kk == 'piece_updated'][-1]
            assert up['key'] == kb, up
            got = api._image(kb)
            assert got.getpixel((350, 90))[:3] == (20, 40, 140), got.getpixel((350, 90))
            assert got.getpixel((0, 0))[3] == T.load_original(sbg).getpixel((0, 0))[3] == 0, 'corner stays clear'
        finally:
            T.open_in_editor = old_editor
        # 4) S4 (2026-12-17): tint colours (inning arrow, pressure meter; proven in game with lab-hud-colours)
        from smb4 import guicolour as GC
        from smb4.modmgr import load_mod
        hud = T._cluster(T.SCOREBOARD, T.HUD_LAYOUT, T.smb4paths.ASSETS)
        new, n = GC.set_colour(hud, 'GUI_HUD_MatchSummary1/Arrow*', 0x00FF00)
        assert len(new) == len(hud) and n == 1
        assert [GC.srgb_hex(r['colour']) for r in GC.meshes(new) if GC.matches(r, 'GUI_HUD_MatchSummary1/ArrowUp')] == ['#00FF00']
        assert sum(GC.matches(r, 'GUI_HUD_MatchSummary1/*GUI_ScoreCountDot2/Mesh') for r in GC.meshes(hud)) == 10
        cols = [r for r in T.park_textures(T.SCOREBOARD) if T.is_colour(r)]
        assert [r['label'] for r in cols] == ['Inning arrow colour', 'Pressure meter colour'], cols
        api3 = A.TextureApi(home=os.path.join(tmp, 'home3'), game=smb4.GAME)
        ev3 = []
        api3._emit = lambda k, d=None: ev3.append((k, d))
        api3.load_park(T.SCOREBOARD)
        _texapi_wait(api3, ev3)
        ka = A.key_of(cols[0])
        p = api3.select_piece(ka)['ok']
        assert p['colour'] == '#FFFFFF', p.get('colour')
        assert api3.set_colour(ka, '#12ab34')['ok']['colour'] == '#12AB34'
        assert 'error' in api3.set_colour(A.key_of(dots), '#000000')
        assert api3.save_pack('Green arrow', 'me', add=False) == {'ok': True}
        _texapi_wait(api3, ev3)
        zp = [d for kk, d in ev3 if kk == 'saved'][-1]['zip']
        z = zipfile.ZipFile(zp)
        mod = json.loads(z.read([f for f in z.namelist() if f.endswith('mod.json')][0]))
        assert mod['ops'] == [{'op': 'gui_colour', 'archive': 'StadiumShared', 'asset': T.HUD_LAYOUT,
                               'node': 'GUI_HUD_MatchSummary1/Arrow*', 'colour': '#12AB34'}], mod['ops']
        rp = T.read_pack(zp)
        assert rp['park'] == T.SCOREBOARD and T.swatch_colour(rp['items'][0]['image']) == 0x12AB34
        from smb4.modmgr import looks_only, is_texture_pack
        mdir = os.path.join(tmp, 'gm'); z.extractall(mdir)
        lm = load_mod(os.path.dirname([os.path.join(mdir, f) for f in z.namelist() if f.endswith('mod.json')][0]))
        assert looks_only(lm) and is_texture_pack(lm)
        # 5) S5 (2026-12-17): player card pieces (in game: card background + number tab on the 'Up to bat' card) and
        #    previews drawn from the layouts (score bug, player card, batter vs pitcher), edits included
        import base64, io
        import numpy as np
        pc = {r['label'] for r in T.park_textures(T.SCOREBOARD) if r['group'] == 'Player cards'}
        assert {'Card background', 'Number tab', 'Card background (legend players)'} <= pc, pc
        assert all(r['container'] == 'StadiumShared' for r in T.park_textures(T.SCOREBOARD) if r['group'] == 'Player cards')
        want = {'Inning arrow colour': 'Score bug', 'Background (bar and score boxes)': 'Score bug',
                'Card background': 'Player card', 'Number tab': 'Player card',
                'Jumbotron background (batter vs pitcher)': 'Batter vs pitcher (jumbotron)'}
        for lab, scene in want.items():
            k = next(k for k, r in api3._by_key.items() if r['label'] == lab)
            assert api3.select_piece(k)['ok'].get('preview') == scene, (lab, api3.select_piece(k))
        ka = next(k for k, r in api3._by_key.items() if r['label'] == 'Inning arrow colour')
        def shot(k):
            u = api3.preview(k)['ok']['image']
            return Image.open(io.BytesIO(base64.b64decode(u.split(',', 1)[1]))).convert('RGB')
        base = shot(ka)
        assert base.size[0] == 900 and 100 < base.size[1] < 200, base.size
        api3.set_colour(ka, '#FF0000')
        red = np.asarray(shot(ka)).astype(int)
        assert ((red[..., 0] > 200) & (red[..., 1] < 60)).sum() > 50 and not ((np.asarray(base)[..., 0] > 200) & (np.asarray(base)[..., 1] < 60)).any()
        kj = next(k for k, r in api3._by_key.items() if r['label'] == 'Jumbotron background (batter vs pitcher)')
        assert shot(kj).size[0] == 960
        assert api3.preview(next(k for k, r in api3._by_key.items() if r['group'] == 'Jumbotron shows'))['ok'] is None
    finally:
        if old_env is None: os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else: os.environ['SMB4_TEXTURE_PACKS'] = old_env
        shutil.rmtree(tmp, ignore_errors=True)


@test
def texapi_equipment_flow():
    # 2.1 Texture Tool window (Task 2): equipment tab, gear grid + tiles, a piece painted in the photo editor, the
    # preview, male/female, save, open the pack again. Reads the game's gear pictures; packs go to a temp folder.
    import shutil, tempfile
    from smb4 import gear, texturetool as T, edits   # noqa: F401  (user site for PIL)
    import smb4texture_api as A
    need_game()
    tmp = tempfile.mkdtemp(prefix='texapi_gear_')
    old_env, old_editor = os.environ.get('SMB4_TEXTURE_PACKS'), T.open_in_editor
    os.environ['SMB4_TEXTURE_PACKS'] = os.path.join(tmp, 'packs')
    T.open_in_editor = lambda p: None
    try:
        game = os.path.dirname(os.path.dirname(smb4paths.ASSETS))
        api = A.TextureApi(home=os.path.join(tmp, 'home'), game=game)
        ev = []
        api._emit = lambda k, d=None: ev.append((k, d))
        assert 'error' in api.list_gear() and 'error' in api.select_gear('chest_protector')
        assert api.set_mode('equipment')['ok']['mode'] == 'equipment'
        groups = api.list_gear()['ok']
        assert sum(len(g['items']) for g in groups) == len(gear.GEAR), groups
        _texapi_wait(api, ev)
        assert len([1 for k, d in ev if k == 'thumb']) == len(gear.GEAR)
        k = 'chest_protector'
        pc = api.select_gear(k)['ok']
        assert pc['preview'].startswith('data:image/png') and pc['hint'] and [z['colour'] for z in pc['zones']][0] == 'red'
        assert 'error' in api.put_picture(k, [0, 0, 4, 4], 'fit', __file__) and 'error' in api.blank_piece(k)
        g3 = api.gear3d(k)['ok']                                  # the 3D tab: shapes once, then only the picture
        assert g3['image'].startswith('data:image/png') and len(g3['places']) == 1 and g3['body']['tri'], g3.keys()
        assert set(api.gear3d(k, False)['ok']) == {'key', 'image'} and 'error' in api.gear3d('nope')
        before3d = g3['image']
        work = api.edit_outside(k)['ok']
        from PIL import Image
        im = Image.open(work).convert('RGBA'); w, h = im.size
        im.paste((255, 0, 0, 255), (w // 4, h // 4, w // 2, h // 2)); im.save(work)
        api._poll_editor()
        up = [d for kk, d in ev if kk == 'piece_updated'][-1]
        assert up['key'] == k and api.select_gear(k)['ok']['modified'], up
        assert api.gear3d(k, False)['ok']['image'] != before3d    # painted: the 3D picture follows
        assert api.gear3d('ball')['ok']['body'] is None
        two = [g['key'] for g in gear.GEAR if g['guides'] == 2]
        if two:
            assert api.select_gear(two[0], 1)['ok']['which'] == 1
        r = api.save_pack('My gear', 'me')
        assert r == {'ok': True}, r
        _texapi_wait(api, ev)
        sv = [d for kk, d in ev if kk == 'saved'][-1]
        assert os.path.isfile(sv['zip']), sv
        api2 = A.TextureApi(home=os.path.join(tmp, 'home'), game=game)
        ev2 = []
        api2._emit = lambda kk, d=None: ev2.append((kk, d))
        api2.open_pack(sv['zip'])
        _texapi_wait(api2, ev2)
        op = [d for kk, d in ev2 if kk == 'opened'][-1]
        assert op['state']['mode'] == 'equipment' and op['state']['changed'] == [k] and op['select'] == k, op
        assert api2.select_gear(k)['ok']['modified'] and api2.has_changes()['ok'] is False
        assert api2.undo_piece(k)['ok']['modified'] is False and api2.has_changes()['ok'] is True
    finally:
        T.open_in_editor = old_editor
        if old_env is None: os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else: os.environ['SMB4_TEXTURE_PACKS'] = old_env
        shutil.rmtree(tmp, ignore_errors=True)

def _fake_league(folder, name='Test League', extra=(), players=None):
    """A league save with made-up teams: Reds (home + away, away sleeveless), Blues (home = Reds' home, alternate 1)."""
    import sqlite3, zlib
    os.makedirs(folder, exist_ok=True)
    c = sqlite3.connect(':memory:')
    c.executescript('create table t_leagues(name text); create table t_teams(GUID blob, teamName text);'
                    'create table t_team_local_ids(localID integer, GUID blob);'
                    'create table t_team_attributes(teamLocalID, optionKey, optionValueInt, colorKey, optionType);'
                    'create table t_baseball_players(GUID blob, teamGUID blob);'
                    'create table t_baseball_player_local_ids(localID integer, GUID blob);'
                    'create table t_baseball_player_options(baseballPlayerLocalID, optionKey, optionValue);')
    for k, (team, o) in enumerate([(t, o) for t, os_ in (players or {}).items() for o in os_], 1):     # {team 1..: [{key: value}]}
        c.execute('insert into t_baseball_players values(?, ?)', (bytes([100 + k] * 16), bytes([team] * 16)))
        c.execute('insert into t_baseball_player_local_ids values(?, ?)', (k, bytes([100 + k] * 16)))
        c.executemany('insert into t_baseball_player_options values(?, ?, ?)', [(k, a, v) for a, v in o.items()])
    c.execute('insert into t_leagues values(?)', (name,))
    rows = [('Reds', {23: 4, 33: 1, 34: 2, 77: 4, 80: 1, 81: 2, 76: 1}), ('Blues', {23: 4, 33: 1, 34: 2, 35: 0, 116: 8, 117: 3}), *extra]
    for i, (team, opts) in enumerate(rows, 1):
        c.execute('insert into t_teams values(?, ?)', (bytes([i] * 16), team))
        c.execute('insert into t_team_local_ids values(?, ?)', (i, bytes([i] * 16)))
        c.executemany('insert into t_team_attributes values(?, ?, ?, null, 0)', [(i, k, v) for k, v in opts.items()])
        c.executemany('insert into t_team_attributes values(?, null, ?, ?, 3)',       # colours as the game stores them: ARGB, linear, signed
                      [(i, v - (1 << 32), k) for k, v in enumerate((0xFFFFFFFF, 0xFF001938, 0xFFFF7D00, 0xFFFFFFFF, 0xFF363636))])
    c.commit()
    p = os.path.join(folder, f'league-{name}.sav')
    with open(p, 'wb') as f:
        f.write(zlib.compress(c.serialize(), 1))
    return p

@test
def teams_from_saves():
    # Teams and uniforms from a league save (G3 2026-12-21): home / away / alternates, the look-alike warnings, a file
    # that isn't a league is left out, and reading changes nothing on disk.
    import tempfile
    from smb4 import teams
    with tempfile.TemporaryDirectory() as tmp:
        p = _fake_league(tmp)
        open(os.path.join(tmp, 'league-broken.sav'), 'wb').write(b'nope')
        before = (os.listdir(tmp), open(p, 'rb').read(), os.stat(p).st_mtime_ns)
        lg = teams.read(tmp)
        assert before == (os.listdir(tmp), open(p, 'rb').read(), os.stat(p).st_mtime_ns)
        assert [g['name'] for g in lg] == ['Test League'] and teams.read(os.path.join(tmp, 'none')) == []
        blues, reds = lg[0]['teams']
        assert [u['name'] for u in reds['uniforms']] == ['Home', 'Away'] and [u['name'] for u in blues['uniforms']] == ['Home', 'Alternate 1']
        assert reds['uniforms'][1] == {'name': 'Away', 'sleeveless': True,
                                       'values': dict(JerseyStyle=4, PantPattern=0, SockPattern=1, Stirrups=2)}
        t = lambda team, i, **kw: dict({'league': lg[0]['id'], 'team_id': team['id'], 'team': team['name'],
                                        'uniforms': [team['uniforms'][i]]}, **kw)
        w = teams.warnings(lg, t(reds, 0))
        assert len(w) == 1 and 'Blues (Home)' in w[0], w
        assert teams.warnings(lg, t(blues, 1), True) == [] and 'sleeveless' in teams.warnings(lg, t(reds, 1), True)[0]
        assert 'not in your leagues' in teams.warnings(lg, t(reds, 1, team_id=None, league=None))[0]
        _fake_league(tmp, 'Another', [('Golds', {23: 4, 79: 0, 80: 1, 81: 2, 33: 0, 34: 1, 35: 2})])
        lg = teams.read(tmp)
        w = teams.warnings(lg, dict(t(reds, 1), league=lg[1]['id']))
        assert len(w) == 1 and 'other leagues' in w[0] and 'Golds (Home)' in w[0], w
        # same uniform, another home park or name font = another team to the game (in game 2026-12-22); a pack from 2.11.0
        # knows the uniform alone: it warns, and opening it in the Texture Tool gives it the rest
        same = {23: 4, 33: 1, 34: 2, 35: 0, 86: 7, 94: 3, 96: 1, 2: 20, 108: 14, 110: 28}
        two = os.path.join(tmp, 'two'); os.makedirs(two)
        _fake_league(two, 'Clash', [('Muggers', {**same, 116: 17}), ('Platypi', {**same, 2: 2}), ('Boomers', {**same, 86: 0}), ('Twins', same)])
        cl = teams.read(two)
        mug = next(x for x in cl[0]['teams'] if x['name'] == 'Muggers')
        assert mug['uniforms'][0]['values'] == dict(
            JerseyStyle=4, PantPattern=1, SockPattern=2, Stirrups=0, JerseyLabelFont=7, JerseyLabelOutlineStyle=3,
            FrontNumberLoc=1, HomePark=20, AudioStrikeout=14, AudioCrossingHome=28)
        mt = {'league': cl[0]['id'], 'team_id': mug['id'], 'team': 'Muggers', 'uniforms': [mug['uniforms'][0]]}
        assert [u['sleeveless'] for u in mug['uniforms']] == [False, True]          # style 17 = a vest (in game 2026-12-22)
        w = teams.warnings(cl, mt)
        assert len(w) == 1 and 'Twins (Home)' in w[0] and 'Platypi' not in w[0] and 'Boomers' not in w[0], w
        old = {'name': 'Home', 'values': {k: mug['uniforms'][0]['values'][k] for k in ('JerseyStyle', 'PantPattern', 'SockPattern', 'Stirrups')}}
        w = teams.warnings(cl, dict(mt, uniforms=[old]))
        assert 'Platypi (Home)' in w[0] and 'Boomers (Home)' in w[0], w
        import smb4texture_api as TA
        api = TA.TextureApi.__new__(TA.TextureApi)
        api._teams = lambda: cl
        got = api._find_team({'team': 'Muggers', 'uniforms': [old]})
        assert got['team_id'] == mug['id'] and got['uniforms'][0]['values'] == mug['uniforms'][0]['values'], got
        assert api._find_team({'team': 'Muggers', 'uniforms': [dict(old, name='Away')]})['team_id'] is None
        import shutil
        shutil.copyfile(p, os.path.join(tmp, 'league-copy.sav'))           # a franchise copy adds nothing ...
        assert [g['name'] for g in teams.read(tmp)] == ['Another', 'Test League']
        os.replace(_fake_league(tmp, 'Another', [('Greens', {23: 1})]), os.path.join(tmp, 'league-other.sav'))
        shutil.copyfile(_fake_league(tmp, 'Another'), os.path.join(tmp, 'league-x.sav'))
        assert [g['name'] for g in teams.read(tmp)] == ['Another', 'Another (2)', 'Test League']     # ... a changed one is numbered

@test
def teams_tell_apart():
    # Look-alike uniforms of a team (GS10 2026-12-23): advice for every one, all different from each other afterwards; hidden
    # sock stripes only where they can't be seen; the warning names the uniform and what to do.
    from smb4 import teams as T
    v = lambda **k: {**dict(JerseyStyle=0, PantPattern=0, SockPattern=0, Stirrups=1, JerseyLabelFont=7, JerseyLabelOutlineStyle=3), **k}
    team = lambda *vs: [{'name': n, 'values': x, 'sleeveless': False} for n, x in zip(T.SLOTS, vs)]
    got = T.tell_apart(team(v(), v(), v(), v()), ['Away', 'Alternate 1', 'Alternate 2'])
    assert [x.split(' with')[0] for x in got.values()] == ['Stripes 1', 'Stripes 2', 'Stripes 3'] and 'stirrup colour' in got['Away'], got
    assert 'sock colour' in T.tell_apart(team(v(Stirrups=0), v(Stirrups=0)), ['Away'])['Away']
    for x, start in ((v(Stirrups=2), 'Text Outline Style 5'), (v(SockPattern=2), 'Text Outline Style 5'), (v(SockPattern=2, PantPattern=3), 'Pants 5')):
        assert T.tell_apart(team(x, x), ['Away'])['Away'].startswith(start)
    eight = team(*[v()] * 8)
    got = T.tell_apart(eight, list(T.SLOTS)[1:])
    assert None not in got.values() and len(set(got.values())) == 7, got
    assert T.tell_apart(team(*[v(SockPattern=2)] * 3), ['Away', 'Alternate 1'])['Alternate 1'] is None       # one way only: says "any small change"
    lg = [{'id': 'l', 'name': 'L', 'teams': [{'id': 't', 'name': 'Reds', 'uniforms': team(v(), v(), v(JerseyStyle=4))}]}]
    w = T.warnings(lg, {'league': 'l', 'team_id': 't', 'team': 'Reds', 'uniforms': eight[:1]})
    assert len(w) == 1 and w[0].splitlines()[1].startswith('Away: Stripes 1 with') and 'Alternate 1' not in w[0], w

@test
def sleeve_records_round_trip():
    # A sleeve logo record -> sleeve_logo ops -> the same record: both sleeves mirrored, several uniforms, a single
    # sleeve, look-alike uniforms written once; hand-made ops that don't pair up become one logo per sleeve.
    from smb4 import sleeves as SL
    uni = lambda i: dict(JerseyStyle=i, PantPattern=0, SockPattern=0, Stirrups=0)
    rec = lambda **k: dict(dict(size=.12, up=.01, front=.02, turn=15.0, sides=['left', 'right'],
                                target={'team': 'Reds', 'uniforms': [{'name': 'Home', 'values': uni(1)}, {'name': 'Away', 'values': uni(2)}]}), **k)
    a, b = rec(), rec(sides=['right'], front=-.03, turn=0.0)
    ops = SL.ops(a, 'a.png') + SL.ops(b, 'b.png')
    assert len(ops) == 6 and [(o['side'], o['across'], o['turn']) for o in ops[:2]] == [('left', -.02, 15.0), ('right', .02, -15.0)]
    back = SL.records(ops, lambda p: p)
    assert back == [dict(a, n=1, picture='a.png'), dict(b, n=2, picture='b.png')], back
    twins = rec(target={'team': 'Reds', 'uniforms': [{'name': 'Home', 'values': uni(1)}, {'name': 'Alternate 1', 'values': uni(1)}]})
    assert len(SL.ops(twins, 'a.png')) == 2
    odd = [dict(op='sleeve_logo', side=s, png='x.png', uniform=uni(3), up=u) for s, u in (('left', 0), ('right', .05))]
    assert [(r['sides'], r['up'], r['size'], r['target']['team']) for r in SL.records(odd, lambda p: p)] == \
        [(['left'], 0, SL.LOGO, 'One team'), (['right'], .05, SL.LOGO, 'One team')]

@test
def gear_look_records():
    # A gear look -> its ops -> the same look; a player's look always writes both ops (it keeps the team's off them);
    # broken ops in a pack from somewhere else are refused when it is loaded.
    import json, tempfile
    from smb4 import gearlook as GL, gearshape as GS
    from smb4.modmgr import ModError, is_texture_pack, load_mod, looks_only
    assert {k: {x for x, _, _ in p['parts']} for k, p in GL.PIECES.items()} == {k: set(p['parts']) for k, p in GS.PIECES.items()}
    for k, p in GL.PIECES.items():
        for s, _ in p['styles']:
            assert s == 'game' or GS.files(k, s)
    uni = lambda i: dict(JerseyStyle=i, PantPattern=0, SockPattern=0, Stirrups=0, HomePark=2)
    who = lambda head, sex=0: {'name': 'Al', 'values': dict({c: 1 for c in GL.WHO}, Gender=sex, HeadShape=head)}
    team = {'team': 'Reds', 'uniforms': [{'name': 'Home', 'values': uni(1)}, {'name': 'Away', 'values': uni(2)}], 'player': None}
    a = {'n': 1, 'piece': 'catcher_mask', 'style': 'hockey', 'colours': {'cap': '#FF6A00', 'plate': '#00D0FF'}, 'target': team}
    b = {'n': 2, 'piece': 'catcher_mask', 'style': 'game', 'colours': {}, 'target': dict(team, player=who(3))}
    c = {'n': 3, 'piece': 'elbow_guard', 'style': 'game', 'colours': {'base': '#112233'}, 'target': team}
    ops = [o for r in (a, b, c) for o in GL.ops(r)]
    assert [len(GL.ops(r)) for r in (a, b, c)] == [4, 4, 2] and GL.records(ops) == [a, b, c], GL.records(ops)
    assert GL.ops(dict(a, style='game'))[0]['colours'] == {'cap': '#FF6A00'}          # no back plate on the game's own mask
    assert GL.problem(a) is GL.problem(b, [a]) is GL.problem(b) is None and 'pick a colour' in GL.problem(dict(b, piece='chest_protector'))
    assert 'special' in GL.problem(dict(b, style='hockey', target=dict(team, player=who(40)))) and GL.head(who(3, 1)) == 'Head_Female_04'
    assert GL.head(who(12, 1)) is None and GL.head(who(31)) == 'Head_Male_32'
    with tempfile.TemporaryDirectory() as tmp:
        def mod(o):
            json.dump({'id': 'x', 'name': 'x', 'version': '1', 'ops': o}, open(os.path.join(tmp, 'mod.json'), 'w'))
            return load_mod(tmp)
        assert is_texture_pack(mod(ops)) and looks_only(mod(ops))
        for bad in (dict(ops[0], style='../x'), dict(ops[0], piece='hat'), dict(ops[0], piece=['a']), dict(ops[-1], colours=['base']),
                    dict(ops[-1], colours={'base': 'red'}), dict(ops[-1], colours={'cage': '#112233'}), dict(ops[-1], colours={'base': 3})):
            try:
                mod([bad])
            except ModError:
                continue
            assert False, bad


@test
def texapi_gear_looks():
    # The gear look pages: players from the saves, a team's look and one player's next to it, what stops a save, 3D of every
    # piece and shape, the pack saved, opened again and applied on a copy with the player's look off the team's.
    import json, shutil, tempfile
    from smb4 import gearlook as GL, packs, teams
    from smb4.modmgr import load_mod
    import smb4texture_api as A
    need_game()
    tmp = tempfile.mkdtemp(prefix='texapi_look_')
    env = {k: os.environ.get(k) for k in ('SMB4_TEXTURE_PACKS', 'SMB4_SAVES')}
    os.environ['SMB4_TEXTURE_PACKS'], os.environ['SMB4_SAVES'] = os.path.join(tmp, 'packs'), os.path.join(tmp, 'saves')
    P = lambda first, pos, n=0, **k: {66: first, 67: 'Test', 54: pos, 20: n, 0: 0, 12: 4, 15: 2, 16: 0, 14: 0, 22: 4, 4: 1, 5: 1, **{int(a[1:]): v for a, v in k.items()}}
    save = _fake_league(os.path.join(tmp, 'saves'), players={1: [P('Bo', 3), P('Cy', 2, 15, k12=5), P('Di', 2, 1, k0=1, k12=2), P('Ed', 4, k12=40), P('Bob', 5, k25=1)]})
    lid, reds = os.path.basename(save), (bytes([1]) * 16).hex()
    def make():
        api, ev = A.TextureApi(home=os.path.join(tmp, 'home'), game=os.path.dirname(os.path.dirname(smb4paths.ASSETS))), []
        api._emit = lambda k, d=None: ev.append((k, d))
        return api, ev
    look = lambda r, n: next(x for x in r['ok']['looks'] if x['n'] == n)
    try:
        before = open(save, 'rb').read()
        assert [(p['name'], p['number'], p['guards']) for p in teams.players(lid, reds)] == [
            ('Cy Test', '14', []), ('Di Test', '0', []), ('Bo Test', '00', []), ('Ed Test', '00', []), ('Bob Test', '00', ['elbow_guard'])]
        assert teams.players('league-none.sav', reds) == [] == teams.players('../x', reds) == teams.players(lid, 'zz') and open(save, 'rb').read() == before
        api, ev = make()
        assert 'error' in api.add_look()
        api.set_mode('equipment')
        r = look(api.add_look(), 1)
        assert r['style'] == 'hockey' and r['target'] is None and 'plate' in [p['id'] for p in r['parts']]
        assert 'pick the team' in api.save_pack('Looks')['error']
        assert look(api.update_look(1, {'colours': {'cap': '#ff6a00'}}), 1)['colours'] == {'cap': '#FF6A00'}
        for bad in ({'style': 'x'}, {'colours': {'cap': 'red'}}, {'colours': {'hat': '#112233'}}):
            assert 'error' in api.update_look(1, bad), bad
        assert 'error' in api.set_look_player(1, 'x')
        api.set_look_team(1, lid, reds, ['Home'])
        ids = {p['name'].split()[0]: p['id'] for p in api.list_players(lid, reds)['ok']}
        # a second look starts with the same team; one player of it
        r = look(api.add_look(), 2)
        assert r['target']['team'] == 'Reds' and r['target']['player'] is None
        n0 = len(ev)
        api.save_pack('Looks')
        try:
            _texapi_wait(api, ev); assert False, 'saved'
        except AssertionError:
            assert any(k == 'error' and 'two looks' in d for k, d in ev[n0:]), ev[n0:]
        r = look(api.set_look_player(2, ids['Cy']), 2)
        assert r['target']['player'] == {'id': ids['Cy'], 'name': 'Cy Test'} and r['target']['warn'] == [], r['target']
        assert 'special' in (api.set_look_player(2, ids['Ed']) and api.save_pack('Looks')['error'])
        api.undo_look()
        api.update_look(2, {'style': 'game'})
        api.update_look(2, {'colours': {'cage': '#00FF40'}})
        # guards: the two who look alike, and one who wears none
        api.add_look('elbow_guard'); api.update_look(3, {'colours': {'base': '#112233'}, 'style': 'game'})
        w = look(api.set_look_player(3, ids['Bo']), 3)['target']['warn']
        assert len(w) == 1 and 'Bob Test' in w[0], w
        w = look(api.set_look_player(3, ids['Cy']), 3)['target']['warn']
        assert len(w) == 1 and 'wears no elbow guard' in w[0], w
        assert [x['n'] for x in api.remove_look(3)['ok']['looks']] == [1, 2] and len(api.undo_look()['ok']['looks']) == 3
        api.remove_look(3)
        # 3D: every piece and shape draws, a tried colour changes nothing
        pics = set()
        for k, p in GL.PIECES.items():
            n = max(x['n'] for x in api.add_look(k)['ok']['looks'])
            for s, _ in p['styles']:
                api.update_look(n, {'style': s})
                d = api.look3d(n)['ok']
                assert d['places'] and all(x['tri'] and x['uv'] for x in d['places']) and d['body']['tri'], (k, s)
                rough = next(x for x in api.state()['ok']['looks'] if x['n'] == n)['rough']     # a finish changes no picture
                assert bool(rough) == (k == 'batting_helmet'), (k, rough)
                pics.add((d['image'], d['places'][0]['pos'], rough))
            api.remove_look(n)
        assert len(pics) == sum(len(p['styles']) for p in GL.PIECES.values())
        api.set_look_player(1, ids['Di']); a = api.look3d(1)['ok']['places'][0]['pos']; api.undo_look()
        assert a != api.look3d(1)['ok']['places'][0]['pos'], "the player's own head"
        tried = api.look3d(1, False, {'colours': {'cap': '#00FF00'}})['ok']
        assert set(tried) == {'image'} and tried['image'] != api.look3d(1, False)['ok']['image'] and api._looks[0]['colours'] == {'cap': '#FF6A00'}
        # saved and opened again
        assert api.has_changes()['ok'] and api.save_pack('Looks', 'me') == {'ok': True}
        _texapi_wait(api, ev)
        sv = [d for k, d in ev if k == 'saved'][-1]
        assert not sv['warn'] and not api.has_changes()['ok'], sv
        m = load_mod(packs.extract(sv['zip'], os.path.join(tmp, 'x')))
        assert [(o['op'], o.get('player')) for o in m['ops']] == [('gear_style', None), ('gear_colour', None), ('gear_style', 'Cy Test'), ('gear_colour', 'Cy Test')]
        api2, ev2 = make()
        api2.open_pack(sv['zip']); _texapi_wait(api2, ev2)
        op = [d for k, d in ev2 if k == 'opened'][-1]
        assert op['look'] == 1 and not api2.has_changes()['ok']
        bare = lambda api: [dict(x, target=dict(x['target'], player=x['target']['player'] and x['target']['player']['name'])) for x in api.state()['ok']['looks']]
        assert bare(api2) == bare(api), (bare(api2), bare(api))
    finally:
        for k, v in env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        shutil.rmtree(tmp, ignore_errors=True)


@test
def texapi_team_gear_and_sleeves():
    # G3 (2026-12-21): the Equipment Pack page. A piece for one team next to the one for everyone (moved / copied
    # paint, team from the saves), sleeve logos (add, numbers, 3D on every body, undo), what stops a save, the saved
    # ops, a texture pack that is not looks-only, the pack opened again, and applied + restored on a copy.
    import json, shutil, tempfile
    from smb4 import gear, packs, sleeves as SL, texturetool as T, edits   # noqa: F401  (user site for PIL)
    from smb4.modmgr import Manager, looks_only, is_texture_pack, load_mod, parse_index
    import smb4texture_api as A
    from PIL import Image
    need_game()
    tmp = tempfile.mkdtemp(prefix='texapi_team_')
    env = {k: os.environ.get(k) for k in ('SMB4_TEXTURE_PACKS', 'SMB4_SAVES')}
    os.environ['SMB4_TEXTURE_PACKS'], os.environ['SMB4_SAVES'] = os.path.join(tmp, 'packs'), os.path.join(tmp, 'saves')
    old_editor, T.open_in_editor = T.open_in_editor, lambda p: None
    lid = os.path.basename(_fake_league(os.path.join(tmp, 'saves')))
    reds, blues = (bytes([i] * 16).hex() for i in (1, 2))
    def make():
        api, ev = A.TextureApi(home=os.path.join(tmp, 'home'), game=os.path.dirname(os.path.dirname(smb4paths.ASSETS))), []
        api._emit = lambda k, d=None: ev.append((k, d))
        return api, ev
    def refused():
        try:
            _texapi_wait(api, ev)
        except AssertionError:
            return
        assert False, 'saved'
    def paint(api, k, colour):
        work = api.edit_outside(k)['ok']
        im = Image.open(work).convert('RGBA'); w, h = im.size
        im.paste(colour, (w // 4, h // 4, w // 2, h // 2)); im.save(work)
        os.utime(work, ns=(time.time_ns(), time.time_ns() + 10**9))
        api._poll_editor()
    try:
        api, ev = make()
        api.set_mode('equipment')
        assert [t['name'] for t in api.list_teams()['ok'][0]['teams']] == ['Blues', 'Reds']
        # one team: the paint moves there, a second version keeps its own
        k = 'chest_protector'
        pc = api.select_gear(k)['ok']
        assert pc['target'] is None and [v['key'] for v in pc['versions']] == [k]
        paint(api, k, (255, 0, 0, 255))
        assert api.gear_for_team(k)['ok']['ask'] == 'paint'
        v = api.gear_for_team(k, 'move')['ok']
        assert v['key'] == k + '@1' and v['modified'] and v['target'] is None and not api.select_gear(k)['ok']['modified']
        assert 'pick the team' in api.save_pack('x')['error']
        v = api.set_gear_team(k + '@1', lid, reds, ['Home', 'Away'])['ok']
        assert v['label'] == 'Chest protector - Reds' and 'Blues (Home)' in v['target']['warn'][0], v['target']
        assert api.gear_for_team(k + '@1', 'copy')['ok']['key'] == k + '@2'
        api.set_gear_team(k + '@2', lid, blues, ['Home'])
        paint(api, k + '@2', (0, 255, 0, 255))
        assert 'error' in api.gear_for_team('ball') and 'error' in api.select_gear(k + '@9') and 'error' in api.set_gear_team(k, lid, reds, ['Home'])
        # Blues' home looks like Reds' home to the game: two versions for one uniform can't be saved
        n0 = len(ev)
        assert api.save_pack('Team pack') == {'ok': True}
        refused()
        assert any(kk == 'error' and 'two versions of the chest protector' in d for kk, d in ev[n0:]), ev[n0:]
        api.set_gear_team(k + '@2', lid, blues, ['Alternate 1'])
        g = 'batting_glove_01'                               # a style piece with flatten steps, everyone + one team
        api.select_gear(g); paint(api, g, (0, 0, 255, 255))
        api.gear_for_team(g, 'copy'); api.set_gear_team(g + '@1', lid, reds, ['Away'])
        # sleeve logos
        png = os.path.join(tmp, 'logo.png')
        im = Image.new('RGBA', (300, 200), (0, 0, 0, 0)); im.paste((200, 30, 30, 255), (50, 50, 250, 150)); im.save(png)
        st = api.add_sleeve(png)['ok']
        s = st['sleeves'][0]
        assert (s['n'], s['sides'], s['size'], s['target']) == (1, ['left', 'right'], SL.LOGO, None)
        assert api._slv[0]['picture'].size == (200, 100), 'see-through edges are cut off'
        blank = os.path.join(tmp, 'blank.png'); Image.new('RGBA', (9, 9), (0, 0, 0, 0)).save(blank)
        assert 'see-through' in api.add_sleeve(blank)['error'] and "Can't use" in api.add_sleeve(__file__)['error']
        assert 'pick the team' in api.save_pack('Team pack')['error']
        assert 'sleeveless' in ' '.join(api.set_sleeve_team(1, lid, reds, ['Home', 'Away'])['ok']['sleeves'][0]['target']['warn'])
        assert 'tick at least one' in (api.set_sleeve_team(1, lid, reds, []) and api.save_pack('Team pack')['error'])
        api.undo_sleeve()
        for bad in ({'size': 5}, {'up': float('nan')}, {'turn': 'x'}, {'sides': []}):
            assert 'error' in api.update_sleeve(1, bad), bad
        s = api.update_sleeve(1, {'size': .12, 'front': .02, 'turn': 10})['ok']['sleeves'][0]
        assert (s['size'], s['front'], s['turn'], s['up']) == (.12, .02, 10, 0)
        seen = set()
        for body in SL.BODIES:
            d = api.sleeve3d(1, body)['ok']
            assert len(d['places']) == 3 and d['body']['tri'] and all(p['tri'] for p in d['places'])
            seen.add(d['image'])
        assert len(seen) == 7 and 'error' in api.sleeve3d(1, 'Robot') and 'error' in api.sleeve3d(9, SL.BODIES[0])
        tried = api.sleeve3d(1, SL.BODIES[0], False, {'size': .2})['ok']
        assert set(tried) == {'image'} and tried['image'] not in seen and api._slv[0]['size'] == .12
        api.add_sleeve(png); api.update_sleeve(2, {'sides': ['right']}); api.set_sleeve_team(2, lid, blues, ['Home'])
        n0 = len(ev)
        api.save_pack('Team pack'); refused()
        assert any(kk == 'error' and 'two logos on the right sleeve' in d for kk, d in ev[n0:]), ev[n0:]
        api.set_sleeve_team(2, lid, blues, ['Alternate 1'])
        assert api.has_changes()['ok'] and api.save_pack('Team pack', 'me') == {'ok': True}
        _texapi_wait(api, ev)
        sv = [d for kk, d in ev if kk == 'saved'][-1]
        assert not sv['warn'] and not api.has_changes()['ok'], sv
        # the pack: a texture pack for the folder and the Packs window, looks-only
        folder = packs.extract(sv['zip'], os.path.join(tmp, 'x'))
        m = load_mod(folder)
        assert is_texture_pack(m) and looks_only(m)
        kinds = [(o['op'], o.get('team')) for o in m['ops']]
        assert kinds.count(('sleeve_logo', 'Reds')) == 4 and kinds.count(('sleeve_logo', 'Blues')) == 1
        chest = [o for o in m['ops'] if 'ChestProtector' in o.get('path', '')]
        assert {o['op'] for o in chest} == {'team_picture'} and {(o['team'], o['wears']) for o in chest} == \
            {('Reds', 'Home'), ('Reds', 'Away'), ('Blues', 'Alternate 1')}
        assert {o['op'] for o in m['ops'] if 'Glove' in o.get('path', '')} == {'loose', 'team_picture'}
        assert [r['file'] for r in packs.scan() if r['ok']] == [sv['zip']]
        # open it again: same pieces, teams, numbers
        api2, ev2 = make()
        api2.open_pack(sv['zip']); _texapi_wait(api2, ev2)
        op = [d for kk, d in ev2 if kk == 'opened'][-1]
        assert set(op['state']['changed']) == {k + '@1', k + '@2', g, g + '@1'}, op['state']['changed']
        got = {(r['target']['team'], tuple(r['target']['uniforms']), tuple(r['sides']), r['size'], r['front'], r['turn'], r['target']['team_id'])
               for r in op['state']['sleeves']}
        assert got == {('Reds', ('Home', 'Away'), ('left', 'right'), .12, .02, 10.0, reds),
                       ('Blues', ('Alternate 1',), ('right',), SL.LOGO, 0.0, 0.0, blues)}, got
        labels = {api2.select_gear(x)['ok']['label'] for x in (k + '@1', k + '@2', g + '@1')}
        assert labels == {'Chest protector - Reds', 'Chest protector - Blues', 'Batting glove style 1 - Reds'}, labels
        assert api2.has_changes()['ok'] is False
        api2.remove_sleeve(1); assert api2.has_changes()['ok'] and api2.undo_sleeve()['ok'] and not api2.has_changes()['ok']
        # installs through smb4mm and comes off byte-identical
        fake, real = os.path.join(tmp, 'assets'), smb4paths.ASSETS
        rels = {o['path'] for o in m['ops'] if 'path' in o} | {'characters/baseball/Heads/maps/Head_Male_InnerMouth.png.mt.stream',
                                                               'FrontEndShared.mt.index'}
        rels |= set(parse_index(open(os.path.join(real, 'FrontEndShared.mt.index'), 'rb').read()))
        from smb4.gearuv import BODY
        rels |= {BODY + f for f in os.listdir(os.path.join(real, BODY))
                 if 'Jersey_Classic' in f}
        rels |= {f for f in os.listdir(real) if f.startswith('StaticAssetsCharacterShared.')}    # some jerseys are in here
        for rel in rels:
            os.makedirs(os.path.dirname(os.path.join(fake, rel)), exist_ok=True)
            shutil.copyfile(os.path.join(real, rel), os.path.join(fake, rel))
        snap = lambda: {os.path.relpath(os.path.join(d, f), fake): open(os.path.join(d, f), 'rb').read()
                        for d, _, fs in os.walk(fake) for f in fs}
        pristine = snap()
        mm = Manager(home=os.path.join(tmp, 'mmhome'), assets=fake, check_running=False)
        mid = mm.add(sv['zip'], texture_pack=True); mm.enable(mid); mm.apply()
        new = [r for r in snap() if r not in pristine and 'maps' in r]
        assert len([r for r in new if 'SleeveLogo' in r]) == 21 and mm.online_state() == 'looks', new     # 3 uniforms x 7 bodies
        mm.restore()
        assert snap() == pristine
    finally:
        T.open_in_editor = old_editor
        for kk, v0 in env.items():
            os.environ.pop(kk, None) if v0 is None else os.environ.__setitem__(kk, v0)
        shutil.rmtree(tmp, ignore_errors=True)

@test
def logoapi_flow():
    # 2.1 Logo Tool window (Task 3): read the pieces, add PNGs, pick/rename/recolour, save + add to the mod manager,
    # replace question, remove, no game. Reads the game's logo pieces; the mod goes to temp folders.
    import json, shutil, tempfile
    from smb4 import logotool, edits   # noqa: F401  (user site for PIL)
    from smb4.modmgr import Manager
    from PIL import Image, ImageDraw
    import smb4logo_api as A
    need_game()
    tmp = tempfile.mkdtemp(prefix='logoapi_')
    old_dir = logotool.default_mods_dir
    logotool.default_mods_dir = lambda: os.path.join(tmp, 'SMB4 Mods')
    try:
        game = os.path.dirname(os.path.dirname(smb4paths.ASSETS))
        home = os.path.join(tmp, 'home')
        api = A.LogoApi(home=home, game=game)
        ev = []
        api._emit = lambda k, d=None: ev.append((k, d))
        assert 'error' in api.add_pngs([]) and api.state()['ok']['count'] == 0
        api.load()
        _texapi_wait(api, ev, 600)
        n = [d for k, d in ev if k == 'catalog'][-1]['count']
        assert n > 50, n
        pngs = []
        for i, col in enumerate([(200, 30, 30, 255), (30, 60, 200, 255)]):
            im = Image.new('RGBA', (128, 128), (0, 0, 0, 0))
            d = ImageDraw.Draw(im); d.ellipse((8, 8, 120, 120), fill=col); d.rectangle((50, 50, 78, 78), fill=(255, 220, 0, 255))
            pngs.append(os.path.join(tmp, f'logo{i}.png')); im.save(pngs[-1])
        bad = os.path.join(tmp, 'bad.png'); open(bad, 'w').write('no')
        r = api.add_pngs(pngs + [bad])['ok']
        assert len(r['rows']) == 2 and len(r['skipped']) == 1, r
        a, b = r['rows']
        assert a['piece']['name'] != b['piece']['name'] and a['thumb'].startswith('data:image/png')
        pcs = api.pieces()['ok']
        assert len(pcs) == n and sum(p['taken'] for p in pcs) == 2
        assert 'error' in api.set_piece(a['id'], b['piece']['name'])
        free = [p for p in pcs if not p['taken'] and 'kept' in p['roles'].lower()][0]
        shape = next(p for p in pcs if p['name'] == 'Rectangle 3')          # colour layer only: not for own colours
        assert 'own colours' in api.set_piece(a['id'], shape['name'])['error']
        assert api.set_mode(a['id'], 'game')['ok'] and api.set_piece(a['id'], shape['name'])['ok']
        assert 'own colours' in api.set_mode(a['id'], 'own')['error']
        assert api.set_piece(a['id'], b['piece']['name']).get('error')
        assert api.set_piece(a['id'], free['name'])['ok'] and api.set_mode(a['id'], 'own')['ok']
        a2 = api.set_piece(a['id'], free['name'])['ok']
        assert a2['piece']['name'] == free['name'] and a2['label'] == free['label'], a2
        assert api.set_label(b['id'], 'My Crest')['ok']['label'] == 'My Crest'
        g = api.set_mode(b['id'], 'game')['ok']
        assert g['colours'] and g['game_preview'].startswith('data:image/png') and g['note'], g
        assert api.set_area(b['id'], 0, 'colour2')['ok']['colours'][0]['area'] == 'colour2'
        assert 'error' in api.set_area(a['id'], 0, 'colour1')
        assert api.has_changes()['ok'] is True
        sv = api.save('Test logos', add=True)['ok']
        assert os.path.isfile(sv['zip']) and sv['added'] and len(sv['picks']) == 2, sv
        mm = Manager(home=home, check_running=False, on_log=lambda s: None)
        assert 'test-logos' in mm.state['enabled'], mm.state['enabled']
        assert api.has_changes()['ok'] is False
        ask = api.save('Test logos', add=False)['ok']
        assert ask['ask'] == 'replace' and ask['old_form'] is False, ask
        mj = os.path.join(sv['folder'], 'mod.json')                 # a logo mod from 2.16.0 or older: warn before replacing it
        old = json.load(open(mj, encoding='utf-8')); old['ops'] = [{'op': 'logo_component', 'component': 'Toilet', 'png': 'logos/01.png'}]
        json.dump(old, open(mj, 'w', encoding='utf-8'))
        assert api.save('Test logos', add=False)['ok']['old_form'] is True
        assert api.save('Test logos', add=False, replace=True)['ok']['zip'] == sv['zip']
        assert api.remove(a['id'])['ok'] and len(api.state()['ok']['rows']) == 1
        assert 'error' in api.remove(a['id'])
        api3 = A.LogoApi(home=home, game=os.path.join(tmp, 'missing'))
        assert api3.state()['ok']['game'] is None and api3.load()['error'] == A.NOT_FOUND
    finally:
        logotool.default_mods_dir = old_dir
        shutil.rmtree(tmp, ignore_errors=True)

@test
def world_matrix_packing():
    # PWorldMatrix rotation slots (2026-12-14): R = [[f3, f0, f4], [f7, f1, f5], [f11, f2, f6]], translation f8-f10.
    # The older order had f4 and f11 swapped: fine for turns about the vertical axis, but a tilted placement came out
    # squashed (Motor Yard's foul-side wall 'WallLow': determinant 0, a 125 m tall sheet). With this order 99.4% of the
    # 18,396 level placements over all 24 parks are clean rotations (the rest: float rounding on 0.1-scale props).
    # smb4.stadium (fence edits) keeps the old order on purpose: see its _mat.
    import math
    from smb4 import stadiumvis   # adds the user site (numpy) first
    import numpy as np
    unpack = lambda f: (np.array([[f[3], f[0], f[4]], [f[7], f[1], f[5]], [f[11], f[2], f[6]]]), np.array(f[8:11]))
    src = open(os.path.join(ROOT, 'tools', 'smb4', 'stadiumvis.py'), encoding='utf-8').read()
    assert src.count('[[f[3], f[0], f[4]], [f[7], f[1], f[5]], [f[11], f[2], f[6]]]') == 2, 'stadiumvis readers'
    assert '[[v[3], v[0], v[4]], [v[7], v[1], v[5]], [v[11], v[2], v[6]]]' in \
        open(os.path.join(ROOT, 'tools', 'smb4', 'parkexport.py'), encoding='utf-8').read(), 'parkexport reader'
    wall_low = (0, 0, -1, -0, -1, -0, -0, 1, -7.354, 41.147, -2.8, 0)     # Motor Yard WallLow, as stored
    R, t = unpack(wall_low)
    assert np.allclose(R.T @ R, np.eye(3)) and abs(np.linalg.det(R) - 1) < 1e-6, R
    assert np.allclose(R @ [0, -3.4, 0], [0, 0, 3.4])        # local -y (wall height) points up in the world
    a, b = math.radians(30), math.radians(10)                  # a turn plus a tilt round-trips through the writer
    Rz = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
    buf = bytearray(48)
    stadiumvis._pack_matrix(buf, 0, Rz @ Rx * 2.0, (1, 2, 3))
    R2, t2 = unpack(struct.unpack('<12f', buf))
    assert np.allclose(R2, Rz @ Rx * 2.0, atol=1e-6) and np.allclose(t2, (1, 2, 3))

@test
def park3d_fake():
    # Texture Tool 3D view data (smb4.park3d) on fake geometry: places per picture, unused pictures, cache round trip,
    # outline simplification. The real walk reads the install (checked by hand on Motor Yard).
    import shutil, tempfile
    from smb4 import park3d
    import numpy as np
    def quad(x):
        return np.array([[x, 0, 0], [x + 1, 0, 0], [x + 1, 1, 0], [x, 1, 0]], np.float32), \
            np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32), np.array([[0, 1, 2], [0, 2, 3]], np.uint32)
    a, b, w = quad(0), quad(5), quad(10)
    ad = (np.r_[a[0], b[0]], np.r_[a[1], b[1]], np.r_[a[2], b[2] + 4].astype(np.uint32))
    d = {"outline": (np.r_[a[0], b[0], w[0]], np.r_[a[2], b[2] + 4, w[2] + 8].astype(np.uint32)),
         "textures": {"ad_alb": ad, "wall_alb": w}}
    pl = park3d.places(d, "Ad_ALB.png")
    assert len(pl) == 2 and all(len(t) == 2 and len(p) == 4 for p, uv, t in pl), pl
    assert park3d.places(d, "nope.png") == [] and len(park3d.places(d, "x/WALL_ALB.dds")) == 1
    assert park3d.tex_name("a/B_ALB.dds") == "b_alb" and park3d.tex_name("Stadium05|x") != ""
    tmp = tempfile.mkdtemp(prefix='p3d_')
    try:
        f = os.path.join(tmp, 'x.npz')
        park3d.save(d, f)
        r = park3d.read(f)
        assert sorted(r["textures"]) == ["ad_alb", "wall_alb"]
        assert all((x == y).all() for x, y in zip(r["textures"]["ad_alb"], ad)) and (r["outline"][1] == d["outline"][1]).all()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    g = np.array([[x * .1, y * .1, 0] for y in range(11) for x in range(11)], np.float32)
    t = np.array([[y * 11 + x, y * 11 + x + 1, y * 11 + x + 12] for y in range(10) for x in range(10)], np.uint32)
    p2, t2 = park3d.simplify(g, t, 0.6)
    assert 0 < len(t2) < len(t) and len(p2) < len(g) and (t2[:, 0] != t2[:, 1]).all() and t2.max() < len(p2)
    assert park3d.simplify(g, t[:0])[1].shape == (0, 3)

@test
def texapi_park3d_fake():
    # Texture Tool 3D view calls on fake park data: places as base64 buffers with UVs for the upright picture,
    # unused pieces in the ready event, a late result for another park dropped. No game files.
    import base64, shutil, tempfile
    import numpy as np
    from smb4 import park3d
    import smb4texture_api as A
    tmp = tempfile.mkdtemp(prefix='texapi3d_')
    old_load = park3d.load
    try:
        api = A.TextureApi(home=os.path.join(tmp, 'home'), game=None)
        ev = []
        api._emit = lambda k, d=None: ev.append((k, d))
        assert 'error' in api.park3d_start()                     # no park yet
        pos = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0]], np.float32)
        uv = np.array([[0, 0], [1, 0], [1, .25]], np.float32)
        data = {"outline": (pos, np.array([[0, 1, 2]], np.uint32)),
                "textures": {"ad_alb": (pos, uv, np.array([[0, 1, 2]], np.uint32))}}
        api._mode, api._park = 'stadium', 'Stadium05'
        api._by_key = {'Stadium05|Ad_ALB.png': {'asset': 'Ad_ALB.png', 'container': 'Stadium05'},
                       'Stadium05|Old_ALB.png': {'asset': 'Old_ALB.png', 'container': 'Stadium05'}}
        api._assets = lambda: tmp
        park3d.load = lambda n, a, root, say: (say(0, 1), data)[1]
        assert api.park3d_start()['ok']
        for _ in range(100):
            if any(k == 'park3d' and d['state'] == 'ready' for k, d in ev):
                break
            time.sleep(.05)
        ready = [d for k, d in ev if k == 'park3d' and d['state'] == 'ready'][-1]
        assert ready['park'] == 'Stadium05' and ready['unused'] == ['Stadium05|Old_ALB.png'], ready
        dec = lambda s, t: np.frombuffer(base64.b64decode(s), t)
        o = api.park3d_outline()['ok']
        assert (dec(o['pos'], '<f4').reshape(-1, 3) == pos).all() and list(dec(o['tri'], '<u4')) == [0, 1, 2]
        pc = api.piece3d('Stadium05|Ad_ALB.png')['ok']
        assert not pc['unused'] and len(pc['places']) == 1
        assert np.allclose(dec(pc['places'][0]['uv'], '<f4').reshape(-1, 2)[:, 1], [1, 1, .75])   # stored flipped
        assert api.piece3d('Stadium05|Old_ALB.png')['ok'] == {'key': 'Stadium05|Old_ALB.png', 'unused': True, 'places': []}
        assert 'error' in api.piece3d('nope')
        # a park read for Stadium05 arriving after the player moved to Stadium06 is not announced
        ev.clear(); api._p3d = None; api._park = 'Stadium06'
        park3d.load = lambda n, a, root, say: (setattr(api, '_park', 'Stadium07'), data)[1]
        assert api.park3d_start()['ok']
        time.sleep(.3)
        assert not any(k == 'park3d' and d['state'] == 'ready' for k, d in ev), ev
        assert 'error' in api.park3d_outline()                   # data is for Stadium06, the park is Stadium07
    finally:
        park3d.load = old_load
        shutil.rmtree(tmp, ignore_errors=True)

@test
def texapi_stickers_fake():
    # Texture Tool sticker calls with the field checks faked (no game): add -> update -> refused update keeps the
    # old values -> undo -> remove; wall sticker needs a real panel and spot; 16 limit; changes counted as unsaved.
    import shutil, tempfile
    from smb4 import stickers as S   # noqa: F401  (adds the user site for PIL)
    from PIL import Image
    import smb4texture_api as A
    tmp = tempfile.mkdtemp(prefix='texapist_')
    old = S.check_field_spot, S.field_map, S.wall_spots, S.original_index, S.panel_box, S.field_z
    try:
        api = A.TextureApi(home=os.path.join(tmp, 'home'), game=None)
        api._assets = lambda: tmp
        png = os.path.join(tmp, 'logo.png')
        Image.new('RGBA', (40, 20), (255, 0, 0, 255)).save(png)
        assert 'error' in api.add_sticker(png)                  # no park yet
        api._mode, api._park = 'stadium', 'Stadium05'
        S.original_index = lambda a: {}
        S.check_field_spot = lambda park, st, a, c, index=None: "off the grass" if st['x'] > 100 else None
        S.field_map = lambda park, a, c, size=1024, index=None: (Image.new('RGB', (8, 8)), S.Transform(2.0, -30.0, -30.0))
        assert api.has_changes()['ok'] is False
        r = api.add_sticker(png)['ok']['stickers']
        assert len(r) == 1 and r[0]['n'] == 1 and r[0]['kind'] == 'field' and r[0]['w'] == 6 and r[0]['paint'], r
        assert abs(r[0]['x'] - r[0]['y']) < 1e-6 and r[0]['x'] > 20                   # out towards centre field
        assert api.has_changes()['ok'] is True
        r = api.update_sticker(1, 50, 60, 4, 3, 30, False)['ok']['stickers'][0]
        assert (r['x'], r['y'], r['w'], r['h'], r['turn'], r['paint']) == (50, 60, 4, 3, 30, False), r
        bad = api.update_sticker(1, 200, 60, 4, 3, 30, False)
        assert bad == {'error': 'off the grass'}, bad
        assert api.state()['ok']['stickers'][0]['x'] == 50                           # refusal changed nothing
        assert 'error' in api.update_sticker(1, 50, 60, 0, 3, 0, False) and 'error' in api.update_sticker(9, 1, 1, 1, 1, 0, False)
        assert api.undo_sticker()['ok']['stickers'][0]['x'] != 50                     # back to the added state
        fm = api.field_map()['ok']
        assert fm['png'].startswith('data:image/png') and fm['transform'] == [2.0, -30.0, -30.0], fm
        # wall stickers: panel + place + spot, spot checked against the park's spots
        api._by_key = {'Stadium05|Wall_ALB.png': {'asset': 'assets/maps/stadiums/Wall_ALB.png', 'container': 'Stadium05'}}
        import numpy as np
        wq = np.array([[10, 90, 0.5], [12, 88, 0.5], [12, 88, 2.5], [10, 90, 2.5]], float)
        S.wall_spots = lambda park, tex, panel, place, a, index=None: [{"quad": wq + i} for i in range(3)]
        S.panel_box = lambda tex, panel: ((0, 0, 1, 1), (2, 2))
        w = api.wall_sticker('Stadium05|Wall_ALB.png', 0, 'Panel 3', png, 2)['ok']['stickers'][-1]
        assert w['n'] == 2 and w['kind'] == 'wall' and (w['place'], w['spot'], w['panel']) == (0, 2, 'Panel 3'), w
        assert 'error' in api.wall_sticker('Stadium05|Wall_ALB.png', 0, 'Panel 3', png, 3)   # only 3 spots: 0..2
        c = api.wall_spots_count('Stadium05|Wall_ALB.png', 0, 'Panel 3')['ok']
        assert c['count'] == 3 and c['quads'][1][0] == [11, 1.5, -91], c           # 3D view frame: (x, z, -y)
        S.field_z = lambda park, a, c, index=None: 0.5
        v = api.sticker_view()['ok']                                                  # pictures + quads for the views
        assert [s['n'] for s in v] == [1, 2] and all(s['png'].startswith('data:image/png') for s in v), v
        fq = S.field_quad(api.state()['ok']['stickers'][0], 0.5)
        assert v[0]['quad'] == [[round(x, 4), round(z, 4), round(-y, 4)] for x, y, z in fq.tolist()], v[0]
        assert v[1]['quad'][0] == [12, 2.5, -92], v[1]                                # spot 3 of the wall
        assert 'error' in api.wall_spots_count('nope', 0, 'Panel 3')
        assert api.move_wall_sticker(2, 0, 1)['ok']['stickers'][-1]['spot'] == 1
        assert api.remove_sticker(1)['ok']['stickers'][0]['n'] == 2 and 'error' in api.remove_sticker(1)
        api.add_sticker(png)
        assert [s['n'] for s in api.state()['ok']['stickers']] == [2, 1]              # the freed number is reused
        S.check_field_spot = lambda *a, **k: "off the grass"
        assert 'error' in api.add_sticker(png) and len(api.state()['ok']['stickers']) == 2   # no grass: nothing added
        S.check_field_spot = lambda park, st, a, c, index=None: None
        for _ in range(14):
            api.add_sticker(png)
        e = api.add_sticker(png)
        assert 'error' in e and '16' in e['error'], e
    finally:
        S.check_field_spot, S.field_map, S.wall_spots, S.original_index, S.panel_box, S.field_z = old
        shutil.rmtree(tmp, ignore_errors=True)

@test
def texapi_stickers_save_open():
    # API level: add_sticker -> save_pack (no pieces, only stickers) -> open_pack in a fresh api -> the same sticker
    # records and pictures; scratch home and pack folder, the install is only read.
    import shutil, tempfile
    from smb4 import texturetool as T   # noqa: F401  (adds the user site for PIL)
    from PIL import Image
    import smb4texture_api as A
    need_game()
    tmp = tempfile.mkdtemp(prefix='texapist2_')
    old_env = os.environ.get('SMB4_TEXTURE_PACKS')
    os.environ['SMB4_TEXTURE_PACKS'] = os.path.join(tmp, 'packs')
    try:
        game = os.path.dirname(os.path.dirname(smb4paths.ASSETS))
        png = os.path.join(tmp, 'logo.png'); Image.new('RGBA', (60, 30), (200, 30, 30, 255)).save(png)
        api = A.TextureApi(home=os.path.join(tmp, 'home'), game=game)
        ev = []
        api._emit = lambda k, d=None: ev.append((k, d))
        assert 'ok' in api.load_park('Stadium05')
        _texapi_wait(api, ev)
        assert 'error' in api.save_pack('S', 'me')                       # nothing yet
        assert api.add_sticker(png)['ok']['stickers'] and api.has_changes()['ok'] is True
        r = api.update_sticker(1, 50, 20, 5, 4, 30, False)
        assert 'ok' in r, r
        assert api.save_pack('S', 'me') == {'ok': True}
        _texapi_wait(api, ev)
        sv = [d for k, d in ev if k == 'saved'][-1]
        assert os.path.isfile(sv['zip']) and api.has_changes()['ok'] is False
        api2 = A.TextureApi(home=os.path.join(tmp, 'home'), game=game)
        ev2 = []
        api2._emit = lambda k, d=None: ev2.append((k, d))
        assert 'ok' in api2.open_pack(sv['zip'])
        _texapi_wait(api2, ev2)
        a, b = api.state()['ok']['stickers'], api2.state()['ok']['stickers']
        assert a == b and b[0]['x'] == 50 and not b[0]['paint'], (a, b)
        assert api2.has_changes()['ok'] is False
        assert api2._stk[0]['picture'].tobytes() == api._stk[0]['picture'].tobytes()
    finally:
        if old_env is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old_env
        shutil.rmtree(tmp, ignore_errors=True)

@test
def ui_pages_210_static():
    # 2.1 windows (Tasks 4-6): the Texture and Logo pages only call real API methods, load their mock only behind
    # ?mock, and handle the window's close question; the shared ui_page_static rules cover the files' contents.
    import re
    import smb4texture_api as TA, smb4logo_api as LA
    ui = os.path.join(ROOT, 'tools', 'ui')
    for page, js, mock, cls in (('texture.html', 'texture.js', 'mock_texture.js', TA.TextureApi),
                                ('logo.html', 'logo.js', 'mock_logo.js', LA.LogoApi)):
        src = open(os.path.join(ui, js), encoding='utf-8').read()
        names = set(re.findall(r'pywebview\.api\.(\w+)', src))
        public = {n for n in dir(cls) if not n.startswith('_') and callable(getattr(cls, n))}
        assert names and names <= public, (js, sorted(names - public))
        assert 'ui.on("close"' in src and 'close_answer' in src, js + ': no close prompt'
        html = open(os.path.join(ui, page), encoding='utf-8').read()
        assert mock not in re.sub(r'<script>[^<]*\?mock[^<]*</script>', '', html, flags=re.S), page + ': mock outside ?mock'
        for f in ('theme.css', 'ui.js', 'icons.js', js):
            assert f in html, (page, f)
    tex = open(os.path.join(ui, 'texture.js'), encoding='utf-8').read()
    assert 'start_pack' in tex, '--open must reach the page'
    assert 'wholeChanged();' in re.search(r'function afterSleeves\(.*?\n  }\n', tex, re.S)[0], 'gear and clothes must show on the player at once'
    # 3D view: three.js (vendored, classic build: the window loads pages over file://) before the viewer, licence kept
    html = open(os.path.join(ui, 'texture.html'), encoding='utf-8').read()
    assert html.index('"three.min.js"') < html.index('"view3d.js"') < html.index('"texture.js"'), '3D scripts order'
    assert hashlib.sha256(open(os.path.join(ui, 'three.min.js'), 'rb').read()).hexdigest().startswith('7b1c5d75b28d'), \
        'three.min.js must stay the unmodified npm three@0.159.0 build'
    assert 'MIT' in open(os.path.join(ui, 'three.LICENSE.txt'), encoding='utf-8').read()
    notice = [p for p in (os.path.join(ROOT, 'tools', 'public', 'NOTICE.md'), os.path.join(ROOT, 'NOTICE.md'))
              if os.path.exists(p)][0]                       # private tree / public repo root
    assert 'three.js' in open(notice, encoding='utf-8').read()

def _stk_pil():
    import site; sys.path.append(site.getusersitepackages())
    from PIL import Image
    import numpy as np
    from smb4 import stickers
    return Image, np, stickers

@test
def sticker_picture_fit():
    Image, np, st = _stk_pil()
    out = st.prepare_picture(Image.new('RGBA', (300, 100), (255, 0, 0, 255)), False)
    a = np.asarray(out)
    assert out.mode == 'RGBA' and out.size == (1024, 1024)
    m = a[..., 3] > 0
    ys, xs = np.where(m)
    assert abs((xs.max() - xs.min() + 1) - 1024) <= 2 and abs((ys.max() - ys.min() + 1) - 341) <= 2
    assert abs((ys.min() + ys.max()) / 2 - 511.5) <= 2
    assert all(a[y, x, 3] == 0 for y, x in ((0, 0), (0, 1023), (1023, 0), (1023, 1023)))

@test
def sticker_picture_wall_aspect():
    # A wall sticker's square picture is stretched over its panel's quad (W x H m): prepare_picture(aspect=W/H)
    # squeezes the picture so it keeps its own shape on the wall. aspect 1 (field stickers) = the old output, bytes.
    Image, np, st = _stk_pil()
    src = Image.new('RGBA', (200, 100), (255, 0, 0, 255))
    for asp, (w, h) in ((1.25, (1024, 640)), (4.0, (512, 1024))):          # 3 x 2.4 m panel; a long 8 x 2 m one
        a = np.asarray(st.prepare_picture(src, False, aspect=asp))
        ys, xs = np.where(a[..., 3] > 0)
        bw, bh = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
        assert abs(bw - w) <= 2 and abs(bh - h) <= 2, (asp, bw, bh)
        assert abs((bw / 1024 * asp) / (bh / 1024) - 2.0) < 0.02                 # 2:1 again once on the wall
        assert abs((xs.min() + xs.max()) / 2 - 511.5) <= 2 and abs((ys.min() + ys.max()) / 2 - 511.5) <= 2
    for pt in (False, True):
        assert st.prepare_picture(src, pt, aspect=1).tobytes() == st.prepare_picture(src, pt).tobytes()
    q = np.array([[0, 0, 0], [3, 0, 0], [3, 0, 2.4], [0, 0, 2.4]], float)
    assert abs(st.quad_aspect(q) - 1.25) < 1e-9

@test
def sticker_whites_capped():
    Image, np, st = _stk_pil()
    a = np.asarray(st.prepare_picture(Image.new('RGBA', (64, 64), (255, 255, 255, 255)), False))
    assert a[..., :3][a[..., 3] > 0].max() <= round(255 * st.WHITE_CAP)
    c = np.asarray(st.prepare_picture(Image.new('RGBA', (64, 64), (255, 100, 0, 255)), False))[512, 512, :3].astype(float)
    assert abs(c[1] / c[0] - 100 / 255) < 0.02 and c[2] == 0 and c[0] <= round(255 * st.WHITE_CAP)

@test
def sticker_paint_look():
    Image, np, st = _stk_pil()
    src = Image.new('RGBA', (400, 400), (0, 0, 0, 0))
    src.paste((200, 30, 30, 255), (50, 50, 350, 350))
    o1 = st.prepare_picture(src, True)
    assert o1.tobytes() == st.prepare_picture(src, True).tobytes()
    al = np.asarray(o1)[..., 3]
    assert abs(float(al[512, 512]) - 255 * st.PAINT_ALPHA) <= 10
    edge = [int(np.argmax(al[y] > 128)) for y in range(300, 700)]
    assert len(set(edge)) > 3        # ragged outline, not a straight edge

@test
def sticker_quad_turn_and_aspect():
    Image, np, st = _stk_pil()
    r = 2 ** -0.5
    q = st.field_quad(dict(x=10, y=-6, w=6, h=3, turn=0))
    # turn 0: top towards CF (+1,+1)/sqrt2, right = (+1,-1)/sqrt2; bottom-left first, counter-clockwise
    exp = [(10 - 3 * r - 1.5 * r, -6 + 3 * r - 1.5 * r), (10 + 3 * r - 1.5 * r, -6 - 3 * r - 1.5 * r),
           (10 + 3 * r + 1.5 * r, -6 - 3 * r + 1.5 * r), (10 - 3 * r + 1.5 * r, -6 + 3 * r + 1.5 * r)]
    assert np.allclose(q[:, :2], exp) and np.allclose(q[:, 2], 0.09)
    q = st.field_quad(dict(x=0, y=0, w=6, h=3, turn=90), z=0.2)      # picture rotated a quarter turn counter-clockwise
    up = (q[3] - q[0])[:2] / 3                                         # bottom-left -> top-left = the picture's up
    assert np.allclose(up, (-r, r)) and np.allclose((q[1] - q[0])[:2], (r * 6, r * 6)) and np.allclose(q[:, 2], 0.2)
    assert abs(np.linalg.norm(q[1] - q[0]) - 6) < 1e-9 and abs(np.linalg.norm(q[3] - q[0]) - 3) < 1e-9   # aspect kept
    cross = (q[1] - q[0])[0] * (q[3] - q[0])[1] - (q[1] - q[0])[1] * (q[3] - q[0])[0]
    assert cross > 0                                                   # counter-clockwise from above: not mirrored

@test
def sticker_field_spot_checks():
    need_game()
    import tempfile, shutil
    Image, np, st = _stk_pil()
    cache = tempfile.mkdtemp()
    try:
        spot = lambda **k: dict(dict(turn=0, w=6, h=3), **k)
        a = dict(x=12, y=-6.5, w=6, h=3, turn=45)                       # ST1 spot A: x 9..15, y -8..-5 (turn 45 = along +x)
        assert st.check_field_spot(5, a, smb4paths.ASSETS, cache) is None
        r = st.check_field_spot(5, spot(x=0, y=0, w=3, h=3), smb4paths.ASSETS, cache)
        assert r and 'home plate' in r, r
        r = st.check_field_spot(5, spot(x=40, y=-40, w=4, h=4), smb4paths.ASSETS, cache)
        assert r and 'grass' in r, r                                    # outside the park: off the grass
        r = st.check_field_spot(5, spot(x=27.43, y=27.43, w=2, h=2), smb4paths.ASSETS, cache)
        assert r and 'base' in r, r                                      # second base
        assert st.check_field_spot(21, dict(x=-8.84, y=-8.84, w=6, h=3, turn=0), smb4paths.ASSETS, cache, stock_index) is None
        assert abs(st.field_z(5, smb4paths.ASSETS, cache) - 0.09) < 1e-6 and abs(st.field_z(21, smb4paths.ASSETS, cache, stock_index) - 0.09) < 1e-6
        im, t = st.field_map(5, smb4paths.ASSETS, cache)
        px, py = st.to_px(t, 12, -6.5)
        assert im.size == (1024, 1024) and im.getpixel((int(px), int(py))) == st._GRASS
        assert im.getpixel((int(st.to_px(t, 0, 0)[0]), int(st.to_px(t, 0, 0)[1]))) == st._DIRT
        assert np.allclose(st.to_m(t, px, py), (12, -6.5))
    finally:
        shutil.rmtree(cache, ignore_errors=True)

@test
def sticker_tint_rule():
    _, _, st = _stk_pil()
    assert st.tint_for(0.03, 0.0005, 'evening') == 0.35                # ST4: 1B foul grass, shade in day and evening
    assert st.tint_for(0.85, 1.1, 'evening') == 1.0                    # ST5: sun -> sun needs none
    assert all(st.tint_for(x, y, 'day') == 1.0 for x, y in ((0.03, 0.03), (0.85, 0.3)))
    assert st.tint_for(0.03, 0.8, 'night') == 1.0

@test
def sticker_looks_only_rule():
    # The user's narrow rule (2026-12-18): a pack is looks-only when its park ops only make its OWN stickers
    # (<packid>_Sticker<n> meshes added by the pack, never on *_Physics.DAE) plus texture_add / sticker_wall.
    import json
    from smb4 import modmgr as M
    D, L = 'assets/scenes/baseball/Stadium05/export/Stadium05.DAE', 'assets/LevelEditor/baseball/Levels/Stadium05A.plv'
    me = 'my_pack_Sticker1'
    pack = dict(id='my-pack', ops=[
        dict(op='texture', archive='Stadium05', asset='assets/maps/x_ALB.png', png='tex/x.png'),
        dict(op='texture_add', archive='Stadium05', asset='assets/maps/stadiums/_Mods/my-pack_1_ALBA.png',
             template='assets/maps/stadiums/Transparent/Transparent_HomeBase02_ALBA.png', png='tex/a.png'),
        dict(op='mesh_add', archive='Stadium05', asset=D, template='HomeBaseDecal', mesh=me, light_from='FieldGrass'),
        dict(op='mesh', archive='Stadium05', asset=D, mesh=me, segment=0, obj='geo/a.obj'),
        dict(op='mesh_hide', archive='Stadium05', asset=D, mesh=me, segment=[1]),
        dict(op='mesh_add', archive='Stadium05A', asset=L, template='HomeBaseDecal', mesh=me, albedo='x.png', plain=True),
        dict(op='mesh_bounds', archive='Stadium05A', asset=L, mesh=me, obj='geo/a.obj'),
        dict(op='sticker_wall', stadium='Stadium05', mesh='my_pack_Sticker2', texture='Detroit_FieldWall01_ALB.png',
             panel='B1', place=0, picture='tex/b.png')])
    assert M.looks_only(pack) and M.is_texture_pack(pack)
    hide = dict(pack, ops=pack['ops'] + [dict(op='mesh_hide', archive='Stadium05', asset=D, mesh='HomeBaseDecal')])
    # Widened 2026-12-21: any visual park mesh/crowd change is looks-only (still not a texture pack);
    # physics, fence and camera ops are not.
    assert M.looks_only(hide) and not M.is_texture_pack(hide)
    phys = dict(pack, ops=pack['ops'] + [dict(op='mesh_add', archive='Stadium05', template='P_WallAd',
                                              asset='assets/scenes/baseball/Stadium05/export/Stadium05_Physics.DAE',
                                              mesh='my_pack_Sticker3')])
    assert not M.looks_only(phys)
    other = dict(pack, ops=pack['ops'] + [dict(op='mesh', archive='Stadium05', asset=D, mesh='Scoreboard',
                                               obj='geo/a.obj'), dict(op='crowd', stadium='Stadium05')])
    assert M.looks_only(other) and not M.is_texture_pack(other)
    for bad in (dict(op='physics_shape', stadium='Stadium05', shape='x'), dict(op='fence', stadium='Stadium05'),
                dict(op='camera', stadium='Stadium05', camera='c')):
        assert not M.looks_only(dict(pack, ops=pack['ops'] + [bad])), bad['op']
    fw = json.load(open(lab_pkg('mods/packages/lab-fenway-walls/mod.json')))
    assert not M.looks_only(fw) and not M.is_texture_pack(fw)


@test
def sticker_pack_limit():
    # A pack holds at most 16 stickers on its park: the 17th is refused with the limit in the message.
    import tempfile, shutil
    Image, np, st = _stk_pil()
    from smb4 import texturetool as T
    tmp = tempfile.mkdtemp(prefix='smb4_stk_')
    try:
        pic = Image.new('RGBA', (8, 8), (200, 0, 0, 255))
        recs = [dict(n=i, kind='field', picture=pic, paint=False, x=12, y=-6.5, w=1, h=1, turn=0) for i in range(1, 18)]
        try:
            T.save_pack(dict(id='lim', name='lim', park='Stadium05', stickers=recs), os.path.join(tmp, 'lim'),
                        assets=smb4paths.ASSETS or tmp, home=os.path.join(tmp, 'home'))
            raise AssertionError('17 accepted')
        except ValueError as e:
            assert '16' in str(e), e
        assert not os.path.exists(os.path.join(tmp, 'lim'))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sticker_pack_reopen_round_trip():
    # save (1 field + 1 wall sticker) -> read_pack gives the same records and the player's own pictures -> save again
    # -> the same ops (version + 1 as for any reopened pack); the pictures round-trip unprepared (no double paint).
    need_game()
    import json, tempfile, shutil
    Image, np, st = _stk_pil()
    from smb4 import texturetool as T
    from smb4.modmgr import looks_only, is_texture_pack, load_mod
    tmp = tempfile.mkdtemp(prefix='smb4_stk_')
    try:
        A, home = smb4paths.ASSETS, os.path.join(tmp, 'home')
        p1 = Image.new('RGBA', (300, 100), (200, 30, 30, 255))
        p2 = Image.new('RGBA', (64, 64), (255, 255, 255, 255))
        tex = 'assets/maps/stadiums/_Detroit/Detroit_FieldWall01_ALB.png'
        recs = [dict(n=1, kind='field', picture=p1, paint=True, x=12, y=-6.5, w=6, h=3, turn=45),
                dict(n=2, kind='wall', picture=p2, texture=tex, panel='B1', place=0, spot=1)]
        d1, z1 = os.path.join(tmp, 'a'), os.path.join(tmp, 'a.zip')
        m1 = T.save_pack(dict(id='stkrt', name='Stk', park='Stadium05', stickers=recs), d1, assets=A, home=home, zip_path=z1)
        assert looks_only(load_mod(d1)) and is_texture_pack(load_mod(d1))
        assert [o['op'] for o in m1['ops']].count('sticker_wall') == 1 and os.path.exists(os.path.join(d1, 'preview.png'))
        assert [r['picture'] for r in m1['stickers']] == ['pics/stkrt_1.png', 'pics/stkrt_2.png']
        rp = T.read_pack(z1, assets=A)
        assert rp['park'] == 'Stadium05' and rp['items'] == [] and len(rp['stickers']) == 2
        for a, b in zip(recs, rp['stickers']):
            assert {k: v for k, v in a.items() if k != 'picture'} == {k: v for k, v in b.items() if k != 'picture'}
            assert a['picture'].tobytes() == b['picture'].tobytes()
        d2 = os.path.join(tmp, 'b')
        m2 = T.save_pack(dict(rp, version=T.next_version(rp['version'])), d2, assets=A, home=home, zip_path=os.path.join(tmp, 'b.zip'))
        assert m2['ops'] == m1['ops'] and m2['stickers'] == m1['stickers'] and m2['version'] == '1.0.1', m2['version']
        for f in ('tex/stkrt_1.png', 'tex/stkrt_2.png'):
            assert open(os.path.join(d1, f), 'rb').read() == open(os.path.join(d2, f), 'rb').read()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _stk_built(files, added, archive, suffix):
    """A cluster of an archive as smb4mm composed it (our new index + chunks, the rest from the install)."""
    import zlib, mtarchive
    from smb4.modmgr import parse_index
    names = parse_index(files[archive + '.mt.index'])
    raws = [added[n] if n in added else open(os.path.join(smb4paths.ASSETS, n), 'rb').read() for n in names]
    dz = zlib.decompressobj(-15)
    blob = b''.join(dz.decompress(x) for x in raws) + dz.flush()
    return [bytes(blob[o:o + n]) for o, n, nm in mtarchive.clusters(blob) if nm.endswith(suffix)]


def _stk_pack(root, pid, park, recs, extra=()):
    import json
    from smb4 import stickers
    d = os.path.join(root, pid)
    ops = stickers.sticker_ops(pid, park, recs, d, smb4paths.ASSETS) + list(extra)
    json.dump(dict(id=pid, name=pid, version='1.0.0', ops=ops), open(os.path.join(d, 'mod.json'), 'w'), indent=1)
    return d, ops


def _stk_manager(tmp, log):
    from smb4.modmgr import Manager
    return Manager(home=os.path.join(tmp, 'home'), assets=smb4paths.ASSETS, check_running=False, on_log=log.append,
                   saves=False)


def _stk_mesh(V, name):
    """World positions and every ST stream of a mesh's first segment, and its instance's lightmap id."""
    m = V.find_mesh(name)
    st, idx = V.read(V.segments(m)[0])
    R, t = V.matrix(V.instances_of(m)[0])
    return st[('Vertex', 0)][:, :3] @ R.T + t, st, V.lightmap_id(V.instances_of(m)[0])


@test
def sticker_ops_match_lab():
    # sticker_ops reproduces the proven recipe of lab-sticker-peril 0.1.0 (in game 2026-12-18 ST5): Peril Point P1
    # (6 x 3 m behind home) and P2 (9 x 9 m in shallow CF) built side by side with the lab package in a scratch home
    # give the same quads, baked UVs and lighting ids, and level materials with the same slots (our own names); the
    # templates stay untouched. Level kinds from PLight 0: 21A day, 21B night, 21C evening; no tint for P1/P2.
    need_game()
    import json, tempfile, shutil
    from smb4 import stadiumvis as SV, parkexport as PE, stickers
    import numpy as np
    lab_dir = os.path.dirname(lab_pkg('mods/packages/lab-sticker-peril/mod.json'))
    tmp = tempfile.mkdtemp(prefix='smb4_stk_')
    try:
        recs = [dict(n=1, kind='field', picture=os.path.join(lab_dir, 'tex', 'sticker_p1.png'), paint=False,
                     x=-12.5 * 0.5 ** 0.5, y=-12.5 * 0.5 ** 0.5, w=6, h=3, turn=0),       # lab: CF(-12.5)
                dict(n=2, kind='field', picture=os.path.join(lab_dir, 'tex', 'sticker_p2.png'), paint=False,
                     x=62 * 0.5 ** 0.5, y=62 * 0.5 ** 0.5, w=9, h=9, turn=0)]               # lab: CF(62)
        d, ops = _stk_pack(tmp, 'stk-test', 21, recs)
        lab = json.load(open(os.path.join(lab_dir, 'mod.json')))['ops']
        def norm(o, a, b):                      # lab names -> ours, file names dropped
            o = json.loads(json.dumps(o).replace(a, b))
            return {k: v for k, v in o.items() if k not in ('png', 'obj')}
        for tag, n in (('P1', 1), ('P2', 2)):
            mine = [norm(o, 'stk_test_Sticker%d' % n, 'X') for o in ops if o.get('mesh') == 'stk_test_Sticker%d' % n]
            theirs = [norm(o, 'LabSticker_' + tag, 'X') for o in lab if o.get('mesh') == 'LabSticker_' + tag]
            for o in mine + theirs:
                o.pop('albedo', None); (o.get('maps') or {}).pop('_RGH.png', None)
            assert mine == theirs, (mine, theirs)
        assert ops[0]['template'] == 'assets/maps/stadiums/Glass/Glass_WindowsSurface_RGH.png'
        assert [o['template'] for o in ops if o['op'] == 'texture_add'][1:] == \
            ['assets/maps/stadiums/Transparent/Transparent_HomeBase01_ALBA.png'] * 2
        log = []
        mm = _stk_manager(tmp, log)
        mm.add(lab_dir); mm.add(d)
        mm.enable('lab-sticker-peril'); mm.enable('stk-test')
        files, added = mm.apply(out_dir=os.path.join(tmp, 'out'))
        DAE = 'Stadium21/export/Stadium21.DAE'
        (dae,) = _stk_built(files, added, 'Stadium21', DAE)
        V = SV.Visual(dae)
        for tag, n in (('P1', 1), ('P2', 2)):
            pa, sa, la = _stk_mesh(V, 'LabSticker_' + tag)
            pb, sb, lb = _stk_mesh(V, 'stk_test_Sticker%d' % n)
            assert la == lb and pa.shape == pb.shape and np.abs(pa - pb).max() < 1e-4, tag
            assert sorted(sa) == sorted(sb) and all(np.abs(sa[k] - sb[k]).max() < 1e-4 for k in sa), tag
        import mtarchive
        orig = mtarchive.inflate_archive('Stadium21', smb4paths.ASSETS)
        (dae0,) = [bytes(orig[o:o + k]) for o, k, nm in mtarchive.clusters(orig) if nm.endswith(DAE)]
        V0 = SV.Visual(dae0)
        for nm in ('HomeBaseDecal', 'FieldGrass'):
            a, z = V0.read(V0.segments(V0.find_mesh(nm))[0]), V.read(V.segments(V.find_mesh(nm))[0])
            assert all(np.array_equal(a[0][k], z[0][k]) for k in a[0]) and np.array_equal(a[1], z[1]), nm
        for lv in 'ABC':
            (plv,) = _stk_built(files, added, 'Stadium21' + lv, f'Stadium21{lv}.plv')
            M = PE.Materials(plv)
            alb = {a.split('#')[1]: M.albedos(i) for i, a, _ in M.instances() if a and '#' in a}
            ren = lambda x: [s.replace('LabSticker_P1', 'stk-test_1').replace('LabSticker_Matte', 'stk-test_Matte')
                             for s in x]
            assert ren(alb['LabSticker_P1-mesh']) == alb['stk_test_Sticker1-mesh'], lv
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test
def sticker_two_packs_apply():
    # Two sticker packs with two stickers each on one park apply together: 4 new meshes, 4 new pictures (+ each
    # pack's matte map), no name clash (meshes <packid>_Sticker<n>, pictures _Mods/<packid>_<n>_ALBA.png).
    need_game()
    import tempfile, shutil
    Image, np, _ = _stk_pil()
    from smb4 import stadiumvis as SV
    tmp = tempfile.mkdtemp(prefix='smb4_stk_')
    try:
        pic = os.path.join(tmp, 'pic.png')
        Image.new('RGBA', (200, 100), (200, 30, 30, 255)).save(pic)
        spot = lambda n, x, y: dict(n=n, kind='field', picture=pic, paint=True, x=x, y=y, w=4, h=2, turn=0)
        log = []
        mm = _stk_manager(tmp, log)
        for pid, a, b in (('pack-a', spot(1, 40, 40), spot(2, 50, 35)), ('pack-b', spot(1, 35, 50), spot(2, 60, 60))):
            d, _ = _stk_pack(tmp, pid, 21, [a, b])
            mm.add(d); mm.enable(pid)
        files, added = mm.apply(out_dir=os.path.join(tmp, 'out'))
        (dae,) = _stk_built(files, added, 'Stadium21', 'Stadium21/export/Stadium21.DAE')
        V = SV.Visual(dae)
        for m in ('pack_a_Sticker1', 'pack_a_Sticker2', 'pack_b_Sticker1', 'pack_b_Sticker2'):
            V.find_mesh(m)
        for t in ('pack-a_1', 'pack-a_2', 'pack-b_1', 'pack-b_2', 'pack-a_Matte_RGH', 'pack-b_Matte_RGH'):
            assert len(_stk_built(files, added, 'Stadium21', f'_Mods/{t}' + ('.png' if 'Matte' in t else '_ALBA.png'))) == 1, t
        assert not any('conflict' in s or 'left out' in s for s in log), [s for s in log if 'conflict' in s or 'left' in s]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test
def sticker_missing_template_refused():
    # Stickers are made for the parks as the game ships them: when another enabled mod changes a piece a sticker
    # copies or is lit from (here a mod hiding HomeBaseDecal), apply leaves that sticker out with a message naming
    # the park and the piece; the pack's other ops still apply.
    need_game()
    import json, tempfile, shutil, phyretex
    Image, np, _ = _stk_pil()
    from smb4 import stadiumvis as SV
    tmp = tempfile.mkdtemp(prefix='smb4_stk_')
    try:
        pic = os.path.join(tmp, 'pic.png')
        Image.new('RGBA', (100, 100), (30, 30, 200, 255)).save(pic)
        cut = os.path.join(tmp, 'cutter')
        os.makedirs(cut)
        DAE = 'assets/scenes/baseball/Stadium21/export/Stadium21.DAE'
        json.dump(dict(id='cutter', name='cutter', version='1', ops=[dict(op='mesh_hide', archive='Stadium21',
                                                                          asset=DAE, mesh='HomeBaseDecal')]),
                  open(os.path.join(cut, 'mod.json'), 'w'))
        RGH = 'assets/maps/stadiums/Glass/Glass_WindowsSurface_RGH.png'
        os.makedirs(os.path.join(tmp, 'pk', 'tex'))
        Image.new('L', (256, 256), 0).save(os.path.join(tmp, 'pk', 'tex', 'black.png'))
        d, _ = _stk_pack(tmp, 'pk', 21, [dict(n=1, kind='field', picture=pic, paint=False, x=43.84, y=43.84, w=4, h=4)],
                         extra=[dict(op='texture', archive='Stadium21', asset=RGH, png='tex/black.png')])
        log = []
        mm = _stk_manager(tmp, log)
        mm.add(cut); mm.add(d)
        mm.enable('cutter'); mm.enable('pk')
        files, added = mm.apply(out_dir=os.path.join(tmp, 'out'))
        msg = [s for s in log if 'left out' in s]
        assert len(msg) == 1 and 'pk_Sticker1' in msg[0] and 'Stadium21' in msg[0] and 'HomeBaseDecal' in msg[0], log
        (dae,) = _stk_built(files, added, 'Stadium21', DAE[7:])
        try:
            SV.Visual(dae).find_mesh('pk_Sticker1')
            raise AssertionError('sticker built')
        except KeyError:
            pass
        assert not _stk_built(files, added, 'Stadium21', '_Mods/pk_1_ALBA.png')
        (rgh,) = _stk_built(files, added, 'Stadium21', RGH)
        assert np.asarray(phyretex.to_image(phyretex.parse(rgh)).convert('L')).max() < 8      # the texture op applied
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@test
def sticker_wall_op_builds():
    # sticker_wall ("Only this spot"): smb4mm builds the quad from the player's own park at apply time. Motor Yard's
    # outfield wall (WallHigh_02, Detroit_FieldWall01) is ONE place showing each panel several times: panel B1 shows
    # 3 times on the CF section; the middle one (spot 2) sits on the CF line, where ST1 measured the padded face at
    # 123.105 m: the quad is 3 cm in front of it (ST1 sticker C plane), faces home, picture right = the viewer's
    # right, and lies on the flat face (z 0.2..3.2). Unknown panel -> ModError naming it.
    need_game()
    import json, math, tempfile, shutil
    Image, np, _ = _stk_pil()
    from smb4 import stickers as S, stadiumvis as SV, modmgr as M
    import numpy as np
    tex = 'assets/maps/stadiums/_Detroit/Detroit_FieldWall01_ALB.png'
    spots = S.wall_spots(5, tex, 'B1', 0, smb4paths.ASSETS)
    assert S._wall_walk(5, tex, smb4paths.ASSETS, None) is S._wall_walk(5, tex, smb4paths.ASSETS, None)   # memo (Prev/Next)
    cf = [s for s in spots if 38 < s['angle'] < 50]
    assert [round(s['angle']) for s in cf] == [38, 44, 49], [round(s['angle'], 1) for s in spots]
    sp = cf[1]
    q = sp['quad']
    n = np.cross(q[1] - q[0], q[3] - q[0]); n /= np.linalg.norm(n)
    r2 = math.sqrt(0.5)
    d = np.array([r2, r2, 0])
    t = q[0] @ n / (d @ n)                                       # where the quad's plane crosses the CF line
    assert abs(t - 123.075) < 0.02, t
    assert n @ -d > 0.99                                         # faces home
    right = (q[1] - q[0]) / np.linalg.norm(q[1] - q[0])
    assert right @ np.array([r2, -r2, 0]) > 0.99                 # the viewer's right (towards the RF line)
    assert 0.2 <= q[:, 2].min() and q[:, 2].max() <= 3.2 and abs(np.linalg.norm(q[1] - q[0]) - 3.03) < 0.05
    assert (sp['mesh'], sp['segment']) == ('WallHigh_02', 0)
    tmp = tempfile.mkdtemp(prefix='smb4_stk_')
    try:
        pk = os.path.join(tmp, 'wallpk')
        os.makedirs(os.path.join(pk, 'tex'))
        Image.new('RGBA', (1024, 1024), (250, 200, 0, 255)).save(os.path.join(pk, 'tex', 'w.png'))
        op = dict(op='sticker_wall', stadium='Stadium05', mesh='wallpk_Sticker1', texture=tex, panel='B1', place=0,
                  spot=[s is sp for s in spots].index(True), picture='tex/w.png')
        def write(o):
            json.dump(dict(id='wallpk', name='w', version='1', ops=[o]), open(os.path.join(pk, 'mod.json'), 'w'))
        write(dict(op, panel='Z9'))
        try:
            M.load_mod(pk); raise AssertionError('Z9 accepted')
        except M.ModError as e:
            assert 'Z9' in str(e), e
        write(op)
        assert M.looks_only(M.load_mod(pk)) and M.is_texture_pack(M.load_mod(pk))
        log = []
        mm = _stk_manager(tmp, log)
        mm.add(pk); mm.enable('wallpk')
        files, added = mm.apply(out_dir=os.path.join(tmp, 'out'))
        (dae,) = _stk_built(files, added, 'Stadium05', 'Stadium05/export/Stadium05.DAE')
        p, _, _ = _stk_mesh(SV.Visual(dae), 'wallpk_Sticker1')
        assert all(np.linalg.norm(p - c, axis=1).min() < 0.05 for c in q), (p, q)
        for lv in 'ABC':
            assert _stk_built(files, added, 'Stadium05' + lv, f'Stadium05{lv}.plv')
        write(dict(op, spot=99))
        mm.add(pk)
        mm.apply(out_dir=os.path.join(tmp, 'out2'))
        assert any('left out' in s and 'spot' in s for s in log), log
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sticker_wall_shows_panel_behind():
    # T8 in game: the wall shader ignores alpha, so a wall sticker's see-through parts came out BLACK. wall_ops now
    # lays the picture over the stock panel (read from the player's install at apply time, never stored in the
    # pack): see-through corners = the panel's own pixels, the picture's opaque centre kept, fully opaque.
    need_game()
    import tempfile, shutil
    Image, np, _ = _stk_pil()
    from smb4 import stickers as S
    tex = 'assets/maps/stadiums/_Detroit/Detroit_FieldWall01_ALB.png'
    tmp = tempfile.mkdtemp(prefix='smb4_stk_')
    try:
        pic = Image.new('RGBA', (1024, 1024), (0, 0, 0, 0))
        pic.paste((200, 20, 20, 255), (412, 412, 612, 612))
        os.makedirs(os.path.join(tmp, 'tex'))
        pic.save(os.path.join(tmp, 'tex', 'p.png'))
        op = dict(op='sticker_wall', stadium='Stadium05', mesh='pk_Sticker4', texture=tex, panel='B2', place=0,
                  picture='tex/p.png')
        ops = S.wall_ops(op, tmp, smb4paths.ASSETS, os.path.join(tmp, 'w'))
        (ta,) = [o for o in ops if o['op'] == 'texture_add']
        out = np.asarray(Image.open(os.path.join(tmp, ta['png'])).convert('RGBA'), np.int32)
        assert out.shape == (1024, 1024, 4) and out[..., 3].min() == 255
        assert (abs(out[512, 512, :3] - [200, 20, 20]) <= 1).all()
        back = np.asarray(S._panel_backdrop('Stadium05', tex, 'B2', smb4paths.ASSETS, None), np.int32)
        assert np.abs(out[:300, :300, :3] - back[:300, :300, :3]).max() <= 1
        assert back[..., :3].mean() > 20                                # the green wall, not black
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sticker_reads_originals_while_modded():
    # Stickers are placed on the park as the game ships it, also while a stadium mod is applied: smb4mm keeps the
    # original chunks in the game folder (new chunks get new names; only the .mt.index is replaced, its backup is in
    # the state), so stickers.original_index (Texture Tool) and Manager._stickers (apply) read the stock park.
    # Here: a scratch assets folder (chunks hard-linked from the install, read-only use; indexes copied), a mod that
    # lifts FieldGrass to z 1 m and cuts Motor Yard's outfield wall, applied there; the readers still see z 0.06 and
    # the wall's B1 spots, the live install the modded park.
    need_game()
    import json, shutil, tempfile
    from smb4.modmgr import Manager, parse_index
    from smb4 import stickers as S
    import numpy as np
    from PIL import Image
    A = smb4paths.ASSETS
    tmp = tempfile.mkdtemp(prefix='smb4_stk_orig_')
    old = os.environ.get('SMB4MM_HOME')
    try:
        fake, home = os.path.join(tmp, 'assets'), os.path.join(tmp, 'home')
        os.makedirs(fake)
        for a in ('Stadium05', 'Stadium05A', 'Stadium05B', 'Stadium05C', 'StadiumShared', 'StaticAssetsStadiumShared'):
            shutil.copyfile(os.path.join(A, a + '.mt.index'), os.path.join(fake, a + '.mt.index'))
            for n in parse_index(open(os.path.join(A, a + '.mt.index'), 'rb').read()):
                if os.path.exists(os.path.join(fake, n)):
                    continue                                       # an index may name a chunk twice
                try:
                    os.link(os.path.join(A, n), os.path.join(fake, n))
                except OSError:
                    shutil.copyfile(os.path.join(A, n), os.path.join(fake, n))
        os.environ['SMB4MM_HOME'] = home
        m = os.path.join(tmp, 'lift')
        os.makedirs(m)
        open(os.path.join(m, 'g.obj'), 'w').write('v -30 1 30\nv 120 1 30\nv 120 1 -120\nv -30 1 -120\n'
                                                  'vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nf 1/1 2/2 3/3 4/4\n')
        D = 'assets/scenes/baseball/Stadium05/export/Stadium05.DAE'
        json.dump(dict(id='lift', name='lift', version='1', ops=[
            dict(op='mesh', archive='Stadium05', asset=D, mesh='FieldGrass', obj='g.obj', grow_bounds=True),
            dict(op='mesh_cut', archive='Stadium05', asset=D, mesh='WallHigh_02', region={'z': [-100, 100]})]),
            open(os.path.join(m, 'mod.json'), 'w'))
        mm = Manager(home=home, assets=fake, check_running=False, on_log=lambda s: None, saves=False)
        mm.add(m); mm.enable('lift'); mm.apply()
        assert open(os.path.join(fake, 'Stadium05.mt.index'), 'rb').read() != open(os.path.join(A, 'Stadium05.mt.index'), 'rb').read()
        ix = S.original_index(fake)
        assert ix('Stadium05').startswith(home) and ix('StadiumShared') == os.path.join(fake, 'StadiumShared.mt.index')
        assert abs(S.park_setup(5, fake)['top'] - 1.0) < 1e-3                          # live: the modded park
        assert abs(S.park_setup(5, fake, ix)['top'] - 0.06) < 1e-3                     # original
        cache = os.path.join(tmp, 'cache')
        assert abs(S.field_z(5, fake, cache, ix) - 0.09) < 1e-6
        assert abs(S.field_z(5, fake, cache) - 1.03) < 1e-3                            # (cache keyed per source)
        tex = 'assets/maps/stadiums/_Detroit/Detroit_FieldWall01_ALB.png'
        stock = S.wall_spots(5, tex, 'B1', 0, A)
        got = S.wall_spots(5, tex, 'B1', 0, fake, index=ix)
        assert len(got) == len(stock) and all(np.allclose(a['quad'], b['quad']) for a, b in zip(got, stock))
        try:
            live = S.wall_spots(5, tex, 'B1', 0, fake)
        except S.StickerError:
            live = []
        assert len(live) < len(stock), len(live)
        pk = os.path.join(tmp, 'pk')
        os.makedirs(os.path.join(pk, 'tex'))
        Image.new('RGBA', (64, 64), (255, 0, 0, 255)).save(os.path.join(pk, 'tex', 'w.png'))   # wall_ops reads it (T8 backdrop)
        op = dict(op='sticker_wall', stadium='Stadium05', mesh='pk_Sticker1', texture=tex, panel='B1', place=0,
                  spot=1, picture='tex/w.png')
        out = mm._stickers({('archive', 'Stadium05', 'sticker_wall:pk_Sticker1'): ('pk', op, pk)}, os.path.join(tmp, 'w'))
        (o,) = [o for _, o, _ in out.values() if o['op'] == 'mesh']
        v = [[float(x) for x in ln.split()[1:]] for ln in open(o['obj']) if ln.startswith('v ')]   # OBJ Y up
        assert np.allclose(v, [[x, z, -y] for x, y, z in stock[1]['quad']], atol=1e-3)            # the stock spot
    finally:
        if old is None:
            os.environ.pop('SMB4MM_HOME', None)
        else:
            os.environ['SMB4MM_HOME'] = old
        shutil.rmtree(tmp, ignore_errors=True)

# ---------------------------------------------------------------- sound packs (Sound Tool, 2026-12-20)
_SOUND_INDEX = {}
def _sound_index():
    """The real banks' index, built once per run (read-only)."""
    need_game()
    from smb4 import sounds
    if 'i' not in _SOUND_INDEX:
        _SOUND_INDEX['i'] = sounds.build_index(os.path.join(smb4paths.ASSETS, 'audio', 'wwise'))
    return _SOUND_INDEX['i']

@test
def sound_index_counts():
    # Every sound a bank can play (embedded DIDX media, Sound/MusicTrack sources) is in the index and in a group of
    # its bank's tab; no embedded id is in two banks; prefetched (stream type 1) sources are flagged.
    import wwbank, wwpatch
    from smb4 import sounds
    I = _sound_index()
    ww = os.path.join(smb4paths.ASSETS, 'audio', 'wwise')
    tab_of = {b: t for t, _, bs in sounds.TABS for b in bs}
    assert set(I['tabs']) == {t for t, _, _ in sounds.TABS}
    assert all(I['tabs'][t] for t in I['tabs']), {t: len(g) for t, g in I['tabs'].items()}
    emb, pre, per_bank = {}, set(), {}
    for b in tab_of:
        bank = wwbank.read(os.path.join(ww, b))
        ids = set(bank['didx']) | {sid for _, _, _, _, sid in wwpatch.stream_sources(bank)}
        per_bank[b] = ids
        for m in bank['didx']:
            assert m not in emb, (m, emb.get(m), b)
            emb[m] = b
        pre |= {sid for _, _, _, st, sid in wwpatch.stream_sources(bank) if st == 1}
        for m in ids:
            e = I['media'][str(m)]
            assert e['groups'], m
            for g in e['groups']:
                G = I['groups'][g]
                assert G['tab'] == tab_of[G['bank']] and m in G['media'], (m, g)
            assert any(I['groups'][g]['bank'] == b for g in e['groups']), (m, b)
    for m, b in emb.items():
        assert I['media'][str(m)]['kind'] == 'embedded' and I['media'][str(m)]['bank'] == b, m
    assert {int(k) for k, e in I['media'].items() if e['prefetched']} == pre and len(pre) == 6, len(pre)
    ann = set()
    for g in I['tabs']['announcer']:
        ann |= set(I['groups'][g]['media'])
    assert ann == per_bank['sb_vo_announcer.bnk'], (len(ann), len(per_bank['sb_vo_announcer.bnk']))
    e = I['media']['33139349']
    assert e['bank'] == 'sb_sfx_foley.bnk' and abs(e['seconds'] - 1.5) < 0.01, e   # 72000 samples at 48 kHz

@test
def sound_index_known_group():
    # PLAY_SFX_BAT_BALL_IMPACT_HIT (MODLOG 2026-11-24) reaches every hit sound the aluminum-bat mod replaces.
    import json, wwbank
    I = _sound_index()
    ev = wwbank.fnv1('PLAY_SFX_BAT_BALL_IMPACT_HIT')
    assert ev == 0xa373a228
    reached = {m for g in I['groups'].values() if ev in g['events'] for m in g['media']}
    mod = json.load(open(lab_pkg('mods/packages/aluminum-bat/mod.json')))
    hit = {op['media'] for op in mod['ops'] if op['op'] == 'wwise'}
    assert len(hit) >= 30 and hit <= reached, (len(hit), len(hit & reached))

@test
def sound_index_switch_labels():
    # 2026-12-21: bat hits = Switch HIT/BUNT -> Switch SWEETSPOT/other -> Layers (+ Switch HIGH/LOW). Groups that play
    # together are "layer n", shortest first; switch states (our guessed names) go in the label.
    import os, smb4paths
    from smb4 import sounds
    need_game()
    I = sounds.build_index(os.path.join(smb4paths.ASSETS, 'audio', 'wwise'))
    L = lambda c: I['groups']['sb_sfx_foley:%d' % c]['label']
    assert L(587751728) == 'Bat ball impact hit \u00b7 Sweetspot \u00b7 layer 1', L(587751728)
    assert L(706190193) == 'Bat ball impact hit \u00b7 Sweetspot \u00b7 layer 6', L(706190193)
    assert L(719664097) == 'Bat ball impact hit \u00b7 Sweetspot \u00b7 High', L(719664097)
    assert L(677069537) == 'Bat ball impact hit \u00b7 Sweetspot \u00b7 Low', L(677069537)
    assert L(61519355).startswith('Bat ball impact hit \u00b7 other \u00b7 layer '), L(61519355)
    assert L(31611825).startswith('Bat ball impact bunt \u00b7 layer '), L(31611825)
    foley = [g['label'] for g in I['groups'].values() if g['bank'] == 'sb_sfx_foley.bnk']
    assert len(foley) == len(set(foley))
    um = [g['label'] for g in I['groups'].values() if g['tab'] == 'umpire']
    assert not any(' \u00b7 other' in l for l in um), [l for l in um if 'other' in l][:3]   # no named state there
    bt = [g['label'] for g in I['groups'].values() if g['tab'] == 'bat']
    assert any(' \u00b7 Grass' in l for l in bt) and any(' \u00b7 Dirt' in l for l in bt), bt[:5]   # surfaces
    assert 2822491695 in sounds.switch_ids(os.path.join(smb4paths.ASSETS, 'audio', 'wwise'))

@test
def sound_index_paging():
    from smb4 import sounds
    I = _sound_index()
    t0 = time.time()
    p = sounds.groups_page(I, 'announcer', 0)
    assert 0 < len(p['groups']) <= 200 and p['more'] == (len(I['tabs']['announcer']) > 200)
    big = max(I['tabs']['announcer'], key=lambda g: len(I['groups'][g]['media']))
    s = sounds.sounds_page(I, big, 0)
    assert len(s['sounds']) == min(200, len(I['groups'][big]['media'])) and s['more'] == (len(I['groups'][big]['media']) > 200)
    r = s['sounds'][0]
    assert set(r) >= {'id', 'seconds', 'music', 'locked', 'why', 'also'}, r
    assert time.time() - t0 < 1.0, time.time() - t0
    hit = sounds.search(I, '33139349')
    assert any(r['id'] == 33139349 for r in hit['sounds']), hit
    # streamed lengths are read lazily (the build never opens 39k loose .wem files): a page with ww_dir fills them
    ump = I['tabs']['umpire'][0]
    assert all(I['media'][str(m)]['seconds'] == 0 for m in I['groups'][ump]['media'])
    rows = sounds.sounds_page(I, ump, 0, ww_dir=os.path.join(smb4paths.ASSETS, 'audio', 'wwise'))['sounds']
    assert rows and all(r['seconds'] > 0 for r in rows), rows[:3]

@test
def sound_names_known():
    # soundnames.json: our own brute-force guesses (never exe-derived); every key is the FNV-1 hash of its name and an
    # object id in some bank. Group labels use them ("Bat ball impact hit ...").
    import wwbank
    from smb4 import sounds
    N = sounds.load_names()
    for n in ('PLAY_SFX_BAT_BALL_IMPACT_HIT', 'PLAY_SFX_BAT_BALL_IMPACT_BUNT', 'PLAY_SFX_BAT_BREAK', 'PLAY_SFX_BAT_DROP',
              'PLAY_SFX_BAT_DROP_DIRT', 'PLAY_SFX_BAT_SWING', 'PLAY_SFX_BAT_THROW', 'PLAY_SFX_BALL_THROW'):
        assert N.get(wwbank.fnv1(n)) == n, n
    assert all(wwbank.fnv1(v) == k for k, v in N.items())
    assert sounds.pretty('PLAY_SFX_BAT_BREAK') == 'Bat break'
    need_game()
    ww = os.path.join(smb4paths.ASSETS, 'audio', 'wwise')
    ids = set()
    for _, _, bs in sounds.TABS:
        for b in bs:
            ids |= {oid for _, oid, _, _ in wwbank.read(os.path.join(ww, b))['hirc']}
    ids |= sounds.switch_ids(ww)                     # switch state names too (2026-12-21)
    assert set(N) <= ids, set(N) - ids
    I = sounds.build_index(ww, N)
    ev = wwbank.fnv1('PLAY_SFX_BAT_BREAK')
    labs = [g['label'] for g in I['groups'].values() if ev in g['events']]
    assert labs and all(l.startswith('Bat break') for l in labs), labs

@test
def sound_names_guesser():
    # tools/soundnames.py rediscovers the 8 MODLOG names from patterns x its built-in words (incremental FNV-1).
    import wwbank, soundnames
    want = {wwbank.fnv1(n): n for n in sounds_known_names()}
    got = soundnames.guess(set(want), words='BAT BALL IMPACT HIT BUNT BREAK DROP DIRT SWING THROW'.split(),
                           prefixes=('PLAY_', 'PLAY_SFX_'), depth=4)
    assert got == want, set(want.values()) - set(got.values())
def sounds_known_names():
    return ('PLAY_SFX_BAT_BALL_IMPACT_HIT', 'PLAY_SFX_BAT_BALL_IMPACT_BUNT', 'PLAY_SFX_BAT_BREAK', 'PLAY_SFX_BAT_DROP',
            'PLAY_SFX_BAT_DROP_DIRT', 'PLAY_SFX_BAT_SWING', 'PLAY_SFX_BAT_THROW', 'PLAY_SFX_BALL_THROW')

def _riff(path, tag, ch, rate, bits, data):
    fmt = struct.pack('<HHIIHH', tag, ch, rate, rate * ch * bits // 8, ch * bits // 8, bits)
    with open(path, 'wb') as f:
        f.write(b'RIFF' + struct.pack('<I', 4 + 8 + len(fmt) + 8 + len(data)) + b'WAVE' + b'fmt ' +
                struct.pack('<I', len(fmt)) + fmt + b'data' + struct.pack('<I', len(data)) + data)

@test
def sound_wav_convert():
    # to_pack_wav: 8-bit unsigned / 24-bit / float / 6-channel WAVs -> 16-bit, at most stereo, same peak; empty or
    # not-a-WAV files -> a plain ModError (shown to the player as is).
    import tempfile, shutil
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4 import sounds, edits
    from smb4.modmgr import ModError
    tmp = tempfile.mkdtemp(prefix='smb4_wav_')
    try:
        t = np.sin(np.linspace(0, 200 * np.pi, 4800)) * 0.5
        cases = {
            'u8.wav': (1, 1, 8, (t * 127 + 128).astype(np.uint8).tobytes()),
            's24.wav': (1, 1, 24, b''.join(int(v * 8388607).to_bytes(3, 'little', signed=True) for v in t)),
            'f32.wav': (3, 1, 32, t.astype('<f4').tobytes()),
            'six.wav': (1, 6, 16, np.repeat((t * 32767).astype('<i2')[:, None], 6, 1).tobytes()),
        }
        for name, (tag, ch, bits, data) in cases.items():
            src, dst = os.path.join(tmp, name), os.path.join(tmp, 'out_' + name)
            _riff(src, tag, ch, 22050, bits, data)
            info = sounds.to_pack_wav(src, dst)
            x, sr = edits.read_wav(dst)
            assert sr == 22050 and x.shape[1] == min(ch, 2) and info['channels'] == x.shape[1], (name, x.shape)
            assert abs(np.abs(x).max() - 0.5) < 0.01, (name, np.abs(x).max())
            assert abs(info['seconds'] - 4800 / 22050) < 1e-3, info
        _riff(os.path.join(tmp, 'empty.wav'), 1, 1, 22050, 16, b'')
        open(os.path.join(tmp, 'text.wav'), 'w').write('not a sound')
        for bad in ('empty.wav', 'text.wav'):
            try:
                sounds.to_pack_wav(os.path.join(tmp, bad), os.path.join(tmp, 'x.wav'))
                raise AssertionError(bad + ' accepted')
            except ModError as e:
                assert 'Traceback' not in str(e) and bad in str(e), str(e)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sound_preview():
    # preview_wav decodes an embedded (foley) and a streamed (umpire) original into the cache once.
    import tempfile, shutil
    from smb4 import sounds, edits
    I = _sound_index()
    try:
        edits.find_vgmstream()
    except edits.EditError:
        raise Skip('vgmstream not found')
    stream = next(int(k) for k, e in I['media'].items() if e['bank'] == 'sb_vo_umpire.bnk' and e['kind'] == 'stream'
                  and not e['prefetched'])
    tmp = tempfile.mkdtemp(prefix='smb4_prev_')
    try:
        for mid in (33139349, stream):
            p = sounds.preview_wav(I, mid, smb4paths.ASSETS, tmp)
            x, sr = edits.read_wav(p)
            assert len(x) > 0 and sr > 0, mid
            t = os.path.getmtime(p)
            assert sounds.preview_wav(I, mid, smb4paths.ASSETS, tmp) == p and os.path.getmtime(p) == t
        url = sounds.wav_data_url(p)
        assert url.startswith('data:audio/wav;base64,')
        # a prefetched sound plays whole: from its loose .wem, not the start stored in the bank
        pre = next(int(k) for k, e in I['media'].items() if e['prefetched'])
        x, sr = edits.read_wav(sounds.preview_wav(I, pre, smb4paths.ASSETS, tmp))
        y, ysr = edits.decode_wem(open(os.path.join(smb4paths.ASSETS, 'audio', 'wwise', '%d.wem' % pre), 'rb').read())
        assert len(x) == len(y), (len(x), len(y))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def _tone(path, hz, secs=0.4, sr=48000):
    import site; sys.path.append(site.getusersitepackages())
    import numpy as np
    from smb4 import edits as E
    t = np.arange(int(secs * sr)) / sr
    E.write_wav(path, (0.4 * np.sin(2 * np.pi * hz * t))[:, None].astype(np.float32), sr)
    return path

def _peak_hz(x, sr):
    import numpy as np
    spec = np.abs(np.fft.rfft(x[:, 0]))
    return np.argmax(spec) * sr / (2 * (len(spec) - 1))

@test
def soundpack_round_trip():
    # A sound pack = mod.json (made_with "SMB4 Sound Tool", wwise op for embedded, stream op for streamed media) +
    # audio/<id>.wav (16-bit) in the pack folder; re-saving an opened pack bumps the version and keeps one zip.
    # vgmstream is not needed to save or open (only to play originals).
    import json, shutil, tempfile, zipfile
    from smb4 import soundpack, edits
    I = _sound_index()
    stream = next(int(k) for k, e in I['media'].items() if e['bank'] == 'sb_vo_umpire.bnk' and e['kind'] == 'stream'
                  and not e['prefetched'])
    tmp = tempfile.mkdtemp(prefix='smb4_sp_')
    old = os.environ.get('SMB4_VGMSTREAM'), os.environ.get('SMB4_TEXTURE_PACKS')
    os.environ['SMB4_VGMSTREAM'] = os.path.join(tmp, 'missing.exe')
    os.environ['SMB4_TEXTURE_PACKS'] = folder = os.path.join(tmp, 'packs')
    try:
        a, b = _tone(os.path.join(tmp, 'a.wav'), 1000), _tone(os.path.join(tmp, 'b.wav'), 2000)
        mod = soundpack.save_pack({'name': 'My Sounds', 'author': 'me', 'items': {33139349: a, stream: b}}, I)
        assert mod['made_with'] == 'SMB4 Sound Tool' and mod['version'] == '1.0.0', mod
        assert sorted(mod['ops'], key=lambda o: o['media']) == sorted([
            {'op': 'wwise', 'bank': 'audio/wwise/sb_sfx_foley.bnk', 'media': 33139349, 'wav': 'audio/33139349.wav'},
            {'op': 'stream', 'media': stream, 'wav': 'audio/%d.wav' % stream}], key=lambda o: o['media']), mod['ops']
        zips = [f for f in os.listdir(folder) if f.endswith('.zip')]
        assert zips == ['My Sounds.zip'], zips
        z = os.path.join(folder, zips[0])
        with zipfile.ZipFile(z) as zf:
            assert sorted(zf.namelist()) == sorted(['mod.json', 'audio/33139349.wav', 'audio/%d.wav' % stream])
        p = soundpack.read_pack(z)
        assert (p['name'], p['author'], p['version'], p['file']) == ('My Sounds', 'me', '1.0.0', z)
        assert set(p['items']) == {33139349, stream}
        x, sr = edits.read_wav(p['items'][stream])
        assert abs(_peak_hz(x, sr) - 2000) < 10
        mod2 = soundpack.save_pack(p, I)
        assert mod2['version'] == '1.0.1' and mod2['id'] == mod['id']
        assert [f for f in os.listdir(folder) if f.endswith('.zip')] == ['My Sounds.zip']
        try:
            soundpack.save_pack({'name': 'Empty', 'items': {}}, I)
            raise AssertionError('empty pack saved')
        except Exception as e:
            assert 'Nothing replaced yet' in str(e), e
    finally:
        for k, v in zip(('SMB4_VGMSTREAM', 'SMB4_TEXTURE_PACKS'), old):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)

@test
def soundpack_kinds():
    # The pack folder lists texture and sound packs (kind), never ordinary mods (aluminum-bat has sound ops too);
    # each tool refuses the other kind with a plain reason.
    import json, shutil, tempfile
    from smb4 import soundpack, packs, texturetool, logotool
    from smb4.modmgr import is_pack, load_mod, ModError
    I = _sound_index()
    tmp = tempfile.mkdtemp(prefix='smb4_kinds_')
    old = os.environ.get('SMB4_TEXTURE_PACKS')
    os.environ['SMB4_TEXTURE_PACKS'] = folder = os.path.join(tmp, 'packs')
    try:
        soundpack.save_pack({'name': 'Snd', 'items': {33139349: _tone(os.path.join(tmp, 'a.wav'), 1000)}}, I)
        tp = os.path.join(tmp, 'tp'); os.makedirs(os.path.join(tp, 'tex'))
        open(os.path.join(tp, 'tex', 'a.png'), 'wb').write(b'x')
        json.dump({'id': 'tp', 'name': 'Tex', 'version': '1.0.0', 'made_with': 'SMB4 Texture Tool', 'ops': [
            {'op': 'loose', 'path': 'characters/x.png.mt.stream', 'png': 'tex/a.png'}]}, open(os.path.join(tp, 'mod.json'), 'w'))
        logotool.zip_package(tp, os.path.join(folder, 'Tex.zip'))
        logotool.zip_package(lab_pkg('mods/packages/aluminum-bat'), os.path.join(folder, 'Bat.zip'))
        rows = {r['name']: r for r in packs.scan()}
        assert rows['Snd']['ok'] and rows['Snd']['kind'] == 'sound', rows['Snd']
        assert rows['Tex']['ok'] and rows['Tex']['kind'] == 'texture', rows['Tex']
        assert not rows['Aluminum bat']['ok'], rows['Aluminum bat']
        assert not is_pack(load_mod(os.path.join(ROOT, 'mods', 'packages', 'aluminum-bat')))
        for fn, z in ((texturetool.read_pack, 'Snd.zip'), (soundpack.read_pack, 'Tex.zip')):
            try:
                fn(os.path.join(folder, z))
                raise AssertionError(z + ' opened')
            except (ModError, ValueError) as e:
                assert 'Traceback' not in str(e) and ('Texture Tool' in str(e) or 'Sound Tool' in str(e)
                                                      or 'texture pack' in str(e)), str(e)
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
        shutil.rmtree(tmp, ignore_errors=True)

@test
def soundpack_applies():
    # Two sound packs on, both replacing the same embedded sound: the top one wins in the bank; restore = original.
    import shutil, tempfile
    from smb4 import soundpack, edits as E
    import wwbank
    from smb4.modmgr import Manager
    I = _sound_index()
    try:
        E.find_vgmstream()
    except E.EditError:
        raise Skip('vgmstream not found')
    mid = next(int(k) for k, e in I['media'].items() if e['bank'] == 'sb_alwaysloaded.bnk' and e['kind'] == 'embedded'
               and not e['prefetched'])
    tmp = tempfile.mkdtemp(prefix='smb4_spapply_')
    old = os.environ.get('SMB4_TEXTURE_PACKS')
    os.environ['SMB4_TEXTURE_PACKS'] = os.path.join(tmp, 'packs')
    try:
        fake = os.path.join(tmp, 'assets'); os.makedirs(os.path.join(fake, 'audio', 'wwise'))
        rel = 'audio/wwise/sb_alwaysloaded.bnk'
        shutil.copyfile(os.path.join(smb4paths.ASSETS, rel), os.path.join(fake, rel))
        before = open(os.path.join(fake, rel), 'rb').read()
        low = soundpack.save_pack({'name': 'Low', 'items': {mid: _tone(os.path.join(tmp, 'l.wav'), 500)}}, I)
        top = soundpack.save_pack({'name': 'Top', 'items': {mid: _tone(os.path.join(tmp, 't.wav'), 3000)}}, I)
        mm = Manager(home=os.path.join(tmp, 'home'), assets=fake, check_running=False, on_log=lambda s: None)
        mm.set_texture_packs([top['id'], low['id']])
        mm.apply()
        x, sr = E.decode_wem(wwbank.media(wwbank.read(os.path.join(fake, rel)), mid))
        assert abs(_peak_hz(x, sr) - 3000) < 20, _peak_hz(x, sr)
        mm.restore()
        assert open(os.path.join(fake, rel), 'rb').read() == before
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sound_api_flow():
    # The Sound Tool window's API without a window: 9 tabs, replace a bat sound, save into the pack folder, reopen it;
    # a prefetched sound is refused in plain words.
    import shutil, tempfile
    import smb4sound_api
    I = _sound_index()
    pre = next(int(k) for k, e in I['media'].items() if e['prefetched'])
    tmp = tempfile.mkdtemp(prefix='smb4_sapi_')
    old = os.environ.get('SMB4_TEXTURE_PACKS')
    os.environ['SMB4_TEXTURE_PACKS'] = folder = os.path.join(tmp, 'packs')
    try:
        api = smb4sound_api.SoundApi(home=os.path.join(tmp, 'home'), game=smb4.GAME)
        api._load_index()
        st = api.state()['ok']
        assert [t['key'] for t in st['tabs']] == [t for t, _, _ in __import__('smb4.sounds').sounds.TABS] and st['ready']
        g = api.groups('bat', 0)['ok']['groups']
        assert g
        r = api.replace(33139349, _tone(os.path.join(tmp, 'a.wav'), 1000))['ok']
        assert r['mine'] and r['id'] == 33139349, r
        assert api.state()['ok']['replaced'] == 1 and api.state()['ok']['dirty']
        assert api.play_mine(33139349)['ok'].startswith('data:audio/wav;base64,')
        assert any(s['mine'] for s in api.only_mine()['ok']['sounds'])
        api.set_info('Api Pack', 'me')
        saved = api.save()['ok']
        assert os.path.isfile(saved['zip']) and not api.state()['ok']['dirty'], saved
        api.new_pack()
        assert api.state()['ok']['replaced'] == 0
        api.open_pack(saved['zip'])
        st = api.state()['ok']
        assert st['replaced'] == 1 and st['pack']['name'] == 'Api Pack' and not st['dirty'], st
        e = api.replace(pre, _tone(os.path.join(tmp, 'b.wav'), 500))
        assert "can't be replaced yet" in e.get('error', ''), e
        api.undo(33139349)
        assert api.state()['ok']['replaced'] == 0 and api.state()['ok']['dirty']
        ask = api.new_pack()['ok']
        assert ask.get('ask') == 'drop', ask
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
        shutil.rmtree(tmp, ignore_errors=True)

def _sapi(tmp):
    """A SoundApi on the real game with its pack folder in tmp (caller restores SMB4_TEXTURE_PACKS)."""
    import smb4sound_api
    api = smb4sound_api.SoundApi(home=os.path.join(tmp, 'home'), game=smb4.GAME)
    api._ix = _sound_index()
    return api

def _sapi_run(prefix, body):
    import shutil, tempfile
    need_game()
    tmp = tempfile.mkdtemp(prefix=prefix)
    old = os.environ.get('SMB4_TEXTURE_PACKS')
    os.environ['SMB4_TEXTURE_PACKS'] = os.path.join(tmp, 'packs')
    try:
        body(tmp)
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sound_api_close_asks():
    # Closing the Sound Tool with unsaved changes asks first (like the Texture Tool); nothing changed: closes.
    def body(tmp):
        api = _sapi(tmp)
        assert api.close_request()['ok'] == 'close'
        api.replace(33139349, _tone(os.path.join(tmp, 'a.wav'), 1000))
        assert api.close_request()['ok'] == 'ask_unsaved'
        api._saving = True
        assert api.close_request()['ok'] == 'busy'
    _sapi_run('smb4_sclose_', body)

@test
def sound_api_rereplace_dirty():
    # Replacing a sound again after saving (same work file name) still counts as an unsaved change.
    def body(tmp):
        api = _sapi(tmp)
        api.replace(33139349, _tone(os.path.join(tmp, 'a.wav'), 1000))
        api.set_info('Again', 'me')
        assert 'ok' in api.save()
        assert not api.state()['ok']['dirty']
        api.replace(33139349, _tone(os.path.join(tmp, 'b.wav'), 2000))
        assert api.state()['ok']['dirty'] and api.close_request()['ok'] == 'ask_unsaved'
    _sapi_run('smb4_sredo_', body)

@test
def sound_api_two_windows():
    # Two Sound Tool windows keep their own unsaved work: opening the second doesn't wipe the first's WAVs.
    def body(tmp):
        a = _sapi(tmp)
        a.replace(33139349, _tone(os.path.join(tmp, 'a.wav'), 1000))
        _sapi(tmp)
        assert os.path.isfile(a._pack['items'][33139349])
        assert a.play_mine(33139349)['ok'].startswith('data:audio/wav')
    _sapi_run('smb4_stwo_', body)

@test
def sound_api_pick_game_asks():
    # Picking another game folder drops the pack: with unsaved changes it asks first (before any dialog).
    def body(tmp):
        api = _sapi(tmp)
        api.replace(33139349, _tone(os.path.join(tmp, 'a.wav'), 1000))
        ask = api.pick_game()['ok']
        assert isinstance(ask, dict) and ask.get('ask') == 'drop', ask
        assert api.state()['ok']['replaced'] == 1
    _sapi_run('smb4_sgame_', body)

@test
def sound_index_nodata_locked():
    # Streamed sounds with no loose <id>.wem in the game have no sound data: locked with a plain reason, refused.
    from smb4 import sounds, soundpack
    I = _sound_index()
    ww = os.path.join(smb4paths.ASSETS, 'audio', 'wwise')
    have = set(os.listdir(ww))
    gone = [k for k, e in I['media'].items() if e['kind'] == 'stream' and '%s.wem' % k not in have]
    assert gone, 'expected some streamed sounds without a .wem'
    for k in gone:
        r = sounds._row(I, k)
        assert r['locked'] and 'no sound data in this game' in r['why'], r
    try:
        soundpack._op(I, int(gone[0]))
        raise AssertionError('no-data sound accepted')
    except __import__('smb4.modmgr').modmgr.ModError as e:
        assert 'no sound data' in str(e), e

@test
def sound_app_selftest():
    import tempfile, smb4sound_app, smb4texture_app
    need_game()
    assert smb4sound_app.VERSION == smb4texture_app.VERSION
    d = tempfile.mkdtemp(prefix='smb4_sapp_')
    f, old = os.path.join(d, 'out.txt'), os.environ.get('SMB4_TEXTURE_PACKS')
    os.environ['SMB4_TEXTURE_PACKS'] = os.path.join(d, 'packs')     # never the player's pack folder
    try:
        smb4sound_app.main(['--selftest', f])
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
    lines = open(f, encoding='utf-8').read().splitlines()
    assert lines[0].startswith('SMB4 Sound Tool') and sum(':' in l and l.split(':')[1].strip().isdigit()
                                                         for l in lines[1:]) == 9, lines

@test
def sound_mock_covers_api():
    # mock_sound.js fakes every SoundApi method the page can call (so the page can be designed without the game).
    import re, smb4sound_api
    pub = {n for n in dir(smb4sound_api.SoundApi) if not n.startswith('_') and callable(getattr(smb4sound_api.SoundApi, n))}
    mock = open(os.path.join(ROOT, 'tools', 'ui', 'mock_sound.js'), encoding='utf-8').read()
    page = open(os.path.join(ROOT, 'tools', 'ui', 'sound.js'), encoding='utf-8').read()
    missing = {n for n in pub if not re.search(r'\b%s\s*[:(]' % n, mock)}
    assert not missing, missing
    used = set(re.findall(r'api\.(\w+)\(', page))
    assert used <= pub, used - pub

@test
def mm_packs_kinds():
    # The mod manager's Packs window lists texture and sound packs together (kind per row); Edit... opens the
    # matching tool on the pack's zip.
    import json, shutil, tempfile
    import smb4mm_api as A
    from smb4 import soundpack, logotool
    I = _sound_index()
    tmp = tempfile.mkdtemp(prefix='mm_packs_')
    old = os.environ.get('SMB4_TEXTURE_PACKS')
    os.environ['SMB4_TEXTURE_PACKS'] = folder = os.path.join(tmp, 'packs')
    try:
        snd = soundpack.save_pack({'name': 'Snd', 'items': {33139349: _tone(os.path.join(tmp, 'a.wav'), 1000)}}, I)
        tp = os.path.join(tmp, 'tp'); os.makedirs(os.path.join(tp, 'tex'))
        open(os.path.join(tp, 'tex', 'a.png'), 'wb').write(b'x')
        json.dump({'id': 'tp', 'name': 'Tex', 'version': '1.0.0', 'made_with': 'SMB4 Texture Tool', 'ops': [
            {'op': 'loose', 'path': 'characters/x.png.mt.stream', 'png': 'tex/a.png'}]}, open(os.path.join(tp, 'mod.json'), 'w'))
        logotool.zip_package(tp, os.path.join(folder, 'Tex.zip'))
        api = A.MmApi(home=os.path.join(tmp, 'home'), game=smb4.GAME)
        d = api.packs_list()['ok']
        kinds = {r['name']: r['kind'] for r in d['avail']}
        assert kinds == {'Snd': 'sound', 'Tex': 'texture'}, d
        calls = []
        api.open_tool = lambda name, args=(): calls.append((name, list(args))) or {'ok': True}
        api.packs_edit(snd['id']); api.packs_edit('tp')
        assert calls == [('SMB4SoundTool', ['--open', os.path.join(folder, 'Snd.zip')]),
                         ('SMB4TextureTool', ['--open', os.path.join(folder, 'Tex.zip')])], calls
    finally:
        if old is None:
            os.environ.pop('SMB4_TEXTURE_PACKS', None)
        else:
            os.environ['SMB4_TEXTURE_PACKS'] = old
        shutil.rmtree(tmp, ignore_errors=True)

@test
def sound_index_rebuilds():
    # load_index reuses index.json while the banks are unchanged and rebuilds after a bank changes (game update).
    import shutil, tempfile
    from smb4 import sounds
    need_game()
    tmp = tempfile.mkdtemp(prefix='smb4_sndidx_')
    try:
        ww, cache = os.path.join(tmp, 'ww'), os.path.join(tmp, 'cache')
        os.makedirs(ww)
        for b in ('sb_sfx_cinematic.bnk', 'sb_vo_umpire.bnk'):
            shutil.copy2(os.path.join(smb4paths.ASSETS, 'audio', 'wwise', b), ww)
        a = sounds.load_index(ww, cache)
        real, calls = sounds.build_index, []
        sounds.build_index = lambda *x, **k: calls.append(1) or real(*x, **k)
        try:
            b = sounds.load_index(ww, cache)
            assert not calls and b == a
            os.utime(os.path.join(ww, 'sb_vo_umpire.bnk'), (1, 1))
            sounds.load_index(ww, cache)
            assert calls == [1]
        finally:
            sounds.build_index = real
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

for _f in sorted(os.listdir(os.path.dirname(os.path.abspath(__file__)))):
    if _f.startswith('t_') and _f.endswith('.py'):
        _p = os.path.join(os.path.dirname(os.path.abspath(__file__)), _f)
        exec(compile(open(_p, encoding='utf-8').read(), _p, 'exec'), globals())

STAMP = os.path.join(ROOT, 'tests', '.last_ok.json')      # what passed last, and how long each test takes (not in git)
ALONE = {'hexbox_addon_offline'}                          # drives a real window: fails when the PC is busy

def tree_key():
    """Names the exact code: committed tools/, tests/, mods/ + every uncommitted change there. None without git."""
    import subprocess
    git = lambda *a: subprocess.run(['git', '-C', ROOT, *a], capture_output=True, check=True).stdout
    dirs = ('tools', 'tests', 'mods')
    try:
        h = hashlib.sha1(b''.join(git('rev-parse', f'HEAD:{d}') for d in dirs) + git('diff', 'HEAD', '--', *dirs))
        for f in git('ls-files', '-oz', '--exclude-standard', '--', *dirs).decode().split('\0'):
            if f:
                h.update(f.encode() + open(os.path.join(ROOT, f), 'rb').read())
        return h.hexdigest()
    except (OSError, subprocess.CalledProcessError):
        return None

def last_ok():
    import json
    try:
        return json.load(open(STAMP, encoding='utf-8'))
    except (OSError, ValueError):
        return {}

def run_all():
    """Every test in a process of its own, the longest first."""
    import json, subprocess
    from concurrent.futures import ThreadPoolExecutor
    old, key, t0 = last_ok(), tree_key(), time.time()
    # shortcut: at most 8 at once (a park test can hold 2 GB); raise it for a PC with more than 32 GB
    n = max(1, min(8, (os.cpu_count() or 2) // 2))
    def one(name):
        t = time.time()
        r = subprocess.run([sys.executable, '-I', os.path.abspath(__file__), '--one=' + name], cwd=ROOT, capture_output=True,
                           text=True, encoding='utf-8', errors='replace', env=dict(os.environ, PYTHONUTF8='1'))
        print(r.stdout.strip().rpartition('\n')[0] + ('\n' + r.stderr.strip() if r.returncode else ''), flush=True)
        return name, r.returncode, r.stdout.startswith('SKIP'), round(time.time() - t, 1)
    names = sorted((t.__name__ for t in TESTS), key=lambda x: -old.get('times', {}).get(x, 5))
    with ThreadPoolExecutor(n) as ex:
        res = list(ex.map(one, [x for x in names if x not in ALONE]))
    res += [one(x) for x in names if x in ALONE]
    bad, skip = [r[0] for r in res if r[1]], sum(r[2] for r in res)
    print(f'{len(res) - len(bad) - skip} passed, {len(bad)} failed' + (f', {skip} skipped' if skip else '') +
          f' in {time.time() - t0:.0f}s' + (': ' + ', '.join(bad) if bad else ''))
    if not bad and key and key == tree_key():              # nobody edited the code while it ran
        old = {'key': key, 'when': time.strftime('%Y-%m-%d %H:%M'), 'passed': len(res) - skip}
    json.dump(dict(old, times={r[0]: r[3] for r in res}), open(STAMP, 'w', encoding='utf-8'))
    return 1 if bad else 0

if __name__ == '__main__':
    pat = sys.argv[1] if len(sys.argv) > 1 else ''
    if not pat:
        sys.exit(run_all())
    if pat == '--quick':
        r = last_ok()
        print(f"full suite: {r['passed']} passed on this exact code ({r['when']}); no need to run it again"
              if r.get('key') and r['key'] == tree_key() else
              'full suite: not run on this exact code yet (python -I tests/run.py)')
        pat = 'build_id_is_known'
    if pat.startswith('--one='):
        TESTS, pat = [t for t in TESTS if t.__name__ == pat[6:]], ''
    if pat == '--serial':
        pat = ''
    if pat.startswith('--part='):                  # --part=2/4: every 4th test, for parallel runs
        k, n = map(int, pat[7:].split('/'))
        TESTS, pat = TESTS[k - 1::n], ''
    ok = bad = skip = 0
    for t in TESTS:
        if pat not in t.__name__: continue
        t0 = time.time()
        try:
            t(); ok += 1; print(f'PASS {t.__name__} ({time.time() - t0:.1f}s)')
        except Skip as e:
            skip += 1; print(f'SKIP {t.__name__}: {e}')
        except Exception as e:
            bad += 1; print(f'FAIL {t.__name__}: {e!r}'); traceback.print_exc(limit=None if pat else 1)
    print(f'{ok} passed, {bad} failed' + (f', {skip} skipped' if skip else '')); sys.exit(1 if bad else 0)
