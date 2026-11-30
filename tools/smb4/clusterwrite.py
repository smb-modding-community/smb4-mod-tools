"""PhyreEngine cluster WRITER (SMB4, D3D12): decode a cluster into editable parts, edit, write it back.

    d = clusterwrite.decode(bytes)          # -> Decoded (header, namespace, lists, tail, fixups, gpu)
    clusterwrite.set_string(d, li, obj, source, "New text")   # size-changing string edit (see below)
    out = clusterwrite.write(d)             # -> bytes; fixup tables re-encoded with fixups.encode (pack type 5)

Layout written (knowledge-base/formats/cluster.md):
  header 0x58 | namespace (copied as-is) | N instance-list headers (10 u32) | per list: packed objects, arrays
  | user-fixup data | user fixups (12 B) | header class ids (u32) | header class children (16 B)
  | pointer-array fixups | pointer fixups | array fixups | GPU buffers (copied as-is)

Recomputed on write: header 0x08 namespace size, 0x10 list count, 0x14..0x34 fixup table sizes/counts,
pointers-in-arrays total, user fixup count/data size, 0x38 total data size, 0x3C/0x40 class id/child counts;
per list: size, objectsSize, arraysSize, array/pointer/pointer-array fixup counts. Everything else is copied.

Size-changing edits work on a list's ARRAY area (strings, PSharray data, pointer arrays): `splice_array` replaces a
byte range and shifts every array / pointer-array fixup of that list that points after it. Pointer fixups address
objects by index (target, array_index), never by array-area byte offset, so they need no change; pointers INTO the
array area are 'pointers in arrays': per list, pointersInArrays = sum of that list's pointer-array element counts
(checked on every lab cluster), recomputed on write.
Lists of objects are not resized here (see `append_bytes_array` for adding a new array; new objects: not yet).
"""
import struct
from dataclasses import dataclass, field

from . import fixups as F
from .cluster import Cluster

TABLES = ('pointer_array', 'pointer', 'array')
_SIZE_OFF = {'pointer_array': 0x24, 'pointer': 0x1C, 'array': 0x14}
_COUNT_OFF = {'pointer_array': 0x28, 'pointer': 0x20, 'array': 0x18}
_COL = {'pointer_array': 8, 'pointer': 7, 'array': 6}   # per-list header column holding that table's count


@dataclass
class ListData:
    header: list            # 10 u32 (classID, count, size, objectsSize, arraysSize, pointersInArrays, array,
                            #         pointer, pointer-array fixup counts, dynamicOverAllocKey)
    objects: bytearray
    arrays: bytearray
    class_name: str = ''

    @property
    def count(self):
        return self.header[1]


@dataclass
class Decoded:
    header: list            # 22 u32 (0x00..0x54)
    namespace: bytes
    lists: list             # [ListData]
    user_data: bytes
    user: list              # [(typeId, size, offset)]
    class_ids: list         # [u32]
    children: list          # [(typeId, offset, flags, count)]
    fixups: dict            # table -> per-list [fixup dict] (format of smb4.fixups.decode)
    gpu: bytes
    raw_tables: dict = field(default_factory=dict, repr=False)   # the game's own encoded tables (byte-exact reuse)

    def array_area(self, li):
        return self.lists[li].arrays


def decode(data) -> Decoded:
    c = data if isinstance(data, Cluster) else Cluster(bytes(data))
    b = c.data
    u = lambda o: struct.unpack_from('<I', b, o)[0]
    if u(0x04) != 0x58:
        raise ValueError(f'header size {u(0x04):#x}, expected 0x58')
    t = F.tail_offsets(c)
    lists = [ListData(list(l.header), bytearray(b[l.objects:l.arrays]), bytearray(b[l.arrays:l.end]), l.class_name)
             for l in c.lists]
    return Decoded(
        header=list(struct.unpack_from('<22I', b, 0)),
        namespace=bytes(b[0x58:0x58 + c.namespace_size]),
        lists=lists,
        user_data=bytes(b[t['user_data']:t['user']]),
        user=[struct.unpack_from('<3I', b, t['user'] + 12 * i) for i in range(u(0x30))],
        class_ids=list(struct.unpack_from(f'<{u(0x3C)}I', b, t['class_ids'])),
        children=[struct.unpack_from('<4I', b, t['children'] + 16 * i) for i in range(u(0x40))],
        fixups={k: F.decode(c, k) for k in TABLES},
        gpu=bytes(b[t['end']:]),
        raw_tables={k: bytes(b[t[k]:t[k] + u(_SIZE_OFF[k])]) for k in TABLES},
    )


class _Counts:
    """Duck-typed stand-in for Cluster.lists so fixups.encode/decode_bytes see the new object counts."""
    def __init__(self, d):
        self.lists = [_L(l) for l in d.lists]


class _L:
    def __init__(self, l):
        self.count = l.count
        self.header = l.header


def class_alignments(d: Decoded):
    """Per instance list: its class alignment, 1 << (classRecord[1] >> 28) (4/8/16/32 seen)."""
    ns = d.namespace
    nt, nc = struct.unpack_from('<2I', ns, 8)          # = file 0x60/0x64
    p = 0x20 + 4 * nt                                   # = file 0x78 + types
    recs = [struct.unpack_from('<9I', ns, p + 36 * i) for i in range(nc)]
    return [1 << (recs[l.header[0] - 1][1] >> 28) for l in d.lists]


def realign(d: Decoded):
    """Zero-pad each list's array area so the next list starts at a multiple of its class alignment (offset from the
    data start). Holds for all 11,308 lists in the 58 lab clusters; a size-changing edit breaks it otherwise. Only
    adds padding, so an unedited cluster is unchanged."""
    al = class_alignments(d)
    off = 0
    for i, l in enumerate(d.lists):
        off += len(l.objects) + len(l.arrays)
        if i + 1 < len(d.lists):
            pad = -off % al[i + 1]
            if pad:
                l.arrays += bytes(pad)
                off += pad


def write(d: Decoded, reuse_tables=False) -> bytes:
    """Bytes of the cluster. reuse_tables=True keeps the game's own encoded fixup tables when a table's fixups are
    unchanged (byte-exact output for an unedited cluster); default re-encodes every table with our encoder."""
    realign(d)
    for li, l in enumerate(d.lists):
        h = l.header
        h[2] = len(l.objects) + len(l.arrays)
        h[3] = len(l.objects)
        h[4] = len(l.arrays)
        for k in TABLES:
            h[_COL[k]] = len(d.fixups[k][li])
        h[5] = sum(f['count'] for f in d.fixups['pointer_array'][li])
    view = _Counts(d)
    tables = {}
    for k in TABLES:
        if reuse_tables and k in d.raw_tables:
            try:
                same = F.decode_bytes(view, k, d.raw_tables[k]) == d.fixups[k]
            except (ValueError, IndexError):
                same = False
            if same:
                tables[k] = d.raw_tables[k]
                continue
        tables[k] = F.encode(view, k, d.fixups[k])

    H = list(d.header)
    H[1] = 0x58
    H[2] = len(d.namespace)
    H[4] = len(d.lists)
    for k in TABLES:
        H[_SIZE_OFF[k] // 4] = len(tables[k])
        H[_COUNT_OFF[k] // 4] = sum(map(len, d.fixups[k]))
    H[0x2C // 4] = sum(l.header[5] for l in d.lists)
    H[0x30 // 4] = len(d.user)
    H[0x34 // 4] = len(d.user_data)
    H[0x38 // 4] = sum(len(l.objects) + len(l.arrays) for l in d.lists)
    H[0x3C // 4] = len(d.class_ids)
    H[0x40 // 4] = len(d.children)

    out = bytearray(struct.pack('<22I', *H))
    out += d.namespace
    for l in d.lists:
        out += struct.pack('<10I', *l.header)
    for l in d.lists:
        out += l.objects
        out += l.arrays
    out += d.user_data
    for x in d.user:
        out += struct.pack('<3I', *x)
    out += struct.pack(f'<{len(d.class_ids)}I', *d.class_ids)
    for x in d.children:
        out += struct.pack('<4I', *x)
    for k in TABLES:
        out += tables[k]
    out += d.gpu
    return bytes(out)


# --- comparing ----------------------------------------------------------------------------------------------------
# Header words the writer recomputes from content; compare() checks them against the content, not the input.
def compare(a: Decoded, b: Decoded):
    """List of differences between two decoded clusters (empty = same content). Table byte sizes may differ."""
    diffs = []
    skip = {_SIZE_OFF[k] // 4 for k in TABLES}
    for i, (x, y) in enumerate(zip(a.header, b.header)):
        if i not in skip and x != y:
            diffs.append(f'header[{i * 4:#x}] {x} != {y}')
    for name in ('namespace', 'user_data', 'user', 'class_ids', 'children', 'gpu'):
        if getattr(a, name) != getattr(b, name):
            diffs.append(name)
    if len(a.lists) != len(b.lists):
        diffs.append(f'list count {len(a.lists)} != {len(b.lists)}')
    for i, (x, y) in enumerate(zip(a.lists, b.lists)):
        for name in ('header', 'objects', 'arrays'):
            if getattr(x, name) != getattr(y, name):
                diffs.append(f'list {i} {name}')
    for k in TABLES:
        if a.fixups[k] != b.fixups[k]:
            n = sum(1 for p, q in zip(a.fixups[k], b.fixups[k]) if p != q)
            diffs.append(f'{k} fixups differ in {n} lists')
    return diffs


# --- size-changing edits ------------------------------------------------------------------------------------------
def splice_array(d: Decoded, li, off, old_len, new: bytes, insert_before=True):
    """Replace arrays[off:off+old_len] of list li with `new`, shifting every array / pointer-array fixup of that list
    that points at or after off+old_len. With old_len > 0, fixups AT `off` keep pointing at `off` (the new bytes).
    With old_len == 0 (pure insert), fixups at `off` move with the old data when insert_before=True.
    A fixup pointing strictly inside the replaced range is an error. Returns the byte delta."""
    l = d.lists[li]
    end = off + old_len
    if not (0 <= off <= end <= len(l.arrays)):
        raise ValueError(f'range {off}+{old_len} outside list {li} arrays ({len(l.arrays)} B)')
    delta = len(new) - old_len
    move = []
    for k in ('array', 'pointer_array'):
        for f in d.fixups[k][li]:
            o = f['offset']
            if off < o < end:
                raise ValueError(f'{k} fixup {f} points inside the replaced range')
            if o > end or (o == end and (old_len > 0 or insert_before)):
                move.append(f)
    for f in move:
        f['offset'] += delta
    l.arrays[off:end] = new
    return delta


def string_at(d: Decoded, li, off):
    a = d.lists[li].arrays
    return bytes(a[off:a.index(0, off)]).decode('utf-8')


def find_array_fixup(d: Decoded, li, obj, source, member_flag=None):
    hits = [f for f in d.fixups['array'][li] if f['object'] == obj and f['source'] == source
            and (member_flag is None or f['member_flag'] == member_flag)]
    if len(hits) != 1:
        raise KeyError(f'list {li} object {obj} source {source}: {len(hits)} array fixups')
    return hits[0]


STRING_ALIGN = 2   # every PString starts at an even array offset (14,728/14,728 in localization.en-US); the game
                   # shows strings at odd offsets as blank (B1 in game, 2026-11-26). Keep starts and shifts even.


def set_string(d: Decoded, li, obj, source, text, member_flag=None):
    """Set a NUL-terminated string member (PString-style array: element count 0) to `text` (any length).
    In place when no other fixup shares the old string's bytes (shifts everything after it); otherwise the new string
    is appended at the end of the list's array area so the sharers keep the old one. Returns 'in place'/'appended'.
    The new bytes are NUL-padded so string starts stay multiples of STRING_ALIGN."""
    f = find_array_fixup(d, li, obj, source, member_flag)
    if f['count'] != 0:
        raise ValueError('not a NUL-terminated string fixup (count != 0); use splice_array')
    a = d.lists[li].arrays
    off = f['offset']
    old_len = a.index(0, off) - off + 1
    new = text.encode('utf-8') + b'\0'
    shared = [g for k in ('array', 'pointer_array') for g in d.fixups[k][li]
              if g is not f and off <= g['offset'] < off + old_len]
    if shared:
        a += bytes(-len(a) % STRING_ALIGN)
        f['offset'] = len(a)
        a += new + bytes(-len(new) % STRING_ALIGN)
        return 'appended'
    new += bytes(-(len(new) - old_len) % STRING_ALIGN)   # keep the shift even
    splice_array(d, li, off, old_len, new)
    return 'in place'


def append_bytes_array(d: Decoded, li, data: bytes):
    """Append raw bytes at the end of list li's array area; returns their offset (point a new fixup at it)."""
    a = d.lists[li].arrays
    off = len(a)
    a += data
    return off
