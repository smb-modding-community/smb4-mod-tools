"""Stadium visual clusters (StadiumNN.DAE): the mesh graph read through the fixup tables, and replacing one mesh's
geometry with new geometry of ANY vertex/index count. Format facts: knowledge-base/formats/stadium_visual.md.

    V = Visual(cluster_bytes)
    m = V.find_mesh("JumbotronBigSurface")         # PAssetReference '...#<name>-mesh' -> PMesh index
    V.segments(m) -> [Segment]; V.instances_of(m) -> [instance]; V.matrix(inst) -> (R, t); V.read(seg) -> streams
    new = replace_mesh(cluster_bytes, "JumbotronBigSurface", geometry, same_size=False)

Graph (all links are pointer fixups, so nothing is guessed from object order):
  PMeshInstance --m_mesh--> PMesh --m_meshSegments (first, count)--> PMeshSegment
  PMeshSegment --m_vertexData (first, count)--> PDataBlock --m_streams--> PVertexStream (semantic = user-fixup string)
  PMeshSegment embeds its PIndexDataBlockD3D12 (u16 indices); PMeshInstance --> PWorldMatrix, PMeshInstanceBounds.
GPU data at the end of the file: index buffer | vertex buffer | textures (header 0x48 / 0x4C / 0x54). Vertex blocks
tile the VB back to back (no gaps); index blocks are 4-byte aligned in the IB. Textures carry no offsets.

replace_mesh rewrites only: the mesh's vertex blocks and index block (data in the GPU buffers), the packed
PDataBlock count/offset/size and PIndexDataBlock max/count/offset/size fields, every later block's offset, and the
header's IB/VB sizes. No object is added or removed, so instance lists and fixup tables stay byte-identical.

New geometry borrows the original's baked lighting (lightmap/AO/Enlighten UV sets). Defaults (2026-12-01): edges
longer than max_edge are split first (subdivide), then each new triangle samples inside ONE chart of the original
(sample_baked 'chart', avoiding AO-dark triangles via the instance's BakedAO texture), so no triangle interpolates
across unrelated texels. max_edge=0, bake='vertex' = the T3 rule. textures(b) locates every PTexture2D's pixels.
Own lighting (T5): read_obj(obj, lightmap=lm_obj) gives Geometry.LM; the lightmap set (ST 2) is then written from
those UVs and the baked textures come from smb4/lightmap.py (replace_lightmaps).
"""
import os
import site
import math
import struct
import sys

sys.path.append(site.getusersitepackages())
import numpy as np  # noqa: E402

from . import fixups as F  # noqa: E402
from .cluster import Cluster  # noqa: E402

# PVertexStream m_type -> (numpy dtype, components). 2/3/7 also hold in player parts; 5 = half2 in stadium files
# (stride 4, values are UVs in 0..1); in character parts 5 is a 4-byte stream too.
STREAM_TYPES = {2: ("<f4", 3), 3: ("<f4", 4), 5: ("<f2", 2), 7: ("<f2", 4),
                19: ("u1", 4)}   # 19: SkinIndices of skinned prefab props (Stadium05 cars), read only
IB_ALIGN = 4          # every index block starts 4-byte aligned (25 of 390 Stadium05 segments are followed by 2 B pad)
INDEX_U16 = 12        # PIndexDataBlock m_type seen on every stadium segment: u16 indices
INDEX_U32 = 8         # u32 indices: big skinned prefabs (Stadium04_Boats.DAE Boats02, 75,799 vertices); read only
# packed field offsets (from the namespace member records, see knowledge-base/formats/stadium_visual.md)
DB_COUNT, DB_OFF, DB_SIZE = 4, 19, 23                     # PDataBlock: stride @0, m_elementCount, offset, size
SG_MIN, SG_MAX, SG_COUNT, SG_TYPE, SG_OFF, SG_SIZE = 22, 26, 30, 34, 41, 45   # PMeshSegment's embedded index block


class Visual:
    def __init__(self, data):
        self.b = b = bytes(data)
        self.c = c = Cluster(b)
        self.ptr = F.decode(c, "pointer")
        self.arr = F.decode(c, "array")
        self.L = {}
        for n in ("PMesh", "PMeshSegment", "PDataBlock", "PVertexStream", "PMeshInstance", "PWorldMatrix",
                  "PMeshInstanceBounds", "PAssetReference"):
            self.L[n] = c.list_of(n)
        self.ib_size, self.vb_size, _, self.tex_size = struct.unpack_from("<4I", b, 0x48)
        self.vb0 = len(b) - self.tex_size - self.vb_size
        self.ib0 = self.vb0 - self.ib_size
        t = F.tail_offsets(c)
        nuser = struct.unpack_from("<I", b, 0x30)[0]
        self.user = [struct.unpack_from("<3I", b, t["user"] + 12 * i) for i in range(nuser)]
        self._udata = t["user_data"]
        self._ptr_index = {}

    # ---- helpers -----------------------------------------------------------------------------------------------
    def size(self, cls):
        l = self.L[cls]
        return l.object_bytes // l.count

    def obj(self, cls, k):
        return self.L[cls].objects + self.size(cls) * k

    def member_id(self, cls, name):
        """Fixup 'source' of a class member (member_flag 0): its global index in the namespace member table."""
        i = self.c.classes.index(cls)
        for j, m in enumerate(self.c.members(cls, inherited=False)):
            if m[0] == name:
                return self.c._member_start[i] + j
        raise KeyError(f"{cls}.{name}")

    def pointers(self, cls, k):
        li = self.L[cls].index
        if li not in self._ptr_index:
            d = {}
            for f in self.ptr[li]:
                d.setdefault(f["object"], []).append(f)
            self._ptr_index[li] = d
        return self._ptr_index[li].get(k, [])

    def _one(self, cls, k, dest_cls, source=None):
        hits = [f for f in self.pointers(cls, k) if f.get("user") is None and f["list"] == self.L[dest_cls].index
                and (source is None or f["source"] == source)]
        if len(hits) != 1:
            raise ValueError(f"{cls} {k}: {len(hits)} pointers to {dest_cls}")
        return hits[0]

    def user_string(self, uid):
        tid, sz, off = self.user[uid]
        x = self.b[self._udata + off: self._udata + off + sz]
        return x.split(b"\0")[0].decode("latin1")

    # ---- names -------------------------------------------------------------------------------------------------
    def asset_names(self):
        """{asset id string: (class name, object index)} from PAssetReference (e.g. '...Stadium05.DAE#X-mesh')."""
        l = self.L["PAssetReference"]
        out = {}
        tgt = {}
        for f in self.ptr[l.index]:
            if f.get("user") is None and f["member_flag"] == 0 and f["source"] == self.member_id("PAssetReference", "m_asset"):
                tgt[f["object"]] = (self.c.lists[f["list"]].class_name, f["target"])
        for f in self.arr[l.index]:
            o = l.arrays + f["offset"]
            s = self.b[o:self.b.index(b"\0", o)].decode("latin1")
            if f["object"] in tgt:
                out[s] = tgt[f["object"]]
        return out

    def find_mesh(self, name):
        hits = [k for s, (cls, k) in self.asset_names().items() if cls == "PMesh" and
                (s.endswith("#" + name) or s.endswith("#" + name + "-mesh"))]
        if len(hits) != 1:
            raise KeyError(f"mesh {name!r}: {len(hits)} matches in this cluster")
        return hits[0]

    def mesh_names(self):
        return {s.split("#", 1)[-1]: k for s, (cls, k) in self.asset_names().items() if cls == "PMesh"}

    # ---- graph -------------------------------------------------------------------------------------------------
    def instances_of(self, mesh):
        src = self.member_id("PMeshInstance", "m_mesh")
        return [f["object"] for f in self.ptr[self.L["PMeshInstance"].index]
                if f.get("user") is None and f["source"] == src and f["list"] == self.L["PMesh"].index
                and f["target"] == mesh]

    def matrix(self, inst):
        """PMeshInstance -> (R 3x3, t): world = R @ local + t. Packed PMatrix4x3 order proven in game (fence 2026-11-25)."""
        w = self._one("PMeshInstance", inst, "PWorldMatrix", self.member_id("PMeshInstance", "m_localToWorldMatrix"))
        f = struct.unpack_from("<12f", self.b, self.obj("PWorldMatrix", w["target"]))
        R = np.array([[f[3], f[0], f[4]], [f[7], f[1], f[5]], [f[11], f[2], f[6]]], np.float64)
        return R, np.array(f[8:11], np.float64)

    def bounds(self, inst):
        """PMeshInstanceBounds of an instance: (min, size), in the mesh's LOCAL space."""
        w = self._one("PMeshInstance", inst, "PMeshInstanceBounds", self.member_id("PMeshInstance", "m_bounds"))
        o = self.obj("PMeshInstanceBounds", w["target"])
        return np.array(struct.unpack_from("<3f", self.b, o)), np.array(struct.unpack_from("<3f", self.b, o + 13))

    def segment_ids(self, mesh):
        f = self._one("PMesh", mesh, "PMeshSegment")
        return list(range(f["target"], f["target"] + f["array_index"]))

    def block(self, k):
        b = self.b
        o = self.obj("PDataBlock", k)
        so = self.obj("PVertexStream", k)
        st = [f for f in self.pointers("PVertexStream", k) if f.get("user") is not None]
        stream = self._one("PDataBlock", k, "PVertexStream")
        if stream["target"] != k or stream["array_index"] != 1:
            raise ValueError(f"PDataBlock {k}: streams {stream['target']}+{stream['array_index']} (expected its own)")
        return dict(k=k, stride=struct.unpack_from("<I", b, o)[0], count=struct.unpack_from("<I", b, o + DB_COUNT)[0],
                    off=struct.unpack_from("<I", b, o + DB_OFF)[0], size=struct.unpack_from("<I", b, o + DB_SIZE)[0],
                    type=b[so + 5], set=b[so + 6], semantic=self.user_string(st[0]["user"]) if st else "?")

    def segment(self, k):
        b = self.b
        o = self.obj("PMeshSegment", k)
        f = self._one("PMeshSegment", k, "PDataBlock")
        return dict(k=k, material=struct.unpack_from("<I", b, o)[0], nvd=b[o + 17],
                    blocks=[self.block(j) for j in range(f["target"], f["target"] + f["array_index"])],
                    imin=struct.unpack_from("<I", b, o + SG_MIN)[0], imax=struct.unpack_from("<I", b, o + SG_MAX)[0],
                    icount=struct.unpack_from("<I", b, o + SG_COUNT)[0], itype=b[o + SG_TYPE],
                    ioff=struct.unpack_from("<I", b, o + SG_OFF)[0], isize=struct.unpack_from("<I", b, o + SG_SIZE)[0])

    def segments(self, mesh):
        return [self.segment(k) for k in self.segment_ids(mesh)]

    def read_block(self, bl):
        dt, n = STREAM_TYPES[bl["type"]]
        return np.frombuffer(self.b, dt, n * bl["count"], self.vb0 + bl["off"]).reshape(-1, n).astype(np.float64)

    def read(self, seg):
        """-> ({(semantic, set): array}, indices) of a segment."""
        dt = {INDEX_U16: "<u2", INDEX_U32: "<u4"}.get(seg["itype"])
        if dt is None:
            raise ValueError(f"segment {seg['k']}: index type {seg['itype']} (u16 = {INDEX_U16}, u32 = {INDEX_U32} known)")
        idx = np.frombuffer(self.b, dt, seg["icount"], self.ib0 + seg["ioff"]).astype(np.int64)
        return {(bl["semantic"], bl["set"]): self.read_block(bl) for bl in seg["blocks"]}, idx

    def lightmap_id(self, inst):
        """PMeshInstance.m_enlightenLightmapId: NNNN of the instance's BakedAO_NNNN (this cluster) and BakedDirect_NNNN
        (each level) lightmap textures."""
        return struct.unpack_from("<i", self.b, self.obj("PMeshInstance", inst) + 37)[0]

    def baked_ao(self, inst):
        """The instance's BakedAO lightmap (BC4, in this cluster) as a float (H, W) array in 0..1, or None."""
        lid = self.lightmap_id(inst)
        hits = [t for n, t in textures(self.b).items() if n.startswith(f"BakedAO_{lid:04d}_")]
        if lid < 0 or len(hits) != 1 or hits[0]["fmt"] != "BC4":
            return None
        t = hits[0]
        tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if tools not in sys.path:
            sys.path.append(tools)
        import phyretex
        n = chain_size(t["fmt"], t["w"], t["h"], 1)
        return phyretex.bc4_decode(self.b[t["off"]:t["off"] + n], t["w"], t["h"]).astype(np.float64) / 255.0

    def world(self, mesh, inst=None):
        """World positions (z up, metres) + triangles of a mesh as placed by its (first) instance."""
        inst = self.instances_of(mesh)[0] if inst is None else inst
        R, t = self.matrix(inst)
        P, T, base = [], [], 0
        for sg in self.segments(mesh):
            s, idx = self.read(sg)
            p = s[("Vertex", 0)]
            P.append(p @ R.T + t)
            T.append(idx.reshape(-1, 3) + base)
            base += len(p)
        return np.concatenate(P), np.concatenate(T)


# ---- textures -------------------------------------------------------------------------------------------------
TEX_BLOCK = {"BC1": 8, "BC4": 8, "BC2": 16, "BC3": 16, "BC5": 16, "BC6": 16, "BC7": 16}     # bytes per 4x4 block
TEX_PIXEL = {"RGBA8": 4, "RGBA16F": 8}                                                    # bytes per pixel


def chain_size(fmt, w, h, levels):
    f = fmt.replace("_SRGB", "")
    if f in TEX_PIXEL:
        return sum(max(1, w >> i) * max(1, h >> i) * TEX_PIXEL[f] for i in range(levels))
    return sum(max(1, -(-(w >> i) // 4)) * max(1, -(-(h >> i) // 4)) * TEX_BLOCK[f] for i in range(levels))


def textures(b):
    """Every PTexture2D of a cluster -> {name: dict(k, fmt, w, h, levels, off, size)} with its pixel bytes at
    b[off:off+size]. PTexture2D packed: m_format @0 (user-fixup string), m_mipmapCount @2 (= levels - 1, the chain
    goes down to 1x1), m_width @15, m_height @19; the texture region (header 0x54, end of file) holds the full
    chains back to back in object order (sizes add up exactly in Stadium05.DAE and Stadium05A.plv)."""
    c = Cluster(bytes(b)) if not isinstance(b, Cluster) else b
    b = c.data
    if "PTexture2D" not in [l.class_name for l in c.lists]:
        return {}
    L = c.list_of("PTexture2D")
    sz = L.object_bytes // L.count
    ptr, arr = F.decode(c, "pointer"), F.decode(c, "array")
    t = F.tail_offsets(c)
    nuser = struct.unpack_from("<I", b, 0x30)[0]
    user = [struct.unpack_from("<3I", b, t["user"] + 12 * i) for i in range(nuser)]

    def us(u):
        _, s, off = user[u]
        return b[t["user_data"] + off:t["user_data"] + off + s].split(b"\0")[0].decode("latin1")
    fmt = {f["object"]: us(f["user"]) for f in ptr[L.index] if f.get("user") is not None}
    names = {f["object"]: b[L.arrays + f["offset"]:b.index(b"\0", L.arrays + f["offset"])].decode("latin1")
             for f in arr[L.index]}
    pos = len(b) - struct.unpack_from("<I", b, 0x54)[0]
    out = {}
    for k in range(L.count):
        o = L.objects + sz * k
        mips, w, h = (struct.unpack_from("<I", b, o + x)[0] for x in (2, 15, 19))
        n = chain_size(fmt[k], w, h, mips + 1)
        out[names.get(k, f"#{k}")] = dict(k=k, fmt=fmt[k], w=w, h=h, levels=mips + 1, off=pos, size=n)
        pos += n
    if pos != len(b):
        raise ValueError(f"texture chains do not add up to the texture region ({pos} != {len(b)})")
    return out


# ---- geometry -------------------------------------------------------------------------------------------------
class Geometry:
    """New geometry, one vertex per corner combination: positions (n,3) in WORLD metres (z up), triangles (m,3),
    optional normals (n,3) and uv (n,2) (material UV set; default: box projection, 1 tile per `tile` metres),
    optional lm (n,2): OWN lightmap UVs (then the lightmap set is written from them instead of borrowed)."""
    def __init__(self, positions, triangles, normals=None, uv=None, lm=None):
        self.P = np.asarray(positions, np.float64)
        self.T = np.asarray(triangles, np.int64).reshape(-1, 3)
        self.N = None if normals is None else np.asarray(normals, np.float64)
        self.UV = None if uv is None else np.asarray(uv, np.float64)
        self.LM = None if lm is None else np.asarray(lm, np.float64)


def _parse_obj(path):
    v, vt, vn, faces = [], [], [], []
    for line in open(path, encoding="utf-8", errors="replace"):
        p = line.split()
        if not p:
            continue
        if p[0] == "v":
            x, y, z = map(float, p[1:4]); v.append((x, -z, y))
        elif p[0] == "vt":
            vt.append((float(p[1]), float(p[2]) if len(p) > 2 else 0.0))
        elif p[0] == "vn":
            x, y, z = map(float, p[1:4]); vn.append((x, -z, y))
        elif p[0] == "f":
            f = []
            for c in p[1:]:
                q = (c.split("/") + ["", ""])[:3]
                key = tuple(int(x) if x else 0 for x in q)
                f.append(tuple((k - 1 if k > 0 else n + k) if k else -1
                               for k, n in zip(key, (len(v), len(vt), len(vn)))))
            faces.append(f)
    return v, vt, vn, faces


def read_obj(path, lightmap=None):
    """Wavefront OBJ in our export convention (Y up: 'v x z -y') -> Geometry in game world space (z up).
    Faces are fanned into triangles; each distinct v/vt/vn corner becomes one vertex.
    lightmap: a second OBJ of the SAME mesh (same faces in the same order, same positions) whose vt are the mesh's
    own lightmap UVs (non-overlapping, 0..1); a corner is then keyed by both UVs (-> Geometry.LM)."""
    v, vt, vn, faces = _parse_obj(path)
    lm_faces = lm_vt = None
    if lightmap is not None:
        lv, lm_vt, _, lm_faces = _parse_obj(lightmap)
        if len(lm_faces) != len(faces):
            raise ValueError(f"{lightmap}: {len(lm_faces)} faces, {path} has {len(faces)} (must be the same mesh)")
        for i, (f, g) in enumerate(zip(faces, lm_faces)):
            if len(f) != len(g) or any(np.abs(np.subtract(v[a[0]], lv[b[0]])).max() > 1e-3 for a, b in zip(f, g)):
                raise ValueError(f"{lightmap}: face {i + 1} does not match {path} (export both from the same mesh)")
            if any(b[1] < 0 for b in g):
                raise ValueError(f"{lightmap}: face {i + 1} has no vt (lightmap UVs)")
    corners, tris = {}, []
    for i, f in enumerate(faces):
        ids = []
        for j, key in enumerate(f):
            if lm_faces is not None:
                key = key + (lm_faces[i][j][1],)
            if key not in corners:
                corners[key] = len(corners)
            ids.append(corners[key])
        for k in range(1, len(ids) - 1):
            tris.append((ids[0], ids[k], ids[k + 1]))
    keys = sorted(corners, key=corners.get)
    if not keys:
        raise ValueError(f"{path}: no faces")
    P = np.array([v[k[0]] for k in keys])
    UV = np.array([vt[k[1]] for k in keys]) if all(k[1] >= 0 for k in keys) else None
    N = np.array([vn[k[2]] for k in keys]) if all(k[2] >= 0 for k in keys) else None
    LMUV = np.array([lm_vt[k[3]] for k in keys]) if lm_faces is not None else None
    if LMUV is not None and (LMUV.min() < 0 or LMUV.max() > 1):
        raise ValueError(f"{lightmap}: lightmap UVs must lie in 0..1 ({LMUV.min():.3f}..{LMUV.max():.3f})")
    return Geometry(P, tris, N, UV, LMUV)


def write_obj(path, parts):
    """parts: [(name, world positions (n,3), triangles (m,3))] -> OBJ in our convention (Y up)."""
    out, base = [], 1
    for name, P, T in parts:
        out.append(f"o {name}")
        out += [f"v {x:.4f} {z:.4f} {-y:.4f}" for x, y, z in P]
        out += [f"f {a + base} {b + base} {c + base}" for a, b, c in np.asarray(T)]
        base += len(P)
    open(path, "w").write("\n".join(out) + "\n")


def _unit(a):
    n = np.linalg.norm(a, axis=-1, keepdims=True)
    return np.where(n > 1e-12, a / np.where(n > 1e-12, n, 1), 0)


def vertex_normals(P, T):
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])   # area weighted, CCW = front (as the game's)
    N = np.zeros_like(P)
    for j in range(3):
        np.add.at(N, T[:, j], fn)
    return _unit(N)


def box_uv(P, N, tile=4.0):
    """Planar projection along each vertex's dominant normal axis, 1 tile per `tile` metres."""
    ax = np.abs(N).argmax(1)
    u = np.where(ax == 0, P[:, 1], P[:, 0])
    v = np.where(ax == 2, P[:, 1], P[:, 2])
    return np.stack([u, v], 1) / tile


def tangent_frame(P, N, T, UV):
    """Per-vertex tangent (unit, orthogonal to N) and handedness for a UV set (standard derivative method)."""
    e1, e2 = P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]
    d1, d2 = UV[T[:, 1]] - UV[T[:, 0]], UV[T[:, 2]] - UV[T[:, 0]]
    den = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    ok = np.abs(den) > 1e-12
    r = np.where(ok, 1.0 / np.where(ok, den, 1), 0)[:, None]
    tf = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * r
    bf = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * r
    Tn, Bn = np.zeros_like(P), np.zeros_like(P)
    for j in range(3):
        np.add.at(Tn, T[:, j], tf)
        np.add.at(Bn, T[:, j], bf)
    Tn = Tn - N * (Tn * N).sum(1, keepdims=True)
    bad = np.linalg.norm(Tn, axis=1) < 1e-9                 # no UV gradient: any vector orthogonal to N
    alt = np.where(np.abs(N[:, 0:1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]])
    Tn[bad] = (alt - N * (alt * N).sum(1, keepdims=True))[bad]
    Tn = _unit(Tn)
    hand = np.where((np.cross(N, Tn) * Bn).sum(1) < 0, -1.0, 1.0)
    return Tn, hand


def closest_on_mesh(Q, QN, P, T, normal_min=0.5, chunk=256):
    """For each query point: (triangle index, barycentrics) of the closest point on the mesh (P, T), preferring
    triangles whose normal agrees with the query normal (dot >= normal_min) when any does. Ties go to the lowest
    triangle index. Pruned with bounding spheres: only triangles whose sphere comes within the best upper bound
    are tested exactly (same result as testing all of them)."""
    A, B, C = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    FN = _unit(np.cross(B - A, C - A))
    cen = (A + B + C) / 3
    rad = np.max([np.linalg.norm(X - cen, axis=1) for X in (A, B, C)], axis=0)
    tri = np.zeros(len(Q), np.int64)
    bary = np.zeros((len(Q), 3))
    for s in range(0, len(Q), chunk):
        q = Q[s:s + chunk]
        dc = np.sqrt(((q[:, None, :] - cen[None]) ** 2).sum(2))           # (m, K) distance to sphere centres
        agree = (QN[s:s + chunk] @ FN.T) >= normal_min
        allowed = agree | ~agree.any(1, keepdims=True)
        ub = np.where(allowed, dc + rad, np.inf).min(1)                     # some allowed triangle is this close
        i, j = np.nonzero(allowed & (dc - rad <= ub[:, None] + 1e-9))
        cp, w = _closest_tri(q[i], A[j], B[j], C[j])
        d = np.linalg.norm(cp - q[i], axis=1)
        o = np.lexsort((j, d, i))                                           # per query: nearest, then lowest index
        first = o[np.r_[True, i[o][1:] != i[o][:-1]]]
        tri[s + i[first]] = j[first]
        bary[s + i[first]] = w[first]
    return tri, bary


def _closest_tri(p, a, b, c):
    """Closest points on triangles (Ericson, Real-Time Collision Detection 5.1.5), broadcast; -> (points, bary)."""
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = (ab * ap).sum(-1), (ac * ap).sum(-1)
    bp = p - b
    d3, d4 = (ab * bp).sum(-1), (ac * bp).sum(-1)
    cp_ = p - c
    d5, d6 = (ab * cp_).sum(-1), (ac * cp_).sum(-1)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    den = va + vb + vc
    den = np.where(np.abs(den) > 1e-20, den, 1e-20)
    v, w = vb / den, vc / den                                # interior
    sh = d1.shape
    out = np.stack([1 - v - w, v, w], -1)

    def put(mask, bw):
        nonlocal out
        out = np.where(mask[..., None], bw, out)
    # edges and vertices (later assignments win, so go from least to most specific)
    with np.errstate(divide="ignore", invalid="ignore"):
        m = (va <= 0) & ((d4 - d3) >= 0) & ((d5 - d6) >= 0)
        t = np.nan_to_num((d4 - d3) / ((d4 - d3) + (d5 - d6)))
        put(m, np.stack([np.zeros(sh), 1 - t, t], -1))
        m = (vb <= 0) & (d2 >= 0) & (d6 <= 0)
        t = np.nan_to_num(d2 / (d2 - d6))
        put(m, np.stack([1 - t, np.zeros(sh), t], -1))
        m = (vc <= 0) & (d1 >= 0) & (d3 <= 0)
        t = np.nan_to_num(d1 / (d1 - d3))
        put(m, np.stack([1 - t, t, np.zeros(sh)], -1))
    put((d6 >= 0) & (d5 <= d6), np.broadcast_to([0.0, 0, 1], sh + (3,)))
    put((d3 >= 0) & (d4 <= d3), np.broadcast_to([0.0, 1, 0], sh + (3,)))
    put((d1 <= 0) & (d2 <= 0), np.broadcast_to([1.0, 0, 0], sh + (3,)))
    pts = out[..., 0:1] * a + out[..., 1:2] * b + out[..., 2:3] * c
    return pts, out


def subdivide(P, T, max_edge, attrs=(), unit_attrs=()):
    """Split every edge longer than `max_edge` (metres) at its midpoint until none is left (red-green refinement:
    a triangle with 1/2/3 split edges becomes 2/3/4). Crack-free: an edge is split the same way for both triangles
    that use it, and hard edges (separate vertices per face) split at the same positions on both sides. Winding is
    kept. attrs: per-vertex arrays interpolated linearly (UV); unit_attrs: renormalised after interpolation
    (normals). -> (P, T, [attrs], [unit_attrs])."""
    P = [tuple(p) for p in np.asarray(P, np.float64)]
    A = [list(map(tuple, np.asarray(a, np.float64))) for a in attrs]
    U = [list(map(tuple, np.asarray(a, np.float64))) for a in unit_attrs]
    T = [tuple(int(x) for x in t) for t in np.asarray(T)]
    if not max_edge or max_edge <= 0:
        return np.array(P), np.array(T, np.int64).reshape(-1, 3), [np.array(a) for a in A], [np.array(a) for a in U]
    lim2 = float(max_edge) ** 2

    def d2(a, b):
        p, q = P[a], P[b]
        return (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
    for _ in range(64):
        mid = {}
        for t in T:
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                e = (a, b) if a < b else (b, a)
                if e not in mid and d2(a, b) > lim2:
                    mid[e] = None
        if not mid:
            break
        for e in mid:
            a, b = e
            mid[e] = len(P)
            P.append(tuple((x + y) / 2 for x, y in zip(P[a], P[b])))
            for arr in A:
                arr.append(tuple((x + y) / 2 for x, y in zip(arr[a], arr[b])))
            for arr in U:
                v = np.add(arr[a], arr[b])
                n = np.linalg.norm(v)
                arr.append(tuple(v / n) if n > 1e-12 else arr[a])

        def m(a, b):
            return mid.get((a, b) if a < b else (b, a))
        out = []
        for t in T:
            a, b, c = t
            ab, bc, ca = m(a, b), m(b, c), m(c, a)
            k = (ab is not None) + (bc is not None) + (ca is not None)
            if k == 0:
                out.append(t)
            elif k == 3:
                out += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
            else:
                # rotate so the first split edge (in a-b-c order) starts at the first corner
                rot = [(a, b, c, ab, bc, ca), (b, c, a, bc, ca, ab), (c, a, b, ca, ab, bc)]
                for x, y, z, xy, yz, zx in rot:
                    if xy is not None and (k == 1 or yz is not None):
                        break
                if k == 1:
                    out += [(x, xy, z), (xy, y, z)]
                else:                                    # x-y and y-z split, z-x not
                    out += [(xy, y, yz), (x, xy, yz), (x, yz, z)]
        T = out
    else:
        raise ValueError("subdivide: did not converge")
    return (np.array(P), np.array(T, np.int64).reshape(-1, 3), [np.array(a) for a in A], [np.array(a) for a in U])


def auto_max_edge(P):
    """Default tessellation limit: 1/24 of the new mesh's bounding-box diagonal, kept within 0.25..2 m."""
    d = float(np.linalg.norm(P.max(0) - P.min(0)))
    return min(2.0, max(0.25, d / 24.0))


def charts(T, nv):
    """Connected pieces of a mesh (triangles linked through shared vertices). A vertex has one value per stream, so
    inside a chart every baked UV set is continuous; between charts the UVs jump. -> chart id per triangle."""
    parent = np.arange(nv)

    def find(x):
        r = x
        while parent[r] != r:
            r = parent[r]
        while parent[x] != r:
            parent[x], x = r, parent[x]
        return r
    for a, b, c in T:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[rc] = ra
    roots = np.array([find(x) for x in T[:, 0]])
    _, cid = np.unique(roots, return_inverse=True)
    return cid


FIT_STEPS = (1.0, 0.5, 0.25, 0.0)   # chart mode: how far a triangle's lightmap footprint may shrink toward its centre
CHART_NORMAL_MIN = 0.8             # chart mode: a triangle's centre takes its chart from a point facing within acos(this)
QUALITY_CUT = 0.6                   # chart mode: skip original triangles darker in baked AO than 0.6 x the 90th pct


def _in_uv_tris(Q, UVT, eps=1e-6, grid=64):
    """Q (m,2) points, UVT (k,3,2) triangles -> bool (m,): inside (or on, within barycentric eps) any of them.
    Triangles are binned into a grid x grid hash over their UV box, so each point tests only its cell's triangles."""
    a, b, c = UVT[:, 0], UVT[:, 1], UVT[:, 2]
    den = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    keep = np.abs(den) > 1e-14
    UVT, den = UVT[keep], den[keep]
    out = np.zeros(len(Q), bool)
    if not len(UVT) or not len(Q):
        return out
    lo = np.minimum(Q.min(0), UVT.reshape(-1, 2).min(0))
    span = np.maximum(np.maximum(Q.max(0), UVT.reshape(-1, 2).max(0)) - lo, 1e-9)
    cell = lambda x: np.clip(((x - lo) / span * grid).astype(np.int64), 0, grid - 1)   # noqa: E731
    pad = eps * np.linalg.norm(UVT.max(1) - UVT.min(1), axis=1, keepdims=True)           # eps reaches past the edges
    c0, c1 = cell(UVT.min(1) - pad), cell(UVT.max(1) + pad)
    bins = {}
    for k in range(len(UVT)):
        for x in range(c0[k, 0], c1[k, 0] + 1):
            for y in range(c0[k, 1], c1[k, 1] + 1):
                bins.setdefault(x * grid + y, []).append(k)
    qc = cell(Q)
    key = qc[:, 0] * grid + qc[:, 1]
    for kk in np.unique(key):
        tri = bins.get(int(kk))
        if not tri:
            continue
        sel = np.nonzero(key == kk)[0]
        t = UVT[tri]
        a, b, c, d = t[:, 0], t[:, 1], t[:, 2], den[tri]
        q = Q[sel][:, None, :]
        l1 = ((b[:, 1] - c[:, 1]) * (q[..., 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (q[..., 1] - c[:, 1])) / d
        l2 = ((c[:, 1] - a[:, 1]) * (q[..., 0] - c[:, 0]) + (a[:, 0] - c[:, 0]) * (q[..., 1] - c[:, 1])) / d
        out[sel] = ((l1 >= -eps) & (l2 >= -eps) & (1 - l1 - l2 >= -eps)).any(1)
    return out


_PROBE = np.array([[1 / 3, 1 / 3, 1 / 3], [.6, .2, .2], [.2, .6, .2], [.2, .2, .6], [.5, .5, 0], [0, .5, .5], [.5, 0, .5]])


def sample_baked(P, N, T, OP, OT, mode="chart", OUV=None, quality=None):
    """Where each new vertex takes its baked-lighting UVs from on the original mesh (OP, OT).
    mode 'vertex' (the T3 rule): every vertex independently samples the closest original point facing the same
    way. Neighbouring vertices can land in different UV charts, so a triangle then interpolates across unrelated
    texels, gutter included (the black/grey bands on V1's big faces).
    mode 'chart': each NEW TRIANGLE first picks one chart of the original (the one holding the closest same-facing
    point to its centre); its three corners then sample only inside that chart. A vertex shared by triangles that
    picked different charts is duplicated (one copy per chart). Charts are not convex, so with OUV (the original's
    lightmap UVs) each triangle's lightmap footprint is then checked at 7 points inside it; where it leaves the
    chart it shrinks toward the centre's texel (FIT_STEPS; 0 = one texel for the whole triangle) and that triangle
    gets its own three vertices.
    quality (chart mode): a score per original triangle (the baked AO seen at it); triangles below QUALITY_CUT x
    the 90th percentile (creases, contact shadows, gutter) are never sampled, so the new shape borrows texels
    from the open, evenly lit parts of the original.
    -> (vertex map: new vertex -> input vertex, triangles (re-indexed), source) with source = (tri, bary, ctri,
    cbary, s): a vertex's value = s * value(tri, bary) + (1 - s) * value(ctri, cbary) on the original."""
    if mode == "vertex":
        tri, bary = closest_on_mesh(P, N, OP, OT)
        return np.arange(len(P)), T, (tri, bary, tri, bary, np.ones(len(P)))
    if mode != "chart":
        raise ValueError(f"bake mode {mode!r} (known: chart, vertex)")
    cid = charts(OT, len(OP))
    G = np.arange(len(OT))
    if quality is not None:
        g = np.nonzero(quality >= QUALITY_CUT * np.percentile(quality, 90))[0]
        if len(g) >= 0.05 * len(OT):
            G = g
    good = np.zeros(len(OT), bool)
    good[G] = True
    C = P[T].mean(1)
    FN = _unit(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]))
    ftri, fbary = closest_on_mesh(C, FN, OP, OT[G], normal_min=CHART_NORMAL_MIN)
    ftri = G[ftri]
    fchart = cid[ftri]
    pairs = np.stack([T.reshape(-1), np.repeat(fchart, 3)], 1)
    uniq, inv = np.unique(pairs, axis=0, return_inverse=True)
    inv = inv.reshape(-1, 3)
    tri = np.zeros(len(uniq), np.int64)
    bary = np.zeros((len(uniq), 3))
    for ch in np.unique(uniq[:, 1]):
        sel = np.nonzero(uniq[:, 1] == ch)[0]
        sub = np.nonzero((cid == ch) & good)[0]
        t2, b2 = closest_on_mesh(P[uniq[sel, 0]], N[uniq[sel, 0]], OP, OT[sub])
        tri[sel] = sub[t2]
        bary[sel] = b2
    fs = np.ones(len(T))
    if OUV is not None:
        uv = (OUV[OT[tri]] * bary[:, :, None]).sum(1)              # lightmap UV per (vertex, chart)
        uc = (OUV[OT[ftri]] * fbary[:, :, None]).sum(1)            # the centre's texel per new triangle
        todo = np.arange(len(T))
        for s in FIT_STEPS:
            if not len(todo):
                break
            if s == 0:
                fs[todo] = 0
                break
            cu = uc[todo, None, :] + s * (uv[inv[todo]] - uc[todo, None, :])         # (k,3,2)
            Q = (_PROBE[None, :, :, None] * cu[:, None, :, :]).sum(2)                 # (k,7,2)
            ok = np.zeros(len(todo), bool)
            for ch in np.unique(fchart[todo]):
                m = fchart[todo] == ch
                sub = np.nonzero((cid == ch) & good)[0]
                ok[m] = _in_uv_tris(Q[m].reshape(-1, 2), OUV[OT[sub]]).reshape(-1, 7).all(1)
            fs[todo[ok]] = s
            todo = todo[~ok]
    shrink = np.nonzero(fs < 1)[0]
    vmap = list(uniq[:, 0])
    src = [list(tri), list(bary), list(tri), list(bary), [1.0] * len(uniq)]
    T2 = inv.copy()
    for f in shrink:
        for j in range(3):
            u = inv[f, j]
            T2[f, j] = len(vmap)
            vmap.append(uniq[u, 0])
            for lst, v in zip(src, (tri[u], bary[u], ftri[f], fbary[f], fs[f])):
                lst.append(v)
    # drop (vertex, chart) copies no triangle uses any more
    used = np.unique(T2)
    remap = -np.ones(len(vmap), np.int64)
    remap[used] = np.arange(len(used))
    src = tuple(np.asarray(x)[used] for x in src)
    return np.asarray(vmap)[used], remap[T2], src


def material_uv_set(seg):
    """The material UV set = the lowest-numbered ST stream; every other ST set is baked lighting (lightmap/AO atlas,
    Enlighten GI UVs) and gets sampled from the original surface."""
    sets = sorted(bl["set"] for bl in seg["blocks"] if bl["semantic"] == "ST")
    return sets[0] if sets else None


def build_streams(V, seg, P, N, T, UV, tile=4.0, bake="chart", ao=None, LM=None, source=None, gi_uv="sample",
                  up=None):
    """New data for every vertex block of `seg` (same streams, same order) for local-space geometry P/N/T.
    bake: how the baked-lighting UV sets are sampled (sample_baked). LM: own lightmap UVs per vertex: the
    lightmap set (ST 2) is then written from them, not sampled (the other baked sets still are). Returns ([bytes per
    block], report dict, P, T) - with bake='chart' vertices on chart borders are duplicated, so P/T can grow.
    source: (Visual, segment) the baked sets are sampled from (default: V, seg itself), e.g. the game's original
    segment when an earlier edit already hid or replaced this one (same streams, same lightmap).
    Or a prepared ({(semantic, set): array}, indices) in seg's local space (light_source: another mesh's surface).
    gi_uv: 'sample' (default) = the other baked sets (Enlighten GI, ST 5 in Stadium05) are sampled like above;
    'flat' = every vertex gets ONE constant UV in those sets: the centroid of one source triangle, the highest of its
    big up-facing ones (normal . up > 0.7, area >= 1/4 of the largest such; `up` = local up, default +z), else its
    largest triangle. A new shape whose long
    faces would span many GI texels of a template (sawtooth colour streaks) then reads one even GI value."""
    if gi_uv not in ("sample", "flat"):
        raise ValueError(f"gi_uv must be 'sample' or 'flat', not {gi_uv!r}")
    if source is not None and isinstance(source[0], dict):     # prepared ({(semantic, set): array}, indices)
        orig, oidx = source
    else:
        SV, sseg = source if source is not None else (V, seg)
        if [(b["semantic"], b["set"], b["type"]) for b in sseg["blocks"]] != [(b["semantic"], b["set"], b["type"]) for b in seg["blocks"]]:
            raise ValueError(f"segment {seg['k']}: bake source has other vertex streams")
        orig, oidx = SV.read(sseg)
    OP, OT = orig[("Vertex", 0)], oidx.reshape(-1, 3)
    uvset = material_uv_set(seg)
    if UV is None:
        UV = box_uv(P, N, tile)
    sts = sorted(bl["set"] for bl in seg["blocks"] if bl["semantic"] == "ST")
    lmset = sts[1] if len(sts) > 1 else None                  # the lightmap / AO atlas set (ST 2 in Stadium05)
    OUV = orig[("ST", lmset)][:, :2] if lmset is not None else None
    quality = None
    if OUV is not None and ao is not None:                      # baked AO seen at each original triangle
        H, W = ao.shape
        q = OUV[OT].mean(1)
        quality = ao[np.clip((q[:, 1] * H).astype(int), 0, H - 1), np.clip((q[:, 0] * W).astype(int), 0, W - 1)]
    vmap, T, (tri, bary, ctri, cbary, fs) = sample_baked(P, N, T, OP, OT, bake, OUV, quality)
    P, N, UV = P[vmap], N[vmap], UV[vmap]
    LM = None if LM is None else LM[vmap]
    sampled = {}
    ST = {}
    flat_tri = None
    if gi_uv == "flat":
        e1, e2 = OP[OT[:, 1]] - OP[OT[:, 0]], OP[OT[:, 2]] - OP[OT[:, 0]]
        cr = np.cross(e1, e2)
        area = np.linalg.norm(cr, axis=1)
        u = np.array([0.0, 0.0, 1.0]) if up is None else np.asarray(up, float) / np.linalg.norm(up)
        upf = (cr @ u) > 0.7 * np.maximum(area, 1e-12)
        if upf.any():                       # the highest of the big up-facing faces: open sky, least bounce colour
            big = upf & (area >= 0.25 * area[upf].max())
            flat_tri = int(np.argmax(np.where(big, OP[OT].mean(1) @ u, -np.inf)))
        else:
            flat_tri = int(np.argmax(area))
    for bl in seg["blocks"]:
        if bl["semantic"] == "ST":
            if bl["set"] == uvset:
                n = STREAM_TYPES[bl["type"]][1]
                ST[bl["set"]] = np.concatenate([UV, np.zeros((len(P), n - 2))], 1)
            elif bl["set"] == lmset and LM is not None:
                n = STREAM_TYPES[bl["type"]][1]
                ST[bl["set"]] = np.concatenate([LM, np.zeros((len(P), n - 2))], 1)
            elif flat_tri is not None and bl["set"] != lmset:
                src = orig[("ST", bl["set"])]
                ST[bl["set"]] = np.repeat(src[OT[flat_tri]].mean(0)[None, :], len(P), 0)
                sampled[bl["set"]] = ("flat", ST[bl["set"]][0, :2].round(4).tolist())
            else:
                src = orig[("ST", bl["set"])]
                ST[bl["set"]] = fs[:, None] * (src[OT[tri]] * bary[:, :, None]).sum(1) + \
                    (1 - fs[:, None]) * (src[OT[ctri]] * cbary[:, :, None]).sum(1)
                sampled[bl["set"]] = (ST[bl["set"]][:, :2].min(0).round(4).tolist(), ST[bl["set"]][:, :2].max(0).round(4).tolist())
    out = []
    for bl in seg["blocks"]:
        sem, s, (dt, n) = bl["semantic"], bl["set"], STREAM_TYPES[bl["type"]]
        if sem == "Vertex":
            a = P
        elif sem == "Normal":
            a = N
        elif sem == "Color":
            a = np.ones((len(P), n))
        elif sem == "ST":
            a = ST[s]
        elif sem in ("Tangent", "Binormal"):
            uv = ST.get(s, ST.get(uvset))[:, :2] if ST else UV
            Tn, hand = tangent_frame(P, N, T, uv)
            if sem == "Tangent":
                ow = orig[(sem, s)][:, 3] if n == 4 else None
                w = hand if (ow is not None and np.any(ow != 0)) else np.zeros(len(P))
                a = np.concatenate([Tn, w[:, None]], 1) if n == 4 else Tn
            else:
                a = np.cross(N, Tn) * hand[:, None]
        else:
            raise ValueError(f"segment {seg['k']}: stream {sem} set {s} has no rule")
        a = np.asarray(a, np.float64)
        if a.shape[1] < n:
            a = np.concatenate([a, np.zeros((len(a), n - a.shape[1]))], 1)
        out.append(np.ascontiguousarray(a[:, :n]).astype(dt).tobytes())
    rep = dict(material_uv_set=uvset, sampled_sets=sampled, bake=bake, gi_uv=gi_uv, flat_triangle=flat_tri,
               own_lightmap_set=lmset if LM is not None else None,
               sampled_triangles=sorted(set(int(x) for x in tri)),
               fit={str(x): int((fs[T[:, 0]] == x).sum()) for x in FIT_STEPS})
    return out, rep, P, T


# ---- the edit -------------------------------------------------------------------------------------------------
BOUNDS_MIN, BOUNDS_SIZE = 0, 13      # PMeshInstanceBounds packed: m_min 3f @0, m_size 3f @13 (local space)


def _union(bmin, bsize, lo, hi):
    lo2, hi2 = np.minimum(bmin, lo), np.maximum(bmin + bsize, hi)
    return lo2, hi2 - lo2


def _put_bounds(buf, off, bmin, bsize):
    struct.pack_into("<3f", buf, off + BOUNDS_MIN, *map(float, bmin))
    struct.pack_into("<3f", buf, off + BOUNDS_SIZE, *map(float, bsize))


def level_instances(data, name):
    """A level (.plv, e.g. assets/LevelEditor/baseball/Levels/Stadium05A.plv) places park meshes through its OWN
    PMeshInstance objects (m_mesh = an import '...StadiumNN.DAE#<name>-mesh'), each with its own PWorldMatrix and
    PMeshInstanceBounds. -> [(instance, bounds object file offset, R, t, (min, size))]."""
    c = Cluster(bytes(data))
    b = c.data
    ptr = F.decode(c, "pointer")
    arr = F.decode(c, "array")
    imp = c.list_of("PAssetReferenceImport")
    names = {f["object"]: b[imp.arrays + f["offset"]: b.index(b"\0", imp.arrays + f["offset"])].decode("latin1")
             for f in arr[imp.index]}
    t = F.tail_offsets(c)
    nuser = struct.unpack_from("<I", b, 0x30)[0]
    user = [struct.unpack_from("<3I", b, t["user"] + 12 * i) for i in range(nuser)]

    def import_name(uid):                     # user fixup data = big-endian u16 index into PAssetReferenceImport
        tid, sz, off = user[uid]
        if sz != 2:
            return ""
        return names.get(struct.unpack(">H", b[t["user_data"] + off: t["user_data"] + off + 2])[0], "")

    inst, wm, bd = c.list_of("PMeshInstance"), c.list_of("PWorldMatrix"), c.list_of("PMeshInstanceBounds")
    isz, bsz = inst.object_bytes // inst.count, bd.object_bytes // bd.count
    by_obj = {}
    for f in ptr[inst.index]:
        by_obj.setdefault(f["object"], []).append(f)
    out = []
    want = ("#" + name, "#" + name + "-mesh")
    for k, fs in by_obj.items():
        if not any(f.get("user") is not None and import_name(f["user"]).endswith(want) for f in fs):
            continue
        w = [f for f in fs if f.get("user") is None and f["list"] == wm.index]
        bb = [f for f in fs if f.get("user") is None and f["list"] == bd.index]
        if len(w) != 1 or len(bb) != 1:
            raise ValueError(f"level instance {k}: {len(w)} matrices, {len(bb)} bounds")
        f = struct.unpack_from("<12f", b, wm.objects + 48 * w[0]["target"])
        R = np.array([[f[3], f[0], f[4]], [f[7], f[1], f[5]], [f[11], f[2], f[6]]], np.float64)
        bo = bd.objects + bsz * bb[0]["target"]
        out.append((k, bo, R, np.array(f[8:11], np.float64),
                    (np.array(struct.unpack_from("<3f", b, bo)), np.array(struct.unpack_from("<3f", b, bo + 13)))))
    return out


def grow_level_bounds(data, name, geo):
    """Same-size edit of a level: every instance of mesh `name` gets bounds = union(old, new geometry's local box).
    -> (bytes, report)."""
    hits = level_instances(data, name)
    if not hits:
        raise KeyError(f"no instance of {name!r} in this level")
    buf = bytearray(data)
    rep = []
    for k, bo, R, t, (bmin, bsize) in hits:
        P = (geo.P - t) @ np.linalg.inv(R).T
        nmin, nsize = _union(bmin, bsize, P.min(0), P.max(0))
        _put_bounds(buf, bo, nmin, nsize)
        rep.append(dict(instance=k, old=(bmin.round(3).tolist(), (bmin + bsize).round(3).tolist()),
                        new=(nmin.round(3).tolist(), (nmin + nsize).round(3).tolist())))
    return bytes(buf), rep


def replace_mesh(data, name, geo, same_size=False, allow_outside_bounds=False, grow_bounds=False, tile=4.0,
                 max_edge=None, bake="chart", segment=None, bake_from=None, gi_uv="sample", light_from=None):
    """New cluster bytes with mesh `name`'s geometry replaced by `geo` (Geometry in world space).
    same_size: keep every count (pad with degenerate vertices/triangles; the new mesh must fit); the cluster keeps
    its exact size. Otherwise the vertex/index blocks grow or shrink and every later GPU offset shifts.
    grow_bounds: the instance's PMeshInstanceBounds become union(old, new) (the levels keep their own copy: grow
    those with grow_level_bounds).
    Lighting fix (2026-12-01): max_edge (metres; None = auto_max_edge, 0 = off) first splits every longer edge,
    so big flat faces get enough vertices to follow the borrowed lightmap; bake='chart' keeps each triangle's
    baked UVs inside one chart of the original (sample_baked). The T3 rule = max_edge=0, bake='vertex'.
    segment: which segment (material piece) of a multi-segment mesh gets the geometry (0-based); the others keep
    theirs (hide them with hide_mesh).
    bake_from: cluster bytes to borrow the baked lighting from (the game's original cluster when `data` already
    holds earlier edits: a hidden segment is one 1 mm triangle, nothing to sample).
    gi_uv: 'flat' = one constant UV in the non-lightmap baked sets (Enlighten GI) for the whole mesh (build_streams).
    light_from: name of ANOTHER park mesh whose surface the baked sets (lightmap ST 2, Enlighten ST 5) are sampled
    from at the same world positions, instead of the template's (light_source). Pair it with mesh_add's light_from
    (same lightmap / Enlighten ids on the instances), e.g. a sticker on the grass: light_from='FieldGrass'.
    Returns (bytes, report)."""
    V = Visual(data)
    mesh = V.find_mesh(name)
    segs = V.segments(mesh)
    if segment is None and len(segs) != 1:
        raise ValueError(f"mesh {name!r} has {len(segs)} segments (material pieces): pick one with 'segment' "
                         f"(0-{len(segs) - 1})")
    if segment is not None and not 0 <= segment < len(segs):
        raise ValueError(f"mesh {name!r} has {len(segs)} segments, no segment {segment}")
    seg = segs[segment or 0]
    insts = V.instances_of(mesh)
    if len(insts) != 1:
        raise ValueError(f"mesh {name!r} is placed {len(insts)} times (only a single instance is supported)")
    R, t = V.matrix(insts[0])
    Ri = np.linalg.inv(R)
    P = (geo.P - t) @ Ri.T
    T = geo.T if np.linalg.det(R) > 0 else geo.T[:, ::-1]      # a mirroring placement flips the winding
    # normals: world -> local with the inverse transpose of the world->local map, i.e. n_local ~ R^T n_world
    N = vertex_normals(P, T) if geo.N is None else _unit(geo.N @ R)
    if T.min() < 0 or T.max() >= len(P):
        raise ValueError("triangle index out of range")
    n_in = (len(P), len(T))
    UV, LM = geo.UV, geo.LM
    if LM is not None and len(LM) != len(geo.P):
        raise ValueError("Geometry.LM must have one lightmap UV per vertex")
    if max_edge is None:
        max_edge = 0.0 if same_size else auto_max_edge(geo.P)
    if max_edge:                                    # subdivide in WORLD metres (local space may be scaled)
        scale = float(np.cbrt(abs(np.linalg.det(R))))
        attrs = [a for a in (UV, LM) if a is not None]
        P, T, attrs, (N,) = subdivide(P, T, max_edge / scale, attrs, [N])
        UV = attrs.pop(0) if UV is not None else None
        LM = attrs.pop(0) if LM is not None else None
    bmin, bsize = V.bounds(insts[0])
    lo, hi = P.min(0), P.max(0)
    inside = bool(np.all(lo >= bmin - 0.01) and np.all(hi <= bmin + bsize + 0.01))
    if not inside and not (allow_outside_bounds or grow_bounds):
        raise ValueError(f"new mesh leaves the instance bounds (local {lo.round(2)}..{hi.round(2)}, bounds "
                         f"{bmin.round(2)}..{(bmin + bsize).round(2)}): set grow_bounds and grow the levels' own "
                         f"copies too (mesh_bounds op), or stay inside")
    SV, sinst, sseg = V, insts[0], seg
    if bake_from is not None:
        B = Visual(bake_from)
        if name in B.mesh_names() or name + "-mesh" in B.mesh_names():   # a mesh added by mesh_add is not in the
            SV = B                                                         # original: it keeps its own (copied) data
            smesh = SV.find_mesh(name)
            sseg, sinst = SV.segments(smesh)[segment or 0], SV.instances_of(smesh)[0]
    src, up = (SV, sseg), SV.matrix(sinst)[0].T @ np.array([0.0, 0.0, 1.0])
    if light_from is not None:
        LV = SV if light_from in SV.mesh_names() or light_from + "-mesh" in SV.mesh_names() else V
        sinst, src = light_source(LV, light_from, SV.read(sseg)[0], seg, R, t)
        SV, up = LV, Ri @ np.array([0.0, 0.0, 1.0])
    ao = SV.baked_ao(sinst) if bake == "chart" else None
    blocks, rep, P, T = build_streams(V, seg, P, N, T, UV, tile, bake, ao, LM, source=src, gi_uv=gi_uv, up=up)
    if light_from is not None:
        rep["light_from"] = dict(mesh=light_from, instance=sinst, lightmap_id=SV.lightmap_id(sinst))
    if len(P) > 65535:
        raise ValueError(f"{len(P)} vertices after tessellation (max_edge {max_edge:g} m) / chart splits: u16 "
                         f"indices allow 65,535; raise max_edge or simplify the shape")
    n0 = seg["blocks"][0]["count"]
    idx = T.reshape(-1).astype(np.int64)
    nv, ni = len(P), len(idx)
    if same_size:
        if nv > n0 or ni > seg["icount"]:
            raise ValueError(f"same_size: new mesh has {nv} vertices / {ni} indices, the original {n0} / {seg['icount']}")
        blocks = [x + x[:bl["stride"]] * (n0 - nv) for x, bl in zip(blocks, seg["blocks"])]   # copies of vertex 0
        idx = np.concatenate([idx, np.zeros(seg["icount"] - ni, np.int64)])                  # degenerate triangles
        nv, ni = n0, seg["icount"]
    out = _splice(V, seg, blocks, idx.astype("<u2").tobytes(), nv, ni)
    new_bounds = None
    if grow_bounds and not inside:
        w = V._one("PMeshInstance", insts[0], "PMeshInstanceBounds", V.member_id("PMeshInstance", "m_bounds"))
        nmin, nsize = _union(bmin, bsize, lo, hi)
        buf = bytearray(out)
        _put_bounds(buf, V.obj("PMeshInstanceBounds", w["target"]), nmin, nsize)   # objects sit before the GPU data
        out = bytes(buf)
        new_bounds = (nmin.round(3).tolist(), (nmin + nsize).round(3).tolist())
    rep.update(input=n_in, max_edge=max_edge, bounds_grown=new_bounds, mesh=mesh, segment=seg["k"], instance=insts[0], vertices=(n0, nv), indices=(seg["icount"], ni),
               used=(len(P), len(T) * 3), local_bounds=(lo.round(3).tolist(), hi.round(3).tolist()), inside=inside,
               size=(len(V.b), len(out)))
    return out, rep


def light_source(LV, name, tmpl, seg, R, t):
    """The baked-lighting source for a mesh drawn ON another mesh's surface: every segment of park mesh `name` (in
    Visual LV, single instance) brought into the edited mesh's local space (world = R @ local + t), as a prepared
    build_streams source. Only u, v of each baked ST set are borrowed; their other components (e.g. HomeBaseDecal's
    constant ST 2 z) stay the template's (tmpl = the template segment's streams), as the template's shader expects.
    -> (light instance, (streams, indices))."""
    lm = LV.find_mesh(name)
    insts = LV.instances_of(lm)
    if len(insts) != 1:
        raise ValueError(f"light_from {name!r} is placed {len(insts)} times (single instance only)")
    lR, lt = LV.matrix(insts[0])
    M = np.linalg.inv(R) @ lR
    sets = [bl["set"] for bl in seg["blocks"] if bl["semantic"] == "ST" and bl["set"] != material_uv_set(seg)]
    P, ST, T, base = [], {s: [] for s in sets}, [], 0
    for sg in LV.segments(lm):
        s, idx = LV.read(sg)
        for k in sets:
            if ("ST", k) not in s:
                raise ValueError(f"light_from {name!r}: segment {sg['k']} has no ST {k} set")
            a = tmpl[("ST", k)].mean(0)[None, :].repeat(len(s[("ST", k)]), 0)
            a[:, :2] = s[("ST", k)][:, :2]
            ST[k].append(a)
        P.append(s[("Vertex", 0)] @ M.T + np.linalg.inv(R) @ (lt - t))
        T.append(idx.reshape(-1, 3) + base)
        base += len(s[("Vertex", 0)])
    T = np.concatenate(T)
    out = {k: v for k, v in tmpl.items() if k[0] in ("Tangent", "Binormal")}    # only their w flags are read
    out[("Vertex", 0)] = np.concatenate(P)
    out.update({("ST", k): np.concatenate(v) for k, v in ST.items()})
    return insts[0], (out, (T if np.linalg.det(M) > 0 else T[:, ::-1]).reshape(-1))


def segment_count(data, name):
    V = Visual(data)
    return len(V.segments(V.find_mesh(name)))


def hide_mesh(data, name, segments=None):
    """Hide a park mesh (or some of its segments): each segment's geometry becomes one 1 mm triangle at the corner of
    its instance's culling box (smallest legal draw; no object is removed). -> (bytes, report)."""
    V = Visual(data)
    mesh = V.find_mesh(name)
    n = len(V.segments(mesh))
    insts = V.instances_of(mesh)
    if len(insts) != 1:
        raise ValueError(f"mesh {name!r} is placed {len(insts)} times (only a single instance is supported)")
    R, t = V.matrix(insts[0])
    bmin, bsize = V.bounds(insts[0])
    c = R @ (bmin + 0.001 * bsize) + t
    tri = Geometry([c, c + (0.001, 0, 0), c + (0, 0.001, 0)], [[0, 1, 2]], normals=[(0, 0, 1)] * 3, uv=[(0, 0)] * 3)
    picks = list(range(n)) if segments is None else list(segments)
    out, reps = data, []
    for k in picks:
        out, r = replace_mesh(out, name, tri, max_edge=0, bake="vertex", segment=k if n > 1 else None)
        reps.append(r)
    return out, dict(segments=picks, of=n, size=(len(data), len(out)), vertices=[r["vertices"] for r in reps])


def in_region(W, region):
    """W (n,3) world points -> bool: inside region {"angles": [a0, a1] (game degrees, 0 = RF line), "r": [r0, r1]
    (metres from home), "z": [z0, z1]}; a missing key = no limit."""
    a = np.degrees(np.arctan2(W[:, 1], W[:, 0]))
    r = np.hypot(W[:, 0], W[:, 1])
    ok = np.ones(len(W), bool)
    for v, key in ((a, "angles"), (r, "r"), (W[:, 2], "z")):
        if key in region:
            lo, hi = region[key]
            ok &= (v >= lo) & (v <= hi)
    return ok


def cut_mesh(data, name, region, segments=None):
    """Remove a park mesh's triangles whose centre lies inside `region` (see in_region), computed from the player's
    own file: vertex data stays as it is, only the index block shrinks (a segment left empty keeps one degenerate
    triangle). -> (bytes, report)."""
    V = Visual(data)
    mesh = V.find_mesh(name)
    insts = V.instances_of(mesh)
    if len(insts) != 1:
        raise ValueError(f"mesh {name!r} is placed {len(insts)} times (only a single instance is supported)")
    nseg = len(V.segments(mesh))
    picks = list(range(nseg)) if segments is None else list(segments)
    out, cut = data, []
    for k in picks:
        V = Visual(out)
        seg = V.segments(mesh)[k]
        R, t = V.matrix(insts[0])
        st, idx = V.read(seg)
        pos = st.get(("Vertex", 0), st.get(("SkinnableVertex", 0)))   # skinned props: bind pose
        W = pos @ R.T + t
        T = idx.reshape(-1, 3)
        gone = in_region(W[T].mean(1), region)
        keep = T[~gone]
        if not len(keep):
            keep = np.zeros((1, 3), np.int64)
        blocks = [bytes(V.b[V.vb0 + bl["off"]: V.vb0 + bl["off"] + bl["size"]]) for bl in seg["blocks"]]
        nv = seg["blocks"][0]["count"]
        out = _splice(V, seg, blocks, keep.reshape(-1).astype("<u2").tobytes(), nv, keep.size)
        cut.append((k, int(gone.sum()), len(T)))
    return out, dict(segments=cut, size=(len(data), len(out)))


def _pack_matrix(buf, off, R, t):
    """Write (R, t) into a packed PWorldMatrix at `off` (inverse of Visual.matrix / level_instances)."""
    f = [0.0] * 12
    f[3], f[0], f[4] = R[0]
    f[7], f[1], f[5] = R[1]
    f[11], f[2], f[6] = R[2]
    f[8:11] = t
    struct.pack_into("<12f", buf, off, *map(float, f))


def place_transform(R, t, move=(0, 0, 0), turn=0.0, pivot=None, scale=1.0):
    """New placement of an instance (world = R @ local + t): turned `turn` degrees about z (counter-clockwise seen
    from above) and scaled by `scale` around `pivot` (x, y; z stays), then moved by `move` (metres)."""
    a = math.radians(turn)
    Rz = np.array([[math.cos(a), -math.sin(a), 0.0], [math.sin(a), math.cos(a), 0.0], [0.0, 0.0, 1.0]]) * scale
    p = np.array([pivot[0], pivot[1], 0.0]) if pivot is not None else np.zeros(3)
    return Rz @ R, Rz @ (t - p) + p + np.asarray(move, np.float64)


def instance_pivot(V, inst):
    """Centre of an instance's culling box, in world x/y (the default pivot of place_mesh)."""
    R, t = V.matrix(inst)
    bmin, bsize = V.bounds(inst)
    c = R @ (bmin + bsize / 2) + t
    return [float(c[0]), float(c[1])]


def place_mesh(data, name, move=(0, 0, 0), turn=0.0, pivot=None, scale=1.0, restore_from=None, source=None):
    """mesh_place (park .DAE): move / turn / scale a park mesh's single instance (its PWorldMatrix; the culling box is
    local, so it moves along) and, with `restore_from` (the game's original cluster), first put back the ORIGINAL
    geometry of `source` (default `name`) in every segment: undoes an earlier mesh_cut / mesh_hide, or gives a
    mesh_add copy its template's full shape. Baked lighting (lightmap UVs, lightmap id) travels with the mesh.
    Nothing of the game is in the mod: the geometry comes from the player's own file at apply time.
    -> (bytes, report). The levels place the mesh with their own matrices: place_level_mesh with the same pivot."""
    V = Visual(data)
    mesh = V.find_mesh(name)
    insts = V.instances_of(mesh)
    if len(insts) != 1:
        raise ValueError(f"mesh {name!r} is placed {len(insts)} times (only a single instance is supported)")
    out, restored = data, []
    if restore_from is not None:
        O = Visual(restore_from)
        src = source or name
        osegs = O.segments(O.find_mesh(src))
        nseg = len(V.segments(mesh))
        if len(osegs) != nseg:
            raise ValueError(f"{src!r} has {len(osegs)} segments in the original, {name!r} has {nseg}")
        for k in range(nseg):
            V = Visual(out)
            seg, oseg = V.segments(mesh)[k], osegs[k]
            lay = lambda sg: [(b["semantic"], b["set"], b["type"], b["stride"]) for b in sg["blocks"]]
            if lay(seg) != lay(oseg) or seg["itype"] != oseg["itype"]:
                raise ValueError(f"segment {k}: other vertex streams than the original {src!r}")
            blocks = [bytes(O.b[O.vb0 + b["off"]: O.vb0 + b["off"] + b["size"]]) for b in oseg["blocks"]]
            idx = bytes(O.b[O.ib0 + oseg["ioff"]: O.ib0 + oseg["ioff"] + oseg["isize"]])
            out = _splice(V, seg, blocks, idx, oseg["blocks"][0]["count"], oseg["icount"])
            restored.append((k, oseg["blocks"][0]["count"], oseg["icount"] // 3))
    V = Visual(out)
    inst = V.instances_of(mesh)[0]
    R, t = V.matrix(inst)
    if pivot is None:
        pivot = instance_pivot(V, inst)
    R2, t2 = place_transform(R, t, move, turn, pivot, scale)
    w = V._one("PMeshInstance", inst, "PWorldMatrix", V.member_id("PMeshInstance", "m_localToWorldMatrix"))
    buf = bytearray(out)
    _pack_matrix(buf, V.obj("PWorldMatrix", w["target"]), R2, t2)
    return bytes(buf), dict(restored=restored, pivot=[round(float(x), 3) for x in pivot],
                            t=(t.round(3).tolist(), t2.round(3).tolist()), size=(len(data), len(buf)))


def place_level_mesh(data, name, move=(0, 0, 0), turn=0.0, pivot=None, scale=1.0):
    """mesh_place (level .plv): the same move for the level's own instance(s) of mesh `name` (same size).
    pivot None = the centre of the level instance's own culling box (= the park's, which it copies)."""
    hits = level_instances(data, name)
    if not hits:
        raise KeyError(f"no instance of {name!r} in this level")
    c = Cluster(bytes(data))
    ptr = F.decode(c, "pointer")
    inst, wm = c.list_of("PMeshInstance"), c.list_of("PWorldMatrix")
    buf = bytearray(data)
    rep = []
    for k, bo, R, t, (bmin, bsize) in hits:
        w = [f for f in ptr[inst.index] if f["object"] == k and f.get("user") is None and f["list"] == wm.index]
        pv = pivot if pivot is not None else (R @ (bmin + bsize / 2) + t)[:2]
        R2, t2 = place_transform(R, t, move, turn, pv, scale)
        _pack_matrix(buf, wm.objects + 48 * w[0]["target"], R2, t2)
        rep.append(dict(instance=k, t=(t.round(3).tolist(), t2.round(3).tolist())))
    return bytes(buf), rep


def _splice(V, seg, new_blocks, new_idx, nv, ni):
    b = bytearray(V.b)
    mine = {bl["k"]: x for bl, x in zip(seg["blocks"], new_blocks)}
    nblk = V.L["PDataBlock"].count
    allb = []
    for k in range(nblk):
        o = V.obj("PDataBlock", k)
        allb.append((struct.unpack_from("<I", b, o + DB_OFF)[0], struct.unpack_from("<I", b, o + DB_SIZE)[0], k))
    allb.sort()
    pos = 0
    vb = bytearray()
    for off, size, k in allb:
        if off != pos:
            raise ValueError(f"vertex buffer is not tiled back to back at block {k} ({off} != {pos})")
        pos += size
        o = V.obj("PDataBlock", k)
        data = mine.get(k)
        if data is None:
            data = V.b[V.vb0 + off: V.vb0 + off + size]
        else:
            struct.pack_into("<I", b, o + DB_COUNT, nv)
            struct.pack_into("<I", b, o + DB_SIZE, len(data))
        struct.pack_into("<I", b, o + DB_OFF, len(vb))
        vb += data
    if pos != V.vb_size:
        raise ValueError("vertex blocks don't cover the vertex buffer")
    nseg = V.L["PMeshSegment"].count
    alls = []
    for k in range(nseg):
        o = V.obj("PMeshSegment", k)
        alls.append((struct.unpack_from("<I", b, o + SG_OFF)[0], struct.unpack_from("<I", b, o + SG_SIZE)[0], k))
    alls.sort()
    ib = bytearray()
    pos = 0
    for off, size, k in alls:
        if off < pos or off - pos >= IB_ALIGN or off % IB_ALIGN:
            raise ValueError(f"index buffer layout unexpected at segment {k} ({off}, previous end {pos})")
        pos = off + size
        ib += bytes(-len(ib) % IB_ALIGN)
        o = V.obj("PMeshSegment", k)
        if k == seg["k"]:
            data = new_idx
            struct.pack_into("<I", b, o + SG_MAX, nv - 1)
            struct.pack_into("<I", b, o + SG_COUNT, ni)
            struct.pack_into("<I", b, o + SG_SIZE, len(data))
        else:
            data = V.b[V.ib0 + off: V.ib0 + off + size]
        struct.pack_into("<I", b, o + SG_OFF, len(ib))
        ib += data
    if pos > V.ib_size or V.ib_size - pos >= IB_ALIGN:
        raise ValueError("index blocks don't cover the index buffer")
    ib += bytes(V.ib_size - pos)          # the original's tail padding (0 in Stadium05)
    struct.pack_into("<I", b, 0x48, len(ib))
    struct.pack_into("<I", b, 0x4C, len(vb))
    return bytes(b[:V.ib0]) + bytes(ib) + bytes(vb) + V.b[V.vb0 + V.vb_size:]


def check(old, new, name):
    """Offline verification of a replace_mesh result. Returns a list of problems (empty = fine)."""
    A, B = Visual(old), Visual(new)
    probs = []
    if A.c.list_count != B.c.list_count:
        probs.append("instance list count changed")
    for la, lb in zip(A.c.lists, B.c.lists):
        if la.header != lb.header:
            probs.append(f"list {la.index} header changed")
    if A.ptr != B.ptr or A.arr != B.arr:
        probs.append("fixups changed")
    ta, tb = F.tail_offsets(A.c), F.tail_offsets(B.c)
    if old[ta["user_data"]:ta["end"]] != new[tb["user_data"]:tb["end"]]:
        probs.append("fixup tables / user data changed")
    mesh = B.find_mesh(name)
    edited = set(B.segment_ids(mesh))
    eb = {bl["k"] for k in edited for bl in B.segment(k)["blocks"]}
    for k in range(A.L["PDataBlock"].count):
        if k in eb:
            continue
        ba, bb = A.block(k), B.block(k)
        if (ba["count"], ba["size"], ba["stride"]) != (bb["count"], bb["size"], bb["stride"]):
            probs.append(f"block {k} header changed")
        elif A.b[A.vb0 + ba["off"]:A.vb0 + ba["off"] + ba["size"]] != B.b[B.vb0 + bb["off"]:B.vb0 + bb["off"] + bb["size"]]:
            probs.append(f"block {k} data changed")
    for k in range(A.L["PMeshSegment"].count):
        if k in edited:
            continue
        sa, sb = A.segment(k), B.segment(k)
        if (sa["icount"], sa["imax"]) != (sb["icount"], sb["imax"]):
            probs.append(f"segment {k} index header changed")
        elif A.b[A.ib0 + sa["ioff"]:A.ib0 + sa["ioff"] + sa["isize"]] != B.b[B.ib0 + sb["ioff"]:B.ib0 + sb["ioff"] + sb["isize"]]:
            probs.append(f"segment {k} indices changed")
    # coverage
    blocks = sorted((B.block(k)["off"], B.block(k)["size"]) for k in range(B.L["PDataBlock"].count))
    pos = 0
    for off, size in blocks:
        if off != pos:
            probs.append(f"VB gap/overlap at {off}")
            break
        pos += size
    if pos != B.vb_size:
        probs.append(f"VB covered {pos} of {B.vb_size}")
    segs = sorted((B.segment(k)["ioff"], B.segment(k)["isize"]) for k in range(B.L["PMeshSegment"].count))
    pos = 0
    for off, size in segs:
        if off < pos or off - pos >= IB_ALIGN or off % IB_ALIGN:
            probs.append(f"IB layout bad at {off}")
            break
        pos = off + size
    if B.ib_size - pos not in range(IB_ALIGN):
        probs.append(f"IB covered {pos} of {B.ib_size}")
    # textures identical
    if old[A.vb0 + A.vb_size:] != new[B.vb0 + B.vb_size:]:
        probs.append("texture data changed")
    for k in edited:
        sg = B.segment(k)
        s, idx = B.read(sg)
        n = sg["blocks"][0]["count"]
        if any(bl["count"] != n or bl["size"] != n * bl["stride"] for bl in sg["blocks"]):
            probs.append(f"segment {k}: block counts disagree")
        if idx.max() >= n or sg["imax"] != n - 1 or sg["isize"] != 2 * sg["icount"]:
            probs.append(f"segment {k}: index range bad")
    return probs
