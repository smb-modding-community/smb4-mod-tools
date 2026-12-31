# Ids of new texture and sound packs (loaded into run.py: test, os are its names).


@test
def texturetool_pack_id_dash_is_underscore():
    # sticker meshes turn "-" into "_" (stickers.names), so a-b and a_b would share mesh names: one id, next number
    from smb4 import stickers, texturetool as T
    assert stickers.names('a-b', 1)[0] == stickers.names('a_b', 1)[0]
    for taken, want in (({'a_b'}, 'a-b-2'), ({'a-b'}, 'a-b-2'), ({'a_b', 'a-b_2'}, 'a-b-3'), ({'a-b', 'a_b_2', 'a_b-3'}, 'a-b-4'),
                        ({'a_c'}, 'a-b')):
        for name in ('a-b', 'a_b', 'A b'):
            got = T.pack_id(name, taken)
            assert got == want, (name, sorted(taken), got, want)
    assert T.pack_id('', {'sound_pack'}, fallback='sound-pack') == 'sound-pack-2'


@test
def texapi_test_pattern_keeps_its_id():
    # making the test pattern again replaces our own last one, also when somebody's a_b spelling of its id is in the library
    import shutil, tempfile
    import smb4texture_api as A
    from smb4 import packs, texturetool as T
    tmp = tempfile.mkdtemp(prefix='packid_')
    env = os.environ.get('SMB4_TEXTURE_PACKS')
    os.environ['SMB4_TEXTURE_PACKS'] = os.path.join(tmp, 'packs')
    scan = packs.scan
    try:
        os.makedirs(os.path.join(tmp, 'home', 'mods', 'yard_test_pattern'))
        api, made = A.TextureApi(home=os.path.join(tmp, 'home'), game=tmp), []
        api._stadium_only = lambda *a: None
        api._open_piece = lambda k: {'width': 64, 'height': 64}
        api._park, api._park_names = 'P', lambda: {'P': 'Yard'}
        api._save_job = lambda pack, *a: made.append(pack['id']) or {'ok': True}
        packs.scan = lambda *a: []
        assert api.test_pattern('k') == {'ok': True} and made == ['yard-test-pattern-2'], made
        packs.scan = lambda *a: [{'id': 'yard-test-pattern', 'made_with': T.MADE_WITH}]
        assert api.test_pattern('k') == {'ok': True} and made[1:] == ['yard-test-pattern'], made
        packs.scan = lambda *a: [{'id': 'yard-test-pattern', 'made_with': 'someone else'}]
        assert api.test_pattern('k') == {'ok': True} and made[2:] == ['yard-test-pattern-2'], made
    finally:
        packs.scan = scan
        os.environ.pop('SMB4_TEXTURE_PACKS', None) if env is None else os.environ.__setitem__('SMB4_TEXTURE_PACKS', env)
        shutil.rmtree(tmp, ignore_errors=True)
