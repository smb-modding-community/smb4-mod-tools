# SMB4 mod tools

Make and install mods for **Super Mega Baseball 4** (Steam, Windows): textures, sounds and voices, menu text, park
fences and your own logos in the logo editor. Unofficial and **offline only**. No game files are included: every
tool works on your own installed copy, and mods never contain the game's files. Read [NOTICE.md](NOTICE.md) first.

**Quick start (players):** download `SMB4ModManager.exe` from **Releases**, add a mod's `.zip`, turn it on, click
Apply, play offline, and click Restore before you go online.

## Sections

| Folder | For | What's in it |
|---|---|---|
| [mod-manager/](mod-manager/) | everyone | The mod loader (window app + command line) and the SMB4 Logo Tool: download, install, every mod step |
| [mods/](mods/) | mod makers | A starter template and three small working example mods |
| [tutorials/](tutorials/) | people | Step by step: install mods, make your first mod, find what to change, set up |
| [knowledge-base/](knowledge-base/) | modders and Claude agents | How the game's files work, what can't be modded, EA's terms; agent skill in [`.claude/`](.claude/) |

The code is in `tools/` (Python 3.13; `tools/smb4/` is the format library) and `tests/run.py` checks it.

## License
MIT ([LICENSE](LICENSE)), by JustAShooterGame and other contributors. Credits and the AI note: [NOTICE.md](NOTICE.md).
Not affiliated with EA or Metalhead. Tested with game build 17068112 (Steam). Release notes: [RELEASES.md](RELEASES.md).
