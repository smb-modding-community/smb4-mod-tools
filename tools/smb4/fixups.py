"""PhyreEngine cluster fixup tables (pointer, array, pointer-array): decoder.

Algorithm follows the packed-fixup decoder in eArmada8/ed8pkg2gltf (MIT licence, derived from uyjulian/ed8pkg2glb),
re-implemented here for SMB4. See knowledge-base/formats/cluster.md "Fixup tables".

File tail after the instance data (offsets from Cluster):
  user-fixup data (header 0x34 bytes) | user fixups (0x30 × 12 B: typeId, size, offset)
  | header class ids (0x3C × u32) | header class children (0x40 × 16 B: typeId, offset, flags, count)
  | pointer-array fixups (0x24 B) | pointer fixups (0x1C B) | array fixups (0x14 B)   -> end of file (no GPU data)

SMB4 instance-list header (10 u32): classID, count, size, objectsSize, arraysSize,
  pointersInArrays, arrayFixups, pointerFixups, pointerArrayFixups, ?.

Fixup records are dicts:
  source: member/offset value (VLQ >> 1), member_flag: low bit of the source VLQ (1 = raw offset, 0 = class member)
  object: source object index within its instance list
  array:   count, offset (offset = byte offset in the list's array area, count = elements)
  pointer: list (destination instance list), target (destination object index), dest_offset, array_index, user (id or None)
"""
import struct


def _vlq(b, p):
    r = s = 0
    while True:
        x = b[p]; p += 1
        r |= (x & 127) << s; s += 7
        if not x & 128:
            return r, p


class _Reader:
    def __init__(self, b, start, size):
        self.b, self.p, self.end = b, start, start + size

    def byte(self):
        x = self.b[self.p]; self.p += 1
        return x

    def vlq(self):
        v, self.p = _vlq(self.b, self.p)
        return v


def _read_source(r, f):
    som = r.vlq()
    f['source'] = som >> 1
    f['member_flag'] = som & 1


def _read_target(r, f, mask, pointer):
    if pointer:
        user = False
        if not mask & 16:
            u = r.vlq()
            user = u != 0
            f['user'] = u - 1 if user else None
        if not user:
            f['target'] = r.vlq()
            if not mask & 32:
                f['list'] = r.vlq()
            if not mask & 64:
                f['dest_offset'] = r.vlq()
        if not mask & 8:
            f['array_index'] = r.vlq()
    else:
        if not mask & 8:
            f['count'] = r.vlq()
        f['offset'] = r.vlq()


def _decode_list(r, nfix, nobj, pointer, out):
    start = len(out)
    while len(out) - start < nfix:
        tb = r.byte()
        kind, mask = tb & 7, (tb & ~7) | 1
        if nobj == 1:
            mask |= 2
        tmpl = {}
        _read_source(r, tmpl)
        if pointer:
            tmpl.update(target=0, list=0, dest_offset=0, array_index=0, user=None)
            if mask & 32:
                tmpl['list'] = r.vlq()
        else:
            tmpl.update(count=0, offset=0)

        def emit(obj, read_target, t=tmpl):
            f = dict(t); f['object'] = obj
            if read_target:
                _read_target(r, f, mask, pointer)
            out.append(f)
            return f

        def ids_inclusive():
            n = r.vlq()
            return [r.byte() if nobj < 256 else r.vlq() for _ in range(n)]

        if kind == 0:                                   # every object, each with its own target
            for i in range(nobj):
                emit(i, True)
        elif kind in (2, 3):                            # id list (inclusive / exclusive), then targets
            ids = ids_inclusive()
            if kind == 3:
                skip = set(ids); ids = [i for i in range(nobj) if i not in skip]
            fs = [emit(i, False) for i in ids]
            for f in fs:
                _read_target(r, f, mask, pointer)
        elif kind == 4:                                 # bitmask of objects
            nb = (nobj + 7) >> 3
            bm = r.b[r.p:r.p + nb]; r.p += nb
            for i in range(nobj):
                if bm[i >> 3] >> (i & 7) & 1:
                    emit(i, True)
        elif kind == 5:                                 # explicit records
            for _ in range(r.vlq()):
                f = dict(tmpl)
                if not mask & 1:
                    _read_source(r, f)
                f['object'] = r.vlq() if not mask & 2 else 0
                _read_target(r, f, mask, pointer)
                out.append(f)
        elif kind == 6:                                 # strided run
            obj, stride, n = r.vlq(), r.vlq(), r.vlq()
            for _ in range(n):
                emit(obj, True); obj += stride
        elif kind == 1:                                 # groups sharing a target
            end = len(out) + nobj
            while len(out) < end and len(out) - start < nfix:
                g = r.byte()
                t = dict(tmpl); _read_target(r, t, mask, pointer)
                if g in (2, 3):
                    ids = ids_inclusive()
                    if g == 3:
                        skip = set(ids); ids = [i for i in range(nobj) if i not in skip]
                    for i in ids:
                        emit(i, False, t)
                elif g == 4:
                    nb = (nobj + 7) >> 3
                    bm = r.b[r.p:r.p + nb]; r.p += nb
                    for i in range(nobj):
                        if bm[i >> 3] >> (i & 7) & 1:
                            emit(i, False, t)
                elif g == 6:
                    obj, stride, n = r.vlq(), r.vlq(), r.vlq()
                    for _ in range(n):
                        emit(obj, False, t); obj += stride
                else:
                    raise ValueError(f"group pack type {g} at {r.p - 1:#x}")
        else:
            raise ValueError(f"pack type {kind} at {r.p - 1:#x}")
    if len(out) - start != nfix:
        raise ValueError(f"list decoded {len(out) - start} fixups, expected {nfix}")


def tail_offsets(c):
    """File offsets of the tail blocks for a smb4.cluster.Cluster."""
    u = lambda o: struct.unpack_from("<I", c.data, o)[0]
    user_data = c.data_end
    user = user_data + u(0x34)
    class_ids = user + 12 * u(0x30)
    children = class_ids + 4 * u(0x3C)
    ptr_array = children + 16 * u(0x40)
    ptr = ptr_array + u(0x24)
    arr = ptr + u(0x1C)
    end = arr + u(0x14)
    return dict(user_data=user_data, user=user, class_ids=class_ids, children=children,
                pointer_array=ptr_array, pointer=ptr, array=arr, end=end)


# per-list header column for each table
_COL = {'pointer_array': 8, 'pointer': 7, 'array': 6}


def decode(c, table):
    """Decode one table ('pointer', 'array' or 'pointer_array'). Returns per-list lists of fixup dicts."""
    t = tail_offsets(c)
    size = {'pointer_array': 0x24, 'pointer': 0x1C, 'array': 0x14}[table]
    r = _Reader(c.data, t[table], struct.unpack_from("<I", c.data, size)[0])
    res = []
    for l in c.lists:
        out = []
        _decode_list(r, l.header[_COL[table]], l.count, table == 'pointer', out)
        res.append(out)
    if r.p != r.end:
        raise ValueError(f"{table}: consumed {r.p - (r.end - (r.end - t[table]))} bytes, ended at {r.p:#x} not {r.end:#x}")
    return res


# --- encoder (first piece of the cluster writer) -----------------------------------------------------------------
# Emits every list as runs of pack type 5 ("explicit records"), one run per consecutive group of fixups that share
# (source, member_flag[, destination list]). Not byte-identical to the game's packing, but decodes to the same records.

def _put_vlq(out, v):
    if v < 0:
        raise ValueError("negative VLQ")
    while True:
        x = v & 127; v >>= 7
        out.append(x | 128 if v else x)
        if not v:
            return


def encode_list(fixes, nobj, pointer):
    """Bytes for one instance list's fixups (list of dicts as returned by decode)."""
    out = bytearray()
    i = 0
    while i < len(fixes):
        f0 = fixes[i]
        key = (f0['source'], f0['member_flag'], f0['list'] if pointer else None)
        j = i
        while j < len(fixes) and (fixes[j]['source'], fixes[j]['member_flag'],
                                  fixes[j]['list'] if pointer else None) == key:
            j += 1
        mask = 32 if pointer else 0                     # pointer runs carry their destination list in the template
        out.append(5 | mask)
        _put_vlq(out, f0['source'] << 1 | f0['member_flag'])
        if pointer:
            _put_vlq(out, f0['list'])
        _put_vlq(out, j - i)
        for f in fixes[i:j]:
            if nobj != 1:                               # decoder forces mask bit 2 (no object id) for 1-object lists
                _put_vlq(out, f['object'])
            elif f['object'] != 0:
                raise ValueError("object id in a 1-object list must be 0")
            if pointer:
                _put_vlq(out, 0 if f['user'] is None else f['user'] + 1)
                if f['user'] is None:
                    _put_vlq(out, f['target'])
                    _put_vlq(out, f['dest_offset'])
                _put_vlq(out, f['array_index'])
            else:
                _put_vlq(out, f['count'])
                _put_vlq(out, f['offset'])
        i = j
    return bytes(out)


def encode(c, table, per_list):
    """Bytes for a whole table ('pointer', 'array', 'pointer_array') from per-list fixup lists."""
    return b''.join(encode_list(fx, l.count, table == 'pointer') for fx, l in zip(per_list, c.lists))


def decode_bytes(c, table, blob):
    """Decode a table from standalone bytes (e.g. encoder output), using c's instance-list counts."""
    r = _Reader(blob, 0, len(blob))
    res = []
    for l in c.lists:
        out = []
        _decode_list(r, l.header[_COL[table]], l.count, table == 'pointer', out)
        res.append(out)
    if r.p != len(blob):
        raise ValueError(f"{table}: {len(blob) - r.p} trailing bytes")
    return res
