# SMB4 mod tools

Make and install mods for **Super Mega Baseball 4** (Steam, Windows): textures, sounds and voices, menu text, park
fences and your own logos in the logo editor. Unofficial. Mods that change **looks** (textures, logos, sounds, menu text) are fine online; anything that changes gameplay (fences, physics) and the add-ons (other than the uniform stains mod, which counts as looks-only) are **offline only**. No game files are included: every
tool works on your own installed copy, and mods never contain the game's files. Read [NOTICE.md](NOTICE.md) first.

**Quick start (players):** download **`SMB4ModManager.exe`** from **Releases** (one program: mod manager,
Texture Tool and Logo Tool), click **Get mods...** (or add a mod's
`.zip`), turn it on, click Apply, and click Restore before you go online if the top bar is red (a green bar means looks-only mods).

**[Get mods: every released mod, with one-click install →](mods/)**   ·   **[Exact team colours (hex colour box) →](tutorials/hex_colours.md)**   ·   **[Uniform stains →](tutorials/uniform_stains.md)**

## Sections

| Folder | For | What's in it |
|---|---|---|
| [mod-manager/](mod-manager/) | everyone | The mod loader (window app + command line), the SMB4 Texture Tool and the SMB4 Logo Tool: download, install, every mod step |
| [mods/](mods/) | everyone | **Released mods** (the list the mod manager's *Get mods...* reads), community mods, a starter template and examples |
| [tutorials/](tutorials/) | people | Step by step: install mods, make your first mod, find what to change, set up |
| [knowledge-base/](knowledge-base/) | modders and Claude agents | How the game's files work, what can't be modded, EA's terms; agent skill in [`.claude/`](.claude/) |

The code is in `tools/` (Python 3.13; `tools/smb4/` is the format library) and `tests/run.py` checks it. The hex colour
box add-on is in `addon/hexbox/` (C).

**Contributing** (code, docs or your own mods): [CONTRIBUTING.md](CONTRIBUTING.md).

## Make mods with Claude Code

This repo ships a ready-made [Claude Code](https://claude.com/claude-code) setup in [`.claude/`](.claude/), and
Claude Code loads it automatically when you open the folder:

| File | What it does |
|---|---|
| `.claude/skills/smb4/SKILL.md` | The `smb4` skill: the rules (offline only, no game files in mods, install only through the mod manager), where the facts are, and the mod process |
| `.claude/agents/smb4-offline.md` | Offline worker: reads the game's formats, builds mods as mod-manager packages (`mod.json` + your own PNG/WAV), extends the tools. Never touches the game |
| `.claude/agents/smb4-game.md` | Game worker: the only one that installs a mod (through `smb4mm`), launches the game, checks the mod in game and restores. One at a time |

1. Install Python 3.13 and Claude Code (terminal `claude`, or the Claude desktop app's Code tab).
2. Get this repo and open it:
   ```powershell
   git clone https://github.com/smb-modding-community/smb4-mod-tools.git
   cd smb4-mod-tools
   claude
   ```
   In the desktop app, pick the `smb4-mod-tools` folder as the project instead.
3. First time only, ask Claude to set up (or run it yourself): `python -I tools/setup_lab.py` reads the test inputs
   from **your own** install, then `python -I tests/run.py` should pass.
4. Ask for a mod in plain words, e.g. *"make a mod that turns the Motor Yard outfield wall blue"*. Claude plans it,
   has `smb4-offline` build the package, and (with your OK) `smb4-game` installs and checks it in game. You get a
   folder you can zip and share; `python -I tools/smb4mm.py check <folder>` confirms it has no game files.

Click **Restore** in the mod manager (or `smb4mm restore`) before any online or ranked play.

Using Codex or another AI coding agent? It reads [`AGENTS.md`](AGENTS.md), which points it at the same skill and rules.

### Optional: the universal-modder plugin (for in-game checks)
Making, checking, installing and removing mods needs nothing beyond this repo. To let Claude **launch the game,
take screenshots and click through menus by itself**, add the free [universal-modder](https://github.com/rehan-remade/universal-modder)
plugin (MIT, not part of this project). When you open this folder and trust it, Claude Code offers to install it
(`.claude/settings.json` suggests it). Or install it by hand inside Claude Code:
```
/plugin marketplace add rehan-remade/universal-modder
/plugin install universal-modder@universal-modder
```
It adds the `um` command (`um win launch|shot|drive`) that the `smb4-game` agent uses. Without it, the agent uses the
Claude desktop app's computer use if you allow it, or asks you to play and tell it what you see. Its asset-generation
features need a fal.ai key; this project doesn't use them. Don't want it? Answer no when asked, or delete
`.claude/settings.json`.

## License
MIT ([LICENSE](LICENSE)), by JustAShooterGame and other contributors. Credits and the AI note: [NOTICE.md](NOTICE.md).
Not affiliated with EA or Metalhead. Tested with game build 17068112 (Steam). Release notes: [RELEASES.md](RELEASES.md).
