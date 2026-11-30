# Knowledge base

What is known about Super Mega Baseball 4's files, for modders and for AI agents (Claude Code) working in this repo.
Game build for everything here: **17068112** (Steam; `tests/run.py` checks it).

**Status tags** on every fact: ✅ **in game** (seen in the running game) · 🔬 **offline** (proven by a round trip,
tests or consistent data) · ❓ **guess** (plausible, not verified). Only an in-game check earns ✅.

## Claude agents: start here
This repo ships a Claude Code skill and two agents in [`.claude/`](../.claude/). Open Claude Code in the repo folder
and they load by themselves:
- skill `smb4` ([../.claude/skills/smb4/SKILL.md](../.claude/skills/smb4/SKILL.md)): the rules, the tools and where
  each fact lives. Read it before any SMB4 task.
- agent `smb4-offline`: formats, tools, building mod packages; never touches the game.
- agent `smb4-game`: the only one that installs mods and checks them in the running game.

First commands in a new checkout: `python -I tools/smb4paths.py` (finds the game), `python -I tools/setup_lab.py`
(test inputs from your own install, read-only), `python -I tests/run.py` (all pass or SKIP with a reason).

## Pages

| Page | Covers |
|---|---|
| [overview.md](overview.md) | Install layout: archives, parks, players, data, audio, text |
| [formats/cluster.md](formats/cluster.md) | PhyreEngine clusters: header, namespace, instance lists, fixup tables, the writer |
| [formats/archives.md](formats/archives.md) | `.mt` / `.mt.index` / `.mt.stream` archives, chunk naming, patching |
| [formats/logo_components.md](formats/logo_components.md) | Logo editor pieces (`TeamLogoComponents.agx`) |
| [formats/characters_mac.md](formats/characters_mac.md) | `Characters.mac`, the character rulebook |
| [data/option_keys.md](data/option_keys.md) | Every player and team option key, named |
| [data/saves_and_dbs.md](data/saves_and_dbs.md) | Saves (`.sav` = zlib around SQLite), shipped databases, team attributes |
| [limits.md](limits.md) | What is compiled into the game and can't be changed by a data mod |
| [testing_in_game.md](testing_in_game.md) | The safe test loop and menu click points for checking a mod in the game |
| [terms.md](terms.md) | EA's terms and modding: what is allowed, the account risk |
| [../mod-manager/mod_json_reference.md](../mod-manager/mod_json_reference.md) | Every mod step (`mod.json` ops) and how installs stay safe |

Adding a fact: put it on the page for its topic with a status tag and date, and add a cheap regression test to
`tests/run.py` when you can.
