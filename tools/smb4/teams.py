"""Teams and their uniforms, read from the league saves. READ ONLY: the saves are opened for reading and unpacked in
memory; nothing is ever written.

    lg = read()                 # [{"id", "name", "teams": [{"id", "name", "uniforms": [{"name", "values", "sleeveless"}]}]}]
    wearers(lg, values)         # [(league, team, uniform)] that look the same to the game's picture rules

"values" = the four options the rules can see (smb4/charrules.py UNIFORM). Two uniforms with the same four values can't
be told apart: a picture made for one shows on both. Keys: knowledge-base/data/option_keys.md.
"""
import glob
import os
import sqlite3
import zlib

from .charrules import UNIFORM

# uniform name -> its keys in t_team_attributes: the four UNIFORM values, then the jersey cut (1 = sleeveless)
SLOTS = {"Home": (23, 33, 34, 35, 21), "Away": (77, 79, 80, 81, 76)}
SLOTS.update({f"Alternate {k + 1}": tuple(n + 8 * k for n in (116, 117, 118, 119, 115)) for k in range(6)})


def _league(path):
    with open(path, "rb") as f:
        db = zlib.decompress(f.read())
    c = sqlite3.connect(":memory:")
    try:
        c.deserialize(db)
        name = c.execute("select name from t_leagues").fetchone()
        opts = {}
        for team, key, v in c.execute("select teamLocalID, optionKey, optionValueInt from t_team_attributes "
                                      "where optionKey is not null"):
            opts.setdefault(team, {})[key] = v
        teams = []
        for local, guid, team in c.execute("select l.localID, l.GUID, t.teamName from t_team_local_ids l "
                                           "join t_teams t on t.GUID = l.GUID order by t.teamName"):
            o = opts.get(local, {})
            teams.append({"id": guid.hex(), "name": team, "uniforms": [
                {"name": n, "values": {u: int(o.get(k) or 0) for u, k in zip(UNIFORM, keys)}, "sleeveless": o.get(keys[4]) == 1}
                for n, keys in SLOTS.items() if o.get(keys[0]) is not None]})
    finally:
        c.close()
    return {"id": os.path.basename(path), "name": name[0] if name else "League", "teams": teams}


def read(saves=None):
    """Every league that can be read, by name ([] when there are no saves). A franchise is a copy of its league: a copy
    with the same uniforms is left out, a changed one is numbered."""
    import smb4paths
    saves = saves or smb4paths.find_saves()
    out = []
    for p in sorted(glob.glob(os.path.join(saves, "league-*.sav"))) if saves else []:
        try:
            lg = _league(p)
        except (OSError, zlib.error, sqlite3.Error):        # another format or half written: leave it out
            continue
        looks = lambda g: [(t["name"], t["uniforms"]) for t in g["teams"]]
        if any(t["uniforms"] for t in lg["teams"]) and not any(g["name"] == lg["name"] and looks(g) == looks(lg) for g in out):
            out.append(lg)
    out.sort(key=lambda g: g["name"].lower())
    names = [g["name"] for g in out]
    for i, g in enumerate(out):
        if names[:i].count(names[i]):
            g["name"] += f" ({names[:i].count(names[i]) + 1})"
    return out


def wearers(leagues, values):
    return [(g, t, u) for g in leagues for t in g["teams"] for u in t["uniforms"] if u["values"] == values]


def _names(rows):
    n = list(dict.fromkeys(f"{t['name']} ({u['name']})" for _, t, u in rows))
    return ", ".join(n[:5]) + (f" and {len(n) - 5} more" if len(n) > 5 else "")


def warnings(leagues, target, sleeves=False):
    """What a player should know about a target {"league", "team_id", "team", "uniforms": [{"name", "values"}]}."""
    if not target:
        return []
    mine, out = {u["name"] for u in target["uniforms"]}, []
    same, own, far, bare = [], [], [], []
    for u in target["uniforms"]:
        hits = wearers(leagues, u["values"])
        here = [h for h in hits if h[0]["id"] == target.get("league")]
        me = [h for h in here if h[1]["id"] == target.get("team_id")]
        same += [h for h in here if h not in me and h not in same]
        own += [h for h in me if h[2]["name"] not in mine and h not in own]
        far += [h for h in hits if h not in here and h[1]["name"] != target["team"]
                and (h[1]["name"], h[2]["name"]) not in {(s[1]["name"], s[2]["name"]) for s in here}]
        bare += [h[2]["name"] for h in me if h[2]["name"] == u["name"] and h[2]["sleeveless"]]
    if target["uniforms"] and not target.get("team_id"):
        out.append(f"{target['team']}: this uniform is not in your leagues now (another league, or it was changed in the "
                   "team editor). The pack still works for the uniform it was made for; pick the team again to update it.")
    if same:
        out.append(f"Also shows on: {_names(same)}. Those uniforms have the same jersey style, pants, socks and stirrups, "
                   "and the game can't tell them apart. Change one of them in the team editor, then pick the team again here.")
    if own:
        out.append(f"Also shows on this team's {', '.join(h[2]['name'] for h in own)} uniform: it has the same jersey style, "
                   "pants, socks and stirrups.")
    if far:
        out.append(f"In your other leagues it also shows on: {_names(far)}.")
    if sleeves and bare:
        out.append(f"The {', '.join(bare)} uniform is sleeveless: a sleeve logo can't show on it.")
    return out
