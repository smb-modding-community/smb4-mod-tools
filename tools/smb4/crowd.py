"""Park crowd: the Seat list in `StadiumNNExtras.agx` (every park 00-23, in the park's own archive).

Decoded 2026-12-03 (Motor Yard, knowledge-base/formats/stadium_crowd.md):
- `BaseballCrowdStadium` (1 object): mSeats = PArray<Seat>, mLightCullVolumes = PArray<LightCullVolume>.
- `Seat`, 100 bytes: mPosition Vector3 (16 B, game frame: metres, z up, home plate = origin, 0 deg = RF line),
  mFacingDirection Vector3 (16 B, flat unit vector pointing AWAY from the field: the seat's back), mLocalWorld
  Matrix4 (64 B, all zero in the file), mLightCullVolumeIndex u32. Position = the row's tread height, ~0.43 m behind
  the tread front edge (the seat pan is 0.24-0.74 m further back); seats 0.673 m apart along a row.
- `LightCullVolume`, 32 bytes: mBoundsMin, mBoundsMax (Vector3, 16 B each). Motor Yard: 417 cubes of 8 m on one
  grid (origin -59.84, -60.3, -0.5); every seat lies inside its own volume (1-74 seats each). Rebuilt here on the
  grid origin (1 m steps) that needs the fewest cubes (Motor Yard's own seats: 371).

Edits keep every count (the cluster stays the same size, no writer needed): removed seats are PARKED (500 m under
the park, own volume), added seats take parked slots, and the volumes are rebuilt for the seats in use.
"""
import struct

import numpy as np

from .cluster import Cluster

SEAT_SIZE, VOLUME_SIZE = 100, 32
PARK_Z = -500.0          # parked seats stand here (under the park, out of every camera)
CELL = 8.0               # light-cull cube size (Motor Yard: every volume 8 x 8 x 8 m)


def asset_name(stadium):
    return f"assets/scenes/baseball/{stadium}/export/{stadium}Extras.agx"


class Crowd:
    def __init__(self, data):
        self.b = bytes(data)
        c = Cluster(self.b)
        self.ls, self.lv = c.list_of("Seat"), c.list_of("LightCullVolume")
        if self.ls.object_bytes != SEAT_SIZE * self.ls.count or self.lv.object_bytes != VOLUME_SIZE * self.lv.count:
            raise ValueError("Seat / LightCullVolume records are not 100 / 32 bytes: unknown crowd layout")
        n = self.ls.count
        raw = np.frombuffer(self.b, "<f4", n * 25, self.ls.objects).reshape(n, 25)
        self.pos = raw[:, 0:3].astype(np.float64)
        self.back = raw[:, 4:7].astype(np.float64)
        self.vol = np.frombuffer(self.b, "<u4", n * 25, self.ls.objects).reshape(n, 25)[:, 24].astype(np.int64)
        v = np.frombuffer(self.b, "<f4", self.lv.count * 8, self.lv.objects).reshape(-1, 8)
        self.vmin, self.vmax = v[:, 0:3].astype(np.float64), v[:, 4:7].astype(np.float64)

    @property
    def parked(self):
        return self.pos[:, 2] < PARK_Z / 2

    def bytes(self):
        """The cluster with the current seats; volumes rebuilt (8 m cells of the seats in use + one parking cube)."""
        use = ~self.parked
        P = self.pos[use]
        nv = self.lv.count
        vmin, vmax = np.zeros((nv, 3)), np.zeros((nv, 3))
        vol = np.zeros(len(self.pos), np.int64)
        if len(P):
            best = None
            for sh in np.ndindex(8, 8, 8):          # grid origin (1 m steps) needing the fewest cubes
                o = P.min(0) - 0.5 - np.array(sh, np.float64) * (CELL / 8)
                k = len(np.unique(np.floor((P - o) / CELL).astype(np.int64), axis=0))
                if best is None or k < best[0]:
                    best = (k, o)
            org = best[1]
            cell = np.floor((P - org) / CELL).astype(np.int64)
            keys, inv = np.unique(cell, axis=0, return_inverse=True)
            inv = inv.reshape(-1)
            if len(keys) + 1 > nv:
                raise ValueError(f"the seats need {len(keys)} light-cull cubes of {CELL:g} m (+1 parking); this park "
                                 f"has {nv}: spread fewer seats or keep them closer together")
            vmin[:len(keys)] = org + keys * CELL
            vmax[:len(keys)] = vmin[:len(keys)] + CELL
            vol[use] = inv
            first_free = len(keys)
        else:
            first_free = 0
        pk = np.array([-CELL / 2, -CELL / 2, PARK_Z - CELL / 2])
        vmin[first_free:], vmax[first_free:] = pk, pk + CELL       # parking cube (unused volumes share it)
        vol[~use] = first_free
        buf = bytearray(self.b)
        for i in range(len(self.pos)):
            o = self.ls.objects + SEAT_SIZE * i
            struct.pack_into("<3f", buf, o, *self.pos[i])
            struct.pack_into("<3f", buf, o + 16, *self.back[i])
            struct.pack_into("<I", buf, o + 96, int(vol[i]))
        for k in range(nv):
            o = self.lv.objects + VOLUME_SIZE * k
            struct.pack_into("<3f", buf, o, *vmin[k])
            struct.pack_into("<3f", buf, o + 16, *vmax[k])
        return bytes(buf)


def in_region(P, region):
    """region {"angles": [a0, a1] (game degrees), "r": [m, m], "z": [m, m]} (any of them) or "all"."""
    if region == "all":
        return np.ones(len(P), bool)
    a = np.degrees(np.arctan2(P[:, 1], P[:, 0]))
    r = np.hypot(P[:, 0], P[:, 1])
    ok = np.ones(len(P), bool)
    for v, key in ((a, "angles"), (r, "r"), (P[:, 2], "z")):
        if key in region:
            ok &= (v >= region[key][0]) & (v <= region[key][1])
    return ok


def edit(data, remove=None, add=None):
    """remove: region (or "all") whose seats get parked; add: (n, 5) array x, y, z, back_x, back_y (game frame)
    placed into parked slots. -> (bytes, report)."""
    C = Crowd(data)
    n0 = int((~C.parked).sum())
    removed = 0
    if remove is not None:
        m = in_region(C.pos, remove) & ~C.parked
        removed = int(m.sum())
        C.pos[m] = (0.0, 0.0, PARK_Z)
    added = 0
    if add is not None and len(add):
        A = np.asarray(add, np.float64)
        if A.ndim != 2 or A.shape[1] != 5:
            raise ValueError("seats must be rows of x, y, z, back_x, back_y")
        bl = np.hypot(A[:, 3], A[:, 4])
        if np.any(bl < 1e-6):
            raise ValueError("a seat has no back direction")
        free = np.nonzero(C.parked)[0]
        if len(A) > len(free):
            raise ValueError(f"{len(A)} seats to add, {len(free)} free slots in this park ({len(C.pos)} seats in all): "
                             f"remove more of the park's seats first (\"remove\")")
        s = free[:len(A)]
        C.pos[s] = A[:, :3]
        C.back[s] = np.stack([A[:, 3] / bl, A[:, 4] / bl, np.zeros(len(A))], 1)
        added = len(A)
    out = C.bytes()
    if len(out) != len(data):
        raise AssertionError("crowd edit changed the cluster size")
    return out, dict(seats=len(C.pos), before=n0, removed=removed, added=added, after=int((~C.parked).sum()),
                     volumes_used=int(len(np.unique(Crowd(out).vol[~C.parked]))) if added or n0 - removed else 0)


def read_seats(path):
    """A seats file: JSON {"seats": [[x, y, z, back_x, back_y, ...], ...]} (park_blockout's <blend>_seats.json) or
    CSV/text rows x,y,z,back_x,back_y. -> (n, 5) array."""
    import json
    if path.lower().endswith(".json"):
        rows = json.load(open(path, encoding="utf-8"))["seats"]
        return np.array([r[:5] for r in rows], np.float64).reshape(-1, 5)
    rows = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and not line[0].isalpha():
            rows.append([float(x) for x in line.replace(";", ",").split(",")[:5]])
    return np.array(rows, np.float64).reshape(-1, 5)
