"""Where things are on THIS machine: game folder, save folder (Steam ID), test league. No game data, no imports
beyond the standard library, so every tool can use it.

Order of precedence for each value:
  1. environment variable (SMB4_GAME, SMB4_SAVES, SMB4_TEST_LEAGUE)
  2. `smb4.local.json` in the project root (gitignored), keys "game", "saves", "test_league"
  3. auto-detect: Steam registry + libraryfolders.vdf (game); %LOCALAPPDATA%\\Metalhead\\Super Mega Baseball 4\\<id>
     with the newest save (saves); the league named "Mega Baseball League" (test league)

Run `python -I tools/smb4paths.py` to print what was found.
"""
import glob
import json
import os
import re
import sqlite3
import sys
import tempfile
import zlib

APPID = "1487210"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_CONFIG = os.path.join(ROOT, "smb4.local.json")
DEFAULT_TEST_LEAGUE = "Mega Baseball League"
SAVE_BASE = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Metalhead", "Super Mega Baseball 4")


def _config():
    try:
        with open(LOCAL_CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _setting(env, key):
    return os.environ.get(env) or _config().get(key) or None


def steam_roots():
    roots = []
    try:
        import winreg
        for hive, key, val in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                               (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    roots.append(os.path.normpath(winreg.QueryValueEx(k, val)[0]))
            except OSError:
                pass
    except ImportError:
        pass
    roots.append(r"C:\Program Files (x86)\Steam")
    return list(dict.fromkeys(roots))


def find_game():
    """-> (game_dir, appmanifest path) or (None, None). SMB4_GAME / "game" override the folder."""
    forced = _setting("SMB4_GAME", "game")
    libs = []
    for r in steam_roots():
        libs.append(r)
        try:
            vdf = open(os.path.join(r, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace").read()
            libs += [p.replace("\\\\", "\\") for p in re.findall(r'"path"\s+"([^"]+)"', vdf)]
        except OSError:
            pass
    if forced:
        acf = os.path.normpath(os.path.join(forced, "..", "..", f"appmanifest_{APPID}.acf"))
        return forced, (acf if os.path.exists(acf) else None)
    for lib in dict.fromkeys(libs):
        acf = os.path.join(lib, "steamapps", f"appmanifest_{APPID}.acf")
        if os.path.exists(acf):
            txt = open(acf, encoding="utf-8", errors="replace").read()
            m = re.search(r'"installdir"\s+"([^"]+)"', txt)
            game = os.path.join(lib, "steamapps", "common", m.group(1) if m else "Super Mega Baseball 4")
            if os.path.isdir(os.path.join(game, "D3D12", "assets")):
                return game, acf
    return None, None


def build_id(manifest):
    try:
        return re.search(r'"buildid"\s+"(\d+)"', open(manifest, encoding="utf-8", errors="replace").read()).group(1)
    except (OSError, AttributeError, TypeError):
        return None


def find_saves():
    """-> the save folder (…\\Super Mega Baseball 4\\<SteamID64>) or None. With several Steam accounts, the one
    with the most recently written .sav wins."""
    forced = _setting("SMB4_SAVES", "saves")
    if forced:
        return forced
    best, t = None, -1
    for d in glob.glob(os.path.join(SAVE_BASE, "*")):
        if not (os.path.isdir(d) and re.fullmatch(r"\d{17}", os.path.basename(d))):
            continue
        times = [os.path.getmtime(f) for f in glob.glob(os.path.join(d, "*.sav"))]
        if times and max(times) > t:
            best, t = d, max(times)
    return best


def steam_id(saves=None):
    saves = saves or find_saves()
    b = os.path.basename(saves.rstrip("\\/")) if saves else ""
    return b if re.fullmatch(r"\d{17}", b) else None


def league_name(path):
    """Name of a league-*.sav (reads a temp copy; never touches the save)."""
    tmp = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
    try:
        tmp.write(zlib.decompress(open(path, "rb").read()))
        tmp.close()
        c = sqlite3.connect(tmp.name)
        try:
            r = c.execute("select name from t_leagues").fetchone()
        finally:
            c.close()
        return r[0] if r else None
    except (OSError, zlib.error, sqlite3.Error):
        return None
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def leagues(saves=None):
    """-> [(path, name)] for every league-*.sav in the save folder."""
    saves = saves or find_saves()
    if not saves:
        return []
    return [(p, league_name(p)) for p in sorted(glob.glob(os.path.join(saves, "league-*.sav")))]


def find_test_league(saves=None):
    """-> path of the test league's .sav, or None. SMB4_TEST_LEAGUE / "test_league" = a league name, a GUID
    prefix (e.g. 1A2B3C4D) or a file path. If several leagues share the name, returns None (ambiguous)."""
    want = _setting("SMB4_TEST_LEAGUE", "test_league") or DEFAULT_TEST_LEAGUE
    if os.path.isfile(want):
        return want
    all_ = leagues(saves)
    by_guid = [p for p, _ in all_ if os.path.basename(p)[7:].upper().startswith(want.upper())]
    if len(by_guid) == 1:
        return by_guid[0]
    by_name = [p for p, n in all_ if n == want]
    return by_name[0] if len(by_name) == 1 else None


GAME, MANIFEST = find_game()
ASSETS = os.path.join(GAME, "D3D12", "assets") if GAME else None
SAVES = find_saves()


def main():
    print(f"game:        {GAME or 'NOT FOUND (set SMB4_GAME or smb4.local.json \"game\")'}")
    print(f"build:       {build_id(MANIFEST) or '?'}")
    print(f"saves:       {SAVES or 'NOT FOUND (set SMB4_SAVES)'}")
    print(f"steam id:    {steam_id(SAVES) or '?'}")
    tl = find_test_league()
    print(f"test league: {tl or 'NOT FOUND (create a league named ' + repr(DEFAULT_TEST_LEAGUE) + ' or set SMB4_TEST_LEAGUE)'}")
    if "--leagues" in sys.argv:
        for p, n in leagues():
            print(f"  {os.path.basename(p)}  {n}")


if __name__ == "__main__":
    main()
