# Your first SMB4 mod: a step-by-step walkthrough

> **Reading this in VS Code?** Press **Ctrl+Shift+V** to see it formatted (headings, boxes, tables) instead of
> raw `#` and `|` symbols.

In this walkthrough you build one real mod from start to finish: **Apple Field with a shorter right field
(320 ft instead of 349 ft) and a new name in the menus.** It takes about 20 minutes and you won't need to draw or
record anything. You'll type text into one small file, and the mod manager does the rest.

Once you've done it once, every other mod (bats, sounds, logos) follows the same five steps:

| | What you do | Why |
|---|---|---|
| **1. Make** | create a folder with a `mod.json` file | the file describes what to change |
| **2. Check** | run `check` on the folder | finds mistakes before anything touches the game |
| **3. Install** | `add`, `enable`, `apply` | the mod manager changes the game's files for you, with backups |
| **4. Test** | play the game | see your change |
| **5. Restore** | `restore` | puts every original file back (always before playing online) |

---

## Words you'll see

- **Mod manager (`smb4mm`)**: the tool that installs and removes mods. You never copy game files by hand.
- **`mod.json`**: a small text file in your mod's folder. It lists the changes your mod makes.
- **Step (`op`)**: one change inside `mod.json`, such as "move a fence" or "rename a park". Each has a type:
  `fence`, `strings` (menu text), `texture` (an image), `wwise` / `stream` (a sound), `logo_component` (your logo in the logo editor;
  easiest with the SMB4 Logo Tool app `tools/smb4logo_app.py` or `tools/smb4logo.py`), `logo_slot` (a creator logo).
- **Terminal**: the PowerShell window where you type commands. Type (or paste) a command, then press **Enter**.

---

## Before you start (once)

**1. Install Python.** Python 3.13 from the Microsoft Store or python.org. Then in PowerShell:

```powershell
python -m pip install --user numpy pillow
```

**2. Open PowerShell in the tools folder.** Every command in this guide is typed there.

```powershell
cd "C:\path\to\the\tools\folder"
```

(The folder with `README.md`, `tools`, `docs` and `mods` in it. If you're reading this file, it's two folders up.)

**3. Check that the tools find your game:**

```powershell
python -I tools/smb4paths.py
```

You should see `game:` with your Super Mega Baseball 4 folder and `build:` with a number. If it says it can't find
the game, see [setup.md](setup.md).

**4. Read the safety note once.** Mods that change gameplay (fences, physics) are for **offline play only**: EA's terms don't allow mods, so playing
online with those risks your EA account. Mods that only change looks (textures, logos, sounds, menu text) are fine
online: the mod manager's top bar turns green when that is all you have installed. Details: [../knowledge-base/terms.md](../knowledge-base/terms.md). You'll always undo your mods with
`restore` (step 5) before going online.

---

## Step 1. Make the mod

### 1a. Create a folder for your mod

Keep your mods in their own folder, **not** inside the tools folder (updating the tools replaces that folder).

```powershell
mkdir "$env:USERPROFILE\SMB4 Mods\apple-short"
```

This makes `C:\Users\<you>\SMB4 Mods\apple-short`. The folder name is your mod's **id**: lowercase letters, digits
and `-` only.

### 1b. Look up what you're changing

The game calls Apple Field `Stadium01`. To see its fence distances today:

```powershell
python -I tools/phyrephys.py fence Stadium01 45
```

The `HR line ft` column shows the home-run distance at three angles: `0.0` = left-field line (338 ft),
`45.0` = straight-away center (417 ft), `90.0` = right-field line (349 ft).

To see the park names the game shows in its menus:

```powershell
python -I tools/smb4assets.py find "StadiumNames"
```

(If it says there's no catalog yet, run `python -I tools/smb4assets.py catalog` first; it takes about 2 minutes,
once.) You'll see `StadiumNames/Stadium01  Apple Field`. The left part is the **key** you'll change.

### 1c. Write `mod.json`

Open a new file in your mod folder with VS Code (or swap `code` for `notepad`):

```powershell
code "$env:USERPROFILE\SMB4 Mods\apple-short\mod.json"
```

Paste this in, put your name in `author`, and save (**Ctrl+S**):

```json
{
 "id": "apple-short",
 "name": "Apple Field short right field",
 "version": "1.0.0",
 "format": 1,
 "author": "your name",
 "description": "Pulls Apple Field's right-field fence in to 320 ft and renames the park.",
 "ops": [
  {"op": "fence", "stadium": "Stadium01", "distances_ft": {"left": 338, "center": 417, "right": 320}},
  {"op": "strings", "path": "localization/localization.en-US.mt",
   "set": {"StadiumNames/Stadium01": "Apple Field (Short)"}}
 ]
}
```

What each part means:
- `id` must match the folder name. `name` and `description` are what players see.
- `version`: bump it (`1.0.1`, `1.1.0`...) when you change the mod later. `format` is always `1`.
- `ops` is the list of changes. Here there are two:
  - the `fence` step moves Apple Field's home-run line, walls and foul poles: left and center stay as they are,
    right comes in to 320 ft;
  - the `strings` step changes the menu text for the key you looked up in 1b.

JSON is picky: keep every `"quote"`, put a comma between items, and no comma after the last item in a list.
Step 2 tells you if something's off.

---

## Step 2. Check it

```powershell
python -I tools/smb4mm.py check "$env:USERPROFILE\SMB4 Mods\apple-short"
```

The last line should say **SHAREABLE**. If it says **NOT SHAREABLE**, the lines above tell you what to fix. Fix
`mod.json`, save, and run `check` again until it passes.

---

## Step 3. Install it

**Close the game first.** Then run these three commands, one at a time:

```powershell
python -I tools/smb4mm.py add "$env:USERPROFILE\SMB4 Mods\apple-short"
```
```powershell
python -I tools/smb4mm.py enable apple-short
```
```powershell
python -I tools/smb4mm.py apply
```

- `add` copies your mod into the mod manager's library.
- `enable` marks it to be installed.
- `apply` installs it. First it snapshots your saves (to `%USERPROFILE%\SMB4 Mod Manager\save-backups\`) and backs
  up every game file it's about to change, so nothing is lost.

Prefer clicking to typing? `python -I tools/smb4mm_gui.py` opens a window with the same buttons.

---

## Step 4. Test it in the game

1. Start the game.
2. Go to **Exhibition** and pick any two teams.
3. On the park screen, go through the parks until you reach Apple Field. It should now be called
   **Apple Field (Short)**.
4. Play the game and watch the right-field wall: it's closer than before.

Note: the game's **Show Dimensions** chart is a fixed picture, so it still shows the old numbers. The real wall
and home-run line are the ones that moved.

**Want to change something?** Edit `mod.json`, then with the game closed run `add` again (same id = it replaces the
old copy) and `apply` again.

---

## Step 5. Restore

When you're done testing, and **always before playing online**:

```powershell
python -I tools/smb4mm.py restore
```
```powershell
python -I tools/smb4mm.py status
```

`status` should say `no game files changed by smb4mm`. Your mod stays in the library and stays enabled: `apply`
puts it back any time. To leave it out next time, `python -I tools/smb4mm.py disable apple-short`.

**That's the whole process.** 🎉

---

## Sharing your mod

Zip your mod folder (right-click it → **Send to → Compressed (zipped) folder**). Another player installs it with:

```powershell
python -I tools/smb4mm.py add apple-short.zip
```

then `enable` and `apply` as in step 3. Add a short `README.md` to the folder: what it changes, that it's for
offline play, and credit for any art you didn't make. [`mods/template/`](../mods/template/) has one to copy.

---

## Your next mod: other kinds of change

Every mod uses the same five steps. Only what goes in `ops` changes.

### Finding things to change

```powershell
python -I tools/smb4assets.py find "Bat" --moddable
```

This searches everything in the game by name. The second column is the step type that changes it. A blank
means it can't be modded yet (3D models, fonts, lighting).

```powershell
python -I tools/smb4assets.py export "Bat_Wood_ALB" "$env:USERPROFILE\SMB4 Mods\work"
```

This saves the original as a picture or sound (`.png` / `.wav`) so you can look at it or measure it. It also
writes `mod_snippets.json`, which contains the exact `ops` lines to paste into your `mod.json`.
**Never put the exported original in your mod**, even a slightly changed copy. `check` refuses it.

### Images and sounds: two ways

- **Your own file:** draw your own image at the same size (the export shows it, e.g. 1024x1024) or record your own
  sound (16-bit WAV). Put it in your mod folder and point the op at it: `"png": "textures/my_bat.png"` or
  `"wav": "audio/my_hit.wav"`.
- **Edit steps:** describe a change to the game's own file instead of shipping a file. The mod manager applies it
  to each player's own copy when they install the mod. For example:
  - images: `"edit": [{"levels": {"gain": 0.5}}]` (darker), `{"overlay": "art/logo.png"}` (paste your art on top),
    `{"fill": [0,0,0], "mask": "masks/m.png"}` (paint black where your mask is white);
  - sounds: `"edit": [{"gain_db": -6}]` (quieter), `{"lowpass": 3000}` (muffled), `{"mix": "audio/ping.wav"}`.

  Tip: some textures are near-grey and coloured by the game per player or team (the bat's wood is). Colour changes
  barely show on those; making them darker or lighter does.

### Ready-made examples to copy

- [`mods/examples/short-porch/`](../mods/examples/short-porch/): a park mod like this walkthrough.
- [`mods/examples/bat-stripes/`](../mods/examples/bat-stripes/): darker stripes on the bat (an edit step with a
  mask) plus a crisper hit sound.

Every step type and its options: [../mod-manager/mod_json_reference.md](../mod-manager/mod_json_reference.md).

### Where to look in the game

| Change | Where it shows | When it loads |
|---|---|---|
| bats, players | main menu, any game | when the game starts |
| sounds | anywhere they play | when the game starts |
| parks (fence, name) | Exhibition → park screen | when a game loads |
| logos (`logo_component`, `logo_slot`) | the logo editor | when the game starts |

The title screen and menus pick sounds and music at random. To be sure you hear yours, replace all of them.

---

## When something goes wrong

| You see | What to do |
|---|---|
| `the game is running` | close the game; the mod manager never changes files while it runs |
| `... is 512x512, texture is 1024x1024` | resize your image to the size the export showed |
| `NOT SHAREABLE ... identical to the game's own texture` | use your own art or edit steps, not the exported original |
| `changed by the game (update or verify)` | normal after a game update; the mod manager takes the new file as the original and re-applies |
| `the visible wall would only follow over N%` | parks 02, 04 and 07 only: add `"allow_partial_visuals": true` to the fence step if that's OK |
| `music track: fitted to its original length` | music plays for the original track's length; make yours the same length |
| `prefetched ... not supported yet` | that sound can't be replaced yet; pick another |
| a JSON error from `check` | look for a missing `"`, a missing comma, or an extra comma before `]` or `}` |
| the game looks or sounds unchanged | was the game closed during `apply`? Does `status` list changed files? For sounds, see the random-pick note above |
