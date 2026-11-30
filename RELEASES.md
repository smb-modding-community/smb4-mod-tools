# Release notes

## 1.4.1 (2026-11-29): one mod list for every program
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- The mod manager window, the command line and the Logo Tool now keep **one** mod list, in
  `%USERPROFILE%\SMB4 Mod Manager\state`. Before, a Microsoft Store Python's command line kept a separate list
  (Windows redirects that app's AppData), so it could miss mods installed with the window.
- The first start moves the old list (`%LOCALAPPDATA%\smb4mm`) over once, checking every file. If older lists
  disagree about what is installed, it stops and asks you to Restore with the old version first.

## 1.4.0 (2026-11-28): custom logos coloured like the built-in pieces
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Logo Tool: "colour it in the game, like the built-in pieces".** For each of your logo's colours choose
  Colour 1, Colour 2 or Keep as is (preview included). In the game's logo editor the logo then gets the same two
  colour chips as any built-in piece: team colours or any colour from the palette; kept parts stay as drawn. Pick a
  piece with 3 layers for two colours (the piece picker shows each piece's colours). Command line: `--game-colours`.
- New `layers` form of the `logo_component` mod step (one picture per piece layer); such mods are `"format": 2`, so
  older mod managers say they need a newer version. **Update the mod manager to 1.4.0** to install them.

## 1.3.0 (2026-11-28): SMB4 Logo Tool as its own app
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **SMB4 Logo Tool** (`SMB4LogoTool.exe`, separate download): add your PNG logos, choose which Mascot, Prop or Shape
  each one replaces **from pictures of the game's own pieces**, and give it the **name the game should show**. Save
  makes a mod (folder + `.zip` to share) and can add it to the mod manager, turned on. As many logos per mod as you
  like. Command line: `tools/smb4logo.py new "My logos" "logo.png=Pixel Shades=My Name" --zip --add`.
- New `label` option for the `logo_component` mod step (renames the piece in every game language).
- **Mod manager 1.3.0:** the logo window moved out into the Logo Tool; the mod list updates when the Logo Tool
  adds a mod.

## 1.2.0 (2026-11-28): your own logos in the logo editor
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Logo import tool:** your PNG logos become pickable in the game's logo editor (team > Edit Team Logos > Create
  Layer > Image). The game can't take extra logo pieces, so each logo takes the place of a Mascot, Prop or Shape you
  choose (rarely used Props are suggested); it keeps its own colours, or follows the team colour if you want.
  - Mod manager: new **New logo mod...** button (pick PNGs, choose the piece each replaces, preview, Create mod).
  - Command line: `tools/smb4logo.py list | preview | new "My logos" logo.png[=<piece>] --add`.
  - New mod step `logo_component` (mod-manager/mod_json_reference.md); player guide section "Your own logos".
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
- **Guides:** `tutorials/players.md` (install mods, no typing), `tutorials/first_mod.md` (make one).
