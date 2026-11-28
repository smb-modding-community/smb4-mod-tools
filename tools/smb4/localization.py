"""Localization clusters (`D3D12/assets/localization/localization.<lang>.mt`): read and edit UI strings.

The .mt file is ONE raw-DEFLATE stream holding one Phyre cluster: a LocalizationDatabase pointing at a list of
LocalizedKeyValue objects (6 packed bytes each: u32 hashedKey + key/value PString pointers). Keys and values are
NUL-terminated UTF-8 strings in that list's array area, reached through array fixups (source 4 = key, 5 = value,
member_flag 1). Identical strings are stored once and shared. Example: key 'StadiumNames/Stadium05' = 'Motor Yard'.

LocalizationDatabase (list 0, 1 object, 5 packed bytes): u32 m_count @0 + mLocalizedStrings pointer @4, a by-value
PArray whose pointer fixup targets the first LocalizedKeyValue and carries the count in array_index. It is the only
count of the entries (en-US and ja-JP: 7,364 each, same keys). hashedKey = FNV-1a 32 of the key's UTF-8 bytes
(7,364/7,364 match in both files) and the list is sorted strictly ascending by it (the game likely binary-searches),
so `add_key` inserts at the sorted position. The 2 bytes after the hash are the key/value pointer slots (always 0).
"""
import bisect
import struct
import zlib

from . import clusterinsert as I
from . import clusterwrite as W

KEY, VALUE = 4, 5
DB_LIST, DB_SOURCE = 0, 4
OBJ_SIZE = 6


def fnv1a(key):
    """hashedKey of a localization key: FNV-1a 32 over its UTF-8 bytes."""
    h = 0x811C9DC5
    for c in key.encode('utf-8'):
        h = ((h ^ c) * 0x01000193) & 0xFFFFFFFF
    return h


def hashes(d):
    li = kv_list(d)
    o = d.lists[li].objects
    return [struct.unpack_from('<I', o, OBJ_SIZE * i)[0] for i in range(d.lists[li].count)]


def inflate(raw):
    d = zlib.decompressobj(-15)
    out = d.decompress(raw) + d.flush()
    if d.unused_data or not d.eof:
        raise ValueError('not a single complete raw-DEFLATE stream')
    return out


def deflate(data):
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush()


def kv_list(d):
    idx = [i for i, l in enumerate(d.lists) if l.class_name == 'LocalizedKeyValue']
    if len(idx) != 1:
        raise ValueError(f'{len(idx)} LocalizedKeyValue lists')
    return idx[0]


def strings(d):
    """{key: value} of a decoded localization cluster, plus {key: object index}."""
    li = kv_list(d)
    keys, vals = {}, {}
    for f in d.fixups['array'][li]:
        s = W.string_at(d, li, f['offset'])
        (keys if f['source'] == KEY else vals)[f['object']] = s
    return {keys[o]: vals.get(o) for o in keys}, {keys[o]: o for o in keys}


def set_strings(d, mapping):
    """Set values by key (any length). Unknown keys raise KeyError. Returns {key: 'in place'|'appended'}."""
    li = kv_list(d)
    _, obj = strings(d)
    res = {}
    for k, v in mapping.items():
        if k not in obj:
            raise KeyError(f'localization key not found: {k}')
        res[k] = W.set_string(d, li, obj[k], VALUE, v, member_flag=1)
    return res


def add_key(d, key, value):
    """Add a NEW LocalizedKeyValue key -> value at its sorted hashedKey position (a copy of a neighbour, its key and
    value strings replaced; new strings go to the end of the array area at even offsets) and grow the
    LocalizationDatabase count (m_count + the pointer fixup's array_index). KeyError if the key exists (use
    set_strings), ValueError if another key has the same hash. Returns the new object index."""
    li = kv_list(d)
    s, _ = strings(d)
    if key in s:
        raise KeyError(f'localization key already exists: {key} (use set_strings)')
    hs = hashes(d)
    h = fnv1a(key)
    at = bisect.bisect_left(hs, h)
    if at < len(hs) and hs[at] == h:
        raise ValueError(f'localization key {key!r} has the same hash {h:#010x} as an existing key')
    (p,) = [f for f in d.fixups['pointer'][DB_LIST] if f['source'] == DB_SOURCE and f['user'] is None]
    if (p['list'], p['target'], p['array_index']) != (li, 0, len(hs)):
        raise ValueError(f'LocalizationDatabase does not point at the whole LocalizedKeyValue list: {p}')
    if at > 0:
        i = I.insert_value_element(d, DB_LIST, 0, DB_SOURCE, template=at - 1, at=at)
    else:   # before the first element: the array pointer must keep targeting object 0 (the new one)
        n = len(hs)
        if struct.unpack_from('<I', d.lists[DB_LIST].objects, DB_SOURCE - 4)[0] != n:
            raise ValueError('LocalizationDatabase m_count does not match the list')
        i = I.insert_object(d, li, 0, at=0)
        p['target'], p['array_index'] = 0, n + 1
        struct.pack_into('<I', d.lists[DB_LIST].objects, DB_SOURCE - 4, n + 1)
    struct.pack_into('<I', d.lists[li].objects, OBJ_SIZE * i, h)
    for src, text in ((KEY, key), (VALUE, value)):
        W.set_string(d, li, i, src, text, member_flag=1)
    return i


def edit_mt(raw, mapping, add=None):
    """Bytes of an edited localization .mt (raw DEFLATE) from the original .mt bytes. add = {new key: value} added
    first (add_key), then mapping = {existing key: value} set (set_strings; it may also name a just-added key).
    Both empty = re-pack only (decoded and re-written by our writer, fixup tables re-encoded)."""
    d = W.decode(inflate(raw))
    for k, v in (add or {}).items():
        add_key(d, k, v)
    set_strings(d, mapping)
    out = W.write(d)
    chk = W.decode(out)
    want, _ = strings(chk)
    for k, v in {**(add or {}), **mapping}.items():
        if want.get(k) != v:
            raise ValueError(f'{k}: wrote {want.get(k)!r}, wanted {v!r}')
    hs = hashes(chk)
    if not all(a < b for a, b in zip(hs, hs[1:])):
        raise ValueError('hashedKey list not strictly sorted after the edit')
    return deflate(out)
