# SMB4 modding knowledge base

Topic-organized reference: the current truth about the game's files, by topic.

**Status tags** (use on every fact): ✅ **in-game** (verified in the running game) · 🔬 **offline** (verified by
round-trip, tests or consistent data) · ❓ **guess** (plausible, not verified). Add the date and build when it matters.
Game build for everything below: **17068112** (checked by `tests/run.py`).

| Page | Covers |
|---|---|
| [guide/first_mod.md](guide/first_mod.md) | **Start here to make a mod:** find → export → make → mod.json → check → install → test → share |
| [overview.md](overview.md) | Install layout, archives, what lives where |
| [formats/cluster.md](formats/cluster.md) | Phyre cluster: header, namespace, instance lists, buffers, fixup tables (decoded), **writer** (round trip + size-changing string edits, 🔬) |
| [formats/archives.md](formats/archives.md) | `.mt` / `.mt.index` / `.mt.stream`, chunk naming, patching |
| [formats/logo_components.md](formats/logo_components.md) | Logo editor components (agx) and how to add one |
| [formats/characters_mac.md](formats/characters_mac.md) | **Characters.mac**, the character rulebook (decode in progress) |
| [data/option_keys.md](data/option_keys.md) | **All player + team option keys, named** (from Characters.mac) |
| [data/player_options.md](data/player_options.md) | Editor-confirmed player keys (history) |
| [data/saves_and_dbs.md](data/saves_and_dbs.md) | `.sav`, `.hash`, `.bak`, shipped DBs, team attribute keys |
| [workflow/mod_manager.md](workflow/mod_manager.md) | **smb4mm**: package format (`mod.json`), install/uninstall, update safety |
| [workflow/assets.md](workflow/assets.md) | **What to mod:** asset catalog, search, export originals + ready mod.json ops (`smb4assets.py`) |
| [workflow/setup.md](workflow/setup.md) | **New machine:** path detection (`smb4paths.py`), `setup_lab.py`, overrides |
| [workflow/testing_in_game.md](workflow/testing_in_game.md) | Safe test loop, menu click points, driving gotchas |
| [terms.md](terms.md) | **EA terms vs modding** (F1): what is and isn't allowed, account risk, release decisions |
| [limits.md](limits.md) | What is compiled into the exe (can't be data-modded) |

