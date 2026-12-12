"""texmapgen: build Texture Tool snap maps (tools/smb4/texmaps/<texture>.json) for every park's outfield-wall textures
from the parks' own UVs in the private reference export (`Default stadiums/NN Name/visual*.obj` + `visual.mtl`,
made by tools/stadiumexport.py).

A panel = one rectangle of the texture that the wall's quads actually use (both triangles of a quad share one box).
Boxes are in upright pixels (the Texture Tool's view: the game stores park textures upside down, so upright y =
v * height). Labels are grid labels: rows top to bottom = 1, 2, ...; columns left to right = A, B, ... per row.

    python -I tools/texmapgen.py ["Default stadiums"] [--out tools/smb4/texmaps] [--preview <dir>] [--only NAME]

Only box numbers go into the JSON (no game art), so the maps can be shared.
"""
import argparse
import glob
import json
import math
import os
import re
import site
import sys

sys.path.append(site.getusersitepackages())   # Pillow (user install), as the other tools

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
WALL = re.compile(r"fieldwall", re.I)
SKIP = re.compile(r"backstop", re.I)
MIN_FRAC = 0.05        # panels thinner than 5% of the texture (trim strips, wall caps) are left out
JOIN_FRAC = 0.08       # tiny faces joined into one box count only from this size (both ways)
MERGE_IOU = 0.6        # boxes this alike are one panel (slightly different UVs of the same panel)
OVERLAP = 0.2         # a box overlapping a larger kept one by more than this share of itself is dropped
INSIDE = 0.9           # a box this much inside another counts as inside it


def wall_materials(mtl):
    """{material: texture file name} for the park's field-wall materials (not the backstop's)."""
    out, cur = {}, None
    for line in open(mtl, encoding="utf-8", errors="replace"):
        if line.startswith("newmtl "):
            cur = line[7:].strip()
        elif line.startswith("map_Kd ") and cur and WALL.search(cur) and not SKIP.search(cur):
            out[cur] = os.path.basename(line[7:].strip().replace("\\", "/"))
    return out


def face_uvs(objs, mats):
    """Yield (material, [(u, v), ...]) for every face of the given materials."""
    vt, cur = [], None
    for path in objs:
        for line in open(path, encoding="utf-8", errors="replace"):
            if line.startswith("vt "):
                p = line.split()
                vt.append((float(p[1]), float(p[2])))
            elif line.startswith("usemtl "):
                cur = line[7:].strip()
            elif line.startswith("f ") and cur in mats:
                pts = []
                for t in line.split()[1:]:
                    s = t.split("/")
                    if len(s) < 2 or not s[1]:
                        break
                    i = int(s[1])
                    pts.append(vt[i - 1] if i > 0 else vt[i])
                else:
                    yield cur, pts


def face_box(pts, w, h):
    """Upright pixel box (x0, y0, x1, y1) of a face, wrapped into the texture's own tile; None for a face that spans
    more than one tile up/down; a face repeated across (several tiles left-right) covers the whole row."""
    us, vs = [p[0] for p in pts], [p[1] for p in pts]
    eps = 1e-4
    # UVs a little outside 0..1 (one picture stretched past its edge, e.g. The Corral's single-ad walls) are clamped;
    # anything else is wrapped into its own tile
    near = lambda a: min(a) >= -0.35 and max(a) <= 1.35
    fu = 0 if near(us) else math.floor(min(us) + eps)
    fv = 0 if near(vs) else math.floor(min(vs) + eps)
    u0, u1, v0, v1 = min(us) - fu, max(us) - fu, min(vs) - fv, max(vs) - fv
    if near(us):
        u0, u1 = max(0.0, u0), min(1.0, u1)
    if near(vs):
        v0, v1 = max(0.0, v0), min(1.0, v1)
    if v1 > 1 + eps:
        return None
    if u1 > 1 + eps:                                         # repeated along the wall: the whole row is one panel
        u0, u1 = 0.0, 1.0
    clamp = lambda x: min(1.0, max(0.0, x))
    return (round(clamp(u0) * w), round(clamp(v0) * h), round(clamp(u1) * w), round(clamp(v1) * h))


def _area(b):
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])


def _inter(a, b):
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def cluster_small(boxes):
    """Finely tessellated walls: many tiny faces together cover one panel. Join tiny boxes that touch (1 px) into
    their union boxes."""
    boxes = sorted(set(boxes))
    parent = list(range(len(boxes)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    order = sorted(range(len(boxes)), key=lambda i: boxes[i][0])
    for k, i in enumerate(order):                            # sweep along x: only boxes whose x ranges meet
        a = boxes[i]
        for j in order[k + 1:]:
            b = boxes[j]
            if b[0] > a[2] + 1:
                break
            if b[1] <= a[3] + 1 and a[1] <= b[3] + 1:
                parent[find(i)] = find(j)
    groups = {}
    for i, b in enumerate(boxes):
        g = groups.setdefault(find(i), list(b))
        g[0], g[1], g[2], g[3] = min(g[0], b[0]), min(g[1], b[1]), max(g[2], b[2]), max(g[3], b[3])
    return [tuple(g) for g in groups.values()]


def panels(boxes, w, h, img=None):
    """Boxes of the faces -> the panels: drop thin strips, merge near-identical boxes, drop bands that cover two or
    more panels, keep the larger of a box and one box inside it; with the upright texture `img`, join side-by-side
    panels whose artwork crosses the line between them (one ad over two wall quads)."""
    boxes = {b for b in boxes if b}
    big = lambda b: b[2] - b[0] >= MIN_FRAC * w and b[3] - b[1] >= MIN_FRAC * h
    joined = cluster_small([b for b in boxes if not big(b)])
    boxes = {b for b in boxes if big(b)}
    # joined tiny faces only fill gaps: big enough and clear of every ordinary panel
    boxes |= {c for c in joined if c[2] - c[0] >= JOIN_FRAC * w and c[3] - c[1] >= JOIN_FRAC * h
              and not any(_inter(c, b) for b in boxes)}
    boxes = {b for b in boxes if b[2] - b[0] >= MIN_FRAC * w and b[3] - b[1] >= MIN_FRAC * h}
    merged = []
    for b in sorted(boxes, key=_area, reverse=True):
        for i, m in enumerate(merged):
            inter = _inter(b, m)
            if inter and inter / (_area(b) + _area(m) - inter) >= MERGE_IOU:
                merged[i] = (min(b[0], m[0]), min(b[1], m[1]), max(b[2], m[2]), max(b[3], m[3]))
                break
        else:
            merged.append(b)
    inside = lambda small, big: small is not big and _inter(small, big) >= INSIDE * _area(small)
    bands = {b for b in merged if sum(inside(o, b) for o in merged) >= 2}
    kept = [b for b in merged if b not in bands]
    kept = [b for b in kept if not any(inside(b, o) for o in kept)]
    if img is not None:
        kept = join_split_art(kept, img)
    # overlapping boxes would make a click ambiguous: keep the larger of two that overlap by more than 20%
    out = []
    for b in sorted(kept, key=_area, reverse=True):
        if all(_inter(b, o) <= OVERLAP * _area(b) for o in out):
            out.append(b)
    return out


ART_DIST = 60          # a pixel this far (RGB distance) from the panel's background colour is artwork
ART_FRAC = 0.04        # a seam with this much artwork on it joins the two panels


def _background(img, b):
    """Most common colour (quantized to 16 levels) inside box b of an RGB image."""
    crop = img.crop(b).quantize(16, method=2).convert("RGB")
    return max(crop.getcolors(1 << 16))[1]


def _art_on_seam(img, a, b):
    """Share of artwork pixels in a 6 px strip around the shared edge of side-by-side boxes a (left) and b."""
    x = a[2]
    y0, y1 = max(a[1], b[1]), min(a[3], b[3])
    if y1 - y0 < 4:
        return 0.0
    bg = _background(img, (a[0], y0, b[2], y1))
    strip = img.crop((max(0, x - 3), y0, min(img.width, x + 3), y1))
    px = list(strip.get_flattened_data() if hasattr(strip, "get_flattened_data") else strip.getdata())
    far = sum(1 for c in px if math.dist(c, bg) > ART_DIST)
    return far / len(px)


def join_split_art(kept, img):
    w, h = img.size
    kept = list(kept)
    changed = True
    while changed:
        changed = False
        for a in sorted(kept):
            for b in kept:
                same_row = abs(a[1] - b[1]) <= 0.02 * h and abs(a[3] - b[3]) <= 0.02 * h
                if b is a or not same_row or abs(b[0] - a[2]) > 0.01 * w:
                    continue
                if _art_on_seam(img, a, b) >= ART_FRAC:
                    kept.remove(a)
                    kept.remove(b)
                    kept.append((a[0], min(a[1], b[1]), b[2], max(a[3], b[3])))
                    changed = True
                    break
            if changed:
                break
    return kept


def label(kept, h):
    """Grid labels: rows by top edge (boxes whose tops are within 4% of the height share a row), A.. across."""
    rows = []
    for b in sorted(kept, key=lambda b: (b[1], b[0])):
        if rows and abs(b[1] - rows[-1][0][1]) <= 0.04 * h:
            rows[-1].append(b)
        else:
            rows.append([b])
    out = []
    for r, row in enumerate(rows, 1):
        for c, b in enumerate(sorted(row, key=lambda b: b[0])):
            col = chr(65 + c) if c < 26 else "Z%d" % (c - 25)
            out.append({"label": "%s%d" % (col, r), "box": [b[0], b[1], b[2] - b[0], b[3] - b[1]], "visible": True})
    return out


def collect(stadiums, only=None):
    """{texture file name: {"size": (w, h), "boxes": set, "parks": set}} over every park folder."""
    from PIL import Image
    tex = {}
    for park in sorted(os.listdir(stadiums)):
        d = os.path.join(stadiums, park)
        mtl = os.path.join(d, "visual.mtl")
        if not os.path.isfile(mtl):
            continue
        mats = wall_materials(mtl)
        if only:
            mats = {m: t for m, t in mats.items() if only.lower() in t.lower()}
        if not mats:
            continue
        sizes = {}
        for m, t in mats.items():
            with Image.open(os.path.join(d, "textures", t)) as im:
                sizes[m] = im.size
        for m, pts in face_uvs(sorted(glob.glob(os.path.join(d, "visual*.obj"))), mats):
            name = re.sub(r"\.(jpg|jpeg|png)$", "", mats[m], flags=re.I)
            e = tex.setdefault(name, {"size": sizes[m], "boxes": set(), "parks": set(), "dir": d, "file": mats[m]})
            e["boxes"].add(face_box(pts, *e["size"]))
            e["parks"].add(park)
    return tex


def preview(name, e, m, out_dir):
    """The upright texture with the panels drawn on it (private: it shows the game's art)."""
    from PIL import Image, ImageDraw
    with Image.open(os.path.join(e["dir"], "textures", e["file"])) as im:
        img = im.convert("RGB").transpose(Image.FLIP_TOP_BOTTOM)
    d = ImageDraw.Draw(img)
    for p in m["panels"]:
        x, y, w, h = p["box"]
        d.rectangle([x, y, x + w - 1, y + h - 1], outline=(255, 0, 255), width=3)
        d.text((x + 5, y + 4), p["label"], fill=(255, 255, 0))
    img.save(os.path.join(out_dir, name + ".png"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stadiums", nargs="?", default=os.path.join(ROOT, "Default stadiums"))
    ap.add_argument("--out", default=os.path.join(HERE, "smb4", "texmaps"))
    ap.add_argument("--preview", help="also write <texture>.png with the panels drawn (private, game art)")
    ap.add_argument("--only", help="only textures whose name contains this")
    a = ap.parse_args(argv)
    from PIL import Image
    os.makedirs(a.out, exist_ok=True)
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
    for name, e in sorted(collect(a.stadiums, a.only).items()):
        w, h = e["size"]
        with Image.open(os.path.join(e["dir"], "textures", e["file"])) as im:
            img = im.convert("RGB").transpose(Image.FLIP_TOP_BOTTOM)
        ps = label(panels(e["boxes"], w, h, img), h)
        if not ps:
            print("%-34s no panels found: no map (draw a box instead)" % name)
            continue
        m = {"texture": name + ".png", "size": [w, h], "source": "texmapgen (UVs of the park's wall)",
             "parks": sorted(p.split(" ", 1)[0] for p in e["parks"]), "panels": ps}
        with open(os.path.join(a.out, name + ".json"), "w", encoding="utf-8") as f:
            json.dump(m, f, indent=1)
        if a.preview:
            preview(name, e, m, a.preview)
        print("%-34s %2d panels  parks %s" % (name, len(ps), ",".join(m["parks"])))


if __name__ == "__main__":
    sys.exit(main())
