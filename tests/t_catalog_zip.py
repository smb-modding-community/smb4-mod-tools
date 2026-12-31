# A catalog entry that names a ready zip instead of a folder (tools/modcatalog.py). Loaded into run.py: test, os, sys, ROOT are its names.
import contextlib, hashlib, io, json, tempfile

@contextlib.contextmanager
def catalog_with_zip():
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import modcatalog as C
    was = C.ROOT, C.CAT
    with tempfile.TemporaryDirectory(prefix='smb4_catzip_') as d:
        C.ROOT, C.CAT = d, os.path.join(d, 'mods', 'catalog.json')
        os.makedirs(os.path.join(d, 'mods')); os.makedirs(os.path.join(d, 'build'))
        path = os.path.join(d, 'build', 'x.zip')
        def pack(version='1.0.0', mid='ready', **more):
            mod = {'id': mid, 'name': 'Ready', 'version': version, 'ops': [{'op': 'strings', 'path': 'localization/english.lang', 'set': {'a': 'b'}}]}
            C.zip_files(path, [('mod.json', json.dumps(mod).encode()), *more.items()])
            return open(path, 'rb').read()
        def said(do):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                r = do()
            return r, out.getvalue()
        C.write({'mods': [{'id': 'ready', 'kind': 'mod', 'zip': 'build/x.zip', 'author': 'me', 'needs': '2.17.0', 'description': 'd'}]})
        try:
            yield C, path, pack, said, os.path.join(d, 'out')
        finally:
            C.ROOT, C.CAT = was


@test
def catalog_ready_zip():
    with catalog_with_zip() as (C, path, pack, said, out):
        data = pack()
        assert any('sha256' in p for p in C.check(quiet=True)), 'not built yet'
        said(lambda: C.build(out))
        e = C.read()['mods'][0]
        assert (e['name'], e['version'], e['size'], e['sha256']) == ('Ready', '1.0.0', len(data), hashlib.sha256(data).hexdigest())
        assert e['url'].endswith('/mods/ready-1.0.0.zip') and open(os.path.join(out, 'ready-1.0.0.zip'), 'rb').read() == data
        assert C.check(quiet=True) == []


@test
def catalog_ready_zip_not_here():
    # The public repo and other PCs: the recorded values stay, are checked, and it says so.
    with catalog_with_zip() as (C, path, pack, said, out):
        pack(); said(lambda: C.build(out))
        os.remove(path); os.remove(os.path.join(out, 'ready-1.0.0.zip'))
        before = open(C.CAT, 'rb').read()
        problems, text = said(C.check)
        assert problems == [] and 'ready: build/x.zip is not on this PC' in text, text
        _, text = said(lambda: C.build(out))
        assert 'is not on this PC' in text and open(C.CAT, 'rb').read() == before and os.listdir(out) == []
        good = C.read()
        for key, bad in (('sha256', 'abc'), ('sha256', None), ('size', 0), ('size', '5'), ('version', ''), ('url', 'https://example.invalid/ready-1.0.0.zip'),
                         ('url', good['mods'][0]['url'].replace('1.0.0', '1.0.1'))):
            wrong = json.loads(json.dumps(good)); wrong['mods'][0][key] = bad
            assert any(f'ready: {key}' in p for p in C.check(wrong, quiet=True)), (key, bad)


@test
def catalog_ready_zip_changed():
    with catalog_with_zip() as (C, path, pack, said, out):
        pack(); said(lambda: C.build(out))
        data = pack(**{'x.txt': b'other'})
        assert [p for p in C.check(quiet=True) if 'sha256' in p]
        said(lambda: C.build(out))
        assert C.check(quiet=True) == [] and C.read()['mods'][0]['sha256'] == hashlib.sha256(data).hexdigest()
        before = open(C.CAT, 'rb').read()
        for wrong, text in ((lambda: pack('2.0.0'), 'version'), (lambda: pack(mid='other'), 'id other'), (lambda: pack(**{'a.dll': b'MZ'}), 'not shareable'),
                            (lambda: open(path, 'wb').write(b'no zip'), 'zip')):
            wrong()
            assert any(text in p for p in C.check(quiet=True)), (text, C.check(quiet=True))
        assert open(C.CAT, 'rb').read() == before
        try:
            said(lambda: C.build(out)); assert False, 'built from a broken zip'
        except C.ModError:
            assert open(C.CAT, 'rb').read() == before
