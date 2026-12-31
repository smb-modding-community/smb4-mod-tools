# Installing SMB4 mods: a guide for players

> **Reading this in VS Code?** Press **Ctrl+Shift+V** to see it formatted.

This guide is for you if you just want to **use** mods other people made: new bat looks, sounds, park changes,
logos. You won't need Python or any typing. (Want to make your own? See [first_mod.md](first_mod.md).)

## Read this first

- **Gameplay mods: offline play only.** EA's terms don't allow modified game files. Playing online or ranked with
  gameplay mods (fences, physics, stadium shapes) or add-ons installed could put your EA account at risk: **restore
  the original files before going online** (step 5 shows how; it's one click). Mods that only change looks
  (textures, texture packs, logos, sounds, menu text) are fine online: when the top bar is **green** that is all you
  have installed. More detail: [../knowledge-base/terms.md](../knowledge-base/terms.md).
- Mods are never the game's own files. The mod manager builds each change from **your** copy of the game, keeps a
  backup of every file it touches, and snapshots your saves first.
- Only install mods from people you trust, the same as any download.

---

## 1. Get the mod manager

Download **`SMB4ModManager.exe`** from the **Releases** page and put it anywhere you like (for example in a folder
`SMB4 Mods` in your Documents). It is one program with everything (from 2.2.0): the mod manager, and its **Make a
Texture Pack...** and **Make a Logo...** buttons open the Texture Tool and the Logo Tool as more windows. No
installer: double-click `SMB4ModManager.exe` to start.

Version 2.0 has a new look: dark window, mods in a table with switches, search and category filters. It uses
Microsoft Edge WebView2, which is part of Windows 10 and 11. On a PC without it, the program says so and gives the
download link.

Windows may show **"Windows protected your PC"** because the program isn't signed. Click **More info → Run anyway**
if you got it from a source you trust.

It finds Super Mega Baseball 4 by itself. If the Game Folder box says **NOT FOUND**, click **Change...** and pick the
game's folder (usually `C:\Program Files (x86)\Steam\steamapps\common\Super Mega Baseball 4`).

## 2. Add a mod

**Released mods (1.7.0+):** click **Get Mods...**, pick a mod, click **Get**. The manager downloads it, checks it and
adds it to your list (turned off). The same list is on the repo's [mods page](../mods/README.md). The **Uniform stains** mod has [its own guide](uniform_stains.md).

Mods from somewhere else come as a **`.zip` file**. You don't need to unzip it.

1. Click **Add Mod (.zip)...** and pick the file. (Already unzipped? Use **Add Mod Folder...** and pick the folder
   with `mod.json` in it.) Texture packs go in their own folder instead: drop the zip in
   `%USERPROFILE%\SMB4 Texture Packs` and turn it on with **Texture Packs...** (see `texture_packs.md`).
2. The mod appears in the list. Click it to read what it does and who made it (the line under the list). The
   **Category** column and the filter buttons (Stadiums, Uniforms & Logos, Gameplay, Texture Packs) help find it;
   the search box looks through names, authors and categories.

## 3. Turn mods on

- Click a mod's switch (or select it and click **Turn On / Off**). A green switch means it will be installed;
  **Enable All** / **Disable All** do the whole list.
- Several mods can be on at once. If two change the same thing, the one **lower in the list wins** (the Priority
  number: higher wins). Drag a mod by its handle (or turn on **Reorder Mode** and drag the row), or use **Move Up** /
  **Move Down**. Texture packs always stay at the bottom.
- Mods that change the same thing get an amber row and **"Overlaps ..."** in the last column; an orange tag shows
  the park a stadium mod changes. **Check Compatibility** lists every overlap and any mod made for another game
  version.

## 4. Install and play

1. **Close the game.**
2. Click **Apply Changes**. The log opens at the bottom, shows what it's doing and says **done.** when finished.
   **Apply Changes & Launch Game** does the same, then starts the game through Steam (only when it worked).
3. The bar at the top turns **red: "MODS ARE INSTALLED"**. That's your reminder to play offline. (Green means only
   looks-only mods are installed: fine online.)
4. Start the game and play offline.

Where to look: bats and players show on the main menu, parks when you start a game there (Exhibition), logos in the
logo editor. Sounds play where they normally would; menu sounds and music are picked at random, so you
may need a few tries to hear a new one.

## Your own logos (SMB4 Logo Tool)

![The Logo Tool with two logos: one kept in its own colours, one coloured in the game (sample pictures, not the game's)](img/logo_tool.png)

The **SMB4 Logo Tool** (the mod manager's **Make a Logo...** button opens it) turns your PNG logos into a
mod, no typing needed:

1. Open it and click **Add logo PNGs...** (as many as you like; the game file has 439 pieces to replace).
2. For each logo, **Choose...** the Mascot, Prop or Shape it replaces from pictures of the game's own pieces (the game
   can't take extra ones, so your logo takes that one's place). Rarely used Props are suggested; any team already
   using the one you pick shows your logo instead while the mod is on.
3. **Name in the game:** type the name the game should show for it (for example your league's name).
4. **Colours:** *keep my logo's colours* shows it exactly as drawn (pick a Mascot or a Prop for this; Shapes can't). *Colour it in the game, like the built-in
   pieces* lets the logo editor recolour it: for each of your logo's colours choose **Colour 1**, **Colour 2** or
   **Keep as is** (the preview shows it with example colours). In the game you then pick Colour 1 and Colour 2 for
   that layer like for any piece (team colours or any colour). For two colours choose a piece with 3 layers (the
   picker says "2 colours + kept outline" when you hover it).
5. Give the mod a name and click **Save mod**. With **"Add it to the SMB4 Mod Manager"** ticked it appears in the mod
   manager's list, turned on; close the game and click **Apply changes** there. A `.zip` is saved next to it in
   `%USERPROFILE%\SMB4 Mods` to share with others.
6. In the game: Customization > a league > a team's **Edit Team Logos** > **Create Layer** > **Image**, then pick the
   piece you chose. Save the logo as usual.

Transparent PNGs work best; the logo is trimmed, fitted into a square and centred. Logos you saved stay pointed at
that piece: with the mod off they show the original piece again.

**Logos in their own colours made with 2.16.0 or older:** the game saved those teams without a colour for the logo. All is well while
that logo mod is in the game, but once it is out, opening **Edit Team Logos** for such a team crashes the game. Click **Apply changes** with the mod
turned on and the team can be edited again. To move to a logo made with 2.16.1 or newer, keep this order:

1. With the **old** mod applied, open **Edit Team Logos** for each team that uses the logo, delete that logo's layer and save.
2. Close the game, make the logo again in the Logo Tool, save it and click **Apply changes**.
3. In the game, add the logo to the team again.

## Your own textures (SMB4 Texture Tool)

The **SMB4 Texture Tool** (the mod manager's **Make a Texture Pack...** button opens it) makes a stadium pack or an equipment pack
(gloves, cleats, bats, catcher's gear, the ball) from your own pictures. Texture packs only change looks,
so they are fine for online play (the top bar turns green). In 2.12.0 and older, packs with a sleeve logo, one-team gear or a gear
look still turn the bar red. Guide: [texture_packs.md](texture_packs.md).

## 5. Restore before playing online

Any of these puts every original game file back. Your mod list is kept, so **Apply Changes** reinstalls them later.

- **Restore Originals** button in the mod manager.
- **Closing the mod manager** while mods are installed asks: "Restore the original files now?" Click **Restore and
  close**.
- **One click, without opening anything:** click **Restore Shortcut** once. It puts a
  **"Restore SMB4 originals"** icon on your desktop. Double-click it before going online; it says
  "Safe to play online" when done.

When the top bar says **"Game files are original"** (blue-grey), you're clear to play online.

---

## Good to know

- **Updates (versions after 2.3.2):** when a newer version is out, the mod manager shows **"Version X is out"** in
  the bottom right: **Update** downloads it, checks it against the release's checksum, swaps the program and starts
  the new one (your mods, list and settings stay). **Release notes** opens the release page, **Later** hides it until
  next start. Only full releases are offered, not test (pre-)releases. If the program's folder can't be written to,
  the release page opens instead. Turn the check off with **Check for updates** under *Program* on the right. Close
  the Texture Tool and Logo Tool windows first. Offline, nothing is shown.

- **Game updates:** after Super Mega Baseball 4 updates, open the mod manager and click **Apply changes** again.
  It notices the new files, takes them as the new originals, and reinstalls your mods. A mod made for an older game
  version usually still works; if one doesn't, the log says which.
- **Steam "Verify integrity of game files"** also puts the original files back. That's fine; click Apply changes
  to reinstall your mods.
- **Updating from version 1.4 or older:** the mod manager now keeps its list in `%USERPROFILE%\SMB4 Mod Manager\state`
  and moves your old list there the first time it starts. If it says the old lists disagree about installed files,
  open your old version, click **Restore originals**, then start the new one again.
- **Your saves** are snapshotted before every Apply and Restore, in `%USERPROFILE%\SMB4 Mod Manager\save-backups\`
  (the last 20 are kept, and 20 more you or the tools made by name). Only for the game folder Steam knows: with another folder the
  log says that your saves were not backed up. If the backup fails, Apply stops; Restore goes on, because it doesn't touch your saves.
- **Removing a mod:** turn it off, click **Apply changes**, then **Remove mod**.
- **Uninstalling the mod manager:** click **Restore originals**, close it, then delete the exe and the folder
  `%USERPROFILE%\SMB4 Mod Manager` (its list, file backups in `state`, and save snapshots). Version 1.4 and older
  used `%LOCALAPPDATA%\smb4mm` instead; delete that too if it is there.

## When something goes wrong

If a button stops with "Something went wrong, so that last step did not finish", the details are in
`%USERPROFILE%\SMB4 Mod Manager\errors.log`. Send that file with your report (since 1.10.1).

| You see | What to do |
|---|---|
| "the game is running" | close the game first; the mod manager never changes files while it runs |
| top line says NOT FOUND | click **Change...** and pick the game's main folder |
| a mod looks or sounds unchanged | was the game closed when you clicked Apply? Is its ✔ on? Is another mod lower in the list changing the same thing? |
| "the game updated some modded files" | click **Apply changes** |
| an error box when applying | the log at the bottom says which mod and why; turn that mod off and Apply again, and tell its author |
| something seems broken in the game | click **Restore originals**; the game is then exactly as installed |
