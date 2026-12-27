"""SMB4 (PhyreEngine, D3D12) texture streams: `<name>.png.mt.stream`.

File = raw DEFLATE (no zlib header) of a Phyre cluster:
  'RYHP' header (u32 fields; field[21] at byte 84 = totalTextureSize) ... instance data, then the
  texture name, 'PTexture2D', 'PString', the format name (e.g. 'BC7_SRGB'), a short fixup table,
  and finally exactly `totalTextureSize` bytes of pixels (one mip level).
Width/height: u16 at (end of last '#ClusterName' string + 18) and (+22).

Usage (run with `python -I`):
  phyretex.py info    <file.stream|file.phyre> ...
  phyretex.py export  <file.stream> <out.png>                  # RGBA8, BC4, BC5, BC7 (via Pillow)
  phyretex.py import  <orig.stream> <in.png> <out.stream>      # RGBA8 and BC4 only, same size
  phyretex.py check   <file.stream> ...                        # inflate -> deflate round trip
"""
import os
import re
import site
import struct
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if not getattr(sys, "frozen", False) and site.ENABLE_USER_SITE is False:  # -I drops user site-packages
    sys.path.append(site.getusersitepackages())

import numpy as np  # noqa: E402

POOL = ThreadPoolExecutor(min(8, os.cpu_count() or 1), "phyretex")    # numpy and zlib let other threads run

FORMATS = {b"RGBA8_SRGB": 4, b"RGBA8": 4, b"BC4": 0.5, b"BC5": 1, b"BC7_SRGB": 1, b"BC7": 1, b"BC1": 0.5, b"BC1_SRGB": 0.5, b"BC3": 1, b"BC3_SRGB": 1,
           b"DXT5": 1, b"DXT1": 0.5}   # DXT5 = BC3, DXT1 = BC1 (older naming; Detroit field masks)


def inflate(raw):
    d = zlib.decompressobj(-15)
    out = d.decompress(raw) + d.flush()
    if not d.eof or d.unused_data:
        raise ValueError("not a single raw-deflate stream")
    return out


def deflate(data, level=1):  # the shipped streams are stock zlib level 1, raw: byte-exact round trip
    c = zlib.compressobj(level, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush()


def load(path):
    raw = Path(path).read_bytes()
    return (raw, inflate(raw)) if not raw.startswith(b"RYHP") else (None, raw)


def parse(b):
    if b[:4] != b"RYHP":
        raise ValueError("not a Phyre cluster")
    tex_size = struct.unpack_from("<I", b, 84)[0]
    hdr = b[: len(b) - tex_size]
    j = hdr.rfind(b"#ClusterName")
    tail = hdr.find(b"\x00", j) + 1
    m = re.search(rb"PString\x00([A-Z0-9_]+)\x00", hdr)
    fmt = m.group(1) if m else b"?"
    name = re.search(rb"(assets/[\x20-\x7e]+?\.png)\x00", hdr).group(1).decode()
    bpp = FORMATS.get(fmt)
    if bpp is None:
        raise ValueError(f"unknown format {fmt}")
    # Instance data after the names is packed (unaligned); m_width/m_height are adjacent u32s.
    w = h = 0
    mips = 1
    for off in range(tail, min(tail + 64, len(hdr) - 8)):
        cw, ch = struct.unpack_from("<II", hdr, off)
        if not (1 <= cw <= 16384 and 1 <= ch <= 16384):
            continue
        if int(cw * ch * bpp) == tex_size:
            w, h = cw, ch
            break
        if mip_chain_size(cw, ch, bpp) == tex_size:
            w, h, mips = cw, ch, mip_count(cw, ch)
            break
    if not w:
        raise ValueError(f"no width/height matching {fmt} {tex_size} bytes")
    return {"name": name, "format": fmt.decode(), "width": w, "height": h, "mips": mips, "header": hdr,
            "pixels": b[-tex_size:]}


def mip_count(w, h):
    n = 1
    while w > 1 or h > 1:
        w, h, n = max(1, w // 2), max(1, h // 2), n + 1
    return n


def level_size(w, h, bpp):
    if bpp < 4:  # block compressed: 4x4 blocks, bpp = bytes per pixel
        return max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * int(16 * bpp)
    return w * h * int(bpp)


def mip_chain_size(w, h, bpp):
    total = 0
    for _ in range(mip_count(w, h)):
        total += level_size(w, h, bpp)
        w, h = max(1, w // 2), max(1, h // 2)
    return total


def build_mips(img, fmt):
    """Encode a full mip chain for an RGBA/L PIL image (box-filtered down to 1x1)."""
    from PIL import Image

    out = b""
    cur = img
    while True:
        w, h = cur.size
        rgba = fmt.startswith("RGBA8")
        bw, bh = (w, h) if rgba else (max(4, w), max(4, h))     # only block formats need whole 4x4 blocks
        lvl = cur if (bw, bh) == (w, h) else cur.resize((bw, bh), Image.NEAREST)
        px, py = -bw % 4, -bh % 4
        if (px or py) and not rgba:  # partial blocks: repeat the edge pixels (level_size counts whole blocks)
            a = np.asarray(lvl)
            a = np.pad(a, ((0, py), (0, px)) + ((0, 0),) * (a.ndim - 2), mode="edge")
            lvl = Image.fromarray(a, lvl.mode)
        out += encode_level(lvl, fmt)
        if w == 1 and h == 1:
            break
        cur = cur.resize((max(1, w // 2), max(1, h // 2)), Image.BOX)
    return out


def encode_level(img, f):
    if f.startswith("RGBA8"):
        return img.convert("RGBA").tobytes()
    if f == "BC4":
        return bc4_encode(np.asarray(img.convert("L")))
    if f == "BC5":
        return bc5_encode(np.asarray(img.convert("RGB"))[..., :2])
    if f.startswith("BC7"):
        return bc7_encode(np.asarray(img.convert("RGBA")))
    if f in ("DXT5", "BC3", "BC3_SRGB"):
        return bc3_encode(np.asarray(img.convert("RGBA")))
    raise SystemExit(f"encode {f} not supported")


# ---- block decoders/encoders (numpy) ----
def _bc4_palette(e0, e1):
    e0 = e0.astype(np.int32)
    e1 = e1.astype(np.int32)
    pal = np.zeros(e0.shape + (8,), np.int32)
    pal[..., 0], pal[..., 1] = e0, e1
    hi = e0 > e1
    for i in range(1, 7):
        pal[..., i + 1] = np.where(hi, ((7 - i) * e0 + i * e1) // 7, pal[..., i + 1])
    for i in range(1, 5):
        pal[..., i + 1] = np.where(~hi, ((5 - i) * e0 + i * e1) // 5, pal[..., i + 1])
    pal[..., 6] = np.where(~hi, 0, pal[..., 6])
    pal[..., 7] = np.where(~hi, 255, pal[..., 7])
    return pal


def bc4_decode(data, w, h):
    blk = np.frombuffer(data, np.uint8).reshape(h // 4, w // 4, 8)
    pal = _bc4_palette(blk[..., 0], blk[..., 1])
    bits = np.zeros(blk.shape[:2], np.uint64)
    for k in range(6):
        bits |= blk[..., 2 + k].astype(np.uint64) << np.uint64(8 * k)
    idx = np.stack([(bits >> np.uint64(3 * i)) & np.uint64(7) for i in range(16)], -1).astype(np.int64)
    px = np.take_along_axis(pal, idx, -1).reshape(h // 4, w // 4, 4, 4)
    return px.transpose(0, 2, 1, 3).reshape(h, w).astype(np.uint8)


def bc4_encode(img):
    h, w = img.shape
    t = img.reshape(h // 4, 4, w // 4, 4).transpose(0, 2, 1, 3).reshape(h // 4, w // 4, 16).astype(np.int32)
    e0, e1 = t.max(-1), t.min(-1)
    pal = _bc4_palette(e0, e1)  # e0 >= e1 -> 8-value mode when e0 > e1
    idx = np.abs(t[..., :, None] - pal[..., None, :]).argmin(-1).astype(np.uint64)
    bits = np.zeros(e0.shape, np.uint64)
    for i in range(16):
        bits |= idx[..., i] << np.uint64(3 * i)
    out = np.zeros(e0.shape + (8,), np.uint8)
    out[..., 0], out[..., 1] = e0, e1
    for k in range(6):
        out[..., 2 + k] = ((bits >> np.uint64(8 * k)) & np.uint64(0xFF)).astype(np.uint8)
    return out.tobytes()


def bc1_encode(rgb):
    """BC1 colour blocks (4-colour mode): endpoints = the block's per-channel max/min (565), nearest palette index."""
    h, w = rgb.shape[:2]
    t = rgb.reshape(h // 4, 4, w // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(h // 4, w // 4, 16, 3).astype(np.int32)
    hi, lo = t.max(2), t.min(2)

    def to565(c):
        return ((c[..., 0] * 31 + 127) // 255 << 11) | ((c[..., 1] * 63 + 127) // 255 << 5) | ((c[..., 2] * 31 + 127) // 255)

    def from565(v):
        r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
        return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1)

    c0, c1 = to565(hi), to565(lo)
    swap = c0 < c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    p0, p1 = from565(c0), from565(c1)
    pal = np.stack([p0, p1, (2 * p0 + p1) // 3, (p0 + 2 * p1) // 3], -2)          # (bh, bw, 4, 3)
    d = ((t[:, :, :, None, :] - pal[:, :, None, :, :]) ** 2).sum(-1)
    idx = d.argmin(-1)
    idx = np.where((c0 == c1)[..., None], 0, idx).astype(np.uint32)            # flat block: index 0 everywhere
    bits = np.zeros(c0.shape, np.uint32)
    for i in range(16):
        bits |= idx[..., i] << np.uint32(2 * i)
    out = np.zeros(c0.shape + (8,), np.uint8)
    out[..., 0], out[..., 1] = c0 & 0xFF, c0 >> 8
    out[..., 2], out[..., 3] = c1 & 0xFF, c1 >> 8
    for k in range(4):
        out[..., 4 + k] = (bits >> np.uint32(8 * k)) & np.uint32(0xFF)
    return out.reshape(-1, 8)


def bc3_encode(rgba):
    """BC3 / DXT5: BC4 alpha block (8 B) then BC1 colour block (8 B) per 4x4 block."""
    a = np.frombuffer(bc4_encode(rgba[..., 3]), np.uint8).reshape(-1, 8)
    return np.concatenate([a, bc1_encode(rgba[..., :3])], 1).tobytes()


def bc5_encode(rg):
    r = np.frombuffer(bc4_encode(rg[..., 0]), np.uint8).reshape(-1, 8)
    g = np.frombuffer(bc4_encode(rg[..., 1]), np.uint8).reshape(-1, 8)
    return np.concatenate([r, g], 1).tobytes()


_BC7_W4 = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64], np.int32)


def bc7_encode(rgba):
    """BC7 mode 6 (one subset, RGBA 7.7.7.7 + p-bit endpoints, 4-bit indices). Good for smooth maps. Each different
    block is encoded once: see-through and flat areas repeat a lot."""
    h, w, _ = rgba.shape
    t = np.ascontiguousarray(rgba.reshape(h // 4, 4, w // 4, 4, 4).transpose(0, 2, 1, 3, 4)).reshape(-1, 16, 4)
    _, first, back = np.unique(t.reshape(len(t), 64).view("V64").ravel(), return_index=True, return_inverse=True)
    t = t[first]
    out = np.concatenate(list(POOL.map(_bc7_blocks, [t[i:i + 4096] for i in range(0, len(t), 4096)])))
    return out[back].tobytes()


def _bc7_blocks(t):
    """(n, 16, 4) uint8 pixels -> (n, 2) uint64, the 128-bit blocks."""
    n = len(t)
    t = t.astype(np.int32)
    mean = t.mean(1, keepdims=True)
    cen = t - mean
    # principal axis via a few power iterations on the covariance
    cov = np.einsum("bki,bkj->bij", cen, cen).astype(np.float64)
    v = np.ones((n, 4)) / 2.0
    for _ in range(8):
        v = np.einsum("bij,bj->bi", cov, v)
        v /= np.linalg.norm(v, axis=1, keepdims=True) + 1e-9
    proj = np.einsum("bki,bi->bk", cen, v)
    lo = np.clip(np.rint(mean[:, 0] + proj.min(1)[:, None] * v), 0, 255)
    hi = np.clip(np.rint(mean[:, 0] + proj.max(1)[:, None] * v), 0, 255)

    def quant(e):  # best 7-bit + shared p-bit per endpoint
        q = [np.clip(np.rint((e - p) / 2.0), 0, 127).astype(np.int32) for p in (0, 1)]
        val = [(a << 1) | p for p, a in enumerate(q)]
        one = ((val[1] - e) ** 2).sum(1) < ((val[0] - e) ** 2).sum(1)
        return np.where(one[:, None], q[1], q[0]), one.astype(np.uint64), np.where(one[:, None], val[1], val[0])

    q0, p0, e0 = quant(lo)
    q1, p1, e1 = quant(hi)
    pal = (((64 - _BC7_W4)[None, :, None] * e0[:, None, :] + _BC7_W4[None, :, None] * e1[:, None, :] + 32) >> 6
           ).astype(np.float32)
    # nearest palette entry: |p|^2 - 2 t.p (whole numbers under 2^24, so float32 is exact)
    idx = ((pal * pal).sum(-1)[:, None, :] - 2 * np.matmul(t.astype(np.float32), pal.transpose(0, 2, 1))).argmin(-1)
    swap = idx[:, 0] >= 8  # anchor index MSB must be 0
    q0, q1 = (np.where(swap[:, None], a, b).astype(np.uint64) for a, b in ((q1, q0), (q0, q1)))
    p0, p1 = np.where(swap, p1, p0), np.where(swap, p0, p1)
    idx = np.where(swap[:, None], 15 - idx, idx).astype(np.uint64)
    u = np.uint64
    a = np.full(n, 64, u) | p0 << u(63)                      # low word: mode, 7-bit endpoint pairs, p-bit
    for ch in range(4):
        a |= q0[:, ch] << u(7 + 14 * ch) | q1[:, ch] << u(14 + 14 * ch)
    b = p1 | idx[:, 0] << u(1)                               # high word: p-bit, 3-bit anchor index, 4-bit indices
    for k in range(1, 16):
        b |= idx[:, k] << u(4 * k)
    return np.stack([a, b], 1).astype("<u8")


def to_image(t):
    from PIL import Image

    w, h, f, px = t["width"], t["height"], t["format"], t["pixels"]
    px = px[: level_size(w, h, FORMATS[f.encode()])]  # top mip only
    if f.startswith("RGBA8"):
        return Image.frombytes("RGBA", (w, h), px)
    if f == "BC4":
        return Image.fromarray(bc4_decode(px, w, h), "L")
    if f == "BC5":
        r = bc4_decode(b"".join(px[i : i + 8] for i in range(0, len(px), 16)), w, h)
        g = bc4_decode(b"".join(px[i + 8 : i + 16] for i in range(0, len(px), 16)), w, h)
        return Image.fromarray(np.dstack([r, g, np.full_like(r, 255)]), "RGB")
    if f.startswith("BC7"):
        import io

        dds = _dds_header(w, h, 99 if f.endswith("SRGB") else 98, len(px)) + px  # DXGI BC7_UNORM(_SRGB)
        return Image.open(io.BytesIO(dds)).convert("RGBA")
    dxgi = {"BC3": 77, "DXT5": 77, "BC3_SRGB": 78, "BC1": 71, "DXT1": 71, "BC1_SRGB": 72}.get(f)
    if dxgi:                                       # export only (no encoder for these yet)
        import io

        dds = _dds_header(w, h, dxgi, len(px)) + px
        return Image.open(io.BytesIO(dds)).convert("RGBA")
    raise ValueError(f"export of {f} not supported")


def _dds_header(w, h, dxgi, size):
    hdr = struct.pack("<4sIIIIIII44x", b"DDS ", 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000, h, w, size, 0, 1)
    pf = struct.pack("<II4s20x", 32, 0x4, b"DX10")
    caps = struct.pack("<I16x", 0x1000)
    dx10 = struct.pack("<IIIII", dxgi, 3, 0, 1, 0)
    return hdr + pf + caps + dx10


def from_image(t, path):
    from PIL import Image

    img = path if hasattr(path, "size") else Image.open(path)   # a PIL image or a file path
    if img.size != (t["width"], t["height"]):
        raise SystemExit(f"{getattr(path, 'filename', '') or path} is {img.size}, texture is {t['width']}x{t['height']}")
    if t.get("mips", 1) > 1:
        return build_mips(img, t["format"])
    return encode_level(img, t["format"])


def main(a):
    if len(a) < 3:
        raise SystemExit(__doc__)
    cmd = a[1]
    if cmd == "info":
        for p in a[2:]:
            _, b = load(p)
            t = parse(b)
            print(f"{Path(p).name}: {t['format']} {t['width']}x{t['height']} pixels={len(t['pixels'])} header={len(t['header'])}")
    elif cmd == "export" and len(a) == 4:
        t = parse(load(a[2])[1])
        to_image(t).save(a[3])
        print(f"{a[2]} -> {a[3]} ({t['format']} {t['width']}x{t['height']})")
    elif cmd == "import" and len(a) == 5:
        raw, b = load(a[2])
        t = parse(b)
        px = from_image(t, a[3])
        assert len(px) == len(t["pixels"])
        new = t["header"] + px
        out = deflate(new)
        assert inflate(out) == new
        Path(a[4]).write_bytes(out)
        print(f"{a[3]} -> {a[4]} ({t['format']} {t['width']}x{t['height']}, {len(out)} bytes)")
    elif cmd == "check":
        for p in a[2:]:
            raw = Path(p).read_bytes()
            b = inflate(raw)
            t = parse(b)
            exact = [lv for lv in range(10) if deflate(b, lv) == raw]
            print(f"{Path(p).name}: {t['format']} {t['width']}x{t['height']}, re-deflate byte-exact at {exact or 'no level'}")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
