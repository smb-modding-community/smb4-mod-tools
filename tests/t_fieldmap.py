# Grass or dirt under a place on the field (smb4/fieldmap.py). Loaded into run.py: test, need_game, smb4, os are its names.

@test
def field_grass_or_dirt():
    # US7: a normal park (5), one whose map is 153 m wide instead of 150 (19), one whose grass map says grass everywhere so its dirt
    # map decides (0), and one with an all-dirt infield (2).
    from concurrent.futures import ThreadPoolExecutor
    from smb4 import fieldmap
    need_game()
    assets = os.path.join(smb4.GAME, 'D3D12', 'assets')
    dirt = {'mound': (13, 13), 'into first': (25, .5), 'into second': (27.4, 25), 'into third': (.5, 25), 'into home': (.5, 2.5)}
    grass = {'left': (22, 85), 'centre': (68, 68), 'right': (85, 22)}
    parks = 5, 19, 0, 2
    with ThreadPoolExecutor(4) as ex:
        for n, f in zip(parks, ex.map(lambda n: fieldmap.load(n, assets), parks)):
            for want, places in (('dirt', dirt), ('grass', grass)):
                for name, (x, y) in places.items():
                    assert f.at(x, y) == want, (n, name, f.at(x, y))
            assert f.at(7, 7) == ('dirt' if n == 2 else 'grass'), n
            assert f.at(500, 0) is None and f.at(-60, -60) is None, 'off the map'
