# Finding what to mod: the asset catalog (`tools/smb4assets.py`) 🔬 (F4, 2026-11-28)

```
python -I tools/smb4assets.py catalog                 # scan your install once per game build (a few minutes)
python -I tools/smb4assets.py summary                 # what kinds of things exist and which mod step changes them
python -I tools/smb4assets.py find "Bat_Wood" --moddable
python -I tools/smb4assets.py export "Bat_Wood_ALB" my_export\       # originals + ready mod.json ops
```
- The catalog is a CSV in `%USERPROFILE%\SMB4 Mod Manager\catalog\catalog_<build>.csv`: one row per item with
  `kind, op, container, asset, detail, size`. `op` is the mod step that changes it (see [../mod-manager/mod_json_reference.md](../mod-manager/mod_json_reference.md)); empty =
  not moddable with smb4mm yet. Built from your own install; re-run after a game update.
- `export` writes the originals (textures → PNG, embedded sounds → WAV via vgmstream, text keys → `text.json`,
  creator logo slots right way up) and `mod_snippets.json`: the ops to paste into your `mod.json`.
  **The exported originals are references only.** Draw your own art at the same size, or keep the original out of
  the mod and use `"edit"` steps; `smb4mm check` refuses copies of the game's own content.
- Filters for a quick partial scan: `catalog --only REGEX` (matches archive names, loose paths, bank paths and the
  words `localization`, `parks`, `logo`); the result goes to `..._partial.csv`.
- Test `asset_catalog_and_export` (partial scan, export, snippets load as a valid mod, check refuses the originals).

## What the catalog shows (build 17068112)
88,373 items, scanned in ~100 s. **Moddable with smb4mm today:**
| Items | Kind | Mod step |
|---|---|---|
| 9,073 + 4,589 | textures in archives / loose (BC4, BC5, BC7, RGBA8) | `texture` / `loose` (+ `edit`) |
| 1,786 | sounds embedded in the 14 banks | `wwise` (+ `edit`) |
| 38,926 | streamed sounds (loose `.wem`: voices, crowd, music, ...) | `stream` (+ `edit`) |
| 7,364 | UI text keys (English) | `strings` |
| 23 | parks (20 with full visible wall) | `fence` |
| 13 | creator logo slots | `logo_slot` |

**Not moddable yet (the gaps):**
| Items | Kind | Note |
|---|---|---|
| 6 | prefetched streamed sounds | start stored in the bank; `stream` refuses them |
| 5,845 | meshes / scenes (`.DAE`) | models: needs a mesh writer (player parts decoded read-only, `smb4/charmesh.py`) |
| 17,429 + 69 | font glyph pages / fonts | SDF pages generated per glyph set |
| 580 | textures in BC6 (HDR emissive), DXT1_SRGB or odd sizes | encoder doesn't write these (0.7% of textures, mostly park lights/signs); DXT5/BC3 written since 2026-12-04 (`phyretex.bc3_encode`, field GrassBlend) |
| 483 | `.dds` (sky cubes, LUTs) | |
| 853 + 76 + 9 | level parts / levels / components | per time/weather lighting and placement |
| 72 | park physics | only the fence part is editable (`fence`) |
| 689, 292, 89, 104 | shaders, asset groups, GUI animations, other | |

