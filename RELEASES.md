# Release notes

## 1.2.0 (2026-11-28): your own logos in the logo editor
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Logo import tool:** your PNG logos become pickable in the game's logo editor (team > Edit Team Logos > Create
  Layer > Image). The game can't take extra logo pieces, so each logo takes the place of a Mascot, Prop or Shape you
  choose (rarely used Props are suggested); it keeps its own colours, or follows the team colour if you want.
  - Mod manager: new **New logo mod...** button (pick PNGs, choose the piece each replaces, preview, Create mod).
  - Command line: `tools/smb4logo.py list | preview | new "My logos" logo.png[=<piece>] --add`.
  - New mod step `logo_component` (docs/workflow/mod_manager.md); player guide section "Your own logos".
- **Example:** `mods/examples/logo-xbl` puts the XBL league logo on the Pixel Shades prop.

## 1.1.0 (2026-11-28): first public release
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Mod manager** (`smb4mm`, window app and `SMB4ModManager.exe`): add mods from a folder or `.zip`, turn them on
  and off, set their order, Apply, Restore. Backs up every game file it changes and snapshots your saves first;
  re-applies after game updates. A red bar warns while mods are installed; closing asks to restore; a desktop
  shortcut restores in one click (`SMB4ModManager.exe --restore`).
- **What mods can change:** textures (`texture`, `loose`), embedded and streamed sounds (`wwise`, `stream`), menu
  text (`strings`), park fence distances (`fence`), creator logos (`logo_slot`). Images and sounds can be the
  modder's own files or **edit steps** applied to the player's own copy, so mods never ship game files.
- **Making mods:** `smb4assets` (catalog of 88,000+ items in your install, search, export), `smb4mm check`
  (valid and shareable?), a step-by-step first-mod guide, a mod template and two example mods.
- **Guides:** `docs/guide/players.md` (install mods, no typing), `docs/guide/first_mod.md` (make one).
