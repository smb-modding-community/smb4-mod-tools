"""SMB4 regression tests. Read-only: they read the installed game and lab copies, never write to the game.
Run: python -I tests/run.py            (all)    python -I tests/run.py physics   (names containing 'physics')
Each test states a verified fact. If one fails after a game update, the fact (and the docs) need re-checking.
Missing inputs SKIP instead of failing: no game found, no test league ("Mega Baseball League", or SMB4_TEST_LEAGUE),
or a lab file not extracted yet (run `python -I tools/setup_lab.py` once). Paths: tools/smb4paths.py."""
import hashlib, os, struct, sys, time, traceback
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import smb4  # noqa: E402
import smb4paths  # noqa: E402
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
    pack = lab('mods/aluminum-bat-pack')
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
        assert mm.extras() == ['smb4addon', 'version.dll']
        if smb4paths.GAME:   # the real game folder right now
            real = Manager(home=os.path.join(tmp, 'home2'), check_running=False, on_log=lambda s: None).extras()
            print(f'    real game folder extras: {real or "none"}')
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
        assert len(mm.save_snapshots()) == M.KEEP_SAVE_BACKUPS
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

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
    r = S.edit_park(p, None, v, {'profile_ft': op['profile_ft'], 'wall_ft': op['wall_ft']})
    assert len(r['phys']) == len(p) and len(r['vis']) == len(v)
    assert S.profile_error_ft(r['R_after'], op) < 12, S.profile_error_ft(r['R_after'], op)
    # P2: 37 ft Monster from 54 deg to the LF pole: padded wall + visible wall 3.2 -> 11.28 m, home-run trigger's low
    # edge 0.52 m under the new top there, center field keeps Motor Yard's 2.7 m; columns forced at 54 and 55 deg
    (a, b, new, old), = r['walls']
    assert (a, b) == (54, 90) and abs(new - 37 / S.FEET) < 1e-6 and abs(old - 3.2) < 0.05, r['walls']
    Wv = r['vis_after']; dv = np.degrees(np.arctan2(Wv[:, 1], Wv[:, 0]))
    assert abs(Wv[(dv > 56) & (dv < 85), 2].max() - new) < 0.05 and Wv[(dv > 38) & (dv < 52), 2].max() < 3.3
    hv = np.asarray([m for m in phyrephys.parse(r['phys'])['meshes'] if m['name'] == 'P_Homerun'][0]['verts'])
    hd = np.degrees(np.arctan2(hv[:, 1], hv[:, 0]))
    assert any(abs(hd - 54) < 0.1) and any(abs(hd - 55) < 0.1)
    assert abs(hv[hd > 56, 2].min() - (2.68 + new - old)) < 0.05 and abs(hv[(hd > 30) & (hd < 54.5), 2].min() - 2.7) < 0.1
    assert r['hr_chord_err_ft'] < 12 and r['vis_vertices'] == 9074 and S.coverage(r['vis_after']) >= 0.75
    hr = [m for m in phyrephys.parse(r['phys'])['meshes'] if m['name'] == 'P_Homerun'][0]
    assert len(hr['verts']) == 28
    # the visible wall stands on the new home-run line (within the band) wherever it was moved
    W = r['vis_after']
    deg = np.degrees(np.arctan2(W[:, 1], W[:, 0]))
    off = np.hypot(W[:, 0], W[:, 1]) - S.r_at(r['R_after'], deg)
    assert np.percentile(np.abs(off), 95) < 2.0, np.percentile(np.abs(off), 95)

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
    assert len(out) == len(b) and r['removed'] == 3818 and r['added'] == len(seats) == 3221
    D = CR.Crowd(out)
    u = ~D.parked
    assert u.sum() == 14467 - 3818 + 3221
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
        # the CLI's package: Toilet (2 layers, own colours) + suggested first free (Pixel Shades, team tint)
        import smb4logo
        pkg = os.path.join(tmp, 'pkg')
        assert smb4logo.main(['--assets', fake, 'new', 'Test logos', png + '=toilet=Test Crest', png, '--out', pkg,
                              '--tint', 'none']) == 0
        m = load_mod(pkg)
        assert [(o['op'], o['component']) for o in m['ops']] == [('logo_component', 'Toilet'),
                                                                 ('logo_component', 'Pixel Shades')], m['ops']
        assert not modcheck.check(pkg).errors
        assert m['ops'][0]['label'] == 'Test Crest' and 'label' not in m['ops'][1]
        m['ops'][1]['tint'] = 'team'
        json.dump({k: v for k, v in m.items() if not k.startswith('_')}, open(os.path.join(pkg, 'mod.json'), 'w'))
        # bad names / duplicates are refused before anything is written
        for bad in ([{'png': png, 'component': 'Nope'}], [{'png': png, 'component': 'Toilet'}] * 2,
                    [{'png': png, 'component': 'We Got Ice'}]):
            try:
                logotool.assign(bad, [n for _, n, _ in logotool.picker_components(assets=fake)]); raise AssertionError(bad)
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
        for d in ('bat-stripes', 'short-porch', 'logo-xbl', '../template'):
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
        import smb4mm_gui as G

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



if __name__ == '__main__':
    pat = sys.argv[1] if len(sys.argv) > 1 else ''
    ok = bad = skip = 0
    for t in TESTS:
        if pat not in t.__name__: continue
        t0 = time.time()
        try:
            t(); ok += 1; print(f'PASS {t.__name__} ({time.time() - t0:.1f}s)')
        except Skip as e:
            skip += 1; print(f'SKIP {t.__name__}: {e}')
        except Exception as e:
            bad += 1; print(f'FAIL {t.__name__}: {e!r}'); traceback.print_exc(limit=1)
    print(f'{ok} passed, {bad} failed' + (f', {skip} skipped' if skip else '')); sys.exit(1 if bad else 0)
