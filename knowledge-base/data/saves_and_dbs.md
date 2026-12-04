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
