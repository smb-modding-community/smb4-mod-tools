# Player portraits and title scenes

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

Windows Steam 17068112, executable 1.0.67709.0. Asset and cache inspection through 2026-12-09.

## Mugshot cache format 🔬

`mugshots-<GUID>.sav` is a binary file with independently compressed records. Three samples of 4, 238 and
555 records parsed to EOF. All integers below are unsigned 32-bit little-endian.

| Field | Layout |
| --- | --- |
| Header | Version 2 at byte 0, record count at byte 4 |
| Each record | Compressed byte length, that many bytes of raw DEFLATE, then 12 bytes of metadata |
| Inflated record | 65,536 bytes of 256 × 256 BC3/DXT5 with alpha |

The final word of each trailer was unique within each sample. A 32-bit cache key is a candidate
interpretation. ❓ The hash inputs, trailer fields, filename GUID namespace and mapping to individual
players remain unknown. The sampled filenames did not match the available league or season GUIDs.

Verify by walking each record with bounds checks, inflating independently, checking BC3 block size and
decoding a few faces with alpha. A synthetic transparent BC3 image replaced one record in an in-memory
trial. The adjusted compressed length correctly located the next record, and the trailer and subsequent
records remained byte-identical. Game consumption, regeneration and widget coverage remain open.
[Save identity and containers](../data/saves_and_dbs.md)

## Rendered mugshots and cards 🔬

`RenderedPlayerBackgrounds` contains `PlayerMugshot.DAE`, which exports the camera and animation set.
`StaticAssetsCharacterShared` includes `EditorIdles_Mugshot`. The `PlayerMugshotRenderer` and
`MugshotCache` evidence supports separate paths for a bound texture hit, compressed cache hit and a
new character bake. Widget-level lookup behavior remains open. Full cards use `PlayerCardRenderer` and
`UI_PlayerCard.plv`, with their own camera, background and proxy lights.

The stock square mugshot projection pairs 0.401840657 rad (23.02°) with X and Y projection scales
of about 4.909943. In a round-trip experiment, set the lens to 18° and both scales to
`1/tan(18°/2)` (about 6.31375). The later decoded archive chunks stayed byte-identical after a full
flush and the changed chunk required a new indexed name. Test fresh mugshots on an isolated custom
league to see whether the renderer uses those fields and whether hats still fit. Test full-card
pose and camera settings separately. [Archive indexing and chunk framing](archives.md)

## Animated main-menu trio 🔬

The Play! menu places 3D players in `UI_Background01_HomeScreen` at
`PlayerPositionNode_HomeScreen_01` through `_03`. Startup artwork is in `SplashScreen.mt`.
Static selection evidence shows weighted roster draws, exclusion of players already selected, and
conditional preset GUID lookups within the loaded roster sources. Preset order resolves through shipped
league data to Randy Johnson, David Ortiz and Hammer Longballo. Screen placement order and the stock
custom-Franchise trigger remain open.

An offline prototype requested the desired league and team for each slot, chose a distinct player when
that roster became ready and applied the chosen uniform before actor appearance setup. Fixtures exercised
250 draws and all six three-uniform permutations. Home, Away and Alternate 2 mapped to 1, 0 and 3 in
those tests. A cold start and render comparison still need to confirm the custom trio. Compare the title,
Play! view and return from a game, checking lineup, idle, uniform and stock fallback.
