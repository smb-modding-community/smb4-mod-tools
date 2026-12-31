"""stains.bin: all the stains add-on knows, made on the player's own PC.

    write(path, game, numbers, stainmask.layouts(wardrobe), {5: fieldmap.load(5, assets)})      # numbers: {name: value} for all of NUMBERS
    read(path)["layouts"]

Little endian, no gaps:
    "SMBS", u32 VERSION, u64 size of the exe, u32 its PE time stamp, u32 per NUMBERS, f32 fall_height (0 = off)
    f32: COLOURS (3 grounds x RGB), THIN (same), BITE (3), GROW (9), CAP (jersey, pants)
    u32 count, then per layout: u8 part (0 jersey, 1 pants), 128x128 bits outline, 256x256 bytes "leg", 256x256 bytes "front"
    u32 count, then per park: u8 number, u8 turf, 6 f32 place -> map (2 rows of 3), 1024x1024 bits (1 = grass)
Bits: the first dot is bit 0 of the first byte. Rows from the top (row = v).
"""
import contextlib
import os
import struct

from . import fieldmap as F, stainmask as S

import numpy as np

VERSION = 1
NUMBERS = ("sim_class", "rend_class", "sim_rend", "rend_file", "rend_place", "rend_tree", "tree_main", "tree_run", "m_count", "m_nodes", "m_current", "node_id",
           "a_runner", "a_dive", "a_catch1", "a_catch2", "a_catch3", "a_catch4", "a_throw", "r_feet", "r_head", "r_swim", "r_hook", "r_over", "r_outside")
PARTS = tuple(S.CAP)
HEAD = struct.Struct(f"<4sIQI{len(NUMBERS)}If{9 + 9 + 3 + 9 + 2}f")
LAYOUT, PARK = 1 + S.OUTLINE ** 2 // 8 + len(S.KINDS) * S.SIZE ** 2, 2 + 24 + F.SIZE ** 2 // 8


def size(layouts, parks):
    return HEAD.size + 8 + layouts * LAYOUT + parks * PARK


def game_id(path):
    """Which version of the game a program file is: the add-on compares this with the running game's."""
    with open(path, "rb") as f:
        f.seek(60)
        at = struct.unpack("<I", f.read(4))[0]
        f.seek(at)
        sign, stamp = struct.unpack("<4s4xI", f.read(12))
    if sign != b"PE\0\0":
        raise ValueError(f"not a program: {path}")
    return {"size": os.path.getsize(path), "stamp": stamp}


def write(path, game, numbers, layouts, fields, fall_height=0.0):
    """game: the game_id the numbers belong to, not simply the installed one: with another game the add-on must stay off."""
    wrong = set(NUMBERS) ^ set(numbers)
    if wrong:
        raise ValueError(f"missing or unknown numbers: {', '.join(sorted(wrong))}")
    bits = lambda a: np.packbits(a, bitorder="little").tobytes()
    out = [HEAD.pack(b"SMBS", VERSION, game["size"], game["stamp"], *(numbers[k] for k in NUMBERS), fall_height,
                     *(x for t in (S.COLOURS, S.THIN) for g in S.GROUNDS for x in t[g]), *(S.BITE[g] for g in S.GROUNDS), *S.GROW, *S.CAP.values()),
           struct.pack("<I", len(layouts))]
    for l in layouts:
        out += [bytes([PARTS.index(l.part)]), bits(l.outline), *(l.masks[k].tobytes() for k in S.KINDS)]
    out.append(struct.pack("<I", len(fields)))
    for n, f in sorted(fields.items()):
        out += [struct.pack("<2B6f", n, f.turf, *f.to_map.ravel()), bits(f.grass)]
    data = b"".join(out)
    if len(data) != size(len(layouts), len(fields)):
        raise ValueError("a shape or a field map has another size than the file's layout")
    try:
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(path + ".tmp")                # on a full disk it would keep the last free bytes
        raise


def read(path):
    with open(path, "rb") as f:
        data = f.read()
    try:
        magic, version, length, stamp, *v = HEAD.unpack_from(data)
        n = struct.unpack_from("<I", data, HEAD.size)[0]
        parks = struct.unpack_from("<I", data, HEAD.size + 4 + n * LAYOUT)[0]
    except struct.error:
        raise ValueError(f"cut short: {path}") from None
    if (magic, version, len(data)) != (b"SMBS", VERSION, size(n, parks)):
        raise ValueError(f"not a stains file of version {VERSION}: {path}")
    numbers, (fall, *v) = dict(zip(NUMBERS, v)), v[len(NUMBERS):]
    raw = lambda at, count: np.frombuffer(data, np.uint8, count, at)
    bits = lambda at, w: np.unpackbits(raw(at, w * w // 8), bitorder="little").reshape(w, w).astype(bool)
    rgb = lambda i: {g: np.float64(v[i + 3 * k:i + 3 * k + 3]) for k, g in enumerate(S.GROUNDS)}
    layouts, fields = [], {}
    for i in range(n):
        at = HEAD.size + 4 + i * LAYOUT
        masks = {k: raw(at + 1 + S.OUTLINE ** 2 // 8 + j * S.SIZE ** 2, S.SIZE ** 2).reshape(S.SIZE, S.SIZE) for j, k in enumerate(S.KINDS)}
        layouts.append(S.Layout("", PARTS[data[at]], bits(at + 1, S.OUTLINE), masks, []))
    for i in range(parks):
        at = HEAD.size + 8 + n * LAYOUT + i * PARK
        number, turf, *m = struct.unpack_from("<2B6f", data, at)
        fields[number] = F.Field(np.float64(m).reshape(2, 3), bits(at + 26, F.SIZE), bool(turf))
    return {"size": length, "stamp": stamp, "numbers": numbers, "fall_height": fall, "colours": rgb(0), "thin": rgb(9),
            "bite": dict(zip(S.GROUNDS, v[18:21])), "grow": v[21:30], "cap": dict(zip(PARTS, v[30:32])), "layouts": layouts, "fields": fields}
