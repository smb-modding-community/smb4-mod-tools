# SMB4 modding tools

Make and install mods for **Super Mega Baseball 4** (Steam, Windows): textures, sounds and voices, menu text, park
fences and your own logos in the logo editor. Unofficial and **offline only**; read [NOTICE.md](NOTICE.md) and [docs/terms.md](docs/terms.md)
first. No game files are included: every tool works on your own installed copy, and mods never contain the game's
files.

## Just want to install mods?
Download **`SMB4ModManager.exe`** from this repository's **Releases** page (no Python needed), or run
`python -I tools/smb4mm_gui.py`: add a mod's `.zip`, turn it
on, click Apply, play offline, restore before going online. Step by step: **[docs/guide/players.md](docs/guide/players.md)**.

## Make a mod
Start with **[docs/guide/first_mod.md](docs/guide/first_mod.md)**: a step-by-step first mod (make → check →
install → test → restore), then other kinds of change. A starter mod is in [`mods/template/`](mods/template/), three small working examples (a bat
texture + sound, a park fence, the XBL league logo) are in [`mods/examples/`](mods/examples/).

| Tool | What for |
|---|---|
| `tools/smb4assets.py` | catalog of your install (88,000+ items), search, export originals + ready `mod.json` lines |
| `tools/smb4mm.py` | the mod manager: `check` (is it shareable?), `add`, `enable`, `apply`, `restore`, `status`, `saves` |
| `tools/smb4mm_gui.py` | the same mod manager in a window, for players (`--restore`: put the originals back, no window) |
| `tools/smb4logo_app.py` | the **SMB4 Logo Tool** (also `SMB4LogoTool.exe`): your PNGs as pickable pieces in the logo editor, picked from pictures, renamed |
| `tools/smb4logo.py` | the same from the command line: `list` the logo editor's pieces, `preview` a PNG, `new` = a logo mod from your PNGs |
| `tools/smb4/` | the format library: PhyreEngine clusters (reader + writer), `.mt` archives, textures, parks, sound banks, text |

What a mod can change today: [docs/workflow/mod_manager.md](docs/workflow/mod_manager.md) (every mod step) and
[docs/workflow/assets.md](docs/workflow/assets.md) (what is and isn't moddable yet).

## Install
1. Windows 10/11 with Super Mega Baseball 4 installed through Steam.
2. Python 3.13, then `python -m pip install --user -r requirements.txt` (numpy, Pillow).
3. For sound mods: [vgmstream](https://github.com/vgmstream/vgmstream/releases) (`vgmstream-cli.exe`, unpacked to
   `ext/vgmstream/bin/` or pointed to with `SMB4_VGMSTREAM`).
4. Check that the tools find your game: `python -I tools/smb4paths.py`. Overrides and details:
   [docs/workflow/setup.md](docs/workflow/setup.md).

## For tool developers
```
python -I tools/setup_lab.py     # extracts the test inputs from YOUR install into lab/ (read-only on the game)
python -I tests/run.py           # all pass, or SKIP with the reason (no game, no test league, setup not run)
```
Format notes with verification status (✅ in game, 🔬 offline, ❓ guess): [docs/README.md](docs/README.md).

## License
MIT ([LICENSE](LICENSE)), by JustAShooterGame and other contributors. Third-party credits and the AI note are in
[NOTICE.md](NOTICE.md). Not affiliated with EA or Metalhead.

Tested with game build 17068112 (Steam). Release notes: [RELEASES.md](RELEASES.md).
