"""Dirt, grass and turf marks for uniforms: where they lie on each body, and how strongly they cover the cloth.
The shapes are our own, drawn on the player's own copy of the game's bodies.

    for l in layouts(player3d.Wardrobe(assets, installed=True)): l.masks["leg"]      # 256x256, 0..255, row = v
    mix(picture, l.masks as 0..1, {("leg", "dirt"): 2}, CAP[l.part])       # picture 0..255
"""
from collections import namedtuple

from . import lightmap as LM  # noqa: I001  (first: puts numpy on the path)
import numpy as np

KINDS = ("leg", "front")                 # a feet-first slide: one side of the seat, that thigh and shin; anything head first: both knees and the jersey's front
GROUNDS = ("dirt", "grass", "turf")
COLOURS = {"dirt": np.float64((112, 70, 40)), "grass": np.float64((78, 92, 42)), "turf": np.float64((62, 60, 58))}       # where it lies thick
THIN = {"dirt": np.float64((188, 140, 92)), "grass": np.float64((152, 158, 86)), "turf": np.float64((132, 130, 125))}    # a dusting, as in photos of real uniforms
BITE = {"dirt": 0, "grass": .25, "turf": .15}             # how much of a mark's faint rim is left out: grass and turf only scuff the middle
GROW = (0, .25, .45, .60, .70, .80, .88, .95, 1)          # strength after so many steps
CAP = {"JerseyMesh": .45, "Pants": .80}                   # never more than this: name and number stay readable
SIZE, OUTLINE = 256, 128

Layout = namedtuple("Layout", "name part outline masks shapes")      # shapes: the game's files that have this outline


def _step(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _noise(p, size, seed):
    """Smooth 3D noise 0..1 at places p (metres), blobs about `size` metres wide (one number, or one per axis)."""
    q = p / size + 100
    i = np.floor(q).astype(np.int64)
    f = q - i
    f, out = f * f * (3 - 2 * f), 0
    for c in np.ndindex(2, 2, 2):
        k = i + c
        h = (k[..., 0] * 73856093 ^ k[..., 1] * 19349663 ^ k[..., 2] * 83492791 ^ seed * 2654435761) & 0xFFFFFFFF
        h = ((h ^ h >> 15) * 2246822519 & 0xFFFFFFFF)
        h = ((h ^ h >> 13) * 3266489917 & 0xFFFFFFFF)
        out = out + (h ^ h >> 16) / 0xFFFFFFFF * np.where(c, f, 1 - f).prod(-1)
    return out


def _spot(x, at, below, above=1):
    """1 at `at`, fading out over so much on either side."""
    return np.exp(-((x - at) / np.where(x < at, below, above)) ** 2)


def _zone(kind, part, p, n):
    """0..1: how hard the ground rubs this place of the body. y is up, +z is the front, +x one side of the body."""
    x, y = p[:, 0], p[:, 1]
    side = 1 - _step(abs(n[:, 1]), .65, .90)               # nothing on the edge of a hem
    if kind == "leg":
        if part != "Pants":
            return np.zeros(len(p))
        seat = _spot(y, .87, .22, .13) * _spot(n @ (.60, 0, -.80), 1, .70)            # one side of the seat, running out down the back of that thigh
        shin = .62 * _spot(y, .42, .16, .12) * _spot(n @ (.95, 0, .30), 1, .50)       # the leg folded under him
        return side * _step(x, .005, .05) * np.maximum(seat, shin)
    ahead = _step(n[:, 2], .05, .75) * side
    if part == "Pants":                                    # round the knees, running out down the shins; dust on the thighs
        return side * _step(n[:, 2], 0, .3) * np.maximum(_spot(y, .52, .13, .09) * _spot(n[:, 2], 1, .50), .36 * _spot(y, .66, .2, .28) * ahead)
    return ahead * (1 - .65 * _step(y, 1.14, 1.34)) * (1 - _step(y, 1.40, 1.50)) * (1 - _step(abs(x), .16, .30))      # belly, less on the chest, no collar or sleeves


def _dirt(kind, part, p, n):
    """0..1: a dark middle with a ragged edge, dust around it, streaks along the slide and some specks (as in photos of real uniforms).
    The noise lies in space, so all of it runs on across seams."""
    z = _zone(kind, part, p, n)
    bent = p + .03 * np.stack([_noise(p, .06, s) - .5 for s in (11, 12, 13)], -1)          # else the noise shows its square grid
    turned = bent @ np.float64([[.80, .36, -.48], [0, .80, .60], [.60, -.48, .64]])
    blobs = .55 * _noise(turned, .085, 1) + .30 * _noise(turned, .038, 2) + .15 * _noise(turned, .017, 3)
    streaks = .5 * _noise(p + (bent - p) / 3, (.012, .16, .012), 4) + .5 * _noise(p + (bent - p) / 3, (.024, .10, .024), 6)
    specks = _step(_noise(turned, .012, 5), .80, .92) * _step(_noise(turned, .06, 7), .45, .70)              # in little groups
    edge = 1.1 * (blobs - .5) + .5 * (streaks - .5)
    middle = _step(z + edge, .40, .90) * (1 - .55 * _step(streaks, .45, .85))
    dust = .40 * _step(z + .7 * edge, .05, .75)
    return np.clip(np.maximum(middle, dust) + .4 * specks * _step(z, .03, .30), 0, 1) * _step(z, .01, .12)


def _same(a, b):
    return (a & b).sum() > .97 * (a | b).sum()


def one_dot(m):
    """[(row, column)] of a mask where more than 20 cm2 of a shape take their colour from a single dot (the bare leg under short pants)."""
    p, uv = m["pos"][m["tri"]], m["uv"][0][m["tri"]] * SIZE
    flat = np.ptp(uv, 1).max(1) < 1
    area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2
    r, c = np.clip(uv[flat].mean(1)[:, ::-1], 0, SIZE - 1).astype(int).T
    return np.argwhere(np.bincount(r * SIZE + c, area[flat], SIZE * SIZE).reshape(SIZE, SIZE) > .002)


def layouts(wardrobe):
    """One Layout per outline that the game's jerseys and pants have in the uniform picture."""
    from PIL import Image, ImageDraw
    found = []
    for part, path in sorted({(p[0], p[1]) for p in wardrobe.rules["parts"] if p[0] in CAP}):
        m = wardrobe.mesh(path)
        uv, tri = m["uv"][0], m["tri"]
        im = Image.new("1", (512, 512))
        d = ImageDraw.Draw(im)
        for t in uv[tri] * 512:
            d.polygon([tuple(q) for q in t], fill=1)
        outline = np.asarray(im).reshape(OUTLINE, 4, OUTLINE, 4).any((1, 3))
        twin = next((l for l in found if l.part == part and _same(l.outline, outline)), None)
        if twin:
            twin.shapes.append(path)
            continue
        cover, (pos, nrm) = LM.raster(uv, tri, SIZE, SIZE, (m["pos"], m["nrm"]))
        inside = np.repeat(np.repeat(outline, 2, 0), 2, 1)
        for _ in range(3):                                 # carry the cloth's edge out to the outline, so seams have no clean rim
            for axis, by in ((0, 1), (0, -1), (1, 1), (1, -1)):
                new = (cover == 0) & (np.roll(cover, by, axis) > 0) & inside
                for a in (pos, nrm):
                    a[new] = np.roll(a, by, axis)[new]
                cover = cover + new
        on, masks = (cover > 0) & inside, {}
        n = nrm[on] / np.maximum(np.linalg.norm(nrm[on], axis=1, keepdims=True), 1e-6)
        for kind in KINDS:
            masks[kind] = np.zeros((SIZE, SIZE), np.uint8)
            masks[kind][on] = np.round(255 * _dirt(kind, part, pos[on], n))
            for r, c in one_dot(m):                        # a mark there would tint all of it
                masks[kind][max(r - 3, 0):r + 4, max(c - 3, 0):c + 4] = 0
        found.append(Layout(path.split("/")[-1].split(".")[0], part, outline, masks, [path]))
    return found


def mix(rgb, masks, steps, cap):
    """The picture (0..255) with marks on it. masks: {kind: 0..1}; steps: {(kind, ground): 0..8}; cap: CAP of the part."""
    a = {(k, g): cap * GROW[n] * np.clip((masks[k] - BITE[g]) / (1 - BITE[g]), 0, 1) for (k, g), n in steps.items() if n}
    if not a:
        return rgb
    total = sum(a.values())
    scale = np.minimum(1, cap / np.maximum(total, 1e-6))
    thick = (total * scale / cap)[..., None]
    return rgb * (1 - total * scale)[..., None] + sum(v[..., None] * (THIN[g] + (COLOURS[g] - THIN[g]) * thick) for (_, g), v in a.items()) * scale[..., None]
