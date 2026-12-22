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
import struct

from . import clustergraph as G
from . import clusterinsert as I
from . import clusterwrite as W

UNIFORM = ("JerseyStyle", "PantPattern", "SockPattern", "Stirrups")
# Team options no stock rule reads, but the game answers them (in game 2026-12-22): with these a rule is for one team.
# Optional, packs made with 2.11.0 don't have them. HomeTeamUniform is not answered; AudioStolenBase not tried.
TEAM = ("JerseyLabelFont", "JerseyLabelOutlineStyle", "FrontNumberLoc", "HomePark", "AudioStrikeout", "AudioCrossingHome")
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
    if not set(UNIFORM) <= set(uniform) <= set(UNIFORM + TEAM):
        raise ValueError(f"a uniform needs {', '.join(UNIFORM)}")
    opt = options(d)
    try:
        return _all([[(LEAF, 1, opt[c, int(uniform[c])])] for c in UNIFORM + TEAM if c in uniform])
    except KeyError as e:
        raise ValueError(f"the game has no uniform option {e.args[0]}") from None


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


def team_picture(d, stock, new, uniform):
    """Rules added (one per rule that uses `stock`). stock/new: 'assets/...png.mt.stream'."""
    team = _team(d, uniform)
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
