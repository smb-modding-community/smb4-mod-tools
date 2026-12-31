# Contributing

Thanks for helping. This project makes mods and mod-making tools (mod manager, Texture Tool, Logo Tool) for Super Mega
Baseball 4 from each player's own install. **Looks-only mods** (textures, texture packs, logos, sounds, menu text) are fine online; **gameplay mods** (fences, physics, stadium shapes) and runtime add-ons (other than the uniform stains mod, which counts as looks-only) are **offline only**.
Three rules keep it safe to share, and every contribution has to follow them:

1. **No game files, and nothing extracted from them.** No archives, textures, sounds, models or saves from the
   game, not even edited ones. Mods describe *edits* that the mod manager rebuilds from the player's own copy.
   `python -I tools/smb4mm.py check <folder>` catches most of this.
2. **Nothing taken from the game's exe** (addresses, offsets, disassembly, class tables), and nothing that touches
   Denuvo, licensing, DLC or online play. Runtime add-ons are allowed only for offline play, like the hex colour box (the uniform stains mod is the exception).
   The 25 numbers inside the uniform stains mod come from the exe: a one-time exception by the project's owner, for that mod only.
3. **No personal data:** no Windows user-folder paths, Steam IDs or e-mail addresses in files. Use `%USERPROFILE%`.

## Adding a mod to the released list

1. Make the mod (see [tutorials/first_mod.md](tutorials/first_mod.md)) and test it in game: install with the mod
   manager, play a game (offline for a gameplay mod), then **Restore** and check the game is back to normal.
2. Put the mod folder at `mods/community/<id>/` (`<id>` = the `id` in its `mod.json`: lowercase, dashes). Only
   `mod.json` and your own PNG/WAV/OBJ/JSON files, plus an optional `README.md`. Give it a version (`1.0.0`).
3. Add an entry to [`mods/catalog.json`](mods/catalog.json), copying an existing one:
   ```json
   {"id": "my-mod", "kind": "mod", "source": "mods/community/my-mod", "author": "your name or handle",
    "needs": "1.6.0", "description": "One sentence: what a player sees in game."}
   ```
   `needs` = the lowest mod manager version that knows every step your mod uses (see `mod-manager/` and
   RELEASES.md). Leave out `version`, `name`, `url`, `sha256` and `size`: a maintainer fills them in.
4. Run, and fix anything they report:
   ```powershell
   python -I tools/smb4mm.py check mods/community/my-mod
   python -I tools/modcatalog.py check
   python -I tests/run.py
   ```
5. Open a pull request. Say what the mod does, which parks/teams it touches, and how you tested it (a screenshot
   helps). The tests run on the pull request automatically.

A maintainer reviews it, runs `python -I tools/modcatalog.py build` (zips it and fills in the checksums), uploads the
zip to the `mods` release and merges. From then on players see it in the mod manager's *Get mods...*.

**Updating your mod:** raise `version` in its `mod.json` and open a pull request; players see "update ready".

## Code and docs

- Python 3.13, standard library first (Pillow and numpy are the only extras, see `requirements.txt`). Run tools with
  `python -I`.
- Every change keeps `python -I tests/run.py` at 0 failures. Tests that need the game skip themselves when it isn't
  installed; run them locally if your change touches what they cover, and say so in the pull request.
- New facts about the game's files go in `knowledge-base/` with a status mark: ✅ seen in game, 🔬 tested offline,
  ❓ a guess.
- Keep one topic per pull request, and write in plain words: many readers are players, not programmers.

## Using Claude Code

The repo ships a Claude Code setup (`.claude/`): see the README. The same rules apply to anything it makes, and
you are responsible for checking its work before you open a pull request.

## Maintainers

- Review every pull request for the three rules above, even when the tests pass (they can't see everything).
- Releases of the mod manager exes and the `mods` release zips are made by maintainers only.
- Changes to the licence, the rules above or the catalog format need an issue first.
