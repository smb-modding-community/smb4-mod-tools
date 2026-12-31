"""One whole player for the Texture Tool's 3D view, dressed by the game's own rules (UI-free).

The game turns a player's options into shapes, pictures and colours with the rules of Characters.mac
(knowledge-base/formats/characters_mac.md). This reads those rules, the shapes and the pictures from the player's own install at run
time (the game's own files, also while a pack is applied: else a look taken out of that pack would stay on the player), and
teams and players from the league saves. READ ONLY, nothing of the game ships.

    look = Wardrobe(assets, cache_dir)                          # ~4 s the first time, then cached
    who  = person(league, team, player, "Home")                 # {"options": {key: value}, "colours": {key: (type, value)}, ...}
    st   = look.state(who, "batting")                           # {"Body": 4, "PlayerState": 0, ...}
    out  = look.dress(st, who["colours"], who["slot"], changes(st, ...))    # [{"id", "name", "pos", "nrm", "uv", "tri", "image", "normal"}]

A part's picture is made of layers, bottom first: colour x picture, put on through a mask (LayerOptions: 1 picture,
2 roughness, 128 normals, 512 mask, 256 the picture's own see-through). Mix 0 = on top, 1 = overlay (grey 0.5 changes nothing),
2 = multiply. Colours are linear light. Frame as gear3d's: metres, Y up, the player looks at +z.
"""
import hashlib
import io
import json
import os
import sqlite3
import struct
import zlib

from . import clothes as C, gear, gear3d, gearshape, guardshape, partmesh, patches as P, sleeves, teams, texturetool as T, unbutton  # gear3d adds the user site-packages (numpy)
from .charrules import ARCHIVE, ASSET, STREAM

import numpy as np  # noqa: E402

FORMAT = 1                                       # bump when the cache's contents change
SITUATIONS = {"batting": "At bat", "fielding": "In the field", "catching": "Catching"}
SLOTS = {"Home": "", "Away": "_Away", **{f"Alternate {k}": f"_Alt_{k}" for k in range(1, 7)}}   # uniform -> end of its colours' names
WORN = ("JerseyStyle", "PantPattern", "SockPattern", "Stirrups", "JerseyLabelFont", "JerseyLabelOutlineStyle", "FrontNumberLoc", "JerseyCut")
SKIP = ("Umpire",)
MISSING = "Team logos, the name and the numbers are drawn by the game itself, so this view leaves them out."
RUNTIME = 2048                                   # LayerOptions: a picture the game draws while it runs (team logo, name, number)
CLOTHED = {"Pants": ("pants", "waistband"), "Socks": ("pants",), "HeadMesh": ("neck",), "JerseyMesh": C.TOPS}   # part -> the clothes that change it
PATCHED = {"JerseyMesh": "jersey", "Hat": "cap", "HelmetLeft": "helmet", "HelmetRight": "helmet", "Pants": "pants", "HeadMesh": "collar"}      # part -> its patches
ARCHIVES = (ARCHIVE, "StaticAssetsCharacterShared", "StaticAssetsStadiumShared")
BIG = ("HeadMesh", "JerseyMesh")                 # parts that get a 1024 picture, the others 512
SRGB = np.where(np.arange(256) <= 10, np.arange(256) / 255 / 12.92, ((np.arange(256) / 255 + 0.055) / 1.055) ** 2.4).astype(np.float32)


# ---------- who: options and colours from the saves (read only) ----------
def _db(league, saves=None):
    import smb4paths
    path = os.path.join(saves or smb4paths.find_saves() or "", os.path.basename(league or ""))
    c = sqlite3.connect(":memory:")
    with open(path, "rb") as f:
        c.deserialize(zlib.decompress(f.read()))
    return c


def person(league, team, player=None, uniform="Home", saves=None):
    """Everything a player of a team ("league-....sav", team id, player id) looks like in one uniform; the first player when
    None. None when the save can't be read or has no such player."""
    try:
        c = _db(league, saves)
    except (OSError, zlib.error, sqlite3.Error):
        return None
    try:
        if not player:
            who = teams.players(league, team, saves)
            player = who[0]["id"] if who else ""
        one = lambda q, *a: c.execute(q, a).fetchall()
        pid, tid = bytes.fromhex(player), bytes.fromhex(team)
        opts = dict(one("select o.optionKey, o.optionValue from t_baseball_player_options o join t_baseball_player_local_ids l on "
                        "l.localID = o.baseballPlayerLocalID join t_baseball_players p on p.GUID = l.GUID where p.GUID = ? and p.teamGUID = ?", pid, tid))
        if not opts:
            return None
        cols = {k: (t, v) for k, t, v in one("select colorKey, colorType, colorValue from t_baseball_player_colors o join "
                                             "t_baseball_player_local_ids l on l.localID = o.baseballPlayerLocalID where l.GUID = ?", pid)}
        rows = one("select optionKey, colorKey, optionType, optionValueInt from t_team_attributes a join t_team_local_ids l on "
                   "l.localID = a.teamLocalID where l.GUID = ?", tid)
        cols.update({k: (t, v) for _, k, t, v in rows if k is not None})
        opts = {**{k: v for k, _, _, v in rows if k is not None}, **opts}
    except (sqlite3.Error, ValueError):
        return None
    finally:
        c.close()
    keys = teams.SLOTS[uniform]
    worn = {n: int(opts.get(k) or 0) for n, k in zip(WORN, keys)}
    if opts.get(keys[7]) is None:                    # most saves have no jersey cut: the style says it
        worn["JerseyCut"] = int(worn["JerseyStyle"] in teams.SLEEVELESS)
    return {"id": player, "name": f"{opts.get(teams.FIRST) or ''} {opts.get(teams.LAST) or ''}".strip() or "No name",
            "options": opts, "worn": worn, "colours": cols, "slot": SLOTS[uniform]}


def sample(sex=0):
    """A made-up player for when nobody is picked: plain looks, navy and gold."""
    navy, gold, white = (3, 0xFF030A1C), (3, 0xFFC96803), (3, 0xFFE8E8E8)
    opts = {0: sex, 4: 1, 5: 1, 12: 1, 14: 1, 15: 3, 22: 4 if not sex else 0, 25: 1, 26: 1, 27: 0, 32: 0, 39: 2, 40: 1, 54: 2, 105: 0}
    cols = {0: navy, 1: gold, 2: white, 3: white, 4: navy}
    cols.update({k: (1, 0) for k in (10, 14, 32, 35, 42, 52, 53, 29, 23, 24, 58)})
    cols.update({k: (1, 1) for k in (12, 16, 20, 36, 43, 50, 51, 25, 26, 30, 31, 61)})
    cols.update({k: (1, 2) for k in (34, 37, 44, 45, 28, 59, 60, 62)})
    return {"id": None, "name": "Sample player", "options": opts, "worn": dict.fromkeys(WORN, 0), "colours": cols, "slot": ""}


# ---------- the game's rules ----------
def _parse(mac):
    """What dress() needs of Characters.mac, as plain lists."""
    from . import charmac
    m = charmac.CharMac(mac)
    u = lambda o: struct.unpack_from("<I", mac, o)[0]
    user = m.c.data_end
    table = user + u(0x34)

    def param(i):
        _, size, at = struct.unpack_from("<3I", mac, table + 12 * i)
        return mac[user + at:user + at + size].rstrip(b"\0").decode("ascii")
    parts, args = [], []
    for l in m.c.lists:
        kind = l.class_name.removesuffix("CharacterMaterialArgument")
        if l.class_name != "CharacterPartMesh" and (kind == l.class_name or kind not in ("Int32", "Float", "Texture2D", "ColorRgba")):
            continue
        s, cond, one = m.strings(l.index), m.condition_of(l.index), m.inline_option(l.index)
        name = {f["object"]: param(f["user"]) for f in m.P[l.index] if f["user"] is not None} if kind != l.class_name else {}
        size = l.object_bytes // l.count
        for k in range(l.count):
            mesh = s.get((k, 0), b"").decode("ascii")
            if mesh.startswith(SKIP):
                continue
            # a condition: first node of the list, or -1 - option for the one-node kind, None = always
            c = cond[k][0] if k in cond else -1 - one[k] if k in one else None
            if not name:
                parts.append([mesh, s[k, 2].decode("ascii"), c])
            elif kind in ("Texture2D", "ColorRgba"):
                args.append([mesh, name[k], s[k, 15].decode("ascii"), c])
            else:
                v = struct.unpack_from("<i" if kind == "Int32" else "<f", mac, l.objects + size * (k + 1) - 4)[0]
                args.append([mesh, name[k], v, c])
    L = m.c.list_of("ColorOption")
    s, start = m.strings(L.index), {f["object"]: f["target"] for f in m.P[L.index] if f["source"] == 4}
    rgba = next(l for l in m.c.lists if l.class_name == "ColorRgba")
    colours = {}
    for k in range(L.count):
        o = L.objects + 39 * k
        n = u(o) if k in start else 0
        colours[s[k, 26].decode("ascii")] = [u(o + 27), [struct.unpack_from("<3f", mac, rgba.objects + 16 * (start[k] + i)) for i in range(n)]]
    return {"options": [[o["category"], o["category_id"], o["option_id"], o["option"]] for o in m.options],
            "nodes": [[c, m.leaf.get(i, -1)] for i, (c, _) in enumerate(m.nodes)], "sizes": [n for _, n in m.nodes],
            "parts": parts, "args": args, "colours": colours}


def _key(assets):
    h = hashlib.sha1(f"player{FORMAT}".encode())
    for a in ARCHIVES:
        for f in gear3d.parkexport.mtarchive.chunk_files(a, assets, T._orig(assets, a + ".mt.index")):
            st = os.stat(f)
            h.update(f"{os.path.basename(f)}|{st.st_size}|{st.st_mtime_ns}".encode())
    return h.hexdigest()[:16]


class Wardrobe:
    """The rules, and the few shapes and pictures that sit in archives; the rest is read from loose files when needed."""

    def __init__(self, assets, cache=None, installed=False):
        """installed: read what is in the game now, mods included, instead of the game's own files (not with a cache, whose key is the game's own)."""
        assert not (cache and installed)
        self._where = (lambda a, rel: os.path.join(a, *rel.split("/"))) if installed else T._orig
        self.assets, self._meshes, self._pics, self._done = assets, {}, {}, {}
        self.key = _key(assets)
        path = cache and os.path.join(cache, f"player-{self.key}.npz")
        if path and os.path.isfile(path):
            try:
                with np.load(path) as z:
                    self.rules = json.loads(bytes(z["rules"]))
                    self._packed = {n: bytes(z[f"f{i}"]) for i, n in enumerate(json.loads(bytes(z["names"])))}
            except (OSError, ValueError, KeyError, zlib.error):
                path = self._read(path)              # damaged cache: read again
        else:
            self._read(path)
        o = self.rules["options"]
        self.category = {i: c for c, i, _, _ in o}
        self.value = {(c, n): v for c, _, v, n in o}

    def _read(self, path):
        arch = gear3d.parkexport.mtarchive
        inflate = lambda a: arch.inflate_archive(a, self.assets, self._where(self.assets, a + ".mt.index"))
        blob = inflate(ARCHIVE)
        self.rules = _parse(next(blob[o:o + n] for o, n, nm in arch.clusters(blob) if nm == ASSET))
        del blob
        want = {f for f in {p[1] for p in self.rules["parts"]} | {a[2] for a in self.rules["args"] if isinstance(a[2], str) and "/" in a[2]}
                if not os.path.isfile(os.path.join(self.assets, f[len("assets/"):]))}
        names = {f.removesuffix(STREAM).lower(): f for f in want}
        self._packed = {}
        for a in ARCHIVES[1:]:
            blob = inflate(a)
            self._packed.update({names[nm.lower()]: blob[o:o + n] for o, n, nm in arch.clusters(blob) if nm.lower() in names})
            del blob
        if path:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            for f in os.listdir(os.path.dirname(path)):
                if f.startswith("player-"):
                    os.remove(os.path.join(os.path.dirname(path), f))
            raw = lambda b: np.frombuffer(b, np.uint8)
            np.savez_compressed(path + ".tmp.npz", rules=raw(json.dumps(self.rules).encode()), names=raw(json.dumps(list(self._packed)).encode()),
                                **{f"f{i}": raw(b) for i, b in enumerate(self._packed.values())})
            os.replace(path + ".tmp.npz", path)

    # ---------- the rules for one player ----------
    def state(self, who, situation="batting"):
        """{category: value} the rules are asked about."""
        st = dict.fromkeys(self.category.values(), 0)
        for k, v in who["options"].items():
            if k in self.category and isinstance(v, int):
                st[self.category[k]] = v
        st.update(who["worn"])
        pos = int(who["options"].get(teams.POSITION) or 0)
        field = 2 if situation == "catching" else pos if pos not in (0, 2) else 3       # a catcher in the field: first base
        gear = {"batting": "Helmet", "fielding": "Hat", "catching": "DefensiveHeadGear"}[situation]
        # a switch hitter is shown batting right-handed
        st.update(PlayerState=self.value["PlayerState", "Offense_Batting" if situation == "batting" else "Defense"],
                  FieldingPosition=0 if situation == "batting" else field, HeadGear=self.value["HeadGear", gear],
                  CurrentBattingHand=0 if st["BattingHand"] == 0 else 1, IsMapBakedown=self.value["IsMapBakedown", "False"])
        return st

    def _holds(self, st):
        yes = [st.get(c) == v for c, _, v, _ in self.rules["options"]]
        nodes, sizes = self.rules["nodes"], self.rules["sizes"]

        def go(i):
            code, opt = nodes[i]
            if code == 6:
                return yes[opt]
            if code == 7:                            # "is not": the bare arm and the gloved one split on it
                return not yes[opt]
            if code == 5:
                return not go(i + 1)
            a, b = i + 1, i + 1 + sizes[i + 1]
            return go(a) and go(b) if code == 3 else go(a) or go(b)
        return lambda c: c is None or (yes[-1 - c] if c < 0 else go(c))

    def outfit(self, st, more=None):
        """{part: {"mesh": file, setting: value}} the rules give this player; more: {part: file} worn besides. shortcut: the broken-bat pieces, which the rules
        always list and the game shows on its own, are left out."""
        ok, out = self._holds(st), {}
        for name, file, c in self.rules["parts"]:
            if ok(c) and "BrokenBat" not in file:
                out[name] = {"mesh": file}
        out.update({name: {"mesh": file} for name, file in (more or {}).items()})
        for name, param, v, c in self.rules["args"]:
            if name in out and ok(c):
                out[name][param] = v
        return out

    # ---------- colours ----------
    def colour(self, name, colours, slot=""):
        """A colour of the rules ('JerseyColor1') for this player in this uniform, linear RGB."""
        table = self.rules["colours"]
        key, picks = table.get(name + slot) or table[name]
        kind, v = colours.get(key) or ((2, 0) if picks else (1, 0))
        for _ in range(4):                           # 1 = one of the team's colours, which has a value of its own
            if kind != 1:
                break
            kind, v = colours.get(v, (3, 0xFF808080))
        if kind == 2 and picks:
            return np.float32(picks[min(max(v, 0), len(picks) - 1)])
        return np.float32([v >> 16 & 255, v >> 8 & 255, v & 255]) / 255

    # ---------- the finished parts ----------
    def dress(self, st, colours, slot="", pack=None, have=()):
        """The player's parts, ready for the page: [{"id", "name", "pos", "nrm" (or None), "uv", "tri", "image", "normal"}].
        pack: what changes() found; have: ids the page has already, whose parts come as {"id", "name"} only."""
        pack = pack or {"pictures": {}, "styles": {}, "extra": {}, "clothes": {}, "patches": []}
        out, body, socks = [], C.BODIES[st["Body"]], None
        if "pants" in pack["clothes"]:       # short pants show the knee sock on everybody
            socks = {"Socks": f"assets/{C.BODY}Player_{body}_Socks_KneeCut{C.EXT}"}
        for name, args in sorted(self.outfit(st, socks).items()):
            stem = os.path.basename(args["mesh"]).split(".")[0]
            piece = next((p for p, g in gearshape.PIECES.items() if name in g["meshes"]), None)
            style = pack["styles"].get(piece, "game")
            if name == "Bat" and st["PlayerState"] != self.value["PlayerState", "Offense_Batting"]:
                continue
            files = {k: v for k, v in args.items() if isinstance(v, str) and "/" in v}
            tints = {v: self.colour(v, colours, slot).tolist() for v in args.values() if v in self.rules["colours"]}
            extra = pack["extra"].get(piece, []) if piece else []
            clothes = {p: pack["clothes"][p] for p in CLOTHED.get(name, ()) if p in pack["clothes"]}
            patches = [(t, o) for t, o in pack["patches"] if P.part(o) == PATCHED.get(name) and (name != "HeadMesh" or clothes)]
            leg = {k: "#%02X%02X%02X" % tuple(_srgb(self.colour(c, colours, slot))) for k, c in (("skin", "SkinColor"), ("under", "SockBody"))} if "pants" in clothes else None
            if "jersey" in clothes:          # what shows in the opening
                shirt = "neck" in pack["clothes"] or st["Undershirt"] != 0
                leg = {"shirt": shirt, "chest": C.colours(pack["clothes"]["neck"])["cloth"] if "neck" in pack["clothes"] else
                       "#%02X%02X%02X" % tuple(_srgb(self.colour("UndershirtColor" if shirt else "SkinColor", colours, slot)))}
            if name == "JerseyMesh" and clothes.get("necklace", {}).get("style", "").endswith(C.UNDER_IT):      # it lies on this neck
                leg = {**(leg or {}), "head": os.path.basename(self.outfit(st)["HeadMesh"]["mesh"]).split(".")[0]}
            tag = json.dumps([args, tints, style, [t for t, _ in extra], [t for t, _ in patches], leg,
                              [[p, r["style"], r["colours"]] for p, r in clothes.items()],
                              [pack["pictures"][v.lower()][0] for v in files.values() if v.lower() in pack["pictures"]]], sort_keys=True)
            part = {"id": hashlib.sha1(tag.encode()).hexdigest()[:16], "name": name}
            out.append(part)
            if part["id"] in have:
                continue
            if part["id"] not in self._done:
                size = 1024 if name in BIG else 512
                see = lambda f: pack["pictures"][f.lower()][1](self.picture(f)) if f.lower() in pack["pictures"] else self.picture(f)
                own, tops, chest = self._clothed(args["mesh"], body, clothes, leg, [o for _, o in patches]) if clothes else (None, [], None)
                if patches and name != "HeadMesh":
                    tops = [P.bake([o for _, o in patches], _patch_shape(args["mesh"]), self.assets)] + tops
                rgb, bumps = paint(args, lambda c: np.float32(tints[c]), see, size, [im for _, im in extra] + tops)
                if chest and bumps is not None:      # no creases of the jersey on what shows in the opening
                    u0, u1, v0, v1 = (round(x * size) for x in chest)
                    bumps[v0:v1, u0:u1] = .5, .5, 1
                m = self._shape(name, stem, own or self.mesh(args["mesh"]), piece, style)
                if style != "game" and piece != "batting_helmet":
                    bumps = None                     # the pictures' relief belongs to the game's own shape
                if len(self._done) > 200:
                    self._done.clear()
                self._done[part["id"]] = {**m, "rough": gearshape.ROUGH[style] if piece == "batting_helmet" else None, "image": _url(_srgb(rgb)), "normal": None if bumps is None else _url(_relief(bumps))}
            part.update(self._done[part["id"]])
        return out

    def _clothed(self, path, body, clothes, leg, patches=()):
        """(shape as mesh() gives it, pictures on top of the part's own, the area of an open jersey's chest) of a part with a pack's clothes on it. body: "Male_Average"; clothes: {piece: record};
        leg: the player's own colours of bare "skin" and of compression wear, "under", without a picked one; for an open
        jersey the colour of the "chest" and whether that is a "shirt"; the "head" for a necklace under the jersey;
        patches: a collar's logos."""
        part = partmesh.Part(gear3d._part(path[len("assets/"):-len(".mt.stream")], self.assets))
        part.levels, tops, chest = part.levels[:1], [], None          # the view shows the most detailed one only
        style = {p: r["style"] for p, r in clothes.items()}
        if "_Pants_" in path:
            box = C.lid(part.levels[0])
            area = C._areas(box)
            if "pants" in style:
                C.shorten(part, body, style["pants"], self.assets, box)
                leg = {**leg, **clothes["pants"]["colours"]}
                tops += [C._fill_box(1024, area[k], _plain(leg[k]), 4) for k, has in (("skin", "short"), ("under", "short_tights")) if style["pants"] == has]
            if "waistband" in style:
                C.waistband(part, box)
                tops.append(C._fill_box(1024, area["band"], C.band_picture(C.colours(clothes["waistband"])), 4))
        elif "pants" in style:
            C.sock(part, body, style["pants"], self.assets)
        elif "neck" in style:
            on = C.logos(patches)
            C.collar(part, style["neck"], on)
            tops.append(C._fill_box(1024, C.NECK_BOX, C.collar_picture(C.colours(clothes["neck"]), logos_=on), 3))
        elif style:
            box = C._free(part.levels[0])
            C.top(part, os.path.basename(path).split(".")[0], style, box, (leg or {}).get("head"), self.assets)
            if "jersey" in style:
                area = unbutton.areas(box)
                box, chest = area["necklace"], area["chest"]
                tops += [C._fill_box(1024, area["chest"], _plain(leg["chest"]), 2), C._fill_box(1024, area["chest"], unbutton.shades(leg["shirt"]), 2),
                         C._fill_box(1024, area["hole"], _plain(C.HOLE), 2)]
            if "necklace" in style:
                tops.append(C._fill_box(1024, box, C.necklace_picture(style["necklace"], C.colours(clothes["necklace"])), 2))
        l = part.levels[0]
        return {"pos": l.P, "nrm": l.N, "tri": l.T, "uv": [l.UV]}, tops, chest

    def _shape(self, name, stem, m, piece, style):
        pos, nrm, uv, tri = m["pos"], m["nrm"], m["uv"][0], m["tri"]
        if style != "game" and piece == "catcher_mask":
            pos, nrm, uv, tri = gearshape.hockey(gearshape.fit_to(pos, stem.removesuffix("_CatchersMask")))[:4]
        elif style != "game" and piece in guardshape.FILES:
            body, side = stem.removeprefix("Player_").split(f"_{guardshape.FILES[piece]}_")
            pos, nrm, uv, tri = guardshape.build(piece, style, body, side, self.assets)[0][:4]
        elif name == "Bat":                      # lies along x at the origin: stood up beside the player
            pos = np.c_[pos[:, 2] - 0.85, pos[:, 0] - pos[:, 0].min(), pos[:, 1]]
        if nrm is not None:                          # the page wants every triangle's front on the side its normals point to
            a, b, c = pos[tri[:, 0]], pos[tri[:, 1]], pos[tri[:, 2]]
            if (np.einsum("ij,ij->i", np.cross(b - a, c - a), nrm[tri[:, 0]]) > 0).mean() < 0.5:
                tri = tri[:, ::-1]
        return {"pos": np.float32(pos), "nrm": None if nrm is None else np.float32(nrm), "tri": np.uint32(tri),
                "uv": np.float32(np.c_[uv[:, 0], 1 - uv[:, 1]])}

    # ---------- files ----------
    def _file(self, path):
        if path in self._packed:
            return self._packed[path]
        with open(self._where(self.assets, path[len("assets/"):]), "rb") as f:
            return zlib.decompressobj(-15).decompress(f.read())

    def picture(self, path):
        """A picture of the game as it is stored (PIL)."""
        if path not in self._pics:
            import phyretex
            self._pics[path] = phyretex.to_image(phyretex.parse(self._file(path)))
        return self._pics[path]

    def mesh(self, path):
        """{"pos", "nrm", "tri", "uv": [UV set 1, 2, 3]} of a part's most detailed level."""
        if path not in self._meshes:
            b = self._file(path)
            self._meshes[path] = _static(b) if "/Props/" in path and b.find(b"CPUDataBlock") < 0 else _skinned(b)
        return self._meshes[path]


def _patch_shape(path):
    """The shape patches.bake() takes for a part: caps and helmets of all heads share a picture, guards don't change it."""
    stem = os.path.basename(path).split(".")[0]
    for part in ("_Hat", "_Helmet_"):
        if part in stem:
            return P.HEAD + stem[stem.index(part):]
    return stem.split("_WithGuard")[0]


def _plain(colour):
    from PIL import Image
    return Image.new("RGB", (8, 8), colour)


def _yup(a):
    return np.c_[a[:, 0], a[:, 2], -a[:, 1]].astype(np.float32)


def _skinned(b):
    from .cluster import lists, namespace
    _, cls, _, s = namespace(b)
    names, L = [s(c[2]) for c in cls], lists(b)[0]
    get = lambda w: next(x for x in L if names[x["cid"] - 1] == w)
    db, cpu, sg, ib, vs = (get(w) for w in ("PDataBlock", "CPUDataBlock", "PMeshSegment", "CPUDataMeshDatablock", "PVertexStream"))
    best, k = None, 0
    for i in range(sg["count"]):
        o = sg["objects"] + 49 * i
        n, icount, ioff = b[o + 17], struct.unpack_from("<I", b, o + 30)[0], struct.unpack_from("<I", b, o + 41)[0]
        got = []
        for j in range(k, k + n):
            d = db["objects"] + 27 * j
            v = vs["objects"] + 7 * j
            got.append((b[v + 5], b[v + 6], struct.unpack_from("<I", b, d + 4)[0], struct.unpack_from("<I", b, d + 19)[0] + cpu["arrays"]))
        k += n
        if best is None or got[0][2] > best[0][0][2]:
            best = got, icount, ib["arrays"] + ioff
    got, icount, ioff = best
    read = lambda t: (np.frombuffer(b, "<f4", 3 * t[2], t[3]).reshape(-1, 3) if t[0] == 2 else
                      np.frombuffer(b, "<f2", 4 * t[2], t[3]).reshape(-1, 4).astype(np.float32))
    first = lambda kind, tag: next((read(t) for t in got if t[0] == kind and t[1] == tag), None)      # tags: 0 normal, 1 / 3 / 4 UV sets
    return {"pos": _yup(first(2, 0)), "nrm": _yup(first(7, 0)), "tri": np.frombuffer(b, "<u2", icount, ioff).reshape(-1, 3).astype(np.uint32),
            "uv": [None if u is None else np.c_[u[:, 0], u[:, 1]] for u in (first(7, 1), first(7, 3), first(7, 4))]}


def _static(b):
    from . import gearuv
    p, uv, t = gearuv.static_mesh(b)
    return {"pos": _yup(np.float32(p)), "nrm": None, "tri": np.uint32(t), "uv": [np.float32(uv), None, None]}


# ---------- a part's picture ----------
def _fit(im, size):
    from PIL import Image
    return im if im.size == (size, size) else im.resize((size, size), Image.LANCZOS)


def paint(args, tint, picture, size, extra=()):
    """(albedo, normals or None) of a part, both HxWx3 float32 as the game stores them (upside down): the layers put on each
    other. tint(colour name) -> linear RGB; extra: full-colour RGBA pictures on top of them all (a pack's)."""
    grey = lambda f: np.asarray(_fit(picture(f), size).convert("L"), np.float32)[..., None] / 255
    out, bumps = np.ones((size, size, 3), np.float32), None
    layers = [n for n in range(12) if n == 0 or args.get(f"_switchUseLayer{n}")]
    for n in layers:
        a = lambda k: args.get(f"Layer{n}_{k}")
        opt = a("LayerOptions") or 0
        if opt & RUNTIME:
            continue
        rgb, cover = np.ones(3, np.float32), 1.0
        if a("Albedo"):
            rgb = tint(a("Albedo"))
        if opt & 1 and a("AlbedoMap"):
            pic = np.asarray(_fit(picture(a("AlbedoMap")).convert("RGBA"), size))
            rgb = rgb * SRGB[pic[..., :3]]
            if opt & 256:
                cover = pic[..., 3:].astype(np.float32) / 255
        if opt & 512 and a("LayerMaskMap"):
            cover = cover * grey(a("LayerMaskMap"))
        if opt & (1 | 4 | 512) or n == 0 or a("Albedo"):
            mix = a("BlendMode") if n else 0
            if mix == 2:
                rgb = out * rgb
            elif mix == 1:
                rgb = np.where(out < 0.5, 2 * out * rgb, 1 - 2 * (1 - out) * (1 - rgb))
            out = out + (rgb - out) * cover
        if opt & 128 and a("NormalMap"):
            nm = np.asarray(_fit(picture(a("NormalMap")).convert("RGB"), size), np.float32) / 255
            bumps = nm if bumps is None else bumps + (nm - bumps) * cover
    if args.get("_switchUseAmbientOcclusionMap") and args.get("AmbientOcclusionMap"):
        out = out * (0.25 + 0.75 * grey(args["AmbientOcclusionMap"]))
    for pic in extra:
        pic = np.asarray(_fit(pic.convert("RGBA"), size), np.uint8)
        out = out + (SRGB[pic[..., :3]] - out) * (pic[..., 3:].astype(np.float32) / 255)
    return out, bumps


def _relief(a):
    """The two stored numbers of a normal picture with the third worked out, as bytes."""
    n = a * 2 - 1
    n[..., 2] = np.sqrt((1 - n[..., 0] ** 2 - n[..., 1] ** 2).clip(0.01, 1))
    return ((n + 1) * 127.5 + 0.5).clip(0, 255).astype(np.uint8)


# ---------- a pack's changes on this player ----------
def _fits(target, st):
    """0 = for somebody else, 1 = nobody picked yet (shown anyway), 2 = this team's uniform, 3 = this very player."""
    if not target or not target["uniforms"]:
        return 1
    who = target.get("player")
    if who and any(st.get(c) != v for c, v in who["values"].items()):
        return 0
    return (3 if who else 2) if any(all(st.get(c) == v for c, v in u["values"].items()) for u in target["uniforms"]) else 0


def changes(st, paints=(), looks=(), logos=(), patches=(), read=None):
    """What an equipment pack changes on a player in this state, for dress(). paints: [(gear key, target or None, upright
    zone pictures or, for the ball, None, upright L picture of what was painted)], a version for one team wins over everyone's;
    looks: gearlook and clothes records, a player's wins over the team's; logos, patches: sleeve logo and patch records, a
    player's replace the team's at the same place."""
    from PIL import Image, ImageFilter
    pictures, styles, extra, clothes = {}, {}, {}, {}
    tag = lambda im: hashlib.sha1(im.tobytes()).hexdigest()[:12]
    ranked = lambda rows, target: sorted((r for r in rows if _fits(target(r), st)), key=lambda r: _fits(target(r), st))
    for key, _, zones, painted in ranked([p for p in paints if p[2] and (p[1] or "@" not in p[0])], lambda p: p[1]):
        item = gear.ITEMS[key]
        for z, zdef in zip(zones, item["zones"]):
            im = T.to_stored(z)
            for f in zdef["masks"]:
                pictures["assets/" + f.lower()] = tag(im), lambda _, im=im: im
        flat = T.to_stored(painted).filter(ImageFilter.MaxFilter(5))
        for f in item["base_flatten"]:
            if "_NRM" in f:
                pictures["assets/" + f.lower()] = tag(flat), lambda own, flat=flat: Image.composite(
                    Image.new("RGB", own.size, tuple(gear.FLAT["_NRM"])), own.convert("RGB"), flat.resize(own.size))
    for r in ranked(looks, lambda r: r["target"]):
        if r["piece"] in C.PIECES:
            clothes[r["piece"]] = r
            continue
        styles[r["piece"]] = r["style"]
        extra.pop(r["piece"], None)
        if r["colours"]:
            im = gearshape.colour_picture(gearshape.PIECES[r["piece"]], r["colours"], read, 512)
            extra[r["piece"]] = [(tag(im), im)]
    worn = [(_fits(r["target"], st), o) for r in logos for o in [dict(at, op="sleeve_logo", side=s, png=r["picture"]) for s, at in sleeves.placed(r)]]
    worn += [(_fits(r["target"], st), dict({k: r[k] for k in P.KEYS}, op="patch", png=r["picture"])) for r in patches]
    own = {P.place(o) for fit, o in worn if fit == 3}
    worn = [o for fit, o in worn if fit in (1, 2) and P.place(o) not in own] + [o for fit, o in worn if fit == 3]
    return {"pictures": pictures, "styles": styles, "extra": extra, "clothes": {p: r for p, r in clothes.items() if r["style"] != "game" and (p != "jersey" or C.buttons(st))},
            "patches": [(json.dumps([tag(o["png"]), {k: v for k, v in o.items() if k != "png"}], sort_keys=True), o) for o in worn]}


def _srgb(a):
    a = a.clip(0, 1)
    return (np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055) * 255 + 0.5).astype(np.uint8)


def _url(a, quality=90):
    """Upright picture for the page, as a data address."""
    import base64
    from PIL import Image
    f = io.BytesIO()
    Image.fromarray(a[::-1]).save(f, "JPEG", quality=quality, subsampling=0)
    return "data:image/jpeg;base64," + base64.b64encode(f.getvalue()).decode()
