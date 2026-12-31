"""Team-only pictures: rules in Characters.mac that give one team's uniform its own player picture.

The game picks a player's pictures with rules "condition -> file" (knowledge-base/formats/characters_mac.md). team_picture()
copies every rule that uses a stock picture, points the copy at a new file and adds the team's uniform to its
condition; the stock rule gets NOT(uniform), so exactly one of the two applies.

A uniform = the option values of a team's uniform (what its players wear): {"JerseyStyle": 0, "PantPattern": 0,
"SockPattern": 3, "Stirrups": 0} plus the TEAM options (name font and outline, number side, home park, two team sounds).
Teams have no id of their own there, but no two different teams have all ten the same.

A see-through full-colour picture can also go on top of a part, on a layer the part doesn't use yet (sleeve_layer:
the jersey uses layers 0-7, layer 8 is free; the recipe is the stock Head_Male_InnerMouth layer).

    d = clusterwrite.decode(mac_bytes)
    n = team_picture(d, "assets/characters/.../X_MSK.png.mt.stream", "assets/characters/.../X_7Q2.png.mt.stream", uniform)
    out = clusterwrite.write(d)
"""
import re
import struct

from . import clustergraph as G
from . import clusterinsert as I
from . import clusterwrite as W

UNIFORM = ("JerseyStyle", "PantPattern", "SockPattern", "Stirrups")
# Team options no stock rule reads, but the game answers them (in game 2026-12-22): with these a rule is for one team.
# Optional, packs made with 2.11.0 don't have them. HomeTeamUniform is not answered; AudioStolenBase not tried.
TEAM = ("JerseyLabelFont", "JerseyLabelOutlineStyle", "FrontNumberLoc", "HomePark", "AudioStrikeout", "AudioCrossingHome")
# A player's own options, next to the team's: with these a rule is for one player. Stock rules read all but JerseyNumber.
PLAYER = ("Gender", "HeadShape", "HairStyle", "FacialHairStyle", "EyebrowShape", "Body", "ThrowingHand", "BattingHand",
          "JerseyNumber")
ASSET = "assets/characters/baseball/Characters.mac"
ARCHIVE = "FrontEndShared"
STREAM = ".mt.stream"
AND, NOT, LEAF = 3, 5, 6
COND, FILE, ASSET_ID = 6, 15, 16          # fixup sources of a Texture2D rule: condition, file, asset id
INLINE = 14                               # ... and of the option of a one-node condition, kept in the rule itself
COND_COUNT = 2                            # byte of the rule object with its condition's node count (u32); then 8 bytes:
#                                           the node (code, size) when the count is 1, else a pointer the game fills in


def _list(d, name):
    hit = [i for i, l in enumerate(d.lists) if l.class_name == name]
    if len(hit) != 1:
        raise ValueError(f"Characters.mac: {len(hit)} lists of {name}")
    return hit[0]


def _strings(d, li, source):
    a = bytes(d.lists[li].arrays)
    out = {}
    for f in d.fixups["array"][li]:
        if f["source"] == source:
            out[f["object"]] = a[f["offset"]:f["offset"] + f["count"]].decode("ascii")
    return out


def options(d):
    """{(category, stored value): Option index}"""
    li = _list(d, "Option")
    cat, size = _strings(d, li, 0), I.object_size(d, li)
    return {(cat[k], struct.unpack_from("<I", d.lists[li].objects, size * k + 6)[0]): k
            for k in range(d.lists[li].count)}


class _Nodes:
    """The condition node list: read a condition, append a new one."""
    def __init__(self, d):
        self.d, self.li = d, _list(d, "ConditionExpressionNode")
        self.size = I.object_size(d, self.li)
        self.leaf = {f["object"]: f for f in d.fixups["pointer"][self.li]}
        self.template = next(iter(self.leaf.values()))

    def read(self, first, n):
        """[(code, size, Option index or None)]"""
        o = self.d.lists[self.li].objects
        return [struct.unpack_from("<II", o, self.size * k) + ((self.leaf[k]["target"] if k in self.leaf else None),)
                for k in range(first, first + n)]

    def add(self, nodes):
        l = self.d.lists[self.li]
        n = l.count
        del l.objects[n * self.size:]                             # the even-padding byte, if any
        for k, (code, size, opt) in enumerate(nodes, n):
            l.objects += struct.pack("<II", code, size) + bytes(self.size - 8)
            if opt is not None:
                f = dict(self.template, object=k, target=opt)
                self.d.fixups["pointer"][self.li].append(f)
                self.leaf[k] = f
        if l.count and len(l.objects) % 2 and self.d.fixups["array"][self.li]:
            l.objects += b"\0"
        l.header[1] = n + len(nodes)
        return n


def _all(parts):
    """AND of conditions (each a node list), nested in pairs: the game's AND/OR read exactly two children (all stock
    rules have two; a flat AND of four only checked the first two, in game 2026-12-21)."""
    out = []
    for p in parts:
        out = [(AND, 1 + len(out) + len(p), None)] + out + p if out and p else out or p
    return out


def _condition_fixup(d, rules, obj):
    """The fixup of a rule's condition (in the node list, or the option of an inline node), or None (always applies)."""
    return next((f for f in d.fixups["pointer"][rules] if f["object"] == obj and f["user"] is None
                 and (f["source"], f["member_flag"]) in ((COND, 1), (INLINE, 1))), None)


def _condition(d, nodes, rules, obj):
    f = _condition_fixup(d, rules, obj)
    if f is None:
        return []
    if f["source"] == COND:
        return nodes.read(f["target"], f["array_index"])
    at = I.object_size(d, rules) * obj + COND_COUNT + 4
    return [struct.unpack_from("<II", d.lists[rules].objects, at) + (f["target"],)]


def _set_condition(d, nodes, rules, obj, cond):
    """cond has two nodes or more (a team's condition always does), so it goes in the node list."""
    fl = d.fixups["pointer"][rules]
    old = _condition_fixup(d, rules, obj)
    if old is not None:
        fl[:] = [f for f in fl if f is not old]
    struct.pack_into("<I8x", d.lists[rules].objects, I.object_size(d, rules) * obj + COND_COUNT, len(cond))
    like = next(f for f in fl if f["source"] == COND and f["user"] is None)
    g = dict(like, object=obj, target=nodes.add(cond), array_index=len(cond))
    fl.insert(I._place(fl, "pointer", g, obj), g)


def _set_text(d, li, obj, source, text):
    """Point a counted string of a rule (no NUL) at a new text at the end of the list's strings."""
    f = W.find_array_fixup(d, li, obj, source)
    f["offset"], f["count"] = I.append_aligned(d, li, text.encode("ascii")), len(text)


def _team(d, uniform):
    if not set(UNIFORM) <= set(uniform) <= set(UNIFORM + TEAM + PLAYER):
        raise ValueError(f"a uniform needs {', '.join(UNIFORM)}")
    opt = options(d)
    try:
        return _all([[(LEAF, 1, opt[c, int(uniform[c])])] for c in UNIFORM + TEAM + PLAYER if c in uniform])
    except KeyError as e:
        raise ValueError(f"the game has no uniform option {e.args[0]}") from None


def _without(d, team, but):
    """The condition `team` for everybody but the uniforms in `but` (players of the team with a look of their own)."""
    for own in but:
        own = _team(d, own)
        team = _all([team, [(NOT, 1 + len(own), None)] + own])
    return team


def undershirt(d):
    """The conditions "wears no undershirt" and "wears one"."""
    none = [(LEAF, 1, options(d)["Undershirt", 0])]
    return none, [(NOT, 2, None)] + none


def head(d, uniform):
    """The head a one-player uniform names (Head_Male_26), or None when it is for the whole team."""
    if "HeadShape" not in uniform or "Gender" not in uniform:
        return None
    name, opt = _strings(d, _list(d, "Option"), 5), options(d)
    sex, shape = (name[opt[c, uniform[c]]] for c in ("Gender", "HeadShape"))
    return f"Head_{sex}_{shape.removeprefix('Shape')}"


def body(d, uniform):
    """The body a one-player uniform names (Player_Male_Average), or None when it is for the whole team."""
    if "Body" not in uniform:
        return None
    name = _strings(d, _list(d, "Option"), 5)[options(d)["Body", uniform["Body"]]]           # MaleAverage
    return "Player_" + name.replace("Male", "Male_").replace("Female", "Female_")


def _params(d, li):
    """{object: name of the material setting it changes}"""
    out = {}
    for f in d.fixups["pointer"][li]:
        if f["user"] is not None:
            _, size, at = d.user[f["user"]]
            out[f["object"]] = d.user_data[at:at + size].rstrip(b"\0").decode("ascii")
    return out


def _add_rule(d, nodes, kind, param, mesh, cond, value=None, file=None):
    li = _list(d, kind + "CharacterMaterialArgument")
    like = next((k for k, p in _params(d, li).items() if p == param), None)
    if like is None:
        raise ValueError(f"no rule sets {param}")
    n = G.insert_object(d, li, like)
    _set_text(d, li, n, 0, mesh)
    if file:
        _set_text(d, li, n, FILE, file)
        _set_text(d, li, n, ASSET_ID, file[:-len(STREAM)])
    else:
        size = I.object_size(d, li)
        struct.pack_into("<i" if kind == "Int32" else "<f", d.lists[li].objects, size * (n + 1) - 4, value)
    _set_condition(d, nodes, li, n, cond)


def sleeve_layer(d, pictures, uniform, layer=8):
    """Put a see-through picture over one team's jerseys. pictures: {body name ('MaleAverage'): new file}, laid out like
    that body's jersey pictures."""
    team, nodes = _team(d, uniform), _Nodes(d)
    li = _list(d, "Option")
    cat, name = _strings(d, li, 0), _strings(d, li, 5)
    body = {name[k]: k for k in cat if cat[k] == "Body"}
    p = f"Layer{layer}_"
    for b, file in pictures.items():
        _add_rule(d, nodes, "Texture2D", p + "AlbedoMap", "JerseyMesh", _all([[(LEAF, 1, body[b])], team]), file=file)
    for param, v in ((p + "UVSet", 1), (p + "BlendMode", 0), (f"_switchUseLayer{layer}", 1), (p + "LayerOptions", 257)):
        _add_rule(d, nodes, "Int32", param, "JerseyMesh", team, value=v)
    _add_rule(d, nodes, "Float", p + "UOffset", "JerseyMesh", team, value=0.0)


def team_picture(d, stock, new, uniform, but=()):
    """Rules added (one per rule that uses `stock`). stock/new: 'assets/...png.mt.stream'; but: as in picture_layer."""
    team = _without(d, _team(d, uniform), but)
    rules = _list(d, "Texture2DCharacterMaterialArgument")
    files = _strings(d, rules, FILE)
    hits = [k for k, f in files.items() if f == stock]
    if not hits:
        raise ValueError(f"no player rule uses {stock}")
    if new in files.values():
        raise ValueError(f"{new} is already used by a rule")
    nodes = _Nodes(d)
    for k in hits:
        have = _condition(d, nodes, rules, k)
        n = G.insert_object(d, rules, k)
        _set_text(d, rules, n, FILE, new)
        _set_text(d, rules, n, ASSET_ID, new[:-len(STREAM)])
        _set_condition(d, nodes, rules, n, _all([have, team]))
        _set_condition(d, nodes, rules, k, _all([have, [(NOT, 1 + len(team), None)] + team]))
    return len(hits)


PART_COND = 21                            # fixup source of a part mesh rule's condition (node count 4 bytes before it)
LEVEL_NAMES = (7, 12)                     # ... of a part mesh rule: its detail levels' names (two runs in the text list)


def picture_layer(d, mesh, picture, uniform, layer=6, but=()):
    """Put a see-through full-colour picture over a part (like sleeve_layer, any part whose layer is free). but: uniforms
    inside this one (a player of the team) that have a picture of their own."""
    team, nodes = _without(d, _team(d, uniform), but), _Nodes(d)
    p = f"Layer{layer}_"
    _add_rule(d, nodes, "Texture2D", p + "AlbedoMap", mesh, team, file=picture)
    for param, v in ((p + "UVSet", 1), (p + "BlendMode", 0), (f"_switchUseLayer{layer}", 1), (p + "LayerOptions", 257)):
        _add_rule(d, nodes, "Int32", param, mesh, team, value=v)
    _add_rule(d, nodes, "Float", p + "UOffset", mesh, team, value=0.0)


def _append_copies(d, li, templates, fix):
    """Copies of objects at the end of a list, their fixups placed in one pass (clustergraph.insert_object walks the
    whole table per fixup: 16 s for one part mesh). fix(table, fixup, k) edits the copy of a fixup of templates[k].
    Returns the first new index."""
    l, size = d.lists[li], I.object_size(d, li)
    n, even = l.count, I._even_objects(d, li)
    del l.objects[n * size:]
    for t in templates:
        l.objects += l.objects[size * t:size * (t + 1)]
    if even and len(l.objects) % 2:
        l.objects += b"\0"
    l.header[1] = n + len(templates)
    slot = {}
    for k, t in enumerate(templates):
        slot.setdefault(t, []).append(k)
    for table in I.TABLES:
        fl, last, new = d.fixups[table][li], {}, {}
        for i, f in enumerate(fl):
            key = I._key(table, f)
            last[key] = i
            for k in slot.get(f["object"], ()):
                g = dict(f, object=n + k)
                fix(table, g, k)
                new.setdefault(key, []).append(g)
        after = {last[key]: sorted(gs, key=lambda g: (g["object"], g.get("array_index", 0))) for key, gs in new.items()}
        fl[:] = [x for i, f in enumerate(fl) for x in [f] + after.get(i, [])]
    return n


def add_rules(d, rows):
    """Many material rules in one go. rows: [(kind, param, mesh, condition, value)]; kind Int32/Float: a number; Texture2D:
    the file; ColorID/ColorRgba: the name of one of the player's colours (SkinColor)."""
    nodes, by = _Nodes(d), {}
    for r in rows:
        by.setdefault(r[0], []).append(r)
    for kind, rs in by.items():
        li, second = _list(d, kind + "CharacterMaterialArgument"), {"Texture2D": FILE}.get(kind, 15)
        params, like = _params(d, li), {}
        plain = {f["object"] for f in d.fixups["pointer"][li] if f["source"] == COND and f["member_flag"] == 1 and f["user"] is None}
        for k, p in params.items():
            if k in plain:
                like.setdefault(p, k)
        some, users = next(iter(like.values())), {}
        for p in dict.fromkeys(r[1] for r in rs if r[1] not in like):   # settings no stock rule touches; in row order: a set's differs per run
            old = next(f["user"] for f in d.fixups["pointer"][li] if f["object"] == some and f["user"] is not None)
            users[p] = I.add_user_fixup(d, d.user[old][0], p.encode() + b"\0")
        numbers = kind in ("Int32", "Float")

        def fix(table, g, i):
            _, p, mesh, cond, value = rs[i]
            if table == "array":
                text = mesh if g["source"] == 0 else value[:-len(STREAM)] if g["source"] == ASSET_ID and kind == "Texture2D" else \
                    value if g["source"] == second and not numbers else None
                if text is not None:
                    g["offset"], g["count"] = I.append_aligned(d, li, text.encode("ascii")), len(text)
            elif g["user"] is not None:
                g["user"] = users.get(p, g["user"])
            elif g["source"] == COND:
                g["target"], g["array_index"] = nodes.add(cond), len(cond)
        n, size = _append_copies(d, li, [like.get(r[1], some) for r in rs], fix), I.object_size(d, li)
        for i, r in enumerate(rs):
            struct.pack_into("<I", d.lists[li].objects, size * (n + i) + COND_COUNT, len(r[3]))
            if numbers:
                struct.pack_into("<i" if kind == "Int32" else "<f", d.lists[li].objects, size * (n + i + 1) - 4, r[4])


def _unbaked(c, cat):
    """A condition without its "OR IsMapBakedown=True": while the game bakes a player's picture that shows every shape at
    once, so a picture rule with it holds for all of them and the first one wins (blue knees, in game 2026-12-27)."""
    if len(c) == 1:
        return [] if c[0][2] is not None and cat[c[0][2]] == "IsMapBakedown" else c
    a = c[1:1 + c[1][1]]
    kids = [_unbaked(k, cat) for k in (a, c[1 + len(a):]) if k]
    left = [k for k in kids if k]
    return [(c[0][0], 1 + sum(map(len, left)), None)] + sum(left, []) if len(left) == len(kids) else sum(left, [])


def shape_conditions(d, files, only=None):
    """{shape file: when the game shows it}, for the rules of its pictures. only: just these options of the condition ("Body")."""
    li, nodes, cat = _list(d, "CharacterPartMesh"), _Nodes(d), _strings(d, _list(d, "Option"), 0)
    name = {k: f for k, f in _strings(d, li, 2).items() if f in files}
    out = {}
    for f in d.fixups["pointer"][li]:
        if f["object"] in name and f["source"] == PART_COND and f["list"] == nodes.li:
            c = nodes.read(f["target"], f["array_index"])
            if only is not None:                         # the first of each: a player left out of his team's look comes later
                c = _all([[next(n for n in c if n[2] is not None and cat[n[2]] == o)] for o in only])
            out[name[f["object"]]] = c if only is not None else _unbaked(c, cat)
    return out


def team_shapes(d, pairs, uniform, but=(), only=None, rest=""):
    """Give one team's uniform its own shape files (but: as in picture_layer). pairs: [(stock, new)], 'assets/....DAE.mt.stream' of the same length
    (the detail levels' names start with the file's name, here and inside the new file).
    only: the new ones ask nothing but these options of the stock rule ("Body"); rest: the player part whose other stock
    shapes the team doesn't wear any more ("Socks")."""
    team, li, ps, nodes = _without(d, _team(d, uniform), but), _list(d, "CharacterPartMesh"), _list(d, "PString"), _Nodes(d)
    files, byfile, jobs = _strings(d, li, 2), {}, []
    for k, f in files.items():
        byfile.setdefault(f, []).append(k)
    for stock, new in pairs:
        if len(stock) != len(new):
            raise ValueError("the new shape's name must be as long as the stock one")
        if stock not in byfile or new in byfile:
            raise ValueError(f"no player rule uses {stock}" if stock not in byfile else f"{new} is already used by a rule")
        jobs += [(k, stock, new) for k in byfile[stock]]
    rows = {k: {} for k, _, _ in jobs}
    for f in d.fixups["pointer"][li]:
        if f["object"] in rows and ((f["source"] in LEVEL_NAMES and f["list"] == ps) or
                                    (f["source"] == PART_COND and f["list"] == nodes.li)):
            rows[f["object"]][f["source"]] = f
    # the detail levels' names
    want = [(t, stock, new) for k, stock, new in jobs for s in LEVEL_NAMES
            for t in range(rows[k][s]["target"], rows[k][s]["target"] + rows[k][s]["array_index"])]

    def name(table, g, k):
        _, stock, new = want[k]
        a, b = stock[:-len(STREAM)].encode(), new[:-len(STREAM)].encode()
        text = W.string_at(d, ps, g["offset"])
        text = text.encode() if isinstance(text, str) else bytes(text)
        if not text.startswith(a):
            raise ValueError("a detail level's name doesn't start with its file")
        g["offset"] = I.append_aligned(d, ps, b + text[len(a):] + b"\0")
    at = _append_copies(d, ps, [t for t, _, _ in want], name)
    first = {}
    for k, _, _ in jobs:
        for s in LEVEL_NAMES:
            first[k, s], at = at, at + rows[k][s]["array_index"]
    # the rules
    copies = []

    def part(table, g, i):
        k, _, new = jobs[i]
        if table == "array":
            text = new.encode() if g["source"] == 2 else _strings_of(d, li, g)
            g["offset"], g["count"] = I.append_aligned(d, li, text), len(text)
        elif table == "pointer" and g["source"] in LEVEL_NAMES and g["list"] == ps:
            g["target"] = first[k, g["source"]]
        elif table == "pointer" and g["source"] == PART_COND and g["list"] == nodes.li:
            copies.append((i, g))
    n = _append_copies(d, li, [k for k, _, _ in jobs], part)
    size = I.object_size(d, li)
    for i, g in copies:
        k = jobs[i][0]
        f = rows[k][PART_COND]
        have = nodes.read(f["target"], f["array_index"])
        mine = have if only is None else shape_conditions(d, [files[k]], only)[files[k]]
        for obj, fx, cond in ((n + i, g, _all([mine, team])), (k, f, _all([have, [(NOT, 1 + len(team), None)] + team]))):
            fx["target"], fx["array_index"] = nodes.add(cond), len(cond)
            struct.pack_into("<I", d.lists[li].objects, size * obj + PART_COND - 4, len(cond))
    done = set(rows)
    others = [k for k, mesh in _strings(d, li, 0).items() if rest and mesh == rest and k < n and k not in done]
    if others:
        fx = {f["object"]: f for f in d.fixups["pointer"][li] if f["source"] == PART_COND and f["list"] == nodes.li}
        for k in others:
            f = fx[k]
            cond = _all([nodes.read(f["target"], f["array_index"]), [(NOT, 1 + len(team), None)] + team])
            f["target"], f["array_index"] = nodes.add(cond), len(cond)
            struct.pack_into("<I", d.lists[li].objects, size * k + PART_COND - 4, len(cond))
    return len(jobs)


def hide_hair(d, heads, uniform, but=()):
    """No hair under the catcher's mask of one team's uniform: the game keeps each player's cap hair on there, and it comes
    through a mask that fits closer than its own. heads: names (Head_Male_02). Returns the number of rules changed."""
    team, li, nodes = _without(d, _team(d, uniform), but), _list(d, "CharacterPartMesh"), _Nodes(d)
    files, cat = _strings(d, li, 2), _strings(d, _list(d, "Option"), 0)
    rows = {f["object"]: f for f in d.fixups["pointer"][li] if f["source"] == PART_COND and f["list"] == nodes.li}
    mask = next(k for k, f in files.items() if f.endswith("_CatchersMask.DAE" + STREAM))
    worn = {cat[o]: [(LEAF, 1, o)] for _, _, o in nodes.read(rows[mask]["target"], rows[mask]["array_index"])
            if o is not None and cat[o] in ("HeadGear", "FieldingPosition")}
    if len(worn) != 2:
        raise ValueError("the catcher's mask rule is not the known one")
    off = _all([*worn.values(), team])
    hair = re.compile(rf"/({'|'.join(heads)})_Hair_\d+\.DAE")
    hit, size = [k for k, f in files.items() if hair.search(f)], I.object_size(d, li)
    for k in hit:
        f = rows[k]
        cond = _all([nodes.read(f["target"], f["array_index"]), [(NOT, 1 + len(off), None)] + off])
        f["target"], f["array_index"] = nodes.add(cond), len(cond)
        struct.pack_into("<I", d.lists[li].objects, size * k + PART_COND - 4, len(cond))
    return len(hit)


def _strings_of(d, li, f):
    return bytes(d.lists[li].arrays[f["offset"]:f["offset"] + f["count"]])
