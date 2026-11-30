---
name: smb4
description: Super Mega Baseball 4 modding with the SMB4 mod tools. Use for any SMB4 task - making or checking mods (mod.json, textures, sounds, park fences, logos, menu text), reading game formats (Phyre clusters, .mt archives, Wwise banks, saves), extending the tools, or testing a mod in the running game.
---

# SMB4 modding

## Start
1. Read `knowledge-base/README.md` (the facts, by topic, with ✅/🔬/❓ status tags) and `NOTICE.md`.
2. Run `python -I tools/smb4paths.py` (finds the game and the save folder) and `python -I tests/run.py`. Tests that
   need inputs SKIP until `python -I tools/setup_lab.py` has extracted them from the player's own install.
3. For a mod: `tutorials/first_mod.md` (the process) and `mod-manager/mod_json_reference.md` (every mod step).

## Rules
- **Data mods only, offline only.** Never modify the game's exe, never touch its copy protection, licensing, DLC or
  online services. Mods must be removed (`smb4mm restore`) before online or ranked play.
- **Mods never contain game files.** A mod is `mod.json` + its own PNG/WAV; edit steps build from the player's own
  originals. Check with `python -I tools/smb4mm.py check <folder>` before sharing.
- **Install only through the mod manager** (`tools/smb4mm.py` or the window app): it backs up the originals and
  restores them. Never copy files into `D3D12\assets` by hand.
- **Back up saves before anything touches them** (`smb4mm saves <label>`). Use a test league, never the player's
  franchise leagues, unless they say otherwise.
- **Never accept EA agreements or notices** on the player's behalf; ask them to click.
- **Prove the target first**: make one debug-obvious change (bright test colour, odd name), check it in the game,
  then polish. Facts proven offline get 🔬; only an in-game check gets ✅.
- Run Python with `python -I`. Windows PowerShell 5.1 can't open paths over 260 characters: keep mod folders flat.

## Tools (`tools/`)
- `smb4mm.py` / `smb4mm_gui.py`: the mod manager (`add|enable|disable|apply|restore|status|check|build|saves`).
- `smb4assets.py`: catalog of the install (`catalog|find|export`), prints ready `mod.json` lines.
- `smb4logo.py` / `smb4logo_app.py`: PNGs as logo-editor pieces (`list|preview|new`).
- Formats: `mtarchive.py` (`.mt` archives), `mtpatch.py`, `phyretex.py` (textures BC4/5/7, RGBA8), `phyrephys.py`
  (park physics, fence), `smb4sav.py` (saves), `wwbank.py` / `wwpatch.py` (Wwise), library `tools/smb4/`.
- Sound decoding needs vgmstream (`ext/vgmstream/bin/vgmstream-cli.exe` or `SMB4_VGMSTREAM`).

## Known limits (don't re-discover)
`knowledge-base/limits.md`: 24 park slots; fielder depth is compiled, so keep fences at about 300 ft or more; new
logo-editor pieces crash the game, so replace existing ones (`logo_component`).

## Testing in the game
`knowledge-base/testing_in_game.md`: game closed → `smb4mm apply` → launch → screenshot between menu steps → restore
→ `smb4mm status` clean. If you have no way to see or drive the game, give the player exact steps and ask what they see.

## Writing it down
New facts go on the topic page in `knowledge-base/` with a status tag and date; a cheap regression test in
`tests/run.py` when possible. New mod steps go in `tools/smb4/modmgr.py` + a test + `mod_json_reference.md`.
