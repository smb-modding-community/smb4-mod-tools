# Phyre cluster format (SMB4 D3D12)
Library: `tools/smb4/cluster.py` (`Cluster(bytes)`: `.classes`, `.members(name)`, `.lists`, `.list_of(name)`, `.summary()`);
writer: `tools/smb4/clusterwrite.py` (see "Writer").

## Header (0x58 bytes) 🔬
| Off | Field |
|---|---|
| 0x00 | `RYHP` magic · 0x04 header size 0x58 · 0x08 namespace size · 0x0C platform `21XD` |
| 0x10 | instance-list count N |
| 0x14-0x34 | fixup tables: array fixup size/count, pointer fixup size/count, pointer-array fixup size/count, pointers-in-arrays, user fixup count/size |
| 0x38 | total data size (= sum of list sizes; checked by the parser) |
| 0x44 | physics engine id (`TLLB` = Bullet) |
| 0x48 / 0x4C / 0x54 | index-buffer / vertex-buffer / texture sizes; GPU data sits at the end of the file: `… | IB | VB | textures` |

## Namespace (at 0x58) 🔬
u32 0x01020304, u32 size, then @0x60 `typeCount, classCount, memberCount, stringTableSize`.
@0x78: types (u32 name offsets) → classes (9 u32: `super (1-based class index), size|align flags, nameOff,
memberCount, …`) → members (6 u32: `nameOff, typeId, …`) → string table. Class i's members follow class i-1's.
Type ids resolve against `types + classes` (1-based).

## Instance lists 🔬
After the namespace: N × 10 u32 `classID, count, size, objectsSize, arraysSize, ?, arrayFixups, pointerFixups, ?, ?`.
Then the data: per list, **packed** objects (unaligned, pointer fields stripped), then that list's arrays.
- 🔬 classID = 1-based index into the class table. This holds for stadium visuals, character parts, Characters.mac
  and localization (the field layouts decode sensibly).
- ❓ **Open:** in `StadiumNN_Physics.DAE` the same mapping gives wrong-looking names (the 20-byte mesh list maps to
  `PShape`, 142 strings map to `PAssetReference`). `phyrephys.py` doesn't use names, so it's unaffected. Next step:
  compare the class-record layout of that file with a model cluster.

## Fixup tables ✅ decoded offline (2026-11-25) — `tools/smb4/fixups.py`
Algorithm from eArmada8/ed8pkg2gltf (MIT; Trails of Cold Steel PhyreEngine tooling), re-implemented. Verified: every table of
all 54 lab clusters is consumed to the exact byte; Characters.mac pointers and strings resolve sensibly (test
`characters_mac_fixups_and_rules`).

**Header 0x14-0x40:** arrayFixupSize, arrayFixupCount, pointerFixupSize, pointerFixupCount, pointerArrayFixupSize,
pointerArrayFixupCount, pointersInArraysCount, userFixupCount, userFixupDataSize, totalDataSize, headerClassInstanceCount
(0x3C), headerClassChildCount (0x40).
**Instance-list header (SMB4 order):** classID, count, size, objectsSize, arraysSize, **pointersInArrays, arrayFixups,
pointerFixups, pointerArrayFixups**, ?.

**Tail layout:** data | user-fixup data | user fixups (12 B: typeId, size, offset) | header class ids (u32 each) |
header class children (16 B: typeId, offset, flags, count) | **pointer-array fixups | pointer fixups | array fixups** |
GPU buffers.

**Encoding** (per instance list, until its count is reached): one byte `packType | mask` (low 3 bits = pack type,
rest = field-omission mask; the decoder ORs in 1, and 2 if the list has one object), then a VLQ `source` (member/offset,
low bit = raw-offset flag), then (pointer tables, if mask&32) the destination list. Fields per fixup, VLQ, each skipped
when its mask bit is set: pointer = userFixupId+1 (16; 0 = not user), target object, destination list (32),
destination offset (64), array index (8); array = count (8), offset.
Pack types: 0 every object · 2 inclusive id list · 3 exclusive id list (ids are bytes if the list has <256 objects,
else VLQ; targets follow the id list) · 4 bitmask · 5 explicit records · 6 strided (start, stride, n) · 1 groups that share
a target (sub-type byte 2/3/4/6 each).
**Arrays:** count = elements, offset = bytes into the source list's array area. Strings: Characters.mac's counted arrays are back to back with no NULs; PString members (array fixup with count 0, e.g. localization and agx) are NUL-terminated and identical strings are shared (see Writer).
**Pointers to a PSharray** (ConditionExpression): target = first element, array_index = element count.

**Encoder** 🔬 (2026-11-25): `fixups.encode()` / `decode_bytes()` write every list as pack-type-5 runs (one run per
consecutive group with the same source/flag/destination list). Round trip decode→encode→decode is identical for
all 2,506,502 fixups in the 54 lab clusters (test `fixup_encoder_roundtrip`). Not byte-identical: Characters.mac
pointer table 8.30 MB vs the game's 5.30 MB (array 644 KB vs 387 KB, pointer-array 23 KB vs 611 B).
✅ The game accepts our pack-type-5 tables (B1, 2026-11-26).

## Writer 🔬 (2026-11-26) — `tools/smb4/clusterwrite.py`
`d = decode(bytes)` → editable parts (22 header words, namespace bytes, per list: 10-word header + packed objects +
array bytes, user-fixup data, user fixups, header class ids/children, the three fixup tables as records, GPU bytes);
`write(d)` → bytes. Copied as-is: namespace, user fixups, class ids/children, GPU data, non-size header words.
Recomputed: 0x08 namespace size, 0x10 list count, table sizes/counts 0x14-0x28, 0x2C pointers-in-arrays, 0x30/0x34
user fixups, 0x38 data size, 0x3C/0x40; per list: size, objectsSize, arraysSize, the three fixup counts and
pointersInArrays. Tables are re-encoded with `fixups.encode` (pack type 5); `write(d, reuse_tables=True)` keeps the
game's table bytes when a table is unchanged.
- 🔬 decode(write(decode(x))) == decode(x) for all 58 lab cluster files (57 distinct; every field incl. all fixups,
  `compare()`), test `cluster_writer_roundtrip_lab`. Byte-identical: 0/58 with re-encoded tables (ours are larger,
  e.g. localization 1,208,969 vs 1,165,023 B), 58/58 with `reuse_tables=True`.
- 🔬 Per list, **pointersInArrays = sum of the element counts of its pointer-array fixups** (recomputed value equals
  the game's on all 58 files); header 0x2C = sum over lists.
- 🔬 Pointer fixups address objects by (list, object index, array_index), never by array-area byte offset, so
  array-area edits don't touch them. Array and pointer-array fixups carry byte offsets into their list's array area.
- 🔬 Strings in localization and TeamLogoComponents (PString: array fixup with count 0) are **NUL-terminated**, and
  identical strings are stored once and shared (676 shared offsets in localization.en-US). (Characters.mac name
  arrays carry an element count instead.)
- 🔬 **Header classes** (decoded 2026-12-04, all 64 lab clusters, test `cluster_header_classes_rule`): the class-id
  table holds one u32 per instance list of a dynamic-layout class (`PParameterBuffer`, `PStateObjects`,
  `PAnimationClipBinding`; each such object is its own list), in list order; the u32 = how many 16-byte children
  (typeId, byte offset in the object, flags, array count) describe that object's fields. They name no objects or
  lists: adding objects to other lists leaves them alone; a new dynamic list needs its own entry + children run
  (`smb4/clustergraph.py` `insert_list`). Lists with NUL strings in their array area pad the objects area to an even
  length (PAssetReference, PString, PEmissiveMaterialOverride).

**Size-changing edits** 🔬: `splice_array(d, li, off, old_len, new)` replaces a byte range of a list's array area and
shifts every array/pointer-array fixup of that list pointing at or after its end; `set_string(d, li, obj, source,
text)` uses it (or appends the new string at the end of the area when other fixups share the old bytes);
`append_bytes_array` adds data for a new fixup. Proof (tests `cluster_writer_longer_string`,
`cluster_writer_agx_rename`): Motor Yard's name in localization.en-US → 'MOTOR YARD XL WRITER TEST' (+15 B, in
place): the new value reads back, all other 7,363 values and all keys unchanged, objects unchanged, only list 1's
size/arraysSize and header 0x38 grow by 15, array offsets after the edit shift by 15, pointer tables identical.
Same on TeamLogoComponents.agx ('Alien' → a 30-char name). Localization helpers: `tools/smb4/localization.py`.
🔬 **List alignment** (2026-11-26): each instance list starts (offset from the data start) at a multiple of its class alignment `1 << (classRecord[1] >> 28)` (4/8/16/32 seen); the padding is zeros at the end of the previous list's array area (counted in its arraysSize). Holds for all 11,308 lists in the 58 lab clusters. `write()` calls `realign()` (adds padding only), so size-changing edits keep it. The first long-name build broke this; fixed before the in-game test.

✅ **Loaded in game** (B1, 2026-11-26): an unchanged re-pack with our pack-type-5 tables, and Motor Yard renamed +15 chars - all UI text intact. ✅ **PString starts must be even**: the first try shifted later strings to odd offsets and the game drew them blank; `set_string` keeps shifts even (`STRING_ALIGN = 2`).
**New objects** 🔬 (2026-11-26): `tools/smb4/clusterinsert.py` (`insert_object`, `insert_pointer_element`,
`insert_value_element`, `add_user_fixup`, `check_unchanged`). Copies a template object with its fixups, array data
and user fixups, renumbers later objects and every pointer to them. Fixed-size lists only; clusters with header
class children are refused; new localization keys go through `localization.add_key` (FNV-1a hash, sorted insert). Strings and counted arrays
keep their alignment (`array_align`). Logo use: [logo_components.md](logo_components.md).
**Object graphs** 🔬 (2026-12-04): `tools/smb4/clustergraph.py` `clone` (copies with pointers between the copies
remapped), `insert_list` (a whole new list, e.g. a material's PParameterBuffer) and the park helpers `add_mesh`,
`add_level_instance`, `add_physics_shape`.

## Known packed layouts 🔬
- PDataBlock (27 B): stride @0, count @4, offset in VB/CPU block @19, size @23. PVertexStream (7 B): byte 5 = type
  (2 float3, 7 float2, 3 float4, 5 ubyte4, 19 ubyte4 bone ids), byte 6 = stream set.
- PMeshSegment (49 B): byte 8 skin bones, byte 17 vertex-block count (+1 in stadium files), index block maxIdx @26,
  count @30, offset @41, size @45 (u16).
- PMatrix4x3 (stadium instances): float order `f3=r00 f1=r11 f6=r22 f5=r12 f2=r21 f0=r01 f7=r10 f4=r02 f11=r20` (🔬 2026-12-14: 99.4% of 18,396 level placements orthogonal; see stadium_visual.md),
  translation f8-f10. PMeshInstanceBounds are local bounds.
- PPhysicsMeshBullet (20 B): u32 indexCount, u32 indexBytes, u8 fmt, u32 vertexCount, u32 vertexBytes, u8×3.
