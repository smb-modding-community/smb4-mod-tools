"""UV orientation of gear meshes (offline, 2026-12-11).

Body gear (`Bodies/export/meshes/*.DAE`): UV set 0 is the second type-7 vertex block (4 half floats: u, v, 0, 0);
the first type-7 block is the normal, the one after it the tangent. Static props (bat, ball): no CPUDataBlock, the
vertex data sits at the end of the cluster (position 12 B, normal 8, uv 8, tangent 8 per vertex; u16 indices just
before the positions). Frame of the body meshes: up = +z, the player faces -y (eyes of the head mesh), the
character's left is +x. Texture convention (footprint overlay of the masks): image row = v * height, row 0 on top.
"""
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from smb4.cluster import namespace, lists  # noqa: E402

BODY = 'characters/baseball/Bodies/export/meshes/'


def _sub(a, b): return [a[i] - b[i] for i in range(3)]
def _dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _cross(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def body_mesh(blob, lod=0):
    """(P, UV, triangles) of the lod-th most detailed LOD of a body-part cluster."""
    types, cls, mem, s = namespace(blob)
    names = [s(c[2]) for c in cls]
    L, _ = lists(blob)
    get = lambda w: [x for x in L if names[x['cid'] - 1] == w][0]
    db, vs, cpu, sg, ibl = get('PDataBlock'), get('PVertexStream'), get('CPUDataBlock'), get('PMeshSegment'), get('CPUDataMeshDatablock')
    blocks = []
    for k in range(db['count']):
        o = db['objects'] + 27 * k
        n = struct.unpack_from('<I', blob, o + 4)[0]
        off = struct.unpack_from('<I', blob, o + 19)[0]
        blocks.append((n, cpu['arrays'] + off, blob[vs['objects'] + 7 * k + 5]))
    segs, bi = [], 0
    for k in range(sg['count']):
        o = sg['objects'] + 49 * k
        nb = blob[o + 17]
        icount = struct.unpack_from('<I', blob, o + 30)[0]
        ioff = struct.unpack_from('<I', blob, o + 41)[0]
        bl = blocks[bi:bi + nb]
        bi += nb
        idx = struct.unpack_from(f'<{icount}H', blob, ibl['arrays'] + ioff)
        pos = next(b for b in bl if b[2] == 2)
        uv = [b for b in bl if b[2] == 7][1]
        P = [struct.unpack_from('<3f', blob, pos[1] + 12 * i) for i in range(pos[0])]
        T = [struct.unpack_from('<2e', blob, uv[1] + 8 * i) for i in range(uv[0])]
        segs.append((P, T, [idx[i:i + 3] for i in range(0, icount - 2, 3)]))
    segs.sort(key=lambda t: -len(t[0]))
    return segs[lod]


def static_mesh(blob):
    """(P, UV, triangles) of a static prop cluster such as Props_Bat / Props_Ball."""
    types, cls, mem, st = namespace(blob)
    names = [st(c[2]) for c in cls]
    L, _ = lists(blob)
    get = lambda w: [x for x in L if names[x['cid'] - 1] == w][0]
    db, sg = get('PDataBlock'), get('PMeshSegment')
    n = struct.unpack_from('<I', blob, db['objects'] + 4)[0]
    icount = struct.unpack_from('<I', blob, sg['objects'] + 30)[0]
    total = sum(struct.unpack_from('<I', blob, db['objects'] + 27 * k)[0] * n for k in range(db['count']))
    D = len(blob) - total
    P = [struct.unpack_from('<3f', blob, D + 12 * i) for i in range(n)]
    UV = [struct.unpack_from('<2e', blob, D + 20 * n + 8 * i) for i in range(n)]
    idx = struct.unpack_from(f'<{icount}H', blob, D - 2 * icount)
    return P, UV, [idx[i:i + 3] for i in range(0, icount - 2, 3)]


def orientation(P, UV, tris, up=(0, 0, 1), select=None):
    """Area-weighted over the (selected) triangles, with the image drawn as exported (row = v * height):
    top_up = share whose image top points toward `up` (0 = the image hangs upside down),
    proper = share where the mapping is a pure rotation of the image (1) rather than a mirror (0) when v is
    taken downward... reported as `chirality` = share with n . (grad u x grad v) > 0 (1.0 on the character's Right pieces,
    the bat and the ball; 0.0 on the Left pieces, which share the texture and so show it mirrored)."""
    A = top = chi = 0.0
    for a, b, c in tris:
        e1, e2 = _sub(P[b], P[a]), _sub(P[c], P[a])
        n = _cross(e1, e2)
        n2 = _dot(n, n)
        if n2 < 1e-14:
            continue
        cen = [(P[a][i] + P[b][i] + P[c][i]) / 3 for i in range(3)]
        if select and not select(cen):
            continue
        du = (UV[b][0] - UV[a][0], UV[c][0] - UV[a][0])
        dv = (UV[b][1] - UV[a][1], UV[c][1] - UV[a][1])
        e2n, ne1 = _cross(e2, n), _cross(n, e1)
        gu = [(e2n[i] * du[0] + ne1[i] * du[1]) / n2 for i in range(3)]
        gv = [(e2n[i] * dv[0] + ne1[i] * dv[1]) / n2 for i in range(3)]
        area = math.sqrt(n2) / 2
        A += area
        top += area if _dot(gv, up) < 0 else 0.0
        chi += area if _dot(n, _cross(gu, gv)) > 0 else 0.0
    return dict(area=A, top_up=top / A if A else None, chirality=chi / A if A else None)
