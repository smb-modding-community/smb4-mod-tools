# Score bug and scoreboard pictures ✅ (2026-12-16)

What you can repaint on the on-screen score bug, the jumbotrons and the parks' scoreboards, and how to do it.
Everything here is a picture swap or a colour tint, so the result is a **looks-only** mod (fine online, green bar in the mod manager).

## What is editable

| Where | Piece | In the Texture Tool |
|---|---|---|
| Score bug (top of the screen) | Background: the dark bar and the two grey score boxes, one picture (1180×196) ✅ 2026-12-17 | **Score bug & jumbotron** → Score bug |
| Score bug | Pressure meter background | **Score bug & jumbotron** → Score bug |
| Score bug | **Inning arrow colour** and **Pressure meter colour**: pick a colour (a colour picker, not a picture) ✅ 2026-12-17 | **Score bug & jumbotron** → Score bug |
| Score bug | Count dots (balls, strikes, outs). The game tints them: the lit dot is drawn brighter. | **Score bug & jumbotron** → Score bug |
| In-game player cards ("Up to bat" card and the jumbotron's batter vs pitcher) | **Card background** ✅, **Number tab** ✅ (holds the #), card background for legend players, highlight outline, rating star (its shape: the game colours it). The menus' cards are separate pictures and don't change. | **Score bug & jumbotron** → Player cards |
| Jumbotron, every park | Background of the batter-vs-pitcher screen (960×540) | **Score bug & jumbotron** → Jumbotron |
| Jumbotron, every park | The pictures of the jumbotron shows: home run and grand slam animations, the ads (pizza, hot dog movie, crab, pyramid, deep water, hypnotic food), static | **Score bug & jumbotron** → Jumbotron shows |
| A park's scoreboard / jumbotron frame | e.g. Peril Point's frame, Big Sky Park's and Tiger Den's jumbotron base, Stade Royale's jumbotron, Golden Field's jumbotron ads | that park → Ads & signs → **Scoreboard** |

The jumbotron pictures are shared: one change shows in every park.

## How

1. Open the Texture Tool (Mod Manager → Texture Tool, or `python -I tools/smb4texture_app.py`).
2. Stadium Pack → pick **Score bug & jumbotron** at the bottom of the park list (or a park, for its scoreboard frame).
3. Pick a piece (the **Score bug** group is at the top), put your picture in, or click **Edit in My Photo Editor**
   and paint it there (Paint, Paint.NET, ...): every save there shows in the tool at once, see-through edges stay
   see-through even if your editor drops transparency. Then Save. Draw it the right way up: the tool turns
   it the way the game stores it.
4. Turn the pack on in the mod manager and Apply (game closed).

**Preview:** on a score bug, player card or batter-vs-pitcher piece, click **Preview** (next to Flat) to see the whole
screen with all your changes, drawn from the game's own layout. Names, numbers, players and logos are samples.

A pack covers one entry of the list, so a score bug pack and a park pack are two packs; turn both on.

## What is NOT editable (with pictures)

- **Text and numbers** (team names, score, inning, count letters, the jumbotron's names and stats): drawn by the game
  from its fonts; the team logos come from the teams.
- **Colours the game sets itself**: the count dots and the pressure boxes ignore a colour tint (the game colours them
  while you play); repaint their pictures instead. A tint on the bar's background multiplies the picture: paint the
  picture for a real colour change.
- **Layout and positions**: where each piece sits and how big it is comes from the HUD layout and the game's code;
  the Texture Tool changes only what a picture looks like, at the same size.
- **What the jumbotron shows when**: chosen by the game (batter card between at-bats, a show after a home run).
