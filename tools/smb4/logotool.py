"""Logo import tool: turn your own PNGs into an smb4mm mod that makes them pickable in the game's logo editor.

The game's logo editor only offers a fixed list of Mascots, Props and Shapes (adding components crashes it, see
knowledge-base/limits.md), so each of your logos REPLACES one existing component's art (op "logo_component", proven in game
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
SUGGESTED = ["Toilet", "Birthday Cake", "Chair", "Harp", "House", "Rose", "Sock", "Beer",
             "Chess Queen", "Chess Knight", "Money 2", "Ribbon"]
OWN_COLOURS_NEED = ("has only colour layers, so it can't show your logo in its own colours. Pick a Mascot or a Prop with a "
                    "kept outline, or let the game colour the logo.")


def picker_roles(blob=None, assets=None):
    """{component name: its layer roles (piece_layers)} for every Mascot/Prop/Shape in the picker. By the tint's name,
    not its switch: an installed logo mod may have switched it off, the name stays."""
    import mtarchive
    from . import clusterwrite as W
    from . import logoagx as L
    if blob is None:
        blob = mtarchive.inflate_archive(L.ARCHIVE, assets) if assets else mtarchive.inflate_archive(L.ARCHIVE)
    o, n = next((o, n) for o, n, nm in mtarchive.clusters(blob) if nm == L.AGX)
    return {c["name"]: piece_layers([e["team_tint"] for e in c["entries"]])
            for c in L.components(W.decode(blob[o:o + n])) if c["type"] in L.PICKER_TYPES}


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:40] or "my-logos"


def assign(logos, available):
    """logos = [{"png", "component"?, "tint"?, "areas"?}]. Fill missing components from SUGGESTED (skipping ones already
    taken), check names against `available` ({name the game has: its layer roles}; case-insensitive), that none repeats
    and that a logo in its own colours (no "areas" key, tint not "team") gets a piece with an untinted layer.
    Returns new dicts with the game's exact spelling and the piece's "roles"."""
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
        lg["roles"] = available[lg["component"]]
        if "areas" not in lg and lg.get("tint", "none") == "none" and "keep" not in lg["roles"]:
            raise ValueError(f"{lg['component']!r} {OWN_COLOURS_NEED}")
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
    from .modmgr import fit_logo
    if not re.fullmatch(r"[A-Za-z0-9_-]+", mod_id or ""):
        raise ValueError("mod id must be letters, digits, - or _")
    if os.path.exists(os.path.join(out_dir, "mod.json")):
        raise ValueError(f"{out_dir} already holds a mod; pick a new folder")
    os.makedirs(os.path.join(out_dir, "logos"), exist_ok=True)
    ops, lines = [], []
    for k, lg in enumerate(logos, 1):
        if lg.get("areas"):                  # game colours: one picture per piece layer
            layers = split_layers(lg["png"], lg["areas"], lg["roles"], pad)
            rels = []
            for layer, role in zip(layers, lg["roles"]):
                rel = f"logos/{k:02d}_{role}.png"
                layer.save(os.path.join(out_dir, *rel.split("/")))
                rels.append(rel)
            op = {"op": "logo_component", "component": lg["component"], "layers": rels}
            lg["_layers"] = layers
        else:
            rel = f"logos/{k:02d}.png"
            dst = os.path.join(out_dir, *rel.split("/"))
            if lg.get("tint", "none") == "none":
                # own colours: in the piece's untinted layer, colour layers empty. The op's "png" form switches the tint
                # off instead: the game then saves the logo without a colour and its editor crashes once the mod is out.
                fit_logo(lg["png"], 512, 512, pad).transpose(Image.FLIP_TOP_BOTTOM).save(dst)
                k_keep = lg["roles"].index("keep")
                op = {"op": "logo_component", "component": lg["component"],
                      "layers": [rel if j == k_keep else None for j in range(len(lg["roles"]))]}
            else:
                Image.open(lg["png"]).convert("RGBA").save(dst)                                  # PNG, no metadata
                op = {"op": "logo_component", "component": lg["component"], "png": rel, "tint": lg["tint"]}
                if pad != 0.04:
                    op["pad"] = pad
        if lg.get("label") and lg["label"].strip() != lg["component"]:
            op["label"] = lg["label"].strip()
        ops.append(op)
        lines.append(f"{os.path.basename(lg['png'])} -> {lg['component']}"
                     + (f" (shown as '{op['label']}')" if "label" in op else ""))
    m = {"id": mod_id, "name": name, "version": version, "format": 2 if any("layers" in o for o in ops) else 1,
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
        pic = (render_game_colours(lg["_layers"], lg["roles"], PREVIEW_COLOURS[0], PREVIEW_COLOURS[1], 150)
               if lg.get("_layers") else preview(lg["png"], 150, pad))
        sheet.paste(pic, (160 * (k % cols) + 5, 160 * (k // cols) + 5))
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
        out.append(dict(type=kind, name=c["name"], layers=len(c["entries"]), label=label, image=img,
                        roles=piece_layers([e["team_tint"] for e in c["entries"]])))
        if on_progress and i % 20 == 0:
            on_progress(i, len(comps))
    return out


def default_mods_dir():
    """Where new logo mods go by default: %USERPROFILE%\\SMB4 Mods (next to the user's other own mods)."""
    return os.path.join(os.path.expanduser("~"), "SMB4 Mods")


def is_old_form(folder):
    """A logo mod made by 2.16.0 or older with own colours: teams using it are saved without a colour, so their logo
    editor crashes once a mod in the new form takes its place."""
    try:
        with open(os.path.join(folder, "mod.json"), encoding="utf-8") as f:
            return any(o.get("op") == "logo_component" and "png" in o and o.get("tint", "none") == "none"
                       for o in json.load(f)["ops"])
    except (OSError, ValueError, KeyError):
        return False


def remove_package(out_dir):
    if os.path.isfile(os.path.join(out_dir, "mod.json")):
        shutil.rmtree(out_dir)


# --- game colours: split a logo into the piece's own layers (like the built-in pieces) -----------------------------
# The game colours a piece's layer 1 and layer 2 (team colour or any colour the player picks in the logo editor; save:
# t_team_logo_attributes colorKey 74 / 75) and draws its untinted layer (the outline) as it is. A logo in "game
# colours" is split the same way: each of its colours goes to Colour 1, Colour 2 or Keep (fixed, drawn as is).
AREAS = ("colour1", "colour2", "keep")
PREVIEW_COLOURS = ((30, 120, 60), (240, 170, 20))    # example colours for previews (green / gold)


def piece_layers(tints):
    """Layer roles of a piece from its entries' default tints ('TeamColor1' / 'TeamColor3' / None), in layer order:
    e.g. ['colour1', 'colour2', 'keep']. The first tinted layer is Colour 1, the second Colour 2."""
    roles, tinted = [], 0
    for t in tints:
        if t:
            tinted += 1
            roles.append("colour1" if tinted == 1 else "colour2")
        else:
            roles.append("keep")
    return roles


def palette(png, k=8, pad=0.04, merge=48, min_share=0.004):
    """The logo's main colours: [{rgb, share}] (largest first) and a per-pixel index map on the fitted 512x512
    upright canvas (-1 = transparent). Simple k-means on the opaque pixels, near colours merged, tiny ones folded in."""
    import numpy as np
    from .modmgr import fit_logo
    from PIL import Image
    img = np.asarray(fit_logo(png, 512, 512, pad).transpose(Image.FLIP_TOP_BOTTOM).convert("RGBA")).astype(np.float32)
    rgb, a = img[..., :3], img[..., 3]
    opaque = a >= 128
    px = rgb[opaque]
    if not len(px):
        raise ValueError(f"{os.path.basename(png)} has no visible pixels")
    rng = np.random.default_rng(0)
    sample = px[rng.choice(len(px), min(len(px), 20000), replace=False)]
    cent = [sample[0]]
    for _ in range(1, k):                                  # farthest-point start: picks distinct colours
        dist = np.min([((sample - c) ** 2).sum(1) for c in cent], axis=0)
        if dist.max() < 1:
            break
        cent.append(sample[int(dist.argmax())])
    cent = np.array(cent)
    for _ in range(20):
        lab = ((sample[:, None] - cent[None]) ** 2).sum(2).argmin(1)
        cent = np.array([sample[lab == i].mean(0) if (lab == i).any() else cent[i] for i in range(len(cent))])
    # merge near colours, drop tiny ones
    lab = ((sample[:, None] - cent[None]) ** 2).sum(2).argmin(1)
    share = np.bincount(lab, minlength=len(cent)) / len(sample)
    order = list(np.argsort(-share))
    keep = []
    for i in order:
        if share[i] < min_share:
            continue
        if any(np.sqrt(((cent[i] - cent[j]) ** 2).sum()) < merge for j in keep):
            continue
        keep.append(i)
    cent = cent[keep]
    full = np.full(a.shape, -1, np.int16)
    full[opaque] = ((px[:, None] - cent[None]) ** 2).sum(2).argmin(1)
    edge = (a > 0) & ~opaque                               # soft edges: nearest colour too (alpha keeps them soft)
    if edge.any():
        full[edge] = ((rgb[edge][:, None] - cent[None]) ** 2).sum(2).argmin(1)
    counts = np.bincount(full[full >= 0], minlength=len(cent))
    cols = [{"rgb": tuple(int(v) for v in cent[i]), "share": float(counts[i] / max(1, counts.sum()))}
            for i in range(len(cent))]
    return cols, full


def default_areas(cols):
    """The two biggest real colours (not white/grey/black) become Colour 1 and Colour 2, like a team's colours;
    whites, greys and blacks are kept as they are. A logo with no real colours: its biggest light colour is
    Colour 1."""
    out = ["keep"] * len(cols)
    coloured = [i for i, c in enumerate(cols) if max(c["rgb"]) - min(c["rgb"]) > 60]
    for i, area in zip(coloured, ("colour1", "colour2")):
        out[i] = area
    if not coloured:
        light = [i for i, c in enumerate(cols) if max(c["rgb"]) >= 60]
        if light:
            out[light[0]] = "colour1"
    return out


def split_layers(png, areas, roles, pad=0.04):
    """RGBA 512x512 upright images, one per piece layer (roles from piece_layers): Colour 1/2 layers get a white mask
    of their colours (shading kept, so the game's colour multiplies it like a built-in piece), the kept layer gets
    the kept colours as they are. Areas a piece has no layer for: Colour 2 joins Colour 1; kept parts with no kept
    layer join Colour 1 too (so nothing disappears)."""
    import numpy as np
    from PIL import Image
    from .modmgr import fit_logo
    cols, idx = palette(png, pad=pad)
    if len(areas) != len(cols):
        raise ValueError("one area per colour needed")
    have = set(roles)
    area = [a if a in have else ("colour1" if a == "colour2" or "keep" not in have else a) for a in areas]
    area = [a if a in have else "colour1" for a in area]
    img = np.asarray(fit_logo(png, 512, 512, pad).transpose(Image.FLIP_TOP_BOTTOM).convert("RGBA")).astype(np.float32)
    lum = img[..., :3] @ np.array([0.299, 0.587, 0.114], np.float32)
    out = []
    for role in roles:
        layer = np.zeros(img.shape, np.float32)
        for i, c in enumerate(cols):
            if area[i] != role:
                continue
            m = idx == i
            if role == "keep":
                layer[m] = img[m]
            else:
                ref = max(1.0, float(np.dot(c["rgb"], [0.299, 0.587, 0.114])))
                shade = np.clip(lum[m] / ref, 0, 1) * 255
                layer[m, 0] = layer[m, 1] = layer[m, 2] = shade
                layer[m, 3] = img[m, 3]
        out.append(Image.fromarray(layer.round().astype(np.uint8), "RGBA"))
    return out


def render_game_colours(layers, roles, colour1, colour2, size=256):
    """Preview of split layers as the game would draw them with two chosen colours."""
    from PIL import Image
    canvas = Image.new("RGBA", layers[0].size, (0, 0, 0, 0))
    for layer, role in zip(layers, roles):
        if role != "keep":
            c = colour1 if role == "colour1" else colour2
            r, g, b, a = layer.split()
            layer = Image.merge("RGBA", (r.point(lambda v, k=c[0]: v * k // 255), g.point(lambda v, k=c[1]: v * k // 255),
                                         b.point(lambda v, k=c[2]: v * k // 255), a))
        canvas.alpha_composite(layer)
    return canvas.resize((size, size), Image.LANCZOS)
