"""The op "stains" of the mod manager: the uniform stains add-on as a mod (stainmod.py puts it in and takes it out).

    {"op": "stains", "file": "version.dll", "numbers": {...}, "game": {"size": n, "stamp": n}}

A mod never brings its own program: DLLS lists the only files this op may install. Check on load (check), before anything
is written (wanted) and on the bytes that ended up in the game folder (put_in).
modmgr.Manager calls: wanted -> todo -> take_out / put_in in apply, take_out in restore, row and is_known for its lists.
"""
import hashlib
import json
import os
import re
import shutil
import tempfile

DLLS = {"f563fe1847cd4ca8c98c818461fe300b11564be532a7b505443fe15ecaf6bf0e"}     # sha256 of the version.dll of uniform-stains 0.1.0
KEY = ("addon", "stains")                        # modmgr.op_key: one for all mods
ROW = "version.dll (uniform stains)"
OUTDATED = "OUT OF DATE"
OTHERS = {"smb4hexbox": "the hex colour box", "smb4addon": "the logger"}         # add-on by the folder it keeps next to version.dll
# what stainmod.prepare reads and a mod can change: the parks' own archives and the shapes of the clothes
READS = re.compile(r"(Stadium\d\d\w*|StaticAssetsCharacterShared)\.mt\.index|characters/baseball/Bodies/.*\.DAE\.mt\.stream", re.I)


def _error(text):
    from .modmgr import ModError
    return ModError(text)


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


def _ok(data):
    return data is not None and hashlib.sha256(data).hexdigest() in DLLS


def is_known(path):
    return _ok(_read(path))


def check(op, i, folder):
    """load_mod's part: raises ModError for anything that isn't exactly our add-on with its numbers."""
    from .staindata import NUMBERS
    whole = lambda v, low, high: type(v) is int and low <= v < high
    name = op["file"]
    if not (isinstance(name, str) and re.fullmatch(r"\w[\w-]*\.dll", name, re.A)):
        raise _error(f"op {i} (stains): 'file' must be the plain name of a .dll in the mod")
    path = os.path.join(folder, name)
    if os.path.islink(path) or not os.path.isfile(path):
        raise _error(f"op {i}: file not in mod: {name}")
    if not is_known(path):
        raise _error(f"op {i} (stains): {name} is not an add-on this mod manager knows, so it is not taken. Get the mod from where it was "
                     "first shared; a newer one may need a newer mod manager")
    n, g = op["numbers"], op["game"]
    if not (isinstance(n, dict) and set(n) == set(NUMBERS) and all(whole(v, 0, 2**31) for v in n.values())):
        raise _error(f"op {i} (stains): 'numbers' must hold exactly the add-on's {len(NUMBERS)} whole numbers")
    if not (isinstance(g, dict) and set(g) == {"size", "stamp"} and whole(g["size"], 1, 2**32) and whole(g["stamp"], 0, 2**32)):
        raise _error(f"op {i} (stains): 'game' must hold the game's 'size' and 'stamp'")


# ---------- the game folder ----------
def folder(mm):
    return os.path.dirname(os.path.dirname(os.path.normpath(mm.assets)))


def _is_game(mm):
    """False for a bare copy of the assets (tests, --assets): what lies above it is not ours to touch."""
    return os.path.basename(os.path.dirname(os.path.normpath(mm.assets))).lower() == "d3d12"


def _places(mm):
    return os.path.join(folder(mm), "version.dll"), os.path.join(folder(mm), "smb4stains")


def _ours(mm):
    """True: the add-on is in (from a mod or put in by hand). False: no version.dll. None: somebody else's."""
    dll, _ = _places(mm)
    if not os.path.exists(dll):
        return False
    from . import stainmod
    return True if is_known(dll) else stainmod.installed(folder(mm))


def row(mm):
    """The add-on's line in Manager.status(), or None."""
    if not _is_game(mm):
        return None
    dll, home = _places(mm)
    if not is_known(dll):
        return (ROW, "MISSING") if mm.state.get("stains") else None
    from . import staindata
    try:
        with open(os.path.join(home, "stains.bin"), "rb") as f:
            _, _, size, stamp, *_ = staindata.HEAD.unpack(f.read(staindata.HEAD.size))
    except (OSError, staindata.struct.error):
        return ROW, "MISSING"
    try:
        fits = staindata.game_id(os.path.join(folder(mm), "supermegabaseball.exe")) == {"size": size, "stamp": stamp}
    except (OSError, ValueError, staindata.struct.error):
        fits = False
    return ROW, "added" if fits else OUTDATED


# ---------- apply and restore ----------
def wanted(mm, targets, conflicts):
    """Takes the op out of the plan: (mod id, op, the add-on's bytes), or None. Says no while nothing is written yet."""
    for k, a, b in conflicts:
        if k == KEY:
            raise _error(f"{a} and {b} both bring the uniform stains: turn one of them off. Nothing was changed.")
    mid, op, d = targets.pop(KEY, (None, None, None))
    if not mid:
        return None
    if mm.dry:
        mm.say(f"{mid}: the add-on is not part of this (it goes next to the game's program)")
        return None
    data = _read(os.path.join(d, op["file"]))
    if not _ok(data):
        raise _error(f"{mid}: {op['file']} is not an add-on this mod manager knows. Nothing was changed.")
    from . import stainmod
    try:
        stainmod.check_game(folder(mm), op["game"])
    except stainmod.StainsError as e:
        raise _error(f"{mid}: {e}. Until then turn it off to use your other mods. Nothing was changed.") from None
    if _ours(mm) is None:
        who = next(((f, n) for f, n in OTHERS.items() if os.path.isdir(os.path.join(folder(mm), f))), None)
        raise _error(f"{mid}: another add-on is in the game folder: version.dll" + (f", {who[1]}" if who else "") + ". Take that one out first "
                     f"(delete version.dll{f' and the folder {who[0]}' if who else ''} next to the game's program), or turn {mid} off. Nothing was changed.")
    return mid, op, data


def _key(mm, want, new):
    """Names all that the prepared data is made from; new: rel -> sha1 of every file a mod changes or adds."""
    _, op, data = want
    from . import staindata
    parts = [staindata.VERSION, mm.build_id(), hashlib.sha256(data).hexdigest(), op["numbers"], op["game"], {r: h for r, h in new.items() if READS.fullmatch(r)}]
    return hashlib.sha1(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def todo(mm, want, new):
    """What apply has to do about the add-on: "in", "out" or None."""
    if not want and not _is_game(mm):
        return None
    dll, home = _places(mm)
    if not want:
        return "out" if os.path.isdir(home) or mm.state.get("stains") or _ours(mm) else None
    fine = is_known(dll) and os.path.isfile(os.path.join(home, "stains.bin")) and mm.state.get("stains") == _key(mm, want, new)
    return None if fine else "in"


def take_out(mm):
    """All of the add-on, whatever put it in and whatever became of the mod. Somebody else's version.dll stays."""
    from . import stainmod
    dll, home = _places(mm)
    try:
        if stainmod.installed(folder(mm)) is None:       # its own record is gone, or the file is another add-on's
            if is_known(dll):
                os.remove(dll)
            elif os.path.isdir(home):
                shutil.rmtree(home)
                stainmod.take_out_marks(stainmod.CACHE, stainmod.KEEP)
        if stainmod.installed(folder(mm)) is not None:
            stainmod.uninstall(folder(mm), stainmod.CACHE, stainmod.KEEP)
    except (stainmod.StainsError, OSError) as e:
        raise _error(f"the uniform stains could not be taken out: {e}") from e
    mm.state.pop("stains", None)
    mm.save()
    mm.say("uniform stains: taken out")


def files(mm):
    """{path: bytes} of what is in the game folder of the add-on: put_back() makes it so again. Not its log: a running game holds it open."""
    dll, home = _places(mm)
    there = [dll] * (_ours(mm) is True) + [os.path.join(d, f) for d, _, fs in os.walk(home) for f in fs if f != "stains.log"]
    return {p: data for p in there if (data := _read(p)) is not None}


def put_back(mm, before):
    now, (dll, home) = files(mm), _places(mm)
    foreign = _ours(mm) is None                  # put there in the meantime: stays
    for p in now.keys() - before.keys():
        os.remove(p)
    for p, data in before.items():
        if now.get(p) != data and not (p == dll and foreign):
            os.makedirs(home, exist_ok=True)
            tmp = os.path.join(home, "back.new")     # a full disk must not leave half a file
            try:
                with open(tmp, "wb") as f:
                    f.write(data)
                os.replace(tmp, p)
            except OSError:
                if os.path.exists(tmp):
                    os.remove(tmp)
                raise
    if os.path.isdir(home) and not os.listdir(home):
        os.rmdir(home)


def put_in(mm, want, new):
    """After the game's files, because the data is made from the installed parks and clothes. About a minute, and it can be
    cancelled: mm puts everything back when this raises."""
    from . import stainmod
    mid, op, data = want
    dll, _ = _places(mm)

    def tell(done, total):
        if done == total:
            mm.start_writing()                      # the last step can't be cancelled
        else:
            mm._cancel_point()
            mm.writing = False
        if done % 5 == 0:
            mm.say(f"{mid}: reading the parks and clothes, {done} of {total} (about a minute in all)")
    try:
        with tempfile.TemporaryDirectory(prefix="smb4mm_addon_") as tmp:
            checked = os.path.join(tmp, "version.dll")
            with open(checked, "wb") as f:
                f.write(data)
            stainmod.install(folder(mm), checked, op["numbers"], op["game"], tell)
        if not is_known(dll):
            if stainmod.installed(folder(mm)):       # else somebody else's: stays
                os.remove(dll)
            raise _error(f"{mid}: version.dll was changed while it was put in, so the stains are not in")
    except (stainmod.StainsError, OSError) as e:
        raise _error(f"{mid}: {e}. Your game is as it was before.") from e
    finally:
        mm.writing = True
    mm.state["stains"] = _key(mm, want, new)
    mm.say(f"{mid}: uniform stains are in")
