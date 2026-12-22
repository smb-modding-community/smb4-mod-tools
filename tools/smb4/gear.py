"""gear: the equipment side of the Texture Tool (UI-free). Facts: knowledge-base/formats/gear_textures.md.

Gear is coloured in the game by zone masks: grey pictures where brightness = how much of a colour shows. A player
paints one colour picture instead: red = zone 1, green = zone 2, blue = zone 3, black = no colour. Pixels left as
the guide (the picture the tool wrote out) keep the game's own masks, so a player paints only what should change.
`zones_from_paint` turns that picture into the zone masks; `save_pack` (texturetool) writes them as loose ops.
Style-numbered gear (gloves, cleats, bat paint...) replaces that style for everyone who picks it; single pieces
(catcher's gear, guards) change for every player. The ball has no zones: what you paint is what you get.
"""
import os

from . import texturetool as T

B = "characters/baseball/Bodies/maps/"
P = "characters/baseball/Props/maps/"
S = ".png.mt.stream"
EVERYONE = "Every player wears this"
MIRROR = "Text and numbers read backwards on the left side - use shapes and stripes."
COLOURS = {"team": "Shows in team colours.",
           "player": "Shows in each player's chosen colours.",
           "bat": "Shows in each player's chosen bat colours."}
SAMPLE = [(31, 45, 90), (230, 170, 30), (255, 255, 255)]    # navy, gold, white: the preview's sample colours
PAINT = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]             # paint colour of zone 1, 2, 3
FLAT = {"_NRM": [128, 128, 255], "_RGH": [128, 128, 128]}  # flat normal map / mid-grey roughness
BALL_ASSET = "assets/characters/baseball/Props/maps/ball/Ball_ALB.png"


def _item(key, label, scope, zones, size, colours, flatten=(), mirror=False):
    it = {"key": key, "label": label, "scope": scope, "size": size, "colours": colours,
          "zones": [{"label": lab, "masks": list(masks)} for lab, masks in zones],
          "base_flatten": list(flatten), "guides": 1, "fixed": False, "mirror_note": MIRROR if mirror else ""}
    if scope == "everyone":
        it["note"] = EVERYONE
    return it


def _catalogue():
    g = []
    for key, label, stem, n, size in (("chest_protector", "Chest protector", "CatchersGear_ChestProtector", 3, 512),
                                      ("shin_guards", "Shin guards", "CatchersGear_ShinGuard", 3, 256),
                                      ("elbow_guard", "Elbow guard", "ElbowGuard", 1, 256),
                                      ("ankle_guard", "Ankle guard", "AnkleGuard", 1, 256)):
        g.append(_item(key, label, "everyone",
                       [("Colour %d" % i, [B + "Player_%s_Col%d_MSK%s" % (stem, i, S)]) for i in range(1, n + 1)],
                       (size, size), "team" if key in ("chest_protector", "shin_guards") else "player", mirror=True))
    # batting gloves: male and female masks are pixel-identical (one guide, both files written); the style pattern
    # sits in NRM/RGH, flattened under the new paint (glove 06's roughness is an 8x8 flat map: nothing to flatten)
    for i in range(1, 7):
        st = "Arm_BattingGlove_%02d" % i
        zones = [(lab, [B + "Player_%s_%s%s_MSK%s" % (sex, st, suf, S) for sex in ("Male", "Female")])
                 for lab, suf in (("Main", ""), ("Fabric", "_Fabric"), ("Leather", "_Leather"))]
        flat = [B + "Player_%s_%s%s%s" % (sex, st, m, S) for sex in ("Male", "Female")
                for m in (("_NRM",) if i == 6 else ("_NRM", "_RGH"))]
        g.append(_item("batting_glove_%02d" % i, "Batting glove style %d" % i, "slot", zones, (1024, 1024), "player",
                       flat, mirror=True))
    for cut, name, n in (("HighCut", "High-cut", 3), ("LowCut", "Low-cut", 2), ("MidCut", "Mid-cut", 3)):
        for i in range(1, n + 1):
            st = "Player_Cleats_%s_%02d" % (cut, i)
            zones = [(lab, [B + "%s_%s_MSK%s" % (st, lab, S)]) for lab in ("Leather", "Laces", "Sole")]
            g.append(_item("cleats_%s_%02d" % (cut.lower(), i), "%s cleats style %d" % (name, i), "slot", zones,
                           (512, 512), "player", [B + st + "_NRM" + S, B + st + "_RGH" + S], mirror=True))
    for kind, label, stem, n, zone in (("bat_paint", "Bat paint", "Bat_PaintStyle", 6, "Paint"),
                                       ("bat_stripe", "Bat stripe", "Bat_Stripe", 2, "Stripe"),
                                       ("bat_grip", "Bat grip", "Bat_HandleTape", 2, "Grip")):
        for i in range(1, n + 1):
            g.append(_item("%s_%02d" % (kind, i), "%s style %d" % (label, i), "slot",
                           [(zone, [P + "%s_%02d_MSK%s" % (stem, i, S)])], (1024, 1024), "bat"))
    ball = _item("ball", "Ball", "everyone", [], (512, 512), "fixed")
    ball.update(fixed=True, ref={"op": "texture", "container": "StaticAssetsStadiumShared", "asset": BALL_ASSET,
                                 "width": 512, "height": 512, "fmt": "BC7", "label": "Ball", "group": "Equipment",
                                 "editable": True})
    g.append(ball)
    return g


GEAR = _catalogue()
ITEMS = {g["key"]: g for g in GEAR}


def ref(item, key=None, team=None):
    """The pack-item ref of a gear item: the ball's texture ref, else a gear marker save_pack recognises. key/team:
    a version of the piece for one team (a pack can hold several versions of a piece)."""
    if item["fixed"]:
        return dict(item["ref"])
    return {"op": "gear", "gear": item["key"], "container": "(gear)", "asset": key or item["key"],
            "label": item["label"] + (f" for the {team}" if team else ""),
            "width": item["size"][0], "height": item["size"][1], "editable": True}


def painted_mask(img, guide, tol=2):
    """L image (img's size): 255 where the work picture differs from the guide (the picture the tool wrote out) by
    more than `tol` in any channel, i.e. where the player painted (black and white included), else 0."""
    import numpy as np
    from PIL import Image
    a = np.asarray(img.convert("RGBA"), np.int16)
    g = guide.convert("RGBA")
    if g.size != img.size:
        g = g.resize(img.size, Image.NEAREST)
    m = (np.abs(a - np.asarray(g, np.int16)) > tol).any(axis=2)
    return Image.fromarray((m * 255).astype(np.uint8), "L")


def zones_from_paint(img, n, guide=None, game=None, tol=2):
    """Upright paint (any mode) -> n upright L zone images: zone k = max(0, c_k - max(the other two channels)), so
    black/white/grey give 0, half-red (128,0,0) gives 128 in zone 1, and the zones never add up past 255.
    Transparent paint counts as no colour. With `guide` (the picture the tool wrote out) and `game` (the game's own
    zone images, L), pixels still equal to the guide (within `tol`) keep the game's values in every zone."""
    import numpy as np
    from PIL import Image
    a = np.asarray(img.convert("RGBA"), np.int32)
    rgb, alpha = a[..., :3], a[..., 3]
    keep = None
    if guide is not None and game is not None:
        keep = np.asarray(painted_mask(img, guide, tol)) == 0
    out = []
    for k in range(n):
        others = np.max(np.delete(rgb, k, axis=2), axis=2)
        v = np.clip(rgb[..., k] - others, 0, 255) * alpha // 255
        if keep is not None:
            gz = game[k].convert("L")
            if gz.size != img.size:
                gz = gz.resize(img.size, Image.LANCZOS)
            v = np.where(keep, np.asarray(gz, np.int32), v)
        out.append(Image.fromarray(v.astype(np.uint8), "L"))
    return out


def _loose_image(path, assets):
    import phyretex
    with open(os.path.join(assets, path), "rb") as f:
        return phyretex.to_image(phyretex.parse(phyretex.inflate(f.read())))


def loose_size(path, assets=None):
    import phyretex
    with open(os.path.join(assets or T.smb4paths.ASSETS, path), "rb") as f:
        t = phyretex.parse(phyretex.inflate(f.read()))
    return t["width"], t["height"]


def game_zones(item, which=0, assets=None):
    """The game's own zone masks of an item, upright L (for the guide and the on-screen hint; never shipped)."""
    assets = assets or T.smb4paths.ASSETS
    return [T.to_upright(_loose_image(z["masks"][min(which, len(z["masks"]) - 1)], assets).convert("L"))
            for z in item["zones"]]


def guide(item, which=0, assets=None):
    """White picture (mask size, upright, mode L) with a faint grey 2-pixel outline of every part each of the item's
    masks covers (no zone colours). `which` picks the male (0) or female (1) file of two-guide items. The ball's
    guide is its own picture (RGBA)."""
    from PIL import Image, ImageChops, ImageFilter
    if item["fixed"]:
        return T.load_original(item["ref"], assets)                  # RGBA, upright
    edge = None
    for z in game_zones(item, which, assets):                # each zone's outline: on gear whose zones tile the
        u = z.point(lambda v: 255 if v > 25 else 0)         # whole map (chest protector) the union has no edge
        e = ImageChops.subtract(u, u.filter(ImageFilter.MinFilter(5)))          # 2 px inside the outline
        edge = e if edge is None else ImageChops.lighter(edge, e)
    return Image.composite(Image.new("L", edge.size, 190), Image.new("L", edge.size, 255), edge)


def hint(item, which=0, assets=None):
    """Upright RGBA picture of where the game puts each colour (zone k in its paint colour, faint). Screen only."""
    from PIL import Image
    zs = game_zones(item, which, assets)
    out = Image.new("RGBA", zs[0].size, (0, 0, 0, 0))
    for k, z in enumerate(zs):
        out.alpha_composite(Image.merge("RGBA", [Image.new("L", z.size, c) for c in PAINT[k]] + [z.point(lambda v: v // 2)]))
    return out


def preview(item, zones, base=None, colours=SAMPLE):
    """Upright RGBA preview of zone images (L, any size) tinted with sample colours (navy/gold/white) over a grey
    picture of the item (`base` = its guide, optional)."""
    from PIL import Image
    size = tuple(item["size"])
    if base is None:
        bg = Image.new("RGBA", size, (110, 110, 110, 255))
    else:
        b = base.convert("L").resize(size)
        bg = Image.merge("RGBA", [b.point(lambda v: 110 if v == 255 else 175)] * 3 + [Image.new("L", size, 255)])
    for k, z in enumerate(zones):
        z = z.convert("L").resize(size, Image.LANCZOS)
        bg.alpha_composite(Image.merge("RGBA", [Image.new("L", size, c) for c in colours[k]] + [z]))
    return bg


def paint_from_pack(item, zone_imgs, fill_mask=None, assets=None, tol=2):
    """The paint picture (upright RGBA, item size) of an item opened from a pack: the guide, with zone k's value in
    channel k (alpha 255) inside the painted footprint. zone_imgs: upright L images (any size) or None for a zone
    the pack doesn't ship (= the game's own). Footprint: where a zone differs from the game's mask by more than
    `tol`, plus the pack's flatten mask (`fill_mask`, upright L) shrunk back by the 2 px pack_ops added."""
    import numpy as np
    from PIL import Image, ImageFilter
    size = tuple(item["size"])
    fit = lambda im: np.asarray(im.convert("L").resize(size, Image.LANCZOS) if im.size != size else im.convert("L"),
                                np.int16)
    game = [fit(z) for z in game_zones(item, 0, assets)]
    zs = [fit(z) if z is not None else g for z, g in zip(zone_imgs, game)]
    foot = np.zeros(size[::-1], bool)
    for z, g in zip(zs, game):
        foot |= np.abs(z - g) > tol
    if fill_mask is not None:
        m = fill_mask.convert("L").resize(size, Image.NEAREST).point(lambda v: 255 if v > 0 else 0)
        foot |= np.asarray(m.filter(ImageFilter.MinFilter(5))) > 0
    out = np.asarray(guide(item, 0, assets).convert("RGBA")).copy()
    rgb = np.zeros(size[::-1] + (3,), np.uint8)
    for k, z in enumerate(zs[:3]):
        rgb[..., k] = np.clip(z, 0, 255)
    out[foot, :3] = rgb[foot]
    out[foot, 3] = 255
    return Image.fromarray(out, "RGBA")


def _stored(img, path):
    return T.to_stored(img, {"op": "loose", "container": "(loose)", "asset": path})


def team_ops(ops, target):
    """pack_ops' loose ops as team_picture ops for the uniforms of a target {"team", "uniforms": [{"name", "values"}]}."""
    seen, out = [], []
    for u in target["uniforms"]:
        if u["values"] in seen:                   # home and alternate can be the same uniform to the game
            continue
        seen.append(u["values"])
        out += [dict(o, op="team_picture", uniform=u["values"], team=target["team"], wears=u["name"]) for o in ops]
    return out


def pack_ops(item, zone_files, out_dir, key, assets=None, tol=2, painted=None):
    """Ops for one painted gear item: a loose op (png) per mask file with its zone image (scaled to the file's size,
    stored orientation) and, for items whose base maps carry the old pattern, a fill step that flattens the normal
    and roughness maps under the new paint (mask = the paint's footprint, 2 px wider; with `painted` (an L picture
    or its path, see painted_mask) only painted pixels count). Returns (ops, preview); ops is [] when every zone
    equals the game's own."""
    import numpy as np
    from PIL import Image, ImageChops, ImageFilter
    assets = assets or T.smb4paths.ASSETS
    if len(zone_files) != len(item["zones"]):
        raise ValueError("%s needs %d colour zones" % (item["label"], len(item["zones"])))
    zones = []
    for f in zone_files:
        with Image.open(f) as im:
            zones.append(im.convert("L"))
    ops, written, changed_zones, pending = [], {}, set(), []
    for k, (z, zdef) in enumerate(zip(zones, item["zones"])):
        for path in zdef["masks"]:
            size = loose_size(path, assets)
            if (k, size) not in written:
                img = _stored(z.resize(size, Image.LANCZOS) if z.size != size else z, path)
                written[(k, size)] = ("tex/%s_z%d_%dx%d.png" % (key, k + 1, size[0], size[1]), img)
            rel, img = written[(k, size)]
            orig = np.asarray(_loose_image(path, assets).convert("L"), np.int16)
            if np.abs(np.asarray(img, np.int16) - orig).max() <= tol:
                continue                      # same as the game's own mask: nothing to ship for this file
            changed_zones.add(k)
            pending.append((rel, img))
            ops.append({"op": "loose", "path": path, "png": rel})
    if not ops:
        return [], None
    os.makedirs(os.path.join(out_dir, "tex"), exist_ok=True)
    for rel, img in pending:
        img.save(os.path.join(out_dir, rel))
    u = None
    for k in sorted(changed_zones):
        u = zones[k] if u is None else ImageChops.lighter(u, zones[k].resize(u.size))
    if painted is not None:
        if isinstance(painted, str):
            with Image.open(painted) as im:
                painted = im.convert("L")
        u = ImageChops.darker(u, painted.convert("L").resize(u.size, Image.NEAREST))
    if u.getbbox():
        for path in item["base_flatten"]:
            size = loose_size(path, assets)
            fill = next(v for s, v in FLAT.items() if path.endswith(s + S))
            rel = "tex/%s_flat_%dx%d.png" % (key, size[0], size[1])
            if not os.path.isfile(os.path.join(out_dir, rel)):
                m = u.resize(size, Image.LANCZOS).point(lambda v: 255 if v > 0 else 0).filter(ImageFilter.MaxFilter(5))
                _stored(m, path).save(os.path.join(out_dir, rel))
            ops.append({"op": "loose", "path": path, "edit": [{"fill": fill, "mask": rel}]})
    return ops, preview(item, zones)
