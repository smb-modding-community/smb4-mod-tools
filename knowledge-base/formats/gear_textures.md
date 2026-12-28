# Gear textures (equipment masks and base maps)

Status tags: ✅ seen in game, 🔬 offline fact, ❓ not yet looked at in game.
- ✅ **Zone masks are what the game uses** (2026-12-11, T12): loose `ColN_MSK` files changed by a pack show in game. A
  chest protector pack with stripes on Col1-3 shows the stripes; a pack with everything in zone 2 turns the whole
  protector colour 2. (The first arrow look, T9, failed only because Col1 was white on that team and the arrow sat
  off the visible area.)
- 🔬 Orientation below is still from the models' UVs: the in-game arrow look was inconclusive and was not repeated.

## Where the files are
- 🔬 Catcher's gear, guards, cleats, batting gloves: loose `characters/baseball/Bodies/maps/<name>.png.mt.stream`
  (op `loose`). Bat paint/stripe/grip: loose `characters/baseball/Props/maps/`. Zone masks are BC4 (one channel;
  brightness = how much of the team/player colour shows); base maps ALB BC7, NRM BC5, AO/RGH BC4.
- 🔬 The ball is not loose: `assets/characters/baseball/Props/maps/ball/Ball_ALB.png` (BC7 512x512, mips),
  `Ball_AO/NRM/RGH` (256x256) in archive `StaticAssetsStadiumShared` (op `texture`). It has no zone mask: what you
  paint is what you get.

## Batters' guard shapes (gear styles) 🔬
Shapes of our own written into the game's part files (`tools/smb4/guardshape.py`, op `gear_style`); no game art, no maker's marks.

| Piece | Style | Label in the tool | Parts to colour |
|---|---|---|---|
| `elbow_guard` | `shell` | Moulded shell (✅ in game) | shell, cap, edge, straps |
| `elbow_guard` | `srz` | Pro moulded guard (first shape ✅ in game; new shape ✅ in the player editor 2026-12-27) | cover, panel (over the elbow), edge, straps, tabs, pad (inside) |
| `elbow_guard` | `srz2` | Pro moulded guard, two-piece (first shape ✅ in game; new shape ✅ in the player editor 2026-12-27) | the same + lower (forearm piece) |
| `ankle_guard` | `shell` | Moulded shell (✅ in game) | shell, edge, straps |
| `ankle_guard` | `srz` | Pro leg guard (✅ in game) | cover, panel (shin), foot, edge, straps, tabs, pad |

- 🔬 **Room:** the part files hold 3 detail levels. Smallest of all bodies, points / triangles: elbow 1347 / 1652, 884 / 988, 543 / 548; ankle
  1252 / 1752, 773 / 949, 449 / 497. Only `Female_Beefy` has the small middle level; the others repeat the big one. `restyle` takes the
  biggest of a style's three sizes that fits each level.
- 🔬 **Sleeves:** the jersey sleeve covers the top third of the elbow guard on Male Average, Beefy and Ripped, but only the top tenth on
  Male Skinny and all women. The pro elbow guards lie over the sleeve (`_worn` measures sleeve and arm from the installed game, per body and side; men:
  `Jersey_Classic_WithGuard_<side>`, women: `Jersey_Classic`; no such file = the shape is built on the game's guard alone). With a sleeveless jersey the
  same file leaves 1-2 cm of air at the top, lined in black.
- 🔬 **Outline of the pro elbow guards** (tables `TOP`, `ONE`, `TWO`, `FOREARM`: degrees round the arm, share of the height, measured on photos of real ones):
  two round lobes 8% above the middle of the top edge, sides at 107 degrees down to about 44% (two-piece 47%), then a slant to a round tip, the
  elbow panel a flat-topped arch, a strap with a slanted gap. One-piece 1.5-1.7 times as tall as wide on every body (real: 1.65-1.8);
  two-piece 1.65-2.2 (real: about 2.6: the players' forearms are too short and thick for more).
- ✅ **Bending:** the one-piece pro elbow guard (`srz`) is stiff (in game 2026-12-28; `srz2` 🔬): all of it follows one place on the upper arm, under the middle of its strap (2026-12-28; before,
  it bent with the elbow). The two-piece one (`srz2`) follows the elastic sleeve of the game's guard at the same height (outer side; what is above it follows its
  top), so each row of the shell bends evenly and the cup closes under a bent elbow. The leg guard's shin piece is stiff.
- ✅ **Foot piece of the pro leg guard** (in game 2026-12-28, Male Skinny; other bodies 🔬): lies 4 mm or more over the highest of the game's 8 shoes (`_shoes`, read from the installed game, per sex) and
  bends as the shoes do (`FLEX`: shares of LCalf / LFoot / LToe by place, averaged over the 8). The game's own men's guard gives its foot piece only 45% LFoot and no
  LToe, the women's 37% / 57%. Joints in the skeleton at rest (left, gear3d frame): ankle (.124, .080, -.093), toes (.150, .029, .004).
- 🔬 **Cloth:** `cover`, `panel`, `lower` and `foot` lie on the matte woven parts of the game's pictures (the `shell` style on the smooth, shiny
  pads). A part's area is painted 6 dots (of 1024) past its edge: keep areas of one style .012 apart. Styles may share an area.
- Tests `pro_guards_every_file`, `pro_guards_fit_the_body`, `pro_guards_shape`, `moulded_guards_fit`.

## Batting helmet: matte or shiny
Op `gear_style`, piece `batting_helmet`, style `matte` (`game` = the game's own, shiny; for one player it keeps the team's matte off).
- 🔬 **Pictures:** `Heads/maps/Head_Helmet_01_*` (one ear flap) and `_02_*` (two), shared by all heads, parts `HelmetLeft` / `HelmetRight`. The shine is only
  in `_RGH` (512, BC4, on the bottom layer). The colour layers (shell, bill, logo) set none, so they all take it; pine tar brings its own.
- 🔬 **The game's own paint is close to a mirror:** `_RGH` median 37 of 255 on the one-flap shell and bill, 19 on the two-flap shell. Padding 255 / 160. For comparison the cap's cloth: 234.
- 🔬 **Metal** (`Head_Helmet_02_MTL`): only the face guard's bars; matte leaves them alone.
- **How:** the uniform gets its own two `_RGH` files (`gearshape.matte`, made from the installed game when applying) through `charrules.team_picture`
  with `but` = the uniforms inside it that have their own choice. Test `helmet_finish`.
- ✅ **In game (2026-12-28, day, sun and shade):** `MATTE` 150 + 0.4 x the game's own value gives a soft wide sheen in the sun, no mirror image of sky or stands; in the
  shade it leans a little towards rubber. Both helmets, team logo, pine tar and guard bars fine. A thin pale broken line where the bill meets the shell shows more than on
  a shiny helmet, which has a fainter one there. Not seen: one player different from the team, night games, women with the two-flap helmet.

## Zones, sizes, base maps (v1 items)
| Item | Mask files (`Player_`... unless noted) | Size | Base maps (same folder) |
|---|---|---|---|
| Chest protector | `CatchersGear_ChestProtector_Col1/2/3_MSK` | 512 | `_ALB _AO _NRM _RGH _MTL` (512) |
| Shin guards | `CatchersGear_ShinGuard_Col1/2/3_MSK` (Col3 is empty/black except a stray strip) | 256 | `_ALB _AO _NRM _RGH` 256, `_MTL` 4x4 |
| Elbow guard | `ElbowGuard_Col1_MSK` | 256 | `_ALB _AO _NRM _RGH` |
| Ankle guard | `AnkleGuard_Col1_MSK` | 256 | `_ALB _AO _NRM _RGH` |
| Batting glove 01-06 | `Male_Arm_BattingGlove_NN_MSK` (Main), `..._Fabric_MSK`, `..._Leather_MSK` and the same with `Female_` | 1024 | per sex `_NRM _RGH` only (no ALB: skin comes from `Player_<Sex>_Arm_ALB`) |
| Cleats HighCut 01-03, LowCut 01-02, MidCut 01-03 | `Cleats_<Cut>_NN_Leather/Laces/Sole_MSK` | 512 | `_ALB _AO _NRM _RGH` |
| Bat paint 01-06 | `Props/maps/Bat_PaintStyle_NN_MSK` (one zone) | 1024 | shared `Bat_Paint_NRM`, `Bat_Paint_RGH` |
| Bat stripe 01-02 | `Bat_Stripe_NN_MSK` (one thin band) | 1024 | none |
| Bat grip 01-02 | `Bat_HandleTape_NN_MSK` | 1024 | `Bat_HandleTape_NN_ALB/NRM/RGH` |

- 🔬 Cleats have no HighCut_04/LowCut_03; every cut has the three zones Leather, Laces, Sole.
- 🔬 Batting glove 06: RGH is only 8x8 (flat), so there is nothing to flatten for roughness.

## Male and female batting gloves share a UV layout
- 🔬 For gloves 01-06 and all three zones, the male and female mask files are the same size and **pixel-identical**
  (coincidence 100%; only glove 06 Fabric differs, in a 3x4-pixel spot). One guide serves both sexes, a pack writes the
  same zone image into both files.
- 🔬 The Main mask (the whole glove outline) is the same on all six styles; only Fabric/Leather differ.

## Do the base maps carry the old pattern?
- 🔬 **Chest/shin/elbow/ankle guards:** the panels and ribs are geometry, shared by every colour; ALB/AO/NRM/RGH
  show the same seams as the masks (panel edges, stitching, grid ribs), which is the intended look. A new paint
  inside the same zones lines up; the bake is part of the shape, so **no flattening needed** (RGH shows worn patches,
  fine).
- 🔬 **Batting gloves:** NRM and RGH carry the style pattern: glove 02 hatching, 03 knuckle zig-zag, 05 flowers
  (also in the Fabric mask), 06 skull. **Flatten NRM (128,128,255) and RGH (mid grey) of the sex pair for styles
  you repaint (2-6; 01 has stitched panels too)**; the masks themselves carry the pattern.
- 🔬 **Cleats:** NRM/RGH/ALB carry laces holes, studs, stitched panels and a faint knit/snake texture (LowCut 02, MidCut 02
  RGH shows scale/weave). Seams that follow the mask zones are fine; repainting zone borders needs the
  base maps flattened.
- 🔬 **Bat paint:** NRM is flat; RGH shows the paint footprint of the bat (shared by all styles), no per-style
  pattern: **nothing to flatten**. Bat grip ALB has baked dirt/tape wear; NRM a little tape edge.

## Orientation (upright vs flipped)
Offline, from the 3D models' texture coordinates (2026-12-11, `tools/smb4/gearuv.py`, regression tests
`gear_uv_orientation` + `gear_orientation_rules`). The in-game arrow look (Task 9 step 3) stayed inconclusive and was
not repeated, so everything here is 🔬, not ✅.
- 🔬 **Method.** Body gear UVs are the second type-7 vertex block (half2, set 0; the first is the normal, the next
  the tangent), static props (bat, ball) keep their data at the end of the cluster. Frame: up = +z, the player
  faces -y (eyes of the head mesh sit at -y; cleat toes too), the character's Left is +x. Image row = v x height
  (row 0 on top): the footprint of the UV islands lines up with the zone masks exported that way and not with
  1-v (the plain "share of the footprint covered" metric is misleading, look at an overlay). Per triangle the gradients of u and v in model space are compared with the world up
  axis and the viewer's right axis (looking at the outer surface), area-weighted.
- 🔬 **Result: every gear image hangs upside down on the model**, like parks: stored image row 0 = bottom of the
  gear. So a design drawn upright must be flipped vertically before it is stored (`stored_flipped` stays True).
- 🔬 **Mirroring.** The character's Right pieces (and the bat and ball) show the vertically flipped image
  unmirrored: stored = flipV(design) reads correctly. The Left pieces (`..._Left`, left leg/shoe/arm) share the
  same texture on mirrored geometry, so they show it mirrored left-right (a pure rotation by 180 degrees of the
  exported image). That is the game's own limit, no storing trick fixes both sides: asymmetric designs (writing,
  logos) read correctly on the Right piece only. `stored_mirrored` is False for every item.
- 🔬 Visual check (private sheet): the front of the chest protector with a test design with TOP/BOTTOM text:
  unflipped -> text upside down; flipped -> upright on the Right variant, mirrored on the Left variant.

| Item (mesh used) | Top of the exported image points toward | Share of area (image top = world up) | Mirrored when stored flipV? |
|---|---|---|---|
| Chest protector front, Male Average (Right/Left variant) | world down | 5% (back plate 17%) | Right no (chirality 1.00), Left yes (0.00) |
| Shin guard front (one mesh, both legs) | world down | 1% (calf side 24%) | right leg no, left leg yes (0/1) |
| Elbow guard (Left/Right mesh), main (+y) face | world down | 1% (the other faces mixed, 28-47%) | Left yes, Right no |
| Ankle guard (Left/Right mesh), front/outer | world down | 3-6% | Left yes, Right no |
| Batting glove (Arm_Left/Right mesh, footprint of glove Main mask) | wrist/forearm (fingers at the bottom): mean direction cos -0.96 to the fingers axis | n/a (fingers are the axis) | Left arm yes, Right arm no |
| Cleats High/Mid/Low (one mesh, both shoes) | world down on the outer sides (5-8%); LowCut_02 outer side only 73% down, see below | 5-8% | one shoe each way (LowCut/HighCut: left shoe mirrored; MidCut_01/Female MidCut_01: swapped) |
| Bat (Props_Bat: x = barrel axis, knob x<0) | knob (v grows knob to barrel: 0.07 to 0.64 at x>1, up to 0.99 at the end cap) | 0% with barrel up | no, same from all four sides (u wraps around) |
| Ball (Props_Ball, no zone mask) | no fixed up (poles are not on a model axis, the ball spins) | n/a | no (chirality 1.00, same as the Right pieces) |

- 🔬 **Bat cross-check:** the exported `Bat_PaintStyle_01_MSK` has the knob at the top and the barrel at the bottom
  (in-game ✅ in November, MODLOG); the mesh says v grows knob -> barrel, so the same rule holds. For a bat design
  drawn "barrel up" the stored image therefore needs the same vertical flip.
- ❓ Cleats LowCut_02: the island of the outer side of the left shoe (uv centre about 0.23/0.46) runs the other
  way (73% of that area has the image top up); a design on that zone may read rotated. Not looked at further.
- ❓ Not confirmed in game: the one in-game look at a debug package was inconclusive and was not repeated.

## Pack format (Texture Tool equipment packs) 🔬
- A pack is an ordinary smb4mm mod (`mod.json` + PNGs), made by `smb4/gear.py` + `smb4/texturetool.py`. For each
  painted item the player gives **one paint picture**: red/green/blue = zone 1/2/3 (black, grey = no colour;
  `zones_from_paint`: zone k = max(0, channel k - the other channels), so anti-aliased edges stay smooth).
- **Keep where unpainted** (2026-12-11 ruling): a paint pixel equal to the guide (the picture the tool wrote out,
  within 2/255 per channel) keeps the game's own mask value in every zone; only pixels that differ from the guide
  (black included) follow the formula. So a player paints only what should change; painting everything one colour
  still makes the whole piece that colour. White paint on the white guide reads as unpainted, so black is the way
  to remove colour. The work picture is compared with `painted_mask`; the window writes it next to the zone images
  (`<item>_painted.png`, pack item key `painted`).
- Each zone image becomes a **zone mask** for every mask file of that zone: scaled to the file's size (Lanczos), stored
  upside down (see Orientation), shipped as a `loose` op with a PNG. smb4mm re-encodes it (BC4) when applying.
- **One guide writes male and female** batting gloves: the masks are pixel-identical (see above), so each zone image
  goes to both files; the guide is the Main outline of the glove.
- A mask file whose new image equals the game's own (within 2/255) gets **no op**, so no game-equal file ships and
  nothing changes in game. If every zone of an item is unchanged the item gives no ops and the tool says "nothing
  changed". Nothing is written to the pack folder before that decision.
- The **ball** has no mask: it is a plain `texture` op on `Ball_ALB` (the player's picture, upside down).
- Preview = the zone images tinted with sample team colours (`gear.SAMPLE`); nothing from the game is in the pack.

## Masked flatten: only under the player's paint 🔬
Items whose normal/roughness maps carry the old pattern (batting gloves 2-6, cleats; list `base_flatten`) get an extra
`loose` op per base map: `edit: [{"fill": [128,128,255] (NRM) or mid grey (RGH), "mask": <png>}]`. The mask is the
**union of the changed zones' paint, limited to painted pixels** (`painted`), widened by 2 px (Lanczos resize, threshold, MaxFilter 5), stored like the other
maps. Why masked, not the whole map: a player who paints only the top half of a glove should keep the original
knuckle pattern, seams and stitching everywhere else; flattening the entire map would erase detail they did not
repaint. Zones left unchanged do not add to the mask, and neither do unpainted pixels that keep the game's values. Test `gear_zones_and_pack` (a top-half paint leaves a normal
map pixel outside the paint unchanged, within BC5 re-encode noise of about 9/255).

## Gotcha: `Image.getbbox()` on RGBA ignores colour 🔬
Pillow's `getbbox()` on an RGBA difference looks at **alpha only** by default, so a picture that differs from the
original only in colour (alpha 255 everywhere) is reported as "no change". `texturetool.differs` calls
`getbbox(alpha_only=False)` so every channel counts. Never use plain `getbbox()` to compare RGBA pictures. Test
`gear_zones_and_pack` (colour-only and transparent cases).

## Test
Package checks (smb4mm `check`, compose on a copy) and the pack tests run in `tests/run.py`
(`gear_zones_and_pack`, `gear_uv_orientation`, `gear_orientation_rules`). Never install a gear pack without a restore.
