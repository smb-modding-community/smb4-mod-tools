# Uniform stains

Players get dirty: whoever slides or dives gets marks of dirt, grass or artificial turf on the uniform. Name and
number stay readable. Only tested outside the game: more slides give more marks, a fresh uniform is clean, and in the next match everyone starts clean.

It changes looks only, so we treat it as fine online, like texture packs: the mod manager shows its green bar. It does that with a small
helper program next to the game, and we haven't tried it in an online match yet. What EA's terms say about mods is in `NOTICE.md` of this project. Made for game build 17068112 (Steam, Windows).

## Put it in
You need **Mod Manager 2.17.0 or newer**. Close the game first.

1. In the Mod Manager click **Get mods...**, find **Uniform stains** and click **Get**. (Or download `uniform-stains-0.1.0.zip` from the
   [`mods` release](https://github.com/smb-modding-community/smb4-mod-tools/releases/tag/mods) and use **Add mod (.zip)...**.)
2. Turn it on in the list and click **Apply**.

The first Apply takes about a minute longer, because the mod manager reads all parks and clothes of your game. It does that again when a mod changes
a park or the clothes.

## In the game
- The marks show a few seconds after the slide or dive, often only after the camera changes.
- What the mark looks like depends on the ground: dirt, grass or artificial turf. Only **Bingata Bowl** counts as artificial turf.

## Take it out
Close the game, turn the mod off and click **Apply**. **Restore originals...** takes it out too, together with all your other mods.

## Not together with the hex colour box
Both use a file with the same name, `version.dll`, next to the game's program, so only one can be in. The mod manager never touches the colour box: with
the box there, Apply stops and says so, and nothing is changed.

- **You want the stains:** remove the [hex colour box](hex_colours.md) first. Colours you saved with it stay. Then click **Apply**.
- **You want the colour box:** turn the stains off and click **Apply** first, then put the box in.

## After a game update
The mod only works with the game version it was made for. After an update it does nothing until there is a new version of the mod.
**Apply then stops for all your mods** and says that the stains don't fit this version of the game. Turn the stains off and click **Apply**: your other
mods go in as usual. When a new version is out, get it with **Get mods...** (it may need a newer Mod Manager too).

## What we have seen in the game, and what not
**Seen:** after a dive, green marks on both knees in a close-up. Two matches without a crash.

**Not seen in the game yet:**
- marks of a slide up close
- marks from artificial turf
- a night game
- everyone clean again in a second game
- marks from far away
- whether the game stutters

Putting it in with the Mod Manager was tested on a copy of the game, not in the real one.

## If your antivirus blocks it
Windows Defender or another antivirus may take the mod's `version.dll` for something bad and remove it. **Don't switch your protection off.** Turn the
mod off, click **Apply**, and [report it to the project](https://github.com/smb-modding-community/smb4-mod-tools/issues) with the name of the antivirus and what it said.
