# Agent instructions (Codex and other AI coding agents)

This repo makes **offline** mods for Super Mega Baseball 4 from each player's own install. Claude Code reads
`.claude/`; every other agent starts here.

## Read first
1. **`.claude/skills/smb4/SKILL.md`**: the full rules, the tools, the definition of done for a mod. Follow it
   as if it were this file.
2. `CONTRIBUTING.md`: what a pull request needs.
3. `knowledge-base/README.md`: the facts about the game's files, by topic (✅ seen in game, 🔬 tested offline,
   ❓ a guess). `knowledge-base/limits.md` lists what can't be done: don't rediscover it.
4. For a mod: `tutorials/first_mod.md` and `mod-manager/mod_json_reference.md`.

## Hard rules (a pull request that breaks one is refused)
- **No game files, nothing extracted from them**: no archives, textures, sounds, models or saves, not even edited.
  A mod is `mod.json` + its own PNG/WAV/OBJ; the mod manager rebuilds the rest from the player's install.
- **Nothing from the game's exe** (addresses, offsets, disassembly, class tables). Never modify the exe, never
  touch its copy protection, licensing, DLC or online services. The 25 numbers inside the uniform stains mod are a one-time exception by
  the project's owner, for that mod only.
- **No personal data**: no user-folder paths, Steam IDs or e-mail addresses. Write `%USERPROFILE%`.
- **Ask the player before touching the installed game or saves.** Install only through the mod manager
  (`tools/smb4mm.py`), never by copying files into `D3D12\assets`. Back up saves first (`smb4mm saves <label>`).
  Never accept EA agreements or notices for the player.
- Gameplay mods are offline only: `smb4mm restore` before online play.

## Commands
Python 3.13, run every tool with `python -I`. Windows PowerShell 5.1 can't open paths over 260 characters.
```powershell
pip install -r requirements.txt
python -I tools/smb4paths.py        # finds the game and save folder
python -I tools/setup_lab.py        # first time: test inputs from the player's own install
python -I tests/run.py              # must end with 0 failures
python -I tools/smb4mm.py check mods/community/<id>
python -I tools/modcatalog.py check
```

## In-game checks
If you can't see or drive the game, don't guess: give the player exact steps (test in a `lab-test` profile,
`smb4mm apply`, what to open in game, what to look for, then back to their own profile and `smb4mm status` as before) and
ask what they saw. `restore` alone takes the player's own mods out too; the full steps are in
`knowledge-base/testing_in_game.md`. Only an in-game check
earns ✅.

## Pull requests
One topic per pull request, plain words (many readers are players). Say what changed, how it was tested (a
screenshot helps) and which mod manager version it needs. The person opening it checks the agent's work first.
