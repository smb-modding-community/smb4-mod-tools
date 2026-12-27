# Uniform patches (op `patch`)

A PNG of the player's own on any part of the jersey, the cap, the batting helmet or the pants of one team's uniform, or of
one player. Code: `tools/smb4/patches.py` (places, wrapping, rules), `tools/smb4/sleeves.py` (sleeves, the drawing itself).
Tests: `tests/t_patches.py`. Everything here is 🔬 (2026-12-26); ✅ in game 2026-12-27: every
place of `lab-patches`; 17 (top of the bill) reads from the front but was only seen at a flat angle, 21 (back of the helmet) is upright.

## Op
`{"op": "patch", "place": "cap_left", "png": "logo.png", "uniform": {...}}` plus optional
- `size` 0.01 to 0.4 (longer side, metres; left out = the usual size of that place),
- `up`, `across` -0.3 to 0.3 (metres along the cloth, across = to the right as seen from outside; past the edge of the cloth
  the patch stops at the edge), `turn` (degrees clockwise),
- `hide_logo` true: without the game's own team logo on that part (jersey front, cap, helmet; not pants),
- `uniform` as for `gear_style`: the team's values, or those plus a player's options (one player only),
- `team`, `wears`, `player`: names for the window.

Several patches on one uniform all show; the later one lies on top. The same place **and** offset twice: the later mod wins.
A player's patch replaces the team's at that place, the team's other patches stay on that player. `sleeve_logo` works as before;
with a `patch` anywhere in the load order both kinds are drawn into the same picture.

## Places
| Part | Places | Rules' mesh | Game's layers | Pictures per uniform |
|---|---|---|---|---|
| Jersey | `sleeve_left/right` (not on sleeveless), `chest_left/right`, `chest_top`, `chest_middle`, `nape`, `lower_back`, `hem_left/right`, `side_left/right` | `JerseyMesh` | 0-7 | 7 (one per body), 1 for one player |
| Cap | `cap_front/left/right/back`, `bill_top` | `Hat` | 0-4 | 1 for all 58 heads |
| Batting helmet | `helmet_front/left/right/back` | `HelmetLeft`, `HelmetRight` | 0-4 | 3 (left flap, right flap, two flaps) |
| Pants | `hip_left/right`, `thigh_left/right` | `Pants` | 0-3 | 28 (body x leg length), 4 for one player |
| Turtleneck, mock neck | left, right, front, back | `HeadMesh` | see `clothes.md` | worked into the collar itself, not layer 8 |

Uniforms with the same patches share their pictures. All patches are on layer 8 of their part.

## Facts
- 🔬 Jerseys, pants, caps, helmets and the catcher's mask use one shader (`PBR_CharacterBaker`) with layers 0 to 11.
- 🔬 The game's own logo, name and numbers have layers and uv sets of their own on the jersey (the picture starts at that u):
  logo layer 4 (second uv set, u 0), name 5 (second, 2), front number 6 (third, 6 left / 4 right), back number 7 (third, 8). Cap logo:
  layer 4, helmet logo: layer 3 (second uv set, u 0). `_zones` reads where they lie on each body, and the places are measured from them.
  A logo's spot is fixed in the shape, so it can be switched off (`_switchUseLayerN`), not moved: put your own PNG there instead.
- 🔬 A cap has one shape per head, whatever the hair; only the hair shape changes under it. All caps have the same picture layout
  (57 the same points, Head_Male_C001 0.003 off), and so have the helmets of each kind.
- 🔬 The two single-flap helmets use mirrored layouts, so each side has its own picture. The two-flap one serves both.
- 🔬 The male jerseys "with guard" and the long pants "with guard" have the layout of the plain ones.
- 🔬 `JerseyStyle` alone tells the cut: in all 90 teams looked at, the seven sleeveless styles and no others are sleeveless.
- 🔬 A catcher in the field wears the knee-cut pants whatever his own length; the pants rules follow the game's shadow-picture rules.

## How a patch is laid on the cloth
From its middle outwards every point of the shape gets a place on the flat picture from the neighbours that already have one, by
the length and direction of the edge between them (points at the same spot count as one, so seams between cloth pieces don't matter).
An offset is walked first and the patch then laid flat from there. Sleeves are wrapped round the arm as before.
Measured: on all places each patch covers 0.8 to 1.2 times its real area, upright and not mirrored.
