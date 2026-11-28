"""SMB4 character part clusters (Bodies/Heads *.DAE): decode LOD meshes (positions, UVs, skin) and export OBJ.

Layout (verified on Player_Male_Average_Pants_BootCut, 2026-11-25):
  PMesh x4 = LODs. PMeshSegment (49 B): byte 8 = skin-bone count, byte 17 = vertex-block count,
  index block u32 maxIndex @26, count @30, offset @41, size @45 (u16 indices in the CPUDataMeshDatablock arrays).
  PDataBlock (27 B): u32 stride @0, count @4, offset @19, size @23 -> data in the CPUDataBlock arrays.
  PVertexStream byte 5 = type (2 float3 position, 7 float2 UV, 3 float4 weights, 19 ubyte4 bone ids), byte 6 = set.
Usage: python -I tools/smb4/charmesh.py <out.obj> <asset path relative to assets/, without .mt.stream> ...
"""
import os, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from smb4.cluster import namespace, lists
import smb4paths  # noqa: E402
A = (smb4paths.ASSETS or r"C:\Program Files (x86)\Steam\steamapps\common\Super Mega Baseball 4\D3D12\assets").replace("\\", "/") + "/"
_arch = {}


def load(rel):
    p = A + rel + '.mt.stream'
    if os.path.exists(p):
        return zlib.decompressobj(-15).decompress(open(p, 'rb').read())
    import mtarchive
    if 'sacs' not in _arch:
        _arch['sacs'] = mtarchive.inflate_archive('StaticAssetsCharacterShared')
    blob = _arch['sacs']
    for o, n, nm in mtarchive.clusters(blob):
        if nm == 'assets/' + rel:
            return blob[o:o + n]
    raise FileNotFoundError(rel)


def parse(b):
    types, cls, mem, s = namespace(b); names = [s(c[2]) for c in cls]
    L, _ = lists(b)
    get = lambda w: [x for x in L if names[x['cid'] - 1] == w][0]
    db, vs, cpu, sg = get('PDataBlock'), get('PVertexStream'), get('CPUDataBlock'), get('PMeshSegment')
    ibl = get('CPUDataMeshDatablock')
    blocks = []
    for k in range(db['count']):
        o = db['objects'] + 27 * k
        st, n = struct.unpack_from('<II', b, o); off, size = struct.unpack_from('<II', b, o + 19)
        blocks.append(dict(stride=st, count=n, off=cpu['arrays'] + off, size=size,
                           type=b[vs['objects'] + 7 * k + 5], set=b[vs['objects'] + 7 * k + 6]))
    segs, bi = [], 0
    for k in range(sg['count']):
        o = sg['objects'] + 49 * k
        nb = b[o + 17]; maxi, icount = struct.unpack_from('<II', b, o + 26); ioff, isize = struct.unpack_from('<II', b, o + 41)
        bl = blocks[bi:bi + nb]; bi += nb
        idx = struct.unpack_from(f'<{icount}H', b, ibl['arrays'] + ioff)
        pos = next(x for x in bl if x['type'] == 2)
        uv = next((x for x in bl if x['type'] == 7 and x['set'] == 0), None)
        P = [struct.unpack_from('<3f', b, pos['off'] + 12 * i) for i in range(pos['count'])]
        T = [struct.unpack_from('<2f', b, uv['off'] + 8 * i) for i in range(uv['count'])] if uv else None
        segs.append(dict(P=P, UV=T, idx=idx, bones=b[o + 8], pos_off=pos['off']))
    return segs


def export(out, rels, lod=0):
    L, base = [], 1
    for rel in rels:
        segs = parse(load(rel))
        sgm = sorted(segs, key=lambda x: -len(x['P']))[lod]  # LOD order isn't guaranteed; 0 = most detailed
        L.append(f"o {rel.split('/')[-1].replace('.DAE', '')}")
        L += [f"v {x:.5f} {y:.5f} {z:.5f}" for x, y, z in sgm['P']]
        if sgm['UV']: L += [f"vt {u:.5f} {1 - v:.5f}" for u, v in sgm['UV']]
        i = sgm['idx']
        for t in range(0, len(i) - 2, 3):
            a, c, d = i[t] + base, i[t + 1] + base, i[t + 2] + base
            L.append(f"f {a}/{a} {c}/{c} {d}/{d}" if sgm['UV'] else f"f {a} {c} {d}")
        base += len(sgm['P'])
        xs, ys, zs = zip(*sgm['P'])
        print(f"{rel.split('/')[-1]:55} LODs {[len(s['P']) for s in segs]}  y {min(ys):.2f}..{max(ys):.2f}  x {min(xs):.2f}..{max(xs):.2f}")
    open(out, 'w').write("\n".join(L) + "\n")


if __name__ == '__main__':
    export(sys.argv[1], sys.argv[2:])
