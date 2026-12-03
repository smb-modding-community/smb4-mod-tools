"""Own baked lighting for park meshes: lightmap UV checks, 16-bit PNG in/out, full-chain BC6H/BC4 encoding and
writing an instance's BakedDirect_NNNN / BakedAO_NNNN textures into a park cluster (StadiumNN.DAE) or level
(StadiumNNx.plv) with the same byte size. Format facts: knowledge-base/formats/stadium_visual.md ("Own lightmaps").

    lid = lightmap_id(cluster_bytes, "Statue")                 # PMeshInstance.m_enlightenLightmapId (103)
    new, rep = replace_lightmaps(cluster_bytes, "Statue", direct=rgb_float, ao=ao_float)
    cov = raster(UV, T, 512, 512)                              # triangles covering each texel centre

Texture rows: the game samples row = v x H (top-down; PTexture2D chains as stored). Images in mod packages are
saved the way Blender saves a bake of the lightmap UV map (top row = v 1), so they are flipped on the way in
(from_blender_rows). Values: BakedDirect = linear HDR RGB (BC6H_UF16), BakedAO = 0..1 (BC4)."""
import os
import struct
import sys
import zlib

from . import stadiumvis as SV  # noqa: I001  (first: puts the user site-packages (numpy) on the path)
from . import bc6h
import numpy as np  # noqa: E402


# ---- lightmap UV checks -----------------------------------------------------------------------------------------
def raster(UV, T, W, H, attrs=()):
    """Rasterise UV triangles at texel centres (row = v x H). -> (count (H, W) int: triangles covering each texel,
    [interpolated attribute maps (H, W, k)] for each per-vertex array in attrs, last writer wins)."""
    UV = np.asarray(UV, np.float64)
    cnt = np.zeros((H, W), np.int32)
    maps = [np.zeros((H, W) + np.asarray(a).shape[1:]) for a in attrs]
    for tri in np.asarray(T):
        p = UV[tri, :2] * [W, H]
        x0, y0 = np.floor(p.min(0)).astype(int)
        x1, y1 = np.ceil(p.max(0)).astype(int)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
        if x1 <= x0 or y1 <= y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1) + .5, np.arange(y0, y1) + .5)
        a, b, c = p
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-12:
            continue
        l1 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / den
        l2 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / den
        l3 = 1 - l1 - l2
        ins = (l1 >= 0) & (l2 >= 0) & (l3 >= 0)
        if not ins.any():
            continue
        yy, xx = ys[ins].astype(int), xs[ins].astype(int)
        cnt[yy, xx] += 1
        L = np.stack([l1[ins], l2[ins], l3[ins]], -1)
        for m, at in zip(maps, attrs):
            m[yy, xx] = L @ np.asarray(at, np.float64)[tri]
    return cnt, maps


def uv_report(UV, T, size=512):
    """Lightmap UV sanity: share of texels covered by more than one triangle (overlap), coverage, range."""
    UV = np.asarray(UV, np.float64)
    cnt, _ = raster(UV, T, size, size)
    cov = cnt > 0
    return dict(inside_0_1=bool(UV.min() >= 0 and UV.max() <= 1), covered=float(cov.mean()),
                overlap=float((cnt > 1).sum() / max(cov.sum(), 1)), texels=int(cov.sum()))


# ---- PNG (8/16-bit gray, gray+alpha, RGB, RGBA; own reader/writer: Pillow cannot write 16-bit RGB) -------------
def read_png(path):
    """-> float64 (H, W, C) in 0..1 (C = 1, 2, 3 or 4)."""
    b = open(path, "rb").read()
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path}: not a PNG")
    pos, idat, hdr = 8, b"", None
    while pos < len(b):
        n, typ = struct.unpack_from(">I4s", b, pos)
        data = b[pos + 8:pos + 8 + n]
        if typ == b"IHDR":
            hdr = struct.unpack(">IIBBBBB", data)
        elif typ == b"IDAT":
            idat += data
        elif typ == b"IEND":
            break
        pos += 12 + n
    w, h, depth, ctype, _, _, interlace = hdr
    chans = {0: 1, 2: 3, 4: 2, 6: 4}.get(ctype)
    if chans is None or depth not in (8, 16) or interlace:
        raise ValueError(f"{path}: PNG colour type {ctype}, depth {depth}, interlace {interlace} not supported "
                         f"(save as 8- or 16-bit grey/RGB/RGBA, not interlaced)")
    if depth == 8 or ctype == 0:                  # Pillow keeps these exact (8-bit modes, 16-bit grey 'I;16')
        from PIL import Image
        im = Image.open(path)
        a = np.asarray(im, np.float64) / (65535.0 if depth == 16 else 255.0)
        return a.reshape(h, w, chans)
    bpp = chans * depth // 8
    raw = np.frombuffer(zlib.decompress(idat), np.uint8)
    stride = w * bpp
    rows = raw.reshape(h, stride + 1)
    out = np.zeros((h, stride), np.int32)
    prev = np.zeros(stride, np.int32)
    for y in range(h):
        f, line = rows[y, 0], rows[y, 1:].astype(np.int32)
        if f == 0:
            cur = line
        elif f == 2:
            cur = (line + prev) & 255
        elif f in (1, 3, 4):
            cur = np.zeros(stride, np.int32)
            for x in range(stride):            # sequential by nature (Sub/Average/Paeth use the left byte)
                a = cur[x - bpp] if x >= bpp else 0
                if f == 1:
                    p = a
                elif f == 3:
                    p = (a + prev[x]) >> 1
                else:
                    bb, c = prev[x], (prev[x - bpp] if x >= bpp else 0)
                    pa, pb, pc = abs(bb - c), abs(a - c), abs(a + bb - 2 * c)
                    p = a if pa <= pb and pa <= pc else (bb if pb <= pc else c)
                cur[x] = (line[x] + p) & 255
        else:
            raise ValueError(f"{path}: bad PNG filter {f}")
        out[y] = cur
        prev = cur
    a = out.astype(np.uint8).reshape(h, w, chans * depth // 8)
    if depth == 16:
        a = (a[..., 0::2].astype(np.uint32) << 8 | a[..., 1::2]).astype(np.float64) / 65535.0
    else:
        a = a.astype(np.float64) / 255.0
    return a.reshape(h, w, chans)


def write_png(path, a, bits=16):
    """float (H, W) or (H, W, C) in 0..1 -> PNG (grey / grey+alpha / RGB / RGBA), 8 or 16 bits, filter Up."""
    a = np.asarray(a, np.float64)
    if a.ndim == 2:
        a = a[..., None]
    h, w, c = a.shape
    ctype = {1: 0, 2: 4, 3: 2, 4: 6}[c]
    mx = (1 << bits) - 1
    q = np.clip(np.round(a * mx), 0, mx).astype(">u2" if bits == 16 else np.uint8)
    rows = q.reshape(h, -1).view(np.uint8).reshape(h, -1)
    up = rows.astype(np.int16) - np.vstack([np.zeros((1, rows.shape[1]), np.int16), rows[:-1].astype(np.int16)])
    raw = np.hstack([np.full((h, 1), 2, np.uint8), (up & 255).astype(np.uint8)]).tobytes()

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, bits, ctype, 0, 0, 0)) +
                chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def from_blender_rows(img):
    """An image saved by Blender (top row = v 1) -> the game's texel rows (row = v x H)."""
    return np.ascontiguousarray(np.asarray(img)[::-1])


# ---- chains -----------------------------------------------------------------------------------------------------
def _phyretex():
    tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if tools not in sys.path:
        sys.path.append(tools)
    import phyretex
    return phyretex


def bc4_chain(img, levels, masked=True):
    """float (H, W) in 0..1 -> BC4 chain bytes (coverage-weighted mips like BC6H; levels down to 1x1)."""
    pt = _phyretex()
    out = b""
    for m in bc6h.mip_levels(np.asarray(img, np.float64), levels, masked):
        out += pt.bc4_encode(np.clip(np.round(bc6h.pad4(m) * 255), 0, 255).astype(np.uint8))
    return out


def bc4_decode_chain(data, w, h, levels):
    pt = _phyretex()
    out, pos = [], 0
    for i in range(levels):
        lw, lh = max(1, w >> i), max(1, h >> i)
        bw, bh = max(1, -(-lw // 4)), max(1, -(-lh // 4))
        n = bw * bh * 8
        out.append(pt.bc4_decode(data[pos:pos + n], bw * 4, bh * 4)[:lh, :lw].astype(np.float64) / 255.0)
        pos += n
    return out


# ---- the cluster edit -------------------------------------------------------------------------------------------
def lightmap_id(data, mesh):
    """m_enlightenLightmapId of the (single) instance of `mesh` in a park cluster (.DAE, where the mesh lives) or a
    level (.plv, which places it through its own PMeshInstance)."""
    b = bytes(data)
    try:
        V = SV.Visual(b)
        m = V.find_mesh(mesh)
        ids = {V.lightmap_id(i) for i in V.instances_of(m)}
    except (KeyError, ValueError):
        from .cluster import Cluster
        c = Cluster(b)
        L = c.list_of("PMeshInstance")
        sz = L.object_bytes // L.count
        ids = {struct.unpack_from("<i", b, L.objects + sz * k + 37)[0] for k, *_ in SV.level_instances(b, mesh)}
    if len(ids) != 1 or min(ids) < 0:
        raise KeyError(f"{mesh}: lightmap ids {sorted(ids)} (need exactly one instance with a lightmap)")
    return ids.pop()


def find_lightmaps(data, lid):
    """-> {'direct': texture dict or None, 'ao': texture dict or None} (stadiumvis.textures entries)."""
    tex = SV.textures(data)
    out = {}
    for key, pre, fmt in (("direct", "BakedDirect", "BC6"), ("ao", "BakedAO", "BC4")):
        hits = [t for n, t in tex.items() if n.startswith(f"{pre}_{lid:04d}_")]
        if len(hits) > 1:
            raise ValueError(f"{pre}_{lid:04d}: {len(hits)} textures")
        if hits and hits[0]["fmt"] != fmt:
            raise ValueError(f"{pre}_{lid:04d}: format {hits[0]['fmt']} (expected {fmt})")
        out[key] = hits[0] if hits else None
    return out


def replace_lightmaps(data, mesh, direct=None, ao=None):
    """New cluster bytes with the instance's BakedDirect (float RGB (H, W, 3), linear) and/or BakedAO (float (H, W),
    0..1) chains re-encoded in place: same size, same mip count, every other byte unchanged. Images must have the
    texture's size and be in the game's row order. A texture this cluster does not hold is skipped (a park .DAE
    holds only BakedAO; each level holds both). -> (bytes, report)."""
    lid = lightmap_id(data, mesh)
    found = find_lightmaps(data, lid)
    buf = bytearray(data)
    rep = dict(lightmap_id=lid, written=[], skipped=[])
    for key, img in (("direct", direct), ("ao", ao)):
        if img is None:
            continue
        t = found[key]
        if t is None:
            rep["skipped"].append(key)
            continue
        img = np.asarray(img, np.float64)
        if img.shape[:2] != (t["h"], t["w"]):
            raise ValueError(f"{key} image is {img.shape[1]}x{img.shape[0]}, the texture is {t['w']}x{t['h']}")
        if key == "direct":
            if img.ndim == 2:
                img = img[..., None].repeat(3, 2)
            px = bc6h.encode_chain(img[..., :3], t["levels"])
        else:
            if img.ndim == 3:
                img = img[..., 0]
            px = bc4_chain(img, t["levels"])
        if len(px) != t["size"]:
            raise ValueError(f"{key}: encoded chain is {len(px)} bytes, the texture needs {t['size']}")
        buf[t["off"]:t["off"] + t["size"]] = px
        rep["written"].append(f"{key} {t['w']}x{t['h']} {t['fmt']} x{t['levels']} ({t['size']:,} B)")
    if len(buf) != len(data):
        raise ValueError("cluster size changed")
    return bytes(buf), rep
