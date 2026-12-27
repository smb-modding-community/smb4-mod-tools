# Testing in the real game
**Loop:** back up the saves (`smb4mm saves <label>`) → build a debug-obvious change first → game closed →
test profile on (below) → `smb4mm apply` → make sure the player isn't using the PC → launch → screenshot between every menu step → show the
player the key shots → game closed → the player's own mods back (below) → write the result down with its status tag.

**Leave the game as you found it** (the player may have their own mods installed; `restore` alone takes those out too):
- Before: save the output of `smb4mm status` and `smb4mm profile list` (`*` = the active profile). Then `profile new lab-test`,
  `profile use lab-test`, and `enable` the test mods there.
- After, game closed: `profile use <their profile>` (this also applies it), `profile delete lab-test`. If no file was `modded`
  or `added` before, finish with `restore`.
- Check `smb4mm status` against the saved one: same enabled list in the same order, same `modded` and `added` files (extra
  `original` lines are fine).

Count everything that matters in the shot (for example the fielders), not only the thing you changed.

**Never** accept EA agreements or notices (ask the user). Keep modded files away from online play.
The game connects to EA's servers on its own ("ONLINE" bottom right); disconnected (Steam offline) is safest.

## Click points (2560×1440, full screen) ✅
- Title: Enter (0x0D). Main (2026-11-28 layout): PLAY! (196,584), HOW TO PLAY, Exit (186,944) → OK (1814,904);
  **Customization is inside PLAY!** (296,852). After a mouse click, send Down arrows one call at a time.
- Exhibition (252,224) → Watch Game (1279,870) → OK (1809,903); stadium ▶ (1758,842) ◀ (1215,842); Show Dimensions
  (2255,1170); Next / Play Ball (2321,85); lineup OK (1806,903). In game: Esc → End Game (1130,751) → OK (1809,903).
  Motor Yard = 5 × ▶ from Random.
- Team screen: remembers the last teams; use the mouse only (**arrow keys change the player's Ego**). Join home
  (2092,962), home team ◀ (1815,663) ▶ (2381,663), away ◀ (178,663) ▶ (745,663), Ready (2256,1040).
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

