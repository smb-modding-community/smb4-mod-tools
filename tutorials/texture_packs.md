# Make a texture pack: a guide for players

> **Reading this in VS Code?** Press **Ctrl+Shift+V** to see it formatted.

A **texture pack** changes how things look: a park's walls, ads and seats, or a player's bat, gloves, cleats,
catcher's gear and the ball. You don't need to know anything about game files. You pick a piece from pictures,
paint it (in the tool or in your own photo editor), and save. The pack is an ordinary mod that the **SMB4 Mod
Manager** installs and removes.

**You need:** `SMB4ModManager.exe` from the **Releases** page (its **Make a Texture Pack...** button opens the
Texture Tool) and the game installed.

## Texture packs and online play

A pack only changes looks. When every mod you have installed is a looks-only mod (texture packs, logos, sounds, menu
text), the mod manager's top bar turns **green** and says **"Mods are installed: All mods are suitable for online
play"**. If the bar is **red**, something installed changes how the game plays (for example a park's size) or a
file sits next to the game's program: restore the originals before going online.
(Green is this project's judgement for looks-only mods; EA's terms themselves are unchanged.)

**Sleeve logos, gear for one team and gear looks count as looks-only too** (from 2.13.0; 2.12.0 and older show a
red bar for them). They add rules to the game's own list of what each team wears. Tried in an online game: the hockey
mask, gear colours and sleeve logos. Not tried online yet: the moulded guards, gear for one player and pictures for one team.
Red bar after updating the program? Click **Apply Changes** once.

## 1. A stadium pack

![The Texture Tool making a stadium pack: wall panels A1 to C2 on the outfield wall (sample pictures, not the game's)](img/texture_tool_stadium.png)

1. In the mod manager click **Make a Texture Pack...**, then **Stadium pack**.
2. Pick the **Park**, then a **piece** on the left (outfield wall, ad boards, seats...). The picture shows where the
   panels of that piece go. The outfield and foul-side walls of every park have ready-made **panels** (one per ad
   spot, labelled A1, B1...): click one to fill exactly that spot.
3. Change the piece, either way:
   - **Put a picture here...**: click a panel (or drag a box on the picture), then pick your picture.
     Choose **fit** (whole picture), **fill** (crop to the box) or **stretch**.
   - **Edit in my photo editor**: the tool opens the whole piece as a picture in your editor. Paint, save, come back;
     the tool picks up the change.
4. **Undo last**, **Reset this piece** and **Start from blank** are there if you go wrong.
   Click **3D** (next to **Flat**, above the picture) to see your picture where it sits in the park, at every place
   it is used, inside a see-through grey park: drag to turn, right-drag to move, scroll to zoom, **Prev** / **Next**
   to visit each place. The first time a park opens in 3D the tool reads it from your game (a few seconds); after that
   it is quick. Pieces marked **Not used here** in the list don't show anywhere in that park.
5. Type a **Pack name** and **Made by**, then click **Save and add to mod manager** (or **Save pack**: you get
   `<Pack name>.zip` in your pack folder, ready to share).
6. In the mod manager: close the game, click **Apply changes** (the new pack is turned on at the top of
   **Texture packs...**). Start an Exhibition game at that park.

**Mowing pattern** (in the **Field** group) is the park's grass stripes, shown in grey: lighter grey = a lighter
stripe, darker grey = a darker stripe. Paint stripes, checks or circles in grey; colour turns into grey. The
faint brown parts are where no grass grows (infield dirt, base paths, track, outside the field): they are there so
you can see where you are, and painting there does nothing. Every park has one except
Peril Point (artificial turf).

The last entry of the Park list, **Score bug & jumbotron**, holds the score bug's count dots and the jumbotron
screens of every park: see [Score bug and scoreboard pictures](score_bugs_and_scoreboards.md).

### Stickers: one picture in one spot

A **sticker** is your own picture (a PNG; see-through parts stay see-through) placed in **one** spot instead of
everywhere a piece shows. A park can have up to **16 stickers** in one pack. Stickers are ✅ seen in the game
(Motor Yard: field stickers in day, evening and night, a wall sticker); other parks are 🔬 checked offline only. Around a wall sticker's see-through parts you see the park's own stock panel, even if a pack repaints that wall.


- **Field sticker (a logo on the grass).** At the top of the piece list, in the **Stickers** group, click
  **Add a Sticker...** and pick your picture. The tool shows the field from above (centre field is up).
  - **Drag** the sticker to move it; drag a **corner** to resize it (the picture keeps its shape unless you tick
    **Stretch**). The **Turn** slider turns it. Or type numbers in **Across**, **Deep**, **Width**, **Height** and
    **Turn** (metres and degrees).
  - **Paint look** on: soft, slightly ragged edges, as if painted on the grass. Off: crisp edges.
  - **Undo Last** and **Remove Sticker** are under the numbers.
  - A sticker must lie **on grass** and must not cover **home plate, a base or the pitching rubber**. If it does,
    the tool says no and leaves it where it was.
- **Wall sticker (a picture on one wall panel).** Pick a wall piece, tick **Only this spot**, and click the
  panel. Then use **Prev** / **Next** under the 3D view to step through the places and spots of that panel; the
  tool shows "Place p of n · spot k of m". When the spot you want is picked, click **Put a Picture Here...** and
  choose your picture. (Clicking it before a spot is picked only shows a prompt and switches to 3D.) The picture
  keeps its shape on the panel.
- Stickers show in the **3D** view too.
- Save as in step 5. The pack keeps its stickers: reopen it with **Edit...** or **Open a pack...** and change them.
- The tool always builds a pack from the **stock park**, even if another mod is installed. If a mod you use has
  changed that park (removed the spot a sticker needs), applying says so plainly and the rest of the pack still
  works.
- A sticker pack only adds its own pictures, so it counts as **looks-only** (green bar, fine online).

## 2. An equipment pack

![The Texture Tool making an equipment pack: the chest protector's red, green and blue colour zones (sample pictures, not the game's)](img/texture_tool_equipment.png)

1. Click **Equipment pack**. Pick a piece of gear on the left (catcher's gear, gloves, cleats, bat paint, stripe or
   grip, the ball).
2. Gear is **painted in colour zones**. The game fills each zone with the colours of the player or team. Click
   **Edit in my photo editor** and paint with:
   - **red** = zone 1, **green** = zone 2, **blue** = zone 3 (the names next to them say what each is, for example
     "Leather", "Laces", "Sole");
   - **black** = no colour there.
   - **Paint only what you want to change.** Every spot you leave as the tool gave it to you keeps the game's own
     colours. White counts as "left as it was" (the picture starts white), so use black to remove colour.
   - Tick **Show where the game puts each colour** to see the zones on the gear.
3. The preview shows your paint in example colours. The **ball** is different: what you paint is what you get.
4. Some pieces say **"Every player wears this"** (catcher's gear, ball). Others replace one style for every player
   who wears that style (for example Batting Glove style 3).
5. Gloves: one picture covers both male and female players.
6. A zone you leave exactly like the game's own is left alone.
7. Save as in the stadium pack steps 5-6, then Apply in the mod manager.

Asymmetric designs (writing, a logo) read correctly on the **right** side of a player; the left side shows them
mirrored. That is how the game builds its gear.

### Gear for one team only
![The Texture Tool with a chest protector for one team: league, team and uniforms under Who wears it (made-up teams and pictures)](img/texture_tool_one_team.png)

Every piece except the ball can have its own version for one team:
1. Open the piece and click **+ One team** under **Who wears it**. If you had painted it already, choose **Move it to
   one team** or **Keep it for everyone too**.
2. Pick the league and the team, and tick the uniforms (home, away, alternates). The lists come from your own leagues;
   the tool only reads them.
   - If a yellow box says it **also shows on** another uniform of that team, the two are the same to the game: it can't see
     colours. Click **Make them different for me...** (see "Different gear per uniform" below).
3. Paint that version as usual. **+ Another team** adds a version for a second team; the buttons at the top switch
   between them.

### Gear looks: a new shape or exact colours
*From 2.12.0.* For the catcher's gear and the batter's elbow and ankle guards:
1. Click **Add gear or clothes...** and choose the piece.
2. Pick the league, the team and its uniforms. To give it to one player only, pick the player too; that player's look
   wins over the team's.
3. Pick a shape: the game's own, or ours (hockey-style mask, different elbow and leg guards). The chest protector and shin guards keep the
   game's shape.
4. Pick a colour for each part, or type its hex code. A part left empty keeps the game's colour.

Guards show only while batting, on players who wear one in the player editor. A player is recognised by face, hair, body and
hands: if you change those in the player editor, open the pack, pick the player again and save it.

**Batting helmet: shiny or matte** (*new in 2.16.0*). Pick **Batting helmet**, then **Matte** or **Shiny (the game's own)** under **Finish**. The colours, the
team logo, pine tar and a metal face guard stay as they are. To keep one player shiny on a matte team, add a second batting helmet, pick that player and
choose **Shiny**. The 3D view shows the difference.

### Clothes
*New in 2.14.0.* **Add gear or clothes...** also offers, under **Clothes**:
- **Pants**: short pants, for men and women, with bare knees, compression underneath, or the socks pulled up to them. The compression has the team's sock colour unless you pick one. Everyone on the team then wears long socks, whatever pants
  length they picked.
- **Waistband**: an elastic band in place of the belt, with a colour for the band and up to two stripes. It is part of the uniform, so it is for the
  whole team, never for one player. It starts with one uniform; add another waistband and it takes the team's next uniform, with its own colours.
- **Undershirt collar**: a mock neck or a 1990s-style turtleneck, with a colour for the cloth and the edge. **Put a logo on it...**
  adds your own **.png** on the left, right, front or back of the neck.
- **Necklace**: a thin chain, a thick rope chain, a braided cord or pearls, **over or under the jersey**.
- **Jersey buttons**: the top two open. A player who wears an undershirt shows it, the others show skin. Only for jerseys with buttons; a pullover stays as it is.

Pick the team, its uniforms and, if you like, one player (not for a waistband), then a shape and colours, as for a gear look. An empty colour box
shows the usual colour that is used.

*New in 2.14.1.* **Team colours:** under every colour box, for clothes and for gear, are the picked team's own colours from the team editor: its
three team colours, the home cloth and the away cloth. Click one, or pick any other colour as before. To take a team's necklace off one player, add a second one for that player and pick **None**.

### Patches
*New in 2.14.0.* A patch is your own **.png** on a jersey, cap, batting helmet, pants, or a turtleneck or mock neck:
1. Click **Add a patch...**, pick the place, then the picture. See-through parts stay see-through.
2. Pick the team and its uniforms, or one player. A player's patch replaces the team's on the same place.
3. Set the size, place and turn with the sliders. The 3D view shows it on plain cloth; **On a player** shows it on a whole player.
4. Tick **Hide the team logo there** if the team's own logo is in the way (jersey, cap and helmet).

### Different gear per uniform
The game can't see a uniform's colours. If home and away are the same in everything else, they can't have different gear, and a yellow
box says the picture **also shows on** the other one. *New in 2.14.0:*
1. Tick the uniforms that should get this gear and click **Make them different for me...**.
2. Read what changes: one hidden option of the team in your league's save, for example sock stripes in the colour of the sock.
   The tool picks changes nobody sees and says so if one can be seen a little.
3. Close the game, then click **Change my save**. Your saves are backed up first.
4. Save the pack. If the tool lists other packs made for that team, let it update them too, and apply them again.

**Earlier uniform changes...** lists every change, each with an **Undo**. The tool asks before every change to a save. It refuses
leagues with a franchise or season in them and the game's own teams, and tells you why.

### Sleeve logos: your picture on a team's sleeves
![The Texture Tool showing a sleeve logo in 3D with its size, place and turn sliders (a made-up logo, teams and jersey)](img/texture_tool_sleeve.png)

1. Click **Add a sleeve logo...** at the top of the gear list and choose a **.png**. See-through parts stay see-through,
   and the colours stay as you made them.
2. Pick the team and its uniforms, then **Left**, **Right** or **Both** sleeves.
3. Set the size, place and turn with the sliders; the 3D view shows it on the jersey. Try the **body types**: sleeves
   differ, so check the big and small ones.
4. Add more logos the same way (another team, or another picture on the other sleeve).

**It goes to that team only.** The game has no team name to go by, so the tool uses everything it can see: jersey style,
pants, socks, stirrups, name font and outline, number side, home park and two team sounds. If you change one of those in
the team editor later, the picture stops showing: pick the team again in the tool, save the pack and apply it.
**"Also shows on..."** appears only when another team has all of them the same, such as a copy of your team.
Packs made with 2.11.0 went by the uniform alone: open the pack, save it and apply it again to make it one team's.
A **sleeveless** uniform can't show a sleeve logo; the tool tells you.

## 3. Test pattern: "is this the right piece?"

Not sure which piece shows where? Click **Test pattern...** on a stadium piece. It saves a separate pack with a
labelled grid on that piece. Turn it on, apply, look which squares show in the game, then turn it off and delete it.

## 4. Your pack folder (like Minecraft texture packs)

Every texture pack lives in **`%USERPROFILE%\SMB4 Texture Packs`** as one `.zip` file. The Texture Tool saves
there; to add a pack you got from someone, just drop its `.zip` in that folder (or click **Add pack (.zip)...**).

In the mod manager, click **Texture packs...**:
- **Available** (left) lists every pack in the folder, with its picture, name and maker. **Turned on** (right)
  lists the packs you use.
- **→ Turn on** / **← Turn off** (or double-click) move a pack across; **Up** / **Down** change the order. Where two
  packs change the same picture, **the one higher up wins**. Texture packs also win over your other mods.
- **Open pack folder** opens the folder; **Done** saves your choice and offers to **Apply changes** (game closed).
- Each profile has its own texture packs turned on.
- Files that are not texture packs (a pack that also changes a park's size or the game's sounds, or a broken zip)
  are listed under the lists as "Not listed" with the reason. Add those with **Add mod (.zip)...** instead.
- Packs you made before this folder existed: the mod manager offers once to copy them in (your old files stay).

### Edit a pack you already have
Any pack in your folder can be changed again, yours or one you downloaded:
- In the Texture Tool, click **Open a pack...** on the first screen and pick the `.zip`; or in the mod manager's
  **Texture packs...** window, pick the pack and click **Edit...**.
- The tool opens the pack's park (or the equipment screen) with every changed piece as the game shows it. Edit,
  undo or add pieces as usual. **Undo last** on a piece goes back to the game's original.
- **Save** replaces that pack's zip and raises its version (1.0.0 becomes 1.0.1), so people can tell it is newer.
  Change the name or "Made by" before saving if you like; a new name renames the zip. No other zip is touched.
- A downloaded pack is your copy: after saving, the original is only where you got it (download it again to get it
  back).
- If the pack is turned on, it stays on with the new pictures; click **Apply changes** (game closed) to see them.
- Packs the tool can't open, with the reason: packs that cover more than one park, packs that mix park and equipment
  pieces, packs that change more than pictures, and packs with something this version can't show yet (saving would lose it).

## 5. Share your pack

Send the `.zip` from your pack folder to a friend; they drop it into their own pack folder and turn it on. A pack
holds only your own pictures, never the game's files.

## 6. Profiles: one list per use

The mod manager has **profiles**: each profile has its own list of ticked mods, and they all share one library.
Make a profile for "online-safe looks" and another for "offline experiments", and switch with the box at the top
(**New...**, **Rename...**, **Delete**). Switching applies that profile's list (game closed).

## What the bar at the top means

| Bar | Means |
|---|---|
| Yellow: "Game files are original" | nothing installed |
| Green: "Mods are installed: All mods are suitable for online play" | only looks-only mods installed |
| Red: "MODS ARE INSTALLED: play offline only..." | a mod changes more than looks, or a file sits next to the game's program: **Restore originals** before online play |

## When something goes wrong

If a button stops with "Something went wrong, so that last step did not finish", the details are in
`%USERPROFILE%\SMB4 Mod Manager\errors.log`. Send that file with your report (since 1.10.1).

| You see | What to do |
|---|---|
| "the game is running" | close the game first |
| the pack doesn't show | is it ticked, did you click Apply with the game closed, are you in the right park or on a player that wears that gear? |
| a sleeve logo or one team's gear doesn't show | is that team wearing a uniform you ticked? Did you change its uniform since? Pick the team again and save |
| a pattern from the old gear shows through | paint over the whole piece; for gloves the tool already smooths the old pattern under your paint |
| the tool says "nothing changed" | your picture equals the game's own |
