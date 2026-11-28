"""Logo import tool: turn your own PNGs into an smb4mm mod that makes them pickable in the game's logo editor.

The game's logo editor only offers a fixed list of Mascots, Props and Shapes (adding components crashes it, see
docs/limits.md), so each of your logos REPLACES one existing component's art (op "logo_component", proven in game
2026-11-28). Pick a component you don't use: every team that uses it shows your logo instead.

Shared by the command line (tools/smb4logo.py) and the SMB4 Logo Tool app (tools/smb4logo_app.py).
"""
import json
import os
import re
import shutil

TINTS = {"TeamColor1": (236, 236, 236), "TeamColor3": (84, 136, 214)}   # picker-like preview colours
# Props that are easy to spare (small add-ons: faces, eyes, mouths, single items). Used, in order, for logos given
# without a component. Every name is checked against the game's own list before use.
SUGGESTED = ["Pixel Shades", "Toilet", "Birthday Cake", "Chair", "Harp", "House", "Rose", "Sock", "Beer",
             "Chess Queen", "Chess Knight", "Money 2", "Ribbon"]


def picker_components(blob=None, assets=None):
    """[(type, name, layers)] for every Mascot/Prop/Shape in the picker, read from the game's FrontEndShared archive
    (`blob` = inflated archive, or read from `assets`)."""
    import mtarchive
    from . import clusterwrite as W
    from . import logoagx as L
    if blob is None:
        blob = mtarchive.inflate_archive(L.ARCHIVE, assets) if assets else mtarchive.inflate_archive(L.ARCHIVE)
    for o, n, nm in mtarchive.clusters(blob):
        if nm == L.AGX:
            return L.picker_components(W.decode(blob[o:o + n]))
    raise ValueError(f"{L.AGX} not found in {L.ARCHIVE}")


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:40] or "my-logos"


def assign(logos, available):
    """logos = [{"png", "component"?, "tint"?}]. Fill missing components from SUGGESTED (skipping ones already
    taken), check names against `available` (names the game has; case-insensitive) and that none repeats.
    Returns new dicts with the game's exact spelling."""
    if not logos:
        raise ValueError("no logos given")
    exact = {a.lower(): a for a in available}
    taken, out = set(), []
    for lg in logos:
        c = (lg.get("component") or "").strip()
        if c:
            if c.lower() not in exact:
                raise ValueError(f"{c!r} is not a Mascot, Prop or Shape in the logo editor (see 'list')")
            c = exact[c.lower()]
            if c.lower() in taken:
                raise ValueError(f"{c!r} is used twice")
            taken.add(c.lower())
        out.append(dict(lg, component=c))
    spare = [s for s in SUGGESTED if s.lower() in exact and s.lower() not in taken]
    for lg in out:
        if not lg["component"]:
            if not spare:
                raise ValueError("ran out of suggested components; name one for each logo")
            lg["component"] = exact[spare.pop(0).lower()]
            taken.add(lg["component"].lower())
    for lg in out:
        if lg.get("tint", "none") not in ("none", "team"):
            raise ValueError("tint must be 'none' (your colours) or 'team' (multiplied by the team colour)")
        if not os.path.isfile(lg["png"]):
            raise ValueError(f"file not found: {lg['png']}")
        if lg.get("label") is not None and not 0 < len(lg["label"].strip()) <= 40:
            raise ValueError(f"the new name for {lg['component']} must be 1-40 characters")
    return out


def preview(png, size=256, pad=0.04):
    """How the logo will sit in its 512x512 layer (trimmed, fitted, centred), upright, on a checkerboard."""
    from PIL import Image
    from .modmgr import fit_logo
    img = fit_logo(png, 512, 512, pad).transpose(Image.FLIP_TOP_BOTTOM)
    bg = Image.new("RGBA", (512, 512), (200, 200, 200, 255))
    tile = Image.new("RGBA", (32, 32), (150, 150, 150, 255))
    for y in range(0, 512, 32):
        for x in range((y // 32) % 2 * 32, 512, 64):
            bg.paste(tile, (x, y))
    bg.alpha_composite(img)
    return bg.resize((size, size))


def make_package(out_dir, mod_id, name, logos, version="1.0.0", author="", description=None, pad=0.04):
    """Write an smb4mm package: out_dir/mod.json + logos/NN.png (copies of your PNGs) + preview.png.
    `logos` must already be checked by assign(). Returns the mod.json dict."""
    from PIL import Image
    if not re.fullmatch(r"[A-Za-z0-9_-]+", mod_id or ""):
        raise ValueError("mod id must be letters, digits, - or _")
    if os.path.exists(os.path.join(out_dir, "mod.json")):
        raise ValueError(f"{out_dir} already holds a mod; pick a new folder")
    os.makedirs(os.path.join(out_dir, "logos"), exist_ok=True)
    ops, lines = [], []
    for k, lg in enumerate(logos, 1):
        rel = f"logos/{k:02d}.png"
        Image.open(lg["png"]).convert("RGBA").save(os.path.join(out_dir, *rel.split("/")))   # PNG, no metadata
        op = {"op": "logo_component", "component": lg["component"], "png": rel}
        if lg.get("tint", "none") != "none":
            op["tint"] = lg["tint"]
        if pad != 0.04:
            op["pad"] = pad
        if lg.get("label") and lg["label"].strip() != lg["component"]:
            op["label"] = lg["label"].strip()
        ops.append(op)
        lines.append(f"{os.path.basename(lg['png'])} -> {lg['component']}"
                     + (f" (shown as '{op['label']}')" if "label" in op else ""))
    m = {"id": mod_id, "name": name, "version": version, "format": 1,
         "description": description or ("Your logos in the logo editor (Create Layer > Image), replacing: "
                                         + "; ".join(lines) + ". Teams already using those components show "
                                         "your logo instead."),
         "ops": ops}
    if author:
        m["author"] = author
    with open(os.path.join(out_dir, "mod.json"), "w", encoding="utf-8") as f:
        json.dump(m, f, indent=2)
        f.write("\n")
    cols = min(len(logos), 8)
    sheet = Image.new("RGBA", (160 * cols, 160 * ((len(logos) + cols - 1) // cols)), (255, 255, 255, 255))
    for k, lg in enumerate(logos):
        sheet.paste(preview(lg["png"], 150, pad), (160 * (k % cols) + 5, 160 * (k // cols) + 5))
    sheet.save(os.path.join(out_dir, "preview.png"))
    return m


def zip_package(out_dir, zip_path=None):
    """The package as a .zip (what players add with 'Add mod (.zip)...'). Returns its path."""
    import zipfile
    zip_path = zip_path or out_dir.rstrip("\\/") + ".zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(out_dir):
            for f in files:
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, out_dir).replace("\\", "/"))
    return zip_path


def catalog(assets=None, thumb=72, on_progress=None):
    """Every Mascot/Prop/Shape of the player's own install: [{type, name, layers, label, image}], image = a small
    picker-like picture (layers tinted like the game's picker, upright) built from the game's textures on this PC
    (never stored in a mod). label = the name the game shows (en-US text) or the component name."""
    import mtarchive
    import phyretex
    from PIL import Image
    from . import clusterwrite as W
    from . import localization as Lz
    from . import logoagx as L
    from .modmgr import LOGO_LABEL_ALIAS
    blob = mtarchive.inflate_archive(L.ARCHIVE, assets) if assets else mtarchive.inflate_archive(L.ARCHIVE)
    where = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob)}
    d = W.decode(blob[where[L.AGX][0]:sum(where[L.AGX])])
    labels = {}
    try:
        import smb4paths
        loc = os.path.join(assets or os.path.join(smb4paths.find_game()[0], "D3D12", "assets"),
                           "localization", "localization.en-US.mt")
        have, _ = Lz.strings(W.decode(Lz.inflate(open(loc, "rb").read())))
        labels = {k.lower(): v for k, v in have.items() if k.startswith("LogoEditor/LogoComponent/")}
    except (OSError, ValueError, KeyError):
        pass
    comps = [c for c in L.components(d) if c["type"] in L.PICKER_TYPES]
    out = []
    for i, c in enumerate(comps):
        kind = L.PICKER_TYPES[c["type"]]
        img = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        for e in c["entries"]:                      # L01 fill, L02 second colour, L03 outline on top
            o, n = where[e["texture"]]
            layer = phyretex.to_image(phyretex.parse(blob[o:o + n])).convert("RGBA")
            if e["has_team"] and e["team_tint"] in TINTS:
                r, g, b = TINTS[e["team_tint"]]
                px = layer.split()
                layer = Image.merge("RGBA", (px[0].point(lambda v, r=r: v * r // 255), px[1].point(lambda v, g=g: v * g // 255),
                                             px[2].point(lambda v, b=b: v * b // 255), px[3]))
            if layer.size != img.size:
                layer = layer.resize(img.size)
            img.alpha_composite(layer)
        img = img.transpose(Image.FLIP_TOP_BOTTOM).resize((thumb, thumb), Image.LANCZOS)
        name = LOGO_LABEL_ALIAS.get(c["name"], c["name"])
        label = labels.get(f"logoeditor/logocomponent/{kind}/{name}".lower(), c["name"].strip())
        out.append(dict(type=kind, name=c["name"], layers=len(c["entries"]), label=label, image=img))
        if on_progress and i % 20 == 0:
            on_progress(i, len(comps))
    return out


def default_mods_dir():
    """Where new logo mods go by default: %USERPROFILE%\\SMB4 Mods (next to the user's other own mods)."""
    return os.path.join(os.path.expanduser("~"), "SMB4 Mods")


def remove_package(out_dir):
    if os.path.isfile(os.path.join(out_dir, "mod.json")):
        shutil.rmtree(out_dir)
