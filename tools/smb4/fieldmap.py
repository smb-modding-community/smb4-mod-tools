"""Grass or dirt under a place on a park's field, read from the player's own install (knowledge-base/runtime/addon.md, "Grass or dirt").

    f = load(5, assets)       # about 5 s: reads the park's archives
    f.at(68, 68)              # 'grass', 'dirt' or None (off the map); metres from home plate, first base along x, third along y
    f.surface(68, 68)         # 'grass', 'turf' (artificial, by the list below) or 'dirt', also off the map: what marks a uniform
"""
from . import park3d as K

import numpy as np

TURF = {6}                       # Bingata Bowl. No field of the game says it: the list is the user's
SIZE = 1024                      # map width that is read: 15 cm per dot


class Field:
    def __init__(self, to_map, grass, turf=False):
        self.to_map, self.grass = to_map, grass          # (2,3) place -> map, 0..1; True where grass grows, row = v
        self.turf = turf

    def at(self, x, y):
        u, v = self.to_map @ (x, y, 1.0)
        h, w = self.grass.shape
        if not (0 <= u < 1 and 0 <= v < 1):
            return None
        return "grass" if self.grass[int(v * h), int(u * w)] else "dirt"

    def surface(self, x, y):
        return ("turf" if self.turf else "grass") if self.at(x, y) == "grass" else "dirt"


def load(n, assets):
    arch, found = K._archive(n, assets), {}
    for _mesh, m, _fx, p, uv, *_ in K.segments(n, assets, only={"FieldGrass", "FieldDirt"}, read=K.materials, archive=arch):
        blob = arch.get(m["tex"]) if m and m["field"] else None
        if blob is not None:                             # Shaka Sports Turf's dirt map isn't in its archives
            fit = np.linalg.lstsq(np.c_[p[:, 0], -p[:, 2], np.ones(len(p))], uv, rcond=None)[0].T
            found[m["field"]] = fit, np.asarray(K._picture(blob, SIZE))[..., 3] >= 128
    fit, grass = found["Grass"]
    if grass.all() and "Dirt" in found:                  # Testosto Park: only the dirt map knows
        fit, dirt = found["Dirt"]
        grass = ~dirt
    return Field(fit, grass, n in TURF)
