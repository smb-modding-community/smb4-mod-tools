# Saves and databases
- ✅ `master.sav`, `league-<GUID>.sav` = zlib(SQLite). `smb4sav.py unpack|pack|check|schema`. Edited saves load; the
  game then sets `t_save_data_validity.isUserModified = 1` (leave it). `.sav.bak` = previous version; `.hash` = 4 bytes,
  algorithm unknown, not enforced on edited saves. Saves are Steam Cloud synced.
- `season-<GUID>.sav` (A3, 2026-11-26): header u32 `0x11`, u32 unpacked size (e.g. 285,522 for a 35,703-byte file), then the payload. Keyed by `t_seasons.GUID` (🔬: the two files on this PC match `t_seasons` rows of leagues `XXXXXXXX` and `XXXXXXXX`).
  - 🔬 **Not Oodle and not a standard codec:** the exe file has no Oodle strings; zlib/raw deflate/LZMA fail at every offset 0-63; ~42% of payload bytes are `0x00` (real compressor output has almost none).
  - ❓ Looks like a **bit-packed serialization** (fields not byte-aligned, zero runs for empty values, identical byte groups repeating at different offsets), so the 'size' is probably the unpacked struct size. Decoding it means working out the field layout; no read support in `smb4sav.py` yet. 🔬 Not needed for stats: the league `.sav` SQLite already holds `t_stats_batting`, `t_stats_pitching`, `t_season_stats`, `t_career_season_stats`, `t_season_schedule`, `t_season_games`, `t_game_results`, `t_season_pitch_counts`, `t_season_player_condition` (all populated in a franchise league), and smb4sav reads them.
- 🔬 Shipped DBs (`assets/database/baseball`): master (176 template teams + user tables), Super Mega League
  `XXXXXXXX`, Legends `XXXXXXXX`, Creators Classic `XXXXXXXX`, empty `league-template` (91 tables, 36 franchise).
- Team attributes `t_team_attributes(teamLocalID, optionKey, colorKey, optionValueInt/Float/Text, optionType)`:
  ✅ **2 = home park** (B2 in game) (23 = home jersey style; the old "23 = home park" was wrong). Rows with `colorKey` = team
  colours (ARGB). ✅ (H1 2026-12-03) optionType 3 colorKey 0-4 = Uniform Color Scheme #1-#5, 77-80(+81) = Extra
  Colors; any ARGB value is shown exactly (no palette snapping), byte order ARGB; ✅ stored as linear RGB, shown sRGB-encoded (H2 grey test). In game: middle-click a swatch = free
  hue x brightness picker + 11-step saturation, no hex field. A pick is
  committed as u32 floor(linear*255); ✅ H5: replacing every heap copy of that u32 in memory (our runtime add-on, not released publicly) before saving puts an exact
  hex colour into the save.
  Full table: [option_keys.md](option_keys.md) (keys = Characters.mac option categories).
- Player keys: [option_keys.md](option_keys.md). Test league: "Mega Baseball League" (`1A2B3C4D`); never touch
  the user's franchise leagues.

## Registration, file identity and round trips 🔬 (2026-12-09)

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

Windows Steam 17068112, executable 1.0.67709.0, SQLite `user_version = 1625` in the sampled account and league
databases. The numeric child of `%LOCALAPPDATA%/Metalhead/Super Mega Baseball 4` contains the account saves.
Installed databases in `D3D12/assets/database/baseball` have raw SQLite framing. Account and league saves begin
with a zlib stream wrapping the SQLite image. Verify both the stream and the decoded SQLite magic.

- `master.sav.t_league_savedatas` registers league GUIDs independently from file presence. Two registrations
  with no file had `isMissing = 1`, and one intact local league file had no registration. Compare both sides.
- In all 29 sampled canonical files, the UUID in the filename matched `t_leagues.GUID` using
  `uuid.UUID(filename_guid).bytes`. Use `uuid.UUID(bytes=blob)` to display it. The little-endian Windows UUID
  representation did not match. League, Franchise and season GUIDs identify different records.
- A four-byte sibling `.hash` is distinct from the zlib Adler-32 trailer. Testing common CRC, Adler and digest
  values against the compressed and decoded bytes did not recover the sidecar value. The earlier community
  edited-save load above establishes one workflow. Behavior with missing or stale sidecars and edited Franchise
  saves remains unverified in this sample.
  *Cross-check (us): agrees with our note above (algorithm unknown); our edited saves loaded with the old `.hash`.*
- The second little-endian word in two additional `season-<GUID>.sav` files was much larger than the file.
  Both began with 17 and matched a `t_seasons.GUID`. Raw and wrapped DEFLATE probes failed. Treat the second
  word as an unknown field pending serializer confirmation. Preserve this file with its matching season
  when making a backup of an in-progress game.
  *Cross-check (us, 2026-12-12): our A3 note above reads that word as the unpacked size (285,522 for a 35,703-byte
  file) and finds the payload is no standard codec, which matches his failed DEFLATE probes.*

The League Import Tool documents checking registration against file presence, matching filenames to internal
GUIDs and blocking save operations while the game is running. These are companion-tool behaviors. The
retail writer's atomicity, recovery and cloud ordering remain open. [League Import Tool release notes](https://github.com/firstbaseman/smb4-league-import-tool/releases)

Open a disposable copy with `python -I tools/smb4sav.py check <copy.sav>` and inspect its schema with
`python -I tools/smb4sav.py schema <copy.sav>`. In SQLite, inspect `PRAGMA user_version`, `PRAGMA quick_check`,
`PRAGMA foreign_key_check`, and the views and triggers in `sqlite_schema`. For a write experiment enable
foreign keys on the connection, change one field in a copy, and repeat the checks after serialization and
compression. A one-point Franchise loyalty change survived this procedure. Game acceptance of that change
remains open. [Franchise schema and observations](franchise.md)

## Player and team identity 🔬 (2026-12-09)

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

- `t_baseball_players.GUID` is the current player key. The nullable `originalGUID` is a historical link.
  `t_baseball_player_local_ids` maps to the save-scoped integer used by options, colors, traits and other
  tables. Join GUIDs from the relevant league instance first and resolve names from option keys 66 and 67.
- `v_baseball_player_info` requires name and primary-position option rows. A player missing those rows can
  exist in the base table and be absent from the view. Secondary position and pitcher role may be absent.
  Observed option types 0 and 5 were integers, 4 text, and 6 real. Preserve their stored types.
- Use `v_league_teams` for league membership and `v_franchise_teams` for Franchise membership.
  `t_division_teams` determines division membership. Keep team GUID and team local ID separate.
- `t_lineups` identifies a team's lineup and `t_starting_lineups` its variants, including DH.
  `t_batting_orders` and `t_defensive_positions` join by starting-lineup ID and store player GUIDs.
  `t_pitching_rotations` joins by lineup GUID. A change of player team alone leaves these slots stale.

Portrait files have separate framing. See [portrait caches and scenes](../formats/portraits.md).

## CPU games and schedule results (2026-12-11)

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

🔬 In 2,021 regular-season result rows joined to their seasons, 1,819 had neither team in the
season's controlled-team set. The results supply team IDs and final scores, with nullable pitcher
IDs. The inspected saves had season and playoff player aggregates and lacked per-pitch and
per-game box-score tables. This is an observation from the sampled schema. A read-only results
import can use league GUID and local game result ID to distinguish records from different saves.
To link a recorded replay to an official result, verify the link against a known watched match.
The live recorder's match identifier is separate. [Watch Game evidence](../gameplay_telemetry.md)
