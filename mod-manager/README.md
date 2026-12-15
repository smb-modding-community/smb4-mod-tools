# Mod manager (the mod loader)

Every mod is installed through the mod manager. It backs up the game's originals, combines your mods, and puts the
originals back with one click.

## Get it
- **No Python:** download `SMB4ModManager.exe` (one program: mod manager, Texture Tool, Logo Tool) from this repository's **Releases** page
  (check it against `SHA256SUMS`).
- **From source:** Python 3.13, then `python -m pip install --user -r requirements.txt`, then
  `python -I tools/smb4mm_gui.py`. Setup details: [../tutorials/setup.md](../tutorials/setup.md).

## The programs

| Program | What it does |
|---|---|
| `SMB4ModManager.exe` / `tools/smb4mm_gui.py` | Window (2.0: needs Edge WebView2, part of Windows 10/11): **Get Mods...** (released mods, one click), or add a mod folder or `.zip`, turn it on, *Apply Changes* (or *Apply Changes & Launch Game*), *Restore Originals*. Search, category filters, overlap warnings, drag to reorder. `--restore` puts the originals back without a window. **Make a Texture Pack...** / **Make a Logo...** open the two tools below as more windows of the same program; `--texture [--open <pack.zip>]` / `--logo` start one of them alone. |
| `tools/smb4mm.py` | Command line: `add`, `enable`, `disable`, `apply`, `restore`, `status`, `check` (is a mod valid and shareable?), `build`, `saves` |
| Logo Tool (in `SMB4ModManager.exe`) / `tools/smb4logo_app.py` | Your PNGs as pickable pieces in the game's logo editor, saved as a mod (folder + zip) |
| `tools/smb4logo.py` | The Logo Tool on the command line: `list`, `preview`, `new` |
| `tools/smb4assets.py` | Catalog of your install: search, export originals to PNG/WAV, print ready `mod.json` lines |

All of them share one mod list in `%USERPROFILE%\SMB4 Mod Manager\state`.

## Using it
- Players: [../tutorials/players.md](../tutorials/players.md).
- Mod makers: [mod_json_reference.md](mod_json_reference.md) is the full reference (every mod step, `check`, how it
  stays safe); [../tutorials/first_mod.md](../tutorials/first_mod.md) walks through one mod.

**Online:** looks-only mods (green bar) are fine; with gameplay mods on (red bar), restore the originals before
playing online or ranked.
