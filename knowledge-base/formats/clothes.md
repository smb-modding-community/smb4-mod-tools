# Clothing looks: short pants, elastic waistband, undershirt collar, necklaces, open jersey buttons

Worked out offline (🔬) unless a line says otherwise. ✅ Seen in game 2026-12-27: the short pants (22 players home and away, every
pants length), the elastic waistband with its stripes, the collar, chain, rope and pearls, and that grown part files load. Seen
2026-12-31: the black line on top of heavy men's socks is gone in the Beewolves' home uniform; their away socks still show a thin dark line a little below the
top edge (three heavy men, not a man of the `Ripped` build). Cause 🔬: the game's own cuff seam, painted in `Player_Male_Socks_ALB` and `_NRM` at v .978 to .983; `sock` adds cloth
above it. Stirrup pictures cover it (the home uniform). It shows on Beefy, Skinny and (at the very edge) Ripped men; on Average only a faint edge; not on women or men's `short_socks`.
Taken away 🔬 (user, 2026-12-31): `sock` stops men's picture at v .955 (`CUFF`); the top 2 to 5 cm are straight ribs, like a cuff. Not seen in game: the user accepted it without a look (2026-12-31). Code: `tools/smb4/clothes.py` (shapes, pictures, the
mod step), `tools/smb4/partmesh.py` (edit a player part), `charrules.add_rules` / `team_shapes` (rules). Tests:
`tests/t_clothes.py`. Test packages: `mods/packages/lab-clothes-*` from `make_lab_clothes.py`.

## The step
`{"op": "clothes", "piece": ..., "style": ..., "colours": {...}, "uniform": {...}}`: per team uniform or per player, like
`gear_style` (a player's own look replaces the team's; style `game` = he keeps the game's own). Pants and waistband live in
the same shape file: a player with only one of them of his own keeps the team's other one.
The tool makes waistbands per uniform for the whole team only (`team_only`, user 2026-12-27); a player's band in an older pack still installs.

| piece | styles | colours | carried by |
|---|---|---|---|
| `pants` | `short` (bare knee), `short_tights` (compression down into the socks), `short_socks` (socks pulled up under the hem) | `under` (compression; without it the uniform's own sock colour); the rest is the team's | all 42 `Pants` files + 7 knee socks |
| `waistband` | `elastic` | `band`, `stripe1` (outer two), `stripe2` (middle) | the same `Pants` files |
| `neck` | `mock`, `turtle` (thick roll) | `cloth`, `edge`; logos: `patch` ops with a place `collar_...` | all 58 `HeadMesh` files |
| `necklace` | `chain`, `rope`, `cord`, `pearls`, each also as `..._under` (worn under the jersey) | `main`, `second` | all 22 `JerseyMesh` files |
| `jersey` | `open` (top two buttons) | none: undershirt colour, skin or the mock neck's cloth | the same `JerseyMesh` files |

## How each look works 🔬
- **Short pants.** The game has no leg skin and a boot-cut player has no sock shape at all. Each pants file is cut 6 cm above
  the knee joint (y 0.555 m on every body) with a snug turned-in hem; own knee skin goes in the pants file on layer 4, tinted
  with the player's `SkinColor`. The knee sock's rule is copied with only the body and the team left in it, so everybody on
  the team wears it whatever his pants length; the team's stripes, stirrups and colours stay, because sock pictures don't
  depend on the pants length. Pants colours do, so every length is cut from its own file.
- **Compression wear** (2026-12-27). A second tube round the leg on layer 6: a mask and the colour name `SockBody` (follows every
  uniform), or a full-colour picture when `under` is picked. Skin and cloth each use their own corner of the lid's picture (`SHARES`).
- **Waistband.** Belt band, buckle (loose geometry) and loops (only in the normal map) go with the top 4.5 cm of the pants;
  a ribbed ring takes their place, its stripes on layer 5.
- **Collar.** Fitted to each head's own neck (radius 54 to 95 mm), stops 6 mm under the jaw (turtleneck 3 mm), hangs on the neck's bones,
  layer 7. The turtleneck follows photos of 1990s major league ones: one soft roll, about 11 mm thick at the top and tucked in below, from the jaw down into the
  jersey, no step above the jersey, a logo of about 3 cm on the front left.
- **Logos on a collar.** `patch` ops with the places `collar_left/right/front/back` go to `clothes.apply` (`stuck`), not to layer 8:
  the cells of the collar under a logo get their own piece of `NECK_BOX` (cloth plus logo), equal logos share one. New rows and
  columns are cut into the finished cloth, so no edge shows. A logo too big for a neck is made smaller there. A patch for one
  player of a team with a team collar gives him a collar of his own; without any collar the patch is left out, with a message. A run-time hook is not needed (compare `equipment_baking.md`).
- **Necklace.** Lies on the jersey, outside the collar's edge and on the chest, layer 9. Chain and rope are
  metal (painted dark, like the game's own metals), pearls glossy (roughness 0.2, no metal), cord is cloth (0.85).
  It is on the jersey and not on the head because the jersey is what it has to lie on for every head and body.

  **Under the jersey** (`_under`, 2026-12-27): round the neck just above the collar and down inside it; with open buttons it lies on the
  chest in the opening. For one player it is fitted to that head's neck, for a team to a rather thick neck of six heads.
- **Open jersey** (`unbutton.py`, 2026-12-27, not seen in game yet). Buttons are only painted, in 17 of the 26 jersey styles (`STYLES`); the
  others are pullovers and stay as they are. The game's own cloth is cut along the flap's edge from below the second button to the
  collar and pulled apart: along the chest, and round the neck at the collar. The flap gets plain cloth and buttonholes over the
  painted buttons, the edge underneath raised buttons in the painted ones' colour. Places measured per body and cut (`PAINTED`).
  Behind it is a chest on layer 10 with a flat relief: `SkinColor` when the option `Undershirt` is None, else `UndershirtColor`; layer 11
  has the painted shadows and the buttonholes. The free square of the jersey's picture is shared with the necklace (`areas`).

## Facts for other mods
- **Player parts can be rewritten with more points** (`partmesh.Part.save`): counts are in `PDataBlock`, `PMeshSegment`,
  `CPUDataBlock`, `CPUDataMeshDatablock`, their array fixups and header words 18/19; both buffers are repeated at the end of
  the file, there with each level's indices at a multiple of 4. A file written back unchanged keeps its size and shape.
  ✅ The game takes grown player parts (2026-12-27).
- **Free layers:** `Pants` 4 and up, `Socks` 4 and up, `HeadMesh` 7 and up, `JerseyMesh` 9 to 11 (8 = sleeve logos, patches).
- **`LayerN_LayerOptions` bits:** 1 picture, 128 normal map, 256 the picture's alpha is the mask, 512 mask map, 2048 run-time
  picture. A colour by name (`SkinColor`) needs a `ColorID` and a `ColorRgba` rule.
- **A setting no stock rule touches** (`Layer9_*`) works like the others in the file: `charrules.add_rules` adds its name.
- **Free places in the pictures:** heads: u .737-.823, v .137-.223 on all 58; pants: the lid inside the waist
  (`clothes.lid`, elsewhere per file); jerseys: `clothes._free`; socks: none.


## Known limits
- The tool's own 3D view has no reflections, so chains look darker there than they should in game.
- Women's sock stripes step about 1 cm at the side seam when the socks are pulled up (their stripe pictures are drawn askew
  to fit their own sock shape).
- Far away (the fourth detail level) an open jersey shows no loose buttons, only the opening.
- Necklaces lie under the catcher's chest protector (measured on 5 bodies; on the petite woman a few points of the pearls and
  the rope come out at its edge). A collar against long hair at the nape: not checked.
