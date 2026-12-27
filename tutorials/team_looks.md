# Gear per uniform, and looks shared with an opponent

Status tags as in the knowledge base: ✅ in game, 🔬 offline, ❓ guess. Everything here is from 2026-12-26, build 17068112.
Code: `tools/smb4/uniformtag.py`, `tools/smb4/teamlook.py`, `tools/smb4/teams.py`. Tests: `tests/t_uniform_looks.py`.

## Hidden uniform change ("uniform tag")
The game's rules see a uniform's options, never its colours or which uniform it is ([characters_mac.md](../knowledge-base/formats/characters_mac.md)).
Two uniforms of a team with the same options always wear the same gear. The tool can make a tiny change to one of them in the
team's league save. It asks first, backs up all saves and can undo it.

| Change, first that works | What the save gets | Can it be seen? |
|---|---|---|
| Sock stripes 1-5 (1-3 on ankle-cut stirrups) | SockPattern, stripe colours = sock (stirrup) colour | No (✅ in the team editor 2026-12-23) |
| Pants style 4 -> 5 or 7 | PantPattern, the extra piping colours = pants colour | No (✅ editor; 🔬 shape and other mask files identical) |
| Text outline | JerseyLabelOutlineStyle, new outline colour = jersey colour or the other outline's | Hardly (a hair thicker or thinner; can cover a pinstripe) |

- **Fewest changes:** of uniforms that look the same, one stays as it is. No new values that another team already has.
- **In game ✅ (2026-12-27, one player's elbow guard):** orange moulded guard at Home, the game's own shape Away (Away also in a game, Home in
  the editor). The game rewrote the save and kept the change; `uniform undo` put it back and the league loads.
- **What is written ✅:** only those option and colour rows of `t_team_attributes`. The save is changed in memory, compared table by table
  with the original, written to a temporary file next to it and swapped in one step. A crash leaves the old save whole.
- **`.hash` and `.sav.bak` stay as they are.** The game accepts an edited save with the old `.hash` and writes new ones ✅ (2026-11-24).
  Steam Cloud sees a newer local file; if Steam ever asks, choose the files on this PC ❓.
- **Undo** puts exactly those rows back, also after more games. A uniform restyled in the team editor since is left alone.
  The list is `uniform_tags.json` in the mod manager's state folder.

### Which saves 🔬
| Save | How it stores uniforms | Written? |
|---|---|---|
| Custom league (`allowedTeamType` 1, own teams) | `t_team_attributes` in its `league-<GUID>.sav` | **Yes** |
| Franchise | Its own `league-<GUID>.sav`: a full copy of the league with new team GUIDs (`t_teams.originalGUID` set, `t_franchise` filled). A change to the league does not reach it | No, unproven |
| League with a season or playoffs in it | `t_seasons` / `t_playoffs` filled | No, unproven (undo is allowed) |
| Super Mega League, Legends, Creators Classic | `isBuiltIn` teams | No: copy the team to a custom league |
| `season-<GUID>.sav` | A game in progress; format not decoded | Never |

A save whose `user_version` is not 1625 (a game update) is refused, too.

### Packs made for the old values
`packs_for` finds them, `update_pack` rewrites them in the library and in the pack folder's zip (version + 1). Normally every uniform
keeps the look it had, so a shared look becomes one each; with `--split` a look stays only on the uniform it is named after.

    smb4mm.py uniform plan "<league>" "<team>" Home Away          # reads only
    smb4mm.py uniform apply "<league>" "<team>" Home Away --yes
    smb4mm.py uniform list | undo <n> | packs <n> | update <n> <pack> [--split]

### Player + uniform 🔬
Truth table over the finished rules (5 uniforms or teams x 4 players): one player's look in uniform A, another in B, a team look
in B, a player who keeps the game's guard there, nothing in C. Always exactly one shape and at most one colour picture.

## Team look file (`<team>.smb4look`)
One file to send to an opponent who also uses the mod manager. A zip with:
- `look.json`: `kind` "smb4look", `format` 1, `team`, `mods` (id, version, number of looks, content hash each), `code`
- `mod.json`: one mod with only this team's steps (`team_picture`, `sleeve_logo`, `patch`, `clothes`, `gear_style`, `gear_colour`)
- `001.png`, `002.png` ...: pixels only, saved anew

**Not in it:** player names, author, descriptions, paths, GUIDs, Steam ID, dates, other teams' looks. A pack's id (made from its name) is.
A pack that changes more than looks is refused. So is one with the game's own art.

**Reading one:** the file is a stranger's. Only those file names, size limits, known steps with known fields, values the game has, pictures decoded and
saved anew, then the same checks as any mod. Anything else gives one sentence and changes nothing.

**Check code:** 8 characters over what the looks do (not names or versions). The same code on both PCs = exactly the same looks 🔬.
A test pack of 38 looks built from the file gave the same 59 pictures and shapes as the sender's 🔬.

**In the library:** one entry `look-<team>-....`, on and off like a mod. A newer file for the same team name replaces it and it stays on.

**Clashes:** two teams with the same uniform values are one team to the game (both players use the same stock team). If one of my own mods
dresses that uniform, all of the opponent's looks for it are left out and the list says so. Two opponents with the same uniform: the later one
wins. An opponent's look also shows on my own team when that wears the same uniform and has no look of its own; adding it says so.

    smb4mm.py look export "<team>" [<file or folder>] [--from <mod id> ...]
    smb4mm.py look add <file> | list | remove <team> | code <team>

Open ❓: whether an opponent's uniform and player options arrive unchanged in an online match ([online_looks.md](../knowledge-base/research/online_looks.md)).
