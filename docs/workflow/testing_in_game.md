# Testing in the real game
**Loop:** back up (`smb4mm saves <label>`; apply/restore also snapshot saves) → build (debug-obvious change first) → game closed → install **with `smb4mm apply`** (package in
`mods/packages/`; see `mod_manager.md`) → `um win drive --proc explorer idle`
(ask the user if they're active) → launch → screenshot between every menu step → **send key screenshots to the user**
→ `smb4mm restore` → verify byte-identical (`python -I tests/run.py`) → log in MODLOG + update docs.
Count everything that matters in the shot (for example the fielders), not only the thing you changed.

**Never** accept EA agreements or notices (ask the user). Keep modded files away from online play.
The game connects to EA's servers on its own ("ONLINE" bottom right). **The user decided (2026-11-26, re-confirmed 2026-11-27 after the EA terms check, docs/terms.md) that tests may run while it is connected**; still never enter online modes (Online/Ranked/Join) with mods installed.

## Click points (2560×1440, full screen) ✅
- Title: Enter (0x0D). Main (2026-11-28 layout): PLAY! (196,584), HOW TO PLAY, Exit (186,944) → OK (1814,904);
  **Customization is inside PLAY!** (296,852). After a mouse click, send Down arrows one call at a time.
- Exhibition (252,224) → Watch Game (1279,870) → OK (1809,903); stadium ▶ (1758,842) ◀ (1215,842); Show Dimensions
  (2255,1170); Next / Play Ball (2321,85); lineup OK (1806,903). In game: Esc → End Game (1130,751) → OK (1809,903).
  Motor Yard = 5 × ▶ from Random.
- Customization list: use the Down arrow (0x28), not the wheel. Mega Baseball League = 4 downs, then Enter → Edit
  League → Enter → team grid (Moose EDIT preselected) → Enter → Edit Players = 2 downs + Enter.
- Player editor tabs (250/440/632/825/1012, 193); next player ▶ (2012,196). **Esc toggles the uniform preview**; use the
  on-screen BACK (120,1389).
- Team editing (B2 ✅): Edit League (840,694) → Moose EDIT (1100,357) → Team Visuals: Edit Team Logos (1276,786),
  Edit Uniforms (1276,890), Edit Players (1264,996), HOME PARK ◀ (1214,1108) ▶ (1760,1108); uniform Text Font ◀ (732,924)
  ▶ (1278,924); save prompt YES (1812,904). The league .sav is written at that YES (diff live copies, no restart).
  Editors save the whole team record. A hovering mouse cursor can eat Down-arrow presses in lists.
- Logo picker: Create Layer (220,406) ×2 → Image (600,406) → Props (1284,190); one wheel tick (-120) = one row.
- These ignore synthetic input: Bat Style ◀ ▶, previous-player ◀. Ask the user.
- Frames: `um win shot --exe supermegabaseball.exe out.png --scale 0.25` in a loop; `lab/stadium/exp1/sheet.py` makes
  contact sheets. 1-2 fps misses ball contact, so record video (`um win record`) for physics tests.

## B1: cluster writer in game (ready 2026-11-26, not run yet)
Target: loose single-stream `D3D12\assets\localization\localization.en-US.mt` (original sha1
`c30d66a55af244e5cf17b8aa17734e79f2f35ac2`, 360,828 B). Packages: `python -I mods/packages/make_writer_tests.py`
→ `lab/work/b1/packages/{writer-repack,writer-longname}`. Game closed, `smb4mm status` clean first.
1. Re-pack (content unchanged): `add` + `enable writer-repack` + `apply`, full launch. Main menu, Exhibition menus
   and park picker must read normally (Motor Yard = 5× ▶ from Random). Blank text / raw keys / crash = the game
   rejects our pack-type-5 fixup tables (fallback: `write(reuse_tables=True)` for unchanged tables).
2. Quit. `disable writer-repack`, `add` + `enable writer-longname`, `apply`, full relaunch (text is read at startup).
   Park picker must show **MOTOR YARD XL WRITER TEST**; other parks and menus unchanged. Optional 1-inning Watch Game.
3. Quit, `smb4mm restore`, check the sha1 above, then `disable` + `remove` both test mods. Screenshots for each step.
