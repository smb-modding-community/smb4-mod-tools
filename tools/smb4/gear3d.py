"""Shapes of the equipment pieces for the Texture Tool's 3D tab (UI-free).

Read from the player's own install at run time; nothing of the game ships. Y-up metres (game x, z, -y), the player
looks at +z. UVs point into the upright picture the tool shows (the game stores gear pictures upside down).

    places(item)  # -> [(pos float32 (N,3), uv float32 (N,2), tri uint32 (M,3))], the character's right piece first
    body(item)    # -> (pos, tri) of a plain player round it, or None (bat, ball)
"""
import os
import re
import zlib

from . import gear, gearuv, parkexport, texturetool as T  # parkexport adds the user site-packages (numpy)

import numpy as np  # noqa: E402

HEADS = "characters/baseball/Heads/export/"
PROPS = "assets/characters/baseball/Props/export/"
_BODY = {"Male": "Player_Male_Average", "Female": "Player_Female_Athletic"}
_cache = {}                                     # (assets, name) -> (pos, uv, tri)


def _archived(archive, asset, assets):
    blob = parkexport.mtarchive.inflate_archive(archive, assets)
    for o, n, nm in parkexport.mtarchive.clusters(blob):
        if nm == asset:
            return blob[o:o + n]
    raise FileNotFoundError(asset)


def _part(rel, assets):
    """A body part's cluster: loose file, or in the shared character archive."""
    f = os.path.join(assets, rel + ".mt.stream")
    if os.path.isfile(f):
        with open(f, "rb") as h:
            return zlib.decompressobj(-15).decompress(h.read())
    return _archived("StaticAssetsCharacterShared", "assets/" + rel, assets)


def _mesh(name, assets=None):
    """(pos, uv, tri) of a body part, a head ('Head_Male_01') or a prop ('Props_Bat'), kept in memory."""
    assets = assets or T.smb4paths.ASSETS
    if (assets, name) not in _cache:
        if name.startswith("Props_"):
            P, UV, tri = gearuv.static_mesh(_archived("StaticAssetsStadiumShared", PROPS + name + ".DAE", assets))
        else:
            P, UV, tri = gearuv.body_mesh(_part((HEADS if name.startswith("Head_") else gearuv.BODY) + name + ".DAE",
                                                assets))
        p, uv = np.asarray(P, np.float32), np.asarray(UV, np.float32)
        uv = np.c_[uv[:, 0], 1 - uv[:, 1]].astype(np.float32)
        _cache[assets, name] = (np.c_[p[:, 0], p[:, 2], -p[:, 1]].astype(np.float32), uv, np.asarray(tri, np.uint32))
    return _cache[assets, name]


def _parts(key, which=0):
    """Mesh names that wear the piece (right side first), and the sex of the body round it."""
    sex = "Female" if which else "Male"
    b = _BODY[sex]
    if key == "chest_protector":
        return [b + "_CatchersGear_ChestProtector_Right"], sex
    if key == "shin_guards":
        return [b + "_CatchersGear_ShinGuard"], sex
    if key in ("elbow_guard", "ankle_guard"):
        part = "ElbowGuard" if key == "elbow_guard" else "AnkleGuard"
        return [f"{b}_{part}_{side}" for side in ("Right", "Left")], sex
    if key.startswith("batting_glove"):
        return [f"{b}_Arm_{side}" for side in ("Right", "Left")], sex
    m = re.fullmatch(r"cleats_(high|low|mid)cut_(\d\d)", key)
    if m:
        return [f"Player_{sex}_Cleats_{m[1].capitalize()}Cut_{m[2]}"], sex
    return ["Props_Ball" if key == "ball" else "Props_Bat"], None


def _covered(uv, tri, mask):
    """Triangles whose middle lies on the mask (upright L picture)."""
    a = np.asarray(mask)
    c = uv[tri].mean(1) % 1.0
    return tri[a[(c[:, 1] * a.shape[0]).astype(int) % a.shape[0], (c[:, 0] * a.shape[1]).astype(int) % a.shape[1]] > 25]


def _compact(pos, uv, tri):
    used, t = np.unique(tri, return_inverse=True)
    return pos[used], uv[used], t.reshape(-1, 3).astype(np.uint32)


def places(item, which=0, assets=None):
    out = []
    names, _ = _parts(item["key"], which)
    main = gear.game_zones(item, which, assets)[0] if item["key"].startswith("batting_glove") else None
    for n in names:
        pos, uv, tri = _mesh(n, assets)
        if main is not None:                    # the glove is painted on the arm: show the hand only
            pos, uv, tri = _compact(pos, uv, _covered(uv, tri, main))
        out.append((pos, uv, tri))
    return out


def body(item, which=0, assets=None):
    _, sex = _parts(item["key"], which)
    if sex is None:
        return None
    b = _BODY[sex]
    names = [b + s for s in ("_Jersey_Classic", "_Arm_Right", "_Arm_Left", "_Pants_BootCut")]
    if not item["key"].startswith("cleats"):
        names.append(f"Player_{sex}_Cleats_MidCut_01")
    return joined(names + [f"Head_{sex}_01"], assets)


def joined(names, assets=None):
    """(pos, tri) of several meshes as one."""
    pos, tri, base = [], [], 0
    for n in names:
        p, _uv, t = _mesh(n, assets)
        pos.append(p)
        tri.append(t + base)
        base += len(p)
    return np.concatenate(pos), np.concatenate(tri).astype(np.uint32)
