# smb4mm: the mod manager (install path for every mod)

`tools/smb4mm.py` (CLI) over `tools/smb4/modmgr.py` (core).
**Status:** 🔬 offline (2026-11-26, build 17068112): the aluminum bat package composes to files byte-identical to the
in-game-tested `BatMod.ps1` pack, and the full enable/compose/disable/update/restore cycle passes on a copy of the
game files (`tests/run.py modmgr`). ✅ **in-game 2026-11-26:** `apply` on the real install → the 13 files equal the
tested pack, the game loads and the main-menu player's bat shows the orange alloy texture; `restore` → all 12 files
original again (sha1 vs the pack's `o\`), the added chunk deleted, no temp files left.

## Window app: `python -I tools/smb4mm_gui.py` 🔬 (2.0: web page window, below)
Same core, for non-technical users: mod list with on/off, load order (Move up/down), Add mod (.zip or folder),
Remove, **Apply changes**, **Restore originals**, a log, and a banner (green when only looks-only mods are installed, red for offline-only ones). Finds the game through Steam
(registry + `libraryfolders.vdf`, any library drive) or a folder the user picks (`settings.json` in the smb4mm home).
Long jobs run in a background thread. Tested 2026-11-26 on a scratch copy of the game files: turn on → Apply →
Restore → all 43 files byte-identical. **Exe:** `tools/build_exe.ps1` → `dist/SMB4ModManager.exe` (30 MB, one file, no Python needed). 🔬 Tested on the
scratch copy: added the bat from a .zip via the file dialog → Apply (13/13 = tested pack) → Restore (43/43 original).
Unsigned: Windows SmartScreen warns on first run (More info → Run anyway).
**v1.1.0 (E1, 2026-11-28)** 🔬 tested on a scratch copy (Stadium01 + localization) with `apple-short`: red "MODS ARE
INSTALLED" bar while any file smb4mm wrote is in place (yellow when original); closing with mods installed asks to
restore (Yes → restore, then close: verified original); `SMB4ModManager.exe --restore` restores with no main window
and reports "Safe to play online" (exit 0, verified original); **Restore shortcut on desktop** makes a `.lnk` to
`--restore`. Exe has an icon (`tools/smb4/icon.py`, drawn in code) and version info (from `VERSION` in
`smb4mm_gui.py`), bundles every `smb4` module and vgmstream (sound edit steps; `vgmstream/COPYING` inside), 40 MB.
Player guide: `tutorials/players.md`.
**v2.0.0 (2026-12-12, branch mod-manager-2.0.0)** 🔬 new window: pywebview (Edge WebView2) showing `tools/ui/mm.html`;
every button is a method of `smb4mm_api.MmApi` (tests `mmapi_*`), the page only draws `state()` (text set as
textContent, test `ui_page_static`). New: search, category filters (`mod_category`/`FILTER_OF`, mod.json
`"category"`), park tags (`mod_parks` + localized park names), overlap rows + Check Compatibility
(`Manager.overlaps` = `plan()` conflicts; plus mods that can't load / other game build), Enable/Disable All, drag
reorder (texture packs always last), Apply & Launch (`steam://run/1487210` only after a finished apply), texture
packs in the list and their window as an in-page dialog. Close rules unchanged (`close_request`). The old Tk window was removed once 2.0 was
accepted (2026-12-12). Page preview without the game: `mm.html?mock` over
`python -m http.server` (`.claude/launch.json` "ui-pages").

## Commands (`python -I tools/smb4mm.py ...`)
| Command | Does |
|---|---|
| `add <folder\|zip>` / `remove <id>` | put a package in / take it out of the library (`%USERPROFILE%\SMB4 Mod Manager\state\mods\`) |
| `enable <id>...` / `disable <id>...` | edit the enabled list; **later in the list wins** a conflict |
| `apply` | make the game match the enabled list (refuses while `supermegabaseball.exe` runs) |
| `build <dir>` | compose + verify into a folder, game untouched (backups are still taken) |
| `restore` | every original back, every added chunk deleted: use before online play |
| `status` / `list` / `check <folder>` | file states / library / validate a package |
| `saves [label\|list]` | snapshot the save folder now / list snapshots (`apply` and `restore` do it automatically) |

Options: `--home <dir>` (or env `SMB4MM_HOME`), `--assets <dir>` (tests use a copy of the game files).

## Package format (`mod.json` + the mod's own PNG/WAV; never game files)
```json
{ "id": "aluminum-bat", "name": "Aluminum bat", "version": "3.0.0", "game_build": "17068112",
  "author": "...", "description": "...",
  "ops": [
    {"op": "texture", "archive": "StaticAssetsStadiumShared", "asset": "assets/characters/baseball/Props/maps/Bat_Wood_ALB.png", "png": "textures/Bat_Wood_ALB.png"},
    {"op": "loose", "path": "characters/baseball/Props/maps/Bat_HandleTape_01_ALB.png.mt.stream", "png": "textures/Bat_HandleTape_01_ALB.png"},
    {"op": "wwise", "bank": "audio/wwise/sb_sfx_foley.bnk", "media": 75067524, "wav": "audio/75067524.wav"},
    {"op": "cluster", "archive": "...", "asset": "assets/...", "file": "x.phyre"},
    {"op": "strings", "path": "localization/localization.en-US.mt", "set": {"StadiumNames/Stadium05": "New name"}} ] }
```
- `texture`: PNG must match the texture's size; it is encoded to the game's format (BC4/BC5/BC7/RGBA8, mips) at apply time.
  `archive` may also be a single-file archive (`Root`: `Root.mt`, no index; 2026-12-16, test `hud_scoreboard_pieces`).
- `loose`: same, for a standalone `.png.mt.stream` file (path relative to `D3D12/assets`).
- `wwise`: 16-bit WAV (mono/stereo) replaces one embedded media id (`wwpatch` rules).
  Sound Tool packs (`made_with` "SMB4 Sound Tool", only `wwise`/`stream` ops) are **sound packs**: they live in the
  pack folder and the Packs window like texture packs (`is_sound_pack`, guide [sound_packs.md](../tutorials/sound_packs.md)).
- `cluster`: whole same-size cluster swap. It carries game-derived bytes: **personal use only, not for shared mods.**
- `strings` 🔬: sets UI text by localization key, any length, through the cluster writer
  (`smb4/localization.py`, `smb4/clusterwrite.py`); `"set": {}` re-packs the file unchanged through our writer.
  Several mods may set strings in the same file; for the same key the later mod wins (reported). Only text in the
  package. Test `modmgr_strings_op` (build/apply/restore on a copy). ✅ loaded in game (B1, 2026-11-26).
- `logo` ⚠ **research only** (refused unless `"research_only": true`): added components crash the game on hover
  (fixed list in the exe; `../limits.md`). Format: `{"op":"logo","name":"My Logo","type":"prop","layers":[{"png":"tex/x.png"}|{"texture":"assets/..."}]}`
  adds a logo-editor component (types mascot/prop/shape/creator) to `TeamLogoComponents.agx` in FrontEndShared; a
  png layer becomes a new texture cluster appended to the archive (`LogoEditorLayer_Mod_<name>_Lnn.png`); optional
  `"team_tint": "TeamColor1"`. Archive rebuild with size changes: `smb4/mtedit.py`. Test `modmgr_logo_op`.
- `game_build` mismatch is only a note: ops name assets, not offsets.
- `"category"` 🔬 (2.0 window, 2026-12-12), optional: one of `Stadium`, `Team`, `Logo`, `Equipment`, `Sound`,
  `Gameplay`, `Texture Pack`, `Debug`, `Other` (`CATEGORIES` in `modmgr.py`). Without it (or with another value) the
  window works it out from the ops (`mod_category`). Test `modmgr_category_rules`.
- `"format"` 🔬 (F2, 2026-11-27): package format version, missing = 1. smb4mm refuses a higher format than it knows
  (`FORMAT` in `modmgr.py`); bump it only for changes an older smb4mm would get wrong.

### Edit steps: build from the player's own original ✅ (F2; in game 2026-11-27: bat wood checkerboard via mask)
`texture` / `loose` take exactly one of `"png"` (your own complete image) or `"edit"`; `wwise` takes `"wav"` or
`"edit"`. Edit steps run at apply time on the original decoded from the player's install, so the mod ships only its own
art and sounds. Engine `tools/smb4/edits.py`; test `modmgr_edit_steps_build_from_original` (result = steps applied to
the original: textures within 0.3/255 after re-encoding, sound PCM exact).
```json
{"op": "loose", "path": "characters/baseball/Props/maps/Bat_HandleTape_01_ALB.png.mt.stream",
 "edit": [{"hsv": {"h": 30, "s": 1.5}}, {"fill": [255, 0, 255], "mask": "masks/left.png"}, {"overlay": "art/logo.png"}]}
{"op": "wwise", "bank": "audio/wwise/sb_sfx_foley.bnk", "media": 75067524,
 "edit": [{"gain_db": -6}, {"lowpass": 3000}, {"mix": "audio/ping.wav", "gain_db": -3, "at": 0.01}]}
```
- Texture steps: `overlay` (PNG, alpha-composited), `multiply` ([r,g,b] or PNG), `hsv` ({h degrees, s, v factors}),
  `levels` ({gain, offset}), `fill` ([r,g,b(,a)]); any step may add `"mask": "x.png"` (greyscale, white = full effect).
  Every PNG must have the texture's size (`phyretex.py export` shows it).
  ⚠ Some textures are near-grey and coloured by the game per player/team (bat wood: saturation 0.06, tinted by the
  bat finish), so hue/saturation edits barely show; luminance changes (fill/levels/overlay) do.
- Sound steps: `gain_db`, `lowpass` / `highpass` (Hz, one-pole), `mix` (WAV resampled + channel-matched, optional
  `gain_db`, `at` seconds). Decoding the original needs vgmstream (`ext/vgmstream/bin` or `SMB4_VGMSTREAM`).

### `fence`: move a park's outfield fence ✅ (F3, in game 2026-11-27, Apple Field)
```json
{"op": "fence", "stadium": "Stadium01", "distances_ft": {"left": 300, "center": 370, "right": 300}}
{"op": "fence", "stadium": "Stadium05", "scale": 0.9}
```
Built at apply time from the player's own park (`tools/smb4/stadium.py`): home-run line, foul poles, padded walls and
the visible wall pieces on the line move together (physics + physics duplicate + visual cluster, same sizes). Anchors:
right line 0.5°, center 45°, left line 89.5°, linear between; distances land within 0.5 ft (auto-corrected).
- Works on all 23 parks for physics (offline survey). The **visible wall** follows over ≥ 76% of the outfield in 20
  parks; parks **02 (24%), 04 (53%), 07 (60%)** are refused unless `"allow_partial_visuals": true` (their walls are
  built differently, likely taller than the 7.5 m band). Under 300 ft smb4mm notes that outfielders may stand behind
  the wall (compiled depth, `../limits.md`). There is no park 24 (no files).
- **`profile_ft`: a whole outline** ✅ (P1, 2026-12-02; loads and plays in game at Motor Yard; RF/right-center wall clips into the old bleachers there, expected until the stands are replaced; ball-off-wall not tested yet): `{"op": "fence", "stadium": "Stadium05",
  "profile_ft": [[0, 302], [5, 380], ..., [90, 310]]}`, degrees from the right-field line (0) to the left-field line (90),
  any number of points, linear between them. The home-run shape is a few vertical columns joined by flat panels
  (Motor Yard: 7 columns, 4 free between the poles), so its columns are **re-placed** at the angles where straight
  panels follow the outline best (same vertex count and order; the pole columns stay); walls (physics and visible) are
  then moved onto that fitted line, so the wall you see and the home-run line agree. smb4mm reports how close it got
  (a real-park outline traced onto Motor Yard: within 11 ft). Test `fence_profile_outline`. Wall heights: `wall_ft`.
- **`wall_ft`: wall heights** 🔬 (P2, 2026-12-02; not yet in game): add `"wall_ft": [{"from": 54, "to": 90,
  "height": 37}]` to a fence op (any target). Inside each range (degrees from the RF line) the padded wall physics and
  the visible wall pieces on the fence line are scaled up (or down) from the park's own wall top (Motor Yard LF:
  3.2 m) to the new height; textures stretch with them. The home-run trigger's low edge goes to the new height minus
  the park's own gap (Motor Yard: 0.52 m); a range end in the field gets two home-run columns (at the end and 1 deg
  inside) so the trigger steps up there instead of sloping. With `profile_ft` every home-run column now takes the
  park's own low edge at its new angle (6.6 m in Motor Yard's RF, 2.7 m elsewhere), flattened to a 0.25 m band.
  🔬 (2026-12-04, F2): **ranges that meet share one column** (Motor Yard's line has only 5 movable columns: three
  separate ranges would need 6; smb4mm then stops with "too few ... columns" instead of building a broken line).
  Each range is scaled from the park's **own wall height at each angle** (Motor Yard 0-35 deg: 3.2 m padded wall with
  a 7.26 m ad panel), and the trigger's low edge sits at most 0.6 m under the new top (never above it). Heights
  6-60 ft. Example: `[{"from": 0, "to": 35, "height": 6}, {"from": 35, "to": 49, "height": 17}, {"from": 49,
  "to": 90, "height": 37}]` (Fenway: bullpens/RF, centre field, Monster).
- Not moved: the visible foul poles (not found in the park models), painted distance numbers on the wall (texture).
- Tests `fence_edit_matches_proven_motor_yard` (visual byte-identical to the 2026-11-25 in-game edit),
  `modmgr_fence_op` (copy of Stadium05: distances, duplicate, restore).

### `logo_slot`: your logo in a creator slot 🔬 (F3, 2026-11-27)
`{"op": "logo_slot", "slot": 1, "png": "my_logo.png", "pad": 0.04}` (slot 1-13). Any PNG: trimmed, fitted (aspect
kept, `pad` margin), centred and flipped (logo layers are stored upside down) into
`CreatorLogosNNN_L01` in FrontEndShared: the route proven in game on 2026-11-24 (`tools/logoimport.py`), now as an op.
Pick it in the logo editor's creator logos. Test `modmgr_logo_slot_op`.

### `logo_component`: your logo, pickable in the logo editor ✅ (in game 2026-11-28)
`{"op": "logo_component", "component": "Pixel Shades", "png": "logos/01.png", "label": "XBL", "tint": "none", "pad": 0.04}`.
Replaces the art of one existing **Mascot, Prop or Shape** (names: `python -I tools/smb4logo.py list`; case doesn't
matter; creator logos are refused, use `logo_slot`). The component's first layer gets the PNG (trimmed, fitted,
centred, flipped as for `logo_slot`), its other layers (team colour 3, outline) become fully transparent, and with
`tint` `"none"` (default) the first layer's default team tint is switched off in `TeamLogoComponents.agx` (cluster
writer rewrite), so the editor shows the art in its own colours. `"team"` keeps the tint (art multiplied by team
colour 1: for one-colour logos). Adding components crashes the game (`../limits.md`), replacing doesn't.
- **Don't use `png` with `tint` `"none"` in new mods** ✅ (in game 2026-12-29): a logo placed that way is saved without a colour. While the
  mod is in the game all is well, but once it is out (turned off, *Restore originals*) the piece shows the game's own art and opening
  **Edit Team Logos** for that team crashes the game. Putting the mod back in (Apply) makes the team editable again.
  For own colours use `layers` with the art in the untinted (kept) layer and `null` for the colour layers, e.g. Toilet:
  `"layers": [null, "logos/01.png"]`, Birthday Cake: `[null, null, "logos/01.png"]`. The Logo Tool and `smb4logo.py` do this since
  2026-12-29 (`logotool.make_package`) and refuse pieces with colour layers only (Pixel Shades, 232 of the 233 Shapes) for own colours.
  In game ✅ 2026-12-29 with Toilet and Birthday Cake: true colours, one colour row per tinted layer saved, editor opens with the mod in and out.
  Old packs are still applied as before on purpose: with the tint back on, logos already saved without a colour would crash with the mod in.
- **Game colours** instead of `png`: `"layers": ["logos/01_colour1.png", "logos/01_colour2.png", "logos/01_keep.png"]`, one
  upright square picture per piece layer (resized and flipped by smb4mm; `null` = empty layer). The piece's tints
  stay as the game made them, so the logo editor colours layer 1 and layer 2 like any built-in piece (Colour 1 /
  Colour 2: team colour or any colour; save `t_team_logo_attributes` colorKey 74 / 75) and draws the untinted
  layer (the outline) as it is. Colour layers are white/grey masks (shading kept); the kept layer is in colour.
  The Logo Tool / `smb4logo.py --game-colours` split a PNG this way (`logotool.palette/default_areas/split_layers`).
  Layer roles: 125 Mascots + 26 Props + 0 Shapes have Colour 1 + Colour 2 + kept outline; 17 Mascots + 37 Props have
  Colour 1 + outline; 224 Shapes have Colour 1 only; 8 Shapes Colour 1 + Colour 2.
- `label` (optional, 1-40 characters): the name the game shows for the piece. smb4mm adds a `strings` change per
  game language (`localization.*.mt`) for its text key `LogoEditor/LogoComponent/<Mascot|Prop|Shape>/<name>`
  (found in the player's own file; 'Baloon' uses key 'Balloon'; a piece without a key is refused).
- In game ✅ (2026-11-28): both replaced Props show the art in the Props picker; picking Pixel Shades (tint none)
  adds a true-colour layer, Toilet (tint team) comes out multiplied by the Moose's dark team colour. No crash.
- Every team using the component shows the new art while the mod is on; saved logos keep the component name.
- Tools: the **SMB4 Logo Tool** app `tools/smb4logo_app.py` (in `SMB4ModManager.exe` since 2.2.0, `--logo` alone;
  picture picker of the player's own pieces, rename, saves folder + .zip, can add to the mod manager) and the CLI
  `tools/smb4logo.py` (`list`, `preview`, `new <name> <png>=<piece>=<new name> ... --zip --add`); both via
  `smb4/logotool.py`. No limit on logos per mod. Test `modmgr_logo_component_op`.

### `stream`: replace or edit a streamed sound ✅ (F3b, in game 2026-11-28)
`{"op": "stream", "media": 650896689, "wav": "my_sound.wav"}` or `"edit": [...]` (sound steps, run on the decoded
original). Streamed sounds are the loose `audio/wwise/<id>.wem` files (38,932: announcer, crowd, player voices, umpire,
Japanese, music, longer UI sounds). smb4mm writes our PCM `.wem` and points every bank source that streams that id
(Sound or MusicTrack, found automatically across all 14 banks) at PCM; other bank bytes stay identical.
- **Music tracks** (MusicTrack sources) play their clip for the original's length, so smb4mm fits your sound to it
  (pads with silence or cuts) and says so.
- **Prefetched** sounds (6; their start is stored in the bank) are refused for now.
- **Random picks:** the title plays a random choice of tick sounds and the menu a random music track; to hear yours
  for sure, replace all candidates (`smb4assets.py find` / the C1 add-on log shows which ids open).
- In game: 23 title ticks → 2 kHz 0.4 s tone, 4 music tracks → 1 kHz pulses; the game-audio recording shows all 7
  ticks that played (0.4 s each, at the exact times the add-on log shows them opening) and the UI music track's
  0.3/0.2 s pulses. Test `modmgr_stream_op`.

### `mesh` + `mesh_bounds`: new geometry for a park mesh ✅ (2026-11-30; loads in game 2026-12-01, jumbotron V1/V2; needs smb4mm 1.5.0+)
```json
{"op": "mesh", "archive": "Stadium05", "asset": "assets/scenes/baseball/Stadium05/export/Stadium05.DAE",
 "mesh": "JumbotronBigSurface", "obj": "geo/shape.obj", "grow_bounds": true}
{"op": "mesh_bounds", "archive": "Stadium05A", "asset": "assets/LevelEditor/baseball/Levels/Stadium05A.plv",
 "mesh": "JumbotronBigSurface", "obj": "geo/shape.obj"}
```
`mesh`: the mod's own OBJ (world metres, our export convention: Y up, `v x z -y`; faces counter-clockwise seen from
outside; optional `vt`/`vn`) replaces one park mesh's geometry, **any vertex/index count** (u16 indices: up to
65,535 vertices). Built at apply time from the player's own `StadiumNN.DAE` by `tools/smb4/stadiumvis.py`
(format: [../knowledge-base/formats/stadium_visual.md](../knowledge-base/formats/stadium_visual.md)): the mesh keeps its material and streams; normals
from `vn` (else smooth from the faces), material UVs from `vt` (else a 4 m planar projection), tangents from the UVs,
**baked-lighting UVs (lightmap/AO and Enlighten sets) sampled from the closest point of the original mesh** facing the
same way. The vertex/index blocks grow or shrink in the GPU buffers and every later offset shifts; no object is added,
so instance lists and fixup tables stay identical. Single-segment, single-instance meshes only for now.
- `"same_size": true`: keep every count (padding with degenerate vertices/triangles); the cluster keeps its size.
- **Culling box:** each mesh instance has local bounds, in the park cluster AND a copy in every level
  (`StadiumNNA/B/C` archives, `Levels/StadiumNNx.plv`). A shape that leaves the box is refused unless
  `"grow_bounds": true` (grows the park cluster's box); then add one `mesh_bounds` op per level archive (same-size
  edit of that level: box = union of old and new). Without them the shape may vanish when the old box is off screen.
- The OBJ is the mod's own geometry, so the package is shareable; `smb4mm check` refuses an OBJ whose vertices are
  mostly the original mesh's (>= 50% within 1 mm). Tests `stadium_visual_mesh_graph_and_replace`, `modmgr_mesh_op`.
- **Baked lighting (2026-12-01, offline 🔬):** `"max_edge"` (metres, default = 1/24 of the shape's box diagonal
  within 0.25-2 m; `0` = off; ignored with `same_size`) splits longer edges first; `"bake"`: `"chart"` (default:
  each triangle borrows from one chart of the original's lightmap, skipping AO-dark parts) or `"vertex"` (the T3
  rule that banded big faces). Details: [../knowledge-base/formats/stadium_visual.md](../knowledge-base/formats/stadium_visual.md). Test
  `stadium_visual_lighting_fix`. Older smb4mm builds ignore both keys (they build the T3 rule).
- **`"gi_uv": "flat"` (2026-12-05; ✅ in game 2026-12-05; smb4mm 1.6.0+):** the Enlighten GI set (ST 5 in Stadium05) is
  otherwise sampled per vertex from the template like the other baked sets, so a long face of a NEW shape can span a
  wide stretch of the template's GI atlas and show sawtooth colour streaks (lab-fenway-stands 0.1.0: red streaks
  on the grandstand end walls, red flat faces; the red itself is a guess ❓: Motor Yard's red-seat bounce in the
  precomputed GI). `"flat"` gives every vertex of the mesh ONE GI UV: the centre of the template's highest big
  up-facing triangle (open sky, least bounce colour). The material and lightmap sets are unchanged. Default
  `"sample"`. Mesh op only. Test `mesh_gi_uv_flat`. Older smb4mm builds ignore the key.
- **Mesh already edited by an earlier mod (2026-12-03, offline 🔬):** the `mesh` op always borrows its baked lighting
  from the game's ORIGINAL copy of that mesh (the one the lightmap was baked for), not from earlier edits. So a
  template mod can hide a mesh (`mesh_hide`) and a later mod can still fill it with new geometry. (Before, the later
  mod sampled the hidden 1 mm triangle and every triangle became its own chart: 237k vertices, refused.) Test
  `mesh_hide_and_segment`.
- Lab packages: `mods/packages/lab-jumbotron-v1` (pyramid, same size) and `-v2` (ball, grown) pin the T3 rule
  (`"max_edge": 0, "bake": "vertex"`, = the bytes tested in game); `-v1fix` = the pyramid with the fix; generator
  `mods/packages/make_lab_jumbotron.py`. `mods/packages/lab-t4-statue-ball` (Motor Yard statue -> Blender-made
  baseball on a plinth), generator `mods/packages/make_lab_t4.py`.

### `mesh` `"segment"` + `mesh_hide`: any piece of a park mesh ✅ (P3a, 2026-12-02; in game 2026-12-04: a whole park emptied) (needs smb4mm 1.6.0+)
```json
{"op": "mesh", "archive": "Stadium05", "asset": "assets/scenes/baseball/Stadium05/export/Stadium05.DAE",
 "mesh": "StairsLower_StairsLowerR004", "segment": 1, "obj": "geo/stairs.obj", "grow_bounds": true}
{"op": "mesh_hide", "archive": "Stadium05", "asset": "assets/scenes/baseball/Stadium05/export/Stadium05.DAE",
 "mesh": "Railings_RailingsR005"}
```
- A mesh with several segments (material pieces) needs `"segment"` (0-based) in the `mesh` op; the other segments
  keep their geometry. `mesh_hide` turns the mesh (or `"segment": [..]`) into one 1 mm triangle per segment at its
  culling box corner: nothing is removed, so instance lists and fixups stay identical. Runs after `fence` edits on the
  same cluster. Not hidden: the mesh's collision (physics clusters) and anything placed by other data (crowd).
- ✅ Gotcha (in game 2026-12-03): light beams and flares (PBR_Floodlight-style shaders: StreetlightBeams,
  FloodLightsBeams*, RoofFlares, CityFlares) build their shape in the vertex shader, so the 1 mm triangle still drew a
  floating beam. 🔬 Hide those with `mesh_cut` and a region holding everything (`{"z": [-10000, 10000]}`): it leaves
  one degenerate (0,0,0) triangle, zero area whatever the shader does.
- Test `mesh_hide_and_segment`.

### `physics_shape`: replace or remove one collision shape (P3b, 2026-12-02; remove ✅ in game 2026-12-04; new triangles load, bounces not yet watched 🔬) (needs smb4mm 1.6.0+)
```json
{"op": "physics_shape", "stadium": "Stadium05", "shape": "P_StandSeatingOutfield01_P_StandSeatingOutfield004", "obj": "geo/collision.obj"}
{"op": "physics_shape", "stadium": "Stadium05", "shape": "P_RailingsR3_P_RailingsR004", "hide": true}
```
- In the park's physics and its duplicate, in place (same cluster size; names from `phyrephys.py info`). `obj`: our
  OBJ convention, world metres; it must fit the shape's vertex and triangle counts (unused ones become copies of the
  first vertex/triangle). `hide`: the shape keeps its geometry 500 m under the park (no degenerate triangles).
  Runs after `fence` edits. Moving vertices is proven in game (fence); rewriting triangles in place is not yet.
- Blender side: `park_blockout.py` adds `Stands_<name>_Collision` (front wall + one ramp, 45 samples = 135 vertices,
  176 triangles); `tools/blender/export_park_pieces.py` writes any blockout objects as OBJs for `mesh`/`physics_shape`.
- `mesh_bounds` ops for the same mesh with different OBJs (one per segment) all apply (boxes only grow).
- Test `physics_shape_replace_and_hide`.

### `mesh_cut` + `physics_shape` `"cut"`: remove part of a big mesh or shape ✅ (P3b, 2026-12-02; in game 2026-12-04) (needs smb4mm 1.6.0+)
```json
{"op": "mesh_cut", "archive": "Stadium05", "asset": "assets/scenes/baseball/Stadium05/export/Stadium05.DAE",
 "mesh": "StadiumShellGeo", "region": {"angles": [0.5, 40], "r": [100, 170]}}
{"op": "physics_shape", "stadium": "Stadium05", "shape": "P_Structure", "cut": {"angles": [0.5, 40], "r": [100, 170]}}
```
- Region: any of `angles` (game degrees, 0 = RF line), `r` (metres from home), `z` (metres). Triangles whose centre
  is inside are removed, computed at apply time from the player's own files (nothing of the game ships in the mod).
  Visual: only the index block shrinks (vertices stay; optional `"segment": [..]`). Collision: cut triangles become
  copies of a kept one (same size). For park-wide meshes like the stadium shell that can't be hidden whole.
- Prefab clusters work with `mesh_hide`/`mesh` too, e.g. `assets/scenes/baseball/Stadium05/export/prefabs/Stadium05_Jumbotron.DAE`
  mesh `Jumbotron`. Test `mesh_and_physics_cut`.
- Skinned prefab props (Motor Yard's cars: `SkinnableVertex`, `SkinIndices`) work with `mesh_cut` only (`mesh_hide`
  rebuilds the vertex streams, which has no writer for skin data). Test `cut_skinned_prefab_car`.

### `crowd`: remove and place the park's fans ✅ (P3d, 2026-12-03; in game the same day) (needs smb4mm 1.6.0+)
```json
{"op": "crowd", "stadium": "Stadium05", "remove": "all"}
{"op": "crowd", "stadium": "Stadium05", "remove": {"angles": [-45, 60], "r": [45, 200]}, "seats": "crowd/seats.json"}
```
- The crowd = the Seat list in `StadiumNNExtras.agx` ([../knowledge-base/formats/stadium_crowd.md](../knowledge-base/formats/stadium_crowd.md)).
  `remove`: `"all"` or a region (as `mesh_cut`); those seats are parked 500 m under the park. `seats`: the mod's
  own seat spots, JSON `{"seats": [[x, y, z, back_x, back_y], ...]}` or CSV rows (game frame, z = tread height,
  back = away from the field); they take parked slots, so a mod can only add as many as are free (the park's own
  count in all). Every crowd op runs, in load order (a template can remove all, a later mod fills its stands).
  Same size; light-cull cubes rebuilt.
- Seats from Blender: `park_blockout.py` writes `<blend>_seats.json`. Test `crowd_seats_decode_and_edit`.

- `"capacity": N` 🔬 (2026-12-04, offline only): raise the park's seat count to N first (new slots parked; optional
  `"cubes"`, default one light-cull cube per 20 new seats). The game's own parks go up to 19,980 seats.

### `mesh_add`: a brand-new mesh, level instance or collision shape ✅ (2026-12-04; new walls, dugouts and stands drawn in game day/evening/night 2026-12-05/06) (needs smb4mm 1.6.0+)
```json
{"op": "mesh_add", "archive": "Stadium05", "asset": "assets/scenes/baseball/Stadium05/export/Stadium05.DAE",
 "template": "WallHigh_02", "mesh": "Fenway_PoleL"}
{"op": "mesh_add", "archive": "Stadium05A", "asset": "assets/LevelEditor/baseball/Levels/Stadium05A.plv",
 "template": "WallHigh_02", "mesh": "Fenway_PoleL", "albedo": "metaltech/media/maps/stubs/White_ALB.png"}
{"op": "mesh_add", "archive": "Stadium05", "asset": "assets/scenes/baseball/Stadium05/export/Stadium05_Physics.DAE",
 "template": "P_FieldWallPadded02", "mesh": "P_FenwayPole"}
```
- Park `.DAE`: a copy of the template's mesh with its own instance and GPU data, under the new name; reshape it with
  a `mesh` op (and `mesh_hide` for the template's other segments). Level `.plv` (each of A/B/C): the level's
  instance of the new mesh; `"albedo"` gives it its own material whose albedo is that texture asset (the `_ALB.png`
  slot; a material without one, e.g. a transparent decal like `HomeBaseDecal`, gets its `_ALBA.png` slot swapped
  🔬 2026-12-18); add `mesh_bounds` for its culling box.
- Fixed 2026-12-18 🔬: with a template of two or more materials whose second parameter buffer lies before the first
  (Motor Yard's `WallHigh_02` in `Stadium05B/C.plv`, evening/night), `"albedo"` also re-painted the TEMPLATE's
  second material (concrete cap) and left the copy's; packages built before then carry that in levels B/C. Physics: a new plain collision shape (list both `_Physics.DAE` and
  `_Physics_Duplicate.DAE`); a role (home run, foul pole, grass) needs the role's own name and shape.
- Runs before every other op of the archive. Library `smb4/clustergraph.py`.
  Tests `clustergraph_new_mesh_instance_shape`,
  `modmgr_new_rebuild_ops_validate`.

### `texture_add`: a brand-new texture in an archive ✅ (2026-12-18, in game ST1: Motor Yard day/evening/night)
```json
{"op": "texture_add", "archive": "Stadium05", "asset": "assets/maps/stadiums/_Mods/MySticker_ALBA.png",
 "template": "assets/maps/stadiums/Transparent/Transparent_HomeBase02_ALBA.png", "png": "tex/sticker.png"}
```
- Appends a NEW texture cluster to the archive: a copy of `template` (a texture of that archive) renamed to `asset`,
  with the mod's PNG encoded in the template's format and mip count. The PNG must be the template's size (stretch
  it: the mesh's UVs set the shape). `asset` must not exist yet. Give it to a new mesh with `mesh_add` `"albedo"`.
- Use: stickers (one picture in one spot, no tiling) = `texture_add` + `mesh_add` (park + each level, with
  `"albedo"`) + `mesh` (a flat quad with `vt` 0..1; vt v = 0 is the picture's top row) + `mesh_bounds`.
  smb4mm `check` compares the PNG with the template (no copies).
- Whether the game draws a texture cluster appended to a PARK archive is not proven yet (FrontEndShared ✅).
- Library `smb4/logoagx.py` `texture_cluster`, test `sticker_texture_add_and_level_albedo`.
- **Lit like the surface under it** 🔬 (2026-12-18, ST2; not yet in game): `"light_from": "<mesh>"` on `mesh_add`
  (park `.DAE` and each level) and on the `mesh` op, e.g. `"light_from": "FieldGrass"` for a grass sticker. `mesh_add`
  copies that mesh's instance lightmap id, Enlighten system id and atlas offsets onto the new instance and, in a
  level, its Enlighten GI maps (`..._GIMap000/001` slots of the new material); the `mesh` op samples the baked UV
  sets (ST 2 lightmap, ST 5 GI) from that mesh's surface at the same world positions (u, v only; the template's
  other components stay). `mesh_add` `"plain": true` (levels) swaps the template's `_NRM/_RGH/_AO.png` detail maps
  for the flat stubs, so only the picture shows. Why: the decal template `HomeBaseDecal` shares FieldGrass's
  lightmap 0 (2048²) but its 4 vertices hold home plate's texels, so 0.1.0's stickers kept home-plate light;
  FieldGrass's ST 2 is planar (u = 0.007966 x + 0.1512, v = 0.00799 y + 0.1523, residual < 4e-4), so sampled
  stickers read exactly the grass's texels (05C BakedDirect at sticker B 0.0003 = the grass; 0.1.0 had 0.022).
  `WallHigh_02`'s panel normal map (strong row structure in its green channel) is the ❓ likely cause of 0.1.0's
  faint horizontal lines on wall sticker C (its lightmap UVs already matched the wall). Test
  `sticker_light_from_surface`.
- **Matte / painted on the grass** 🔬 (2026-12-18, ST3; not yet in game): level `mesh_add` `"maps": {"_RGH.png":
  "<texture>"}` gives the new material its own detail map (slots `_MTL/_RGH/_NRM/_AO/_EM.png`; after `plain`), and
  `"shader": "assets/shaders2/PBR_Lightmapped_AT.fx"` its own effect (the PMaterial and its parameter buffer both
  point at it; only the PBR_Lightmapped family, not `_ME`: one 500-byte layout). Imports the level lacks are added.
  Why: the decal shader `PBR_Lightmapped_AL_SM` has NO gloss/specular number: its tweakables are AlphaThreshold (+440,
  0.5), EmissiveBoost (+444), MaterialColour (+448 RGBA) and the tonemap curve (+464..492), the same in every
  PBR_Lightmapped material of Motor Yard (chalk included: ChalkAboveGrass/ChalkSplotches use the same shader, only
  a 0.97 grey tint differs); roughness comes only from the RoughnessMap slot (`Neutral_RGH` stub for the decals).
  RGH textures store roughness (glass 37-56, concrete ~240 of 255), so a white map = fully rough (matte). Draw
  states (effect passes): `_AL_SM` and `PBR_FieldGrass` blend (src-alpha / inv-src-alpha) and test but do NOT write depth; `_AT` (alpha test)
  and `_AC` (alpha to coverage) are opaque and write depth; parameter layout and vertex streams of `_AT` = `_AL_SM`.
  So a blended sticker's height between the grass shells (0.015/0.03/0.045/0.06) alone should not change what
  covers what (whole-object order); an `_AT` sticker below a shell is drawn first and the shells above it blend over
  it (grass on the paint). Motor Yard's own `ChalkSplotches` sit at z 0.02, `ChalkAboveGrass` at 0.08.
  Test `sticker_matte_and_opaque_shader`.
- **Per-level tint** 🔬 (2026-12-18, ST4; not yet in game): level `mesh_add` `"tint": [r, g, b]` (0..4) writes the
  new material's MaterialColour (+448 of the 500-byte PBR_Lightmapped buffer; the game's chalk uses 0.9725 grey) in
  that level only, so a sticker can be darkened in one time of day. Why: at Motor Yard the 1B-side foul grass
  (stickers 1/2/3 of 0.3.0) is in the 1B stands' baked shadow in day AND evening (BakedDirect 05A ~0.03, 05C ~0.0005;
  shallow CF 0.56 / 0.0003), and in that shade the decal shader brightens day -> evening while PBR_FieldGrass (and
  the dirt) darken: the game's own coach's-box chalk 156/165/168 -> 178/176/172 next to grass 71/73/35 -> 52/53/37
  (stickers alike; normals straight up, material values = the chalk's, same tonemap values in every level).
  Calibrated evening tint for that spot ≈ (0.37, 0.43, 1.0) (grass ratio / sticker ratio in linear light from the
  shots); a sticker in day sun and evening shade (B) needs none, so a tint is per spot. Test `sticker_level_tint`.
- **Field-material sticker** 🔬 (ST4; not yet in game): `mesh_add` template `FieldDirt` + `"albedo"` puts the picture
  in `PBR_FieldDirt`'s AlbedoMult slot (`_Detroit/FieldDirt/AlbedoMult_ALBA.png`, the field-wide colour multiplier;
  other slots: TLut/TInput `.hdr` BC6 pairs for two dirt layers = the dirt grain, `Dirt_MSK2`, GI maps).
  `PBR_FieldDirt` is opaque (no blend, writes depth), so the mesh must be the outline; the dirt grain multiplies the
  picture. `PBR_FieldGrass` has no picture slot (grass detail maps, `GrassBlend_MSK4`, shell parameters), so it
  cannot draw one.
- **Texture Tool stickers** 🔬 (2026-12-18, ST Task 3; not yet in game): `smb4/stickers.py` `sticker_ops(pack_id, park,
  records, out_dir, assets)` writes a pack's sticker ops in the order proven by `lab-sticker-peril` (built side by
  side with it, the quads, baked UVs, lighting ids and level slots come out the same: test `sticker_ops_match_lab`):
  per park one `texture_add` of an all-white matte map (`_Mods/<packid>_Matte_RGH.png`, copy of
  `Glass_WindowsSurface_RGH` or another BC4 roughness map of the park), then per field sticker `texture_add`
  (`_Mods/<packid>_<n>_ALBA.png`, copy of the park's own HomeBaseDecal picture: `Transparent_HomeBase01_ALBA` at
  Peril Point, `..02..` at Motor Yard), `mesh_add` + `mesh` (`<packid>_Sticker<n>`, `-` becomes `_`; template
  `HomeBaseDecal`, `light_from` `FieldGrass`, quad 3 cm above the top grass shell, `max_edge` 1, `bake` chart),
  `mesh_hide` of the template's other segments (none so far) and per level `mesh_add` (`albedo`, `plain`, matte
  `maps`, `light_from`, a grey `tint` when `tint_for` asks) + `mesh_bounds`. At most 16 stickers per park per pack.
  Level kinds from each level's PLight 0: no light or a light straight overhead = night, the highest sun = day,
  the rest evening (05A/21A day, 05B/21B night, 05C/21C evening; other parks unchecked). `tint_for(day, level,
  kind)`: evening 0.35 where the FieldGrass BakedDirect at the spot is below 0.1 in the day level (ST4's shade ->
  shade case), else 1.0 (to be calibrated in game). Baked light read from the level's BakedDirect at the grass's
  planar lightmap UVs (atlas offsets taken as identity). Test `sticker_tint_rule`, `sticker_two_packs_apply`.
  Every sticker reader takes `index` (`stickers.original_index(assets)`: smb4mm's backup of each `.mt.index` while
  a mod it applied is installed; smb4mm keeps the original chunks in the game folder, only the index is replaced),
  so field and wall stickers are placed on the stock park even with a stadium mod applied; the matte fallback skips
  `_Mods/` pictures. Test `sticker_reads_originals_while_modded`.
- **Stickers left out** 🔬 (2026-12-18): stickers are made for the parks as the game ships them. At apply, a sticker
  whose template or `light_from` piece (park `.DAE`) another op changes (`mesh`, `mesh_hide`, `mesh_cut`,
  `mesh_place`, `lightmap`, or a `cluster` op on that file) is left out with a log line naming the park and the
  piece ("pk: sticker pk_Sticker1 at Stadium21 left out: HomeBaseDecal is changed by cutter ..."); its picture goes
  too, every other op still applies. Test `sticker_missing_template_refused`.

### `sticker_wall`: a picture on one spot of an outfield-wall panel 🔬 (2026-12-18; not yet in game)
```json
{"op": "sticker_wall", "stadium": "Stadium05", "mesh": "my_pack_Sticker3",
 "texture": "assets/maps/stadiums/_Detroit/Detroit_FieldWall01_ALB.png", "panel": "B1", "place": 0, "spot": 1,
 "picture": "tex/my-pack_3.png"}
```
- The Texture Tool's "Only this spot": the pack stores a reference, never wall positions. At apply smb4mm reads the
  park from the player's ORIGINAL archives (its backups while a mod is installed), takes place `place` of the wall
  picture (Texture Tool 3D view order, `park3d.places`), clips its triangles to the panel's box (`texmaps/<picture>
  .json`, upright pixels; UVs tile; upright row = 1 - v) and splits the result into spots: one per connected
  front-facing (own winding towards home plate), flat (< 5 cm) area at least 0.25 m each way, ordered from the RF
  line to the LF line; `spot` (default 0) picks one. A place can show a panel many times: Motor Yard's whole outfield
  wall (WallHigh_02) is ONE place, and panel B1 shows 3 times on the CF section (38°, 44°, 49° from the RF line).
- The spot becomes the ops of ST1 sticker C: `texture_add` (`_Mods/<mesh>_ALBA.png`, copy of the park's
  HomeBaseDecal picture), `mesh_add` of the wall piece behind it (park `.DAE` only), `mesh` (quad 3 cm in front,
  bottom-left first, picture right = the viewer's right, in the piece's segment of that panel), `mesh_hide` of the
  piece's other segments, per level `mesh_add` (`albedo`, `plain`) + `mesh_bounds`. Motor Yard B1 at the CF line:
  its plane crosses the CF line at 123.075 m = ST1's measured padded face 123.105 m - 3 cm, z 0.27..3.16.
- `load_mod` refuses an unknown panel (message names it). A missing place / spot, a bent wall or a wall piece
  outside the park model leaves that sticker out with a log line (as above). Looks-only. Library
  `smb4/stickers.py` (`wall_spots`, `wall_ops`), test `sticker_wall_op_builds`.

### `mesh_place`: bring back / move a park mesh 🔬 (2026-12-06; not yet in game) (needs smb4mm 1.6.0+)
```json
{"op": "mesh_place", "archive": "Stadium05", "asset": "assets/scenes/baseball/Stadium05/export/Stadium05.DAE",
 "mesh": "Buildings_05", "move": [-300, 120, -10], "turn": 30}
{"op": "mesh_place", "archive": "Stadium05A", "asset": "assets/LevelEditor/baseball/Levels/Stadium05A.plv",
 "mesh": "Buildings_05", "move": [-300, 120, -10], "turn": 30}
```
- Park `.DAE`: first puts back the mesh's ORIGINAL geometry (every segment, vertex and index data from the player's
  own original cluster: undoes an earlier `mesh_cut` / `mesh_hide`), then changes its instance's world matrix:
  turned `turn` degrees about z and scaled by `scale` (0.1-10) around `pivot` [x, y] (default: the centre of its
  culling box), then moved by `move` metres. `"restore": false` keeps the current shape. `"source"`: the original
  mesh whose shape a `mesh_add` copy gets (so one park piece can stand in several places).
- Levels place park meshes with their own matrices: add the same op for each `StadiumNNA/B/C.plv` (only
  move/turn/scale/pivot). The culling box is local, so it moves along; baked lighting (lightmap UVs and id) travels
  with the mesh. Nothing of the game is in the mod (numbers only). One placement per mesh (a later mod's wins).
- Gotcha: a copy shares its template's lightmap, and a texture an earlier mod painted (fill steps) shows on every
  mesh that uses it: check what else uses a texture before filling it.
- Library `smb4/stadiumvis.py` (`place_mesh`, `place_level_mesh`), test `mesh_place_restore_and_move`.

### `gui_colour`: tint colour of a GUI layout mesh ✅ (2026-12-17, S4) (needs smb4mm 2.7.0+)
```json
{"op": "gui_colour", "archive": "StadiumShared", "asset": "assets/gui/baseball/scenes/Layouts/export/GUI_HUD/GUI_HUD.DAE",
 "node": "GUI_HUD_MatchSummary1/Arrow*", "colour": "#FFC800"}
```
- Sets MaterialColor (sRGB hex, stored linear) of every material on the meshes whose node path (layout node names
  joined by `/`) ends with `node`; `*` = any text. Same size; looks-only; allowed in texture packs (the Texture
  Tool's score bug colour pieces write it). One colour per (asset, node): a later mod wins.
- In game (S4): the inning arrows and the pressure meter background follow it; the count dots and pressure boxes
  don't (the game sets their colour); a tint on the bar's background multiplies its picture.
- Library `smb4/guicolour.py` (`meshes`, `set_colour`), test `hud_scoreboard_pieces`.

### `camera`: move a cinematic camera ✅ (2026-12-04; moved cameras seen in game 2026-12-06) (needs smb4mm 1.6.0+)
```json
{"op": "camera", "stadium": "Stadium05", "camera": "Camera_Static08", "offset": [0, -20, 0]}
{"op": "camera", "stadium": "Stadium05", "camera": "Camera_BullPenHome01", "to": [95, 40, 6]}
```
- The park's 31 cutaway/intro cameras (`Camera_Pan01-10`, `Static01-10`, `GameStart01-05`, dugout, bullpen and
  celebrate cameras) in `StadiumNNExtras.agx`. Moves the camera's whole path (every clip) by `offset` metres, or so
  its start lands on `to`; heading unchanged. Same size. Library `smb4/parkcams.py`, test `park_cameras_read_and_move`.
- `"fade": f` (2026-12-05, offline 🔬; share of the clip, 0 < f <= 1): the move is full at each clip's first key
  and shrinks smoothly (smoothstep) to nothing at share f of the clip, so a fly-in starts elsewhere and still lands
  where it did (`Camera_GameStart*` end at home plate). The rest pose gets the full move. Older smb4mm builds
  ignore the key (they move the whole path).
  ```json
  {"op": "camera", "stadium": "Stadium05", "camera": "Camera_GameStart03", "offset": [-14.03, 11.28, 0], "fade": 0.75}
  ```

### `lightmap` + `"lightmap_uv"`: own baked lighting for a new mesh ✅ (T5, 2026-12-01; in game 2026-12-02 day/evening/night; needs smb4mm 1.5.0+)
```json
{"op": "mesh", "archive": "Stadium05", "asset": "assets/scenes/baseball/Stadium05/export/Stadium05.DAE",
 "mesh": "Statue", "obj": "geo/shape.obj", "lightmap_uv": "geo/shape_lm.obj", "grow_bounds": true}
{"op": "lightmap", "archive": "Stadium05", "asset": "assets/scenes/baseball/Stadium05/export/Stadium05.DAE",
 "mesh": "Statue", "ao": "light/ao.png"}
{"op": "lightmap", "archive": "Stadium05A", "asset": "assets/LevelEditor/baseball/Levels/Stadium05A.plv",
 "mesh": "Statue", "direct": "light/direct_A.png", "direct_scale": 0.76, "ao": "light/ao.png"}
```
- `"lightmap_uv"` (mesh op): a second OBJ of the **same mesh** (same faces in the same order, same positions; export
  both from one Blender mesh) whose `vt` are the mesh's own lightmap UVs: non-overlapping islands inside 0..1 (Smart
  UV Project / Lightmap Pack with a margin). They become the lightmap UV set (ST 2) instead of UVs borrowed from the
  old mesh; the Enlighten GI set is still borrowed (`bake` rules; or one constant texel with `"gi_uv": "flat"`).
  Mismatched faces are refused.
- `lightmap`: re-encodes the textures the mesh instance's `m_enlightenLightmapId` (NNNN) points at, in place and at
  the same byte size: `BakedDirect_NNNN` (BC6H HDR, one per level: day/night/evening differ) from `direct`, and
  `BakedAO_NNNN` (BC4) from `ao`. A park `.DAE` holds only BakedAO; every level holds both (its BakedAO is a copy:
  give each level the same `ao`). PNGs: 8- or 16-bit grey/RGB, the texture's size (e.g. 512x512), rows **as Blender
  saves a bake of that UV map** (top row = v 1; smb4mm flips them), linear values; BakedDirect texel = PNG value x
  `direct_scale` (16-bit RGB keeps the HDR precision; night lightmaps are ~40x darker than day). Mips are rebuilt
  (coverage-weighted, like the game's own chains).
- `smb4mm check`: refuses a lightmap PNG that is >= 50% the game's own lightmap texels (within 2%).
- How to bake values that match the park: calibrated light model per level in
  [../knowledge-base/formats/stadium_visual.md](../knowledge-base/formats/stadium_visual.md) ("Own lightmaps (T5)"). Lab package
  `mods/packages/lab-t5-statue-ball-lit` (generator `mods/packages/make_lab_t5.py`). Tests
  `bc6h_bc4_lightmap_codecs`, `own_lightmap_package_t5`.
- An older smb4mm refuses the package (unknown op `lightmap`), so no `format` bump was needed.

### `stains`: the uniform stains add-on as a mod 🔬 (2026-12-31; through the mod manager not yet in game) (needs smb4mm 2.17.0+)
```json
{"op": "stains", "file": "version.dll", "numbers": {"...": 1}, "game": {"size": 1, "stamp": 1}}
```
- The only op that puts a program next to the game's: `version.dll` + the folder `smb4stains\`. **A mod never brings its own
  program:** the file is taken only when its sha256 is in `DLLS` (`tools/smb4/addonop.py`), checked when the mod is loaded, before
  anything is written, and on the file in the game folder. A new build of the add-on needs its sha256 added there and a mod manager release.
  `loose`, `strings`, `wwise` and other ops that name a game file refuse `.dll`, `.exe` and `.asi`.
- `file`: a plain name in the mod. `numbers`: exactly the names of `staindata.NUMBERS`, whole numbers. `game`: the version of the game
  they belong to; with another one Apply says "get a newer version of the mod".
- Apply writes the game's files first, then reads all installed parks and clothes for the add-on (`stainmod.prepare`, about a minute, in the
  log), again only when a park, a clothes shape, the mod or the game build changed (`state["stains"]`). Another program's `version.dll`
  is left alone and named. Any "no" stops the whole Apply, like every op that can't be composed: nothing of the other mods goes in either.
  A failure, Cancel or a started game in that minute puts back the files (copies wait in `<state>\before`), the add-on and the state; an add-on
  somebody put over ours in that minute stays.
- An Apply without the mod and Restore take it all out, also after a game update, when the mod left the library, and when it was
  put in by hand. Looks-only (user, 2026-12-28); `extras()` leaves the known file out. `status` shows it as `version.dll (uniform stains)`:
  `added`, `MISSING`, or `OUT OF DATE` after a game update.
- One such op for all mods that are on. `build` leaves it out. An older smb4mm refuses the package (unknown op). `smb4mm check` and the
  catalog take that one known file and no other program (user, 2026-12-31). Its catalog entry names the finished zip (`"zip"` instead of `"source"`):
  `modcatalog.py build` copies it unchanged; on a PC without that zip `check` and `build` keep the recorded values and say so (tests `catalog_ready_zip*`). Tests `stains_mod_*`.

### `smb4mm check <folder>`: valid and shareable? 🔬 (F2, 2026-11-27)
`tools/smb4/modcheck.py`; test `modcheck_shareability`. Exit 1 = not shareable. Errors: invalid mod.json; a file type
outside .json/.png/.wav/.md/.txt/.obj (but the known add-on of a `stains` op); game data inside a file (Phyre cluster, Wwise bank, SQLite); a Windows user path or
Steam ID in text; `cluster` / `logo` ops; **copies of the game's own content**: a PNG reproducing >= 50% of the original
texture's detail (pixels off its background colour, so blank/flat images of your own pass), an overlay whose opaque
pixels are mostly the game's, a WAV correlating >= 0.25 with the original sound. Warnings: unused files, e-mail
addresses, > 32 MB files, copy checks skipped (no game / no vgmstream).
Calibration on the aluminum bat: flags exactly its 2 grip masks (made from the game's masks) and the 18 hit sounds
that mix in a low-passed game hit (corr 0.30-0.84; pure synth <= 0.05); its other textures and blank masks pass.

## Profiles and online states 🔬 (1.8.0, 2026-12-11)
- **Profiles:** `state["profiles"]` maps a name to its own enabled list; the library is shared. CLI `profile list|new <name>
  [--copy <from>]|use <name>|rename <old> <new>|delete <name>` (`use` applies, game closed; the active or the last
  profile can't be deleted). The window has a profile box with New/Rename/Delete. `state["enabled"]` always equals the
  active profile's list so older exes (1.7.0 and earlier) keep working; when they differ on load (an older exe
  changed and applied `enabled`), `enabled` wins and becomes the active profile's list. The window's New... asks
  whether to start with the mods of the current profile (`copy_from`).
- **Online state** (`Manager.online_state()`): `original` (nothing applied, yellow bar), `looks` (every applied mod
  has only looks-only ops, nothing next to the exe: green bar "Mods are installed: All mods are suitable for online
  play"), `offline` (anything else: red bar). `apply()` records `state["applied_looks"]` (False if any applied mod
  is not looks-only or doesn't load) and the bar trusts it, so editing the library after applying can't turn it green;
  a red record that would be looks-only today (`looks_outdated()`) only makes the window offer Apply;
  `restore()` clears it; states without it fall back to reading the applied mods. Looks-only ops: `texture`, `loose`, `logo`, `logo_slot`,
  `logo_component`, `strings`, `wwise`, `stream`, `stains`. Decision by the user 2026-12-11: looks-only mods are fine online.
  🔬 Stickers (user's narrow rule, 2026-12-18; `looks_only(mod)` reads the whole mod): also looks-only are
  `texture_add`, `sticker_wall`, and `mesh_add` / `mesh` / `mesh_bounds` / `mesh_hide` of a `<x>_Sticker<n>` mesh the
  same mod adds with `mesh_add` (never on `*_Physics*.DAE`). Hiding or reshaping the park's own pieces stays not
  looks-only. `is_texture_pack` accepts the same sticker ops (sticker packs stay in the Texture packs window).
  `team_picture` and `sleeve_logo` are texture-pack ops too (pack folder, Packs window) and looks-only since 2026-12-23
  (user; before that offline only). Their extra keys `team` and `wears` are for the Texture Tool only.
  `patch` (`place`, `png`, `uniform`; optional `size`, `up`, `across`, `turn`, `hide_logo`): the player's picture on any part of the
  jersey, cap, batting helmet or pants, `smb4/patches.py`, all places in [patches.md](../knowledge-base/formats/patches.md). Same kind of op as
  `sleeve_logo` (texture-pack op, looks-only) and in one picture with it; `uniform` may name one player. 🔬 not seen in game yet.
  `gear_style` (`piece` catcher_mask: `hockey`; elbow_guard: `shell`, `srz`, `srz2`; ankle_guard: `shell`, `srz`; batting_helmet: `matte`; `uniform`) and `gear_colour` (`piece`,
  `colours` {part: "#RRGGBB"}, `uniform`) are the same kind: texture-pack ops, looks-only. A `uniform` may also hold one
  player's options (`charrules.PLAYER`; extra key `player` = the name shown); a player's look wins over the team's. 🔬
  Online: ✅ the user reports it works (2026-12-23; pack with `gear_style` hockey, `gear_colour`, `sleeve_logo`; mode not noted).
  Not covered: the guards, one-player looks, `team_picture`, `patch`, `clothes`.
  Test `sticker_looks_only_rule`.
- **Clothing looks** (✅ in game 2026-12-27; compression, 90s turtleneck and its logos seen in the player editor): `clothes` (`piece`: `pants` short / short_tights / short_socks; `waistband` elastic; `neck`
  mock / turtle; `necklace` chain / rope / cord / pearls, each also `_under` the jersey; `jersey` open; `style`, `colours`, `uniform`), per team or per player, `smb4/clothes.py`,
  `knowledge-base/formats/clothes.md`. Looks-only.
- **Tool windows (2.2.0, 2026-12-14):** one exe. The window's **Make a texture pack...** / logo buttons
  (`MmApi.open_tool`) open the Texture Tool / Logo Tool as more pywebview windows of the same process, each with its
  own API (`smb4texture_app.open_window` / `smb4logo_app.open_window`); the program ends when the last window closes.
  `SMB4ModManager.exe --texture [--open <zip> | --selftest <file>]` and `--logo` start one tool alone; the scripts
  `smb4texture_app.py` / `smb4logo_app.py` still run on their own. `tools/build_exe.ps1` builds the one exe
  (`-Zip`: also `dist\SMB4ModTools-<ver>.zip`). Test `mm_opens_tool_windows`. Guide `tutorials/texture_packs.md`.
- **Texture pack folder 🔬 (T18, 2026-12-12):** `%USERPROFILE%\SMB4 Texture Packs` (env `SMB4_TEXTURE_PACKS`);
  every `.zip`/folder there whose ops are only `texture`/`loose` is a pack (`smb4/packs.py scan`); `_editing\` is the
  Texture Tool's work area. Selection = `Manager.set_texture_packs(ids top-first)`: each pack is (re)added to the
  library when new or its file changed (`state["texture_packs"][id] = {file, sig}`), and the profile's `enabled`
  list ends with the packs bottom-to-top, so "later wins" makes the top pack win; `enable()` keeps other mods before
  them. 2.0 shows packs at the bottom of the list and in its Texture Packs dialog; CLI `smb4mm packs list|on|off|folder`.
  One-time copy of older Texture Tool packs: `packs.migration_candidates/migrate` (`state["packs_migration_asked"]`).

## How it stays safe 🔬
- **Editing packs 🔬 (T22, 2026-12-12):** `texturetool.read_pack(zip)` rebuilds every piece from the game's original + the pack's ops (stadium: park from the ops' archives, `edits.apply_texture`; equipment: zone PNGs back to paint inside the footprint, `gear.paint_from_pack`). Texture Tool `--open <zip>` / "Open a pack..."; the Texture packs window's **Edit...** launches it. Saving an opened pack: same id, `next_version`, `save_pack(replaces=)` writes `opened_zip_path(name, zip)` and removes only the opened zip on a rename (no `drop_older_copies`); `refresh_if_on` keeps it turned on. No ownership check (user 2026-12-12).
- **Ids of new packs 🔬 (2026-12-30):** `texturetool.pack_id` counts `a_b` as `a-b` (sticker mesh names turn `-` into `_`, so both would give the same names) and takes the next free number. Opened or already saved packs, and a test pattern made again, keep their id.
- ✅ **One state for every front end** (S3, 2026-11-28): the command line, the window/exe and the Logo Tool all keep
  the library, `state.json`, the original backups and `settings.json` in `%USERPROFILE%\SMB4 Mod Manager\state\`
  (`modmgr.state_home()`; `SMB4MM_HOME` or `--home` override it). Until then it was `%LOCALAPPDATA%\smb4mm`, but
  Windows virtualizes a Microsoft Store app's AppData writes, so a Store-Python command line kept its own copy in
  `%LOCALAPPDATA%\Packages\PythonSoftwareFoundation.Python.*\LocalCache\Local\smb4mm` and the two disagreed about
  what was installed (applying from the wrong one would back up modded files as originals). **First run of a new
  version:** if the new folder has no `state.json`, it adopts the old one: the real `%LOCALAPPDATA%\smb4mm` (what
  exes 1.1-1.4 used; a Store Python reads it through `robocopy`, a child process that is not virtualized) is the base,
  mods only the Store-Python copy has join the library turned off; every copied file is checked by sha1 and the
  backups of installed files against `state.json`; `state.json` is written last. If the old states disagree about
  installed game files, nothing is moved and it says to Restore with the old version first. The old folders are left
  as they were (versions 1.4 and older keep using them: don't mix). Test `modmgr_one_state_home`.
- ✅ **Save snapshots** (S1-S2, 2026-11-27): `apply` and `restore` first zip the whole save folder (all accounts +
  `Config.ini`) to `%USERPROFILE%\SMB4 Mod Manager\save-backups\` (newest 20 automatic ones kept, and 20 others such as `before-uniform-tag`; `SMB4MM_SAVE_BACKUPS` overrides).
  If the snapshot fails, `apply` stops and nothing is changed; `restore` says so and goes on (it doesn't touch the saves). Whose saves: `modmgr.saves_for()`, one rule for the window and the command line. The real ones only for the
  game folder Steam names with the normal home (`is_real_install()`; `SMB4_GAME` set = not certain = no). Any other home or game folder: `SMB4_SAVES`
  when set and away from the real saves, else none, and the log says so; its zips go to `<home>\save-backups`.
  `smb4mm saves` and the hidden uniform change are about the saves only: there the normal home is enough (`player_saves()`). Cancel counts until
  `start_writing()`, which comes after the snapshot. Tests `save_backup_*`. Not AppData (a Store Python's writes are virtualized) and not Documents
  (Defender Controlled Folder Access blocks unknown apps, seen as WinError 2). Restore = unzip into
  `%LOCALAPPDATA%\Metalhead\Super Mega Baseball 4\` with the game closed.
- ✅ **Add-on warning**: `status` (and the window app) warn about anything next to the exe the game does not ship,
  e.g. a runtime add-on's `version.dll`, so "restore before online play" cannot miss it. The one smb4mm installs itself, the uniform stains (`stains` op), is not warned about.
- Per touched file, `state.json` keeps the original's sha1 and the sha1 written. Game file == written → backup is the
  original; == original → untouched; anything else → the game replaced it (update/verify) → it becomes the new original.
  So after a game update, `apply` re-applies everything by itself.
- Archives: rebuilt from the **original** index + original chunks (never modified; names are content md5s); only changed
  chunks are re-deflated and *added*; a new index points at them. Each chunk is checked against its name, and the new
  chunk list must inflate to exactly the patched data before anything is written.
- **Quick second apply** 🔬 (2026-12-27, `smb4/applycache.py`, tests `t_speed.py`): each group (an archive, a loose picture, a
  bank, a text file, a wall sticker) is remembered in `<state>\cache` with everything that was read to compose it, and is
  composed again only when one of those files, its ops or the program changed. All the same = "nothing to do", no save backup.
  The folder is safe to delete; at most 2 GB. File hashes are remembered by size, time and file id. A new op needs nothing
  special as long as it reads files with Python's `open` or `original()` / `original_path()`; anything a module keeps in memory
  between applies must be declared (see `_saw_shapes`).
- `state.json` lists the files about to be written (`"writing"`) first, so a crash halfway never turns a modded file into the
  "original" 🔬.
- Everything is composed and verified in memory before the first write; writes go via temp file + rename + sha1 check.
- Gotcha: a file changed by a *non-smb4mm* mod (old `BatMod.ps1`, `FenceMod.ps1`) when smb4mm first sees it would be
  backed up as "original". Uninstall those first (or Steam "Verify integrity") before the first `apply`.
