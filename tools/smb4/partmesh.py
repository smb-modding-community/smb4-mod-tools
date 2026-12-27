"""Player part files (Bodies/Heads *.DAE) as editable detail levels: cut cloth, add own geometry, write the file back.

    part = Part(blob)                       # part.levels: most detailed first
    edge = level.clip(P -> signed distance) # keep the positive side; returns the points along the cut
    level.add(pos, normal, uv, tri, ride)   # new geometry that moves with the old points nearest to `ride`
    new = part.save()                       # a level that still fits keeps its size, one that doesn't grows

Unlike gearshape.write (which swaps a whole shape inside the old size) the game's own points stay as they are, with every
stream they have (jersey number places, head colours, skin weights). Frame = gear3d's: metres, Y up, the player looks at +z,
their left is +x; UVs are the game's (v down).
"""
import struct

from . import clusterwrite as W, gear3d  # noqa: F401  (gear3d adds the user site-packages: numpy)

import numpy as np  # noqa: E402

DTYPE = {2: "<f4", 3: "<f4", 7: "<f2", 19: "u1"}        # PVertexStream type -> numbers in it
POS, FLOAT4, HALF4, BONES = 2, 3, 7, 19
GPU_INDEX, GPU_VERTEX = 0x48 // 4, 0x4C // 4            # header words: size of both buffers at the end of the file


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def _game(v):
    return np.c_[v[:, 0], -v[:, 2], v[:, 1]]


def _ours(v):
    return np.c_[v[:, 0], v[:, 2], -v[:, 1]]


class Level:
    """P, N, UV, TAN: points; W: how much of each bone (named in .bones) a point follows; rest: {stream: values} of the other
    streams; T: triangles."""

    def follow(self, at, near=6):
        """Bone shares for the points `at`: a blend of what the nearest points follow."""
        out = np.empty((len(at), self.W.shape[1]))
        used = np.unique(self.T)
        P, W_ = self.P[used], self.W[used]
        for i in range(0, len(at), 256):
            d = np.linalg.norm(P[None] - at[i:i + 256, None], axis=2)
            k = np.argpartition(d, min(near, len(P) - 1), 1)[:, :near]
            w = 1 / (np.take_along_axis(d, k, 1) + .002) ** 2
            out[i:i + 256] = (W_[k] * w[..., None]).sum(1) / w.sum(1, keepdims=True)
        return out

    def add(self, P, N, UV, T, ride=None, weights=None):
        """New points and triangles; returns the index of the first point. ride: the place each point moves with (default:
        itself); weights: bone shares instead."""
        first, n = len(self.P), len(P)
        if weights is None:
            weights = self.follow(np.asarray(P if ride is None else ride, float))
        up = np.where(np.abs(N[:, 1:2]) > .9, np.float64([[1, 0, 0]]), np.float64([[0, 1, 0]]))
        self.P, self.N = np.r_[self.P, P], np.r_[self.N, N]
        self.UV = np.r_[self.UV, UV]
        self.TAN = np.r_[self.TAN, np.c_[unit(np.cross(up, N)), np.ones(n)]]
        self.W = np.r_[self.W, weights]
        for k, v in self.rest.items():                   # number places etc.: like a point without any
            self.rest[k] = np.r_[v, np.repeat(v[self.plain:self.plain + 1], n, 0)]
        self.T = np.r_[self.T, np.asarray(T, np.int64) + first]
        return first

    def clip(self, height):
        """Keep the part where height(P) >= 0. Returns [(i, j)]: the edges along the cut, each in the direction of its triangle."""
        h = height(self.P)
        on = np.abs(h) < 1e-5
        side = np.where(on, 0, np.sign(h)).astype(int)
        s = side[self.T]
        keep, cut = (s >= 0).all(1) & (s > 0).any(1), (s > 0).any(1) & (s < 0).any(1)
        new, tris, edges = {}, [self.T[keep]], []

        def at(a, b):                                    # the point where edge a-b meets the cut
            key = (a, b) if a < b else (b, a)
            if key not in new:
                new[key] = len(self.P) + len(new)
            return new[key]
        extra = []
        for t in self.T[cut]:
            poly, line = [], []
            for a, b in zip(t, np.roll(t, -1)):
                if side[a] >= 0:
                    poly.append(a)
                    if side[a] == 0:
                        line.append(a)
                if side[a] * side[b] < 0:
                    poly.append(at(a, b))
                    line.append(poly[-1])
            extra += [(poly[0], poly[k], poly[k + 1]) for k in range(1, len(poly) - 1)]
            if len(line) == 2:                           # in the triangle's own direction
                i, j = (poly.index(x) for x in line)
                edges.append(tuple(line) if (i + 1) % len(poly) == j else (line[1], line[0]))
        a, b = (np.array([k[i] for k in new], int) for i in (0, 1))
        if len(new):
            t = (h[a] / (h[a] - h[b]))[:, None]
            mix = lambda v: v[a] * (1 - t) + v[b] * t
            self.P, self.UV, self.W = (np.r_[v, mix(v)] for v in (self.P, self.UV, self.W))
            self.N, self.TAN = np.r_[self.N, unit(mix(self.N))], np.r_[self.TAN, np.c_[unit(mix(self.TAN[:, :3])), self.TAN[a, 3]]]
            self.rest = {k: np.r_[v, mix(v)] for k, v in self.rest.items()}
        # stock edges that already lie on the cut
        for t, st in zip(self.T[keep], side[self.T[keep]]):
            z = [k for k in range(3) if st[k] == 0]
            if len(z) == 2:
                i, j = z if z != [0, 2] else (2, 0)
                edges.append((t[i], t[j]))
        self.T = np.concatenate([tris[0], np.array(extra, np.int64).reshape(-1, 3)])
        return edges


    def extrude(self, edges, rings, uvs=None, weights=None):
        """Cloth on from the edges of a clip: rings(pos of the points along the cut) -> [their next places], one row after the
        other; uvs(their uv) -> [rows of uv] (default: the same); weights(place) -> bone shares (default: the edge's own)."""
        ids, e = np.unique(np.array(edges, int), return_inverse=True)
        e, rows = e.reshape(-1, 2), rings(self.P[ids])
        tex, n = uvs(self.UV[ids]) if uvs else [self.UV[ids]] * len(rows), len(ids)
        a, b = e.T
        T = np.concatenate([np.r_[np.c_[b, a, a + n], np.c_[b, a + n, b + n]] + n * k for k in range(len(rows))])
        P = np.concatenate([self.P[ids], *rows])
        W_ = np.concatenate([self.W[ids]] + [self.W[ids] if weights is None else weights(r) for r in rows])
        N = soft(P, T)
        N[:n] = self.N[ids]                              # no edge in the light where old meets new
        first = self.add(P, N, np.concatenate([self.UV[ids], *tex]), T, weights=W_)
        return first, ids


def soft(P, T):
    """Soft normals; points in one place share theirs."""
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    _, w = np.unique(np.round(P, 5), axis=0, return_inverse=True)
    N = np.zeros((w.max() + 1, 3))
    np.add.at(N, w.ravel()[T].ravel(), np.repeat(n, 3, 0))
    return unit(N[w.ravel()])


class Part:
    def __init__(self, blob):
        self.d = d = W.decode(blob)
        li = {}
        for i, l in enumerate(d.lists):
            li.setdefault(l.class_name, i)
        self._li = li
        get = lambda name: d.lists[li[name]]
        db, vs, cpu, sg, ib = (get(n) for n in ("PDataBlock", "PVertexStream", "CPUDataBlock", "PMeshSegment", "CPUDataMeshDatablock"))
        remap = np.frombuffer(bytes(get("PSkinBoneRemap").objects), "<u2").reshape(-1, 2)[:, 0]
        text = {f["object"]: f["offset"] for f in d.fixups["array"][li["PString"]]}
        names = next(range(f["target"], f["target"] + f["array_index"]) for f in d.fixups["pointer"][li["PMesh"]]
                     if f["list"] == li["PString"])      # the skeleton's joints, the same for every level
        ioffs = {f["object"]: f["offset"] for f in d.fixups["array"][li["CPUDataMeshDatablock"]]}
        self.levels, k, r = [], 0, 0
        for i in range(sg.count):
            o = sg.objects[49 * i:49 * i + 49]
            l = Level()
            l.seg, l.first = i, k
            icount, ioff, l.nb = *struct.unpack_from("<I", o, 30), ioffs[i], o[8]
            l.bones = [W.string_at(d, li["PString"], text[names[x]]) for x in remap[r:r + l.nb]]
            r += l.nb
            l.T = np.frombuffer(bytes(ib.arrays[ioff:ioff + 2 * icount]), "<u2").reshape(-1, 3).astype(np.int64)
            l.kinds, raw = [], []
            for j in range(k, k + o[17]):
                stride, n = struct.unpack_from("<II", db.objects, 27 * j)
                off = struct.unpack_from("<I", db.objects, 27 * j + 19)[0]
                kind, uvset = vs.objects[7 * j + 5], vs.objects[7 * j + 6]
                l.kinds.append((kind, uvset, stride))
                raw.append(np.frombuffer(bytes(cpu.arrays[off:off + n * stride]), DTYPE[kind]).reshape(n, -1))
            k += o[17]
            l.room, l.tri_room = n, icount // 3
            half = [j for j, q in enumerate(l.kinds) if q[0] == HALF4]
            uv = [j for j in half if l.kinds[j][1] == 1]
            l.at = {"P": next(j for j, q in enumerate(l.kinds) if q[:2] == (POS, 0)), "N": half[0], "UV": uv[0], "TAN": uv[1],
                    "W": next(j for j, q in enumerate(l.kinds) if q[:2] == (FLOAT4, 255)), "B": next(j for j, q in enumerate(l.kinds) if q[0] == BONES)}
            f = {n_: raw[j].astype(np.float64) for n_, j in l.at.items()}
            l.P, l.N, l.UV, l.TAN = _ours(f["P"]), _ours(f["N"][:, :3]), f["UV"][:, :2], np.c_[_ours(f["TAN"][:, :3]), f["TAN"][:, 3]]
            l.W = np.zeros((n, max(l.nb, int(f["B"].max()) + 1)))
            np.add.at(l.W, (np.arange(n)[:, None], raw[l.at["B"]].astype(int)), f["W"])
            l.rest = {j: raw[j].astype(np.float64) for j in range(len(raw)) if j not in l.at.values()}
            off = [np.maximum(-l.rest[j][:, :2], l.rest[j][:, :2] - 1).max(1) for j in l.rest if l.kinds[j][0] == HALF4 and j < l.at["TAN"]]
            l.plain = int(np.min(off, 0).argmax()) if off else 0         # a point far from every number and name
            self.levels.append(l)
        self.levels.sort(key=lambda l: (-l.room, -l.tri_room, l.seg))

    def save(self):
        d, get = self.d, lambda name: self.d.lists[self._li[name]]
        db, cpu, sg, ib = (get(n) for n in ("PDataBlock", "CPUDataBlock", "PMeshSegment", "CPUDataMeshDatablock"))
        verts, index, drawn = bytearray(), bytearray(), bytearray()     # drawn: the index copy at the file's end, each level at a multiple of 4
        fix = {n: {f["object"]: f for f in d.fixups["array"][self._li[n]]} for n in ("CPUDataBlock", "CPUDataMeshDatablock")}
        for l in sorted(self.levels, key=lambda l: l.seg):
            T = l.T[np.linalg.norm(np.cross(l.P[l.T[:, 1]] - l.P[l.T[:, 0]], l.P[l.T[:, 2]] - l.P[l.T[:, 0]]), axis=1) > 1e-12]
            used, t = np.unique(T, return_inverse=True)
            n, m = max(l.room, len(used)), max(l.tri_room, len(T))
            if n > 65535:
                raise ValueError("too many points for one detail level")
            top = np.argsort(-l.W[used], 1, kind="stable")[:, :4]
            w = np.take_along_axis(l.W[used], top, 1)
            w /= w.sum(1, keepdims=True)
            zero = np.zeros((len(used), 1))
            values = {"P": _game(l.P[used]), "N": np.c_[_game(l.N[used]), zero], "UV": np.c_[l.UV[used], zero, zero],
                      "TAN": np.c_[_game(l.TAN[used, :3]), l.TAN[used, 3]], "W": w, "B": np.where(w > 0, top, 0)}
            values = {**{l.at[k]: v for k, v in values.items()}, **{k: v[used] for k, v in l.rest.items()}}
            for j, (kind, _, stride) in enumerate(l.kinds):
                a = values[j]
                raw = np.r_[a, np.repeat(a[:1], n - len(a), 0)].astype(DTYPE[kind]).tobytes()
                k = l.first + j
                struct.pack_into("<I", db.objects, 27 * k + 4, n)
                struct.pack_into("<II", db.objects, 27 * k + 19, len(verts), len(raw))
                struct.pack_into("<I", cpu.objects, 9 * k, len(raw))
                fix["CPUDataBlock"][k].update(offset=len(verts), count=len(raw))
                verts += raw
            raw = np.r_[t.ravel(), np.zeros(3 * (m - len(T)), int)].astype("<u2").tobytes()
            struct.pack_into("<II", sg.objects, 49 * l.seg + 26, n - 1, 3 * m)
            drawn += bytes(-len(drawn) % 4)
            struct.pack_into("<II", sg.objects, 49 * l.seg + 41, len(drawn), len(raw))
            struct.pack_into("<I", ib.objects, 14 * l.seg, len(raw))
            fix["CPUDataMeshDatablock"][l.seg].update(offset=len(index), count=len(raw))
            index += raw
            drawn += raw
        d.gpu = d.gpu[:len(d.gpu) - d.header[GPU_INDEX] - d.header[GPU_VERTEX]] + bytes(drawn + verts)
        d.header[GPU_INDEX], d.header[GPU_VERTEX] = len(drawn), len(verts)
        cpu.arrays[:], ib.arrays[:] = verts, index
        return W.write(d, reuse_tables=True)
