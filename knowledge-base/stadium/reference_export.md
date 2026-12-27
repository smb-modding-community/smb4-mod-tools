# Park reference export: every park as OBJ models 🔬 (2026-12-10, build 17068112)

`tools/stadiumexport.py` turns a park in **your own install** into files any 3D program opens, to study a park while
building a custom one. Nothing in the game changes. The output is the game's copyrighted art: keep it for yourself,
never put it in a mod or a public repo.

    python -I tools/stadiumexport.py 13 11 --out "Default stadiums"     # park numbers (00-23); --tex 1024 = texture size

Per park, folder `NN Name/`:

| File | What it is |
|---|---|
| `park.blend` | Ready-to-open Blender file (`tools/blender/build_park_blend.py`): groups by what can go back into the game, collision as wireframe, effects hidden, textures as relative paths, "READ ME" text. ~15-30 MB (compressed) |
| `pieces.json` | Per visual piece: game mesh, cluster, prefab, level/park instance counts, segments, vertices, `send_back` (edit / move / reference) + why |
| `visual.obj` (+ `visual_part2.obj` when over 90 MB) + `visual.mtl` | Every visible mesh as placed in the day level: stands, walls, roofs, lights, the city, prefab props (cars, boats, trees, flags). One object per game mesh name |
| `textures/` | Albedo (base colour) per material, top mip, downscaled to `--tex` px; JPG, or PNG when it has transparency |
| `effects.obj` | Effect meshes kept apart: materials with an `Effects_` / `/Effects/` albedo (light beams, glow skirts) and `ShadowPlane*` / `Occluder*` helpers. In game they are additive glows or not drawn; in a plain viewer they are solid sheets |
| `collision.obj` | The collision shell (`phyrephys.py obj`): walls, foul poles, `P_Homerun` trigger, ground |
| `dimensions.md` | Home-run line distance and wall height every 5 degrees, from the collision |

**Open in Blender:** File > Import > Wavefront (.obj): `visual.obj` (+ part2), then `collision.obj`; they line up.
Metres; home plate at the origin, 1B line +X, 3B line +Y, up +Z. Shading: Material Preview. ~10-15 s per park.

## Sending pieces back into the game 🔬 (round trip proven offline 2026-12-10)
- **edit** = in the park's own DAE, placed once, every part <= 65,535 vertices: reshape, export the object as OBJ
  (Blender default axes = our convention: a piece exported from park.blend has exactly the export's coordinates),
  then a smb4mm `mesh` step (`"mesh"`: the object's `game_mesh`; one OBJ per segment = per material, `"segment"`).
  Also `mesh_place`, `mesh_hide` / `mesh_cut`, `texture` (mod-manager/mod_json_reference.md).
- **move** = placed by more than one level/park instance or a part over 65,535 vertices: `mesh_place` / `mesh_hide`.
- **reference** = prefab props (rebuild not supported) and effects.
- Collision: `physics_shape` (`"shape"`: the object's `game_shape`, the OBJ name without its `NN_` index); same
  vertex/triangle counts. Fence distances: `fence`.
- Shared mods must be the modder's own geometry (`smb4mm check`: >= 50% of vertices within 1 mm of the original
  is refused). In game: not yet tested from a park.blend edit.
- Build: `blender -b --factory-startup --python tools/blender/build_park_blend.py -- "<park folder>" ...`

## How it finds things 🔬
- **What is placed where = the day level `StadiumNNA.plv`**, not the park cluster. Each level PMeshInstance's
  `m_mesh` is a user fixup (big-endian u16 import index) to a PAssetReferenceImport `<cluster>#<mesh>-mesh`: the park's
  own `StadiumNN.DAE` or a prefab such as `export/prefabs/Stadium13_PaddleWheel.DAE` (in archive StadiumNN or NNA).
  The level's PWorldMatrix uses the same packing as the park cluster (`stadiumvis.Visual.matrix`).
- **Materials:** PMeshInstance `m_materialSet` -> PMaterialSet -> PMaterial pointers whose `array_index` is the
  material index (`PMeshSegment.m_materialIndex`; the fixups are not in index order). PMaterial `m_parameterBuffer` ->
  its own PParameterBuffer list; its user fixups are texture imports: shader, MTL, RGH, NRM, AO, **ALB/ALBA**, EM and
  two Enlighten GIMaps. `metaltech/.../stubs/White_ALB.png` = flat colour (its tint sits in the parameter buffer,
  not read yet, so those surfaces export white).
- **Prefabs** have no level materials: the prefab DAE's own instance carries them and a local matrix
  (world = level matrix x prefab matrix). Skinned prefabs (cars, birds, boats, some trees) have `SkinnableVertex`
  instead of `Vertex`: the bind pose is exported.
- **UVs:** the material UV set is the lowest ST stream; written as (u, 1 - v) against the texture as stored, signs
  read correctly in Blender.
- **Indices:** u16 (m_type 12) everywhere except big skinned prefabs: u32 (m_type 8), e.g. Swagger Center's
  `Stadium04_Boats.DAE` Boats02 (75,799 vertices).

## Gotchas 🔬
- **Castillo Arena (23)** stores its park meshes in a cluster labelled `Stadium23.agx`; its level imports
  `Stadium23.dae#...` (lower case). The exporter looks names up case-insensitively, falls back `.dae` -> `.agx`,
  and `.png` -> `.dds` for textures stored as DDS.
- GitHub refuses files over 100 MB: faces use relative (negative) OBJ indices so a park can be split into
  `visual.obj` + `visual_part2.obj` at any object boundary (Golden Field, 1.55 M vertices).
- Shared textures (Testosto Park's `Dirt_Layer1/2_ALB`) live in archive `StaticAssetsStadiumShared`, also searched.
  Shaka Sports Turf's `_Hawaii/FieldDirt/AlbedoMult_ALBA.png` is in none of the searched archives (field overlay).
- Not exported: infield dirt and chalk (a field shader paints them; the field shows plain grass), baked lighting,
  normal/roughness maps, the crowd, night/evening-only pieces (levels B/C).
- Blender `-b` renders: give an absolute output path, or the file lands elsewhere.

## Parks 🔬
All 24 parks, exported 2026-12-10 (`--tex 1024`; 1.9 GB in all):

| # | Park | Placed meshes (prefabs) | Vertices | Textures | Collision shapes | LF / CF / RF ft | Files MB |
|---|---|---|---|---|---|---|---|
| 00 | Testosto Park | 98 (3) | 49,835 | 17 | 17 | 352 / 413 / 352 | 11 |
| 01 | Apple Field | 252 (22) | 762,977 | 42 | 55 | 338 / 417 / 349 | 72 |
| 02 | Sakura Hills | 314 (27) | 892,358 | 55 | 73 | 360 / 406 / 359 | 77 |
| 03 | Colonial Plaza | 241 (29) | 1,133,998 | 57 | 105 | 348 / 410 / 348 | 96 |
| 04 | Swagger Center | 247 (60) | 1,004,913 | 42 | 63 | 338 / 388 / 301 | 85 |
| 05 | Motor Yard | 329 (30) | 1,006,175 | 67 | 70 | 349 / 405 / 350 | 95 |
| 06 | Bingata Bowl | 130 (15) | 549,604 | 34 | 57 | 329 / 419 / 329 | 50 |
| 07 | Emerald Diamond | 228 (18) | 658,664 | 46 | 60 | 316 / 397 / 330 | 60 |
| 08 | Shaka Sports Turf | 242 (20) | 786,399 | 56 | 53 | 378 / 434 / 378 | 72 |
| 09 | Red Rock Park | 310 (24) | 909,054 | 45 | 53 | 342 / 401 / 329 | 83 |
| 10 | El Viejo Stadium | 379 (46) | 986,899 | 45 | 74 | 353 / 403 / 340 | 84 |
| 11 | Founders Field | 259 (6) | 793,165 | 78 | 108 | 362 / 427 / 329 | 80 |
| 12 | Big Sky Park | 310 (4) | 738,735 | 81 | 137 | 317 / 388 / 334 | 72 |
| 13 | Lafayette Corner | 249 (17) | 832,743 | 69 | 87 | 328 / 391 / 335 | 81 |
| 14 | Tiger Den | 275 (7) | 733,809 | 63 | 96 | 316 / 372 / 316 | 69 |
| 15 | Parque Jardineros | 427 (19) | 1,121,101 | 101 | 60 | 371 / 398 / 370 | 106 |
| 16 | Stade Royale | 550 (19) | 924,865 | 69 | 187 | 335 / 417 / 323 | 91 |
| 17 | Battery Bay | 611 (24) | 958,977 | 139 | 134 | 359 / 414 / 357 | 97 |
| 18 | The Corral | 499 (23) | 1,172,228 | 115 | 73 | 326 / 398 / 377 | 106 |
| 19 | Golden Field | 508 (22) | 1,553,071 | 90 | 196 | 314 / 403 / 314 | 136 (2 visual files) |
| 20 | Whackers Wheel | 409 (25) | 975,527 | 82 | 148 | 323 / 411 / 321 | 90 |
| 21 | Peril Point | 745 (18) | 1,230,641 | 105 | 233 | 372 / 399 / 332 | 111 |
| 22 | Ciudad de Colores | 674 (12) | 797,666 | 92 | 105 | 334 / 400 / 334 | 83 |
| 23 | Castillo Arena | 490 (16) | 829,518 | 90 | 137 | 362 / 372 / 345 | 86 |

## Known gaps (found by the 3D view, 2026-12-27 🔬)
- Park materials keep the colour picture at offset 144 of their settings whatever it is called; the export looks for names with `_ALB` and misses the others.
- The tint is at 448 in the 500-byte lightmapped kind, at 320 in the 344-byte dynamic kind. The shader name says how see-through works: AT/AC cut out, AL blended, DS double-sided.
- Cars, flags, trains and skylines carry their materials on the mesh itself (PMesh to PMaterial), with no material set. `smb4/park3d.py` reads all of these.
