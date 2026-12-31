"""Uniform tags: a tiny hidden change to a uniform in the team's league save, so the game can tell it from the team's other
uniforms and each can have its own gear (tutorials/team_looks.md). The game's rules see a uniform's options, never its
colours, so two uniforms with the same options always wear the same gear.

    p = plan("league-....sav", team_id, ["Home", "Away"])     # reads only: what would change, in words, or why it can't
    apply(p, mm, confirmed=True)                              # game closed, saves backed up, only those rows, checked, whole-file swap
    undo(tag_id, mm)                                          # puts exactly those rows back, also after more games
    packs_for(mm, p) / update_pack(mm, pack_id, p)            # packs made for the old values -> the new ones

Only custom leagues are written: no franchise, no league with a season in it, none of the game's own leagues. The .hash and
.sav.bak next to the save stay as they are; the game accepts that and writes new ones (in game 2026-11-24).
"""
import json
import os
import re
import sqlite3
import time
import zipfile
import zlib

from . import teams
from .charrules import PLAYER, TEAM, UNIFORM
from .modmgr import ModError

SCHEMA = 1625                              # user_version of every save of game build 17068112
SAVE = re.compile(r"league-[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}\.sav")
WHAT = {"SockPattern": "sock stripes in the colour of the {on} under them", "PantPattern": "another pants style, its extra piping in the pants colour",
        "JerseyLabelOutlineStyle": "another outline on the name and numbers, {how}"}


# ---------- the save ----------
def _open(path):
    """(the file's bytes, the save as a database in memory)"""
    try:
        with open(path, "rb") as f:
            raw = f.read()
        z = zlib.decompressobj()
        db = z.decompress(raw) + z.flush()
        if not z.eof or z.unused_data or not db.startswith(b"SQLite format 3\0"):
            raise ValueError("not a league save")
        c = sqlite3.connect(":memory:")
        c.deserialize(db)
        c.execute("select 1 from t_team_attributes limit 1")
    except (OSError, ValueError, zlib.error, sqlite3.Error) as e:
        raise ModError(f"{os.path.basename(path)} can't be read as a league save ({e}). Nothing was changed.") from None
    return raw, c


def _path(league, saves):
    import smb4paths
    name = os.path.basename(str(league or ""))
    folder = saves or smb4paths.find_saves()
    if not SAVE.fullmatch(name) or not folder:
        raise ModError("pick a league of yours first (this one isn't a league save).")
    return os.path.join(folder, name)


def _count(c, sql, *a):
    return c.execute(f"select count(*) from {sql}", a).fetchone()[0]


def _refuse(c, path, team, playing=False):
    """Why this save or team is never written, or None. playing: a season in the league is fine (undo)."""
    if c.execute("pragma user_version").fetchone()[0] != SCHEMA:
        return "The game's save format changed with an update, so the tool leaves your saves alone until it has been checked."
    if _count(c, "t_franchise"):
        return "This is a franchise. The tool only changes custom leagues: a changed franchise save has not been proven to work."
    if _count(c, "t_leagues") != 1 or c.execute("select hex(GUID) from t_leagues").fetchone()[0].lower() != \
            os.path.basename(path)[7:-4].replace("-", "").lower():
        return "This save holds something else than one plain league, so the tool leaves it alone."
    if not playing and (_count(c, "t_seasons") or _count(c, "t_playoffs")):
        return "There is a season or playoffs in this league. The tool only changes leagues without one."
    if c.execute("select allowedTeamType from t_leagues").fetchone()[0] != 1 or \
            _count(c, "t_teams where GUID = ? and (isBuiltIn or isHistorical or originalGUID is not null)", team):
        return "This is one of the game's own teams or leagues. Copy it to a custom league in the game, then pick the team there."
    return None


def _guid(team):
    try:
        return bytes.fromhex(team)
    except (TypeError, ValueError):
        raise ModError("pick the team first.") from None


def _local(c, team):
    r = c.execute("select l.localID, t.teamName from t_team_local_ids l join t_teams t on t.GUID = l.GUID where l.GUID = ?", (team,)).fetchall()
    return r[0] if len(r) == 1 else (None, None)


def _row(c, local, r):
    """[value, type] of one option or colour of a team, None when the save has no (plain) row for it."""
    if r["kind"] not in ("optionKey", "colorKey"):
        raise ModError("this is not a uniform change.")
    got = c.execute(f"select optionValueInt, optionType, optionValueFloat, optionValueText from t_team_attributes where teamLocalID = ? and {r['kind']} = ?",
                    (local, r["key"])).fetchall()
    return list(got[0][:2]) if len(got) == 1 and got[0][0] is not None and got[0][2:] == (None, None) else None


# ---------- plan ----------
def plan(league, team, uniforms, saves=None):
    """The fewest hidden changes that make each of these uniforms ("Home", "Away", "Alternate 1"...) of the team its own to
    the game. Reads only. {"ok", "why" (a sentence when not ok), "league", "league_name", "team_id", "team", "uniforms": the names asked for, "changes":
    [{"uniform", "text", "seen": "no" | "hardly", "rows": [{"kind", "key", "old", "new"}]}], "before" / "after": {uniform:
    values} of the whole team, "question": what to ask the player}."""
    path, guid = _path(league, saves), _guid(team)
    _, c = _open(path)
    try:
        local, name = _local(c, guid)
        lg = teams._league(path)
        mine = next((t for t in lg["teams"] if t["id"] == team), None)
        out = {"ok": False, "why": None, "league": os.path.basename(path), "league_name": lg["name"], "team_id": team,
               "team": name, "uniforms": list(uniforms), "changes": [], "before": {}, "after": {}, "question": None}
        why = "The team is not in this league any more." if not mine or local is None else _refuse(c, path, guid)
        if why:
            return {**out, "why": why}
        have = {u["name"]: u["values"] for u in mine["uniforms"]}
        want = [n for n in teams.SLOTS if n in have and n in uniforms]
        if set(uniforms) - set(have):
            return {**out, "why": f"The {name} have no uniform called {', '.join(sorted(set(uniforms) - set(have)))}."}
        # of uniforms that look the same to the game, one may stay as it is: one that needs no look of its own, else the first
        change = []
        for n in want:
            twins = [m for m in have if have[m] == have[n]]
            if any(m not in want for m in twins) or twins.index(n) > 0:
                change.append(n)
        others = [(g, t, u) for g in teams.read(os.path.dirname(path)) for t in g["teams"] for u in t["uniforms"]
                  if (g["id"], t["id"]) != (lg["id"], team)]
        holders = lambda v: {(g["id"], t["id"]) for g, t, u in others if u["values"] == v}
        got = {}
        for n in change:                                       # one at a time: each has its own "not more than today"
            now = [{"name": m, "values": got[m][1] if m in got else v} for m, v in have.items()]
            ways = teams.separate(now, [n], lambda v: holders(v) <= holders(have[n]))[n]
            if ways:
                got[n] = ways, {**have[n], **{w[0]: w[1] for w in ways}}
        out.update(before=have, after={**have, **{n: v for n, (_, v) in got.items()}})
        stuck = [n for n in change if n not in got]
        for n, (ways, _) in got.items():
            keys, colours, rows, words = teams.SLOTS[n], teams.COLOURS[n], [], []
            for option, value, _, paint, seen in ways:
                todo = [("optionKey", keys[(UNIFORM + TEAM).index(option)], [value, 0])]
                todo += [("colorKey", colours[dst], _row(c, local, {"kind": "colorKey", "key": colours[src]})) for dst, src in paint.items()]
                for kind, key, new in todo:
                    old = _row(c, local, {"kind": kind, "key": key})
                    if old is None or new is None or (kind == "optionKey" and old[1] != 0):
                        stuck.append(n)
                        break
                    if old != new:
                        rows.append({"kind": kind, "key": key, "old": old, "new": new})
                words.append(WHAT[option].format(on="stirrup" if have[n]["Stirrups"] else "sock",
                                                 how="hidden in the jersey colour" if "JerseyColor0" in paint.values() else "a hair different"))
            hard = any(w[4] == "hardly" for w in ways)
            out["changes"].append({"uniform": n, "seen": "hardly" if hard else "no", "rows": rows,
                                   "text": " and ".join(words) + (". You can hardly see it (look at the numbers)." if hard else ". It can't be seen.")})
    finally:
        c.close()
    if stuck:
        out["changes"] = []
        return {**out, "why": f"The {name} {', '.join(dict.fromkeys(stuck))} uniform can't be told apart with a change nobody sees. Change something "
                              "small on it in the game's team editor (sock stripes, stirrups or pants style), save it there and try again."}
    lines = "\n".join(f"{x['uniform']}: {x['text']}" for x in out["changes"])
    out["ok"] = True
    out["question"] = (f"To the game, some uniforms of the {name} are the same. To give each its own gear, the tool makes a tiny change to the "
                       f"team in your save of \"{lg['name']}\":\n{lines}\nYour saves are backed up first, and you can undo it here at any time. "
                       "Change the save?") if out["changes"] else None
    return out


# ---------- what was changed ----------
def _book(mm):
    return os.path.join(mm.home, "uniform_tags.json")


def tags(mm):
    """Every change made and not undone, oldest first: the plan's fields + "id", "when", "backup" (file name), "done"."""
    try:
        with open(_book(mm), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        raise ModError(f"the list of hidden uniform changes can't be read ({e}): {_book(mm)}. Nothing was changed.") from None


def _keep(mm, rows):
    _replace(_book(mm), json.dumps(rows, indent=1).encode())


def _replace(path, data):
    """Write a whole file or nothing."""
    tmp = path + ".smb4mm.tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        with open(tmp, "rb") as f:
            if f.read() != data:
                raise OSError("the disk did not keep what was written")
        os.replace(tmp, path)
    except OSError as e:
        raise ModError(f"{os.path.basename(path)} could not be written ({e}). It is as it was.") from None
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


# ---------- write ----------
def _tables(c):
    """Everything in the save but the option rows, and the option rows by team and key."""
    rest = {"": c.execute("select type, name, sql from sqlite_master").fetchall(), "v": c.execute("pragma user_version").fetchone()}
    for (t,) in c.execute("select name from sqlite_master where type = 'table'").fetchall():
        if t != "t_team_attributes":
            rest[t] = c.execute(f'select * from "{t}"').fetchall()
    return rest, {r[:3]: r[3:] for r in c.execute("select * from t_team_attributes")}


def _write(mm, path, guid, edits, label, note=lambda backup: None, playing=False):
    """edits: [(kind, key, expected [value, type], new [value, type])] of one team -> the save, or nothing at all.
    note(the backup's file name) runs right before the save is swapped."""
    mm.ensure_closed()
    if not mm.saves:
        raise ModError("this is not the usual mod manager folder, so your saves are left alone: nothing was changed.")
    if os.path.commonpath([os.path.abspath(mm.saves), os.path.abspath(path)]) != os.path.abspath(mm.saves):
        raise ModError("this save is not in the folder the tool backs up, so it was not changed.")
    raw, c = _open(path)
    try:
        why = _refuse(c, path, guid, playing)
        local, _ = _local(c, guid)
        if why or local is None:
            raise ModError(why or "The team is not in this league any more.")
        rest, options = _tables(c)
        for kind, key, old, new in edits:
            if _row(c, local, {"kind": kind, "key": key}) != old:
                raise ModError("the team was changed since you looked at it. Nothing was changed: try again.")
            c.execute(f"update t_team_attributes set optionValueInt = ?, optionType = ? where teamLocalID = ? and {kind} = ?", (*new, local, key))
            options[(local, key, None) if kind == "optionKey" else (local, None, key)] = (new[0], None, None, new[1])
        c.commit()
        blob = zlib.compress(c.serialize(), 1)
    finally:
        c.close()
    c = sqlite3.connect(":memory:")                            # read it back: only those rows differ
    try:
        c.deserialize(zlib.decompress(blob))
        if c.execute("pragma integrity_check").fetchone()[0] != "ok" or _tables(c) != (rest, options):
            raise ModError("the changed save did not check out. Nothing was changed.")
    finally:
        c.close()
    zipped = mm.backup_saves(label)
    try:
        with zipfile.ZipFile(zipped or "") as z:
            kept = z.read(os.path.relpath(path, mm.saves).replace("\\", "/")) == raw
    except (OSError, KeyError, zipfile.BadZipFile):
        kept = False
    if not kept:
        raise ModError("your saves could not be backed up, so nothing was changed.")
    mm.ensure_closed()
    with open(path, "rb") as f:
        if f.read() != raw:
            raise ModError("the game wrote this save just now. Nothing was changed: close the game and try again.")
    note(os.path.basename(zipped))
    _replace(path, blob)


def apply(p, mm, confirmed=False, saves=None):
    """Make the plan's changes. Returns the tag's record (see tags)."""
    if not p.get("ok"):
        raise ModError(p.get("why") or "there is nothing to change.")
    if not p["changes"]:
        raise ModError("these uniforms already differ to the game: nothing to change.")
    if confirmed is not True:
        raise ModError(p["question"])
    path, book = _path(p["league"], saves), tags(mm)
    if plan(p["league"], p["team_id"], p["uniforms"], saves)["changes"] != p["changes"]:
        raise ModError("the team was changed since you looked at it. Nothing was changed: try again.")
    rec = {**{k: p[k] for k in ("league", "league_name", "team_id", "team", "changes", "before", "after")},
           "id": max([t["id"] for t in book], default=0) + 1, "when": time.strftime("%Y-%m-%d %H:%M"), "done": False}

    def note(backup):                                          # before the swap: a crash leaves a note, never an unknown change
        rec["backup"] = backup
        _keep(mm, book + [rec])
    try:
        _write(mm, path, _guid(p["team_id"]), [(r["kind"], r["key"], r["old"], r["new"]) for x in p["changes"] for r in x["rows"]],
               "before-uniform-tag", note)
    except BaseException:
        if rec.get("backup"):
            _keep(mm, book)
        raise
    rec["done"] = True
    _keep(mm, book + [rec])
    mm.say(f"{p['team']}: hidden change to {', '.join(x['uniform'] for x in p['changes'])} saved in \"{p['league_name']}\"")
    return rec


def _uniforms(path, team):
    return {u["name"]: u["values"] for t in teams._league(path)["teams"] if t["id"] == team for u in t["uniforms"]}


def undo(tag, mm, saves=None):
    """Put back what a tag changed (the league may have been played since). A uniform somebody restyled in the team editor
    since is left alone. {"restored": [uniforms], "left": [uniforms], "before", "after": for update_pack}"""
    book = tags(mm)
    rec = next((t for t in book if t["id"] == tag), None)
    if rec is None:
        raise ModError("that hidden change is not in the list (any more).")
    same = lambda t: (t["league"], t["team_id"]) == (rec["league"], rec["team_id"])
    mine = {x["uniform"] for x in rec["changes"]}
    later = [t for t in book[book.index(rec) + 1:] if same(t) and mine & {x["uniform"] for x in t["changes"]}]
    if later:
        raise ModError(f"the same uniform was changed again after this: undo number {later[-1]['id']} first.")
    path, guid = _path(rec["league"], saves), _guid(rec["team_id"])
    _, c = _open(path)
    edits, done, left, before = [], [], [], _uniforms(path, rec["team_id"])
    try:
        local, _ = _local(c, guid)
        for x in rec["changes"] if local is not None else []:
            now = [(r, _row(c, local, r)) for r in x["rows"]]
            if any(r["kind"] == "optionKey" and v not in (r["new"], r["old"]) for r, v in now):
                left.append(x["uniform"])
                continue
            done.append(x["uniform"])
            edits += [(r["kind"], r["key"], v, r["old"]) for r, v in now if v == r["new"] != r["old"]]
    finally:
        c.close()
    if edits:
        _write(mm, path, guid, edits, "before-uniform-undo", playing=True)
    _keep(mm, [t for t in book if t is not rec])
    return {"restored": done, "left": left, "team": rec["team"], "before": before, "after": _uniforms(path, rec["team_id"])}


# ---------- packs made for the old values ----------
def retarget(ops, change, keep=True):
    """(ops for the new values, how many were touched). change: {"team", "before", "after"} (a plan, a tag or undo()'s answer).
    keep=True: every uniform keeps the look it has now, so a look two uniforms shared becomes one each. keep=False: a look
    follows the uniform it is named after and leaves the others."""
    from .modmgr import op_key
    out = []                                                   # (op as it was, what becomes of it or None)
    for op in ops:
        u, new = op.get("uniform"), None
        if isinstance(u, dict) and op.get("team") in (None, change["team"]):
            side = teams.side(u)
            on = [m for m, v in change["before"].items() if side.items() <= v.items()]
            if any(change["before"][m] != change["after"][m] for m in on):
                who = {k: v for k, v in u.items() if k in PLAYER}
                to = on if keep or op.get("wears") not in on else [op["wears"]]
                new = [dict(op, uniform={**{k: change["after"][m][k] for k in side}, **who}, wears=m) for m in to]
                if not set(TEAM) & set(u) and "team" not in op:        # an old pack's look for whoever wears this: it stays, too
                    new.insert(0, op)
        out.append((op, new))
    seen, ops, n = {op_key(op) for op, new in out if new is None}, [], 0
    for op, new in out:
        kept = []
        for o in new or ():                                    # two uniforms that are the same again: the first look counts
            if op_key(o) not in seen:
                seen.add(op_key(o))
                kept.append(o)
        ops += [op] if new is None else kept
        n += new is not None and kept != [op]
    return ops, n


def _places(mm):
    """{pack id: {"name", "at": [folders and zips that hold it]}}: the library and the pack folder."""
    from . import packs, teamlook
    out = {}
    for mid, m in mm.library().items():
        if not teamlook.is_look(m):                            # an opponent's look is theirs
            out[mid] = {"name": m["name"], "ops": m["ops"], "at": [mm.mod_dir(mid)]}
    for r in packs.scan():
        if r["ok"]:
            e = out.setdefault(r["id"], {"name": r["name"], "ops": None, "at": []})
            if e["ops"] is None:
                e["ops"] = packs.load_source(r["file"])[0]["ops"]
            e["at"].append(r["file"])
    return out


def packs_for(mm, change):
    """[{"id", "name", "looks": ops to rewrite, "on"}] of the packs and mods made for the values this changed."""
    out = []
    for mid, e in _places(mm).items():
        n = retarget(e["ops"], change)[1]
        if n:
            out.append({"id": mid, "name": e["name"], "looks": n, "on": mid in mm.state["enabled"]})
    return out


def update_pack(mm, pack, change, keep=True):
    """Rewrite one pack's uniform values old -> new, in the library and in the pack folder (version + 1). Returns the number
    of looks changed; Apply puts them in the game."""
    from . import packs
    from .texturetool import next_version
    e = _places(mm).get(pack)
    if not e:
        raise ModError(f"{pack} is not in your mod manager or pack folder.")
    most = 0

    def rewrite(raw):
        nonlocal most
        m = json.loads(raw.decode("utf-8-sig"))
        m["ops"], n = retarget(m["ops"], change, keep)
        most = max(most, n)
        return json.dumps({**m, "version": next_version(m["version"])}, indent=1, ensure_ascii=False).encode() if n else None
    for at in e["at"]:
        if os.path.isdir(at):
            p = os.path.join(at, "mod.json")
            with open(p, "rb") as f:
                new = rewrite(f.read())
            if new:
                _replace(p, new)
            continue
        with zipfile.ZipFile(at) as z:
            name = packs._zip_prefix(z.namelist()) + "mod.json"
            new = rewrite(z.read(name))
            if new:
                with zipfile.ZipFile(at + ".part", "w", zipfile.ZIP_DEFLATED) as w:
                    for i in z.infolist():
                        w.writestr(i, new if i.filename == name else z.read(i))
        if new:
            os.replace(at + ".part", at)
            if pack in mm.state.get("texture_packs", {}):      # the library copy is up to date already
                mm.state["texture_packs"][pack].update(file=at, sig=packs.sig(at))
                mm.save()
    return most


# ---------- command line: smb4mm.py uniform ... ----------
USAGE = """smb4mm.py uniform plan <league> <team> <uniform> [...]      what would be changed (reads only)
smb4mm.py uniform apply <league> <team> <uniform> [...] --yes   back up, then make the hidden change
smb4mm.py uniform list                                     hidden changes made
smb4mm.py uniform undo <number>                            put one back
smb4mm.py uniform packs <number>                           packs made for the old values
smb4mm.py uniform update <number> <pack> [--split]         rewrite one (--split: a look stays only on the uniform it is named after)"""


def main(mm, args):
    sub, rest = (args[0] if args else ""), [a for a in args[1:] if not a.startswith("--")]
    if sub in ("plan", "apply") and len(rest) >= 3:
        lg = [g for g in teams.read() if rest[0].lower() in (g["name"].lower(), g["id"].lower())]
        hit = [(g, t) for g in lg for t in g["teams"] if t["name"].lower() == rest[1].lower()]
        if len(hit) != 1:
            raise ModError(f"{len(hit)} teams called {rest[1]} in a league called {rest[0]}: give the league's file name (league-....sav) and the team's name")
        g, t = hit[0]
        p = plan(g["id"], t["id"], rest[2:])
        print(p["why"] or p["question"] or "These uniforms already differ to the game: nothing to change.")
        for x in p["changes"]:
            for r in x["rows"]:
                print(f"  {x['uniform']}: {r['kind']} {r['key']}: {r['old']} -> {r['new']}")
        if sub == "apply" and p["ok"] and p["changes"]:
            if "--yes" not in args:
                raise ModError("nothing was changed: add --yes to do it")
            rec = apply(p, mm, True)
            print(f"done: number {rec['id']} (backup {rec['backup']})")
    elif sub == "list" and not rest:
        for t in tags(mm):
            print(f"{t['id']}  {t['when']}  {t['team']} ({t['league_name']}): " + "; ".join(f"{x['uniform']}: {x['text']}" for x in t["changes"]))
    elif sub in ("undo", "packs", "update") and rest and rest[0].isdigit():
        if sub == "undo":
            r = undo(int(rest[0]), mm)
            print("put back:", ", ".join(r["restored"]) or "nothing", *(["- left alone, restyled since:", ", ".join(r["left"])] if r["left"] else []))
            return
        t = next((t for t in tags(mm) if t["id"] == int(rest[0])), None)
        if t is None:
            raise ModError("no hidden change with that number (smb4mm uniform list)")
        if sub == "packs":
            for e in packs_for(mm, t):
                print(f"{e['id']}  {e['name']}  {e['looks']} look(s){'  [on]' if e['on'] else ''}")
        elif len(rest) == 2:
            print(f"{update_pack(mm, rest[1], t, '--split' not in args)} look(s) rewritten: run 'apply' to put them in the game")
        else:
            raise SystemExit(USAGE)
    else:
        raise SystemExit(USAGE)
