# Stadium visual clusters (`StadiumNN.DAE`) and levels (`StadiumNNx.plv`)

See [lighting and sky packages](stadium_lighting.md) for variant pairing and graphics experiments.

## Motor Yard wall experiments ✅ / 🔬 (2026-11-28 to 2026-12-04)

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

- ✅ A cutout overlay placed against the field-facing brick used thresholded artwork geometry in the
  existing `WallAd` draw. Brick remained visible through its holes and foreground objects occluded it.
  A larger gap worsened intermittent disappearance. Opposite winding improved visibility, but the
  overlay could still vanish during tracking pans while brick and the original board stayed visible.
  Trials that changed auxiliary UVs, retained the stock first index or reduced the gap did not resolve it.
  The `Billboard_02` alternate path did not show the overlay, and rebinding the brick to the ad atlas
  with remapped UVs gave a distorted wall. The original disappearance remains unresolved. Capture the
  affected frame and compare primitive and pixel history before inferring a culling or depth cause.
- ✅ Added extruded lettering rendered through the stock outfield-wall draw with original physics.
  Check both position streams and bounds in the base and all three level variants. A live comparison
  confirmed that moving baked UV samples inward removed a dark strip on a stretched backing.
  🔬 For the adjacent brick front, clipping stock triangles and applying barycentric lightmap and
  Enlighten coordinates at the same world positions preserved 180 sampled UV values. A live shadow
  comparison for this latter test remains open.
- 🔬 Motor Yard has two adjacent Bullet clusters with matching 70-mesh layouts in the sampled bundle.
  Mesh 22 holds the scoreboard collision arrays, with 878 float3 vertices and 4,737 u16 indices before
  modification. When growing arrays, update the index and position fixup runs in **both** clusters
  and verify every array's offset, span and alignment. ✅ An early build with stale array offsets hung
  at park loading. The visual-only control loaded. Regenerating both fixup runs passed offline range
  checks. The tests do not establish the ruling for ball contact with the new letters.
- 🔬 For replay alignment, Motor Yard's `P_Homerun` mesh 5 has 28 triangles. Its lower edge rises
  from about 2.68 m in left/center to 8.93 m in right-center, and reaches about 6.64 m toward the
  right-field foul pole. Padded-wall meshes 13, 14 and 16 are around 3.2 m. Stadium15 is Parque
  Jardineros, with a low center-field `P_Homerun` section of about 0.96 m. Plot fence and ruling
  surfaces separately in the [flight world coordinates](../gameplay_telemetry.md).

Library: `tools/smb4/stadiumvis.py` (`Visual`, `replace_mesh`, `level_instances`, `grow_level_bounds`); smb4mm ops
`mesh` / `mesh_bounds` ([../../mod-manager/mod_json_reference.md](../../mod-manager/mod_json_reference.md)). Older heuristic code:
`lab/stadium/fence/vis.py`, `tools/smb4/stadium.py` (pairs blocks by vertex count; fine for the fence edit).
Generic cluster layout: [cluster.md](cluster.md). Facts below are from Motor Yard (Stadium05), build 17068112.

## Who draws what 🔬
- The park's meshes and ALL their vertex/index data live in `Stadium05.DAE` (archive `Stadium05`, 291,593,260 B:
  299 PMesh / PMeshInstance / PWorldMatrix / PMeshInstanceBounds, 390 PMeshSegment, 6,232 PDataBlock+PVertexStream,
  IB 3,696,152 B, VB 140,516,280 B, textures 52,679,488 B).
- Each time-of-day level (`assets/LevelEditor/baseball/Levels/Stadium05A.plv` in archive `Stadium05A`, same for B, C;
  ~130.8 MB) has its **own** PMeshInstance list (329: the park's 299 meshes + prefabs). A level instance names its
  mesh by an import (`...Stadium05.DAE#<Name>-mesh`) and carries its own PWorldMatrix, PMeshInstanceBounds,
  PMaterialSet/PMaterial/PParameterBuffer, segment contexts and the baked lightmap textures (`BakedDirect_NNNN`,
  127.6 MB of textures). The level has no vertex or index data (IB = VB = 0).
- Level matrix and bounds of the jumbotron equal the park cluster's (checked on Stadium05A).
- ❓ Which copy the renderer culls with (park cluster or level) is not known; the `mesh_bounds` op grows both.

## Mesh graph 🔬 (every link is a pointer fixup; nothing is inferred from object order)
- Pointer fixup `source` with member_flag 0 = the member's **global index** in the namespace member table
  (PMeshInstance: 141 m_mesh, 142 m_localToWorldMatrix, 147 m_bounds; PVertexStream 406 m_renderDataType ...).
  With member_flag 1 it is a byte offset in the packed object (PArray data pointer = member offset + 4).
- `PMeshInstance.m_mesh → PMesh`; `PMesh.m_meshSegments → PMeshSegment` as (first, count = array_index);
  `PMeshSegment.m_vertexData → PDataBlock` (first, count); `PDataBlock.m_streams → PVertexStream` (always its own
  index, 1 stream). Meshes are named by `PAssetReference` strings `...Stadium05.DAE#<Name>-mesh` (and
  `#<Name>_PIVOT` → PMeshInstance); PNode names (`m_name`) match too.
- PMeshSegment byte 17 (m_vertexData count) = the number of blocks exactly (the older "+1" reading was the
  sequential-grouping drift). Segments do not share blocks; no two segments share an index range.
- **Unreferenced vertex blocks:** 2,919 of 6,232 PDataBlocks (objects 0-1322, 1328-2923) are pointed at by nothing.
  They are copies of meshes' streams without the Enlighten UV set (e.g. blocks 77-83 = the jumbotron's first 7
  streams, byte-identical). ❓ Dead exporter data; `replace_mesh` leaves them alone (only shifts their offsets).

## Packed layouts 🔬
- **PDataBlock** (27 B): m_stride @0, m_elementCount @4, m_streams @8 (PArray), m_memoryType @13 (3 everywhere),
  m_buffers @14, **m_offsetInVertexBuffer @19**, **m_dataSize @23** (= count × stride on all 6,232).
- **PVertexStream** (7 B): m_offset @0 (0 everywhere: one stream per block), m_renderDataType @4 (0), **m_type @5**,
  **m_streamSet @6**. The semantic name is a user fixup string on m_renderDataType: `Vertex`, `Normal`, `ST`,
  `Tangent`, `Binormal`, `Color`.
- **m_type:** 2 = float3, 3 = float4, **7 = half4** (8 B), **5 = half2** (4 B, UVs in 0..1). (cluster.md's older
  "7 float2 / 5 ubyte4" reading was wrong for stadium files: the half decode gives unit normals and 0..1 UVs.)
- **PMeshSegment** (49 B): m_materialIndex @0, m_matrixIndex @4, m_skinBones @8, m_primitiveType @13 (2),
  m_vertexData @17, embedded **PIndexDataBlock @22** (27 B): m_minimumIndex @22, **m_maximumIndex @26** (=
  vertex count - 1 on all 390), **m_elementCount @30**, m_type @34 (12 = u16 on all), m_memoryType @35,
  m_buffers @36, **m_offsetInIndexBuffer @41**, **m_dataSize @45** (= 2 × count).
- **PMeshInstance** (45 B): m_flags @17, m_atlasUVOffsets @21 (Vector4), m_enlightenLightmapId @37,
  m_enlightenSystemId @41. **PMeshInstanceBounds** (26 B): m_min @0, m_size @13 (3 floats each, LOCAL mesh space).
- **PWorldMatrix**: world = R·local + t with R = [[f3,f0,f4],[f7,f1,f5],[f11,f2,f6]], t = f8..f10. (✅ fence 2026-11-25 for
  turns about the vertical axis; 🔬 2026-12-14 the f4/f11 slots: the older order [[f3,f0,f11],[f7,f1,f5],[f4,f2,f6]]
  squashed tilted placements, e.g. Motor Yard's foul-side wall WallLow (det 0); with this order 99.4% of all 18,396
  level placements over the 24 parks are clean rotations, the rest float rounding. Seen right in the Texture Tool 3D
  view. `smb4/stadium.py` (fence edits) still uses the old order on purpose until the fence mods are re-checked in game.)
- Header 0x48 m_indexBufferSize, 0x4C m_vertexBufferSize, 0x50 m_maxTextureBufferSize (not a region), 0x54
  m_totalTextureSize; file tail = fixup tables | IB | VB | textures. PTexture2D has no data offset (sequential).

## GPU buffers 🔬
- Vertex blocks tile the VB back to back with **no gaps** (all 6,232, sorted by offset), any 4-byte alignment.
- Index blocks are **4-byte aligned**: a segment with an odd index count is followed by 2 zero bytes (25 of 390).
- Rebuilding both buffers from the blocks in offset order (zero pads) reproduces the file byte for byte (test).

## Jumbotron (Motor Yard) 🔬
- Two parts: the **body** `JumbotronBigSurface` (mesh 10 / instance 10 / PNode `JumbotronBigSurface_PIVOT`) in
  Stadium05.DAE: a white housing box with a bezel, world x 125.8-134.5, y 18.9-54.7, z 25.3-47.6 (36 m wide, 22 m
  tall, 8.7 m deep), and the **video screen**: a separate 4-vertex quad, `prefabs/Stadium05_Jumbotron.DAE`
  (`PBR_Emissive.fx`, Black_ALB stub; placed by the level), standing 0.9 m behind the box front and covering
  nearly all of it (x 126.7-127.3, y 19.1-54.5, z 25.5-47.4). So geometry inside the old box is hidden behind the
  screen from home plate. Physics: `P_Jumbotrom` (878 verts) covers body + support structure.
- Instance matrix: uniform scale 0.7262, rotated ~179.1° about z, t = (166.48, 15.57, -3.39); local space z up.
  Local bounds min (44.806, -53.063, 39.534), size (11.347, 49.209, 30.652).
- One segment, material index 0, **215 vertices, 264 u16 indices** (88 flat triangles), VB offset 68,967,308
  (8 blocks back to back, 14,620 B), IB offset 45,672 (528 B).
- Streams (block order): `Vertex` 0 float3 (local positions) · `Normal` 0 half4 (xyz, w 0; = face normals, CCW
  winding is the front) · `ST` 1 half4 (material UV: per-face 0..1, 3rd value = depth along the face, heavy overlap)
  · `ST` 2 half4 (**lightmap UV**: unique, non-overlapping, 61.6% of the square) · `Tangent` 1 half4 (w = 1) ·
  `Tangent` 2 half4 (w = 0) · `Binormal` 2 float3 (= N × Tangent2) · `ST` 5 **half2 (Enlighten GI UV**, 41% of the
  square, almost no overlap). Shader inputs bind them as TEXCOORD0-5 (PMeshInstanceSegmentStreamBinding, inputSet 1-6).
- Material (level): `PBR_Lightmapped.fx` with stub textures (White_ALB, Identity_NRM, Neutral_RGH, NonMetal_MTL,
  Identity_AO, Identity_EM) + **BakedDirect_0005_256x256** (level) + **BakedAO_0005_256x256** (BC4, park cluster) +
  Enlighten `E3Sys156_GIMap000` (RGBA16F 68×70) / `GIMap001` (RGBA8). Instance: lightmap id 5 (used by this
  instance only), Enlighten system 156 (shared with instance 199), atlas offsets (0, 0, 1, 1). So its look is a white
  surface lit by the baked direct/AO lightmaps (ST 2) and Enlighten GI (ST 5).

## Replacing a mesh (`replace_mesh`) 🔬 offline, ✅ loads in game (2026-12-01)
- New data per stream, same block order: positions/normals in local space (inverse instance matrix; normals by
  Rᵀ), material UV set (= lowest ST set) from the OBJ or a 4 m planar projection, **other ST sets borrowed from the
  original surface** (T3 rule: per vertex, the closest point whose face normal agrees, dot ≥ 0.5; since
  2026-12-01 the default is chart sampling, see "Lighting for new geometry" below). Tangents from their set's UVs (w = handedness where the
  original's w is non-zero), binormal = N × T × handedness, colour = 1.
- Grown/shrunk: block counts/sizes, PIndexDataBlock max/count/size, every later block/segment offset and header
  0x48/0x4C change; nothing else. Same-size mode pads with copies of vertex 0 and (0,0,0) triangles.
- Lab results (generator `mods/packages/make_lab_jumbotron.py`): V1 pyramid 18 → 215 padded vertices, cluster size
  unchanged, only GPU bytes + PMeshInstanceBounds differ; V2 ball 215 → 1,223 vertices, 264 → 6,624 indices,
  cluster +81,264 B (IB +12,720, VB +68,544). `clusterwrite.compare`: V1 only list 9 objects (bounds) + GPU data; V2 header 0x48/0x4C, lists 2/9/12
  objects and GPU data; fixup tables, user data and all other meshes' data byte-identical. Previews:
  `lab/stadium/jumbotron/preview_{orig,v1,v2}_{home,oblique}.png` (`export_area.py`, `render_area.py`).
- Lightmap texels used (sampled ranges): V1 ST2 u 0.045-0.940 / v 0.006-0.933, ST5 u 0.011-0.989 / v 0.049-0.936;
  V2 ST2 0.006-0.967 / 0.006-0.933, ST5 0.092-0.904 / 0.007-0.984 (front/back faces for the pyramid's steep sides,
  top/bottom/side faces for the ball by facing).
- ✅ **In game (2026-12-01, Watch Game at Motor Yard, Day/Fair, 3 innings each):** both load and play, no crash.
  V2 (grown cluster, +81,264 B, 6x vertices) renders: a light-grey ball, smoothly shaded, matching park lighting.
  V1 (same size) renders the pyramid, but its faces show black/grey bands: the borrowed lightmap texels stretch
  badly over big flat faces. Fine tessellation (V2) samples more evenly. No other park damage, no flicker seen
  (camera was fixed, so culling is not really tested). Shots: `lab/stadium/jumbotron/shots/v{1,2}/`.
  Camera: the default Gameplay camera never shows the jumbotron's top; the in-game Action/Spectator camera does.
  (Offline follow-up, 2026-12-01: the bands come from cross-chart interpolation, not from too few vertices:
  tessellating alone does not remove them; see below.)

## Textures inside a park cluster / level 🔬 (2026-12-01)
- PTexture2D packed: m_format @0 (user-fixup string: `BC4`, `BC6`, `RGBA8`, `RGBA16F`, ...), m_mipmapCount @2
  (= levels - 1: chains go down to 1x1), m_width @15, m_height @19. The texture region (header 0x54, end of file)
  holds every texture's full mip chain (4x4 blocks, at least one block per level) back to back **in object order**;
  the sizes add up exactly: Stadium05.DAE 654 textures (288 `BakedAO_NNNN` BC4, 183 Enlighten `E3SysNNN_GIMap000`
  RGBA16F + 183 `GIMap001` RGBA8) = 52,679,488 B; Stadium05A.plv 576 (288 `BakedDirect_NNNN` BC6H + 288 BakedAO
  BC4) = 127,610,112 B. Reader: `stadiumvis.textures(b)`; BC6H decodes with Pillow (lab `lab/stadium/t4/lightmap.py`).
- **NNNN = PMeshInstance.m_enlightenLightmapId** (Statue 103, StatueGarden 104, JumbotronBigSurface 5). The
  instance's lightmap UV set (ST 2) indexes both, rows top-down (row = v x H: 80% of the AO-lit texels fall inside
  the rasterised ST 2 triangles, 56% with v flipped). The baker dilates islands by a few texels.
  `Visual.baked_ao(inst)` decodes the AO one from the park cluster itself.

## Lighting for new geometry 🔬 (2026-12-01; in game ✅ no bands, but patchy)
- Why V1 banded: each vertex took its lightmap UV from a different, unrelated place (often another UV chart), so
  the GPU interpolated straight across the atlas, gutter included. Statue test (T4 shape, 7 probe points per
  triangle): T3 rule 20% of samples off the islands, 43% of triangles stretched > 4x the original texel density;
  tessellation alone (max 0.62 m edges) changes nothing (20% / 43%).
- **Fix = chart sampling** (`sample_baked(..., 'chart')`, smb4mm default): charts = triangles linked by shared
  vertices (inside one, every baked set is continuous; Statue: 978 charts). Each new triangle picks ONE chart (closest
  point to its centre facing within acos 0.8) and its corners sample only that chart; a vertex is duplicated where
  neighbouring triangles chose different charts. Charts are not convex, so the triangle's ST 2 footprint is checked
  at 7 points against the chart's UV triangles and shrinks toward the centre texel (1, 0.5, 0.25, 0) until inside.
  Original triangles darker than 0.6 x the 90th percentile in the BakedAO map (creases, contact shadow) are skipped.
  Plus **tessellation** (`max_edge`, default bbox diagonal / 24 within 0.25-2 m) so big faces follow the light.
- Result on the T4 shape: 0% of triangles outside the original's UV islands (100% inside with half-float tolerance;
  T3 rule: 37% outside), stretch 2%, AO-black samples 0.04% (T3: 14%). Remaining look: smooth light with a few
  lighter/darker patches (borrowed from different statue parts, i.e. its cast shadows); the shaded back is dark like
  the statue's. Previews coloured by the borrowed BakedDirect texels: `lab/stadium/t4/preview_lightmap_statue.png`
  (original / T3 / tessellation only / fix) and `preview_lightmap_jumbotron_v1.png`. Metric script
  `lab/stadium/t4/eval_bake.py`.
- The real fix for arbitrary shapes is an own lightmap (new UV set + baked texels written into BakedDirect_NNNN in
  each level and BakedAO_NNNN in the DAE): done offline in T5, see "Own lightmaps (T5)" below.

## T4: Motor Yard statue -> giant baseball ✅ loads in game (2026-12-01)
- In game (Watch Game, Motor Yard day, Gameplay camera; seen in fly-ball pans): renders whole, no holes or crash;
  the shrunk cluster and grown level boxes load. Lighting: no bands, but pale cream-gold with blocky
  lighter/darker patches on ball and plinth (❓ one-texel footprints + bright-texel bias). Shots
  `lab/stadium/t4/shots/`. Clean lighting needs an own lightmap.
- Target: **`Statue`** (Stadium05.DAE mesh 111 / instance 111, PNode-named like the mesh): the golden batter statue
  left of the jumbotron, in full view of the default batting camera (lab shot `l249_small.png`). One segment, one
  instance, 15,510 vertices, 51,894 indices; streams Vertex, Normal, ST 1-4 (half4; ST 3/4 hold values -35..247:
  a tiled detail set, with their own Tangent/Binormal), Tangent 1-4, Binormal 2-4, ST 5 (half2, Enlighten).
  Instance matrix = identity rotation, t (118.14, 57.29, 13.09); world box x 114-121.3, y 56-58.2, z 13-25.6.
  Material (level): `PBR_Lightmapped.fx` with stub textures (White_ALB, Metal/NonMetal_MTL, Identity_NRM/AO/EM):
  its gold is a material constant, so any new shape on it is plain gold. Lightmap id 103 (512x512), Enlighten 147.
- It stands on a tapered pedestal (part of `StatueGarden`, mesh 109) with an axis-aligned flat top x 117.78-120.32,
  y 55.70-58.69, z 13.12. The billboards (`Billboard_02`, 56 vertices spanning 150 m; `WallAd`, 5 vertices) were the
  fall-backs; not needed.
- Shape (Blender, `lab/stadium/t4/make_shape.py`): 3.4 x 3.8 x 3.5 m plinth on the pedestal + 7.2 m ball with
  raised seams, top z 23.8. Package `mods/packages/lab-t4-statue-ball` (`make_lab_t4.py`): mesh 15,510 -> 11,517
  vertices, 51,894 -> 30,144 indices (max_edge 0.62 m); **the cluster shrinks** 291,593,260 -> 291,054,628 B
  (-538,632; the first shrunk park cluster); culling box grown in Stadium05.DAE and Stadium05A/B/C (local min/max
  x -0.98..1.71 -> -3.35..3.85, y -4.09..2.99 -> -4.09..4.48, z unchanged). Composes with `lab-jumbotron-v1fix`
  (same cluster, both meshes edited: 291,258,712 B). Test `stadium_visual_lighting_fix`. Previews:
  `lab/stadium/t4/preview_{orig,t4}_{home,home_zoom,oblique}.png`.

## Own lightmaps (T5): baked lighting for new geometry 🔬 offline, ✅ in game (2026-12-02)
- In game at Day/Evening/Night (Motor Yard 05A/05C/05B): smooth own lighting, correct orientation, no patches, no
  crash. A jagged band on the plinth front is ❓ most likely the metal material's reflection of the stand steps.
  Shots `lab/stadium/t5/shots/`.
- **Where the light lives:** an instance's `m_enlightenLightmapId` (NNNN; Statue 103) names `BakedDirect_NNNN`
  (BC6H_UF16, 512x512, 10 levels, 349,552 B) in **each level** and `BakedAO_NNNN` (BC4, 174,776 B) in the park
  `.DAE` **and a byte-identical copy in each level**. The level's own PMeshInstance carries the same id (103 in
  05A/B/C). `m_atlasUVOffsets` (Vector4 @21) is (0, 0, 1, 1) on every instance of Stadium05.DAE and 05A: the lightmap
  UV set (ST 2) maps straight onto the texture, row = v x H. ST 2's components 3-4 are 0. ST 3/4 (3 components,
  -35..247, not linear in position) are not lightmap UVs (❓ purpose); new meshes still borrow them.
- **BC6H:** `tools/smb4/bc6h.py` decodes all 14 modes; equal to Pillow's decoder (8-bit, clipped) on all 864
  BakedDirect textures of 05A/B/C (574 M texels, 0 mismatches > 1/255). The game's encoder uses every mode (mode 11
  most). Our encoder (one-region modes 11-14 + two-region modes 1/2/10, best per block) round-trips the statue's
  BakedDirect_0103 (05A) at RMS 9.3e-4 (mean 0.106), median relative error 0, p99 3.5%; Pillow decodes our blocks.
  Mips: the game's chains average only the non-zero (covered) texels (mip 1 RMS 0.015 vs 0.052 for a plain box);
  `bc6h.encode_chain`/`lightmap.bc4_chain` do the same. Values are linear HDR (whole-level max 05A 1.0, 05B 2.75,
  05C 1.74); no gamma, no packing.
- **Light model, fitted on the original statue** (`lab/stadium/t5/calibrate.py`: our Cycles bake of the statue's own
  ST 2 in the real park (every mesh within 160 m casts shadows) vs the game's texels; texel = k x colour x
  Lambert x shadow):
  | level | light | fit | corr | rel. MAE |
  |---|---|---|---|---|
  | 05A day | sun, to-sun (-0.060, -0.770, 0.635) (elevation 39°), white | k 0.759 | 0.993 | 6.5% |
  | 05C evening | sun, to-sun (-0.036, -0.911, 0.412) (24°), white | k 0.766 | 0.994 | 5.8% |
  | 05B night | no sun (PLight 0 intensity 0); point light (39.1, 33.7, 53.3), colour 0.561/0.616/0.533, 15 m radius | k 0.020 (Cycles 1 MW) | 0.952 | 23% |
  | AO (all) | Cycles AO, distance 16 m, linear | scale 0.98 | 0.970 | RMS 0.079 |
  The sun is each level's `PLight` 0 (colour 0.5 x intensity 1.5 = 0.75 ≈ k; the third axis of its matrix ≈ the fitted
  direction); 05B's statue texels have that point light's tint exactly (rgb ratio 0.98/1.08/0.93). Lit/unlit texels
  agree on 98.8% (05A). Residual error sits on island borders and shadow edges. Side-by-side (rows 05A/05B/05C/AO:
  game | ours | |diff| x4): `lab/stadium/t5/calib_side_by_side.png`. PLight dump: `lab/stadium/t5/lights.py`.
- **Writing:** `tools/smb4/lightmap.py` `replace_lightmaps(cluster, mesh, direct=, ao=)` re-encodes the chains in
  place (same size; every other texture byte-identical). smb4mm: mesh op `"lightmap_uv"` + `lightmap` op
  ([../../mod-manager/mod_json_reference.md](../../mod-manager/mod_json_reference.md)).
- **T5 package** `lab-t5-statue-ball-lit` (`mods/packages/make_lab_t5.py`): T4 shape joined into one mesh, own
  lightmap UVs (Smart UV Project, 0% overlap, 36.6% of the 512² texels), baked per level + AO at 256 samples.
  Build: Stadium05.DAE 291,593,260 -> 291,120,224 B (mesh 12,046 vertices / 30,144 indices); 05A/B/C keep their size;
  in each level only BakedDirect_0103, BakedAO_0103 and the 11-byte culling box change. Built textures decode back
  to the PNGs at MAE 2.0e-3 (05A direct, mean 0.354; p99 relative 14% on shadow-edge blocks), AO MAE 3.4e-3.
  Previews (lightmap term only; columns T4 borrowed | T5 own, rows 05A, 05B x18, 05C):
  `lab/stadium/t5/preview_t4_vs_t5_{home,oblique,side}.png`. T4's patches are gone; T5 shades smoothly with a sun
  terminator, seam shadows and the plinth's contact shadow.
- Open: the pedestal (StatueGarden, lightmap 104) still carries the old statue's baked shadow; Enlighten GI (ST 5)
  is still borrowed from the statue; the 05B model is approximate (corr 0.95); whether the game reads BakedAO from
  the DAE or the level copy is unknown (both written).

## Stand dimensions (Motor Yard reference) 🔬 (2026-12-02)
Measured on a phyre2gltf export of Stadium05 in Blender (`tools/blender/import_park_gltf.py`); numbers in
`lab/stadium/ref/motoryard_stands.json`. Frame: metres, Z up, home = origin, LF line = +Y, RF line = +X.
- Parts are named by role: `StandSeating*` (stepped seat strips), `StandSeatingMid_*Mid/Upper`, `StairsLower/Upper_*`
  (aisles), `Railings_*`, `Default_Roof*`, `WallLow` (front wall), `FoulPole_0N`, `LightStand_0NN`, `Dugout_*`, `Bullpen*`.
- Rows: tread **1.333 m** everywhere; riser **0.444 m** (lower bowl, mid tier, ~18 deg) or **1.0 m** (upper deck, ~37 deg).
  Seats are one stepped strip per row (seat at +0.26 m, back +0.44 m, 0.65-1.53 m back from the tread front) with a
  seat texture; no single-seat meshes. The crowd is not part of these meshes.
- LF side: front wall 1.2 m tall, 16.2 m off the line; lower bowl 17 rows (z 0.5 -> 7.6); mid tier 9 rows from
  u 43.5 / z 9.5; upper deck 12 rows from u 43 / z 19 (overhangs the mid tier), cross-aisle at z 25; roof z 31-37.
- Aisles 2 m wide; lower-bowl sections 11-13 m, upper 20-26 m. Foul poles 33.8 m tall at 106.5 m; light stands 14.4 m.

## Reference export 🔬 (2026-12-10)
Level instance -> mesh/prefab import, material set -> texture imports, u32 index blocks, Castillo Arena's `.agx`
park cluster: see [../stadium/reference_export.md](../stadium/reference_export.md) (`tools/stadiumexport.py`).
