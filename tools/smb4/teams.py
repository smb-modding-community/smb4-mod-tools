"""Teams and their uniforms, read from the league saves. READ ONLY: the saves are opened for reading and unpacked in
memory; nothing is ever written.

    lg = read()                 # [{"id", "name", "teams": [{"id", "name", "colours", "uniforms": [{"name", "values", "sleeveless"}]}]}]
    wearers(lg, values)         # [(league, team, uniform)] that look the same to the game's picture rules

"values" = the options the rules can see: the uniform's (smb4/charrules.py UNIFORM) and the team's (TEAM). Only a copy of
a team has them all the same. A pack made with 2.11.0 has the uniform's four alone and shows on every team that has those.
Keys: knowledge-base/data/option_keys.md.
"""
import glob
import itertools
import os
import sqlite3
import zlib

from .charrules import PLAYER, TEAM, UNIFORM

# uniform name -> its keys in t_team_attributes: the UNIFORM values, name font, outline, number side, then the jersey cut
# (1 = sleeveless); TEAM_KEYS: home park, strikeout sound, crossing-home sound, the same for every uniform of a team
SLOTS = {"Home": (23, 33, 34, 35, 86, 94, 96, 21), "Away": (77, 79, 80, 81, 91, 95, 97, 76)}
SLOTS.update({f"Alternate {k + 1}": tuple(n + 8 * k for n in (116, 117, 118, 119, 120, 121, 122, 115)) for k in range(6)})
TEAM_KEYS = (2, 108, 110)
# uniform name -> colour name (Characters.mac ColorOption) -> its colorKey in t_team_attributes
_PARTS = ("JerseyColor0", "JerseyLabelOutlineColor", "JerseyLabelOutlineColor2", "PantColor0", "PantColor1", "PantColor2",
          "SockStripe0", "SockStripe1", "StirrupBody", "SockBody")
COLOURS = {"Home": dict(zip(_PARTS, (34, 92, 93, 42, 43, 44, 50, 51, 52, 53))),
           "Away": dict(zip(_PARTS, (38, 96, 97, 46, 47, 48, 54, 55, 56, 57)))}
COLOURS.update({f"Alternate {k + 1}": dict(zip(_PARTS, (n + 21 * k for n in (112, 125, 126, 116, 117, 118, 120, 121, 122, 123))))
                for k in range(6)})
PALETTE = ("Team colour 1", "Team colour 2", "Team colour 3", "Home cloth", "Away cloth")     # colorKey 0 to 4, always exact colours
SLEEVELESS = (1, 3, 5, 7, 15, 17, 21)     # JerseyStyle values the game names Sleeveless...; most saves have no jersey cut


def _values(o, keys):
    v = {c: int(o.get(k) or 0) for c, k in zip(UNIFORM, keys)}
    v.update({c: int(o[k]) for c, k in zip(TEAM, keys[4:7] + TEAM_KEYS) if o.get(k) is not None})
    return v


def _palette(rows):
    """[{"hex", "name"}] of a team's own colours, equal ones once. rows: (colorKey, ARGB in linear light)."""
    light = lambda c: round(255 * (c * 12.92 if c <= .0031308 else 1.055 * c ** (1 / 2.4) - .055))
    names = {}
    for k, v in sorted(rows):
        names.setdefault("#%02X%02X%02X" % tuple(light((v >> s & 255) / 255) for s in (16, 8, 0)), []).append(PALETTE[k])
    return [{"hex": h, "name": ", ".join([n[0], *(x[0].lower() + x[1:] for x in n[1:])])} for h, n in names.items()]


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
        own = {}
        for team, key, v in c.execute("select teamLocalID, colorKey, optionValueInt from t_team_attributes "
                                      "where colorKey between 0 and 4 and optionType = 3"):
            own.setdefault(team, []).append((key, v))
        teams = []
        for local, guid, team in c.execute("select l.localID, l.GUID, t.teamName from t_team_local_ids l "
                                           "join t_teams t on t.GUID = l.GUID order by t.teamName"):
            o = opts.get(local, {})
            teams.append({"id": guid.hex(), "name": team, "colours": _palette(own.get(local, [])), "uniforms": [
                {"name": n, "values": _values(o, keys), "sleeveless": o.get(keys[7]) == 1 or o.get(keys[0]) in SLEEVELESS}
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


FIRST, LAST, NUMBER, POSITION, ELBOW, ANKLE = 66, 67, 20, 54, 25, 26          # keys in t_baseball_player_options
WHO_KEYS = {"Gender": 0, "HeadShape": 12, "HairStyle": 15, "FacialHairStyle": 16, "EyebrowShape": 14, "Body": 22,
            "ThrowingHand": 4, "BattingHand": 5}         # what gearlook.WHO tells a player by


def players(league, team, saves=None):
    """[{"id", "name", "number", "position" (1 pitcher, 2 catcher ... 9), "values",
    "guards": the guard pieces the player wears}] of one team ("league-....sav", team id), catchers first. [] when the save can't be read."""
    import smb4paths
    path = os.path.join(saves or smb4paths.find_saves() or "", os.path.basename(league or ""))
    c = sqlite3.connect(":memory:")
    try:
        with open(path, "rb") as f:
            c.deserialize(zlib.decompress(f.read()))
        opts = {}
        for guid, k, v in c.execute(
                "select l.GUID, o.optionKey, o.optionValue from t_baseball_player_options o join t_baseball_player_local_ids l "
                "on l.localID = o.baseballPlayerLocalID join t_baseball_players p on p.GUID = l.GUID where p.teamGUID = ?",
                (bytes.fromhex(team),)):
            opts.setdefault(guid.hex(), {})[k] = v
    except (OSError, zlib.error, sqlite3.Error, ValueError):
        return []
    finally:
        c.close()
    out = []
    for guid, o in opts.items():
        n = int(o.get(NUMBER) or 0)
        out.append({"id": guid, "name": f"{o.get(FIRST) or ''} {o.get(LAST) or ''}".strip() or "No name",
                    "number": "00" if n == 0 else str(n - 1), "position": int(o.get(POSITION) or 0),
                    "guards": [p for p, k in (("elbow_guard", ELBOW), ("ankle_guard", ANKLE)) if o.get(k)],
                    "values": {c: int(o.get(k) or 0) for c, k in WHO_KEYS.items()}})
    return sorted(out, key=lambda p: (p["position"] != 2, p["position"], p["name"]))


def side(values):
    """The team's part of a look's values, without a player's own."""
    return {k: v for k, v in values.items() if k not in PLAYER}


def wearers(leagues, values):
    """Everyone a rule with these values shows on."""
    return [(g, t, u) for g in leagues for t in g["teams"] for u in t["uniforms"] if values.items() <= u["values"].items()]


def _names(rows):
    n = list(dict.fromkeys(f"{t['name']} ({u['name']})" for _, t, u in rows))
    return ", ".join(n[:5]) + (f" and {len(n) - 5} more" if len(n) > 5 else "")


def _changes(v):
    """Changes to a uniform that nobody sees but that make it another uniform to the game, per option: {option: [(new
    value, what to do in the team editor, {colour to paint: colour it gets}, "no" or "hardly" seen)]}. Seen in the editor
    2026-12-23: stripes are only colour on the sock (or, 1-3, on an ankle-cut stirrup), pants 4, 5 and 7 are one cut,
    outlines are thin, medium, thick, thin + thin, medium + thin, thin + medium."""
    out = {"SockPattern": [], "PantPattern": [], "JerseyLabelOutlineStyle": []}
    if v["SockPattern"] == 0 and v["Stirrups"] < 2:        # a shin-cut stirrup doesn't hold any stripe whole
        on, last, body = (("the stirrup colour (second box)", 3, "StirrupBody") if v["Stirrups"] else
                          ("the sock colour (first box)", 5, "SockBody"))
        out["SockPattern"] = [(k, f"Stripes {k} with the last two Socks boxes in {on}",
                               {"SockStripe0": body, "SockStripe1": body}, "no") for k in range(1, last + 1)]
    if v["PantPattern"] == 3:
        out["PantPattern"] = [(4, "Pants 5 with the third Pants box in the pants colour (first box)", {"PantColor2": "PantColor0"}, "no"),
                              (6, "Pants 7 with the second and third Pants boxes in the pants colour (first box)",
                               {"PantColor1": "PantColor0", "PantColor2": "PantColor0"}, "no")]
    one, two = "JerseyLabelOutlineColor", "JerseyLabelOutlineColor2"
    hide = lambda box, dst: (f"with the {box} Text box in the jersey colour", {dst: "JerseyColor0"})
    out["JerseyLabelOutlineStyle"] = [(k, f"Text Outline Style {k} {how}", paint, "hardly") for k, how, paint in {
        0: [(k, *hide("second", one)) for k in (1, 2, 3)], 1: [(k, *hide("third", two)) for k in (4, 6)],
        2: [(5, *hide("third", two))], 3: [(5, "with the third Text box in the colour of the second", {two: one})],
        4: [(5, "(a hair thicker)", {})], 5: [(4, "(a hair thinner)", {})], 6: [(4, "(a hair thinner)", {})],
    }.get(v.get("JerseyLabelOutlineStyle"), [])]
    return out


def separate(uniforms, names, free=lambda values: True):
    """{name: [(option, *its row of _changes)], or None} so that each of these uniforms of a team becomes its own to the
    game and still looks the same. free(values): may the uniform get these (nobody else has them)?"""
    taken, out = [u["values"] for u in uniforms], {}
    for u in uniforms:
        if u["name"] not in names:
            continue
        ways = _changes(u["values"])
        # stripes and pants before the outline: that one can cover a pinstripe, or is only hard to see
        sets = sorted(itertools.product(*([None, *w] for w in ways.values())),
                      key=lambda s: (s[2] is not None, sum(x is not None for x in s), s[0] is None))
        out[u["name"]] = None
        for s in sets:
            new = {**u["values"], **{o: x[0] for o, x in zip(ways, s) if x}}
            if new not in taken and free(new):
                taken.append(new)
                out[u["name"]] = [(o, *x) for o, x in zip(ways, s) if x]
                break
    return out


def tell_apart(uniforms, names):
    """{name: what to do in the game's team editor, or None}: separate() in words."""
    return {n: w and " and ".join(x[2] for x in w) for n, w in separate(uniforms, names).items()}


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
    if target.get("player"):                              # one player's own looks tell the teams apart
        same = far = []
    if same:
        out.append(f"Also shows on: {_names(same)}. To the game that is the same team: same uniform, name font, number "
                   "side, home park and sounds. Change one of those in the team editor, then pick the team again here.")
    if own:
        names = [h[2]["name"] for h in own]
        how = "\n".join(f"{n}: {x or 'any small change to it'}." for n, x in tell_apart(own[0][1]["uniforms"], names).items())
        out.append(f"Also shows on this team's {', '.join(names)} uniform: the game can't see colours, and the rest is the "
                   "same. To keep them apart, make this change in the game's team editor (Edit Uniforms) and save it, then tick "
                   f"your uniforms here again. The uniform looks the same, or nearly.\n{how}")
    if far:
        out.append(f"In your other leagues it also shows on: {_names(far)}.")
    if sleeves and bare:
        out.append(f"The {', '.join(bare)} uniform is sleeveless: a sleeve logo can't show on it.")
    return out
