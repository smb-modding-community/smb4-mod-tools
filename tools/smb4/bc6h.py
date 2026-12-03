"""BC6H (DXGI BC6H_UF16, unsigned half-float HDR) block codec in numpy: a full decoder (all 14 modes) and an encoder
that writes the four one-region modes (11-14: 10-bit plain endpoints, 11/9, 12/8 and 16/4 base/delta), picking per
block the mode with the lowest error. Used for the parks' baked direct lightmaps (BakedDirect_NNNN, BC6H in each
StadiumNNx.plv level); formats/stadium_visual.md.

    rgb = decode(data, w, h)             # -> float32 (h, w, 3), linear, >= 0 (blocks of 4x4, w/h padded up)
    data = encode(rgb)                   # float (h, w, 3) with h, w multiples of 4 -> bytes (16 per block)
    chain = encode_chain(rgb, levels)    # full mip chain (box filter in linear light), levels down to 1x1

Block layout (D3D11 functional spec / Khronos data format spec): 128 bits read LSB first. Mode = 2 bits (0b00,
0b01) or 5 bits; then the endpoint bits in a mode-specific order, the 5-bit partition (two-region modes) and the
indices (3-bit with two regions, 4-bit with one; each region's anchor pixel stores one bit less). Endpoints are
integers in a 16-bit 'unquantized' domain; a texel = ((64 - w) * e0 + w * e1 + 32) >> 6, then (x * 31) >> 6 =
the half-float bit pattern. Checked against Pillow's own BC6H decoder (which clips to 0..1, 8-bit).
"""
import site
import sys

if not getattr(sys, "frozen", False):
    sys.path.append(site.getusersitepackages())
import numpy as np  # noqa: E402

# mode value (LSB-first) -> (layout, base bits, delta bits (r, g, b), transformed, regions)
# layout tokens: field[hi:lo] = bits lo..hi in stream order; field[lo:hi] (lo < hi, modes 13/14) = hi..lo.
_L = {
    0: ("m[1:0] gy[4] by[4] bz[4] rw[9:0] gw[9:0] bw[9:0] rx[4:0] gz[4] gy[3:0] gx[4:0] bz[0] gz[3:0] bx[4:0] "
        "bz[1] by[3:0] ry[4:0] bz[2] rz[4:0] bz[3] d[4:0]", 10, (5, 5, 5), True, 2),
    1: ("m[1:0] gy[5] gz[4] gz[5] rw[6:0] bz[0] bz[1] by[4] gw[6:0] by[5] bz[2] gy[4] bw[6:0] bz[3] bz[5] bz[4] "
        "rx[5:0] gy[3:0] gx[5:0] gz[3:0] bx[5:0] by[3:0] ry[5:0] rz[5:0] d[4:0]", 7, (6, 6, 6), True, 2),
    2: ("m[4:0] rw[9:0] gw[9:0] bw[9:0] rx[4:0] rw[10] gy[3:0] gx[3:0] gw[10] bz[0] gz[3:0] bx[3:0] bw[10] bz[1] "
        "by[3:0] ry[4:0] bz[2] rz[4:0] bz[3] d[4:0]", 11, (5, 4, 4), True, 2),
    6: ("m[4:0] rw[9:0] gw[9:0] bw[9:0] rx[3:0] rw[10] gz[4] gy[3:0] gx[4:0] gw[10] gz[3:0] bx[3:0] bw[10] bz[1] "
        "by[3:0] ry[3:0] bz[0] bz[2] rz[3:0] gy[4] bz[3] d[4:0]", 11, (4, 5, 4), True, 2),
    10: ("m[4:0] rw[9:0] gw[9:0] bw[9:0] rx[3:0] rw[10] by[4] gy[3:0] gx[3:0] gw[10] bz[0] gz[3:0] bx[4:0] bw[10] "
         "by[3:0] ry[3:0] bz[1] bz[2] rz[3:0] bz[4] bz[3] d[4:0]", 11, (4, 4, 5), True, 2),
    14: ("m[4:0] rw[8:0] by[4] gw[8:0] gy[4] bw[8:0] bz[4] rx[4:0] gz[4] gy[3:0] gx[4:0] bz[0] gz[3:0] bx[4:0] "
         "bz[1] by[3:0] ry[4:0] bz[2] rz[4:0] bz[3] d[4:0]", 9, (5, 5, 5), True, 2),
    18: ("m[4:0] rw[7:0] gz[4] by[4] gw[7:0] bz[2] gy[4] bw[7:0] bz[3] bz[4] rx[5:0] gy[3:0] gx[4:0] bz[0] gz[3:0] "
         "bx[4:0] bz[1] by[3:0] ry[5:0] rz[5:0] d[4:0]", 8, (6, 5, 5), True, 2),
    22: ("m[4:0] rw[7:0] bz[0] by[4] gw[7:0] gy[5] gy[4] bw[7:0] gz[5] bz[4] rx[4:0] gz[4] gy[3:0] gx[5:0] gz[3:0] "
         "bx[4:0] bz[1] by[3:0] ry[4:0] bz[2] rz[4:0] bz[3] d[4:0]", 8, (5, 6, 5), True, 2),
    26: ("m[4:0] rw[7:0] bz[1] by[4] gw[7:0] by[5] gy[4] bw[7:0] bz[5] bz[4] rx[4:0] gz[4] gy[3:0] gx[4:0] bz[0] "
         "gz[3:0] bx[5:0] by[3:0] ry[4:0] bz[2] rz[4:0] bz[3] d[4:0]", 8, (5, 5, 6), True, 2),
    30: ("m[4:0] rw[5:0] gz[4] bz[0] bz[1] by[4] gw[5:0] gy[5] by[5] bz[2] gy[4] bw[5:0] gz[5] bz[3] bz[5] bz[4] "
         "rx[5:0] gy[3:0] gx[5:0] gz[3:0] bx[5:0] by[3:0] ry[5:0] rz[5:0] d[4:0]", 6, (6, 6, 6), False, 2),
    3: ("m[4:0] rw[9:0] gw[9:0] bw[9:0] rx[9:0] gx[9:0] bx[9:0]", 10, (10, 10, 10), False, 1),
    7: ("m[4:0] rw[9:0] gw[9:0] bw[9:0] rx[8:0] rw[10] gx[8:0] gw[10] bx[8:0] bw[10]", 11, (9, 9, 9), True, 1),
    11: ("m[4:0] rw[9:0] gw[9:0] bw[9:0] rx[7:0] rw[10:11] gx[7:0] gw[10:11] bx[7:0] bw[10:11]", 12, (8, 8, 8),
         True, 1),
    15: ("m[4:0] rw[9:0] gw[9:0] bw[9:0] rx[3:0] rw[10:15] gx[3:0] gw[10:15] bx[3:0] bw[10:15]", 16, (4, 4, 4),
         True, 1),
}
FIELDS = ("rw", "gw", "bw", "rx", "gx", "bx", "ry", "gy", "by", "rz", "gz", "bz", "d", "m")
W3 = np.array([0, 9, 18, 27, 37, 46, 55, 64])
W4 = np.array([0, 4, 9, 13, 17, 21, 26, 30, 34, 38, 43, 47, 51, 55, 60, 64])
# BC6H's 32 two-region partitions (= BC7's first 32): bit i set = pixel i in region 1; anchors of region 1
PART2 = [0xCCCC, 0x8888, 0xEEEE, 0xECC8, 0xC880, 0xFEEC, 0xFEC8, 0xEC80, 0xC800, 0xFFEC, 0xFE80, 0xE800, 0xFFE8,
         0xFF00, 0xFFF0, 0xF000, 0xF710, 0x008E, 0x7100, 0x08CE, 0x008C, 0x7310, 0x3100, 0x8CCE, 0x088C, 0x3110,
         0x6666, 0x366C, 0x17E8, 0x0FF0, 0x718E, 0x399C]
ANCHOR2 = [15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15, 15,
           15, 2, 8, 2, 2, 8, 8, 15, 2, 8, 2, 2, 8, 8, 2, 2]
PART = np.array([[(m >> i) & 1 for i in range(16)] for m in PART2], np.int64)          # (32, 16)


def _layout(s):
    out = []
    for tok in s.split():
        f, r = tok[:-1].split("[")
        if ":" in r:
            a, b = map(int, r.split(":"))
            out += [(f, k) for k in (range(b, a + 1) if a > b else range(b, a - 1, -1))]
        else:
            out.append((f, int(r)))
    return out


LAYOUT = {m: (_layout(v[0]),) + v[1:] for m, v in _L.items()}
ONE_REGION = {11: 3, 12: 7, 13: 11, 14: 15}       # D3D mode number -> mode value (encoder)


def _bits(data):
    blk = np.frombuffer(bytes(data), np.uint8).reshape(-1, 16)
    return np.unpackbits(blk, axis=1, bitorder="little").astype(np.int64)                   # (n, 128)


def _num(bits, lo, n):
    return (bits[:, lo:lo + n] << np.arange(n)).sum(1)


def _sext(x, n):
    return np.where(x >= 1 << (n - 1), x - (1 << n), x)


def _unq(x, bits):
    if bits >= 15:
        return x
    return np.where(x == 0, 0, np.where(x == (1 << bits) - 1, 0xFFFF, ((x << 16) + 0x8000) >> bits))


def half_bits_to_float(h):
    return np.asarray(h, np.uint16).view(np.float16).astype(np.float32)


def decode_blocks(data):
    """-> (n, 16, 3) float32 texels of n BC6H_UF16 blocks (pixel order row-major inside each 4x4 block).
    Reserved modes decode to 0 (as the spec says)."""
    bits = _bits(data)
    n = len(bits)
    m2 = _num(bits, 0, 2)
    mode = np.where(m2 < 2, m2, _num(bits, 0, 5))
    out = np.zeros((n, 16, 3), np.float32)
    for mv, (lay, base, delta, tr, regions) in LAYOUT.items():
        sel = np.nonzero(mode == mv)[0]
        if not len(sel):
            continue
        b = bits[sel]
        f = {k: np.zeros(len(sel), np.int64) for k in FIELDS}
        for pos, (name, k) in enumerate(lay):
            f[name] |= b[:, pos] << k
        hdr = len(lay)
        E = np.zeros((len(sel), 4, 3), np.int64)        # w, x, y, z  x  r, g, b
        for c, ch in enumerate("rgb"):
            E[:, 0, c] = f[ch + "w"]
            for j, nm in enumerate("xyz"):
                v = f[ch + nm]
                E[:, j + 1, c] = (E[:, 0, c] + _sext(v, delta[c])) & ((1 << base) - 1) if tr else v
        E = _unq(E, base)
        if regions == 1:
            idx = np.zeros((len(sel), 16), np.int64)
            p = hdr
            for i in range(16):
                nb = 3 if i == 0 else 4
                idx[:, i] = _num(b, p, nb)
                p += nb
            w = W4[idx]                                                    # (k, 16)
            a, z = E[:, 0][:, None, :], E[:, 1][:, None, :]
            reg = np.zeros((len(sel), 16), np.int64)
        else:
            d = f["d"]
            reg = PART[d]                                                  # (k, 16)
            anc = np.array(ANCHOR2)[d]
            idx = np.zeros((len(sel), 16), np.int64)
            p = np.full(len(sel), hdr)
            for i in range(16):
                nb = np.where((i == 0) | (anc == i), 2, 3)
                val = np.zeros(len(sel), np.int64)
                for k in range(3):
                    take = k < nb
                    val |= np.where(take, b[np.arange(len(sel)), np.minimum(p + k, 127)], 0) << k
                idx[:, i] = val
                p = p + nb
            w = W3[idx]
            a = np.take_along_axis(E, (2 * reg)[:, :, None].repeat(3, 2), 1)
            z = np.take_along_axis(E, (2 * reg + 1)[:, :, None].repeat(3, 2), 1)
        v = ((64 - w)[:, :, None] * a + w[:, :, None] * z + 32) >> 6
        out[sel] = half_bits_to_float((v * 31) >> 6)
    return out


def decode(data, w, h):
    """One mip level -> float32 (h, w, 3)."""
    bw, bh = max(1, -(-w // 4)), max(1, -(-h // 4))
    px = decode_blocks(bytes(data)[:16 * bw * bh]).reshape(bh, bw, 4, 4, 3)
    return px.transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 3)[:h, :w]


def modes(data):
    """D3D mode number (1-14, 0 = reserved) of every block: what an encoder chose."""
    bits = _bits(data)
    m2 = _num(bits, 0, 2)
    mode = np.where(m2 < 2, m2, _num(bits, 0, 5))
    order = [0, 1, 2, 6, 10, 14, 18, 22, 26, 30, 3, 7, 11, 15]
    lut = np.zeros(32, np.int64)
    for i, mv in enumerate(order):
        lut[mv] = i + 1
    return lut[mode]


# ---- encoder -------------------------------------------------------------------------------------------------
def _to_unq(rgb):
    """linear float -> the 16-bit unquantized domain (float): half bits * 64 / 31."""
    h = np.clip(np.nan_to_num(np.asarray(rgb, np.float32), nan=0.0), 0, 65504).astype(np.float16).view(np.uint16)
    return np.minimum(h, 0x7BFF).astype(np.float64) * 64.0 / 31.0


def _quant(x, bits):
    """unq float -> nearest representable quantized value (int), per element."""
    mx = (1 << bits) - 1
    q0 = np.clip(np.floor(x * (1 << bits) / 65536.0), 0, mx).astype(np.int64)
    q1 = np.minimum(q0 + 1, mx)
    qm = np.maximum(q0 - 1, 0)
    best = q0
    err = np.abs(_unq(q0, bits) - x)
    for q in (q1, qm):
        e = np.abs(_unq(q, bits) - x)
        best = np.where(e < err, q, best)
        err = np.minimum(e, err)
    return best


def _palette(qa, qb, bits):
    """quantized endpoints (k,3) -> 16-entry palette in the unq domain AFTER the final *31>>6 (half bits), (k,16,3)."""
    a, b = _unq(qa, bits)[:, None, :], _unq(qb, bits)[:, None, :]
    v = ((64 - W4)[None, :, None] * a + W4[None, :, None] * b + 32) >> 6
    return (v * 31) >> 6


def _fit(X, qa, qb, mv, base, dbits, tr):
    """indices + legality + error for one mode. X (k,16,3) = target half bits (float)."""
    if tr:
        d = qb - qa
        lo, hi = -(1 << (dbits - 1)), (1 << (dbits - 1)) - 1
        qb = qa + np.clip(d, lo, hi)
    pal = _palette(qa, qb, base).astype(np.float64)                          # (k,16,3)
    err = ((X[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)            # (k,16px,16pal)
    idx = err.argmin(-1)
    flip = idx[:, 0] >= 8                                                   # anchor (pixel 0) must have MSB 0
    qa2, qb2 = np.where(flip[:, None], qb, qa), np.where(flip[:, None], qa, qb)
    idx = np.where(flip[:, None], 15 - idx, idx)
    ok = np.ones(len(X), bool)
    if tr:
        d = qb2 - qa2
        ok = np.all((d >= -(1 << (dbits - 1))) & (d <= (1 << (dbits - 1)) - 1), 1)
    e = np.take_along_axis(err, np.where(flip[:, None], 15 - idx, idx)[:, :, None], 2)[..., 0].sum(1)
    return qa2, qb2, idx, np.where(ok, e, np.inf)


def _pack(mv, lay, qa, qb, idx, dbits, tr):
    k = len(qa)
    bits = np.zeros((k, 128), np.uint8)
    f = {"m": np.full(k, mv)}
    for c, ch in enumerate("rgb"):
        f[ch + "w"] = qa[:, c]
        f[ch + "x"] = ((qb[:, c] - qa[:, c]) & ((1 << dbits) - 1)) if tr else qb[:, c]   # delta, two's complement
    for pos, (name, b) in enumerate(lay):
        bits[:, pos] = (f[name] >> b) & 1
    p = len(lay)
    for i in range(16):
        nb = 3 if i == 0 else 4
        for j in range(nb):
            bits[:, p + j] = (idx[:, i] >> j) & 1
        p += nb
    return np.packbits(bits, axis=1, bitorder="little")


def _endpoints(U, w):
    """Principal-axis end points of weighted point sets. U (..., 16, 3), w (..., 16) 0/1 -> (E0, E1) (..., 3)."""
    cnt = np.maximum(w.sum(-1, keepdims=True), 1)
    mean = (U * w[..., None]).sum(-2) / cnt
    C = (U - mean[..., None, :]) * w[..., None]
    cov = np.einsum("...pi,...pj->...ij", C, C)
    ax = np.full(mean.shape, 1 / np.sqrt(3))
    for _ in range(8):
        ax = np.einsum("...ij,...j->...i", cov, ax)
        ax /= np.maximum(np.linalg.norm(ax, axis=-1, keepdims=True), 1e-12)
    t = np.einsum("...pi,...i->...p", U - mean[..., None, :], ax)
    lo = np.where(w > 0, t, 1e30).min(-1)
    hi = np.where(w > 0, t, -1e30).max(-1)
    empty = lo > hi
    lo, hi = np.where(empty, 0, lo), np.where(empty, 0, hi)
    return mean + lo[..., None] * ax, mean + hi[..., None] * ax


def _one_region(U, X, modes_, iters):
    n = len(U)
    E0, E1 = _endpoints(U, np.ones(U.shape[:2]))
    best_e = np.full(n, np.inf)
    best = np.zeros((n, 16), np.uint8)
    for mnum in modes_:
        mv = ONE_REGION[mnum]
        lay, base, delta, tr, _ = LAYOUT[mv]
        e0, e1 = E0.copy(), E1.copy()
        for it in range(iters + 1):
            qa, qb = _quant(np.clip(e0, 0, 65535), base), _quant(np.clip(e1, 0, 65535), base)
            qa2, qb2, idx, err = _fit(X, qa, qb, mv, base, delta[0], tr)
            better = err < best_e
            if better.any():
                best[better] = _pack(mv, lay, qa2[better], qb2[better], idx[better], delta[0], tr)
                best_e = np.where(better, err, best_e)
            if it == iters:
                break
            # least squares end points for the chosen indices (unq domain)
            w = W4[idx] / 64.0
            A11 = ((1 - w) ** 2).sum(1); A12 = ((1 - w) * w).sum(1); A22 = (w ** 2).sum(1)
            det = A11 * A22 - A12 ** 2
            r0 = ((1 - w)[:, :, None] * U).sum(1); r1 = (w[:, :, None] * U).sum(1)
            okd = np.abs(det) > 1e-9
            sd = np.where(okd, det, 1)[:, None]
            e0 = np.where(okd[:, None], (A22[:, None] * r0 - A12[:, None] * r1) / sd, e0)
            e1 = np.where(okd[:, None], (A11[:, None] * r1 - A12[:, None] * r0) / sd, e1)
    return best, best_e


TWO_REGION = (1, 2, 10)        # D3D modes tried for two-region blocks: 10/5.5.5, 7/6.6.6, 6-bit plain end points
_MODE_VALUE = {1: 0, 2: 1, 3: 2, 4: 6, 5: 10, 6: 14, 7: 18, 8: 22, 9: 26, 10: 30}


def _two_region(U, X):
    """Best two-region encoding per block: partition picked by an unquantized line fit, then modes TWO_REGION."""
    n = len(U)
    reg = PART.astype(np.float64)                                             # (32,16): 1 = region 1
    Ub = np.broadcast_to(U[:, None], (n, 32, 16, 3))
    perr = np.zeros((n, 32))
    for r in (0, 1):
        w = np.broadcast_to(reg if r else 1 - reg, (n, 32, 16))
        a, b = _endpoints(Ub, w)
        ph = (a[..., None, :] + (W3 / 64.0)[None, None, :, None] * (b - a)[..., None, :]) * 31.0 / 64.0
        e = ((X[:, None, :, None, :] - ph[:, :, None, :, :]) ** 2).sum(-1).min(-1)       # (n,32,16)
        perr += (e * w).sum(-1)
    part = perr.argmin(1)
    R = PART[part]                                                             # (n,16)
    anc = np.array(ANCHOR2)[part]
    E = np.zeros((n, 4, 3))
    for r in (0, 1):
        a, b = _endpoints(U, (R == r).astype(np.float64))
        E[:, 2 * r], E[:, 2 * r + 1] = a, b
    best_e = np.full(n, np.inf)
    best = np.zeros((n, 16), np.uint8)
    rows = np.arange(n)
    for mnum in TWO_REGION:
        mv = _MODE_VALUE[mnum]
        lay, base, delta, tr, _ = LAYOUT[mv]
        D = np.array(delta)
        lo, hi = -(1 << (D - 1)), (1 << (D - 1)) - 1
        q = _quant(np.clip(E, 0, 65535), base)                                   # (n,4,3)
        if tr:                                                                   # x, y, z = w + delta (clipped)
            q[:, 1:] = q[:, :1] + np.clip(q[:, 1:] - q[:, :1], lo, hi)
        for _ in range(2):          # index; anchors need MSB 0, else swap that region's end points and redo
            V = _unq(q, base)
            a = np.take_along_axis(V, (2 * R)[:, :, None].repeat(3, 2), 1)
            z = np.take_along_axis(V, (2 * R + 1)[:, :, None].repeat(3, 2), 1)
            pal = ((((64 - W3)[None, None, :, None] * a[:, :, None] + W3[None, None, :, None] * z[:, :, None] + 32)
                    >> 6) * 31) >> 6
            err = ((X[:, :, None, :] - pal) ** 2).sum(-1)                          # (n,16,8)
            idx = err.argmin(-1)
            s0 = idx[:, 0] >= 4
            s1 = idx[rows, anc] >= 4
            if not (s0.any() or s1.any()):
                break
            q = q.copy()
            q[s0, 0], q[s0, 1] = q[s0, 1].copy(), q[s0, 0].copy()
            q[s1, 2], q[s1, 3] = q[s1, 3].copy(), q[s1, 2].copy()
        ok = (idx[:, 0] < 4) & (idx[rows, anc] < 4)
        if tr:
            d = q[:, 1:] - q[:, :1]
            ok &= np.all((d >= lo) & (d <= hi), (1, 2))
        e = np.where(ok, np.take_along_axis(err, idx[:, :, None], 2)[..., 0].sum(1), np.inf)
        better = e < best_e
        if better.any():
            best[better] = _pack2(mv, lay, q[better], idx[better], part[better], anc[better], D, tr)
            best_e = np.where(better, e, best_e)
    return best, best_e


def _pack2(mv, lay, q, idx, part, anc, D, tr):
    k = len(q)
    bits = np.zeros((k, 128), np.uint8)
    f = {"m": np.full(k, mv), "d": part}
    for c, ch in enumerate("rgb"):
        f[ch + "w"] = q[:, 0, c]
        for j, nm in enumerate("xyz"):
            f[ch + nm] = ((q[:, j + 1, c] - q[:, 0, c]) & ((1 << int(D[c])) - 1)) if tr else q[:, j + 1, c]
    for pos, (name, b) in enumerate(lay):
        bits[:, pos] = (f[name] >> b) & 1
    p = np.full(k, len(lay))
    rows = np.arange(k)
    for i in range(16):
        nb = np.where((i == 0) | (anc == i), 2, 3)
        for j in range(3):
            m = j < nb
            bits[rows[m], p[m] + j] = (idx[m, i] >> j) & 1
        p = p + nb
    return np.packbits(bits, axis=1, bitorder="little")


def encode_blocks(px, modes_=(11, 12, 13, 14), iters=2, two_region=True, chunk=2048):
    """(n, 16, 3) linear float texels -> (n, 16) uint8 BC6H_UF16 blocks. Every block tries the one-region modes
    (`modes_`); blocks whose error is not already small also try the two-region modes TWO_REGION (partition chosen
    by a line fit) and keep whichever has the lower error (squared error in half-float bits)."""
    px = np.asarray(px, np.float64)
    out = np.zeros((len(px), 16), np.uint8)
    for s in range(0, len(px), chunk):
        U = _to_unq(px[s:s + chunk])                                           # unq domain
        X = np.floor(U * 31.0 / 64.0 + 1e-6)                                   # target half bits
        b1, e1 = _one_region(U, X, modes_, iters)
        if two_region:
            hard = np.nonzero(e1 > 16 * 16 * 3)[0]                             # > ~4 half-float ULPs rms
            if len(hard):
                b2, e2 = _two_region(U[hard], X[hard])
                use = e2 < e1[hard]
                b1[hard[use]] = b2[use]
        out[s:s + chunk] = b1
    return out


def encode(rgb):
    """(h, w, 3) float, h and w multiples of 4 -> BC6H_UF16 bytes (blocks row-major)."""
    rgb = np.asarray(rgb, np.float64)
    h, w = rgb.shape[:2]
    if h % 4 or w % 4:
        raise ValueError(f"encode: {w}x{h} is not a multiple of 4 (pad first)")
    px = rgb.reshape(h // 4, 4, w // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3)
    return encode_blocks(px).tobytes()


def downsample(img, masked=False):
    """2x2 -> 1 box filter (1-pixel sides handled), linear. masked: average only the non-zero (covered) texels,
    as the parks' own lightmap chains do (mip 1 of BakedDirect_0103: RMS 0.015 vs 0.052 for a plain box)."""
    a = np.asarray(img, np.float64)
    h, w = a.shape[:2]
    h2, w2 = max(1, h // 2), max(1, w // 2)

    def box(x):
        return x[:h2 * (h // h2), :w2 * (w // w2)].reshape(h2, h // h2, w2, w // w2, *x.shape[2:]).mean((1, 3))
    if not masked:
        return box(a)
    m = (a.reshape(h, w, -1).max(-1) > 0).astype(np.float64)
    s, c = box(a * (m if a.ndim == 2 else m[..., None])), box(m)
    c = c if a.ndim == 2 else c[..., None]
    return np.where(c > 0, s / np.maximum(c, 1e-12), 0.0)


def pad4(img):
    """A level smaller than 4x4 (or not a multiple of 4) -> repeat the last row/column up to whole blocks (the
    decoder keeps the top-left w x h texels)."""
    h, w = img.shape[:2]
    H, W = max(4, -(-h // 4) * 4), max(4, -(-w // 4) * 4)
    return img[np.minimum(np.arange(H), h - 1)][:, np.minimum(np.arange(W), w - 1)]


def mip_levels(img, levels, masked=True):
    out, cur = [], np.asarray(img, np.float64)
    for i in range(levels):
        out.append(cur)
        if i + 1 < levels:
            cur = downsample(cur, masked)
    return out


def encode_chain(rgb, levels, masked=True):
    """Full mip chain -> bytes, levels as in the game's chains (down to 1x1). masked = coverage-weighted mips."""
    return b"".join(encode(pad4(m)) for m in mip_levels(rgb, levels, masked))


def decode_chain(data, w, h, levels):
    out, pos = [], 0
    for i in range(levels):
        lw, lh = max(1, w >> i), max(1, h >> i)
        n = max(1, -(-lw // 4)) * max(1, -(-lh // 4)) * 16
        out.append(decode(data[pos:pos + n], lw, lh))
        pos += n
    return out
