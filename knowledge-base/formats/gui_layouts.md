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

## Score bug and jumbotron pictures ✅ (2026-12-16)

Proven in game with `lab-hud-debug` (labelled colour pictures, 2 rounds, Tiger Den + Peril Point Watch Game):
- In-game HUD = `GUI_HUD.DAE` (StadiumShared, ~3 MB layout). The score bug is its nodes `TextHook_Team/ScoreHome/Away`,
  `WidgetHook_TeamLogo_01/02`, `WidgetHook_ScoreCountDot01_B01..04/S01..03/O01..03`, `TextHook_Outs/Inning`.
  ✅ Only picture of its own: `GUI_ScoreCountDot01.png` (StadiumShared, RGBA8 43×59, 6 mips; the game tints it,
  lit = brighter). ✅ (S2 2026-12-17) Its bar and score boxes ARE a picture: `GUI_HUD_MatchSummaryBG.png`
  (StadiumShared, BC7 1180×196; a copy in FrontEnd), the texture of the `BG` mesh under `GUI_HUD_MatchSummary1`
  (= the score bug); navy/gold test seen in game. Also under it: `GUI_PressureBG01.png` (pressure meter),
  `GUI_Arrow16.png` (Root; inning arrow), `GUI_TeamLogo_Sm.png`. Material tint = PParameterBuffer floats at
  object +224/228/232 (RGB; 23 distinct values in GUI_HUD; count dots 0.137 grey), +260 opacity-like; buffers are
  ssGUI.fx, texture = the buffer's user-fixup import. The S1 test below swapped the wrong blocks: swapping `GUI_Block01/02/03s/12`,
  `GUI_Notch01` (Root) and `GUI_Parallelogram02/03/04/07`, `GUI_LabelBG01`, `GUI_Line07`, `GUI_Block24`,
  `GUI_Block03`, `GUI_Block17`, `GUI_WhiteOpacityBG` changed menus (rows = Block03s, dialogs = Block17), not the bug.
- `GUI_ScoreBoard01` (StadiumShared) is a line score (innings 1-10, R/H/E) of coloured quads; not seen in this test.
- Jumbotron screen = the `Jumbotron.agx` layouts `GUI_Jumbotron_{PlayerInfo, HomeRun, GrandSlam, PizzaAd, KillerHotDog,
  BostonCrab, PyramidInvestments, HypnoticFood, Static}` (StadiumShared), the same in every park. ✅
  `GUI_JumboTron_BG01.png` (BC7 960×540) = the batter-vs-pitcher background. The park only owns the frame/body
  (e.g. Stadium21 `T_Jumbotron_Frame_ALB.png` ✅ test pattern seen; Motor Yard's is stub textures).
- ✅ GUI pictures are stored upside down like park textures (white top band showed at the bottom; not mirrored).
- `Root.mt` is a single-file archive (no index) holding generic GUI pictures; smb4mm's texture op handles it since
  2026-12-16 (whole file re-deflated, level 1).

Menu screens are Phyre clusters in **FrontEnd** (menus) and **StadiumShared** (in-game HUD, end-of-game tables):
`assets/gui/baseball/scenes/{Layouts,Widgets}/export/GUI_*/GUI_*.dae` (+ `animations/*.ags`). Extract one with
`python -I tools/mtarchive.py extract FrontEnd "GUI_Table_ModularRosterStats_Row/" out.phyre`.

## Mesh tint colours ✅ (S4 2026-12-17)
- Each GUI mesh material has an ssGUI parameter buffer (268 bytes): MaterialColor = linear RGB floats at +224
  (+236 = 1.0), opacity-like float at +260, the picture is the buffer's import. Reached node -> world matrix <- mesh
  instance -> material set -> material -> buffer (`smb4/guicolour.py`). Score bug defaults: arrows, BG, logos white;
  count dots #686868; pressure BG black; pressure boxes white at 0.1.
- In game with `lab-hud-colours` (dots red, arrows green, BG #8080FF, pressure BG magenta, boxes yellow): arrow green ✅,
  pressure BG magenta ✅, BG tint turned the grey score boxes blue (multiplies the picture) ✅; dots and pressure boxes
  unchanged (set by the game at run time).
- Text colours are in the shared Font2 objects, not in the layout.

## Where each part sits ✅ (S5 2026-12-17)
- Screen rectangle of a mesh = world matrix of its node x its local box. Local matrix = PNode +4 (16 floats, column
  major, translation at 12..14; PNode objects are 69 bytes), chained up m_parent. PWorldMatrix (48 bytes) is mostly
  blank in the file (filled at run time): don't use it. Box = PMeshInstanceBounds (26 bytes): m_min 3 floats at +0,
  m_size 3 floats at +13 (the two pointers take 1 byte each). Text spots = TextHook_* nodes (position + scale).
- Drawn from this (`smb4/guipreview.py`) the score bug matches the game; the jumbotron batter vs pitcher is close (its
  bands slide in, the game fills the BG quad (GUI_Temp01 -> GUI_JumboTron_BG01), player renders and logos).
- In game (a debug pack, S5): StadiumShared `GUI_PlayerCardCharacterBG` = the "Up to bat" card background ✅,
  `GUI_GradeTab` = its number tab ✅, `GUI_Stamp_Star02` = rating star (shape ours, colour set by the game). Menus'
  cards use the FrontEnd copies (unchanged). Legend background + highlight outline not seen yet.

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
