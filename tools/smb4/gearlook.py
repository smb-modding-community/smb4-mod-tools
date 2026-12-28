"""Gear looks: a ready-made shape and/or exact colours for one piece of gear, worn by one team or by one of its players
(the Texture Tool's records of the ops gear_style and gear_colour; the shapes and pictures themselves: gearshape.py).

    {"n", "piece": "catcher_mask", "style": "hockey" ("game" = the game's own shape), "colours": {"cap": "#FF6A00"},
     "target": {"team", "uniforms": [{"name", "values"}], "player": {"name", "values"} or None} or None}

A player's look wins over the team's for that piece: it always writes both ops, and a "game" style / empty colours op puts
nothing in the game, it only keeps the team's look off that player.
"""
import re

from .charrules import PLAYER

CATCHING = "Shows while the player catches."


def _pro(style, **cloth):
    """The parts of a pro guard: its cloth pieces, then what they all have. A part of two styles stands here once per style."""
    return [(k, x, style) for k, x in {**cloth, "edge": "Edge", "straps": "Straps", "tabs": "Strap tabs", "pad": "Inside"}.items()]


# piece -> label, when it shows, its shapes [(style, label)], its parts [(part, label, the style that has it or None)]
PIECES = {
    "batting_helmet": {"label": "Batting helmet", "note": "Shows while batting and running the bases.",
                       "styles": [("game", "Shiny (the game's own)"), ("matte", "Matte")], "parts": []},
    "catcher_mask": {"label": "Catcher's mask", "note": CATCHING, "styles": [("game", "The game's own"), ("hockey", "Hockey style")],
                     "parts": [("cap", "Helmet", None), ("bill", "Trim", None), ("cage", "Cage", None), ("pads", "Pads", None),
                               ("plate", "Back plate", "hockey"), ("straps", "Straps", "hockey"), ("clips", "Clips", "hockey")]},
    "chest_protector": {"label": "Chest protector", "note": CATCHING, "styles": [("game", "The game's own")],
                        "parts": [("part1", "Colour 1", None), ("part2", "Colour 2", None), ("part3", "Colour 3", None)]},
    "shin_guards": {"label": "Shin guards", "note": CATCHING, "styles": [("game", "The game's own")],
                    "parts": [("part1", "Colour 1", None), ("part2", "Colour 2", None), ("part3", "Colour 3", None)]},
    "elbow_guard": {"label": "Elbow guard", "note": "Shows while batting, on players who wear one (player editor).",
                    "styles": [("game", "The game's own"), ("srz", "Pro moulded guard"), ("srz2", "Pro moulded guard, two-piece"), ("shell", "Moulded shell")],
                    "parts": [("base", "Sleeve", "game"), ("part1", "Pads and strap", "game"),
                              ("shell", "Shell", "shell"), ("cap", "Elbow cap", "shell"), ("edge", "Edge", "shell"), ("straps", "Straps", "shell"),
                              *_pro("srz", cover="Shell", panel="Elbow panel"), *_pro("srz2", cover="Upper piece", panel="Elbow panel", lower="Forearm piece")]},
    "ankle_guard": {"label": "Ankle guard", "note": "Shows while batting, on players who wear one (player editor).",
                    "styles": [("game", "The game's own"), ("srz", "Pro leg guard"), ("shell", "Moulded shell")],
                    "parts": [("base", "Straps and edge", "game"), ("part1", "Shield", "game"),
                              ("shell", "Shell", "shell"), ("edge", "Edge", "shell"), ("straps", "Straps", "shell"),
                              *_pro("srz", cover="Shell", panel="Shin panel", foot="Foot piece")]}}
# without JerseyNumber: not known yet if the game answers it (knowledge-base/formats/characters_mac.md)
WHO = tuple(c for c in PLAYER if c != "JerseyNumber")
REGULAR_HEADS = {0: 32, 1: 12}                             # Gender -> how many plain head shapes (after them: special heads)
HEX = re.compile(r"#[0-9A-Fa-f]{6}")


def parts(piece, style):
    return [p for p, _, only in PIECES[piece]["parts"] if only in (None, style)]


def check(op):
    """What is wrong with a gear_style / gear_colour op of a mod, or None."""
    p = PIECES.get(op["piece"]) if isinstance(op["piece"], str) else None
    if not p:
        return f"'piece' must be one of {', '.join(PIECES)}"
    if op["op"] == "gear_style":
        styles = [s for s, _ in p["styles"]]
        return None if op["style"] in styles else f"'style' must be one of {', '.join(styles)}"
    c = op["colours"]
    if not isinstance(c, dict) or not set(c) <= {x for x, _, _ in p["parts"]} or \
            not all(isinstance(v, str) and HEX.fullmatch(v) for v in c.values()):
        return f"'colours' must give #RRGGBB colours for {', '.join(x for x, _, _ in p['parts'])}"
    return None


def head(player):
    """The head a player ({"values"}) has: Head_Male_26, or None for one of the special heads."""
    sex, shape = player["values"]["Gender"], player["values"]["HeadShape"]
    return f"Head_{('Male', 'Female')[sex]}_{shape + 1:02d}" if shape < REGULAR_HEADS[sex] else None


def problem(rec, others=()):
    """Why a look can't be saved yet (a sentence), or None. others: the pack's other looks."""
    t = rec["target"]
    if not t:
        return "pick the team first."
    if not t["uniforms"]:
        return f"tick at least one uniform of the {t['team']}."
    who = t.get("player")
    if who and rec["piece"] == "catcher_mask" and rec["style"] != "game" and not head(who):
        return f"{who['name']} has one of the special heads, which only fit the game's own mask."
    covers = lambda o: o["piece"] == rec["piece"] and o["target"] and not o["target"].get("player") and \
        any(u["values"] == v["values"] for u in o["target"]["uniforms"] for v in t["uniforms"])
    p = PIECES.get(rec["piece"])                           # None: clothes
    if p and len(p["styles"]) == 1 and not rec["colours"] and not (who and any(covers(o) for o in others)):
        return "pick a colour first."
    return None


def ops(rec):
    t, seen, out = rec["target"], [], []
    who = t.get("player")
    for u in t["uniforms"]:
        values = {**u["values"], **(who["values"] if who else {})}
        if values in seen:                                 # home and alternate can be the same uniform to the game
            continue
        seen.append(values)
        name = dict({"uniform": values, "team": t["team"], "wears": u["name"]}, **({"player": who["name"]} if who else {}))
        if who or rec["style"] != "game":
            out.append(dict({"op": "gear_style", "piece": rec["piece"], "style": rec["style"]}, **name))
        if who or rec["colours"]:
            mine = {k: v for k, v in rec["colours"].items() if k in parts(rec["piece"], rec["style"])}
            out.append(dict({"op": "gear_colour", "piece": rec["piece"], "colours": mine}, **name))
    return out


def records(ops_):
    """Records of a pack's gear_style / gear_colour ops (the reverse of ops())."""
    by, out = {}, []                                       # (piece, uniform) -> {op name: op}
    for o in ops_:
        by.setdefault((o["piece"], tuple(sorted(o["uniform"].items()))), {})[o["op"]] = o
    for (piece, _), pair in by.items():
        o = next(iter(pair.values()))
        r = {"piece": piece, "style": pair.get("gear_style", {}).get("style", "game"),
             "colours": dict(pair.get("gear_colour", {}).get("colours", {}))}
        own = {k: v for k, v in o["uniform"].items() if k in PLAYER}
        t = {"team": str(o.get("team") or "One team"),
             "player": {"name": str(o.get("player") or "One player"), "values": own} if own else None}
        u = {"name": str(o.get("wears") or "Uniform"), "values": {k: v for k, v in o["uniform"].items() if k not in PLAYER}}
        same = next((x for x in out if all(x[k] == r[k] for k in r) and all(x["target"][k] == t[k] for k in t)), None)
        if same:
            same["target"]["uniforms"].append(u)
        else:
            out.append(dict(r, n=len(out) + 1, target=dict(t, uniforms=[u])))
    return out


# ---------- the tool's 3D view ----------
GUARD = {"base": "#3566B0", "part1": "#E6AA1E", "shell": "#3566B0", "cap": "#3566B0", "edge": "#1B1D22", "straps": "#24262C",
         "cover": "#3566B0", "panel": "#3566B0", "lower": "#3566B0", "foot": "#3566B0", "tabs": "#E8E8E8", "pad": "#141416"}
SAMPLE = {"batting_helmet": {"cap": "#3566B0", "bill": "#E6AA1E"},
          "catcher_mask": {"cap": "#3566B0", "bill": "#E6AA1E", "cage": "#8A8F96", "pads": "#2A2A2E", "straps": "#141416"},
          "chest_protector": {"part1": "#3566B0", "part2": "#E6AA1E", "part3": "#F2F2F2"},
          "shin_guards": {"part1": "#3566B0", "part2": "#E6AA1E", "part3": "#F2F2F2"},
          "elbow_guard": GUARD, "ankle_guard": GUARD}


def picture(rec, read, size=1024):
    """Upright RGB picture of the piece for the 3D view: the picked colours, sample team colours for the other parts.
    read(game file) -> PIL image."""
    from PIL import Image
    from . import gearshape
    p, may = gearshape.PIECES[rec["piece"]], parts(rec["piece"], rec["style"])
    if rec["piece"] == "batting_helmet":
        p, may = gearshape.HELMET, gearshape.HELMET["parts"]
    colours = {k: v for k, v in {**SAMPLE[rec["piece"]], **rec["colours"]}.items() if k in may}
    out = read(p["detail"]).convert("RGB").resize((size, size)).convert("RGBA")
    out.alpha_composite(gearshape.colour_picture(p, colours, read, size))
    return out.convert("RGB").transpose(Image.FLIP_TOP_BOTTOM)


def rough(rec):
    """How rough the 3D views draw a piece (0 = mirror, 1 = chalk), or None: as everything else."""
    from . import gearshape
    return gearshape.ROUGH[rec["style"]] if rec["piece"] == "batting_helmet" else None


def places(rec, assets=None):
    """([(pos, uv, tri)], player round it as (pos, tri)) for the 3D view, on the picked player's head or body."""
    from . import gear, gear3d, gearshape, guardshape
    who = (rec["target"] or {}).get("player")
    if rec["piece"] in guardshape.FILES:                    # the left one, as a right-handed batter wears it (0 = bats left), on this player's body
        name, side = gearshape.BODIES[who["values"]["Body"] if who else 4], "Left"
        if who and who["values"]["BattingHand"] == 0:
            side = "Right"
        if rec["style"] == "game":
            mesh = gear3d._mesh(f"{name}_{guardshape.FILES[rec['piece']]}_{side}", assets)
        else:
            pos, _, uv, tri, _ = guardshape.build(rec["piece"], rec["style"], name[len("Player_"):], side, assets)[0]
            mesh = pos.astype("f4"), gearshape.np.c_[uv[:, 0], 1 - uv[:, 1]].astype("f4"), tri.astype("u4")
        sex = name.split("_")[1]
        elbow = rec["piece"] == "elbow_guard"
        round_it = [name + ("_Jersey_Classic_WithGuard_" + side if elbow and sex == "Male" else "_Jersey_Classic"), name + "_Arm_Right", name + "_Arm_Left",
                    name + ("_Pants_BootCut" if elbow else "_Pants_BootCut_WithGuard_" + side), f"Player_{sex}_Cleats_MidCut_01", f"Head_{sex}_01"]
        return [mesh], gear3d.joined(round_it, assets)
    if rec["piece"] == "batting_helmet":                    # one flap, on the side the pitcher sees
        h, side = (head(who) if who else None) or "Head_Male_02", "Right" if who and who["values"]["BattingHand"] == 0 else "Left"
        sex = "Female" if "Female" in h else "Male"
        return [gear3d._mesh(f"{h}_Helmet_01_{side}", assets)], gear3d.joined([h, gear3d._BODY[sex] + "_Jersey_Classic"], assets)
    if rec["piece"] != "catcher_mask":
        item = gear.ITEMS[rec["piece"]]
        which = who["values"]["Gender"] if who else 0
        return gear3d.places(item, which, assets), gear3d.body(item, which, assets)
    h = (head(who) if who else None) or "Head_Male_02"
    pos, uv, tri = gear3d._mesh(h + "_CatchersMask", assets)
    if rec["style"] == "hockey":
        pos, _, uv, tri = gearshape.hockey(gearshape.fit_to(pos, h))
        uv = gearshape.np.c_[uv[:, 0], 1 - uv[:, 1]]
    body = gear3d._BODY["Female" if "Female" in h else "Male"]
    round_it = gear3d.joined([h, body + "_Jersey_Classic", body + "_Arm_Right", body + "_Arm_Left"], assets)
    return [(pos.astype("f4"), uv.astype("f4"), tri.astype("u4"))], round_it
