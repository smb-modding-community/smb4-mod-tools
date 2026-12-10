"""Add NEW objects to a decoded Phyre cluster (extends smb4.clusterwrite; see knowledge-base/formats/cluster.md "Writer").

    d = clusterwrite.decode(bytes)
    i = insert_object(d, li, template)          # copy object `template` of list li to the end (or `at=`)
    insert_pointer_element(d, owner_li, owner_obj, source, dest_list, target)   # grow a PArray<T*> by one element
    uid = add_user_fixup(d, type_id, data)       # new user fixup (e.g. an asset-import reference)
    out = clusterwrite.write(d)                  # write() re-pads lists to their class alignment (realign)

What insert_object does (everything is in the Decoded's own records, nothing is guessed from bytes):
- the packed object bytes of `template` are copied into the list at index `at` (objects are fixed-size per list);
- every fixup (array / pointer / pointer-array) whose SOURCE is that template object is duplicated for the new object
  and placed next to its group, so the tables keep the game's order (grouped by member, then object);
- array data is duplicated by default (the game never shares counted arrays or names in TeamLogoComponents.agx):
  a NUL-terminated string (count 0) is copied up to its NUL, a counted array by the byte gap to the next array in
  that list; the copy goes to the end of the list's array area at an aligned offset (`array_align`: strings even,
  137,233/137,233 PString offsets in the lab clusters are even, odd ones show blank in game);
- pointer fixups keep their targets (the new object points at the same objects, user fixups are shared) - retarget
  them with `pointer_fixups()` / `set_user()`;
- with `at` < count, every later object of the list moves up by one: their own fixups' object ids and every
  pointer fixup (in any list) that targets them are renumbered.
Pointer-array storage takes no bytes in the array area (all pointer-array fixups of the 58 lab clusters have offset
0); the element count is ALSO in the owner's packed object (PArray m_count, u32 at source-4), which
insert_pointer_element updates and checks.
Header class ids / children are left alone; insert_object refuses clusters that have header class children (their
offsets are not understood yet).
"""
import struct

from . import clusterwrite as W

TABLES = W.TABLES


def object_size(d, li):
    """Packed bytes per object of list li. A list whose objects area is padded to an even length (one zero byte
    after an odd total: PAssetReference / PString / PEmissiveMaterialOverride lists, whose array areas hold
    NUL strings that must start even) still has a fixed size (2026-12-04, all 64 lab clusters)."""
    l = d.lists[li]
    n, z = l.count, len(l.objects)
    if n and z % n == 0:
        return z // n
    if n and z % n == 1 and (z - 1) % 2 == 1 and l.objects[-1] == 0:
        return (z - 1) // n
    raise ValueError(f'list {li}: {z} object bytes for {n} objects (not fixed-size)')


def _even_objects(d, li):
    """True if list li keeps its objects area even (padded) - see object_size."""
    l = d.lists[li]
    return len(l.objects) % 2 == 0 and any(f['count'] == 0 for f in d.fixups['array'][li])


def _key(k, f):
    return (f['source'], f['member_flag'], f['list'] if k == 'pointer' else None)


def _place(fl, k, g, at):
    """Index in fl for the new fixup g of object `at`: after the last fixup of the same group with object < at,
    else before the first of that group, else at the end."""
    key = _key(k, g)
    pos = None
    for i, f in enumerate(fl):
        if _key(k, f) == key:
            if f['object'] < at or (f['object'] == at and f.get('array_index', 0) < g.get('array_index', 0)):
                pos = i + 1
            elif pos is None:
                pos = i
    return len(fl) if pos is None else pos


def _array_len(d, li, f, strip=False):
    """Byte length of the data an array fixup points at: a NUL string up to its NUL; a counted array up to the next
    array of the list (or the end of the area). The last array of the area, or any counted array with strip=True
    (used for comparing), drops trailing zero padding but keeps at least `count` bytes (1-byte elements)."""
    a = d.lists[li].arrays
    off = f['offset']
    if f['count'] == 0:
        return a.index(0, off) - off + 1
    later = [g['offset'] for k in ('array', 'pointer_array') for g in d.fixups[k][li] if g['offset'] > off]
    end = min(later) if later else len(a)
    if strip or not later:
        while end > off + f['count'] and a[end - 1] == 0:
            end -= 1
    return end - off


def array_align(d, li, f):
    """Start alignment for new data of the same kind as array fixup f: NUL strings (count 0) use
    clusterwrite.STRING_ALIGN (2: the game shows odd-offset PStrings blank, B1 in game); counted arrays use the
    largest power of two (<= 8, >= 2) dividing every offset of that member in the list (agx IStrings: all even)."""
    if f['count'] == 0:
        return getattr(W, 'STRING_ALIGN', 2)
    al = 8
    for g in d.fixups['array'][li]:
        if g['source'] == f['source'] and g['member_flag'] == f['member_flag']:
            while g['offset'] % al:
                al //= 2
    return max(al, 2)


def append_aligned(d, li, data, align=2):
    """Append data to list li's array area at a multiple of `align` (zero padding before it); the data is also
    padded to a multiple of `align` so the next append stays aligned. Returns its offset."""
    a = d.lists[li].arrays
    a += bytes(-len(a) % align)
    off = len(a)
    a += data + bytes(-len(data) % align)
    return off


def insert_object(d: W.Decoded, li, template, at=None, dup_arrays=True):
    """Insert a copy of object `template` of list li at index `at` (default: append). Returns the new index."""
    if d.children:
        raise NotImplementedError('cluster has header class children; inserting objects is not supported there yet')
    l = d.lists[li]
    n = l.count
    at = n if at is None else at
    if not (0 <= template < n and 0 <= at <= n):
        raise IndexError(f'list {li}: template {template} / at {at} outside 0..{n}')
    size = object_size(d, li)
    even = _even_objects(d, li)
    del l.objects[n * size:]                                  # drop the even-padding byte, if any
    tbytes = bytes(l.objects[template * size:(template + 1) * size])
    tfix = {k: [dict(f) for f in d.fixups[k][li] if f['object'] == template] for k in TABLES}

    # renumber objects >= at (their own fixups, and every pointer that targets them)
    if at < n:
        for k in TABLES:
            for f in d.fixups[k][li]:
                if f['object'] >= at:
                    f['object'] += 1
        for fl in d.fixups['pointer']:
            for f in fl:
                if f['user'] is None and f['list'] == li and f['target'] >= at:
                    f['target'] += 1
    l.objects[at * size:at * size] = tbytes
    if even and len(l.objects) % 2:
        l.objects += b'\0'
    l.header[1] = n + 1

    for k in TABLES:
        fl = d.fixups[k][li]
        for f in tfix[k]:
            g = dict(f, object=at)
            if k == 'array' and dup_arrays:
                ln = _array_len(d, li, f)
                g['offset'] = append_aligned(d, li, bytes(l.arrays[f['offset']:f['offset'] + ln]),
                                             array_align(d, li, f))
            fl.insert(_place(fl, k, g, at), g)
    return at


def pointer_fixups(d: W.Decoded, li, obj, source=None):
    """The pointer fixups of object obj in list li (optionally one member/source), in table order."""
    return [f for f in d.fixups['pointer'][li] if f['object'] == obj and (source is None or f['source'] == source)]


def set_user(d: W.Decoded, li, obj, source, user_id):
    """Point object obj's pointer member `source` (a user-fixup pointer) at user fixup `user_id`."""
    fs = [f for f in pointer_fixups(d, li, obj, source) if f['user'] is not None]
    if len(fs) != 1:
        raise KeyError(f'list {li} object {obj} source {source}: {len(fs)} user pointer fixups')
    fs[0]['user'] = user_id


def insert_pointer_element(d: W.Decoded, owner_li, owner_obj, source, dest_list, target, index=None,
                           member_flag=1, count_at=None):
    """Add one element (a pointer to object `target` of list `dest_list`) to the pointer array `source` of object
    owner_obj in list owner_li, at element `index` (default: append). Updates the pointer-array fixup count, the
    later elements' array_index and the PArray m_count u32 in the owner's packed object (at source-4, or count_at).
    Returns the new element count."""
    pa = [f for f in d.fixups['pointer_array'][owner_li]
          if f['object'] == owner_obj and f['source'] == source and f['member_flag'] == member_flag]
    if len(pa) != 1:
        raise KeyError(f'list {owner_li} object {owner_obj} source {source}: {len(pa)} pointer-array fixups')
    pa = pa[0]
    n = pa['count']
    index = n if index is None else index
    els = [f for f in d.fixups['pointer'][owner_li] if f['object'] == owner_obj and f['source'] == source
           and f['member_flag'] == member_flag]
    if sorted(f['array_index'] for f in els) != list(range(n)):
        raise ValueError(f'pointer array has {n} elements but its pointer fixups are {len(els)} (null elements?)')
    size = object_size(d, owner_li)
    co = owner_obj * size + (source - 4 if count_at is None else count_at)
    objs = d.lists[owner_li].objects
    if struct.unpack_from('<I', objs, co)[0] != n:
        raise ValueError(f'm_count at packed offset {co - owner_obj * size} is not {n}; pass count_at')
    for f in els:
        if f['array_index'] >= index:
            f['array_index'] += 1
    g = dict(els[0] if els else dict(source=source, member_flag=member_flag, dest_offset=0, user=None,
                                     object=owner_obj),
             list=dest_list, target=target, array_index=index, user=None, dest_offset=0)
    fl = d.fixups['pointer'][owner_li]
    fl.insert(_place(fl, 'pointer', g, owner_obj), g)
    pa['count'] = n + 1
    struct.pack_into('<I', objs, co, n + 1)
    return n + 1


def add_user_fixup(d: W.Decoded, type_id, data: bytes):
    """Append a user fixup (typeId, size, offset) with its data. The data goes right after the last data of the same
    typeId (later data shifts, keeping the game's grouping); the record is appended, so existing ids keep working.
    Returns the new user-fixup id."""
    same = [u for u in d.user if u[0] == type_id]
    pos = max((u[2] + u[1] for u in same), default=len(d.user_data))
    ud = bytearray(d.user_data)
    ud[pos:pos] = data
    d.user_data = bytes(ud)
    d.user = [(t, s, o + len(data) if o >= pos else o) for t, s, o in d.user]
    d.user.append((type_id, len(data), pos))
    return len(d.user) - 1


def user_data(d: W.Decoded, uid):
    t, s, o = d.user[uid]
    return d.user_data[o:o + s]


def insert_value_element(d: W.Decoded, owner_li, owner_obj, source, template, at=None, member_flag=1,
                         count_at=None):
    """Grow a by-value PArray<T> (e.g. LocalizationDatabase.mLocalizedStrings): its pointer fixup targets the first
    element and carries the element count in array_index, and the owner's packed object holds m_count (u32 at
    source-4). Inserts a copy of element object `template` at list index `at` (default: after the last element; must
    stay inside or right after the run) and grows both counts. Returns the new object's index.
    Note: sorted/hashed arrays (localization hashedKey) also need the right position and key; not handled here."""
    (p,) = [f for f in d.fixups['pointer'][owner_li] if f['object'] == owner_obj and f['source'] == source
            and f['member_flag'] == member_flag and f['user'] is None]
    first, n, li = p['target'], p['array_index'], p['list']
    at = first + n if at is None else at
    if not first < at <= first + n:
        raise IndexError(f'at {at} outside the array run {first}..{first + n}')
    size = object_size(d, owner_li)
    co = owner_obj * size + (source - 4 if count_at is None else count_at)
    objs = d.lists[owner_li].objects
    if struct.unpack_from('<I', objs, co)[0] != n:
        raise ValueError(f'm_count at packed offset {co - owner_obj * size} is not {n}; pass count_at')
    i = insert_object(d, li, template, at)
    p['array_index'] = n + 1
    struct.pack_into('<I', objs, co, n + 1)
    return i


def check_unchanged(a: W.Decoded, b: W.Decoded, added, grown=()):
    """Proof helper: every ORIGINAL object of `a` is unchanged in `b`. added = {list: [new object indices in b]},
    grown = {(list, object index in a)} owners whose arrays gained elements (their m_count bytes and array_index
    values may differ; their pointer elements are compared in order with the new ones dropped).
    Compares packed bytes, every fixup with remapped object ids/targets, the data each array fixup points at, and
    the user fixups. Returns a list of differences (empty = unchanged)."""
    diffs = []
    remap = {}
    for li, l in enumerate(a.lists):
        new = set(added.get(li, []))
        remap[li] = [i for i in range(l.count + len(new)) if i not in new]
    grown = set(grown)

    def norm(f, li, k, d, owner):
        g = dict(f)
        if d is a:
            g['object'] = remap[li][f['object']]
            if k == 'pointer' and f['user'] is None:
                g['target'] = remap[f['list']][f['target']]
        if k == 'array':
            g['offset'] = bytes(d.lists[li].arrays[f['offset']:f['offset'] + _array_len(d, li, f, strip=True)])
        if owner:
            g.pop('array_index', None); g.pop('count', None)
        return g

    for li, l in enumerate(a.lists):
        bl = b.lists[li]
        own = {o for (x, o) in grown if x == li}
        if li not in added and not own:
            if l.objects != bl.objects:
                diffs.append(f'list {li} object bytes')
        else:
            sa, sb = object_size(a, li), object_size(b, li)
            for i in range(l.count):
                j = remap[li][i]
                if i not in own and l.objects[i * sa:(i + 1) * sa] != bl.objects[j * sb:(j + 1) * sb]:
                    diffs.append(f'list {li} object {i} bytes')
        newset = set(added.get(li, []))
        for k in TABLES:
            fa = [norm(f, li, k, a, f['object'] in own) for f in a.fixups[k][li]]
            fb = [norm(f, li, k, b, f['object'] in {remap[li][o] for o in own})
                  for f in b.fixups[k][li] if f['object'] not in newset]
            if k == 'pointer':                              # drop the new elements of grown owners
                fb = [f for f in fb if not (f['object'] in {remap[li][o] for o in own} and f['user'] is None
                                            and f['target'] in set(added.get(f['list'], [])))]
            if fa != fb:
                diffs.append(f'list {li} {k} fixups ({len(fa)} vs {len(fb)})')
    for i, u in enumerate(a.user):
        if user_data(a, i) != user_data(b, i) or u[:2] != b.user[i][:2]:
            diffs.append(f'user fixup {i}')
    return diffs
