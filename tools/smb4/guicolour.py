"""Tint colours of GUI layout meshes (S4, 2026-12-17): read and set them, same size, from the player's own file.

A GUI layout (e.g. StadiumShared `GUI_HUD.DAE`) draws flat pictures on meshes. Graph (knowledge-base/formats/gui_layouts.md):
  PNode (name: counted array string, m_parent) --m_worldMatrix--> PWorldMatrix <--m_localToWorldMatrix-- PMeshInstance
  PMeshInstance --m_materialSet--> PMaterialSet --> PMaterial --m_parameterBuffer--> its own PParameterBuffer list
  (ssGUI.fx, 268 bytes; picture = the buffer's user-fixup import). MaterialColor = 3 floats (linear RGB) at object
  +224; +236 = alpha 1.0; +260 = opacity-like.
Paths name meshes by their node names from the layout root, unnamed nodes skipped, e.g.
  'GUI_HUD_MatchSummary1/ArrowUp'. A path matches every mesh whose full path ends with it ('*' = any text, e.g.
  'GUI_HUD_MatchSummary1/*/GUI_ScoreCountDot2/Mesh' = the score bug's 10 count dots).

    rows = meshes(data)                         # [{path, colour: (r,g,b) linear, opacity, picture, buffer}]
    new, n = set_colour(data, path, 0x1E5AA8)   # sRGB 0xRRGGBB; n materials changed
"""
import struct

from . import clusterwrite as W
from . import clusterinsert as I
from . import clustergraph as G
from .cluster import Cluster
from .hexcolour import _dec, _enc

COLOUR, OPACITY, SIZE = 224, 260, 268


def _graph(data):
    c = Cluster(bytes(data))
    d = W.decode(c)
    names = [l.class_name for l in d.lists]
    mname = lambda i: c.string(c.member_records[i][0])

    def ptrs(cn):
        li = names.index(cn)
        out = {}
        for f in d.fixups['pointer'][li]:
            out.setdefault((f['object'], mname(f['source'])), []).append(f)
        return li, out

    nli, NP = ptrs('PNode')
    nn = {f['object']: bytes(d.lists[nli].arrays[f['offset']:f['offset'] + f['count']]).decode('utf-8', 'replace')
          for f in d.fixups['array'][nli]}
    mli, MP = ptrs('PMeshInstance')
    sli, SP = ptrs('PMaterialSet')
    ali, AP = ptrs('PMaterial')
    node_of_wm = {f[0]['target']: o for (o, m), f in NP.items() if m == 'm_worldMatrix'}
    parent = {o: f[0]['target'] for (o, m), f in NP.items() if m == 'm_parent'}
    sets = {o: [f['target'] for f in sorted(fs, key=lambda f: f['array_index']) if f['list'] == ali]
            for (o, m), fs in SP.items()}
    buf = {o: f[0]['list'] for (o, m), f in AP.items() if m == 'm_parameterBuffer'}
    ai = G._cls(d, 'PAssetReferenceImport')
    ids = G._id_strings(d, ai)

    def path(n):
        p = []
        while n is not None and n not in p:
            p.append(n)
            n = parent.get(n)
        return '/'.join(nn[x] for x in reversed(p) if x in nn)

    def picture(bl):
        for f in d.fixups['pointer'][bl]:
            if f['user'] is not None:
                ud = I.user_data(d, f['user'])
                if len(ud) == 2:
                    s = ids.get(struct.unpack('>H', ud)[0], ('', '', None))[2] or ''
                    if s.lower().endswith(('.png', '.dds')):
                        return s
        return None

    rows = []
    for o in range(d.lists[mli].count):
        wm, ms = MP.get((o, 'm_localToWorldMatrix')), MP.get((o, 'm_materialSet'))
        if not wm or not ms:
            continue
        node = node_of_wm.get(wm[0]['target'])
        p = path(node)
        for m in sets.get(ms[0]['target'], []):
            bl = buf.get(m)
            if bl is None or len(d.lists[bl].objects) != SIZE:
                continue
            ob = c.lists[bl].objects                 # file offset of the buffer object
            r, g, b = struct.unpack_from('<3f', data, ob + COLOUR)
            rows.append({'path': p, 'colour': (r, g, b), 'opacity': struct.unpack_from('<f', data, ob + OPACITY)[0],
                         'picture': picture(bl), 'buffer': bl, 'at': ob + COLOUR, 'instance': o, 'node': node})
    return rows


def meshes(data):
    """Every mesh material of the layout: [{path, colour (linear RGB floats), opacity, picture, buffer, at}]."""
    return _graph(data)


def srgb_hex(colour):
    """Linear (r, g, b) floats -> '#RRGGBB' as shown."""
    return '#' + ''.join(f'{max(0, min(255, round(_enc(max(0.0, min(1.0, v))) * 255))):02X}' for v in colour)


def linear_of(rgb):
    """0xRRGGBB (sRGB) -> linear (r, g, b) floats."""
    return tuple(_dec((rgb >> s & 255) / 255) for s in (16, 8, 0))


def matches(row, path):
    """`path` matches the end of the mesh's path; '*' stands for any text (fnmatch, case-sensitive)."""
    from fnmatch import fnmatchcase
    return fnmatchcase(row['path'], path) or fnmatchcase(row['path'], '*/' + path)


def set_colour(data, path, rgb):
    """Set MaterialColor of every material on the meshes matching `path` to sRGB 0xRRGGBB. Same size.
    Returns (new bytes, materials changed); KeyError when nothing matches."""
    out = bytearray(data)
    hit = {r['at'] for r in _graph(data) if matches(r, path)}
    if not hit:
        raise KeyError(f'no mesh matches {path!r}')
    for at in hit:
        struct.pack_into('<3f', out, at, *linear_of(rgb))
    return bytes(out), len(hit)
