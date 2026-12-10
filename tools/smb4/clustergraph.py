"""Grow a Phyre cluster by whole object graphs: clone a set of objects (pointers between the clones follow the copies),
add a whole instance list (a new PParameterBuffer = a new material's parameters), and the park helpers built on them:
a new mesh in StadiumNN.DAE and a new mesh instance in a level StadiumNNx.plv. Extends smb4.clusterinsert.
Facts: mod-manager/mod_json_reference.md (mesh_add), knowledge-base/formats/cluster.md ("Header classes").

Header classes (decoded 2026-12-04, all 64 lab clusters): the header's class-id table holds ONE u32 per instance list
of a dynamic-layout class (PParameterBuffer, PStateObjects, PAnimationClipBinding; each such object is its own list),
in list order, and that u32 is the number of 16-byte "children" records (typeId, byte offset in the object, flags,
array count) describing the object's fields. So the children never name objects or lists: adding objects to any
other list leaves them alone; adding a dynamic list needs its own class-id entry + children run (insert_list).

    d = clusterwrite.decode(b)
    new = clone(d, [(li, obj), ...])            # {(li, obj): new obj}; appended at the end of each list
    nl = insert_list(d, template_li)            # copy of a whole list right after it (every later list index shifts)
    b2 = clusterwrite.write(d)
    b2, rep = add_mesh(dae_bytes, 'WallHigh_02', 'Fenway_PoleL')        # new PMesh + instance + GPU data copy
    b2, rep = add_level_instance(plv_bytes, 'WallHigh_02', 'Fenway_PoleL', own_material=True)
"""
import struct

from . import clusterinsert as I
from . import clusterwrite as W

DYNAMIC = ('PParameterBuffer', 'PStateObjects', 'PAnimationClipBinding')


# ---- header classes ------------------------------------------------------------------------------------------------
def header_class_lists(d: W.Decoded):
    """Indices of the lists that own a header-class entry (in order). Raises if the table does not match the rule."""
    dyn = [i for i, l in enumerate(d.lists) if l.class_name in DYNAMIC]
    if len(dyn) != len(d.class_ids) or sum(d.class_ids) != len(d.children):
        raise ValueError(f'header classes: {len(d.class_ids)} entries / {sum(d.class_ids)} children for '
                         f'{len(dyn)} dynamic lists / {len(d.children)} children (rule does not hold)')
    return dyn


def children_of(d: W.Decoded, li):
    """The children records (typeId, offset, flags, count) describing list li's object fields."""
    dyn = header_class_lists(d)
    j = dyn.index(li)
    s = sum(d.class_ids[:j])
    return d.children[s:s + d.class_ids[j]]


def _allow_insert(d, li):
    """clusterinsert refuses any cluster with children; the rule above shows only dynamic lists are concerned."""
    if d.lists[li].class_name in DYNAMIC:
        raise NotImplementedError(f'list {li} ({d.lists[li].class_name}) is a dynamic-layout list: use insert_list')
    header_class_lists(d)


def insert_object(d, li, template, at=None):
    _allow_insert(d, li)
    kids = d.children
    d.children = []
    try:
        return I.insert_object(d, li, template, at)
    finally:
        d.children = kids


# ---- a whole new instance list ------------------------------------------------------------------------------------
def insert_list(d: W.Decoded, template_li, at=None):
    """Copy list template_li (header, objects, array data, all its fixups) to index `at` (default right after it).
    Every pointer fixup aimed at a list >= at is renumbered; a dynamic list also gets its class-id entry and
    children run. Returns the new list index."""
    at = template_li + 1 if at is None else at
    if not 0 < at <= len(d.lists):
        raise IndexError(at)
    t = d.lists[template_li]
    dyn = header_class_lists(d) if t.class_name in DYNAMIC else None
    new = W.ListData(list(t.header), bytearray(t.objects), bytearray(t.arrays), t.class_name)
    copies = {k: [dict(f) for f in d.fixups[k][template_li]] for k in I.TABLES}
    for fl in d.fixups['pointer']:
        for f in fl:
            if f['user'] is None and f['list'] >= at:
                f['list'] += 1
    for f in copies['pointer']:
        if f['user'] is None and f['list'] >= at:
            f['list'] += 1
    d.lists.insert(at, new)
    for k in I.TABLES:
        d.fixups[k].insert(at, copies[k])
    if dyn is not None:
        j = sum(1 for i in dyn if i < at)               # position of the new entry among the dynamic lists
        jt = dyn.index(template_li)
        run = d.children[sum(d.class_ids[:jt]):sum(d.class_ids[:jt + 1])]
        pos = sum(d.class_ids[:j])
        d.children[pos:pos] = list(run)
        d.class_ids.insert(j, d.class_ids[jt])
    return at


# ---- cloning an object graph --------------------------------------------------------------------------------------
def _is_element(d, li, f):
    """True if pointer fixup f is one element of a PArray<T*> (its owner has a pointer-array fixup there)."""
    return any(g['object'] == f['object'] and g['source'] == f['source'] and g['member_flag'] == f['member_flag']
               for g in d.fixups['pointer_array'][li])


def clone(d: W.Decoded, items):
    """Append a copy of every (list, object) in items (per list in the given order, so runs stay consecutive) and
    point the copies' pointers at the other copies. A run pointer (first element + count in array_index, e.g.
    PMesh.m_meshSegments) is followed only if its whole run is cloned. Returns {(li, obj): new index}."""
    m = {}
    for li, o in items:
        if (li, o) in m:
            continue
        m[(li, o)] = insert_object(d, li, o)
    new = {(li, n) for (li, o), n in m.items()}
    for li, n in new:
        for f in I.pointer_fixups(d, li, n):
            if f['user'] is not None or (f['list'], f['target']) not in m:
                continue
            cnt = f.get('array_index', 0)
            if cnt > 1 and not _is_element(d, li, f):        # run: all members cloned, consecutively
                firsts = [m.get((f['list'], f['target'] + k)) for k in range(cnt)]
                if None in firsts or firsts != list(range(firsts[0], firsts[0] + cnt)):
                    raise ValueError(f'run {f["list"]}:{f["target"]}+{cnt} cloned only in part / not consecutive')
            f['target'] = m[(f['list'], f['target'])]
    return m


def _cls(d, name):
    ls = [i for i, l in enumerate(d.lists) if l.class_name == name]
    if len(ls) != 1:
        raise KeyError(f'{name}: {len(ls)} lists')
    return ls[0]


def _ptrs_to(d, tli, tobj, src_cls=None):
    out = []
    for li, fl in enumerate(d.fixups['pointer']):
        if src_cls and d.lists[li].class_name != src_cls:
            continue
        for f in fl:
            if f['user'] is None and f['list'] == tli and f['target'] == tobj:
                out.append((li, f))
    return out


def _run(f):
    return range(f['target'], f['target'] + max(f.get('array_index', 0), 1))


def _namespace_member_index(d, cls, name):
    ns = d.namespace
    u = lambda o: struct.unpack_from('<I', ns, o)[0]
    nt, nc, nm, ss = struct.unpack_from('<4I', ns, 8)
    p = 0x20 + 4 * nt
    crec = [struct.unpack_from('<9I', ns, p + 36 * i) for i in range(nc)]
    mp = p + 36 * nc
    mrec = [struct.unpack_from('<6I', ns, mp + 24 * i) for i in range(nm)]
    st = mp + 24 * nm
    s = lambda off: ns[st + off:ns.index(b'\0', st + off)].decode()
    starts, t = [], 0
    for c in crec:
        starts.append(t); t += c[3]
    names = [s(c[2]) for c in crec]
    if cls not in names:
        raise KeyError(cls)
    i = names.index(cls)
    while True:                                         # the class, then its base classes (super = 1-based)
        for j in range(crec[i][3]):
            if s(mrec[starts[i] + j][0]) == name:
                return starts[i] + j
        if not 0 < crec[i][0] <= len(crec):
            raise KeyError(f'{cls}.{name}')
        i = crec[i][0] - 1


# ---- park helpers -------------------------------------------------------------------------------------------------
def _asset_refs(d):
    """[(PAssetReference obj, target list, target obj)] from m_asset."""
    ar = _cls(d, 'PAssetReference')
    src = _namespace_member_index(d, 'PAssetReference', 'm_asset')
    return [(f['object'], f['list'], f['target']) for f in d.fixups['pointer'][ar]
            if f['user'] is None and f['member_flag'] == 0 and f['source'] == src]


def _id_strings(d, li):
    """{object: m_id string} for PAssetReference / PAssetReferenceImport (the first string member)."""
    out = {}
    for f in d.fixups['array'][li]:
        if f['count'] == 0 and f['object'] not in out:
            out[f['object']] = (f['source'], f['member_flag'], W.string_at(d, li, f['offset']))
    return out


def add_mesh(data, template, new_name):
    """StadiumNN.DAE bytes -> (bytes with a NEW mesh `new_name`, report). The new mesh is a full copy of the
    single-instance mesh `template`: PMesh, its PMeshSegments, PDataBlocks + PVertexStreams, PMeshInstance,
    PWorldMatrix, PMeshInstanceBounds, segment contexts + stream bindings and the two PAssetReferences
    ('#<name>-mesh', '#<name>_PIVOT'); its vertex/index data is appended to the GPU buffers (own copy), so
    stadiumvis.replace_mesh can then give it any geometry. Materials are shared with the template (a mesh points at
    PMaterials of the park cluster; own paint is a level matter, see add_level_instance)."""
    d = W.decode(data)
    L = {n: _cls(d, n) for n in ('PMesh', 'PMeshSegment', 'PDataBlock', 'PVertexStream', 'PMeshInstance',
                                  'PWorldMatrix', 'PMeshInstanceBounds', 'PMeshInstanceSegmentContext',
                                  'PMeshInstanceSegmentStreamBinding', 'PAssetReference')}
    ar = L['PAssetReference']
    ids = _id_strings(d, ar)
    refs = _asset_refs(d)
    mesh_ref = [r for r in refs if r[1] == L['PMesh'] and ids[r[0]][2].endswith('#' + template + '-mesh')]
    if len(mesh_ref) != 1:
        raise KeyError(f'mesh {template!r}: {len(mesh_ref)} asset references')
    if any(ids[o][2].split('#')[-1] in (new_name + '-mesh', new_name + '_PIVOT') for o in ids):
        raise ValueError(f'{new_name!r} already exists')
    mesh = mesh_ref[0][2]
    src = lambda c, n: _namespace_member_index(d, c, n)
    insts = [f['object'] for f in d.fixups['pointer'][L['PMeshInstance']]
             if f['user'] is None and f['source'] == src('PMeshInstance', 'm_mesh') and f['target'] == mesh]
    if len(insts) != 1:
        raise ValueError(f'{template!r} is placed {len(insts)} times (single instance only)')
    inst = insts[0]
    one = lambda li, o, s, fl=0: [f for f in d.fixups['pointer'][li] if f['object'] == o and f['source'] == s
                                  and f['member_flag'] == fl and f['user'] is None]
    seg_run = one(L['PMesh'], mesh, 4, 1)[0]
    segs = list(_run(seg_run))
    blocks = []
    for s in segs:
        blocks += list(_run(one(L['PMeshSegment'], s, 21, 1)[0]))
    streams = [one(L['PDataBlock'], b, 12, 1)[0]['target'] for b in blocks]
    wm = one(L['PMeshInstance'], inst, src('PMeshInstance', 'm_localToWorldMatrix'))[0]['target']
    bnd = one(L['PMeshInstance'], inst, src('PMeshInstance', 'm_bounds'))[0]['target']
    ctx = list(_run(one(L['PMeshInstance'], inst, 16, 1)[0]))
    binds = []
    for c in ctx:
        binds += list(_run(one(L['PMeshInstanceSegmentContext'], c, 4, 1)[0]))
    pivot = [r[0] for r in refs if r[1] == L['PMeshInstance'] and r[2] == inst]
    items = ([(L['PMesh'], mesh)] + [(L['PMeshSegment'], s) for s in segs] + [(L['PDataBlock'], b) for b in blocks]
             + [(L['PVertexStream'], s) for s in streams] + [(L['PMeshInstance'], inst), (L['PWorldMatrix'], wm),
             (L['PMeshInstanceBounds'], bnd)] + [(L['PMeshInstanceSegmentContext'], c) for c in ctx]
             + [(L['PMeshInstanceSegmentStreamBinding'], b) for b in binds]
             + [(ar, mesh_ref[0][0])] + [(ar, p) for p in pivot])
    m = clone(d, items)
    # names
    for o in [mesh_ref[0][0]] + pivot:
        s, fl, old = ids[o]
        tail = '-mesh' if old.endswith('-mesh') else '_PIVOT'
        W.set_string(d, ar, m[(ar, o)], s, old.split('#')[0] + '#' + new_name + tail, member_flag=fl)
    # own copy of the GPU data: vertex blocks appended to the VB, index blocks to the IB (4-byte aligned)
    ib_size, vb_size, tex_size = d.header[18], d.header[19], d.header[21]
    ib, vb, rest = bytearray(d.gpu[:ib_size]), bytearray(d.gpu[ib_size:ib_size + vb_size]), d.gpu[ib_size + vb_size:]
    DB, SG = L['PDataBlock'], L['PMeshSegment']
    zb, zs = I.object_size(d, DB), I.object_size(d, SG)
    for b in blocks:
        o = d.lists[DB].objects
        nb = m[(DB, b)] * zb
        off, size = struct.unpack_from('<I', o, nb + 19)[0], struct.unpack_from('<I', o, nb + 23)[0]
        struct.pack_into('<I', o, nb + 19, len(vb))
        vb += vb[off:off + size]
    for s in segs:
        o = d.lists[SG].objects
        ns = m[(SG, s)] * zs
        off, size = struct.unpack_from('<I', o, ns + 41)[0], struct.unpack_from('<H', o, ns + 45)[0]
        ib += bytes(-len(ib) % 4)
        struct.pack_into('<I', o, ns + 41, len(ib))
        ib += ib[off:off + size]
    ib += bytes(-len(ib) % 4)
    d.header[18], d.header[19] = len(ib), len(vb)
    d.gpu = bytes(ib) + bytes(vb) + rest
    rep = dict(template=template, name=new_name, objects=len(m), segments=len(segs), blocks=len(blocks),
               ib_added=len(ib) - ib_size, vb_added=len(vb) - vb_size, new_mesh=m[(L['PMesh'], mesh)],
               new_instance=m[(L['PMeshInstance'], inst)])
    return W.write(d), rep


def add_level_instance(data, template, new_name, own_material=False, albedo=None):
    """Level StadiumNNx.plv bytes -> (bytes with a NEW PMeshInstance drawing park mesh `new_name`, report).
    Copies the template instance's PMeshInstance, PWorldMatrix, PMeshInstanceBounds, segment contexts + stream
    bindings; adds a PAssetReferenceImport '...StadiumNN.DAE#<new_name>-mesh' (appended, so every existing import
    index stays valid) and the user fixup (type PAssetReferenceImport, big-endian u16 import index) its m_mesh
    points at. own_material: the instance also gets its own PMaterialSet, PMaterials and PParameterBuffers (new
    dynamic lists with their header-class entries), so its paint can be changed without touching the template's.
    albedo (implies own_material): texture asset path for every new material's albedo slot (the texture slot whose
    import ends in '_ALB.png'), e.g. 'metaltech/media/maps/stubs/White_ALB.png' or any 'assets/maps/stadiums/...'
    texture; an import is added when the level has none for it (the texture must exist in a loaded archive)."""
    own_material = own_material or albedo is not None
    d = W.decode(data)
    L = {n: _cls(d, n) for n in ('PMeshInstance', 'PWorldMatrix', 'PMeshInstanceBounds', 'PMaterialSet',
                                  'PMaterial', 'PMeshInstanceSegmentContext', 'PMeshInstanceSegmentStreamBinding',
                                  'PAssetReferenceImport')}
    ai = L['PAssetReferenceImport']
    ids = _id_strings(d, ai)
    hit = [o for o, (s, fl, v) in ids.items() if v.endswith('#' + template + '-mesh')]
    if len(hit) != 1:
        raise KeyError(f'import of {template!r}: {len(hit)} matches')
    imp = hit[0]
    src = lambda c, n: _namespace_member_index(d, c, n)
    mi = L['PMeshInstance']
    s_mesh = src('PMeshInstance', 'm_mesh')
    insts = [f['object'] for f in d.fixups['pointer'][mi] if f['source'] == s_mesh and f['user'] is not None
             and I.user_data(d, f['user']) == struct.pack('>H', imp)]
    if len(insts) != 1:
        raise ValueError(f'{template!r}: {len(insts)} level instances')
    inst = insts[0]
    one = lambda li, o, s, fl=0: [f for f in d.fixups['pointer'][li] if f['object'] == o and f['source'] == s
                                  and f['member_flag'] == fl and f['user'] is None]
    wm = one(mi, inst, src('PMeshInstance', 'm_localToWorldMatrix'))[0]['target']
    bnd = one(mi, inst, src('PMeshInstance', 'm_bounds'))[0]['target']
    mset = one(mi, inst, src('PMeshInstance', 'm_materialSet'))[0]['target']
    ctx = list(_run(one(mi, inst, 16, 1)[0]))
    binds = []
    for c in ctx:
        binds += list(_run(one(L['PMeshInstanceSegmentContext'], c, 4, 1)[0]))
    items = [(mi, inst), (L['PWorldMatrix'], wm), (L['PMeshInstanceBounds'], bnd)]
    items += [(L['PMeshInstanceSegmentContext'], c) for c in ctx]
    items += [(L['PMeshInstanceSegmentStreamBinding'], b) for b in binds]
    mats = []
    if own_material:
        mats = [f['target'] for f in d.fixups['pointer'][L['PMaterialSet']] if f['object'] == mset
                and f['user'] is None and f['list'] == L['PMaterial']]
        items += [(L['PMaterialSet'], mset)] + [(L['PMaterial'], k) for k in mats]
    items += [(ai, imp)]
    m = clone(d, items)
    new_imp = m[(ai, imp)]
    s, fl, old = ids[imp]
    W.set_string(d, ai, new_imp, s, old.split('#')[0] + '#' + new_name + '-mesh', member_flag=fl)
    uid = I.add_user_fixup(d, d.user[[f for f in d.fixups['pointer'][mi] if f['object'] == inst
                                      and f['source'] == s_mesh][0]['user']][0], struct.pack('>H', new_imp))
    ni = m[(mi, inst)]
    I.set_user(d, mi, ni, s_mesh, uid)
    new_buffers = []
    if own_material:
        s_pb = src('PMaterial', 'm_parameterBuffer')
        for k in mats:
            pm = _cls(d, 'PMaterial')                      # list indices move with every insert_list
            f = one(pm, m[(L['PMaterial'], k)], s_pb)[0]
            nl = insert_list(d, f['list'])                 # the material's own PParameterBuffer, right after it
            f['list'] = nl
            new_buffers.append(nl)
    albedo_slots = []
    if albedo is not None:
        ai = _cls(d, 'PAssetReferenceImport')
        ids2 = _id_strings(d, ai)
        hit = [o for o, (s_, fl_, v) in ids2.items() if v == albedo]
        if hit:
            tex = hit[0]
        else:                                          # new import: copy of an existing texture import, renamed
            tpl = [o for o, (s_, fl_, v) in ids2.items() if v.endswith('_ALB.png')][0]
            tex = clone(d, [(ai, tpl)])[(ai, tpl)]
            s_, fl_, _ = ids2[tpl]
            W.set_string(d, ai, tex, s_, albedo, member_flag=fl_)
        for nl in new_buffers:
            for f in d.fixups['pointer'][nl]:
                if f['user'] is None:
                    continue
                ud = I.user_data(d, f['user'])
                if len(ud) == 2 and ids2.get(struct.unpack('>H', ud)[0], ('', '', ''))[2].endswith('_ALB.png'):
                    f['user'] = I.add_user_fixup(d, d.user[f['user']][0], struct.pack('>H', tex))
                    albedo_slots.append((nl, f['source']))
    rep = dict(template=template, name=new_name, objects=len(m), new_instance=ni, new_import=new_imp,
               user_fixup=uid, own_material=own_material, new_parameter_buffers=new_buffers,
               albedo_slots=albedo_slots)
    return W.write(d), rep


def add_physics_shape(data, template, new_name):
    """StadiumNN_Physics.DAE bytes -> (bytes with a NEW collision shape `new_name`, report): a copy of shape
    `template` (e.g. 'P_FieldWallPadded02') with its PPhysicsModel, PPhysicsRigidBody, PPhysicsMesh, PShape
    (vertex/index arrays copied), PNode, PWorldMatrix and asset references. Linked like the exporter does it: the
    models form an m_next chain from the newest (highest index) down to model 0, the root node's m_firstChild is the
    newest node and each node's m_next is the previous one; the new pieces become the new heads. The shape's
    geometry is the template's until phyrephys objin (same counts) or a resize rewrites it.
    The game finds roles by name (P_Homerun, P_FoulPole...): a new shape is plain collision with the template's
    physics material unless its name is one of the role names."""
    d = W.decode(data)
    L = {n: _cls(d, n) for n in ('PAssetReference', 'PNode', 'PPhysicsMesh', 'PPhysicsModel', 'PPhysicsRigidBody',
                                  'PShape', 'PWorldMatrix')}
    ar = L['PAssetReference']
    ids = _id_strings(d, ar)
    refs = _asset_refs(d)
    sref = [r for r in refs if r[1] == L['PShape'] and ids[r[0]][2].endswith('#' + template + '-mesh-PhysicsShape')]
    if len(sref) != 1:
        raise KeyError(f'physics shape {template!r}: {len(sref)} matches')
    if any(v.endswith('#' + new_name + '-mesh-PhysicsShape') for s, fl, v in ids.values()):
        raise ValueError(f'{new_name!r} already exists')
    shape = sref[0][2]
    src = lambda c, n: _namespace_member_index(d, c, n)
    P = d.fixups['pointer']
    def by_target(li, s, tli, t):
        r = [f['object'] for f in P[li] if f['user'] is None and f['source'] == s and f['list'] == tli
             and f['target'] == t]
        if len(r) != 1:
            raise ValueError(f'{d.lists[li].class_name}: {len(r)} objects point at {d.lists[tli].class_name} {t}')
        return r[0]
    def target(li, o, s, fl=0):
        r = [f for f in P[li] if f['object'] == o and f['source'] == s and f['member_flag'] == fl and f['user'] is None]
        return r[0] if r else None
    pmesh = by_target(L['PPhysicsMesh'], src('PPhysicsMesh', 'm_shape'), L['PShape'], shape)
    body = [f['object'] for f in P[L['PPhysicsRigidBody']] if f['source'] == 216 and f['member_flag'] == 1
            and f['user'] is None and f['target'] == pmesh][0]
    model = by_target(L['PPhysicsModel'], src('PPhysicsModel', 'm_rigidBodies'), L['PPhysicsRigidBody'], body)
    node = target(L['PPhysicsRigidBody'], body, src('PPhysicsRigidBody', 'm_targetNode'))['target']
    nm, nn = d.lists[L['PPhysicsModel']].count, d.lists[L['PNode']].count
    if d.lists[L['PWorldMatrix']].count != nn - 1:
        raise ValueError('node/matrix counts do not follow the 1 root + 1 node per shape pattern')
    bref = [r[0] for r in refs if r[1] == L['PPhysicsRigidBody'] and r[2] == body]
    s_next_m = src('PPhysicsModel', 'm_next')
    s_first, s_next_n = src('PNode', 'm_firstChild'), src('PNode', 'm_next')
    head = [o for o in range(nm) if o not in {f['target'] for f in P[L['PPhysicsModel']] if f['source'] == s_next_m}]
    root = [f for f in P[L['PNode']] if f['source'] == s_first]
    if len(head) != 1 or len(root) != 1:
        raise ValueError('model chain / root node not in the exporter pattern')
    items = [(L['PPhysicsModel'], model), (L['PPhysicsRigidBody'], body), (L['PPhysicsMesh'], pmesh),
             (L['PShape'], shape), (L['PNode'], node), (L['PWorldMatrix'], node - 1), (ar, sref[0][0])]
    items += [(ar, o) for o in bref]
    m = clone(d, items)
    nmod, nnode = m[(L['PPhysicsModel'], model)], m[(L['PNode'], node)]
    # model chain: new head -> old head
    f = target(L['PPhysicsModel'], nmod, s_next_m)
    if f is None:
        f = dict(source=s_next_m, member_flag=0, dest_offset=0, array_index=0, user=None, object=nmod,
                 list=L['PPhysicsModel'], target=0)
        fl = P[L['PPhysicsModel']]
        fl.insert(I._place(fl, 'pointer', f, nmod), f)
    f['target'] = head[0]
    # node tree: root.firstChild -> new node -> old first child
    old_first = root[0]['target']
    root[0]['target'] = nnode
    f = target(L['PNode'], nnode, s_next_n)
    if f is None:
        f = dict(source=s_next_n, member_flag=0, dest_offset=0, array_index=0, user=None, object=nnode,
                 list=L['PNode'], target=0)
        fl = P[L['PNode']]
        fl.insert(I._place(fl, 'pointer', f, nnode), f)
    f['target'] = old_first
    # names
    s, fl_, old = ids[sref[0][0]]
    W.set_string(d, ar, m[(ar, sref[0][0])], s, old.split('#')[0] + '#' + new_name + '-mesh-PhysicsShape',
                 member_flag=fl_)
    for o in bref:
        s, fl_, old = ids[o]
        W.set_string(d, ar, m[(ar, o)], s, old.split('#')[0] + f'#rigidBody{nm + 1}', member_flag=fl_)
    nl = L['PNode']                                    # PNode.m_name is a counted IString (no NUL)
    for f in d.fixups['array'][nl]:
        if f['object'] == nnode and f['count'] > 0:
            f['offset'] = I.append_aligned(d, nl, new_name.encode('ascii'), I.array_align(d, nl, f))
            f['count'] = len(new_name)
    rep = dict(template=template, name=new_name, objects=len(m), model=nmod, node=nnode,
               shape=m[(L['PShape'], shape)])
    return W.write(d), rep
