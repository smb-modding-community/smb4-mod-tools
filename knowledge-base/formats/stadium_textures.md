# Stadium textures

Park art lives in each park's own archive (`StadiumNN`), so a `texture` op on `Stadium05` changes Motor Yard
only. Shared-looking materials (e.g. `Grass/Grass_Patchy02_ALB.png`) have a separate copy in every park that uses
them. Find a park's textures with `python -I tools/smb4assets.py find "<name>"` and export originals with
`smb4assets.py export`.

## Facts
- ✅ **Stored upside down.** Exported park textures read flipped vertically (text upside down). Draw art upright,
  then flip top-to-bottom before saving the PNG. The debug grid built this way read upright in game (2026-11-30).
- ✅ **Motor Yard outfield wall = `assets/maps/stadiums/_Detroit/Detroit_FieldWall01_ALB.png`** (Stadium05,
  BC7_SRGB 2048x2048). It covers every padded wall panel from the left-field pole to the right-field pole, and nothing
  else (backstop, foul-side walls, billboards above the wall, brick: other textures). Test: package
  `mods/packages/motoryard-wall-debug` (8x8 labelled grid, `lab/stadium/textures/make_wall_debug.py`), shots in
  `lab/stadium/textures/shots/`.
- ✅ **How the wall samples it** (upright picture, 8x8 grid of 256 px cells, columns A-H, rows 1-8):
  - Each wall panel is **one column wide** (256 px).
  - Each panel shows a **band of two rows**: a short top strip from the odd row (1/3/5/7, only its lower part) above
    the full even row below it (2/4/6/8). So about 1.5 rows (≈384 px) of height are visible; the upper half of each
    odd row is never seen.
  - Panels pick band + column in a fixed, non-sequential order, but often run 2-4 neighbouring columns in a row
    (A-D, E-H), so an ad 2-4 cells wide inside one band shows unbroken. Row band 1/2 is used most (it runs A..H
    three times across deep centre). Some panels near the poles are half width.
  - The original art matches this: ads sit inside bands, distance numbers in the odd-row top strip.
- 🔬 Other Motor Yard candidates: `Detroit_BackstopWall01_ALB`, `Detroit_FieldWallShort01_ALB`
  (probably foul-side walls), `Detroit_Seats01_ALB`, grass and dirt.
  *Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

## Making wall art
Design in the upright 2048x2048 picture: put each ad inside one band (an odd row's lower half + the even row), 1-4
columns wide, aligned to the 256 px grid. Flip vertically, save PNG, point a `texture` op at it.

## Snap maps (Texture Tool panels) 🔬
- `tools/smb4/texmaps/<texture>.json`: `{"texture", "size", "parks", "panels": [{"label", "box": [x, y, w, h], "visible"}]}`,
  boxes in upright pixels of `size` (the app scales to the real picture). Keyed by texture file name, so a texture
  shared by several parks has one map (union of their walls).
- Made by `python -I tools/texmapgen.py ["Default stadiums"] [--preview <dir>]` from each park's `*FieldWall*`
  materials (not the backstop) in the reference export: one panel per UV box of the wall's quads (rules in MODLOG
  2026-12-12 T15). All 23 parks (01-23) have maps; 00 Testosto has no ad wall.
- 🔬 checked offline only: every map painted on its park in Blender (`lab/stadium/texmaps/`); Motor Yard's earlier
  hand map was ✅ in game (one panel repeats on every wall segment tiling that region).

## Ad boards and field masks

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

✅ **Motor Yard ad boards (2026-11-28).** The 2048-square BC7 sRGB `Detroit_Adboards_ALB` mip chain
spans two indexed chunks. A single changed BROBOOM tile appeared on two boards. Separating the tile
into two atlas regions and remapping U in both geometry streams isolated `WallAd` segment 127
from `Billboard_02` segment 104. The isolated board was confirmed above the 414-foot marker.
An alpha-only cutout failed to reveal the wall through that board. The stock material on this
target should be treated as opaque. For method and bounds see [park geometry experiments](stadium_visual.md).

🔬 **Field masks (2026-12-04).** The `FieldDirt` albedo-multiplier alpha complements
`Detroit_GrassBlend_MSK4.png` on the same first UV set used by `FieldGrass` and `FieldDirt`.
A visual mound-to-plate path changed DXT5 grass alpha and BC7 dirt alpha at each mip. Package
verification isolated the edits to the mask payloads, with collision unchanged. Live appearance
is pending. Test visually at both ends of the path and at distant camera mip levels.
