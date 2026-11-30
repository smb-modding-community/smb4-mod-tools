# Mods

A mod is a folder with a `mod.json` and its own PNG/WAV files, never the game's files. Install any of these with
the [mod manager](../mod-manager/) (*Add mod folder...*, turn it on, *Apply changes*).

| Folder | What it changes | Shows how to |
|---|---|---|
| [template/](template/) | A starter mod to copy | the minimum `mod.json` |
| [examples/bat-stripes/](examples/bat-stripes/) | Dark stripes on the wooden bat, crisper hit sound | edit steps built from your own install (texture + sound) |
| [examples/short-porch/](examples/short-porch/) | Apple Field right-field fence 349 → 314 ft, park renamed | `fence` and `strings` steps |
| [examples/logo-xbl/](examples/logo-xbl/) | The XBL league logo as a prop in the logo editor | `logo_component` |

`examples/make_examples.py` rebuilds the examples. Make your own: [../tutorials/first_mod.md](../tutorials/first_mod.md).
Before sharing a mod, run `python -I tools/smb4mm.py check <folder>`.
