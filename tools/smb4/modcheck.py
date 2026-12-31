"""smb4mm check: is a mod package valid AND safe to share?

Errors (not shareable):
  - mod.json invalid (same rules as install: smb4mm.load_mod)
  - a file type outside the allowlist (the one program taken: the "stains" op's add-on, see addonop.DLLS), or a file carrying game data (Phyre cluster, Wwise bank, SQLite save)
  - personal data in text files (a Windows user folder path, a Steam ID)
  - a texture/sound that copies the game's own (>= 50% of pixels identical to the original it replaces, an overlay
    whose opaque pixels are mostly the game's own, or a WAV that contains the original sound (correlation >= 0.25),
    or a mesh OBJ whose vertices are mostly the original mesh's own).
    Use "edit" steps instead: they rebuild the result from the player's own install.
  - ops that are personal-use only: "cluster" (ships a game cluster), "logo" (research only, crashes the game)
Warnings: unreferenced files, e-mail addresses, very large files, checks skipped because the game wasn't found.
"""
import json
import os
import re

from . import edits
from .modmgr import ModError, load_mod, parse_index

ALLOWED = {".json", ".png", ".wav", ".md", ".txt", ".obj"}
SAME_VERTS = 0.5    # mesh op: an OBJ whose vertices are mostly the game mesh's own (within 1 mm) is a copy
DOCS = re.compile(r"^(readme|license|licence|changelog|credits|preview)", re.I)
GAME_MAGIC = {b"RYHP": "a Phyre cluster (game data)", b"BKHD": "a Wwise sound bank (game data)",
              b"SQLite format 3": "a save/database file"}
PERSONAL = [(re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"']+", re.I), "a Windows user folder path"),
            (re.compile(r"\b7656119\d{10}\b"), "a Steam ID")]
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
SAME_PIXELS = 0.5
SAME_SOUND = 0.25   # bat test 2026-11-27: own synth <= 0.05, mixes containing the game hit 0.30-0.84


class Report:
    def __init__(self):
        self.errors, self.warnings, self.notes = [], [], []

    @property
    def shareable(self):
        return not self.errors

    def lines(self):
        out = [f"ERROR   {e}" for e in self.errors] + [f"warning {w}" for w in self.warnings]
        out += [f"note    {n}" for n in self.notes]
        out.append("SHAREABLE" if self.shareable else f"NOT SHAREABLE ({len(self.errors)} problem(s))")
        return out


def _files(folder):
    for d, _, fs in os.walk(folder):
        for f in fs:
            p = os.path.join(d, f)
            yield os.path.relpath(p, folder).replace("\\", "/"), p


def check(folder, manager=None):
    """manager: a modmgr.Manager for reading the player's originals (None = skip the copy checks)."""
    r = Report()
    try:
        m = load_mod(folder)
    except ModError as e:
        r.errors.append(f"mod.json: {e}")
        return r
    used, program = {"mod.json"}, {op["file"] for op in m["ops"] if op["op"] == "stains"}      # load_mod knows that very file
    for op in m["ops"]:
        for k in ("png", "wav", "file", "obj", "lightmap_uv", "direct", "ao"):
            if k in op:
                used.add(op[k].replace("\\", "/"))
        used.update(f.replace("\\", "/") for f in edits.files_of(op.get("edit", [])))
        used.update(l["png"].replace("\\", "/") for l in op.get("layers", []) if isinstance(l, dict) and "png" in l)
        used.update(l.replace("\\", "/") for l in op.get("layers", []) if isinstance(l, str))   # logo_component
    for rel, p in _files(folder):
        ext = os.path.splitext(rel)[1].lower()
        head = open(p, "rb").read(64)
        what = next((v for k, v in GAME_MAGIC.items() if head.startswith(k) or k in head[:16]), None)
        if ext not in ALLOWED and rel not in program:
            r.errors.append(f"{rel}: file type {ext or '(none)'} is not allowed in a mod ({', '.join(sorted(ALLOWED))})")
        if what:
            r.errors.append(f"{rel}: looks like {what}")
        if os.path.getsize(p) > 32 << 20:
            r.warnings.append(f"{rel}: {os.path.getsize(p) >> 20} MB is very large")
        if rel not in used and not DOCS.match(os.path.basename(rel)):
            r.warnings.append(f"{rel}: not used by any op")
        if ext in (".json", ".md", ".txt", ".obj"):
            t = open(p, encoding="utf-8", errors="replace").read()
            for rx, label in PERSONAL:
                for hit in rx.findall(t):
                    r.errors.append(f"{rel}: contains {label} ({hit[:40]})")
            if EMAIL.search(t):
                r.warnings.append(f"{rel}: contains an e-mail address (fine if you meant to publish it)")
    for i, op in enumerate(m["ops"]):
        if op["op"] == "cluster":
            r.errors.append(f"op {i} (cluster): ships a whole game cluster: personal use only, not shareable")
        if op["op"] == "logo":
            r.errors.append(f"op {i} (logo): research only (new logo components crash the game)")
    if manager is None:
        r.warnings.append("game not checked: copies of the game's own textures/sounds were not looked for")
    else:
        _copy_checks(m, folder, manager, r)
    return r


def _copy_checks(m, folder, mm, r):
    import numpy as np
    import phyretex
    from PIL import Image
    cache = {}
    for i, op in enumerate(m["ops"]):
        try:
            if op["op"] == "logo_slot":
                from .modmgr import LOGO_ARCHIVE, logo_slot_asset
                op = dict(op, archive=LOGO_ARCHIVE, asset=logo_slot_asset(op["slot"]))
                orig = phyretex.to_image(_orig_texture(mm, op, cache)).transpose(Image.FLIP_TOP_BOTTOM)
                s = edits.similarity(Image.open(os.path.join(folder, op["png"])), orig)
                if s >= SAME_PIXELS:
                    r.errors.append(f"op {i}: {op['png']} is {s:.0%} identical to the game's own logo in slot {op['slot']}")
                continue
            if op["op"] == "texture_add":   # a new picture must not be a copy of its template (a game texture)
                op = dict(op, asset=op["template"])
            if op["op"] in ("texture", "loose", "texture_add", "team_picture"):
                orig = phyretex.to_image(_orig_texture(mm, op, cache))
                if "png" in op:
                    s = edits.similarity(Image.open(os.path.join(folder, op["png"])), orig)
                    if s >= SAME_PIXELS:
                        r.errors.append(f"op {i}: {op['png']} is {s:.0%} identical to the game's own texture; ship only "
                                        f"your own art and use \"edit\" steps (overlay/mask) to combine it with the original")
                for st in op.get("edit", []):
                    if "overlay" in st:
                        o = np.asarray(Image.open(os.path.join(folder, st["overlay"])).convert("RGBA"), np.int16)
                        g = np.asarray(orig.convert("RGBA").resize((o.shape[1], o.shape[0])), np.int16)
                        opaque = o[..., 3] > 200
                        if opaque.mean() > 0.05:
                            same = (np.abs(o[..., :3] - g[..., :3]) <= 3).all(-1)[opaque].mean()
                            if same >= SAME_PIXELS:
                                r.errors.append(f"op {i}: overlay {st['overlay']} is {same:.0%} the game's own pixels")
            elif op["op"] == "mesh":
                s = _mesh_copy_share(mm, op, folder, cache)
                if s >= SAME_VERTS:
                    r.errors.append(f"op {i}: {op['obj']} is {s:.0%} the game's own {op['mesh']} vertices; ship only "
                                    f"your own geometry")
            elif op["op"] == "lightmap":
                for k, s in _lightmap_copy_share(mm, op, folder, cache).items():
                    if s >= SAME_PIXELS:
                        r.errors.append(f"op {i}: {op[k]} is {s:.0%} the game's own {k} lightmap of {op['mesh']}; "
                                        f"ship only your own bake")
            elif op["op"] in ("wwise", "stream"):
                srcs = [op["wav"]] if "wav" in op else [s["mix"] for s in op["edit"] if "mix" in s]
                if not srcs:
                    continue
                if op["op"] == "stream":
                    x, sr = edits.decode_wem(mm.original_readonly(f"audio/wwise/{int(op['media'])}.wem"))
                else:
                    x, sr = _orig_sound(mm, op, cache)
                for w in srcs:
                    y, ysr = edits.read_wav(os.path.join(folder, w))
                    c = _corr(x, sr, y, ysr)
                    if c >= SAME_SOUND:
                        r.errors.append(f"op {i}: {w} contains the game's own sound (correlation {c:.2f}); ship only "
                                        f"your own sound and use \"edit\" steps (mix/gain/filters) on the original")
        except edits.EditError as e:
            r.warnings.append(f"op {i}: copy check skipped ({e})")
        except (OSError, ValueError, KeyError) as e:
            r.warnings.append(f"op {i}: copy check skipped (original not readable: {e})")


def _mesh_copy_share(mm, op, folder, cache):
    """Share of the OBJ's vertices that sit (within 1 mm) on a vertex of the original mesh."""
    import numpy as np
    from . import stadiumvis as SV
    V = SV.Visual(_orig_asset(mm, op["archive"], op["asset"], cache))
    W, _ = V.world(V.find_mesh(op["mesh"]))
    P = SV.read_obj(os.path.join(folder, op["obj"])).P
    if len(P) < 8:
        return 0.0
    d = np.min(np.linalg.norm(P[:, None, :] - W[None, :, :], axis=2), axis=1) if len(P) * len(W) < 4e7 else         np.array([np.min(np.linalg.norm(W - p, axis=1)) for p in P])
    return float((d < 1e-3).mean())


def _lightmap_copy_share(mm, op, folder, cache):
    """Per shipped lightmap PNG: share of the original's lit texels it reproduces (within 2 %)."""
    import numpy as np
    from . import bc6h, lightmap as LMP
    from . import stadiumvis as SV
    b = _orig_asset(mm, op["archive"], op["asset"], cache)
    found = LMP.find_lightmaps(b, LMP.lightmap_id(b, op["mesh"]))
    out = {}
    for k in ("direct", "ao"):
        t = found.get(k)
        if k not in op or t is None:
            continue
        a = LMP.from_blender_rows(LMP.read_png(os.path.join(folder, op[k])))
        top = b[t["off"]:t["off"] + SV.chain_size(t["fmt"], t["w"], t["h"], 1)]
        if k == "direct":
            g = bc6h.decode(top, t["w"], t["h"]).mean(-1)
            a = a[..., :3].mean(-1) * float(op.get("direct_scale", 1.0))
        else:
            g = LMP.bc4_decode_chain(top, t["w"], t["h"], 1)[0]
            a = a[..., 0]
        if a.shape != g.shape:
            continue
        if float(a.std()) <= 0.01 * max(float(np.abs(a).mean()), 1e-6):
            out[k] = 0.0                     # one plain value everywhere (own flat lighting): no detail copied
            continue
        lit = g > 0.02 * max(float(g.max()), 1e-9)
        out[k] = float((np.abs(a - g)[lit] <= 0.02 * np.maximum(g[lit], 1e-3) + 1 / 255).mean()) if lit.any() else 0.0
    return out


def _orig_asset(mm, a, asset, cache):
    import mtarchive
    if a not in cache:
        names = parse_index(mm.original_readonly(f"{a}.mt.index"))
        import zlib
        d = zlib.decompressobj(-15)
        blob = b"".join(d.decompress(open(mm.game(n), "rb").read()) for n in names) + d.flush()
        cache[a] = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob)}, blob
    where, blob = cache[a]
    o, n = where[asset]
    return blob[o:o + n]


def _orig_texture(mm, op, cache):
    import mtarchive
    import phyretex
    if op["op"] in ("loose", "team_picture"):
        return phyretex.parse(phyretex.inflate(mm.original_readonly(op["path"])))
    a = op["archive"]
    if a not in cache:
        names = parse_index(mm.original_readonly(f"{a}.mt.index"))
        import zlib
        d = zlib.decompressobj(-15)
        blob = b"".join(d.decompress(open(mm.game(n), "rb").read()) for n in names) + d.flush()
        cache[a] = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob)}, blob
    where, blob = cache[a]
    o, n = where[op["asset"]]
    return phyretex.parse(blob[o:o + n])


def _orig_sound(mm, op, cache):
    import wwbank
    k = ("bank", op["bank"])
    if k not in cache:
        cache[k] = wwbank.parse(mm.original_readonly(op["bank"]))
    return edits.decode_wem(wwbank.media(cache[k], int(op["media"])))


def _corr(x, sr, y, ysr):
    import numpy as np
    a = x.mean(1)
    b = edits._match(y, ysr, 1, sr)[:, 0]
    n = min(len(a), len(b))
    if n < 64:
        return 0.0
    a, b = a[:n] - a[:n].mean(), b[:n] - b[:n].mean()
    den = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return abs(float((a * b).sum()) / den) if den > 0 else 0.0
