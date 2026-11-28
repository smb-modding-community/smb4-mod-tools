# Example: XBL league logo

Puts the XBL league logo (`logos/xbl.png`) into the game's logo editor in place of the **Pixel Shades** prop.

1. Mod manager: *Add mod folder...* > this folder, turn it on, *Apply changes* (game closed).
2. Game: a team > *Edit Team Logos* > *Create Layer* > *Image* > *Props* > the XBL logo (where Pixel Shades was).
3. Undo: turn it off and *Apply changes*, or *Restore originals*.

Any team that already uses Pixel Shades shows the XBL logo while the mod is on.
Make your own: `python -I tools\smb4logo.py new "My logos" my_logo.png` or the *New logo mod...* button.
