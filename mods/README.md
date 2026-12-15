# Get mods

Released mods for Super Mega Baseball 4. Looks-only mods (green bar in the mod manager) are fine online; for gameplay
mods (red bar) click **Restore originals** in the mod manager before you play online.

**Easiest: in the mod manager** (`SMB4ModManager.exe` 1.7.0 or newer, from **Releases**): click **Get mods...**, pick
a mod, click **Get**, turn it on, click **Apply changes**. The manager downloads it, checks it (no game files, not
tampered with) and adds it to your list.

**Command line:** `python -I tools/smb4mm.py catalog`, then `python -I tools/smb4mm.py get <id>`, `enable <id>`,
`apply`.

**By hand:** download the mod's `.zip` from the [`mods` release](https://github.com/smb-modding-community/smb4-mod-tools/releases/tag/mods),
then in the mod manager *Add mod (.zip)...*, turn it on, *Apply changes*.

## Released mods

| Mod | What it does | Needs |
|---|---|---|
| **Apple Field short porch** (`short-porch`) | Right-field fence in to 314 ft, park renamed to match | mod manager 1.4.0+ |
| **Bat stripes** (`bat-stripes`) | Dark stripes on the wooden bat and a crisper hit sound | mod manager 1.4.0+ |
| **XBL league logo** (`logo-xbl`) | The XBL league logo as a prop in the team logo editor | mod manager 1.4.0+ |
| **Hex colour box** (`hexbox`, add-on) | Type an exact hex colour (`#1E5AA8`) for a team colour in game. Installed by hand: [guide](../tutorials/hex_colours.md) | game exe folder; **remove before online play** |

The list the mod manager reads is [`catalog.json`](catalog.json). Community mods live in [`community/`](community/).

## Make and share your own

| Folder | What | Shows how to |
|---|---|---|
| [template/](template/) | A starter mod to copy | the minimum `mod.json` |
| [examples/bat-stripes/](examples/bat-stripes/) | Dark stripes on the wooden bat, crisper hit sound | edit steps built from your own install (texture + sound) |
| [examples/short-porch/](examples/short-porch/) | Apple Field right-field fence 349 → 314 ft, park renamed | `fence` and `strings` steps |
| [examples/logo-xbl/](examples/logo-xbl/) | The XBL league logo as a prop in the logo editor | `logo_component` |

Make your own: [../tutorials/first_mod.md](../tutorials/first_mod.md). Before sharing, run
`python -I tools/smb4mm.py check <folder>`. To get your mod into this list, see [../CONTRIBUTING.md](../CONTRIBUTING.md).
