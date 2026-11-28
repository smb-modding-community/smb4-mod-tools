"""TeamLogoComponents.agx (logo editor components) and new logo textures for FrontEndShared.

agx = the first cluster of the FrontEndShared archive (`assets/gui/baseball/logoeditor/TeamLogoComponents.agx`).
Instance lists (build 17068112) 🔬:
  0 LogoComponent (452, 10 B packed: u32 m_count of mEntries @0, mEntries ptr @4, mName ptr @5, u32 mType @6)
      array fixup source 5 = mName (NUL string); pointer-array source 4 + pointer fixups source 4 -> list 1 entries
  1 LogoComponentEntry (817, 20 B: mTexture ptr @0, ColorRgba explicit tint @1 (4 floats), team tint IString ptr
      @17, u8 mHasDefaultExplicitTint @18, u8 mHasDefaultTeamTint @19)
      pointer source 3 (member) = mTexture -> a USER fixup; array source 17 = team tint IString ('TeamColor1'/'3',
      counted, no NUL) only when mHasDefaultTeamTint = 1
  2 LogoComponentSet (1): mComponents PArray (u32 count @0, pointer-array + pointer fixups source 4 -> list 0)
  3 PAssetReference (3), 4 PAssetReferenceImport (817: m_id = texture asset path, source 1), 5 PString (2)
User fixups: 0..816 typeId 16 (= PAssetReferenceImport), 2 bytes each = BIG-ENDIAN u16 index of the import object in
list 4 (a permutation of 0..816, one per entry); 817..819 typeId 18 (PClassDescriptor) = class-name strings.
mType: 0 Mascot (142), 1 Prop (64), 2 Shape (233), 3 Creator (13; not in the picker). Component order is NOT
alphabetical (picker categories follow object order ❓); the set lists components in object order.

New textures: a logo texture is its own small cluster (PAssetReference ×2, PString, PTexture2D + GPU pixels) named
by its asset path in 4 strings. `texture_cluster(template, asset, pixels)` clones a template (e.g. CreatorLogos001,
512² BC7_SRGB, 10 mips) under a new asset path with new pixels.
"""
import os
import struct

from . import clusterinsert as I
from . import clusterwrite as W

ARCHIVE = 'FrontEndShared'
AGX = 'assets/gui/baseball/logoeditor/TeamLogoComponents.agx'
L_COMP, L_ENTRY, L_SET, L_IMPORT = 0, 1, 2, 4
TYPES = {'mascot': 0, 'prop': 1, 'shape': 2, 'creator': 3}
USER_IMPORT_TYPE = 16


def components(d):
    """[{index, name, type, entries: [{index, texture, team_tint, explicit, has_explicit, has_team}]}]"""
    names = {f['object']: W.string_at(d, L_COMP, f['offset']) for f in d.fixups['array'][L_COMP] if f['source'] == 5}
    imports = {f['object']: W.string_at(d, L_IMPORT, f['offset']) for f in d.fixups['array'][L_IMPORT]}
    tint = {f['object']: bytes(d.lists[L_ENTRY].arrays[f['offset']:f['offset'] + f['count']]).decode()
            for f in d.fixups['array'][L_ENTRY] if f['source'] == 17}
    tex = {}
    for f in d.fixups['pointer'][L_ENTRY]:
        if f['source'] == 3 and f['user'] is not None:
            tex[f['object']] = imports.get(struct.unpack('>H', I.user_data(d, f['user']))[0])
    ents = {}
    for f in d.fixups['pointer'][L_COMP]:
        if f['source'] == 4:
            ents.setdefault(f['object'], []).append((f['array_index'], f['target']))
    oc, oe = d.lists[L_COMP].objects, d.lists[L_ENTRY].objects
    out = []
    for i in range(d.lists[L_COMP].count):
        es = []
        for _, e in sorted(ents.get(i, [])):
            b = oe[20 * e:20 * e + 20]
            es.append(dict(index=e, texture=tex.get(e), team_tint=tint.get(e),
                           explicit=struct.unpack_from('<4f', b, 1), has_explicit=b[18], has_team=b[19]))
        out.append(dict(index=i, name=names.get(i), type=struct.unpack_from('<I', oc, 10 * i + 6)[0], entries=es))
    return out


def import_index(d, asset):
    for f in d.fixups['array'][L_IMPORT]:
        if W.string_at(d, L_IMPORT, f['offset']) == asset:
            return f['object']
    return None


def add_import(d, asset, template=0):
    """A new PAssetReferenceImport for texture `asset` (copy of import `template`: same target type PTexture2D).
    Returns its index (or the existing one)."""
    i = import_index(d, asset)
    if i is not None:
        return i
    i = I.insert_object(d, L_IMPORT, template)
    f = W.find_array_fixup(d, L_IMPORT, i, 1)
    W.set_string(d, L_IMPORT, i, 1, asset, member_flag=f['member_flag'])
    return i


def add_component(d, name, ctype, layers, template=None):
    """Append a LogoComponent `name` of type ctype ('mascot'/'prop'/'shape'/'creator' or 0-3) with one entry per
    layer. layer = dict(texture=<asset path>, team_tint='TeamColor1'|None). An entry without team tint copies the
    game's untinted-layer form (both mHas* flags 0, no IString), like the L03 outline layers.
    The texture must be an existing import or is added as a new import. Returns the new component index."""
    if any(c['name'] == name for c in components(d)):
        raise ValueError(f'component {name!r} already exists')
    ctype = TYPES.get(ctype, ctype)
    comps = components(d)
    if template is None:                                    # a one-entry component of any kind
        template = next(c['index'] for c in comps if len(c['entries']) == 1)
    tc = comps[template]
    if len(tc['entries']) != 1:
        raise ValueError('template component must have exactly one entry')
    ci = I.insert_object(d, L_COMP, template)
    W.set_string(d, L_COMP, ci, 5, name)
    struct.pack_into('<I', d.lists[L_COMP].objects, 10 * ci + 6, ctype)
    # entries: replace the template's single element by the first new entry, append the rest
    tmpl_tinted = next(e['index'] for c in comps for e in c['entries'] if e['has_team'])
    tmpl_plain = next(e['index'] for c in comps for e in c['entries'] if not e['has_team'] and not e['has_explicit'])
    for k, layer in enumerate(layers):
        ei = I.insert_object(d, L_ENTRY, tmpl_tinted if layer.get('team_tint') else tmpl_plain)
        if layer.get('team_tint'):
            f = W.find_array_fixup(d, L_ENTRY, ei, 17)
            tint = layer['team_tint'].encode()
            if len(tint) != f['count']:
                f['offset'] = I.append_aligned(d, L_ENTRY, tint, I.array_align(d, L_ENTRY, f))
                f['count'] = len(tint)
            else:
                d.lists[L_ENTRY].arrays[f['offset']:f['offset'] + f['count']] = tint
        imp = add_import(d, layer['texture'])
        uid = I.add_user_fixup(d, USER_IMPORT_TYPE, struct.pack('>H', imp))
        I.set_user(d, L_ENTRY, ei, 3, uid)
        if k == 0:
            (p,) = I.pointer_fixups(d, L_COMP, ci, 4)
            p['target'] = ei
        else:
            I.insert_pointer_element(d, L_COMP, ci, 4, L_ENTRY, ei)
    # the set: one more element pointing at the new component
    I.insert_pointer_element(d, L_SET, 0, 4, L_COMP, ci)
    return ci


# --- texture clusters ---------------------------------------------------------------------------------------------
def texture_cluster(template: bytes, asset: str, pixels: bytes = None) -> bytes:
    """Clone a logo texture cluster under a new asset path (all 4 name strings), optionally with new GPU pixels of the
    same size (same format/dimensions/mips as the template)."""
    d = W.decode(template)
    old = None
    for li in range(len(d.lists)):
        for f in list(d.fixups['array'][li]):
            if f['count'] != 0:
                continue
            s = W.string_at(d, li, f['offset'])
            base = s.split('#')[0]
            old = old or base
            if base != old:
                raise ValueError(f'unexpected string {s!r} in texture cluster')
            W.set_string(d, li, f['object'], f['source'], asset + s[len(base):], member_flag=f['member_flag'])
    if pixels is not None:
        if len(pixels) != len(d.gpu):
            raise ValueError(f'{len(pixels)} pixel bytes, texture needs {len(d.gpu)}')
        d.gpu = bytes(pixels)
    return W.write(d)


# --- the 'logo' op (FrontEndShared) -------------------------------------------------------------------------------
TEMPLATE_TEXTURE = 'assets/gui/baseball/logoeditor/CreatorLogos/LogoEditorLayer_CreatorLogos001_L01.png'


def new_texture_asset(name, k):
    slug = ''.join(ch if ch.isalnum() else '_' for ch in name).strip('_')
    return f'assets/gui/baseball/logoeditor/CreatorLogos/LogoEditorLayer_Mod_{slug}_L{k + 1:02d}.png'


def fit_png(src, w, h, pad=0.04):
    """Like tools/logoimport.py: trim the transparent border, fit inside w×h with `pad` margins, centre, then flip
    vertically (logo textures are stored upside down). Returns a PIL RGBA image."""
    from PIL import Image
    img = Image.open(src).convert('RGBA')
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    s = min(w * (1 - 2 * pad) / img.width, h * (1 - 2 * pad) / img.height)
    img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    canvas = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    canvas.alpha_composite(img, ((w - img.width) // 2, (h - img.height) // 2))
    return canvas.transpose(Image.FLIP_TOP_BOTTOM)


def logo_edits(blob, ops, base_dirs):
    """Compose 'logo' ops on an inflated FrontEndShared archive. ops[i] (from mod.json):
       {"op": "logo", "name": "...", "type": "prop", "layers": [{"texture": "<existing asset>"} |
                                                              {"png": "textures/x.png", "asset"?: "..."}, ...]}
       each layer may add "team_tint": "TeamColor1" (default: none = untinted, like the outline layers).
    base_dirs[i] = the package folder of ops[i]. Returns (edits {offset: (old_len, new_bytes)}, append [clusters])
    for mtedit.rebuild."""
    import io
    import mtarchive
    import phyretex
    where = {nm: (o, n) for o, n, nm in mtarchive.clusters(blob)}
    if AGX not in where:
        raise ValueError(f'{AGX} not in the archive')
    ao, an = where[AGX]
    d = W.decode(blob[ao:ao + an])
    to, tn = where[TEMPLATE_TEXTURE]
    template = bytes(blob[to:to + tn])
    t = phyretex.parse(template)
    append, new_assets = [], set()
    for op, base in zip(ops, base_dirs):
        layers = []
        for k, layer in enumerate(op['layers']):
            if 'png' in layer:
                asset = layer.get('asset') or new_texture_asset(op['name'], k)
                if asset in where or asset in new_assets:
                    raise ValueError(f'texture asset {asset} already exists')
                buf = io.BytesIO()
                fit_png(os.path.join(base, layer['png']), t['width'], t['height']).save(buf, 'PNG')
                buf.seek(0)
                px = phyretex.from_image(t, buf)
                append.append(texture_cluster(template, asset, px))
                new_assets.add(asset)
            else:
                asset = layer['texture']
                if asset not in where:
                    raise ValueError(f'texture asset {asset} not in the archive')
            layers.append(dict(texture=asset, team_tint=layer.get('team_tint')))
        add_component(d, op['name'], op.get('type', 'prop'), layers)
    return {ao: (an, W.write(d))}, append


# --- replacing an editor component's art (the 'logo_component' op) -------------------------------------------------
# Adding components crashes the game on hover (limits.md), so a pickable custom logo REPLACES an existing Mascot/
# Prop/Shape: its first layer gets the full-colour logo, its other layers go fully transparent, and (tint "none") the
# first layer's default team tint is switched off so the art shows in its own colours.
PICKER_TYPES = {0: 'mascot', 1: 'prop', 2: 'shape'}


def find_component(comps, name):
    hit = [c for c in comps if c['name'] == name]
    if not hit:
        low = {c['name'].lower(): c for c in comps}
        if name.lower() in low:
            hit = [low[name.lower()]]
    if not hit:
        raise ValueError(f'no logo component named {name!r}')
    c = hit[0]
    if c['type'] not in PICKER_TYPES:
        raise ValueError(f'{c["name"]!r} is a creator logo (not in the editor picker); use the logo_slot op for those')
    if not c['entries'] or any(e['texture'] is None for e in c['entries']):
        raise ValueError(f'{c["name"]!r}: unexpected component layout')
    return c


def picker_components(d):
    """[(type name, component name, layer count)] of every component the logo editor's picker shows."""
    return [(PICKER_TYPES[c['type']], c['name'], len(c['entries'])) for c in components(d) if c['type'] in PICKER_TYPES]


def set_entry_tint(d, entry, tint):
    """tint 'none': no default team tint and no explicit tint (the layer keeps the texture's own colours);
    'team': leave the game's default (team colour 1 for a first layer)."""
    if tint == 'team':
        return
    if tint != 'none':
        raise ValueError(f'tint must be "none" or "team", not {tint!r}')
    o = 20 * entry
    d.lists[L_ENTRY].objects[o + 18] = 0
    d.lists[L_ENTRY].objects[o + 19] = 0


def component_plan(agx_bytes, ops):
    """For 'logo_component' ops: [(op, component dict)] in order, checking every name, that no two ops pick the same
    component and that the textures they repaint belong to that component only."""
    d = W.decode(agx_bytes)
    comps = components(d)
    users = {}
    for c in comps:
        for e in c['entries']:
            users.setdefault(e['texture'], set()).add(c['index'])
    out, seen = [], set()
    for op in ops:
        c = find_component(comps, op['component'])
        if c['index'] in seen:
            raise ValueError(f'{c["name"]!r} is replaced twice')
        seen.add(c['index'])
        for e in c['entries']:
            if len(users[e['texture']]) != 1:
                raise ValueError(f'{c["name"]!r}: texture {e["texture"]} is shared with another component')
        out.append((op, c))
    return d, out
