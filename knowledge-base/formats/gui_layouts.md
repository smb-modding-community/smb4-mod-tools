# GUI layouts and stats tables 🔬 (2026-11-29)

The [native HUD observations](../gameplay_telemetry.md)
cover event-populated home-run banners. [Portraits and title scenes](portraits.md) covers character rendering.

## Jumbotron home-run animation 🔬 (2026-12-04)

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

The `GUI_Jumbotron_HomeRun` layout in `StadiumShared` references 16
`GUI_JumboTron_MadBall_####.png` frames. Each has a bottom-up 2048 × 2048 BC7 sRGB payload and 12 mip
levels. The layout's 60 Hz opacity tracks time mouth poses and the lead-in. A local decode and
playback check exercised ticks 120–273. Full in-game composition and audio were outside that test.
See [Motor Yard visual geometry](stadium_visual.md) for the separate display mesh.

Menu screens are Phyre clusters in **FrontEnd** (menus) and **StadiumShared** (in-game HUD, end-of-game tables):
`assets/gui/baseball/scenes/{Layouts,Widgets}/export/GUI_*/GUI_*.dae` (+ `animations/*.ags`). Extract one with
`python -I tools/mtarchive.py extract FrontEnd "GUI_Table_ModularRosterStats_Row/" out.phyre`.

## What a layout holds 🔬
- Only **nodes, meshes, materials and animations**: named hooks where the code puts widgets and text.
- Stats tables are **generic numbered slots**, e.g.
  - `GUI_Table_ModularRosterStats_Header`: `WidgetHook_Table_CellHeader1x_01..22`, one `CellHeader3x_01` (name),
    `WidgetHook_Arrow02_StatsL/R` (the page arrows).
  - `GUI_Table_ModularRosterStats_Row`: `WidgetHook_Table_CellEntryPlayerName` + `CellEntryText01_01..22`.
  - `GUI_Table_ModularRosterStats_22`: header + 22 row hooks. Same pattern for `ModularCareerStats_19`,
    `LeagueLeaders*` (`TextHook_01..08`), `GameEndStatsBatting/Pitching*`.
- **No stat names and no text keys** in the layouts (0 hits for `Stats/`, `AVG`, `BABIP`, `Glossary`). Which stat
  goes in which column, and its value, is decided by the game's code.

## What a data mod can change 🔬
- **Column labels**: text keys `Stats/*Header` (e.g. `Stats/StolenBasesHeader` = `SB`), `Glossary/*/Abbreviation`
  and `/Full`, `PlayerStatistics/*` (op `strings`). Only the label changes; the number under it stays the game's.
- The game already has headers for BB%, SO%, XBH%, XBH, AB/HR, P/IP, SO/BB, TB, TBF, BABIP, WHIP (shown on its own
  stats pages). New computed stats (wOBA, wRC+, FIP, WAR) **can't** be added by data files.
- Layout geometry (slot positions) is data, so slots could be moved or hidden, but not given new content.
