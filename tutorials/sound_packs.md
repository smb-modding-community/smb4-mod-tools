# Make a sound pack: a guide for players

> **Reading this in VS Code?** Press **Ctrl+Shift+V** to see it formatted.

A **sound pack** changes what you hear: bat cracks and glove pops, the crowd, the park, the music, the announcer and
the umpire. You don't need to know anything about game files. You find a sound, play it, and replace it with your own
WAV file. The pack is an ordinary mod that the **SMB4 Mod Manager** turns on and off.

**You need:** `SMB4ModManager.exe` from the **Releases** page (its **Make a Sound Pack...** button opens the Sound
Tool) and the game installed.

## Sound packs and online play

A sound pack only changes sounds, so it counts as looks-only: the mod manager's top bar stays **green** when only
looks-only mods are installed.

## Find a sound

1. The tabs split the game's sounds: **Bat & ball**, **Crowd**, **Stadium**, **Music**, **Announcer**, **Umpire**,
   **Players**, **Menus & HUD**, **Japanese**. The first time, the tool reads the game's sounds (a few seconds).
2. Each tab lists **groups**: sounds the game picks from together (for example the different bat cracks). Groups we
   have names for say what they are ("Bat break"); the others are numbered ("Umpire group 12"). Names get better in
   later versions without breaking your packs.
3. Click a group, then **▶** to hear a sound. Search finds group names and sound numbers.

The announcer has about 61,000 lines in small groups. Listening through them is slow; a later version will let you
pick from the sounds you just heard in a game.

## Replace it

- **Replace...** takes a **WAV** file (any bit depth, mono or stereo, any sample rate; MP3 isn't supported yet).
  **▶ yours** plays your sound, **Undo** puts the game's sound back.
- **Replace whole group...** puts one WAV into every sound of the group, so the game always plays yours.
- **"Also plays in: ..."** means the game uses that same sound somewhere else too: replacing it changes both.
- **Music** keeps the original's length: a longer song is cut, a shorter one is padded with silence (the tool says
  how long).
- A few sounds say **"can't be replaced yet"**: the game keeps their start inside a bank file.

## Save and share

Type a pack name and your name, then **Save**. The pack goes to your pack folder
(`%USERPROFILE%\SMB4 Texture Packs`, shared with texture packs) as `<Pack name>.zip`. Open it again with
**Open pack...** (or **Edit...** in the mod manager's **Packs...** window); saving again raises its version.
To share it, send the zip; your friend puts it in their pack folder.

## Turn it on

Mod manager → **Packs...** → pick your pack → **← Turn on** → **Done** → **Apply**. When two packs replace the same
sound, the one higher in "Turned on" wins.
