# Release notes

From 2.2.0 on, each release is one program: `SMB4ModManager.exe` (Mod Manager, Texture Tool and Logo Tool in one)
plus `SHA256SUMS.txt`. (2.1.0 was `SMB4ModTools-<version>.zip` with three programs.)

## 2.17.0 (2026-12-31): uniforms that get dirty
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Uniform stains (new mod, in Get mods...):** players who slide or dive get marks of dirt, grass or artificial turf on their uniform. It needs this
  version. Turning it on takes about a minute the first time, and again when a mod changes a park or the clothes. Not together with the hex colour box.
  Guide: `tutorials/uniform_stains.md`.
  - It changes looks only, so we treat it as fine online, like texture packs. It uses a small helper program next to the game, and nobody has tried it in an
    online match yet.
  - Seen in the game: the marks of a dive on both knees in a close-up, and two matches without a crash.
  - **Not seen in the game yet:** slide marks up close, artificial turf, a night game, everyone clean in a second game, marks from far away, whether the
    game stutters. Putting it in with the Mod Manager was tested on a copy of the game.
  - After a game update the stains stay off until there is a new version of the mod, and Apply stops until you turn them off.
- **Programs in mods:** the uniform stains add-on is the only program the Mod Manager installs, and only the exact file it knows. A mod that brings another
  one, or wants to change a program of the game, is refused.
- **Fixed (short pants):** men's socks under short pants no longer have a dark line below their top edge; the top looks like a ribbed cuff now. Already using
  short pants? Click **Apply** once after the update. Checked in pictures outside the game, not in the game yet.
- **Fixed (Texture Tool):** a new pack whose name differs from another pack's only by `-` and `_` gets its own number, so the two no longer clash. Packs you
  already have keep their name; two that clash today still do.
- **Fixed:** with necklaces, collars or open jerseys on, a file in the game folder got a new name on each Apply although nothing had changed. The same mods
  give the same file now; it can change one last time. Checked on an installed game.
- **Fixed:** **Apply** and **Restore** in the Mod Manager's window now back up your saves first, as the guide says. Until now only the command line did. If the backup
  fails, Apply stops before it changes anything; Restore goes on, because it doesn't touch your saves. With a game folder you set yourself instead of the one Steam
  knows, no backup is made and the log says so.
- **Fixed:** **Cancel** while Apply is running says what really happened to your game, and long progress lines are no longer cut off.
- **Fixed (Texture Tool, Sound Tool):** cut-off text in the search boxes and the pack name; with many pieces open, the one you work on stays in view.

## 2.16.1 (2026-12-29): logos no longer crash the logo editor
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Fixed (Logo Tool):** a team with a logo in its own colours could crash the game. Once the logo mod was out of the game (turned off, or after
  "Restore originals" or "Restore and close"), the team showed the game's own picture and opening **Edit Team Logos** crashed. Logos made with this
  version don't do that. Seen in the game with two logos, with the mod in and out.
- **Logos you already made are not repaired.** Keep that logo mod applied when you edit those teams. If a team already crashes, turn the logo mod on and
  click **Apply changes**.
- **Making an old logo again? Do it in this order,** or that team's logo editor crashes with the new one too: with the old mod still applied, delete the
  logo's layer from each team that uses it and save. Then make the logo again, click **Apply changes** and add it to the team again. The
  Logo Tool reminds you when you replace an old logo mod. We haven't tried this order in the game yet.
- Logos in their own colours now need a Mascot or a Prop with a kept outline; the tool says so if a piece can't be used. "Pixel Shades" is no longer suggested.
- **Restore** now says that your mods stay switched on in the list, but are out of the game until you click **Apply changes** again.

## 2.16.0 (2026-12-28): matte batting helmets
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Batting helmets can be matte (Texture Tool):** click **Add gear or clothes...**, pick **Batting helmet**, then **Matte** or **Shiny (the game's own)** under **Finish**. For
  a whole team, some of its uniforms or one player. To keep one player shiny on a matte team, add a second batting helmet for that player.
- The colours, the team logo, pine tar and a metal face guard stay as they are. The catcher's helmet doesn't change.
- Both 3D views show the difference between shiny and matte.
- Seen in the game on a whole team, by day, in the sun and in the shade. A different finish for one player and night games were not looked at in the game yet.

## 2.15.3 (2026-12-28): batters' guards that stay in place
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Pro moulded guard (elbow, one-piece):** it is one hard piece now and no longer bends with the elbow. With the arm bent, its lower end stands off the
  arm a little. The two-piece guard is the same as before.
- **Pro leg guard:** the foot piece lies over the cleat and bends with the shoe. Before, the shoe could come through it.
- Both were seen in the game on men, in the stance and the swing. Women and most body types were only checked outside the game.
- **Already using one of these guards?** Click Apply once after the update to get the new shapes.

## 2.15.2 (2026-12-27): slightly bigger turtleneck
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Turtleneck (Texture Tool):** slightly taller at the sides and back and fuller at the top, and its front edge no longer pokes through the jersey.
  The mock neck is the same as before. Checked in the tool's own 3D pictures, not in the game yet.
- **Already using a turtleneck?** Click Apply once after the update to get the new size.

## 2.15.1 (2026-12-27): jerseys without buttons stay closed in the pictures
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Fixed (Texture Tool, Jersey buttons):** the pictures ("One piece" and "On a player") showed a pullover jersey with open buttons too. It stays closed
  there now, and the tool says at once that the jersey has no buttons, not only when you save. Packs you already made are fine: pullovers were always
  left out of them.

## 2.15.0 (2026-12-27): open jersey buttons, necklaces over or under the jersey
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Jersey buttons (Texture Tool, Add gear or clothes):** the top two buttons open, for a team or for one player. A player who wears an undershirt shows
  it in the opening, the others show skin, and with a mock neck or turtleneck its cloth shows. Only for jerseys with buttons: the tool tells you when a
  uniform is a pullover and leaves it as it is.
- **Necklaces over or under the jersey:** every necklace has the choice now. Under an open jersey it lies on the chest, under a buttoned one you see it
  at the sides of the neck.
- Both were checked in the tool's own 3D pictures and **not in the game yet**, also not during a swing or a throw. If something looks wrong, turn the pack
  off and tell us which body, jersey and uniform it was.

## 2.14.2 (2026-12-27): "None" takes a necklace off again
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **"None" can be saved (Texture Tool):** setting a necklace or collar to "None", or pants, a mask or a guard back to the game's own, no longer
  stops you from saving with "pick another shape first".
- **On a player shows the pack you have open:** it used to start from the mods applied to your game, so a necklace you took off could stay on the
  player until the next Apply. Other packs that are on in the game no longer show there.
- **Fixed:** "On a player" stopped with an error for a player whose new guard was already applied to the game.

## 2.14.1 (2026-12-27): team colours to pick from, a waistband per uniform
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Team colours (Texture Tool):** under every colour box for gear and clothes you can now click one of your team's own colours: the three team
  colours, the home cloth and the away cloth. Picking your own colour or typing a hex code works as before.
- **Waistband per uniform:** the elastic waistband belongs to the uniform now, for the whole team and not for one player. Each uniform can have its
  own band and colours: add another waistband and it takes the team's next uniform.
- **Made a waistband for one player with 2.14.0?** It keeps working. To save that pack again, set it to the whole team or remove it.

## 2.14.0 (2026-12-27): new look, much faster Apply, clothes, patches, whole-park and on-a-player 3D
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Much faster:** Apply only does what changed. With nothing changed it takes under a second, and a mod you turn off and on again comes back in
  seconds. The first Apply after this update, or after a game update, puts everything together once and takes longer.
- **New design** for the Mod Manager and all its tools: mods, packs, settings and tools each have their own page, with one clear Play button.
- **See everything in 3D (Texture Tool):** **Whole park** shows the complete stadium with your changes, with camera positions and a fly mode. **On a player**
  shows a real player from your league in uniform, wearing your gear. Team logos, names and numbers are not drawn there.
- **Clothes:** pants above the knee (bare knee, compression underneath, or high socks), an elastic waistband with stripes, mock neck and
  1990s-style turtleneck with room for logos, and necklaces (chain, rope, cord,
  pearls), for a team or for one player, in your colours.
- **Patches:** your own picture in 29 places on the jersey, cap, batting helmet, pants and turtleneck.
- **New guards:** a moulded elbow guard in one or two pieces, and a leg guard with a separate foot piece. Each part has its own colour.
- **Different gear per uniform:** when the game can't tell two uniforms of a team apart, the tool can make them different for you. It changes a hidden setting in
  that league's save, asks first, backs your saves up and can undo it. Custom leagues only, not franchises.
- **Team looks (new page, try-out):** save your team's gear as one file, send it to a friend, and add theirs. Both show a check code, so you can see that you
  have the same version. Not proven in an online game yet.
- Clothes, patches and the new guards were seen in offline games. They have not been tried online.

## 2.13.0 (2026-12-23): sleeve logos and gear looks are fine online
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Sleeve logos, one-team gear and gear looks now count as looks-only:** the mod manager's bar is green for them and the
  Texture Tool no longer says "play offline only". Tried in an online game: the hockey mask, gear colours and sleeve
  logos. Not tried online yet: the moulded guards, gear for one player and pictures for one team. As with every mod, EA's
  terms are unchanged and the risk sits with your own account.
- **Red bar after updating?** Click **Apply Changes** once and it turns green.
- **Two uniforms that look the same to the game:** under **Who wears it**, the tool now names a small change you can make in
  the game's team editor (sock stripes in the sock's colour, for example) so each uniform can have its own gear. Not tried in a match yet.

## 2.12.0 (2026-12-23): new gear shapes, exact gear colours, gear for one player
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture Tool, gear looks (new, offline only):** in an equipment pack, **Add a Gear Look...** changes the catcher's
  mask, chest protector, shin guards, elbow guard or ankle guard without a picture. Pick exact colours for each part
  (or type the hex codes) and see them on the gear in 3D.
- **New shapes:** a hockey-style catcher's mask, and smooth moulded elbow and ankle guards. They fit every body type.
- **For a team or for one player:** pick the league, team and uniforms from your own leagues (the tool only reads your
  saves). Pick a player too, and only that player gets it; a player's look wins over the team's.
- Guards show only while batting, on players who wear one in the player editor. The mask, chest protector and shin guards
  show while the player catches.
- **Changed a player's face, hair, body or hands in the player editor?** Pick the player again in the tool, then save and apply.
- **Offline only,** like sleeve logos and one-team gear: restore the original files before you play online.
- Seen in game in day games: the mask, both guards, one-player looks, two teams in one pack, together with a sleeve logo.
  Not seen yet: exact colours on the shin guards, the back of the mask up close, night games.

## 2.11.1 (2026-12-22): sleeve logos and gear for exactly one team
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture Tool, one team only:** a sleeve logo or a piece of gear for one team no longer shows on other teams that
  happen to wear the same uniform style. The tool now goes by ten things the game knows about the team (uniform, name
  font and outline, number side, home park, two team sounds) instead of four. Only an exact copy of the team still gets
  the picture too, and the tool tells you.
- **Made a pack with 2.11.0?** Open it in the Texture Tool, save it and apply it again. That makes it that team's only.
- **Changed your team in the game's team editor?** After a new uniform, name font, number side, home park or team sound,
  pick the team again in the tool, then save and apply.
- The tool now says when a uniform is sleeveless: a sleeve logo can't show on it.
- **Mod manager:** installing a mod could stop halfway when Windows briefly held the mod list file. It now waits and
  tries again.
- Still offline only for packs with a sleeve logo or one-team gear. Seen in game: sleeve logos on home, away and
  alternate uniforms, a chest protector on the away uniform.

## 2.11.0 (2026-12-22): sleeve logos, gear for one team, gear in 3D
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture Tool, sleeve logos (new, offline only):** in an equipment pack, **Add a Sleeve Logo...** puts your own PNG
  in full colour on one team's jersey sleeves. Pick the league, team and uniforms from your own leagues (the tool only
  reads your saves), left, right or both sleeves, and set the size, place and turn while the 3D view shows it on any of
  the 7 body types.
- **Texture Tool, gear for one team (new, offline only):** under **Who wears it**, any piece except the ball can have
  its own version for one team.
- **Texture Tool, gear in 3D:** equipment pieces have a **3D** tab like stadium pieces.
- **Offline only:** a pack with a sleeve logo or one-team gear adds rules to the game's list of what teams wear. The
  tool shows an amber strip, and the mod manager's bar turns red while it is installed. Other equipment packs stay
  looks-only.
- Two teams whose jersey style, pants, socks and stirrups are all the same look the same to the game, so both get the
  picture; the tool warns you when that happens.
- Seen in game on home, away and alternate uniforms, in day and night games. Not tested online.

## 2.10.1 (2026-12-21): clearer sound names
- Sound Tool: groups are named by where the game uses them. Bat hits show "Sweetspot" / "other" / "Bunt" and
  "layer 1-7" (the sounds that play together on one hit, shortest first); ball and bat sounds show the surface (Dirt,
  Grass, Concrete, Metal, Water, Net); crowd and umpire sounds show High/Low. More umpire calls are named.
- Mod manager: park mods that only change what you see (park pieces, crowd, stickers) and leave the park's physics
  file stock now get the green "fine online" bar. Fences, park shape and camera changes still don't.

## 2.10.0 (2026-12-20): Sound Tool, sound packs
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Sound Tool (new):** in the mod manager, **Make a Sound Pack...** opens a window that lists the game's sounds by
  tab (Bat & ball, Crowd, Stadium, Music, Announcer, Umpire, Players, Menus & HUD, Japanese) and group. Play the
  original, **Replace** it with your own WAV (any bit depth or rate: it is converted), **Undo**, replace a whole
  group, search by name or number. Music is cut or padded to the original's length. A few sounds can't be replaced
  yet (they are marked and say why). Closing the window or starting over asks first if your pack isn't saved.
- **Sound packs** save to the same pack folder as texture packs. The mod manager's **Packs...** window (was Texture
  packs...) lists both kinds; the top one wins. Sound packs only change sounds: fine online.
- Not yet heard in game through a sound pack made with the tool (the sound swap itself was proven in game before).

## 2.9.1 (2026-12-19): sticker map fix
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture Tool, Stickers:** the field map now shows the grass up to 30 m behind home plate (was 8 m), so stickers
  behind home are easy to drag.

## 2.9.0 (2026-12-19): stickers
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture Tool, Stickers:** a **Stickers** group at the top of the piece list. **Add a Sticker...** puts your own
  PNG on the field: drag it on a map of the field, resize from the corners, turn it, set exact numbers, paint look
  on or off. At most 16 per park per pack; it must lie on grass and not cover home plate, a base or the pitching
  rubber. Under **Put a Picture Here...**, **Only this spot** puts a picture on one wall panel in one place
  (**Prev** / **Next** pick the spot). Stickers show in 3D and are saved in the pack, so you can reopen and edit
  them. Looks-only (fine online). Seen in game at Motor Yard (field stickers day/evening/night, a wall sticker).

## 2.8.0 (2026-12-17): player cards, previews
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture Tool, player cards:** **Score bug & jumbotron > Player cards** holds the pictures of the in-game player
  card (the "Up to bat" card and the jumbotron's batter vs pitcher screen): card background, number tab, card
  background for legend players, highlight outline and the rating star's shape (the game colours the star). The
  menus' player cards are separate and don't change.
- **Texture Tool, Preview:** score bug and player card pieces have a **Preview** button (where parks have 3D): the
  whole score bug, player card or batter vs pitcher screen with all your changes, drawn from the game's own layout
  and updated as you edit. Names, numbers, players and logos are samples.
- **Fixed:** with two copies of the program open (say an old and a new version), the second one's windows showed the
  first one's pages, so buttons could do nothing or fail. Each copy now uses its own connection. (2.7.0 blamed the
  browser cache; that was not the cause.)

## 2.7.0 (2026-12-17): score bug colours
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture Tool, score bug colours:** **Score bug & jumbotron > Score bug** has two colour pieces, **Inning arrow
  colour** and **Pressure meter colour**: pick a colour with the colour picker (undo, reset and re-opening a pack work
  as for pictures). The count dots and the pressure boxes get their colour from the game while you play, so to change
  them repaint their pictures.
- **Mod manager:** new looks-only change `gui_colour` (tint colour of a score bug part), allowed in texture packs.
  Packs with score bug colours need 2.7.0 or newer.
- **Fixed:** after an update, the tool windows could keep showing the previous version's page until its browser
  cache ran out. The windows now clear that cache when they open (your settings stay).

## 2.6.0 (2026-12-17): score bug background, easier mowing pattern
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture Tool, score bug background:** **Score bug & jumbotron > Score bug** now has the score bug's background:
  the dark bar and the two score boxes are one picture, so you can repaint them (team colours, a texture, ...).
  Also the pressure meter's background. (2.5.0 said these couldn't be changed: they can.) Paint them in your own
  photo editor like stadium pieces; the Score bug group is now listed first.
- **Texture Tool, mowing pattern:** where no grass grows (infield dirt, base paths, track) now shows faint brown
  instead of see-through, so you can see where you are painting.

## 2.5.0 (2026-12-17): grass mowing patterns, score bug and jumbotron pictures
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture Tool, mowing patterns:** every park (except Peril Point, which has artificial turf) has a new piece,
  **Field > Mowing pattern**: the grass stripes as a grey picture. Lighter grey is a lighter stripe, darker grey a
  darker one. Paint stripes, checks or circles, or edit it in your photo editor. Only the stripes change: the grass
  edges and worn patches stay as they are. See-through parts are where no grass grows.
- **Texture Tool, score bug and jumbotron:** the last entry of the Park list, **Score bug & jumbotron**, holds the
  score bug's count dots, the jumbotron's batter-vs-pitcher background and every jumbotron show picture (shared by
  all parks). The score bug's bar and boxes, text and numbers can't be changed (they aren't pictures).
- Very small pictures (like the count dots) can now be saved.
- The first time you open a park after updating, the tool reads its piece list again (a few seconds).

## 2.4.0 (2026-12-16): the mod manager updates itself
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Updates:** when the mod manager starts, it checks for a newer version in the background. If one is out, a bar
  says **"Version X is out"** with **Update**, **Later** and **Release notes**. **Update** downloads the new
  `SMB4ModManager.exe`, checks it against `SHA256SUMS.txt` (a file that doesn't match is refused), puts it in place
  of the old one and restarts. Only full releases are offered, not pre-releases.
- Turn the check off under **Program > Check for updates**. With no internet, nothing is shown.
- If the program sits in a folder it can't write to, **Update** opens the release page instead.
- 2.3.2 and older can't update themselves: get 2.4.0 by hand once.

## 2.3.2 (2026-12-16): reopening a pack no longer mixes in the old pictures
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture Tool:** when a pack was turned on in the game and you opened it again to edit, the tool took your applied
  pack as the game's own picture. The pieces showed the new pictures with the old ones showing through, and saving
  left parts of your picture out. The tool now always starts from the game's real original.
- **If a pack you re-saved with 2.3.1 or older looks mixed:** the tool kept full copies of your pictures from each
  save in `SMB4 Texture Packs\_editing\<pack>\work\saved\` (piece01.png, piece02.png, ... in the pack's order).

## 2.3.1 (2026-12-14): side walls fixed in 3D
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **3D view:** some pieces showed as tall, thin sheets in the 3D view (for example Motor Yard's low wall along the
  foul lines). They are now where they are in the game. Parks you opened in 3D before are read again by themselves.

## 2.3.0 (2026-12-14): see your picture in 3D
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **3D view in the Texture Tool:** for a stadium piece, click **3D** above the picture to see your picture at every
  place the park uses it, inside a see-through grey park. Drag to turn, right-drag to move, scroll to zoom,
  **Prev / Next** to visit each place. It changes as soon as you change the picture.
- The 3D shapes are read from your own game the first time you open a park in 3D (a few seconds) and kept in
  `SMB4 Mod Manager\park3d` in your user folder; nothing of the game is in the download.
- Pieces a park does not use are greyed in the list ("Not used here").
- Uses three.js (MIT licence, see NOTICE.md).

## 2.2.0 (2026-12-14): one program
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **One download:** the Texture Tool and the Logo Tool are now part of `SMB4ModManager.exe`. **Make a Texture
  Pack...** and **Make a Logo...** open them as more windows; no other files need to sit next to it.
- Closing a tool window leaves the mod manager open; the program ends when its last window is closed.

## 2.1.0 (2026-12-14): new Texture Tool and Logo Tool windows
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **New Texture Tool window:** the same dark look as the mod manager. Pick a park and a piece from pictures, click a
  ready-made wall panel (or drag a box) and put your picture there, or edit the whole piece in your photo editor.
  **Equipment Pack** shows each piece of gear with its red, green and blue colour zones. **Open Pack...** edits a
  pack you already have.
- **New Logo Tool window:** add your PNG logos, choose the Mascot, Prop or Shape each one replaces from pictures,
  name it, and keep its own colours or let the game recolour it.
- **Mod manager:** the green button says **Launch Game** when nothing needs applying; the red "play offline only"
  bar only counts program files (DLL/ASI) next to the game's exe; removing a texture pack removes it completely.

## 2.0.0 (2026-12-12, pre-release: still being tested): a new mod manager window
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **New look:** the mod manager is rebuilt as a dark, modern window. It runs on Microsoft Edge WebView2, which is
  built into Windows 10 and 11 (if it is missing, the program says where to get it).
- **Find mods fast:** search by name, author or category, and filter chips (Stadiums, Uniforms & Logos, Gameplay,
  Texture Packs). Every mod shows its category, and park mods show which park they change.
- **Overlaps:** when two turned-on mods change the same thing, both rows turn amber and say which mod they overlap.
  The lower one in the list wins. **Check Compatibility** lists every overlap, broken mod and build mismatch.
- **Enable All / Disable All**, and **drag to reorder** (or Move Up / Move Down). Texture packs always stay at the
  bottom of the list.
- **Apply Changes & Launch Game:** installs your list, then starts the game through Steam (only if the install
  finished).
- Everything from 1.x is still there: profiles, Get Mods, add a mod zip or folder, Texture Packs, Make a Texture
  Pack / Make a Logo, Restore Originals, Restore Shortcut, Cancel, and the offer to restore when you close with
  gameplay mods installed. The green bar still only means looks-only mods.
- The Texture Tool and Logo Tool are 2.0.0 too (no changes besides the number; their new look comes in 2.1.0).

## 1.10.1 (2026-12-12): errors are no longer silent
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Fixed:** in the mod manager, Texture Tool and Logo Tool, an error inside a button click used to vanish without a
  word (the button just did nothing). Now a message box says what went wrong, and the details are added to
  `%USERPROFILE%\SMB4 Mod Manager\errors.log`. Send that file when you report a problem.

## 1.10.0 (2026-12-12): edit a texture pack you already have
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Open a pack...** on the Texture Tool's first screen, or **Edit...** in the mod manager's Texture packs window,
  opens any pack in your pack folder (your own or one you downloaded) with every changed piece as the game shows it.
  Stadium packs open on their park; equipment packs bring your paint back.
- **Save** replaces that pack's zip and raises its version (1.0.0 becomes 1.0.1). Renaming it still leaves one zip;
  no other zip is touched. A pack that is turned on stays on with the new pictures.
- A downloaded pack is your copy: after saving, the original is only where you got it.
- Packs the tool can't open say why: packs covering more than one park, packs mixing park and equipment pieces,
  packs that change more than pictures.
- Command line: `SMB4TextureTool.exe --open <pack.zip>`.

## 1.9.1 (2026-12-12, pre-release: still being tested): fix for pictures with odd sizes
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Fixed:** "Apply changes" failed with `cannot reshape array ...` when a texture pack replaced a picture whose
  smaller copies (the game halves each picture several times) stop being a multiple of 4 pixels, for example
  3072x1112. Those pictures now apply.

## 1.9.0 (2026-12-12, pre-release: still being tested): a texture pack folder, like Minecraft's
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Texture pack folder:** every texture pack is one `.zip` in `%USERPROFILE%\SMB4 Texture Packs`. Got a pack from
  a friend? Drop the zip in that folder.
- **Texture packs...** in the mod manager opens a window: **Available** packs on the left (with picture, name and
  maker), **Turned on** on the right. Turn on as many packs as you like; where two change the same picture, the
  one higher in the list wins. Texture packs win over your other mods. Each profile has its own packs turned on.
  Buttons: Turn on / off, Up / Down, Add pack (.zip)..., Open pack folder, Done (offers to apply).
- Zips in the folder that are not texture packs (they also change parks or sounds, or are broken) are listed with
  the reason instead; add those with **Add mod (.zip)...**.
- The **Texture Tool** saves packs into that folder as `<Pack name>.zip`; "Save and add" turns the pack on at the top.
- Packs you made with 1.8.0: the mod manager offers once to copy them into the folder (your old files stay).
- Command line: `smb4mm packs list|on|off|folder`.

## 1.8.0 (2026-12-12, pre-release: still being tested): texture packs and mod profiles
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **SMB4 Texture Tool** (new app, `SMB4TextureTool.exe`): make looks-only packs without touching game files.
  - **Stadium packs:** pick a park and a piece (outfield wall, ad boards, seats...), click a ready-made **panel**
    (every park's outfield and foul-side walls, one panel per ad spot, labelled A1, B1...) or drag a box, and put
    your own picture there (fit, fill or stretch). Or edit the whole piece in your own photo editor.
    A test pattern shows which part of a picture lands where.
  - **Equipment packs:** paint the colour zones of catcher's gear, guards, cleats and batting gloves (the game
    still colours them with each team's colours), plus bat and ball pictures.
  - Packs are saved as a mod (folder + `.zip` to share) and can go straight into the mod manager.
  - Guide: `tutorials/texture_packs.md`.
- **Mod profiles** in the mod manager: keep several mod lists (for example "Online looks" and "Park testing") and
  switch between them. Command line: `smb4mm profile list|new|use|rename|delete`.
- **Green bar for looks-only mods:** when everything installed only changes looks (texture packs, logos, sounds,
  menu text), the top bar turns green. Red still means something changes how the game plays: restore before online
  play. (Green is this project's judgement; EA's terms are unchanged.)
- **Cancel** while the mod manager applies mods: it stops before anything is written to the game.
- The Texture Tool asks first before adding a pack to a profile that already has other mods turned on.

## 1.7.0 (2026-12-11, pre-release: still being tested): get mods in one click, exact team colours
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **Get mods...** in the mod manager: the list of released mods (the repo's `mods/catalog.json`). Pick one, click
  **Get**: it is downloaded, checked (size, checksum, no game files) and added to your list. Command line:
  `smb4mm catalog`, `smb4mm get <id>`. A mod with a newer version shows "update ready".
- **Hex colour box** (separate add-on, `hexbox-1.0.1.zip` on the `mods` release; 1.0.1 explains a refused very bright pick): type an exact hex colour for a
  team colour in game. Offline only; remove it before online play. Guide: `tutorials/hex_colours.md`.
- For mod makers: `tools/modcatalog.py` (check and build the catalog), `mods/community/` for contributed mods,
  CONTRIBUTING.md, and the tests now run on every pull request.

## 1.6.0 (2026-12-09, pre-release: still being tested): building whole parks
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows). Marked as a pre-release while it is tested.

- **New mod steps for park building** (details in `mod-manager/mod_json_reference.md`):
  - `crowd`: remove the park's fans and seat your own (optionally more seats with `"capacity"`).
  - `mesh_hide` / `mesh_cut`: hide a park piece, or cut part of a big one away.
  - `physics_shape`: replace, cut or remove a collision shape (walls, stands).
  - `mesh_add`: a brand-new park piece, with its own paint in the day, evening and night versions.
  - `camera`: move a cutaway or intro camera (`"fade"`: a fly-in still lands where it did).
  - `mesh`: new `"gi_uv": "flat"` setting for long new shapes (no colour streaks).
  - `mesh_place` (new, not yet checked in game): bring back a piece an earlier mod removed and move or turn it, so a
    park's own buildings can be rearranged.
- Mods using these steps need **mod manager 1.6.0 or newer**; older versions refuse them with "unknown op".
  Mods made for 1.5.x still work; the mod list stays in `%USERPROFILE%\SMB4 Mod Manager\state`.

## 1.5.0 (2026-12-02): new shapes in parks, with their own lighting
Tested with Super Mega Baseball 4 build 17068112 (Steam, Windows).

- **New mod steps for park geometry:** `mesh` replaces a park mesh with your own OBJ (made in Blender or any 3D
  app), even with more vertices than the original; `mesh_bounds` keeps the park's day, evening and night versions in
  step. Seen in game: a new scoreboard shape and a baseball on a plinth at Motor Yard.
- **`lightmap`: your own baked lighting** for a new shape, so it's lit like the rest of the park at day, evening and
  night (`"lightmap_uv"` on the `mesh` step gives it its own lightmap layout). Details in
  `mod-manager/mod_json_reference.md`.
- Mods using these steps need **mod manager 1.5.0 or newer**; older versions refuse them with "unknown op".
  Everything else is unchanged: mods made for 1.4.x still work, and the mod list stays in
  `%USERPROFILE%\SMB4 Mod Manager\state`.
- For mod makers using Claude Code: the repo suggests the optional universal-modder plugin, and the bundled agents
  only call a mod done when it installs and restores cleanly in the mod manager.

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
