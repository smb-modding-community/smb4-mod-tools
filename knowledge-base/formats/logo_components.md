# Logo components (`TeamLogoComponents.agx`, FrontEndShared) 🔬

Decoded 2026-11-26 (B3 offline). Code: `tools/smb4/logoagx.py`; smb4mm op `logo` (see [mod_json_reference.md](../../mod-manager/mod_json_reference.md)).

## Instance lists
| # | Class | Count | Packed | Fields |
|---|---|---|---|---|
| 0 | LogoComponent | 452 | 10 B | u32 entry count @0, entries ptr @4, name ptr @5, u32 mType @6 |
| 1 | LogoComponentEntry | 817 | 20 B | texture ptr @0, explicit tint 4 floats @1, team-tint ptr @17, u8 has-explicit-tint @18, u8 has-team-tint @19 |
| 2 | LogoComponentSet | 1 | | `mComponents`: `Phyre::PArray<Metalhead::Gui::LogoComponent,8>` of pointers, count u32 @0 |
| 4 | PAssetReferenceImport | 817 | | `m_id` = texture asset path |

- Raw source offsets equal packed offsets; each pointer is 1 byte in the packed object.
- **mType:** 0 Mascot (142), 1 Prop (64), 2 Shape (233), 3 Creator (13). Not alphabetical; the set lists components
  in object order.
- **Texture link:** the entry's texture pointer is a user fixup of typeId 16 (= PAssetReferenceImport) with 2 data
  bytes = **big-endian u16 import index** (one per entry, a permutation of 0..816). User fixups 817..819 (typeId 18)
  are class-name strings.
- **Team tint:** counted IString without NUL (`TeamColor1` ×452, `TeamColor3` ×159), only when has-team-tint = 1.
  206 entries have both tint flags 0 (outline layers).
- Pointer arrays take no bytes in the array area (every pointer-array fixup offset is 0, all lab clusters).
- **Textures:** each logo texture is its own small cluster in FrontEndShared (PAssetReference ×2, PString,
  PTexture2D, then GPU pixels); the asset path appears in 4 strings. CreatorLogos001 = 512² BC7_SRGB, 10 mips, stored
  vertically flipped. Nothing outside FrontEndShared names logo assets (imports resolve within the archive ❓).
- Saves reference a component by `t_team_logos.logoComponentName`.

## Localization keys (`localization.<lang>.mt`) 🔬
- LocalizationDatabase (1 object, 5 B): u32 m_count @0 + by-value PArray pointer @4 (pointer fixup → first
  LocalizedKeyValue, array_index = count). The only entry count. en-US and ja-JP: 7,364 entries, identical key sets.
- LocalizedKeyValue (6 B): u32 hashedKey = FNV-1a 32 (basis 0x811c9dc5, prime 0x01000193) of the key's UTF-8 bytes
  (7,364/7,364 in both files), then 2 pointer-slot bytes (always 0); key = array fixup source 4, value = source 5
  (member_flag 1). The list is strictly ascending by hash (no collisions). `strings.mt` in the same folder is empty
  (0 B). Code: `localization.add_key` (test `localization_add_key`).

## In game (B3, 2026-11-26)
- ✅ Appended components appear at the end of their picker category with their art; a texture cluster appended to
  FrontEndShared is registered and drawn. All existing logos stay intact.
- ✅ **Hovering an appended component crashes the game** (0xc000001d at a fixed offset). Cause: the exe file holds a
  built-in list of component text keys with exactly the vanilla counts (see `../limits.md`); labels are taken from it
  by position (vanilla 'Baloon' → 'Balloon', 'Radio ' → 'Bubbles 2'). Not a missing-text problem: those two have no
  key under their own name and hover fine.
- So: **replace** components, don't add. smb4mm's `logo` op is refused unless `"research_only": true`.
- ✅ (2026-11-28) **Replacing works:** a Prop whose L01 texture holds full-colour art and whose L01 entry has both
  tint flags 0 (`mHasDefaultTeamTint` off; the TeamColor IString left in place) shows the art untinted in the
  picker thumbnail and as a new layer; other layers made transparent hide the old art. With the team tint kept,
  the layer is multiplied by team colour 1. The picker thumbnails are drawn from the layer textures (no separate
  icon art). smb4mm op `logo_component`.
- ✅ (2026-11-28) **Names:** the picker's hover label and the layer list name come from the text key
  `LogoEditor/LogoComponent/<Mascot|Prop|Shape>/<component name>` in `localization.<lang>.mt` (exceptions: 'Baloon'
  uses key 'Balloon'; 'Radio ' has no key). Changing that text renamed a Prop, a Mascot and a Shape in game, on
  exactly the replaced cells. `logo_component` `label` does it.
- **Colours (save, 2026-11-28):** each image layer row in `t_team_logos` (logoElementType 0 = image, 1 = text,
  2 = outline) has `t_team_logo_attributes` colorKey **74** (colour of the piece's 1st tinted layer) and **75** (2nd),
  optionType 1 = team colour index (0-4; 77-79 other presets ❓), optionType 3 = explicit ARGB. Untinted layers
  (outlines) take no colour. `logo_component` with `layers` keeps the tints, so a custom logo gets both colours.
- ✅ **A tinted layer needs its colour row** (in game 2026-12-29): the game writes colorKey 74/75 only for layers whose entry has
  `mHasDefaultTeamTint` = 1. `mHasDefaultExplicitTint` = 1 alone writes no row; with both set, the team colour wins. A saved layer
  without the row on a piece that has the tint is drawn in the team screen, but opening the logo editor crashes the game (0xc0000005).
  No shipped team has such a layer. Test script `lab/logo/persist/tint_test.py`.

## Independent replacement and upload experiments ✅ / 🔬 (2026-11-28)

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

An independent existing-component trial rendered original full-color artwork through the standard picker.
The initial Creator Logos texture trial had no visible effect in the regular picker despite a checked
package replacement. Existing Props, Shapes and Mascots provide more direct diagnostic targets.
Live component examples included a three-entry Mascot and several one-entry pieces, with 512-square
`BC7_SRGB` textures, mip levels 0–9. An early live object scan missed tagged short-name references.
A corrected scan resolved existing textures, but native construction, resource upload, registration
lifetime and picker refresh remain unverified. The presence of an `RGBA8_SRGB` descriptor is a format
lead only. Use [the supported logo operation](../../mod-manager/mod_json_reference.md) for a replacement
trial, then verify picker thumbnail, layer insertion and persistence in a disposable save.
