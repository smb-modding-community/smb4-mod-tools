"""A park's cinematic cameras in StadiumNNExtras.agx (archive StadiumNN): read them and move them.
Usage: mod-manager/mod_json_reference.md (camera op).

    cams = read(extras_bytes)                 # {'Camera_Static06': Camera(...), ...}
    new, rep = move(extras_bytes, 'Camera_BullPenAway01', offset=(0, -20, 0))      # same size
    new, rep = move(extras_bytes, 'Camera_Static08', to=(30, 80, 15))             # start of its own clip -> to

What is in the file (Motor Yard, build 17068112; the same 31 names in every park ❓ checked on 05 only):
- 31 PCameraPerspective, each with a PWorldMatrix (rest pose: 12 floats, translation = floats 8-10, game frame:
  metres, x = RF line, y = LF line, z up) and a PNode named 'Camera_<Name>' (m_localMatrix at packed byte 4,
  translation at packed bytes 52-60).
- 32 PAnimationClip 'Stadium_CameraAnims_<Name>' (Pan01-10, Static01-10, GameStart01-05, DugoutHome/Away01,
  BullPenHome/Away01, DugoutCelebrateHome/Away01 + one unnamed library), every clip with a Translation, Rotation and
  Scale PAnimationChannel for EVERY camera node, plus a CameraXFov channel/constant per camera. Keys are 30 per
  second; Translation keys are (x, y, z, 0), Rotation keys quaternions (x, y, z, w), in PArray<float> m_valueKeys;
  the real key count is the channel's last packed u32 (m_keyCount, byte 24); the arrays carry padding keys after it.
- A camera's own clip (Camera_X in clip X) starts at its rest pose (checked on all 31).

move() adds the same offset to the first m_keyCount Translation keys of that camera in every clip, to the rest
PWorldMatrix and to the node's local matrix. Only floats change: the cluster keeps its size and its fixup tables.
Rotations are left alone (the camera keeps looking the same way; aim it with a later edit if it moves far).
fade=f: the offset is full at each clip's first key and smoothly 0 from share f of the clip on (fly-ins: new start,
same landing). The rest pose / node (the clip's first key) get the full offset.
"""
import struct
from dataclasses import dataclass, field

from . import clusterwrite as W
from . import clustergraph as G
from . import clusterinsert as I

NODE_T = 52          # PNode packed: m_localMatrix (Matrix4) at byte 4, its translation row at 4 + 48
KEYCOUNT = 24        # PAnimationChannel packed: m_keyCount (u32), the last field (28-byte objects)


@dataclass
class Camera:
    name: str
    rest: tuple                     # (x, y, z) of the PWorldMatrix
    world: int                      # PWorldMatrix index
    node: int                       # PNode index
    path: list = field(default_factory=list)          # own clip's translation keys [(x, y, z)]
    channels: list = field(default_factory=list)      # [(clip name, channel index, keys, array offset)]


def asset_name(stadium):
    return f"assets/scenes/baseball/{stadium}/export/{stadium}Extras.agx"


def _decode(b):
    d = W.decode(b)
    L = {n: G._cls(d, n) for n in ('PAnimationClip', 'PAnimationChannel', 'PAssetReference', 'PCameraPerspective',
                                    'PWorldMatrix', 'PNode')}
    return d, L


def read(b, d=None):
    if d is None:
        d, L = _decode(b)
    else:
        L = {n: G._cls(d, n) for n in ('PAnimationClip', 'PAnimationChannel', 'PAssetReference',
                                        'PCameraPerspective', 'PWorldMatrix', 'PNode')}
    ids = G._id_strings(d, L['PAssetReference'])
    clip_name = {t: ids[o][2].split('#')[-1].replace('Stadium_CameraAnims_', '') for o, li, t in G._asset_refs(d)
                 if li == L['PAnimationClip']}
    CH, ND = L['PAnimationChannel'], L['PNode']
    names = {f['object']: bytes(d.lists[ND].arrays[f['offset']:f['offset'] + f['count']]).decode()
             for f in d.fixups['array'][ND] if f['count'] > 0}
    s_wm = G._namespace_member_index(d, 'PNode', 'm_worldMatrix')
    node_wm = {f['object']: f['target'] for f in d.fixups['pointer'][ND] if f['source'] == s_wm and f['user'] is None}
    wm = d.lists[L['PWorldMatrix']].objects
    cams = {}
    for f in d.fixups['pointer'][L['PCameraPerspective']]:
        if f['user'] is None and f['list'] == L['PWorldMatrix']:
            w = f['target']
            node = [n for n, x in node_wm.items() if x == w]
            if len(node) != 1 or not names.get(node[0], '').startswith('Camera_'):
                raise ValueError(f'camera world matrix {w}: no single Camera_ node')
            nm = names[node[0]]
            cams[nm] = Camera(nm, struct.unpack_from('<3f', wm, 48 * w + 32), w, node[0])
    chname = {f['object']: W.string_at(d, CH, f['offset']) for f in d.fixups['array'][CH] if f['count'] == 0}
    keys = {f['object']: f['offset'] for f in d.fixups['array'][CH] if f['count'] > 0}
    ktype = {f['object']: I.user_data(d, f['user']).rstrip(b'\0').decode() for f in d.fixups['pointer'][CH]
             if f['user'] is not None and f['source'] == 7}
    zc = I.object_size(d, CH)
    for f in d.fixups['pointer'][L['PAnimationClip']]:
        if f['user'] is not None or f['list'] != CH:
            continue
        ch = f['target']
        if ktype.get(ch) != 'Translation' or chname.get(ch) not in cams:
            continue
        n = struct.unpack_from('<I', d.lists[CH].objects, zc * ch + KEYCOUNT)[0]
        clip = clip_name.get(f['object'], str(f['object']))
        cam = cams[chname[ch]]
        cam.channels.append((clip, ch, n, keys[ch]))
        if 'Camera_' + clip == cam.name:
            a = d.lists[CH].arrays
            cam.path = [struct.unpack_from('<3f', a, keys[ch] + 16 * i) for i in range(n)]
    return cams


def fade_weight(i, n, fade):
    """Share of the offset key i of n keeps: 1 without fade; with fade (0..1] full at key 0 and 0 from that share of
    the clip on, smoothstep in between (no jump in speed at either end)."""
    if not fade or n < 2:
        return 1.0
    t = min(1.0, (i / (n - 1)) / fade)
    return 1.0 - t * t * (3.0 - 2.0 * t)


def move(b, camera, offset=None, to=None, fade=None):
    """Same-size edit: shift camera `camera` by `offset` (x, y, z metres, game frame), or so that its rest pose lands
    on `to`. fade (share of each clip, 0..1]: the offset shrinks to 0 over that share of every clip's keys (smooth),
    so a fly-in starts somewhere else and still lands where it did. Returns (bytes, report)."""
    d, L = _decode(b)
    cams = read(b, d)
    if camera not in cams:
        raise KeyError(f'no camera {camera!r} (have {", ".join(sorted(cams))})')
    c = cams[camera]
    if (offset is None) == (to is None):
        raise ValueError('give exactly one of offset / to')
    off = tuple(float(v) for v in (offset if offset is not None else (to[i] - c.rest[i] for i in range(3))))
    if len(off) != 3:
        raise ValueError('offset / to: three numbers (x, y, z metres)')
    if fade is not None and not 0 < fade <= 1:
        raise ValueError('fade: a share of the clip above 0 up to 1')
    CH = L['PAnimationChannel']
    a = d.lists[CH].arrays
    nkeys = 0
    for clip, ch, n, ao in c.channels:
        for i in range(n):
            p = ao + 16 * i
            x, y, z = struct.unpack_from('<3f', a, p)
            w = fade_weight(i, n, fade)
            struct.pack_into('<3f', a, p, x + w * off[0], y + w * off[1], z + w * off[2])
        nkeys += n
    wm = d.lists[L['PWorldMatrix']].objects
    t = struct.unpack_from('<3f', wm, 48 * c.world + 32)
    struct.pack_into('<3f', wm, 48 * c.world + 32, *(t[i] + off[i] for i in range(3)))
    no = d.lists[L['PNode']].objects
    zn = I.object_size(d, L['PNode'])
    p = zn * c.node + NODE_T
    lt = struct.unpack_from('<3f', no, p)
    if max(abs(lt[i] - t[i]) for i in range(3)) > 1e-3:
        raise ValueError(f'{camera}: node translation {lt} is not the rest pose {t} (layout not as expected)')
    struct.pack_into('<3f', no, p, *(lt[i] + off[i] for i in range(3)))
    new = W.write(d, reuse_tables=True)
    if len(new) != len(b):
        raise AssertionError('camera move changed the cluster size')
    rest = tuple(t[i] + off[i] for i in range(3))
    return new, dict(camera=camera, offset=off, clips=len(c.channels), keys=nkeys, rest=(t, rest), fade=fade)
