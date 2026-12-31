"""texturetool: the UI-free library behind the Texture Tool (list a park's textures, friendly names, upright
originals). Importable without Tk. Later pieces (diff -> edit steps, box placement, pack saving) extend it.

Players never see file names: every texture gets a plain label and a group ("Outfield wall" / "Walls").
Park and logo textures are stored upside down (knowledge-base/formats/stadium_textures.md), so `load_original` flips them
and `to_stored` flips an edited image back.
"""
import json
import os
import re
import sys
import threading

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import smb4paths  # noqa: E402

PARKS = [f"Stadium{i:02d}" for i in range(24)]
# Not a park: the shared in-game GUI pictures (StadiumShared): the score bug's count dots and every jumbotron screen.
# Proven in game 2026-12-16 (lab-hud-debug); the bar + score boxes picture (MatchSummaryBG) 2026-12-17 (S2).
SCOREBOARD = "StadiumShared"
PIECE_SETS = PARKS + [SCOREBOARD]
SCOREBOARD_NAME = "Score bug & jumbotron"
# (regex on the file name, label, group); first match wins; anything else is hidden unless 'Show every piece'
HUD_RULES = [
    (r"^GUI_ScoreCountDot01\.png$", "Count dots (balls, strikes, outs)", "Score bug"),
    (r"^GUI_HUD_MatchSummaryBG\.png$", "Background (bar and score boxes)", "Score bug"),
    (r"^GUI_PressureBG01\.png$", "Pressure meter background", "Score bug"),
    # S5 2026-12-17: the in-game player cards ("Up to bat" card, jumbotron batter vs pitcher); menus use FrontEnd copies
    (r"^GUI_PlayerCardCharacterBG\.png$", "Card background", "Player cards"),
    (r"^GUI_PlayerCardCharacterBG_Legend\.png$", "Card background (legend players)", "Player cards"),
    (r"^GUI_GradeTab\.png$", "Number tab", "Player cards"),
    (r"^GUI_Stamp_Star02\.png$", "Rating star (shape; the game colours it)", "Player cards"),
    (r"^GUI_PlayerCardHighlighed\.png$", "Card highlight outline", "Player cards"),
    (r"^GUI_JumboTron_BG01\.png$", "Jumbotron background (batter vs pitcher)", "Jumbotron"),
    (r"^(GUI_)?Jumbo[Tt]ron_", None, "Jumbotron shows"),
]

# Score bug tint colours (not pictures): GUI_HUD mesh tints the game keeps (S4 2026-12-17, in game: arrow and pressure
# meter follow the tint; the count dots and pressure boxes are coloured by the game's code). smb4/guicolour.py.
HUD_LAYOUT = "assets/gui/baseball/scenes/Layouts/export/GUI_HUD/GUI_HUD.DAE"
COLOURS = [("GUI_HUD_MatchSummary1/Arrow*", "Inning arrow colour"),
           ("GUI_HUD_MatchSummary1/*GUI_Pressure2/BG", "Pressure meter colour")]
SWATCH = 64


def is_colour(ref):
    return ref.get("op") == "gui_colour"


def colour_ref(node, label):
    return dict(op="gui_colour", container=SCOREBOARD, asset=HUD_LAYOUT + "#" + node, layout=HUD_LAYOUT, node=node,
                width=SWATCH, height=SWATCH, fmt="colour", label=label, group="Score bug", editable=True)


def swatch(rgb):
    """0xRRGGBB -> the square picture a colour piece shows (and edits: paint it, or pick a colour)."""
    from PIL import Image
    return Image.new("RGBA", (SWATCH, SWATCH), (rgb >> 16 & 255, rgb >> 8 & 255, rgb & 255, 255))


def swatch_colour(img):
    """The colour a (maybe painted) swatch stands for: its centre pixel, 0xRRGGBB."""
    r, g, b = img.convert("RGB").getpixel((img.width // 2, img.height // 2))
    return r << 16 | g << 8 | b


# (regex on the file name, label, group); first match wins
RULES = [
    (r"WallShort", "Foul-side wall", "Walls"),
    (r"BackstopWall", "Backstop wall", "Walls"),
    (r"FieldWall", "Outfield wall", "Walls"),
    (r"Adboard|Billboard|Sign", "Ad boards", "Ads & signs"),
    (r"Seat", "Seats", "Stands"),
    (r"GrassBlend_MSK", "Mowing pattern", "Field"),
    (r"Grass", "Grass", "Field"),
    (r"Dirt|Clay", "Dirt", "Field"),
    (r"Warning|Track", "Warning track", "Field"),
    (r"Scoreboard|Jumbo", "Scoreboard", "Ads & signs"),
    (r"Building", "Buildings", "Outside"),
]
_ALBEDO = re.compile(r"_ALBA?\.png$", re.I)
# The field's grass mask (knowledge-base/stadium/rebuild_feasibility.md): A = where grass grows, B = the mowing pattern
# (lighter = lighter stripe), R = noise, G = wear. The tool shows and edits only B, as grey (A kept as transparency).
_MOW = re.compile(r"GrassBlend_MSK\d*\.png$", re.I)


def is_mow(ref):
    return bool(_MOW.search(ref.get("asset", "")))


_MOW_GROUND = (150, 110, 70, 70)    # dirt/track (no grass) shown faintly brown so painters can see where they are


def mow_view(raw):
    """Upright raw mask -> the grey mowing picture the tool shows: B as grey where grass grows (alpha = A), and a
    faint brown where no grass grows (A = 0) so the dirt and track show through."""
    import numpy as np
    from PIL import Image
    r = np.asarray(raw.convert("RGBA"), np.uint8)
    v = np.dstack([r[..., 2], r[..., 2], r[..., 2], r[..., 3]])
    v[r[..., 3] == 0] = _MOW_GROUND
    return Image.fromarray(v, "RGBA")


def mow_merge(raw, edited):
    """Upright raw mask + edited grey picture -> raw mask with B = the edit's brightness where grass grows (A > 0)
    and the edit is not fully transparent (editors may blank the colour of transparent pixels); B under no grass,
    and R, G, A, stay the game's."""
    import numpy as np
    from PIL import Image
    out = np.asarray(raw.convert("RGBA"), np.uint8).copy()
    e = edited.convert("RGBA")
    lum = np.asarray(e.convert("RGB").convert("L"), np.uint8)
    seen = (np.asarray(e.getchannel("A")) > 0) & (out[..., 3] > 0)
    out[..., 2] = np.where(seen, lum, out[..., 2])
    return Image.fromarray(out, "RGBA")


def park_names(assets=None):
    """{ 'Stadium05': 'Motor Yard', ... } from the English localization; the id itself where a key is missing."""
    from smb4 import clusterwrite as W, localization as L
    assets = assets or smb4paths.ASSETS
    s = {}
    try:
        with open(os.path.join(assets, "localization", "localization.en-US.mt"), "rb") as f:
            s, _ = L.strings(W.decode(L.inflate(f.read())))
    except (OSError, ValueError):
        pass
    return {**{p: (s.get(f"StadiumNames/{p}") or p) for p in PARKS}, SCOREBOARD: SCOREBOARD_NAME}


def _clean(fn):
    base = re.sub(r"(_ALBA?)?\.png$", "", fn, flags=re.I)
    parts = [p for p in base.split("_") if p]
    if len(parts) > 1:
        parts = parts[1:]                                    # drop the city prefix
    words = re.sub(r"(?<=[a-z])(?=[A-Z0-9])|(?<=[0-9])(?=[A-Za-z])", " ", " ".join(parts))
    return words.strip() or base


def friendly_name(asset, rules=None):
    """-> (label, group) for a texture asset path (rules table above, on the file name)."""
    fn = asset.replace("\\", "/").split("/")[-1]
    if rules is not None:
        for rx, label, group in rules:
            if re.search(rx, fn):
                return label or _clean(re.sub(r"^(GUI_)?Jumbo[Tt]ron_", "X_", fn)), group
        return _clean("X_" + fn), "Other"
    for rx, label, group in RULES:
        if re.search(rx, fn, re.I):
            return label, group
    return _clean(fn), "Other"


def _dims(detail):
    m = re.match(r"(\S+) (\d+)x(\d+)", detail or "")
    return (m.group(1), int(m.group(2)), int(m.group(3))) if m else ("", 0, 0)


def _cache_dir(cache_dir=None):
    if cache_dir:
        return cache_dir
    from smb4 import modmgr
    # "-2": lists cached before DXT5 became writable (2026-12-16) marked the grass masks not editable
    return os.path.join(modmgr.state_home(say=None), "texturetool",
                        (smb4paths.build_id(smb4paths.MANIFEST) or "unknown") + "-2")


def _rows(park, assets, cache_dir):
    path = os.path.join(_cache_dir(cache_dir), f"{park}.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        pass
    import smb4assets
    rows = [r for r in smb4assets.scan(assets, only=f"^{park}$", say=lambda *a: None) if r["kind"] == "texture"]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f)
    return rows


def park_textures(park, assets=None, cache_dir=None, advanced=False):
    """TexRef dicts for one park: {op, container, asset, width, height, fmt, label, group, editable}. Default shows
    the colour (albedo) textures only; `advanced` shows every texture, the not-yet-editable ones with editable False."""
    assets = assets or smb4paths.ASSETS
    refs, seen, used = [], {}, set()
    hud = park == SCOREBOARD
    for r in sorted(_rows(park, assets, cache_dir), key=lambda r: r["asset"].lower()):
        if hud:
            if "/gui/" not in r["asset"].lower() or (not advanced and friendly_name(r["asset"], HUD_RULES)[1] == "Other"):
                continue
        elif not advanced and not _MOW.search(r["asset"]) and (not _ALBEDO.search(r["asset"]) or "/tools/" in r["asset"].replace("\\", "/").lower()
                             or r["asset"].replace("\\", "/").split("/")[-1].startswith("PT_")):
            continue
        fmt, w, h = _dims(r["detail"])
        label, group = friendly_name(r["asset"], HUD_RULES if hud else None)
        base, n = label, seen.get(label, 1)
        while label in used:                                 # " 2", " 3" ... for repeats, never a clash
            n += 1
            label = f"{base} {n}"
        seen[base] = n
        used.add(label)
        refs.append(dict(op=r["op"], container=r["container"], asset=r["asset"], width=w, height=h, fmt=fmt,
                         label=label, group=group, editable=bool(r["op"])))
    if hud:
        refs = [colour_ref(n, l) for n, l in COLOURS] + refs
    return refs


def stored_flipped(ref):
    """True when the game stores this texture upside down. Parks, logos and the score bug/jumbotron GUI pictures:
    proven in game. Gear (catcher's gear,
    guards, cleats, batting gloves, bat, ball): offline from the 3D models' UVs (knowledge-base/formats/gear_textures.md,
    smb4/gearuv.py): the exported image hangs upside down on every item (chest/shin/ankle/cleat front: 94-99% of
    the area; bat: knob at the top of the image = barrel down; glove: fingers toward the bottom)."""
    return True


def stored_mirrored(ref):
    """True when a design drawn upright must also be mirrored left-right before storing. Never: the character's
    Right pieces, the bat and the ball show the (vertically flipped) image unmirrored; the Left pieces share the
    texture on mirrored geometry and so always show it mirrored (the game's own limit, nothing to correct)."""
    return False


def to_stored(img, ref=None):
    from PIL import Image
    if ref is None or stored_flipped(ref):
        img = img.transpose(Image.FLIP_TOP_BOTTOM)
    if ref is not None and stored_mirrored(ref):
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    return img


def to_upright(img, ref=None):
    return to_stored(img, ref)                               # flips and mirrors undo themselves


# One park archive is a single DEFLATE stream (about 1 GB inflated, ~2 s): keep the listed pieces' clusters of the
# archive last read in memory (about 250 MB for a park's colour pictures), so opening pieces and saving is instant.
_LOCK = threading.Lock()
_CACHE = {"key": None, "data": {}}
_WANT = {}                                                   # container -> asset names worth keeping


def _orig(assets, rel):
    """The game's own copy of a file: smb4mm's backup while a mod it applied is in the game folder (else a pack on
    in the game would be taken as the original, and reopening or saving a pack would merge it in)."""
    from smb4.modmgr import Manager, state_home
    home = state_home(say=lambda s: None)
    if not os.path.isfile(os.path.join(home, "state.json")):
        return os.path.join(assets, *rel.split("/"))
    return Manager(home=home, assets=assets, check_running=False, on_log=None, saves=False).original_path(rel)


def _archive_key(cont, assets):
    import mtarchive
    idx = _orig(assets, cont + ".mt.index")
    files = [idx] + mtarchive.chunk_files(cont, assets, idx)
    sig = []
    for f in files:
        try:
            st = os.stat(f)
            sig.append((os.path.basename(f), st.st_size, st.st_mtime_ns))
        except OSError:
            sig.append((os.path.basename(f), None, None))
    return (cont, os.path.abspath(assets), idx, tuple(sig))


def remember(refs):
    """Tell the cache which pieces of their archives to keep (the park list the window shows)."""
    by = {}
    for r in refs:
        if r["container"] != "(loose)":
            by.setdefault(r["container"], set()).add(r.get("layout", r["asset"]))
    with _LOCK:
        _WANT.update(by)


def _cluster(cont, asset, assets):
    """The raw cluster bytes of one texture in an archive, from the cache when the archive is unchanged."""
    import mtarchive
    key = _archive_key(cont, assets)
    with _LOCK:
        if _CACHE["key"] == key and asset in _CACHE["data"]:
            return _CACHE["data"][asset]
        keep = set(_WANT.get(cont, ())) | {asset}
        if _CACHE["key"] == key:
            keep |= set(_CACHE["data"])
        blob = mtarchive.inflate_archive(cont, assets, key[2])
        data = {nm: blob[o:o + n] for o, n, nm in mtarchive.clusters(blob) if nm in keep}
        del blob
        _CACHE.update(key=key, data=data)
        if asset not in data:
            raise ValueError(f"{asset} not found in {cont}")
        return data[asset]


def preload(refs, assets=None):
    """Read the pieces' archives once (in the background) so the first click on a piece is instant."""
    assets = assets or smb4paths.ASSETS
    remember(refs)
    for r in refs:
        if r["container"] != "(loose)":
            _cluster(r["container"], r.get("layout", r["asset"]), assets)
            break


def _decode(ref, assets):
    import phyretex
    if ref["container"] == "(loose)":
        with open(_orig(assets, ref["asset"].replace("\\", "/")), "rb") as f:
            return phyretex.to_image(phyretex.parse(phyretex.inflate(f.read())))
    return phyretex.to_image(phyretex.parse(_cluster(ref["container"], ref["asset"], assets)))


def decode_aside(cont, names, assets=None):
    """{file name: upright RGBA} of the GUI pictures named (file names) in archive `cont`, read on their own: the
    one-archive cache of the listed pieces is left alone (the score bug preview needs a few Root pictures)."""
    import mtarchive
    import phyretex
    assets = assets or smb4paths.ASSETS
    blob = mtarchive.inflate_archive(cont, assets, _orig(assets, cont + ".mt.index"))
    out = {}
    for o, n, nm in mtarchive.clusters(blob):
        f = nm.replace("\\", "/").split("/")[-1]
        if f in names and f not in out:
            try:
                out[f] = to_upright(phyretex.to_image(phyretex.parse(bytes(blob[o:o + n]))).convert("RGBA"))
            except Exception:  # noqa: BLE001  (a picture we can't decode is left out of the preview)
                pass
    return out


def load_original(ref, assets=None):
    """The game's original of this texture as an upright RGBA image."""
    assets = assets or smb4paths.ASSETS
    if is_colour(ref):
        from smb4 import guicolour
        rows = [m for m in guicolour.meshes(_cluster(ref["container"], ref["layout"], assets)) if guicolour.matches(m, ref["node"])]
        if not rows:
            raise ValueError(f"{ref['node']} not found in {ref['layout']}")
        return swatch(int(guicolour.srgb_hex(rows[0]["colour"])[1:], 16))
    img = to_upright(_decode(ref, assets).convert("RGBA"), ref)
    return mow_view(img) if is_mow(ref) else img


def thumbnails(refs, size=48, assets=None, cache_dir=None):
    """Yield (ref, upright RGBA thumbnail at most size x size, or None when it can't be decoded). Thumbnails are
    kept on disk per game build, so a park seen before lists at once; the archive is read at most once."""
    import hashlib
    from PIL import Image
    assets = assets or smb4paths.ASSETS
    remember(refs)
    tdir = os.path.join(_cache_dir(cache_dir), "thumbs")
    for r in refs:
        h = hashlib.sha1(f"{r['container']}|{r['asset']}|{size}{'|mow2' if is_mow(r) else ''}".encode()).hexdigest()[:20]
        path = os.path.join(tdir, h + ".png")
        img = None
        try:
            with Image.open(path) as im:
                img = im.convert("RGBA")
        except (OSError, ValueError):
            try:
                img = load_original(r, assets)
                img.thumbnail((size, size), Image.LANCZOS)
                try:
                    os.makedirs(tdir, exist_ok=True)
                    img.save(path + ".tmp", "PNG")
                    os.replace(path + ".tmp", path)
                except OSError:
                    pass
            except Exception:  # noqa: BLE001  (formats we can't decode yet get a plain placeholder)
                img = None
        yield r, img


def read_work_png(path, size, keep_alpha_from=None):
    """Open any PNG as RGBA at `size` (Lanczos if different). Returns (image, notes). When the saved PNG has no
    transparency (RGB, grey, palette without a transparent colour: e.g. MS Paint 24-bit) and `keep_alpha_from` (the
    picture the tool wrote to the work file) is given, its alpha is kept, so holes stay holes."""
    from PIL import Image
    with Image.open(path) as im:
        im.load()
        mode = im.mode
        has_alpha = mode in ("RGBA", "LA", "PA", "RGBa", "La") or "transparency" in im.info
        if im.mode in ("I;16", "I;16L", "I;16B", "I"):
            import numpy as np
            a = np.asarray(im, np.float64)
            a = a / 257.0 if a.max() > 255 else a
            im = Image.fromarray(np.clip(np.round(a), 0, 255).astype(np.uint8), "L")
        img = im.convert("RGBA")
    notes = []
    if mode != "RGBA":
        notes.append("converted from %s" % {"RGB": "a picture without transparency", "P": "a palette picture",
                                             "L": "a grey picture", "LA": "a grey picture"}.get(
                                                 mode, "a 16-bit picture" if mode.startswith("I") else mode))
    if img.size != tuple(size):
        notes.append("resized from %dx%d to %dx%d" % (img.size + tuple(size)))
        img = img.resize(tuple(size), Image.LANCZOS)
    if not has_alpha and keep_alpha_from is not None:
        keep = keep_alpha_from.convert("RGBA")
        if keep.size != img.size:
            keep = keep.resize(img.size, Image.LANCZOS)
        img.putalpha(keep.getchannel("A"))
    return img, notes


def changes_to_steps(original, edited, out_dir, key, tol=2):
    """Upright original/edited (same size) -> overlay + mask edit steps holding only the changed pixels,
    written in stored orientation. None when nothing changed by more than `tol`/255 in any channel.
    Colour only: changed pixels become opaque. Callers must use `full_replace` instead when
    `alpha_changed(original, edited)` is True."""
    import numpy as np
    from PIL import Image
    a = np.asarray(original.convert("RGBA"), np.int16)
    b = np.asarray(edited.convert("RGBA"), np.int16)
    if a.shape != b.shape:
        raise ValueError("images differ in size")
    changed = (np.abs(a - b) > tol).any(axis=2)
    if not changed.any():
        return None
    ov = np.asarray(edited.convert("RGBA"), np.uint8).copy()
    ov[~changed] = 0
    ov[changed, 3] = 255
    f = changed.astype(np.float32)
    p = np.pad(f, 1)
    h, w = f.shape
    blur = sum(p[y:y + h, x:x + w] for y in range(3) for x in range(3)) / 9.0
    mask = (np.maximum(f, blur) * 255).round().astype(np.uint8)
    os.makedirs(os.path.join(out_dir, "tex"), exist_ok=True)
    flip = lambda im: to_stored(im)
    flip(Image.fromarray(ov, "RGBA")).save(os.path.join(out_dir, "tex", key + "_overlay.png"))
    flip(Image.fromarray(mask, "L")).save(os.path.join(out_dir, "tex", key + "_mask.png"))
    return [{"overlay": "tex/%s_overlay.png" % key, "mask": "tex/%s_mask.png" % key}]


def differs(a, b):
    """True when two pictures differ in any pixel or channel. (Pillow's getbbox() on an RGBA difference only looks
    at alpha, so colour-only changes would read as "the same".)"""
    from PIL import ImageChops
    return ImageChops.difference(a.convert("RGBA"), b.convert("RGBA")).getbbox(alpha_only=False) is not None


def alpha_changed(original, edited, tol=2, floor=240):
    """True when any changed pixel has original or edited alpha below `floor` (overlay steps can't carry it). The
    floor ignores the near-opaque noise (alpha 251) some originals carry, which an opaque overlay reproduces within 4/255."""
    import numpy as np
    a = np.asarray(original.convert("RGBA"), np.int16)
    b = np.asarray(edited.convert("RGBA"), np.int16)
    changed = (np.abs(a - b) > tol).any(axis=2)
    low = (a[..., 3] < floor) | (b[..., 3] < floor)
    return bool((changed & low).any())


def full_replace(edited, out_dir, key):
    """Save the whole edited image (stored orientation); returns its path relative to out_dir."""
    os.makedirs(os.path.join(out_dir, "tex"), exist_ok=True)
    to_stored(edited.convert("RGBA")).save(os.path.join(out_dir, "tex", key + ".png"))
    return "tex/%s.png" % key


def place_picture(base, png, box, mode="fit"):
    """Upright `base` with the picture `png` drawn into `box` = (x, y, w, h). `fit` keeps the aspect and centres it
    (transparent margins show the base), `fill` keeps the aspect and crops to the box, `stretch` ignores the aspect.
    The picture's own alpha is respected; the box is clipped to the image. Returns a new RGBA image."""
    from PIL import Image
    x, y, w, h = [int(v) for v in box]
    if w < 1 or h < 1:
        raise ValueError("box is empty")
    with Image.open(png) as im:
        pic = im.convert("RGBA")
    pw, ph = pic.size
    if mode == "stretch":
        pic = pic.resize((w, h), Image.LANCZOS)
    elif mode in ("fit", "fill"):
        k = min(w / pw, h / ph) if mode == "fit" else max(w / pw, h / ph)
        nw, nh = max(1, round(pw * k)), max(1, round(ph * k))
        pic = pic.resize((nw, nh), Image.LANCZOS)
        if mode == "fill":
            l, t = (nw - w) // 2, (nh - h) // 2
            pic = pic.crop((l, t, l + w, t + h))
        else:
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            layer.paste(pic, ((w - nw) // 2, (h - nh) // 2))
            pic = layer
    else:
        raise ValueError("mode must be fit, fill or stretch")
    out = base.convert("RGBA")
    layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    layer.paste(pic, (x, y))
    return Image.alpha_composite(out, layer)


MAPS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "texmaps")   # bundle this folder in the exe


def panel_map(ref):
    """The panel map for a texture ({"texture", "size", "panels": [{"label", "box", "visible"}]}, upright pixels),
    or None when we have none. Looks up texmaps/<file name without .png>.json next to this module."""
    fn = ref["asset"].replace("\\", "/").split("/")[-1]
    path = os.path.join(MAPS, re.sub(r"\.png$", "", fn, flags=re.I) + ".json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def test_pattern(size, cells=8):
    """Upright labelled grid (A.. across, 1.. down) in loud alternating colours, big black labels. Paint it on a
    park texture to see in game which part lands where."""
    from PIL import Image, ImageDraw, ImageFont
    w, h = size
    cw, ch = w // cells, h // cells
    colours = [(255, 0, 255), (255, 230, 0), (0, 230, 255), (40, 255, 40),
               (255, 120, 0), (120, 60, 255), (255, 255, 255), (255, 40, 40)]
    img = Image.new("RGB", (w, h), (0, 0, 0))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arialbd.ttf", max(8, min(cw, ch) // 3))
    except OSError:
        font = ImageFont.load_default()
    for r in range(cells):
        for c in range(cells):
            x, y = c * cw, r * ch
            d.rectangle([x, y, x + cw - 1, y + ch - 1], fill=colours[(r + c) % len(colours)],
                        outline=(0, 0, 0), width=max(2, min(cw, ch) // 40))
            d.text((x + cw // 2, y + ch // 2), "%s%d" % (chr(65 + c % 26), r + 1), fill=(0, 0, 0), font=font, anchor="mm")
    return img.convert("RGBA")


# --- packs: save, zip, add to the mod manager ---------------------------------------------------------------------

MADE_WITH = "SMB4 Texture Tool"


def pack_id(name, taken, fallback="texture-pack"):
    """Mod id from a pack name: lowercase, accents stripped, anything but a-z0-9 becomes "-", at most 40 characters;
    "-2", "-3"... while the id is in `taken`, where a_b counts as a-b (both give the same mesh names: stickers.names)."""
    import unicodedata
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode("ascii").lower()
    base = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40].strip("-") or fallback
    taken = {t.replace("_", "-") for t in taken}
    pid, n = base, 1
    while pid in taken:
        n += 1
        pid = "%s-%d" % (base, n)
    return pid


def work_dir(pid):
    """Where a pack's work PNGs live: <pack folder>/_editing/<id>/work (the old <pack folder>/<id>/work when only
    that exists, from tools <= 1.8.0)."""
    from smb4 import packs
    d = packs.default_dir()
    old = os.path.join(d, pid, "work")
    return old if os.path.isdir(old) and not os.path.isdir(os.path.join(d, packs.EDITING, pid)) else \
        os.path.join(d, packs.EDITING, pid, "work")


def safe_file_name(name):
    """A pack name made safe for a Windows file name (forbidden characters -> _, no trailing dots/spaces)."""
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name or "").strip().rstrip(". ")
    return s if s.strip("_ .") else ""


def pack_paths(pid, name, folder=None):
    """(out_dir, zip_path) of a pack: the package folder under <pack folder>/_editing/<id>/pack and the shared file
    <pack folder>/<Pack name>.zip. A zip of that name holding another pack gets ' (2)', ' (3)', ... instead."""
    import zipfile
    from smb4 import packs
    folder = folder or packs.default_dir()
    out = os.path.join(folder, packs.EDITING, pid, "pack")
    base = safe_file_name(name) or pid
    n = 1
    while True:
        z = os.path.join(folder, base + (" (%d)" % n if n > 1 else "") + ".zip")
        if not os.path.exists(z):
            return out, z
        try:
            if packs.load_source(z)[0]["id"] == pid:
                return out, z
        except (Exception,):                                 # unreadable: never overwrite it
            pass
        n += 1


def _contact_sheet(images, cell=256):
    from PIL import Image
    cols = min(len(images), 3)
    rows = -(-len(images) // cols)
    sheet = Image.new("RGBA", (cols * cell, rows * cell), (40, 40, 40, 255))
    for i, im in enumerate(images):
        t = im.convert("RGBA")
        t.thumbnail((cell, cell), Image.LANCZOS)
        sheet.paste(t, ((i % cols) * cell + (cell - t.width) // 2, (i // cols) * cell + (cell - t.height) // 2), t)
    return sheet


def save_pack(pack, out_dir, assets=None, home=None, zip_path=None, replaces=None):
    """Write a pack as an smb4mm package into out_dir (mod.json, tex/ steps or PNGs, preview.png) and a .zip next to
    it. Only pieces that really changed are kept (edit steps when only colour changed, a full PNG when `replace` is
    set or alpha changed). The player's work PNGs are not copied. Returns the mod.json dict. The pack is built in a
    folder next to out_dir and swapped in only on success, so an error leaves the previous pack (and .zip) intact.
    zip_path: write the .zip there instead (the pack folder: packs.pack_paths). replaces: the zip of an opened pack
    (read_pack): only that zip is removed when zip_path differs (a rename); other zips, same id or not, stay."""
    import shutil
    assets = assets or smb4paths.ASSETS
    if not pack.get("id"):                                   # never reuse an id of a library mod or a sibling pack
        from smb4.modmgr import Manager
        lib = os.path.join(Manager(home=home, check_running=False, on_log=lambda s: None).home, "mods")
        taken = set(os.listdir(lib)) if os.path.isdir(lib) else set()
        parent = os.path.dirname(os.path.abspath(out_dir))
        me = os.path.basename(os.path.abspath(out_dir))
        taken |= {d for d in (os.listdir(parent) if os.path.isdir(parent) else []) if d != me}
        pack["id"] = pack_id(pack.get("name"), taken)
    pid = pack["id"]
    # gear items carry "zones" (upright zone pictures, one per colour zone; smb4/gear.py) instead of "edited"
    used = lambda it: it.get("edited") or (it.get("zones") and it["ref"].get("op") == "gear")
    seen = set()
    for it in pack.get("items", []):
        k = (it["ref"].get("container"), it["ref"].get("asset"))
        if used(it) and k in seen:
            raise ValueError("%s is in the pack twice" % it["ref"].get("label", "a piece"))
        seen.add(k)
    items = [it for it in pack.get("items", []) if used(it)]
    for it in items:
        if not it["ref"].get("editable", True):
            raise ValueError("%s can't be edited yet" % it["ref"].get("label", "that piece"))
    final = out_dir.rstrip("\\/")
    out_dir = final + ".saving"
    shutil.rmtree(out_dir, ignore_errors=True)
    os.makedirs(out_dir)
    try:
        mod = _build_pack(pack, items, pid, out_dir, assets)
        zfinal = zip_path or final + ".zip"
        os.makedirs(os.path.dirname(os.path.abspath(zfinal)), exist_ok=True)
        zip_tmp = _zip_package(out_dir, zfinal + ".saving")
    except BaseException:
        shutil.rmtree(out_dir, ignore_errors=True)
        _remove((zip_path or final + ".zip") + ".saving")
        raise
    old = final + ".old"
    shutil.rmtree(old, ignore_errors=True)
    if os.path.isdir(final):
        os.rename(final, old)
    try:
        os.rename(out_dir, final)
    except OSError:
        if os.path.isdir(old):
            os.rename(old, final)
        raise
    shutil.rmtree(old, ignore_errors=True)
    os.replace(zip_tmp, zip_path or final + ".zip")
    if zip_path and replaces:
        if os.path.normcase(os.path.abspath(replaces)) != os.path.normcase(os.path.abspath(zip_path)):
            _remove(replaces)
    elif zip_path:
        drop_older_copies(pid, zip_path)
    return mod


def next_version(v):
    """The version a re-saved pack gets: patch + 1 of x.y.z, else 1.0.1."""
    parts = str(v or "").split(".")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return "%s.%s.%d" % (parts[0], parts[1], int(parts[2]) + 1)
    return "1.0.1"


def opened_zip_path(name, opened_zip):
    """Where an opened pack saves: its own zip while the name gives the same file name, else a free
    `<name>.zip` (" (2)", " (3)"...) next to it. Never another existing file."""
    folder = os.path.dirname(os.path.abspath(opened_zip))
    base = safe_file_name(name) or os.path.splitext(os.path.basename(opened_zip))[0]
    if (base + ".zip").lower() == os.path.basename(opened_zip).lower():
        return opened_zip
    n, cand = 1, os.path.join(folder, base + ".zip")
    while os.path.exists(cand):
        n += 1
        cand = os.path.join(folder, "%s (%d).zip" % (base, n))
    return cand


def drop_older_copies(pid, keep_zip, folder=None):
    """After saving a pack (maybe under a new name): delete our OWN older zips of the same pack in the pack folder,
    so only the new one is found. Zips made by someone else are left alone."""
    from smb4 import packs
    from smb4.modmgr import ModError
    folder = folder or os.path.dirname(os.path.abspath(keep_zip))
    for f in os.listdir(folder):
        p = os.path.join(folder, f)
        if not f.lower().endswith(".zip") or os.path.normcase(os.path.abspath(p)) == os.path.normcase(
                os.path.abspath(keep_zip)):
            continue
        try:
            m = packs.load_source(p)[0]
        except ModError:
            continue
        if m["id"] == pid and m.get("made_with") == MADE_WITH:
            os.remove(p)


def _zip_package(folder, zip_path):
    from smb4 import logotool
    return logotool.zip_package(folder, zip_path)


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _open_rgba(path):
    from PIL import Image
    with Image.open(path) as im:
        return im.convert("RGBA")


LOOK_OPS = ("sleeve_logo", "patch", "gear_style", "gear_colour", "clothes")      # what the equipment page's records become


def look_library(piece):
    """The module of a look's piece: gearlook (guards, masks, pads) or clothes (pants, waistband, collar, necklace, jersey buttons)."""
    from smb4 import clothes, gearlook
    return clothes if piece in clothes.PIECES else gearlook


def _look_picture(r, read):
    """A look in the pack's preview picture. Clothes: their own cloth, nothing of the game's."""
    from smb4 import clothes, gearlook
    if r["piece"] in gearlook.PIECES:
        return gearlook.picture(r, read, 512)
    c = clothes.colours(r)
    if r["piece"] == "waistband":
        return clothes.band_picture(c, (256, 256))
    if r["piece"] == "neck":
        return clothes.collar_picture(c, (256, 256))
    return clothes.necklace_picture(r["style"], c, (256, 256)) if r["piece"] == "necklace" else swatch(0xE8E8E4)


def _one_each(ops):
    """A uniform takes one picture per piece, one logo per sleeve and one patch per spot: refuse a pack that gives it two."""
    from smb4 import gear
    from smb4.modmgr import ModError, op_key
    seen = set()
    for o in ops:
        if o["op"] != "team_picture" and o["op"] not in LOOK_OPS:
            continue
        k = op_key(o)
        if k in seen and "piece" in o:
            raise ModError("this pack has two looks for the %s of %s (%s, %s): keep one of them" % (
                look_library(o["piece"]).PIECES[o["piece"]]["label"].lower(), o.get("player") or "the whole team", o["team"], o["wears"]))
        if k in seen and o["op"] == "patch":
            from smb4.patches import PLACES
            raise ModError("this pack has two patches on the same spot (%s) of %s (%s, %s): move or remove one of them" % (
                PLACES[o["place"]][1].lower(), o.get("player") or "the whole team", o["team"], o["wears"]))
        if k in seen:
            what = "two logos on the %s sleeve" % o["side"] if o["op"] == "sleeve_logo" else \
                "two versions of the %s" % gear.ITEMS[_gear_paths()[o["path"]][0]]["label"].lower()
            raise ModError("this pack has %s of one uniform (%s, %s): keep one of them" % (what, o["team"], o["wears"]))
        seen.add(k)


def _build_pack(pack, items, pid, out_dir, assets):
    ops, shown, names = [], [], []
    for i, it in enumerate(items, 1):
        ref = it["ref"]
        if ref.get("op") == "gear":
            from smb4 import gear
            gops, shot = gear.pack_ops(gear.ITEMS[ref["gear"]], it["zones"], out_dir, "t%02d" % i, assets,
                                       painted=it.get("painted"))
            if gops:
                ops += gear.team_ops(gops, it["target"]) if it.get("target") else gops
                shown.append(shot)
                names.append(ref["label"])
            continue
        orig = load_original(ref, assets)
        edited, _ = read_work_png(it["edited"], orig.size)
        key = "t%02d" % i
        src = None
        if is_colour(ref):
            c = swatch_colour(edited)
            if c == swatch_colour(orig):
                continue
            ops.append({"op": "gui_colour", "archive": ref["container"], "asset": ref["layout"], "node": ref["node"],
                        "colour": "#%06X" % c})
            shown.append(swatch(c))
            names.append(ref["label"])
            continue
        if is_mow(ref):                                      # one channel: no edit step can carry it, ship the mask
            raw = to_upright(_decode(ref, assets).convert("RGBA"), ref)
            merged = mow_merge(raw, edited)
            if not differs(raw, merged):
                continue
            src = {"png": full_replace(merged, out_dir, key)}
        elif it.get("replace") or alpha_changed(orig, edited):
            if not differs(orig, edited) and not it.get("replace"):
                continue
            src = {"png": full_replace(edited, out_dir, key)}
        else:
            steps = changes_to_steps(orig, edited, out_dir, key)
            if steps is None:
                continue
            src = {"edit": steps}
        op = ({"op": "texture", "archive": ref["container"], "asset": ref["asset"]} if ref["op"] == "texture"
              else {"op": "loose", "path": ref["asset"]})
        op.update(src)
        ops.append(op)
        shown.append(edited)
        names.append(ref.get("label") or ref["asset"])
    park = pack.get("park")
    saved = []
    if pack.get("stickers"):
        from smb4 import stickers as S
        if not park:
            raise ValueError("stickers need a park")
        os.makedirs(os.path.join(out_dir, "pics"))
        for st in pack["stickers"]:                          # the player's own picture is kept: reopening re-prepares it
            rel = "pics/%s_%d.png" % (pid, st["n"])
            src = st["picture"]
            (src if hasattr(src, "save") else _open_rgba(src)).save(os.path.join(out_dir, rel))
            saved.append(dict(st, picture=rel))
        ops += S.sticker_ops(pid, park, [dict(r, picture=os.path.join(out_dir, r["picture"])) for r in saved],
                             out_dir, assets, index=S.original_index(assets))
        shown += [_open_rgba(os.path.join(out_dir, "tex", "%s_%d.png" % (pid, r["n"]))) for r in saved]
        names.append("%d sticker%s" % (len(saved), "" if len(saved) == 1 else "s"))
    if pack.get("sleeves"):
        from smb4 import sleeves
        os.makedirs(os.path.join(out_dir, "pics"), exist_ok=True)
        for r in pack["sleeves"]:
            rel = "pics/sleeve_%d.png" % r["n"]
            r["picture"].save(os.path.join(out_dir, rel))
            ops += sleeves.ops(r, rel)
            shown.append(r["picture"])
        names.append("%d sleeve logo%s" % (len(pack["sleeves"]), "" if len(pack["sleeves"]) == 1 else "s"))
    if pack.get("patches"):
        from smb4 import patches
        os.makedirs(os.path.join(out_dir, "pics"), exist_ok=True)
        for r in pack["patches"]:
            rel = "pics/patch_%d.png" % r["n"]
            r["picture"].save(os.path.join(out_dir, rel))
            ops += patches.ops(r, rel)
            shown.append(r["picture"])
        names.append("%d patch%s" % (len(pack["patches"]), "" if len(pack["patches"]) == 1 else "es"))
    if pack.get("looks"):
        from smb4 import gearlook
        read = lambda rel: gear_image(rel, assets)
        for r in sorted(pack["looks"], key=lambda r: r["piece"] not in gearlook.PIECES):     # as read_pack gives them back
            ops += look_library(r["piece"]).ops(r)
            off = r["style"] == "game" and (r["piece"] not in gearlook.PIECES or not r["colours"])       # "None", or back to the game's own
            shown.append(_look_picture(r, read))
            t = r["target"]
            names.append("%s%s for %s" % ("the game's own " if off else "", look_library(r["piece"]).PIECES[r["piece"]]["label"].lower(),
                                        t["player"]["name"] if t.get("player") else "the " + t["team"]))
    if not ops:
        raise ValueError("everything in this pack is the game's own now, so there is nothing to save. Turn the pack off in the Mod Manager instead"
                         if pack.get("looks") else "nothing changed yet")
    _one_each(ops)
    where = ""
    if park:
        where = " for %s" % park_names(assets).get(park, park)
    desc = "%s pack%s: %s." % ("Equipment" if pack.get("kind") == "equipment" else "Texture", where, ", ".join(names))
    mod = {"id": pid, "name": pack.get("name") or pid, "version": pack.get("version") or "1.0.0",
           "author": pack.get("author") or "", "made_with": MADE_WITH, "format": 1, "description": desc, "ops": ops}
    if saved:
        mod["stickers"] = saved
    with open(os.path.join(out_dir, "mod.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(mod, f, indent=1)
    _contact_sheet(shown).save(os.path.join(out_dir, "preview.png"))
    return mod


def add_to_manager(out_dir, home=None, zip_path=None):
    """Add the saved pack to the mod manager and enable it in the active profile. Returns the mod id.
    zip_path (a pack in the pack folder): select it as a texture pack, on top, instead."""
    from smb4.modmgr import Manager, load_mod
    mm = Manager(home=home, check_running=False, on_log=lambda s: None)
    mine = load_mod(out_dir)["id"]
    old = os.path.join(mm.mod_dir(mine), "mod.json")
    if os.path.isfile(old):
        with open(old, encoding="utf-8-sig") as f:
            if json.load(f).get("made_with") != MADE_WITH:
                raise ValueError("A mod called '%s' is already in your mod manager; give this pack another name." % mine)
    if zip_path:
        mm.set_texture_packs([mine] + [m for m in mm.texture_packs() if m != mine],
                             folder=os.path.dirname(os.path.abspath(zip_path)))
        return mine
    mid = mm.add(out_dir)
    mm.enable(mid)
    return mid


def refresh_if_on(pid, zip_path, home=None):
    """After saving over an opened pack: when it is turned on in the active profile, give the mod manager the new
    copy (it stays on, same place). Returns True when it was on."""
    from smb4.modmgr import Manager
    from smb4 import packs
    mm = Manager(home=home, check_running=False, on_log=lambda s: None)
    on = mm.texture_packs()
    if pid not in on:
        return False
    folder = os.path.dirname(os.path.abspath(zip_path))
    row = next((r for r in packs.scan(folder) if r["ok"] and r["id"] == pid), None)
    if row and os.path.normcase(os.path.abspath(row["file"])) != os.path.normcase(os.path.abspath(zip_path)):
        raise ValueError("another zip in your pack folder has the same pack id (%s); remove one of them so the "
                         "mod manager uses this one" % os.path.basename(row["file"]))
    mm.set_texture_packs(on, folder=folder)
    return True


def load_mod_id(out_dir):
    from smb4.modmgr import load_mod
    return load_mod(out_dir)["id"]


def manager_profile(home=None, skip=None):
    """(active profile name, [(mod id, looks_only)] of the other mods turned on in it) - so the tool can say what
    'Apply changes' will install together with a new pack."""
    from smb4.modmgr import Manager, load_mod, looks_only
    mm = Manager(home=home, check_running=False, on_log=lambda s: None)
    others = []
    for mid in mm.state["enabled"]:
        if mid == skip:
            continue
        try:
            others.append((mid, looks_only(load_mod(mm.mod_dir(mid)))))
        except Exception:  # noqa: BLE001  (a mod that won't load is treated as more than looks)
            others.append((mid, False))
    return mm.active_profile(), others


def overlaps(out_dir, home=None):
    """[(other enabled mod id, asset)] for every target this pack shares with a mod enabled in the active profile."""
    from smb4.modmgr import Manager, load_mod, op_key
    mine = load_mod(out_dir)
    keys = {op_key(o): o for o in mine["ops"]}
    mm = Manager(home=home, check_running=False, on_log=lambda s: None)
    out = []
    for mid in mm.state["enabled"]:
        if mid == mine["id"]:
            continue
        try:
            ops = load_mod(mm.mod_dir(mid))["ops"]
        except Exception:
            continue
        for o in ops:
            if op_key(o) in keys:
                out.append((mid, o.get("asset") or o.get("path")))
    return out


# --- photo editor round trip ---------------------------------------------------------------------------------------

class FileWatcher:
    """Watches one work PNG that a photo editor saves. `poll()` -> "changed" (new mtime/size and the PNG reads),
    "unchanged", "missing" (no file) or "unreadable" (half-written or locked; retried on the next poll). After
    "changed", `image` / `notes` hold the read result (at `size` when one is given, see read_work_png; a PNG saved
    without transparency keeps the alpha of `keep_alpha_from`)."""

    def __init__(self, path, size=None, keep_alpha_from=None):
        self.path, self.size, self.keep_alpha_from = path, size, keep_alpha_from
        self.sig, self.image, self.notes = None, None, []

    def poll(self):
        try:
            st = os.stat(self.path)
        except OSError:
            self.sig = None
            return "missing"
        sig = (st.st_mtime_ns, st.st_size)
        if sig == self.sig:
            return "unchanged"
        try:
            if self.size:
                img, notes = read_work_png(self.path, self.size, self.keep_alpha_from)
            else:
                from PIL import Image
                with Image.open(self.path) as im:
                    im.load()
                    img, notes = im.convert("RGBA"), []
        except Exception:  # noqa: BLE001  (truncated, locked, not a PNG yet: try again next poll)
            return "unreadable"
        self.sig, self.image, self.notes = sig, img, notes
        return "changed"


def open_in_editor(path):
    """Open a PNG in the player's photo editor (the Windows "Edit" verb, else the default app)."""
    try:
        os.startfile(path, "edit")
    except OSError:
        os.startfile(path)


# ---------- opening a pack again (T22) ----------
def _gear_paths():
    """loose path -> (gear item key, zone index or None for a flatten file) of every equipment file."""
    from smb4 import gear
    out = {}
    for g in gear.GEAR:
        for k, z in enumerate(g["zones"]):
            for p in z["masks"]:
                out[p] = (g["key"], k)
        for p in g["base_flatten"]:
            out[p] = (g["key"], None)
    return out


def gear_image(rel, assets=None):
    """A loose player picture of the game as it is stored."""
    from smb4 import gear
    return gear._loose_image(rel, assets or smb4paths.ASSETS)


def _is_gear_op(op):
    from smb4 import gear
    if op.get("op") in ("loose", "team_picture"):
        return op.get("path") in _gear_paths()
    if op.get("op") in LOOK_OPS:
        return True
    return op.get("op") == "texture" and op.get("asset") == gear.BALL_ASSET


def pack_park(ops, assets=None, cache_dir=None):
    """(park, advanced) of a stadium pack's ops: the one park whose piece list holds every op's picture (colour
    pieces first, then every piece). ValueError with a plain reason otherwise."""
    want = {_want(o) for o in ops}
    named = {o["archive"] for o in ops if o["op"] in ("texture", "gui_colour") and o["archive"] in PIECE_SETS}
    if len(named) > 1:
        raise ValueError("this pack changes pictures from more than one park; the Texture Tool edits one park at a time")
    for park in sorted(named) or PARKS:
        for adv in (False, True):
            have = {(r["container"], r["asset"]) for r in park_textures(park, assets, cache_dir, advanced=adv)}
            if want <= have:
                return park, adv
    raise ValueError("this pack changes a picture the Texture Tool can't show")


def _want(o):
    """(container, asset) of the piece a stadium pack op changes (as park_textures names it)."""
    if o["op"] == "gui_colour":
        return o["archive"], o["asset"] + "#" + o["node"]
    return (o["archive"], o["asset"]) if o["op"] == "texture" else ("(loose)", o["path"])


def read_pack(path, assets=None, cache_dir=None):
    """Open a texture pack (.zip or folder) for editing: {"file", "id", "name", "author", "version", "kind",
    "park", "advanced", "items"}. Stadium items {"ref", "image" (upright RGBA), "replace"}; equipment items
    {"key", "paint", "target"} (gear.paint_from_pack; target = None or the team it is for), "sleeves" (sleeves.records), "patches"
    (patches.records) and "looks" (gearlook.records, then clothes.records).
    Pieces are rebuilt from the game's originals plus the pack's ops, so
    they show what the game would. ValueError / ModError with a plain reason when the tool can't open it."""
    import shutil
    import tempfile
    from PIL import Image
    from smb4 import edits, packs
    from smb4.modmgr import TEXTURE_PACK_OPS, ModError, is_texture_pack, load_mod
    assets = assets or smb4paths.ASSETS
    if not assets or not os.path.isdir(assets):
        raise ValueError("the game was not found (its own pictures are needed to open a pack)")
    tmp = tempfile.mkdtemp(prefix="smb4open_")
    try:
        folder = packs.extract(path, tmp)
        try:
            m = load_mod(folder)
        except ModError as e:
            raise ModError(f"can't read it as a pack: {str(e).replace(tmp + os.sep, '').replace(tmp, 'the zip')}") \
                from None
        from smb4.modmgr import is_sound_pack
        if is_sound_pack(m):
            raise ValueError("this is a sound pack: open it in the Sound Tool")
        if not is_texture_pack(m):
            raise ValueError("not a texture pack (it changes more than pictures): the Texture Tool can't edit it")
        new = sorted({o["op"] for o in m["ops"]} & TEXTURE_PACK_OPS - {"texture", "loose", "gui_colour", "team_picture", *LOOK_OPS})
        if new:
            raise ValueError("this pack has something this version of the Texture Tool can't show yet (%s), and saving it here "
                             "would lose it. Update the tool, then open it again" % ", ".join(new))
        gear_ops = [o for o in m["ops"] if _is_gear_op(o)]
        if gear_ops and len(gear_ops) != len(m["ops"]):
            raise ValueError("this pack mixes stadium and equipment pieces; the Texture Tool edits one kind at a time")
        out = {"file": path, "id": m["id"], "name": m.get("name") or m["id"], "author": m.get("author") or "",
               "version": str(m.get("version") or ""), "park": None, "advanced": False, "items": [],
               "stickers": [], "sleeves": [], "patches": [], "looks": []}
        if gear_ops:
            from smb4 import clothes, gearlook, patches, sleeves
            of = lambda *kinds: [o for o in m["ops"] if o["op"] in kinds]
            picture = lambda png: _open_rgba(os.path.join(folder, png))
            wear, stuck = clothes.records(of("clothes")), patches.records(of("patch"), lambda png: png)
            _nothing_lost(of("clothes", "patch"), [o for r in wear for o in clothes.ops(r)] + [o for r in stuck for o in patches.ops(r, r["picture"])])
            looks = gearlook.records(of("gear_style", "gear_colour")) + wear
            out.update(kind="equipment", items=_read_gear([o for o in m["ops"] if o["op"] not in LOOK_OPS], folder, assets),
                       looks=[dict(r, n=n) for n, r in enumerate(looks, 1)],
                       patches=[dict(r, picture=picture(r["picture"])) for r in stuck],
                       sleeves=sleeves.records(of("sleeve_logo"), picture))
            return out
        if any(o["op"] == "team_picture" for o in m["ops"]):
            raise ValueError("this pack changes a player picture the Texture Tool can't show")
        sticker_ops = [o for o in m["ops"] if o["op"] not in ("texture", "loose", "gui_colour")]
        tops = [o for o in m["ops"] if o not in sticker_ops]
        sp = next((o.get("archive") or o.get("stadium") for o in sticker_ops
                   if o["op"] in ("texture_add", "sticker_wall")), None)
        if tops:
            park, adv = pack_park(tops, assets, cache_dir)
            if sp and sp != park:
                raise ValueError("this pack has stickers on a different park than its pictures")
        else:
            park, adv = sp, False
        refs = {(r["container"], r["asset"]): r for r in park_textures(park, assets, cache_dir, advanced=adv)}
        if sticker_ops and not m.get("stickers"):
            raise ValueError("this pack's stickers were not made by the Texture Tool: it can't open them")
        for rec in m.get("stickers") or []:
            with Image.open(os.path.join(folder, rec["picture"])) as im:
                out["stickers"].append(dict(rec, picture=im.convert("RGBA")))
        for o in tops:
            ref = refs[_want(o)]
            if o["op"] == "gui_colour":
                from smb4.hexcolour import parse
                out["items"].append({"ref": ref, "image": swatch(parse(o["colour"])), "replace": False})
                continue
            if "png" in o:
                with Image.open(os.path.join(folder, o["png"])) as im:
                    img, replace = to_upright(im.convert("RGBA"), ref), True
            else:
                stored = edits.apply_texture(_decode(ref, assets).convert("RGBA"), o["edit"], folder)
                img, replace = to_upright(stored.convert("RGBA"), ref), False
            out["items"].append({"ref": ref, "image": mow_view(img) if is_mow(ref) else img, "replace": replace})
        out.update(kind="stadium", park=park, advanced=adv)
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _nothing_lost(ops, again):
    """Refuse a pack with a setting that its records would drop. again: the ops the records would be saved as."""
    for o in ops:
        want = {k: v for k, v in o.items() if v or k not in ("up", "across", "turn", "hide_logo", "colours")}       # left out = nothing
        if not any(want.items() <= n.items() for n in again) and (o.get("style") != "game" or o.get("player")):
            raise ValueError("this pack has a setting the Texture Tool can't show (%s for %s), and saving it here would lose it" % (
                {"patch": "a patch", "clothes": "clothes"}[o["op"]], o.get("player") or o.get("team") or "a team"))


def _read_gear(ops, folder, assets):
    """Equipment items {"key", "paint", "target"} of a pack's ops: the pieces for everyone, then one item per version
    for one team (uniforms with the same pictures of the same team are one version)."""
    from smb4 import gear
    out = [dict(it, target=None) for it in _read_paint([o for o in ops if o["op"] != "team_picture"], folder, assets)]
    versions = {}                                             # (gear key, uniform) -> its ops
    for o in ops:
        if o["op"] == "team_picture":
            versions.setdefault((_gear_paths()[o["path"]][0], tuple(sorted(o["uniform"].items()))), []).append(o)
    made = []                                                 # [(gear key, team, pictures, target, ops)]
    for (key, _), os_ in versions.items():
        o = os_[0]
        team, pics = str(o.get("team") or "One team"), sorted(json.dumps([x["path"], x.get("png"), x.get("edit")]) for x in os_)
        u = {"name": str(o.get("wears") or "Uniform"), "values": dict(o["uniform"])}
        same = next((v for v in made if v[:3] == (key, team, pics)), None)
        if same:
            same[3]["uniforms"].append(u)
        else:
            made.append((key, team, pics, {"team": team, "uniforms": [u]}, os_))
    for _key, _team, _pics, target, os_ in made:
        out += [dict(it, target=target) for it in _read_paint(os_, folder, assets)]
    order = [g["key"] for g in gear.GEAR]
    return sorted(out, key=lambda it: order.index(it["key"]))


def _read_paint(ops, folder, assets):
    """[{"key", "paint"}] of the pieces some ops change (zone PNGs and flatten masks back to paint)."""
    from PIL import Image
    from smb4 import edits, gear
    paths, zones, fills, out = _gear_paths(), {}, {}, []
    for o in ops:
        if o["op"] == "texture":                              # the ball: a plain picture
            ref = gear.ref(gear.ITEMS["ball"])
            if "png" in o:
                with Image.open(os.path.join(folder, o["png"])) as im:
                    img = to_upright(im.convert("RGBA"), ref)
            else:
                img = to_upright(edits.apply_texture(_decode(ref, assets).convert("RGBA"), o["edit"], folder)
                                 .convert("RGBA"), ref)
            out.append({"key": "ball", "paint": img})
            continue
        key, k = paths[o["path"]]
        ref = {"op": "loose", "container": "(loose)", "asset": o["path"]}
        if k is not None and "png" in o:
            with Image.open(os.path.join(folder, o["png"])) as im:
                zones.setdefault(key, {}).setdefault(k, to_upright(im.convert("L"), ref))
        elif k is None:
            masks = [s["mask"] for s in o.get("edit", []) if "mask" in s]
            if masks and key not in fills:
                with Image.open(os.path.join(folder, masks[0])) as im:
                    fills[key] = to_upright(im.convert("L"), ref)
            zones.setdefault(key, {})
        else:
            raise ValueError("this pack changes %s in a way the Texture Tool can't show" % gear.ITEMS[key]["label"])
    for key in sorted(zones, key=lambda k: [g["key"] for g in gear.GEAR].index(k)):
        g = gear.ITEMS[key]
        imgs = [zones[key].get(k) for k in range(len(g["zones"]))]
        out.append({"key": key, "paint": gear.paint_from_pack(g, imgs, fills.get(key), assets)})
    return out
