"""Texture Tool stickers: our own pictures fitted for the park's sticker template (see the stickers design spec)."""
import site, sys
sys.path.append(site.getusersitepackages())
import numpy as np  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402

WHITE_CAP = 0.6      # max channel as a share of 255; T8 night at Motor Yard: 0.8 clipped (day max 235, night grass x1.33-2.04)
PAINT_ALPHA = 0.85   # 'painted on the grass': the grass shows through a little


def _paint(im, seed=1):
    """The lab builders' paint look (make_lab_sticker_test.paint): ragged soft edge + faint streaks, colours spread
    outwards (no dark fringe). Streak depth 0.04 instead of the lab's 0.12 so the inside stays within 10 of
    PAINT_ALPHA; the lab packages keep their own copy."""
    rng = np.random.default_rng(seed)
    w, h = im.size
    a = np.asarray(im.getchannel('A').filter(ImageFilter.GaussianBlur(w * 0.006)), np.float32) / 255
    noise = np.asarray(Image.fromarray((rng.random((h // 8, w // 8)) * 255).astype(np.uint8)).resize(
        (w, h), Image.BICUBIC), np.float32) / 255
    a = np.clip((a - 0.5) * 2.2 + (noise - 0.5) * 0.9 + 0.5, 0, 1)
    streak = np.asarray(Image.fromarray((rng.random((h, w // 4)) * 255).astype(np.uint8)).resize(
        (w, h), Image.BILINEAR), np.float32) / 255
    a *= PAINT_ALPHA - 0.04 * streak
    a0 = np.asarray(im.getchannel('A'), np.float32)[..., None] / 255
    rgb0 = np.asarray(im.convert('RGB'), np.float32)
    blur = lambda x: np.asarray(Image.fromarray(x.astype(np.uint8)).filter(ImageFilter.GaussianBlur(w * 0.01)), np.float32)
    rgb = blur(rgb0 * a0) / np.maximum(blur(a0[..., 0] * 255)[..., None] / 255, 1e-3)
    rgb = np.where(a0 > 0.99, rgb0, np.clip(rgb, 0, 255))
    out = Image.fromarray(rgb.astype(np.uint8), 'RGB')
    out.putalpha(Image.fromarray((a * 255).astype(np.uint8)))
    return out


def prepare_picture(img, paint, size=1024, white_cap=WHITE_CAP, aspect=1):
    """RGBA size x size: the picture fitted centred (aspect kept, see-through kept), colours scaled down so no
    channel exceeds white_cap*255 (hue kept), and optionally the paint look. Deterministic. aspect = width / height
    of the quad the square is stretched over (wall stickers: the panel): the picture is squeezed so it keeps its
    own shape there (1 = field stickers, square quads unless the player stretches them)."""
    img = img.convert('RGBA')
    if aspect == 1:
        k = size / max(img.size)
        dims = (max(1, round(img.width * k)), max(1, round(img.height * k)))
    else:
        p = img.width / img.height
        dims = (size, max(1, round(size * aspect / p))) if p >= aspect else (max(1, round(size * p / aspect)), size)
    img = img.resize(dims, Image.LANCZOS)
    out = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    out.paste(img, ((size - img.width) // 2, (size - img.height) // 2))
    a = np.asarray(out, np.float32)
    cap = round(255 * white_cap)
    a[..., :3] *= np.minimum(1, cap / np.maximum(a[..., :3].max(axis=2, keepdims=True), 1))
    out = Image.fromarray(np.floor(a + 0.5).clip(0, 255).astype(np.uint8), 'RGBA')
    return _paint(out) if paint else out


# ---- placement and field checks (spec: field stickers lie 3 cm above the top grass shell) ----
import math, os  # noqa: E402
from collections import namedtuple  # noqa: E402

FIELD_SPAN = (-30.0, 120.0)           # every field texture spans these metres in x and y (planar UVs)
Z_ABOVE = 0.03                        # a field sticker lies this far above the top grass shell
_DECALS = {"HomeBaseDecal": "home plate", "Bases": "a base", "PitchingRubberDecal": "the pitching rubber"}
_GRASS, _DIRT = (62, 118, 52), (150, 110, 70)
Transform = namedtuple("Transform", "scale x0 y0")      # map pixel = (metre - origin) * scale; origin = field_map's -30 m


def to_px(t, x, y):
    return (x - t.x0) * t.scale, (y - t.y0) * t.scale


def to_m(t, px, py):
    return px / t.scale + t.x0, py / t.scale + t.y0


def _park_no(park):
    return int(str(park).lower().replace("stadium", "")[:2]) if not isinstance(park, int) else park


def field_quad(st, z=0.09):
    """4 corners (4,3) in game metres, counter-clockwise from above, starting at the picture's bottom-left. (x, y) is
    the centre; the picture's top points along (cos(45+turn), sin(45+turn)): turn 0 = towards CF, turn counter-
    clockwise seen from above. z default = the Motor Yard / Peril Point value (field_z reads it per park)."""
    a = math.radians(45.0 + float(st.get("turn", 0.0)))
    up = np.array([math.cos(a), math.sin(a)])
    rt = np.array([up[1], -up[0]])
    c = np.array([float(st["x"]), float(st["y"])])
    w, h = st["w"] / 2, st["h"] / 2
    pts = [c - rt * w - up * h, c + rt * w - up * h, c + rt * w + up * h, c - rt * w + up * h]
    return np.array([[p[0], p[1], z] for p in pts])


def _components(p, T):
    """Groups of touching triangles (vertices merged by position to 1 cm, union-find): [(vertex indices)]."""
    _, vid = np.unique(np.round(p / 0.01).astype(np.int64), axis=0, return_inverse=True)
    vid = vid.reshape(-1)
    parent = list(range(int(vid.max()) + 1))

    def root(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    for a, b, c in vid[T]:
        parent[root(b)] = root(a)
        parent[root(c)] = root(a)
    groups = {}
    for v in np.unique(T):
        groups.setdefault(root(int(vid[v])), []).append(int(v))
    return list(groups.values())


def original_index(assets):
    """index argument for the readers below: archive -> smb4mm's backup of its .mt.index while a mod smb4mm applied is
    in the game folder (else the game's own), so stickers are always placed on the park as the game ships it."""
    from .texturetool import _orig
    return lambda a: _orig(assets, a + ".mt.index") if os.path.exists(os.path.join(assets, a + ".mt.index")) else None


def _index_key(names, index):
    """Part of a cache key: which .mt.index files are read (and their size/time)."""
    import hashlib
    h = hashlib.sha1()
    for a in names:
        f = index(a) if index else None
        st = os.stat(f) if f and os.path.exists(f) else None
        h.update(f"{a}|{f}|{st and st.st_size}|{st and st.st_mtime_ns}".encode())
    return h.hexdigest()[:8]


def _park_data(n, assets, cache_dir, index=None):
    """{"mask": uint8 (H,W) 255 = grass (row = y, column = x over FIELD_SPAN), "top": top grass shell z,
    "boxes": [(name, xmin, ymin, xmax, ymax)]} read from the install (index: see original_index), cached per park
    (and per archive change)."""
    from . import park3d
    import mtarchive, phyretex
    key = park3d.cache_key(n, assets) + _index_key(park3d.archives(n), index)
    path = os.path.join(cache_dir, f"stickers-Stadium{n:02d}-{key}.npz")
    if os.path.exists(path):
        with np.load(path) as z:
            return {"mask": z["mask"], "top": float(z["top"]), "boxes": [(str(nm), *map(float, b)) for nm, b in zip(z["names"], z["boxes"])]}
    park = f"Stadium{n:02d}"
    blob = mtarchive.inflate_archive(park, assets, index(park) if index else None)
    hit = [(o, k) for o, k, nm in mtarchive.clusters(blob) if nm.endswith("FieldDirt/AlbedoMult_ALBA.png")]
    if not hit:
        raise ValueError(f"{park} has no field dirt mask: no stickers there")
    o, k = hit[0]
    mask = 255 - np.asarray(phyretex.to_image(phyretex.parse(bytes(blob[o:o + k]))).convert("RGBA"))[..., 3]
    del blob
    grass, boxes = [], []
    for name, _t, _f, p, _uv, T, *_ in park3d.segments(n, assets, only={"FieldGrass", *_DECALS},
                                                              index=index):
        q = np.c_[p[:, 0], -p[:, 2], p[:, 1]]             # back to the game frame (x, y, z up)
        if name == "FieldGrass":
            grass.append(q)
        else:
            for g in _components(q, T):
                lo, hi = q[g].min(0), q[g].max(0)
                boxes.append((name, lo[0], lo[1], hi[0], hi[1]))
    if not grass:
        raise ValueError(f"{park} has no FieldGrass mesh: no stickers there")
    g = np.vstack(grass)
    top = float(g[np.hypot(g[:, 0], g[:, 1]) > 30, 2].max())      # outfield only: the mound rises above the shells
    os.makedirs(cache_dir, exist_ok=True)
    for f in os.listdir(cache_dir):
        if f.startswith(f"stickers-Stadium{n:02d}-") and f.endswith(".npz"):
            os.remove(os.path.join(cache_dir, f))
    np.savez_compressed(path, mask=mask, top=top, names=np.array([b[0] for b in boxes], dtype=str),
                        boxes=np.array([b[1:] for b in boxes], float).reshape(-1, 4))
    return {"mask": mask, "top": top, "boxes": boxes}


def field_z(park, assets, cache_dir, index=None):
    """Height of a field sticker at this park: top grass shell + 3 cm."""
    return round(_park_data(_park_no(park), assets, cache_dir, index)["top"] + Z_ABOVE, 4)


def field_map(park, assets, cache_dir, size=1024, index=None):
    """(PIL RGB image, Transform): the field seen from above, grass green and everything else brown, one pixel row
    per y and column per x over FIELD_SPAN (so x grows right, y grows down on the picture)."""
    m = _park_data(_park_no(park), assets, cache_dir, index)["mask"]
    g = np.asarray(Image.fromarray(m).resize((size, size), Image.BILINEAR)) > 127
    rgb = np.where(g[..., None], np.array(_GRASS, np.uint8), np.array(_DIRT, np.uint8))
    return Image.fromarray(rgb.astype(np.uint8), "RGB"), Transform(size / (FIELD_SPAN[1] - FIELD_SPAN[0]), FIELD_SPAN[0], FIELD_SPAN[0])


def _overlaps(q, box, pad=0.1):
    """Does the convex quad q (4,2) overlap the axis-aligned box (separating axis test)?"""
    bx = np.array([[box[0] - pad, box[1] - pad], [box[2] + pad, box[1] - pad], [box[2] + pad, box[3] + pad], [box[0] - pad, box[3] + pad]])
    for poly in (q, bx):
        for i in range(4):
            e = poly[(i + 1) % 4] - poly[i]
            ax = np.array([-e[1], e[0]])
            pa, pb = q @ ax, bx @ ax
            if pa.max() < pb.min() or pb.max() < pa.min():
                return False
    return True


def check_field_spot(park, st, assets, cache_dir, index=None):
    """None when the sticker may go there, else a plain reason: every one of 9 points (corners, edge middles, centre)
    must be on grass, and the picture must not cover home plate, a base or the pitching rubber."""
    d = _park_data(_park_no(park), assets, cache_dir, index)
    q = field_quad(st)[:, :2]
    pts = [*q, *((q[i] + q[(i + 1) % 4]) / 2 for i in range(4)), q.mean(0)]
    for name, *box in d["boxes"]:
        if _overlaps(q, box):
            return f"The sticker would cover {_DECALS[name]}."
    m = d["mask"]
    s = m.shape[0] / (FIELD_SPAN[1] - FIELD_SPAN[0])
    for x, y in pts:
        c, r = int((x - FIELD_SPAN[0]) * s), int((y - FIELD_SPAN[0]) * s)
        if not (0 <= c < m.shape[1] and 0 <= r < m.shape[0]) or m[r, c] < 128:
            return "The sticker has to lie on grass: part of it is off the grass or outside the field."
    return None


# ---- ops writer (the recipes of mods/packages/make_lab_sticker_peril.py and make_lab_sticker_test.py) ----
import re  # noqa: E402

MAX_STICKERS = 16                     # per park per pack (spec)
WALL_GAP = 0.03                       # a wall sticker stands this far in front of the wall
GRASS = "FieldGrass"                  # field stickers are lit like this mesh
FIELD_TEMPLATE = "HomeBaseDecal"      # see-through decal; its picture (the park's own) is the texture template
MATTE_TEMPLATES = ("assets/maps/stadiums/Glass/Glass_WindowsSurface_RGH.png",)   # proven; else any BC4 _RGH
STICKER_RX = re.compile(r"[A-Za-z0-9_]+_Sticker\d+")
_DAE = "assets/scenes/baseball/{0}/export/{0}.DAE"
_PLV = "assets/LevelEditor/baseball/Levels/{}.plv"


class StickerError(ValueError):
    """A sticker that can't go where it was asked (plain message for the player)."""


def names(pack_id, n):
    """(mesh, texture asset) of sticker n of a pack: '<packid>_Sticker<n>' (mesh names allow only letters, digits, _)
    and 'assets/maps/stadiums/_Mods/<packid>_<n>_ALBA.png'."""
    return (re.sub(r"[^A-Za-z0-9_]", "_", pack_id) + f"_Sticker{int(n)}",
            f"assets/maps/stadiums/_Mods/{pack_id}_{int(n)}_ALBA.png")


def tint_for(day_light, level_light, level):
    """Grey tint for a sticker in one level from the baked light at its spot (mean RGB, linear). Rule from ST4/ST5:
    a spot already shaded in the day level brightens like the game's chalk in the evening -> 0.35 there; spots in the
    day sun follow the grass by themselves; night: 1.0 (the whites cap handles glare). Calibrated in game later."""
    if level == "evening" and day_light < 0.1:
        return 0.35
    return 1.0


def _quad_obj(path, corners, note):
    """make_lab_sticker_test.quad_obj: 4 game-frame corners, counter-clockwise seen from the front, starting at the
    picture's bottom-left; UV (0,0) = the picture's top-left (texture row = v); OBJ is Y up (x, z, -y)."""
    uv = [(0, 1), (1, 1), (1, 0), (0, 0)]
    with open(path, "w") as f:
        f.write(f"# {note}; game frame x=RF line, y=LF line, z up; OBJ Y up (v x z -y)\n")
        for x, y, z in corners:
            f.write("v %.4f %.4f %.4f\n" % (x, z, -y))
        for u, v in uv:
            f.write("vt %.4f %.4f\n" % (u, v))
        f.write("f 1/1 2/2 3/3 4/4\n")


def _plight0(plv):
    """PLight 0 of a level: (intensity, unit direction to the light, game frame) (layout as lab/stadium/t5/lights.py)."""
    import struct
    from .cluster import Cluster
    from . import fixups as F
    c = Cluster(plv)
    L, wm = c.list_of("PLight"), c.list_of("PWorldMatrix")
    m = [f["target"] for f in F.decode(c, "pointer")[L.index] if f.get("object") == 0 and f.get("user") is None
         and f["list"] == wm.index]
    inten = struct.unpack_from("<f", plv, L.objects + 31)[0]
    if not m:
        return inten, np.array([0.0, 0.0, 1.0])
    f = struct.unpack_from("<12f", plv, wm.objects + 48 * m[0])
    d = np.array([f[4], f[5], f[6]])
    return inten, d / max(np.linalg.norm(d), 1e-9)


def level_kinds(plvs):
    """{letter: 'day' | 'evening' | 'night'} from each level's PLight 0 (the sun): no light or a light straight
    overhead = night (05B, 21B); of the others, the highest sun = day, the rest evening (05A 40 deg / 05C 25 deg,
    21A 61 deg / 21C 30 deg). shortcut: a rule from 2 parks (ST4/ST5), check others in game when toning matters."""
    sun = {}
    for lv, plv in plvs.items():
        inten, d = _plight0(plv)
        if inten > 0.05 and d[2] < 0.99:
            sun[lv] = d[2]
    day = max(sun, key=sun.get) if sun else None
    return {lv: "night" if lv not in sun else "day" if lv == day else "evening" for lv in plvs}


def _clusters(blob, want):
    """{asset: bytes} of the named clusters of an inflated archive."""
    import mtarchive
    return {nm: bytes(blob[o:o + n]) for o, n, nm in mtarchive.clusters(blob) if nm in want}


def _level_letters(park, assets):
    import mtarchive
    return sorted(a[-1] for a in mtarchive.archive_names(assets) if len(a) == len(park) + 1 and a.startswith(park)
                  and a[-1].isalpha())


def _baked(plv, mesh, uv):
    """Mean of the mesh instance's BakedDirect texels (RGB mean, mip 0) at the lightmap UVs uv (k, 2)."""
    from . import lightmap as LMP, bc6h
    t = LMP.find_lightmaps(plv, LMP.lightmap_id(plv, mesh))["direct"]
    if t is None:
        return None
    w, h = t["w"], t["h"]
    out = []
    for u, v in uv:
        x, y = min(max(int(u * w), 0), w - 1), min(max(int(v * h), 0), h - 1)
        b = (y // 4) * (-(-w // 4)) + x // 4
        blk = bc6h.decode_blocks(plv[t["off"] + 16 * b:t["off"] + 16 * b + 16])[0].reshape(4, 4, 3)
        out.append(float(blk[y % 4, x % 4].mean()))
    return float(np.mean(out))


def _matte(blob):
    """The texture template for the all-white roughness map: a proven one, else any BC4 roughness map of the park."""
    import mtarchive, phyretex
    have = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob) if nm.endswith("_RGH.png") and "/_Mods/" not in nm}
    for t in MATTE_TEMPLATES:
        if t in have:
            o, n = have[t]
            return t, phyretex.parse(bytes(blob[o:o + n]))
    for nm in sorted(have):
        o, n = have[nm]
        t = phyretex.parse(bytes(blob[o:o + n]))
        if t["format"].startswith("BC4") and t["width"] <= 512:
            return nm, t
    raise StickerError("the park has no roughness picture to copy for the matte map")


def park_setup(park, assets, index=None):
    """What the ops of stickers at a park need, read from the install: texture template (the park's HomeBaseDecal
    picture), matte template + size, segment count of the template, level letters and kinds, the field grass's
    lightmap UV plane (u, v = a x + b y + c, fitted on the flat shells; shortcut: atlas offsets taken as (0, 0, 1, 1),
    as on every Stadium05 instance), its top shell height and each level's level cluster. index: see original_index
    (the Texture Tool passes it: stock park data even while a stadium mod is applied)."""
    import mtarchive
    from .parkexport import Materials
    from . import stadiumvis as SV
    n = _park_no(park)
    park = f"Stadium{n:02d}"
    dae = _DAE.format(park)
    ix = index or (lambda a: None)
    blob = mtarchive.inflate_archive(park, assets, ix(park))
    matte, mt = _matte(blob)
    d = _clusters(blob, {dae})
    del blob
    if dae not in d:
        raise StickerError(f"{park} has no park model {dae}")
    V = SV.Visual(d[dae])
    try:
        mk, gk = V.find_mesh(FIELD_TEMPLATE), V.find_mesh(GRASS)
    except KeyError as e:
        raise StickerError(f"{park} has no {e.args[0] if e.args else 'field piece'}: no field stickers there") from None
    segs = len(V.segments(mk))
    R, t = V.matrix(V.instances_of(gk)[0])
    P, U = [], []
    for sg in V.segments(gk):
        st, _ = V.read(sg)
        P.append(st[("Vertex", 0)][:, :3] @ R.T + t)
        U.append(st[("ST", 2)][:, :2])
    P, U = np.vstack(P), np.vstack(U)
    flat = P[:, 2] < 0.07
    X = np.c_[P[flat, :2], np.ones(flat.sum())]
    plane = np.linalg.lstsq(X, U[flat], rcond=None)[0]                  # (3, 2)
    top = float(P[np.hypot(P[:, 0], P[:, 1]) > 30, 2].max())             # as _park_data: the mound rises above
    letters = _level_letters(park, assets)
    plvs = {}
    for lv in letters:
        p = _PLV.format(park + lv)
        plvs.update({lv: c for c in _clusters(mtarchive.inflate_archive(park + lv, assets, ix(park + lv)), {p}).values()})
    tex = None
    if "A" in plvs:
        M = Materials(plvs["A"])
        for i, a, _ in M.instances():
            if a and a.endswith(f"#{FIELD_TEMPLATE}-mesh"):
                tex = next((x for x in M.albedos(i) if x and x.endswith("_ALBA.png")), None)
    if tex is None:
        raise StickerError(f"{park}: the {FIELD_TEMPLATE} picture was not found (no sticker template)")
    return dict(park=park, n=n, dae=dae, template_tex=tex, matte=matte, matte_size=(mt["width"], mt["height"]),
                template_segments=segs, top=top, letters=letters, kinds=level_kinds(plvs), plane=plane, plvs=plvs)


def sticker_ops(pack_id, park, stickers, out_dir, assets, setup=None, index=None):
    """smb4mm ops for a pack's stickers at one park; writes tex/<packid>_<n>.png, geo/<packid>_<n>.obj (field) and
    tex/<packid>_matte_rgh.png into out_dir. Field records {"n", "kind": "field", "picture", "paint", "x", "y", "w",
    "h", "turn"} (x, y = centre, game metres); wall records {"n", "kind": "wall", "picture", "texture", "panel",
    "place"[, "spot"]} become one sticker_wall op (smb4mm builds those from the player's install at apply time).
    Order as make_lab_sticker_peril.py: matte texture_add, then per sticker texture_add, mesh_add (.DAE), mesh,
    mesh_hide (the template's other segments), and per level mesh_add (+ tint) and mesh_bounds."""
    if len(stickers) > MAX_STICKERS:
        raise StickerError(f"at most {MAX_STICKERS} stickers per park in one pack")
    field = [st for st in stickers if st.get("kind", "field") == "field"]
    s = setup or (park_setup(park, assets, index) if field else None)         # wall stickers read the park at apply time
    P = f"Stadium{_park_no(park):02d}"
    dae = _DAE.format(P)
    for sub in ("tex", "geo"):
        os.makedirs(os.path.join(out_dir, sub), exist_ok=True)
    ops, z = [], None
    matte = f"assets/maps/stadiums/_Mods/{pack_id}_Matte_RGH.png"
    if field:
        Image.new("L", s["matte_size"], 255).save(os.path.join(out_dir, "tex", f"{pack_id}_matte_rgh.png"))
        ops.append(dict(op="texture_add", archive=P, asset=matte, template=s["matte"],
                        png=f"tex/{pack_id}_matte_rgh.png"))
        z = round(s["top"] + Z_ABOVE, 4)
    for st in stickers:
        mesh, asset = names(pack_id, st["n"])
        png = f"tex/{pack_id}_{int(st['n'])}.png"
        wall = st.get("kind", "field") == "wall"
        asp = 1
        if wall:                                     # the square picture is stretched over the panel: keep its shape
            spots = wall_spots(park, st["texture"], st["panel"], int(st["place"]), assets, index)
            if not 0 <= int(st.get("spot", 0)) < len(spots):
                raise StickerError(f"{P}: panel {st['panel']} shows {len(spots)} times on place {int(st['place']) + 1}"
                                   f" of the wall, there is no spot {int(st.get('spot', 0)) + 1}")
            asp = quad_aspect(spots[int(st.get("spot", 0))]["quad"])
        pic = prepare_picture(Image.open(st["picture"]), bool(st.get("paint")), aspect=asp)
        pic.save(os.path.join(out_dir, png))
        if wall:
            ops.append(dict(op="sticker_wall", stadium=P, mesh=mesh, texture=st["texture"], panel=st["panel"],
                            place=int(st["place"]), **({"spot": int(st["spot"])} if st.get("spot") else {}),
                            picture=png))
            continue
        obj = f"geo/{pack_id}_{int(st['n'])}.obj"
        q = field_quad(st, z)
        _quad_obj(os.path.join(out_dir, obj), q, f"{mesh}: {st['w']} x {st['h']} m at ({st['x']}, {st['y']}), "
                                                 f"turn {st.get('turn', 0)}")
        lf = dict(light_from=GRASS)
        ops.append(dict(op="texture_add", archive=P, asset=asset, template=s["template_tex"], png=png))
        ops.append(dict(op="mesh_add", archive=P, asset=dae, template=FIELD_TEMPLATE, mesh=mesh, **lf))
        ops.append(dict(op="mesh", archive=P, asset=dae, mesh=mesh, segment=0, obj=obj, grow_bounds=True, max_edge=1,
                        bake="chart", **lf))
        if s["template_segments"] > 1:
            ops.append(dict(op="mesh_hide", archive=P, asset=dae, mesh=mesh,
                            segment=list(range(1, s["template_segments"]))))
        pts = np.vstack([q[:, :2], q[:, :2].mean(0)])
        uv = np.c_[pts, np.ones(len(pts))] @ s["plane"]
        light = {lv: _baked(plv, GRASS, uv) for lv, plv in s["plvs"].items()}
        day = next((light[lv] for lv, k in s["kinds"].items() if k == "day"), None)
        for lv in s["letters"]:
            arch, plv = P + lv, _PLV.format(P + lv)
            tn = 1.0 if day is None or light.get(lv) is None else tint_for(day, light[lv], s["kinds"][lv])
            more = {} if tn == 1.0 else {"tint": [tn, tn, tn]}
            ops.append(dict(op="mesh_add", archive=arch, asset=plv, template=FIELD_TEMPLATE, mesh=mesh, albedo=asset,
                            plain=True, maps={"_RGH.png": matte}, **lf, **more))
            ops.append(dict(op="mesh_bounds", archive=arch, asset=plv, mesh=mesh, obj=obj))
    return ops


# ---- wall stickers ("Only this spot"): built at apply time from the player's own install ----
def panel_box(texture, panel):
    """(x, y, w, h) upright pixels and (W, H) of a wall picture's panel (tools/smb4/texmaps/<name>.json)."""
    from .texturetool import panel_map
    m = panel_map({"asset": texture})
    if m is None:
        raise StickerError(f"no panel map for the wall picture {os.path.basename(texture)}")
    for p in m["panels"]:
        if p["label"] == panel:
            return tuple(p["box"]), tuple(m["size"])
    raise StickerError(f"the wall picture {os.path.basename(texture)} has no panel {panel}")


def _clip(poly, axis, lim, keep_above):
    """Sutherland-Hodgman against one axis-aligned line of the picture: poly = [(px (2,), xyz (3,))]."""
    out = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        ina = (a[0][axis] >= lim) == keep_above
        inb = (b[0][axis] >= lim) == keep_above
        if ina:
            out.append(a)
        if ina != inb:
            t = (lim - a[0][axis]) / (b[0][axis] - a[0][axis])
            out.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
    return out


def _panel_pieces(p, uv, T, box, size):
    """Pieces of the triangles where the picture shows the panel: each triangle clipped against every repeat of the
    box (UVs tile; upright picture rows = 1 - v, as texmapgen) -> [(xyz (k, 3) polygon, source triangle)]."""
    x, y, w, h = box
    W, H = size
    out = []
    for ti, t in enumerate(T):
        px = np.c_[uv[t, 0] * W, (1 - uv[t, 1]) * H]
        lo, hi = px.min(0), px.max(0)
        for i in range(int(np.floor((lo[0] - x - w) / W)) + 1, int(np.floor((hi[0] - x) / W)) + 1):
            for j in range(int(np.floor((lo[1] - y - h) / H)) + 1, int(np.floor((hi[1] - y) / H)) + 1):
                poly = [(px[k], p[t[k]].astype(float)) for k in range(3)]
                x0, y0 = x + i * W, y + j * H
                for axis, lim, above in ((0, x0, True), (0, x0 + w, False), (1, y0, True), (1, y0 + h, False)):
                    poly = _clip(poly, axis, lim, above)
                    if len(poly) < 3:
                        break
                else:
                    q = np.array([v[1] for v in poly])
                    if np.linalg.norm(np.cross(q[1] - q[0], q[2] - q[0])) > 1e-4 or len(q) > 3:
                        out.append((q, ti))
    return out


_WALKS = {}                           # memo of _wall_walk (a walk reads the park: seconds; Prev/Next asks often)
import threading  # noqa: E402
_WALKS_LOCK = threading.Lock()        # the window calls in from several threads


def _wall_walk(n, texture, assets, index):
    """One walk of the park: the faces using the wall picture (as park3d.build gathers them, so places() counts the
    same), who owns each triangle, every piece's segment numbers, and the HomeBaseDecal picture. Remembered per
    park, picture and archive state (the last 8)."""
    from . import park3d
    key = (n, texture, assets, park3d.cache_key(n, assets), _index_key(park3d.archives(n), index))
    with _WALKS_LOCK:                                # one reader at a time: a second caller waits for the first walk
        if key not in _WALKS:
            walk = _wall_walk_read(n, texture, assets, index)
            while len(_WALKS) >= 8:
                _WALKS.pop(next(iter(_WALKS)))
            _WALKS[key] = walk
        return _WALKS[key]


def _wall_walk_read(n, texture, assets, index):
    from . import park3d
    want = park3d.tex_name(texture)
    pos, uv, tri, owner, segs, decal = [], [], [], [], {}, None
    base = 0
    for mesh, tex, _fx, p, u, T, path, k in park3d.segments(n, assets, index=index):
        segs.setdefault(mesh, set()).add(k)
        if mesh == FIELD_TEMPLATE and tex and tex.endswith("_ALBA.png"):
            decal = tex
        if tex and park3d.tex_name(tex) == want:
            pos.append(p.astype(np.float32)); uv.append(u.astype(np.float32)); tri.append(T.astype(np.int64) + base)
            owner += [(mesh, path, k)] * len(T)
            base += len(p)
    if not pos:
        raise StickerError(f"Stadium{n:02d} has no wall with the picture {os.path.basename(texture)}")
    return np.concatenate(pos), np.concatenate(uv), np.concatenate(tri), owner, segs, decal


def quad_aspect(q):
    """Width / height of a sticker quad (bottom-left, bottom-right, top-right, top-left)."""
    q = np.asarray(q, float)
    return float(np.linalg.norm(q[1] - q[0]) / np.linalg.norm(q[3] - q[0]))


def wall_spots(park, texture, panel, place, assets, index=None, _walk=None):
    """Every spot where `panel` of the wall picture shows on place number `place` (park3d.places order, as the
    Texture Tool's 3D view counts them), ordered from the RF line round to the LF line. A place is one connected
    wall and may show a panel several times (Motor Yard's whole outfield wall is one place). Each spot: {"quad":
    (4, 3) game metres, 0.03 m in front of the wall, bottom-left first, counter-clockwise seen from the field;
    "mesh", "path", "segment": the wall piece behind it}. Read from the install (index: archive -> original
    .mt.index, as parkexport.Archives). StickerError when the place or panel doesn't exist."""
    from . import park3d
    n = _park_no(park)
    box, size = panel_box(texture, panel)
    pos, uv, tri, owner, _segs, _decal = _walk or _wall_walk(n, texture, assets, index)
    tri_owner = dict(zip(map(tuple, tri.tolist()), owner))
    groups = park3d.groups(pos, tri)
    if not 0 <= place < len(groups):
        raise StickerError(f"Stadium{n:02d}: the wall picture {os.path.basename(texture)} is used in {len(groups)} "
                           f"places, there is no place {place + 1}")
    used, t = groups[place]
    P = pos[used].astype(float)
    pieces = _panel_pieces(np.c_[P[:, 0], -P[:, 2], P[:, 1]], uv[used], t, box, size)      # Y-up -> game frame
    if not pieces:
        return []
    allp = np.vstack([q for q, _ in pieces])
    start = np.cumsum([0] + [len(q) for q, _ in pieces[:-1]])
    fan = np.array([[a, a + i, a + i + 1] for a, (q, _) in zip(start, pieces) for i in range(1, len(q) - 1)])
    of = np.repeat(np.arange(len(pieces)), [len(q) - 2 for q, _ in pieces])        # piece of each fan triangle
    out = []
    for comp in _components(allp, fan):
        inside = np.isin(fan[:, 0], comp)
        cr = np.cross(allp[fan[inside, 1]] - allp[fan[inside, 0]], allp[fan[inside, 2]] - allp[fan[inside, 0]])
        nrm = cr.sum(0)                                     # area-weighted; the faces' own winding = the front
        Q = allp[comp]
        c = Q.mean(0)
        if np.linalg.norm(nrm) < 1e-6:
            continue
        nrm = nrm / np.linalg.norm(nrm)
        if abs(nrm[2]) > 0.5 or np.dot(nrm[:2], -c[:2]) <= 0:
            continue                                        # tops, undersides, backs of the wall
        up = np.array([0.0, 0.0, 1.0]) - nrm[2] * nrm
        up /= np.linalg.norm(up)
        right = np.cross(up, nrm)                           # the viewer's right, facing the wall from the field
        s, h, d = (Q - c) @ right, (Q - c) @ up, (Q - c) @ nrm
        if s.max() - s.min() < 0.25 or h.max() - h.min() < 0.25:
            continue                                        # slivers round the wall's corners
        if np.abs(d).max() > 0.05:
            raise StickerError(f"Stadium{n:02d}: panel {panel} on place {place + 1} is on a bent wall (a flat "
                               f"sticker would cut into it)")
        votes = {}
        for k in of[inside]:
            o = tri_owner[tuple(used[t[pieces[k][1]]].tolist())]
            votes[o] = votes.get(o, 0) + 1
        mesh, path, seg = max(votes, key=votes.get)
        c2 = c + nrm * WALL_GAP
        quad = np.array([c2 + right * a + up * b for a, b in ((s.min(), h.min()), (s.max(), h.min()),
                                                              (s.max(), h.max()), (s.min(), h.max()))])
        out.append(dict(quad=quad, mesh=mesh, path=path, segment=seg, angle=math.degrees(math.atan2(c[1], c[0]))))
    out.sort(key=lambda o: o["angle"])
    return out


def _panel_backdrop(park, texture, panel, assets, index=None, size=1024):
    """The panel of the stock wall picture, upright, size x size, read from the player's install. A wall sticker
    copies the wall's own material, whose shader ignores alpha (T8 in game: see-through parts came out black), so
    its picture is laid over this at apply time. shortcut: the stock panel, not a texture pack's repaint of it."""
    import mtarchive, phyretex
    from .texturetool import to_upright
    ix = index or (lambda a: None)
    raw = _clusters(mtarchive.inflate_archive(park, assets, ix(park)), {texture}).get(texture)
    if raw is None:
        raise StickerError(f"{park} has no wall picture {os.path.basename(texture)}")
    img = to_upright(phyretex.to_image(phyretex.parse(raw)).convert("RGBA"))
    (x, y, w, h), (W, H) = panel_box(texture, panel)
    kx, ky = img.width / W, img.height / H
    out = img.crop((round(x * kx), round(y * ky), round((x + w) * kx), round((y + h) * ky))).resize(
        (size, size), Image.LANCZOS)
    out.putalpha(255)                                    # the wall's alpha channel is not see-through there
    return out


def wall_ops(op, mod_dir, assets, work_dir, index=None):
    """smb4mm's sticker_wall op -> the ordinary ops (recipe of make_lab_sticker_test.py sticker C): texture_add (copy
    of the park's HomeBaseDecal picture), mesh_add of the wall piece, mesh (the quad in the panel's segment, written
    to work_dir as an OBJ with an absolute path), mesh_hide of the piece's other segments, and per level mesh_add
    (albedo, plain) + mesh_bounds. StickerError (plain message) when the spot can't be built."""
    n = _park_no(op["stadium"])
    park = f"Stadium{n:02d}"
    walk = _wall_walk(n, op["texture"], assets, index)
    spots = wall_spots(n, op["texture"], op["panel"], int(op["place"]), assets, index, _walk=walk)
    k = int(op.get("spot", 0))
    if not 0 <= k < len(spots):
        raise StickerError(f"{park}: panel {op['panel']} shows {len(spots)} times on place {int(op['place']) + 1} "
                           f"of the wall, there is no spot {k + 1}")
    sp, decal, dae = spots[k], walk[5], _DAE.format(park)
    if sp["path"].lower() != dae.lower():
        raise StickerError(f"{park}: the wall there ({sp['mesh']}) is not part of the park's own model")
    if decal is None:
        raise StickerError(f"{park}: the {FIELD_TEMPLATE} picture was not found (no sticker template)")
    mesh = op["mesh"]
    asset = f"assets/maps/stadiums/_Mods/{mesh}_ALBA.png"
    os.makedirs(work_dir, exist_ok=True)
    pic = Image.open(os.path.join(mod_dir, op["picture"])).convert("RGBA")
    png = os.path.join(work_dir, f"{mesh}.png")
    Image.alpha_composite(_panel_backdrop(park, op["texture"], op["panel"], assets, index).resize(pic.size), pic).save(png)
    obj = os.path.abspath(os.path.join(work_dir, f"{mesh}.obj"))
    _quad_obj(obj, sp["quad"], f"{mesh}: panel {op['panel']} of {os.path.basename(op['texture'])}, place "
                               f"{int(op['place']) + 1}, spot {k + 1}")
    ops = [dict(op="texture_add", archive=park, asset=asset, template=decal, png=png),
           dict(op="mesh_add", archive=park, asset=dae, template=sp["mesh"], mesh=mesh),
           dict(op="mesh", archive=park, asset=dae, mesh=mesh, segment=sp["segment"], obj=obj, grow_bounds=True,
                max_edge=1, bake="chart")]
    hide = sorted(walk[4][sp["mesh"]] - {sp["segment"]})
    if hide:
        ops.append(dict(op="mesh_hide", archive=park, asset=dae, mesh=mesh, segment=hide))
    for lv in _level_letters(park, assets):
        plv = _PLV.format(park + lv)
        ops.append(dict(op="mesh_add", archive=park + lv, asset=plv, template=sp["mesh"], mesh=mesh, albedo=asset,
                        plain=True))
        ops.append(dict(op="mesh_bounds", archive=park + lv, asset=plv, mesh=mesh, obj=obj))
    return ops
