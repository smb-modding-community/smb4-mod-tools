"""Team looks to share: one file "<team>.smb4look" with the gear, pictures and sleeve logos of one team, for an opponent who
also uses the mod manager (tutorials/team_looks.md). No server: the players send each other the file.

    export(mm, "Moose", "Moose.smb4look")     # the looks of the mods that are on (or ids=[...]) that belong to that team
    read(path)                                # {"team", "code", "mods", "looks"}; the file is a stranger's: all of it is checked
    install(mm, path)                         # one library entry "look-...", on and off like a mod; an older one is replaced
    code(mm, team)                            # 8 characters: the same on both PCs = exactly the same looks

The file is a zip: look.json (format, team, the mods it came from with version and hash, the check code), mod.json (the
looks: ops for this team's uniforms only) and 001.png, 002.png ... (pixels only, saved anew on both sides). It never holds
player names, authors, paths or anything of a save but the uniform's and player's option numbers the game's rules need.
"""
import hashlib
import io
import json
import os
import re
import shutil
import tempfile
import zipfile

from . import edits, gearlook, modcheck, teams
from .modmgr import ModError, load_mod, looks_only, op_key

FORMAT = 1
EXT = ".smb4look"
# the only ops a look may hold (each works on one team's uniform) -> their fields next to "op", "uniform", "team", "wears"
OPS = {"team_picture": ("path", "like", "png", "edit"), "sleeve_logo": ("side", "png", "size", "up", "across", "turn"),
       "patch": ("place", "png", "size", "up", "across", "turn", "hide_logo"), "clothes": ("piece", "style", "colours"),
       "gear_style": ("piece", "style"), "gear_colour": ("piece", "colours")}
# values the game has for each option (Characters.mac): another one would stop every Apply
VALUES = {"JerseyStyle": 26, "PantPattern": 10, "SockPattern": 6, "Stirrups": 3, "JerseyLabelFont": (0, 2, 3, 4, 5, 7, 9, 12, 13, 19),
          "JerseyLabelOutlineStyle": 7, "FrontNumberLoc": 3, "HomePark": 23, "AudioStrikeout": 35, "AudioCrossingHome": 35,
          "Gender": 2, "HeadShape": 46, "HairStyle": 23, "FacialHairStyle": 23, "EyebrowShape": 4, "Body": 7, "ThrowingHand": 2,
          "BattingHand": 3, "JerseyNumber": 101}
MAX_FILE, MAX_ALL, MAX_JSON, MAX_PICS, MAX_OPS, MAX_SIDE = 64 << 20, 256 << 20, 2 << 20, 100, 400, 4096
PIC = re.compile(r"\d{3}\.png")
TEAM_NAME = re.compile(r"[^\x00-\x1f\x7f/\\<>:\"|?*]{1,40}")
BAD = "This is not a team look file, or it is damaged"


# ---------- the looks of a team ----------
def _files(op):
    return ([op["png"]] if "png" in op else []) + edits.files_of(op.get("edit") or [])


def _renamed(op, new):
    """The op with every picture's name changed: new(name)."""
    step = lambda s: {k: new(v) if k in ("overlay", "mask", "multiply") and isinstance(v, str) else v for k, v in s.items()}
    return {**op, **({"png": new(op["png"])} if "png" in op else {}), **({"edit": [step(s) for s in op["edit"]]} if "edit" in op else {})}


def _picture(data):
    """A picture as pixels only: no text, dates or names of the program that made it, nothing hidden behind the image."""
    import phyretex  # noqa: F401  (puts PIL on the path)
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data), formats=["PNG"])
        if max(im.size) > MAX_SIDE:
            raise ModError(f"a picture is too large ({im.size[0]} x {im.size[1]}; {MAX_SIDE} at most).")
        im = im.convert(im.mode if im.mode in ("L", "LA", "RGB", "RGBA") and "transparency" not in im.info else "RGBA")
        return Image.frombytes(im.mode, im.size, im.tobytes())
    except ModError:
        raise
    except Exception as e:  # noqa: BLE001  (a stranger's file: whatever PIL says, it is not a picture)
        raise ModError(f"{BAD}: a picture can't be read ({type(e).__name__}).") from None


def _png(im):
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def _hash(im):
    return hashlib.sha256(f"{im.mode} {im.size}".encode() + im.tobytes()).hexdigest()


def _code(ops, read_file):
    """8 characters over what the looks do: ops without labels, pictures by their pixels, in no particular order."""
    seen = {}

    def name(f):
        if f not in seen:
            seen[f] = _hash(_picture(read_file(f)))
        return seen[f]
    rows = sorted(json.dumps(_renamed({k: op[k] for k in ("op", "uniform", *OPS[op["op"]]) if k in op}, name), sort_keys=True) for op in ops)
    n = int.from_bytes(hashlib.sha256("\n".join(rows).encode()).digest()[:5], "big")
    c = "".join("0123456789ABCDEFGHJKMNPQRSTVWXYZ"[n >> 5 * k & 31] for k in range(7, -1, -1))        # no I L O U to mix up
    return c[:4] + "-" + c[4:]


def _in(folder):
    """read_file(name) for the pictures of a mod folder."""
    def read_file(f):
        with open(os.path.join(folder, *f.replace("\\", "/").split("/")), "rb") as h:
            return h.read()
    return read_file


def is_look(m):
    """Is a library mod an opponent's look?"""
    k = m.get("look")
    return isinstance(k, dict) and isinstance(k.get("team"), str) and isinstance(k.get("code"), str)


def _collect(mm, team, ids=None, leagues=None):
    """(team, ops, mods used, read_file): the looks of one team in these mods, or in the mods that are on; later ones win."""
    lib = mm.library()
    rows = [lib[i] for i in (ids if ids is not None else mm.state["enabled"]) if i in lib and (ids or not is_look(lib[i]))]
    missing = [i for i in ids or () if i not in lib or is_look(lib[i])]
    if missing:
        raise ModError(f"{', '.join(missing)}: not one of your own mods.")
    if not team:
        found = {o.get("team") for m in rows for o in m["ops"] if o["op"] in OPS}
        if len(found) != 1 or None in found:
            raise ModError(f"say which team: {', '.join(sorted(filter(None, found)))}." if found - {None} else "no look for a team in there.")
        team = found.pop()

    def ours(op):
        if op["op"] not in OPS or op.get("team") not in (None, team):
            return False
        if "team" in op:
            return True
        nonlocal leagues                                       # a pack that doesn't name its team: by the uniform
        leagues = teams.read() if leagues is None else leagues
        return any(t["name"] == team for _, t, _ in teams.wearers(leagues, teams.side(op["uniform"])))
    best, used = {}, []
    for k, m in enumerate(rows):
        hit = [o for o in m["ops"] if ours(o)]
        if hit and not looks_only(m):
            raise ModError(f"\"{m['name']}\" changes more than looks, so it can't be shared as a team look.")
        for o in hit:
            best[op_key(o)] = _renamed(o, lambda f, k=k: f"{k}|{f}")
        if hit:
            used.append((m, hit))
    return team, list(best.values()), used, lambda f: _in(rows[int(f.split("|", 1)[0])]["_dir"])(f.split("|", 1)[1])


# ---------- export ----------
def export(mm, team, out, ids=None, leagues=None):
    """Write the team's looks to one file (out: a file, or a folder: then "<team>.smb4look" in it). {"file", "team", "code",
    "looks", "mods"}"""
    team, ops, used, read_file = _collect(mm, team, ids, leagues)
    if not TEAM_NAME.fullmatch(team or ""):
        raise ModError(f"the team's name can't be used for a file: {team!r}.")
    if not ops:
        raise ModError(f"none of your mods that are on has a look for the {team}. Turn on the pack that has it first.")
    if os.path.isdir(out):
        out = os.path.join(out, team + EXT)
    pics, data = {}, {}

    def take(f):
        if f not in pics:
            raw = _png(_picture(read_file(f)))
            pics[f] = next((n for n, d in data.items() if d == raw), f"{len(data) + 1:03d}.png")
            data[pics[f]] = raw
        return pics[f]
    clean = [_renamed({k: o[k] for k in ("op", "uniform", *OPS[o["op"]]) if k in o}, take) for o in ops]
    for o, src in zip(clean, ops):
        o.update({"team": team}, **({"wears": src["wears"]} if src.get("wears") in teams.SLOTS else {}))
    look = {"kind": "smb4look", "format": FORMAT, "team": team, "code": _code(clean, data.get), "mods": [
        {"id": m["id"], "version": str(m["version"]), "looks": len(hit), "hash": _code(hit, _in(m["_dir"]))} for m, hit in used]}
    with tempfile.TemporaryDirectory(prefix="smb4look_") as tmp:
        for n, d in data.items():
            with open(os.path.join(tmp, n), "wb") as f:
                f.write(d)
        _write_mod(tmp, look, clean)
        rep = modcheck.check(tmp, mm if os.path.isdir(os.path.join(mm.assets, "localization")) else None)
        if rep.errors:                                         # the game's own art, personal data
            raise ModError("this look can't be shared: " + "; ".join(rep.errors[:3]))
        with zipfile.ZipFile(out + ".part", "w", zipfile.ZIP_DEFLATED) as z:
            for n, d in [("look.json", json.dumps(look, indent=1, ensure_ascii=False).encode()),
                         ("mod.json", open(os.path.join(tmp, "mod.json"), "rb").read()), *sorted(data.items())]:
                z.writestr(zipfile.ZipInfo(n), d, zipfile.ZIP_DEFLATED)        # no dates: the same look is the same file
    try:
        info = read(out + ".part")                             # what the opponent's side will say about it
        os.replace(out + ".part", out)
    finally:
        if os.path.exists(out + ".part"):
            os.remove(out + ".part")
    return {"file": out, "team": team, "code": info["code"], "looks": len(clean), "mods": look["mods"]}


def look_id(team):
    """The library id of a team's look: one per team name."""
    slug = re.sub(r"[^a-z0-9]+", "-", team.lower()).strip("-")[:30]
    return "look-" + (slug + "-" if slug else "") + hashlib.sha256(team.casefold().encode()).hexdigest()[:4]


def _write_mod(folder, look, ops):
    mod = {"id": look_id(look["team"]), "name": f"{look['team']} (opponent's look)", "version": "1.0.0", "category": "Team",
           "look": {"team": look["team"], "code": look["code"], "mods": look["mods"]}, "ops": ops}
    with open(os.path.join(folder, "mod.json"), "w", encoding="utf-8") as f:
        json.dump(mod, f, indent=1, ensure_ascii=False)


# ---------- read (untrusted) ----------
def _entry(z, info, limit):
    with z.open(info) as f:
        data = f.read(limit + 1)                               # never trusts the size the zip claims
    if len(data) > limit:
        raise ModError(f"{BAD}: {info.filename} is too large.")
    return data


def _check_op(op, pics):
    from .texturetool import _gear_paths
    kind = op.get("op") if isinstance(op, dict) else None
    if not isinstance(kind, str) or kind not in OPS:
        raise ModError(f"This file changes more than one team's look ({str(kind)[:30]}), so it was not taken.")
    if not set(op) <= {"op", "uniform", "team", "wears", *OPS[kind]}:
        raise ModError(f"{BAD}: a look has unknown fields.")
    if not isinstance(op.get("uniform"), dict):
        raise ModError(f"{BAD}: a look without a uniform.")
    for k, v in op["uniform"].items():
        may = VALUES.get(k)
        if may is None or type(v) is not int or not (0 <= v < may if isinstance(may, int) else v in may):
            raise ModError(f"{BAD}: the game has no such uniform or player ({str(k)[:30]}).")
    if kind == "team_picture" and not {op.get("path"), op.get("like", op.get("path"))} <= set(_gear_paths()):
        raise ModError(f"{BAD}: a picture for something that isn't gear.")
    if kind == "gear_style" and op.get("piece") == "catcher_mask" and op.get("style") != "game" and \
            {"Gender", "HeadShape"} <= set(op["uniform"]) and not gearlook.head({"values": op["uniform"]}):
        raise ModError(f"{BAD}: a mask for a head it doesn't fit.")
    if not set(_files(op)) <= pics:
        raise ModError(f"{BAD}: a picture is missing.")


def _unpack(path, folder):
    """Check a look file and write our own clean copy of it into an empty folder. Returns look.json's facts."""
    try:
        if os.path.getsize(path) > MAX_FILE:
            raise ModError(f"This file is too large for a team look ({MAX_FILE >> 20} MB at most).")
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            names = [i.filename for i in infos]
            extra = [n for n in names if n not in ("look.json", "mod.json") and not PIC.fullmatch(n)]
            if extra:
                raise ModError(f"{BAD}: it holds something that doesn't belong in one ({extra[0][:40]!r}).")
            if len(set(names)) != len(names) or not {"look.json", "mod.json"} <= set(names) or len(names) > MAX_PICS + 2:
                raise ModError(BAD + ".")
            if sum(i.file_size for i in infos) > MAX_ALL:
                raise ModError(f"{BAD}: too much in it.")
            by = dict(zip(names, infos))
            look, mod = (json.loads(_entry(z, by[n], MAX_JSON).decode("utf-8")) for n in ("look.json", "mod.json"))
            if not isinstance(look, dict) or look.get("kind") != "smb4look" or not isinstance(mod, dict):
                raise ModError(BAD + ".")
            if type(look.get("format")) is not int or look["format"] > FORMAT:
                raise ModError("This look was made with a newer mod manager: update yours first.")
            team, ops, mods = look.get("team"), mod.get("ops"), look.get("mods")
            if not isinstance(team, str) or not TEAM_NAME.fullmatch(team) or not isinstance(ops, list) or not 0 < len(ops) <= MAX_OPS or \
                    not isinstance(mods, list) or len(mods) > MAX_OPS:
                raise ModError(BAD + ".")
            for m in mods:
                if not isinstance(m, dict) or set(m) != {"id", "version", "looks", "hash"} or type(m["looks"]) is not int or \
                        not all(isinstance(m[k], str) and re.fullmatch(r"[\w. +-]{1,80}", m[k]) for k in ("id", "version", "hash")):
                    raise ModError(BAD + ".")
            pics, left = {n for n in names if PIC.fullmatch(n)}, MAX_ALL
            for op in ops:
                try:
                    _check_op(op, pics)
                except (TypeError, AttributeError):            # a list where a word belongs
                    raise ModError(f"{BAD}: a look has unknown fields.") from None
            ops = [{**op, "team": team, **({} if op.get("wears") in teams.SLOTS else {"wears": "Uniform"})} for op in ops]
            for n in sorted(pics):
                raw = _entry(z, by[n], min(left, MAX_FILE))
                left -= len(raw)
                with open(os.path.join(folder, n), "wb") as f:
                    f.write(_png(_picture(raw)))
        _write_mod(folder, {"team": team, "code": "", "mods": mods}, ops)
        m = load_mod(folder)                                       # the same rules as every mod
        if not looks_only(m):
            raise ModError("This file changes more than looks, so it was not taken.")
        code_ = _code(ops, _in(folder))
        if look.get("code") != code_:
            raise ModError(f"{BAD}: its check code doesn't fit what is in it.")
    except ModError:
        raise
    except Exception as e:  # noqa: BLE001  (a stranger's broken file must only ever give a sentence)
        raise ModError(f"{BAD} ({type(e).__name__}).") from None
    info = {"team": team, "code": code_, "mods": mods, "looks": len(ops)}
    _write_mod(folder, info, ops)
    return info


def read(path):
    """{"team", "code", "mods": [{"id", "version", "looks", "hash"}], "looks"} of a look file; raises ModError with a sentence."""
    with tempfile.TemporaryDirectory(prefix="smb4look_") as tmp:
        return _unpack(path, tmp)


# ---------- the library ----------
def looks(mm):
    """[{"id", "team", "code", "looks", "on", "clash": sentence or None}] of the opponents' looks in the library."""
    return [{"id": i, "team": m["look"]["team"], "code": m["look"]["code"], "looks": len(m["ops"]), "on": i in mm.state["enabled"],
             "clash": clash(mm, m)} for i, m in mm.library().items() if is_look(m)]


def install(mm, path, leagues=None):
    """Put a look file in the library (off; one per team, an older one is replaced and stays on if it was). {"id", "team",
    "code", "looks", "replaced": the old code or None, "notes": [sentences]}"""
    with tempfile.TemporaryDirectory(prefix="smb4look_") as tmp:
        info = _unpack(path, tmp)
        mid = look_id(info["team"])
        old = next((x["code"] for x in looks(mm) if x["id"] == mid), None)
        mm.add(tmp)
    m = load_mod(mm.mod_dir(mid))
    notes = [n for n in (clash(mm, m), _also(m, teams.read() if leagues is None else leagues)) if n]
    return {"id": mid, "team": info["team"], "code": info["code"], "looks": info["looks"], "replaced": old, "notes": notes}


def _find(mm, team):
    hit = [x for x in looks(mm) if team in (x["id"], x["team"])]
    if not hit:
        raise ModError(f"no opponent's look for {team} in your mod manager.")
    return hit[0]


def remove(mm, team):
    """Take a look (team name or id) out of the library; it must be off and applied first, like any mod."""
    x = _find(mm, team)
    mm.remove(x["id"])
    return x


def code(mm, team, leagues=None):
    """{"team", "mine": code of my own looks that are on, or None, "theirs": [the opponents' looks for a team of that name]}"""
    _, ops, _, read_file = _collect(mm, team, None, leagues)
    return {"team": team, "mine": _code(ops, read_file) if ops else None, "theirs": [x for x in looks(mm) if x["team"] == team]}


def mine(mm):
    """[{"team", "looks", "code"}] of the teams my own mods that are on dress by name, for the window's list."""
    lib = mm.library()
    names = {o["team"] for i in mm.state["enabled"] if i in lib and not is_look(lib[i]) and looks_only(lib[i])
             for o in lib[i]["ops"] if o["op"] in OPS and isinstance(o.get("team"), str)}
    out = []
    for team in sorted(names, key=str.lower):
        try:
            _, ops, _, read_file = _collect(mm, team, None, [])
            out.append({"team": team, "looks": len(ops), "code": _code(ops, read_file)})
        except (ModError, OSError, ValueError):               # another mod for this team can't be shared: export says why
            out.append({"team": team, "looks": 0, "code": ""})
    return out


# ---------- clashes: mine wins ----------
def _claimed(mm):
    """[(uniform values without a player's, mod name)] of my own mods that are on."""
    out = []
    for mid in mm.state["enabled"]:
        m = load_mod(mm.mod_dir(mid))
        if not is_look(m):
            out += [(teams.side(o["uniform"]), m["name"]) for o in m["ops"] if o["op"] in OPS]
    return out


def _same(a, b):
    """Can one uniform have both sets of values? An old pack names four values only."""
    return all(a[k] == b[k] for k in a.keys() & b.keys())


def unclaimed(mm, m):
    """The ops of an opponent's look that go in the game: none for a uniform one of my own mods has a look for."""
    mine = [u for u, _ in _claimed(mm)]
    return [o for o in m["ops"] if o["op"] in OPS and not any(_same(teams.side(o["uniform"]), u) for u in mine)]


def clash(mm, m):
    """A sentence about the uniforms both this look and my own mods dress, or None."""
    mine, names, wears, n = _claimed(mm), [], [], 0
    for o in m["ops"]:
        by = [x for u, x in mine if _same(teams.side(o["uniform"]), u)]
        if by:
            names, wears, n = names + by, wears + [o.get("wears") or "Uniform"], n + 1
    if not n:
        return None
    what = "all of it is" if n == len(m["ops"]) else f"{n} of its {len(m['ops'])} looks are"
    return (f"You dress the same uniform as the {m['look']['team']} ({', '.join(dict.fromkeys(wears))}) with your own {', '.join(dict.fromkeys(names))}: "
            f"to the game both teams are the same, for example because both of you use the same stock team. Yours wins, {what} left out.")


def _also(m, leagues):
    hit = [h for o in m["ops"] for h in teams.wearers(leagues, teams.side(o["uniform"]))]
    return f"While this look is on, it also shows in your own leagues on: {teams._names(hit)}. They wear the same uniform to the game." if hit else None


# ---------- command line: smb4mm.py look ... ----------
USAGE = """smb4mm.py look export <team> [<file or folder>] [--from <mod id> ...]   your team's looks as one file to send
smb4mm.py look add <file.smb4look>     an opponent's look into the library (then enable it and apply)
smb4mm.py look list                    opponents' looks
smb4mm.py look remove <team|id>        take one out
smb4mm.py look code <team>             the check code: the same on both PCs = the same looks"""


def main(mm, args):
    sub, rest = (args[0] if args else ""), args[1:]
    ids = None
    if "--from" in rest:
        at = rest.index("--from")
        rest, ids = rest[:at], rest[at + 1:]
    if sub == "export" and len(rest) in (1, 2) and ids != []:
        r = export(mm, rest[0], rest[1] if len(rest) == 2 else os.getcwd(), ids)
        print(f"{r['file']}: {r['looks']} looks of the {r['team']}, check code {r['code']}")
    elif sub == "add" and len(rest) == 1:
        r = install(mm, rest[0])
        print(f"{r['team']}: {r['looks']} looks, check code {r['code']}" + (f" (replaces {r['replaced']})" if r["replaced"] else ""))
        print("\n".join(r["notes"] + [f"now: smb4mm enable {r['id']}, then apply"]))
    elif sub == "list" and not rest:
        for x in looks(mm):
            print(f"{'[on]' if x['on'] else '[  ]'} {x['id']}  {x['team']}  {x['code']}  ({x['looks']} looks)" + (f"\n     {x['clash']}" if x["clash"] else ""))
    elif sub == "remove" and len(rest) == 1:
        remove(mm, rest[0])
    elif sub == "code" and len(rest) == 1:
        r = code(mm, rest[0])
        print(f"your own looks for the {r['team']}: {r['mine'] or 'none that are on'}")
        for x in r["theirs"]:
            print(f"opponent's look for the {x['team']}: {x['code']} ({'on' if x['on'] else 'off'})")
    else:
        raise SystemExit(USAGE)
