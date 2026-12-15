# Catcher equipment and character baking

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

Windows Steam 17068112, executable 1.0.67709.0. Investigations through 2026-12-12. See [gear textures](gear_textures.md) for the supported texture-pack workflow.

## Stock bindings 🔬

Resolve character catalog material references through the serialized fixup indices, including non-name
entries. Walking strings in physical order misassigns some textures. The `CatchersMask` meshes expose
224 named shader parameters in matching layouts. A survey decoded 58 variants and four detail levels
per variant. The 44 regular heads share a full-size design. The 14 special heads use small meshes with
different UVs. Check both populations before deriving coverage from a stock atlas.

| Mask input | Stock material use |
| --- | --- |
| Roughness, metalness, AO | `Layer0_RoughnessMap`, `Layer0_MetalnessMap`, `AmbientOcclusionMap` |
| Helmet Col1 and Col2 | Layer 1 and 2 masks for cap/bill |
| `Padding_MSK` | Layer 4 mask |
| Albedo atlas | Layer 5 detail overlay |

Layers 1, 2 and 4 use blend mode 0 and options 512. Layer 5 uses blend mode 2 and options 1.
The stock metalness map covers cage geometry. UV projections leave harness regions after excluding
padding, metal and helmet coverage. That projection is a diagnostic and needs filtering and seam checks.

| Body part | `JerseyColor0` / layer 1 | `JerseyColor1` / layer 2 | `JerseyColor2` / layer 3 |
| --- | --- | --- | --- |
| `ChestProtector`, 14 mesh variants | Backing | Pad faces | Seams and trim |
| `ShinGuard`, seven mesh variants | Backing and borders | Pad faces | Straps and upper band |

The chest masks are 512 × 512, named `Col1_MSK` through `Col3_MSK`. Home keys are 34–36 and away keys
38–40, with distinct triplets for alternate uniforms. Uniform preset selection is independent of match
side. A live away-side team selected its home uniform. Resolve active/source team GUID from the loaded
team definition and use the selected uniform for the actor being baked. Team palette references need
resolution from that definition. Compare [option keys](../data/option_keys.md) and [stored color](../data/saves_and_dbs.md).

## Asset registration and draw lifetime ✅ / 🔬

The bake scheduler has both player and team context before making a separate asynchronous draw
payload. The experimental override carried validated team context forward and used temporary material
data for the relevant draw. A second payload route lacked verified team context. Preserve stock
parameters if the part, identity, preset, mask bindings or texture lifetime cannot be established.

| Experiment | Result |
| --- | --- |
| Append a harness cluster to `CharacterBakingStaging.mt` | ✅ Live scoped draw reached stock fallback because the export was unavailable. |
| Queue a separate harness package alongside the staging asset | ✅ Request was observed, but the live export registry still lacked the harness. Queueing establishes intent only. |
| Put the harness in `Root.mt` beside persistent avatar textures | ✅ The new texture and cluster were visible in the live registry. The first scoped draw rendered nearly black. 🔬 The rebuilt package preserved all 219 original decoded clusters. |
| Override only the albedo bake with detail calibration | ✅ The scoped material was accepted and a three-region mask recolor rendered. Full gear and uniform coverage still needs a test matrix. |

🔬 The character-baker albedo path reads the red channel of BC4 masks and multiplies tint by the stock
albedo detail in blend mode 2. Dark detail can therefore make correct tint bindings look ineffective.
The working experiment compensated in linear space using median detail sampled over regular masks
and their LODs. Keep the detail atlas and stock cap layers. The prototype separated cage, padding and
straps while retaining the detail overlay and changed only the albedo pass. A three-color diagnostic
also rendered distinct chest regions live. An approximate gain overshot the stock navy under matched
lighting. Avoid treating that gain as a general inverse shader transfer. Greaves and the generalized
eight-preset configuration reached offline buffer and settings tests. Live rendering remains open.

To verify with local assets, project the tint masks through every target UV set. Check complete format
round trips, export name/type and registry lifetime independently of the material result. Compare a
high-contrast three-region test against stock in one matched view, then test the opponent, home and
away presets, alternates, different heads and camera distance. Record lighting and confirm unchanged
surface, normal and AO behavior. These findings can guide a future data-based equipment route.

## Head textures and mock-neck collars (2026-12-12)

- 🔬 The exposed neck on the male Head 02 comparison belongs to `Head_Male_02`. The Classic jersey
  ends below it. The head mesh's LOD0 CPU stream 4 stores the UVs as half-float pairs with two zero
  components. The character catalog points to the loose `Head_Male_02_ALB.png.mt.stream`. Projecting
  onto the head's UVs lets the collar follow the existing rig. A 1024-square BC7 trial preserved the
  Phyre header, payload length and untouched blocks on an inflate, encode and decode round trip.
- ✅ A shared Head 02 replacement rendered in the Player Editor. A navy albedo trial initially
  looked burgundy with a bright highlight. A revised version used a blue-only multiply map in the
  collar region and raised roughness there to 240/255. The revised finish and player-left artwork
  were checked in game. The Head 03 fit used its own UV projection and was checked in Blender.
  A shared stream affects other players using that head shape.
- 🔬 The Body panel asset supplies the stock Undershirt spinner, arrows and hook. Five sleeve-length
  choices are supplied separately at run time. A per-player trial used a separate mouse control
  and settings keyed by player GUID. The selected roster GUID matched the preview actor on two
  live selections. The trial separated the collar and stock appearance cache keys, registered eight
  maps for two heads and bound the appropriate four maps for an opted-in draw. An offline fixture
  tested two players sharing one material and verified fallback when a map was missing.
- ✅ The player exercised the control and the live log recorded both states and a successful head-map
  submission. A side-by-side comparison of two players with the same head, gameplay rendering, lower
  LODs, immediate preview refresh, native controller navigation and save integration remain open.

For a reproduction, project an obvious band onto a locally inspected head mesh, compare it with
the stock Classic neckline, then use one stock and one opted-in player of the same head shape.
Match lighting, reselect each player to rebuild the preview, cycle stock sleeve lengths and compare
in offline Exhibition. Check the [stored player GUID](../data/saves_and_dbs.md) and
[portrait cache](portraits.md) independently of the rendered preview.

## Replacement catcher-mask geometry 🔬 (2026-12-12)

The sampled male Head 02 and female Head 01 catcher masks use an X-lateral, negative-Y-forward,
Z-up bind pose, shared material atlases and one segment per LOD. An original hockey-style shell,
cage and chin guard was fitted to the male Head 02 base mesh. A reimported GLB had no triangle
intersections with the stock LOD0 head in bind pose. Fit against hair, other heads, animations and
equipment remains open. A game-ready replacement still needs matching Phyre attributes, skinning,
UVs, material bindings and lower LODs. The GLB test verified geometry clearance in Blender.
