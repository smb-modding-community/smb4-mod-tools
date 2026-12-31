"""The uniform stains add-on in the player's game folder: put in, take out, and the data file it reads. Prints nothing; says no with StainsError.

    install(game_folder, dll, numbers, game, progress)    # dll, numbers and game come with the mod (mod.json, op "stains"); takes about a minute
    uninstall(game_folder)                                # the folder as it was before, and marks a crashed game left behind are taken out
    installed(game_folder)                                # True, False, or None: a version.dll of something else is there
    prepare(path, game_folder, numbers, game, progress)   # only the data file: again after a mod changed a park or the clothes
"""
import contextlib
import ctypes
import json
import os
import shutil
import struct
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from functools import partial

import hexbox  # sha1, game_running

from . import fieldmap, player3d, staindata, stainmask

_temp = ctypes.create_unicode_buffer(32768)
ctypes.windll.kernel32.GetTempPathW(len(_temp), _temp)                      # as the add-on asks: TMP before TEMP, tempfile.gettempdir() does it the other way round
CACHE = os.path.join(_temp.value, "Metalhead", "SMB", "Steam")              # the game's ready-made uniform pictures of the last match
KEEP = os.path.join(_temp.value, "smb4stains")                              # the add-on's clean copies of them
PARKS = 24


class StainsError(Exception):
    pass


def _places(game_folder):
    return os.path.join(game_folder, "version.dll"), os.path.join(game_folder, "smb4stains")


def check_game(game_folder, game):
    """Says no unless the installed game is the one the numbers were made for."""
    try:
        have = staindata.game_id(os.path.join(game_folder, hexbox.EXE))
    except (OSError, ValueError) as e:
        raise StainsError(f"the game's program was not found or can't be read: {e}") from None
    if have != game:
        raise StainsError("uniform stains don't fit this version of the game: get a newer version of the mod")


def prepare(path, game_folder, numbers, game, progress=None):
    """Writes stains.bin: shapes of the installed bodies, ground of all parks. progress(done, total) is called along the way. Nothing is written if it fails."""
    check_game(game_folder, game)
    assets, tell = os.path.join(game_folder, "D3D12", "assets"), progress or (lambda done, total: None)
    tell(0, PARKS + 1)
    fields, ex = {}, ThreadPoolExecutor(6)                          # threads: as fast as processes here, and safe inside the packed program
    try:
        for n, field in enumerate(ex.map(partial(fieldmap.load, assets=assets), range(PARKS))):
            fields[n] = field
            tell(n + 1, PARKS + 1)
        layouts = stainmask.layouts(player3d.Wardrobe(assets, installed=True))
    except (OSError, ValueError, TypeError, LookupError, struct.error, zlib.error) as e:      # what the readers raise at a missing or broken file
        raise StainsError(f"can't read the game's {'clothes' if len(fields) == PARKS else f'park {len(fields):02d}'}: {e}") from e
    finally:
        ex.shutdown(cancel_futures=True)                            # also when progress() stops it
    staindata.write(path, game, numbers, layouts, fields)
    tell(PARKS + 1, PARKS + 1)


def installed(game_folder):
    dll, home = _places(game_folder)
    try:
        with open(os.path.join(home, "state.json"), encoding="utf-8") as f:
            mine = json.load(f)["sha1"]
    except (OSError, ValueError, KeyError):
        mine = None
    have = hexbox.sha1(dll)
    return False if not have else True if have == mine else None


def _may_change(game_folder):
    if hexbox.game_running():
        raise StainsError("close the game first")
    ours = installed(game_folder)
    if ours is None:
        raise StainsError(f"{_places(game_folder)[0]} is something else (the hex colour box, the logger?): not touching it")
    return ours


def _put_back(home, before):
    for name in ("version.dll.new", "state.json.new", "stains.bin.new", "state.json", "stains.bin"):
        path = os.path.join(home, name)
        with contextlib.suppress(OSError):                          # the first error is the one to tell
            if name not in before:
                os.remove(path)
                continue
            with open(path, "rb") as f:
                same = f.read() == before[name]
            if not same:
                with open(path, "wb") as f:
                    f.write(before[name])


def install(game_folder, dll, numbers, game, progress=None):
    _may_change(game_folder)
    check_game(game_folder, game)
    to, home = _places(game_folder)
    new, waiting = not os.path.isdir(home), os.path.join(home, "version.dll.new")
    os.makedirs(home, exist_ok=True)
    parts, before = ("state.json", "stains.bin"), {}
    for name in parts:
        with contextlib.suppress(FileNotFoundError), open(os.path.join(home, name), "rb") as f:
            before[name] = f.read()
    try:
        prepare(os.path.join(home, "stains.bin.new"), game_folder, numbers, game, progress)
        shutil.copyfile(dll, waiting)
        _may_change(game_folder)                                    # preparing takes a minute: the game may have been started
        with open(os.path.join(home, "state.json.new"), "w", encoding="utf-8") as f:
            json.dump({"sha1": hexbox.sha1(waiting), "time": time.strftime("%Y-%m-%d %H:%M:%S")}, f)
        for name in parts:                                          # state.json first: a version.dll without it would count as somebody else's
            os.replace(os.path.join(home, name + ".new"), os.path.join(home, name))
        os.replace(waiting, to)
    except BaseException:
        if new:
            shutil.rmtree(home, ignore_errors=True)
        else:
            _put_back(home, before)                                 # with a new state.json the older version.dll would count as somebody else's
        raise


def take_out_marks(cache=CACHE, keep=KEEP):
    """The clean copies of a game that ended during a match go back, as the add-on does it: same write time = still our file."""
    for name in os.listdir(keep) if os.path.isdir(keep) else ():
        a, b = os.path.join(keep, name), os.path.join(cache, name)
        if not name.endswith(".new") and os.path.exists(b) and os.stat(a).st_mtime_ns == os.stat(b).st_mtime_ns:
            os.replace(a, b)
        else:
            os.remove(a)
    if os.path.isdir(keep):
        os.rmdir(keep)


def uninstall(game_folder, cache=CACHE, keep=KEEP):
    """True = it was installed."""
    ours = _may_change(game_folder)
    dll, home = _places(game_folder)
    if ours:
        os.remove(dll)
    if os.path.isdir(home):
        shutil.rmtree(home)
    take_out_marks(cache, keep)
    return ours
