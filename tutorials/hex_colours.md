# Exact team colours (hex colour box)

The game's colour picker has no hex field, so you can't type `#1E5AA8` and get exactly that colour. The
**hex colour box** is a small add-on that adds one. ✅ Tested in game (build 17068112): two colours set and saved
exactly, with this public add-on too (2026-12-11).

> **Offline only.** The box sits next to the game exe as `version.dll` while you use it. Remove it before any online
> or ranked play. Nobody has tested what online play does with colours the picker can't make, so use teams coloured
> this way offline.

## Get it
- **Mod manager:** *Get mods...* lists it with a link here. It isn't a mod-manager mod, so you install it by hand.
- **Download:** `hexbox-1.0.1.zip` from the repo's [`mods` release](https://github.com/smb-modding-community/smb4-mod-tools/releases/tag/mods).
- **From source** (needs [Zig](https://ziglang.org), `winget install zig.zig`): `python -I tools/hexbox.py build`.

## Install (game closed)
Not together with the [uniform stains](uniform_stains.md) mod: both use a file called `version.dll`. Turn the stains off in the Mod Manager and
click **Apply** first.

Copy `version.dll` into the folder that holds `SuperMegaBaseball.exe` (Steam: right-click the game > *Manage* >
*Browse local files*). Or: `python -I tools/hexbox.py install`.

## Use
1. Team editor > **Color Palette**. Middle-click the swatch you want to change, then click any colour in
   **PICK A COLOR** (it closes).
2. Press **Ctrl+Shift+H**. A small window opens over the game.
3. Type the colour (`#1E5AA8`, `1e5aa8` or `#F00`) and press **Enter**. The window says what it replaced.
4. Reopen the palette to check, then **BACK > YES** to save the team.

Saved colours stay after you remove the add-on.

**Why the shown colour can be 1-3 steps off:** the game stores colours as 8-bit *linear* light and shows them
converted to sRGB (what hex codes use), so very dark shades can't be stored exactly. `#1E5AA8` is stored as
`0xFF031A64` and shows as `#1C5AA8`. The box picks the stored value that shows closest to what you typed.
`tools/smb4/hexcolour.py` does the same maths.

**If it refuses:** "No colour pick found" means no pick was made yet (step 1). "Can't tell which colour is your pick"
means: keep the box open, make the pick again, press Enter. "Your pick ... is too common to change safely" means
you picked a very bright colour (pure orange did this in testing) that the game already holds in many places, so the
box won't touch it. Keep the box open, pick a slightly different shade, press Enter. (Version 1.0.0 called this
"No fresh pick found".)
With the box in front, your first click in the game only switches back to it; click again. Its log is `smb4hexbox\hexbox.txt` next to the exe.

## Remove (before online play)
Game closed: delete `version.dll` and the `smb4hexbox` folder next to the exe, or `python -I tools/hexbox.py
uninstall`. `smb4mm status` warns while it is there.

## How it works
When you make a pick, the game keeps it as about 6-10 copies of one 32-bit ARGB value in its memory. The box
finds the picker's "Chosen Color" values, picks the one that is new since you opened the box (the UI's own grey
values are always there), and replaces only that value's copies with the hex colour's stored bytes. It never
changes game files or code and reads nothing from the exe. Source: `addon/hexbox/` (C, MIT).
