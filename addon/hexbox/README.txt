SMB4 hex colour box 1.0.1 (unofficial, OFFLINE ONLY)
=====================================================

Gives Super Mega Baseball 4's team colour picker an exact hex colour, like #1E5AA8.

INSTALL (game closed)
  Copy version.dll into the folder that holds SuperMegaBaseball.exe
  (Steam: right-click the game > Manage > Browse local files).

USE
  1. Team editor > Color Palette. Middle-click the swatch you want to change, then click any colour
     in PICK A COLOR (it closes).
  2. Press Ctrl+Shift+H. A small window opens over the game.
  3. Type the colour (#1E5AA8) and press Enter. The window says what it replaced.
  4. Reopen the palette to check the colour, then BACK > YES to save the team.
  The game stores colours in 8-bit linear light, so very dark shades can come out 1-3 steps off
  (#1E5AA8 shows as #1C5AA8). Saved colours stay without the add-on.
  "Too common to change safely": a very bright colour (like pure orange) is already used in many
  places in the game's memory. Keep the box open, pick a slightly different shade, press Enter.

REMOVE (before ANY online or ranked play)
  Close the game, delete version.dll and the smb4hexbox folder next to the exe.
  The mod manager's status warns while it is there.

What it does: it only changes the colour you just picked, in the game's memory, while the game runs.
It never changes game files or code. Nobody has tested what online play does with colours the picker
can't make, so keep teams coloured this way for offline play.
Not affiliated with EA or Metalhead. MIT licence. Source: addon/hexbox in
https://github.com/smb-modding-community/smb4-mod-tools
