# Setting up on a new machine

Status: 🔬 offline (fresh clone + `setup_lab.py` → 24/24 tests, 2026-11-27, build 17068112). Not yet tried on a
second PC (that is step D4).

## Requirements
- Windows 10/11, Super Mega Baseball 4 installed through Steam (any Steam library folder).
- Python 3.13 with `numpy` and `Pillow` (`python -m pip install --user numpy pillow`).
- Optional: Blender 5.x (stadium geometry via OBJ), ffmpeg (videos).

## Steps
1. Clone the repo. Nothing from the game is in it.
2. `python -I tools/smb4paths.py --leagues`: shows the game folder, build, save folder (= your Steam ID) and leagues.
3. In the game, create a league named **Mega Baseball League** to use for save experiments (or pick another one, below).
   Never experiment on your real franchise leagues.
4. `python -I tools/setup_lab.py`: copies the five files the tests read out of YOUR install into `lab/` (≈340 MB,
   read-only on the game). A hash mismatch = a different game build: the tests then show which facts changed.
5. `python -I tests/run.py`: everything should pass. Missing inputs show as **SKIP** with the reason, never FAIL.

## Overrides (when detection picks the wrong thing)
Environment variables win over `smb4.local.json` (project root, gitignored), which wins over auto-detection.

| Env var | json key | Meaning | Auto-detect |
|---|---|---|---|
| `SMB4_GAME` | `game` | game folder (holds `D3D12\`) | Steam registry → `libraryfolders.vdf` → `appmanifest_1487210.acf` |
| `SMB4_SAVES` | `saves` | save folder | `%LOCALAPPDATA%\Metalhead\Super Mega Baseball 4\<SteamID64>`, newest `.sav` wins |
| `SMB4_TEST_LEAGUE` | `test_league` | league name, GUID prefix or `.sav` path | league named "Mega Baseball League" (must be unique) |

Example `smb4.local.json`: `{"game": "D:\\SteamLibrary\\steamapps\\common\\Super Mega Baseball 4", "test_league": "1A2B3C4D"}`

With a game folder set by hand (`SMB4_GAME` or `game`) the Mod Manager's Apply and Restore make no save backup, and say so: it could be a copy.

`FenceMod.ps1` and the legacy `BatMod.ps1` take `-GameDir` and also read `SMB4_GAME`.

## Notes
- `team_key2_is_home_park` assumes the test league has 20 teams with 20 different home parks (the author's setup).
  On a different league it may fail for that reason alone; the fact itself (key 2 = home park) is ✅ in game.
- The author's `lab/` holds 58 clusters; the round-trip test runs on whatever clusters `lab/` has (≥ 4).
