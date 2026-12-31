# Characters.mac: the character rulebook (rules decoded 2026-11-25)

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

See [equipment materials and character baking](equipment_baking.md) for the catcher gear layer bindings,
uniform selection and texture registration experiments.

🔬 **Undershirts (2026-11-27, updated 2026-12-12).** A player-body mesh inventory found classic and
sleeveless jerseys and separate `Arm_CompSleeve` textures. The stock Undershirt option has five length
choices, None through Wrist. See [option key 27](../data/option_keys.md) and the
[neck coverage and Player Editor experiments](equipment_baking.md#head-textures-and-mock-neck-collars-2026-12-12).

**Where:** `assets/characters/baseball/Characters.mac`, a cluster inside the **FrontEndShared** archive (44 MB inflated).
Lab copy: `lab/structure/Characters.mac.phyre` (regenerate: `mtarchive.py extract FrontEndShared Characters.mac <out>`).
Test: `tests/run.py characters_mac`.

## What it is 🔬
The data that turns a player's options (save keys) into meshes, textures and colours. The exe doesn't hard-code
"physique Skinny → Player_Male_Skinny_*"; this file does, as conditions over named options.

## Classes (from the namespace) 🔬 2026-11-25
| Class | Count | Members |
|---|---|---|
| `CharacterPartMesh` | 4,480 (37 B packed) | `mName, mGroupName, mFilePath` (IString), `mLODGPUAssetIds, mLODCPUAssetIds` (PArray<PString>), `mMaxLod`, `mCondition` (ConditionExpression), `mParameterBuffer`, `mParameterDefinitions`, `mMaterialSet` |
| `CharacterMaterialArgument` (base) | — | `mMeshName` (IString), `mParameter` (PUInt32), `mCondition` |
| `Int32…Argument` | 15,363 | + `mValue` |
| `Texture2D…Argument` | 6,953 | + `mFilePath`, `mAssetID` |
| `Float…Argument` | 6,591 | + `mValue` |
| `ColorID… / ColorRgba…Argument` | 2,908 each | + `mColorName` |
| `Texture2DCharacterRuntimeMaterialArgument` | ? | + `mName` |
| **`Option`** | **1,177** | `mID` (OptionID), `mCondition`, `mImplications` (OptionSet) |
| `OptionID` (inline) | — | `mCategoryName` (IString), `mCategoryID`, `mOptionName` (IString), `mOptionID` |
| `OptionSet` (inline) | — | `mItems` (PSharray<Option *>) |
| `ColorOption` | 227 | `mPredefinedChoices` (ColorMap), `mDefaultPredefinedChoice`, `mRelatedColorChoices`, `mAllowablePickTypes`, `mName`, `mID`, `mRangeMin`, `mRangeMax` |
| `ConditionExpression` (inline) | — | `mOperations` (PSharray<ConditionExpressionNode>) |
| `ConditionExpressionNode` | 223,873 (9 B packed) | `code` (u32), `size` (u32), `option` (Option *, pointer: fixup) |

Also 4,480 PMaterial / PMaterialSet, 26,010 PSamplerState, 33,187 PString (3.5 MB of strings: mesh paths, asset ids).
4,335 distinct `*.DAE` names are referenced.

## Options = save keys 🔬 (2026-11-25)
`Option` packed 28 B: byte 0 name placeholder, **u32 @1 `mCategoryID` = save optionKey**, byte 5 name placeholder,
**u32 @6 `mOptionID` = stored value**. 1,177 options in 119 categories. Names: Option list arrays, category+option
concatenated in object order. Full table: [../data/option_keys.md](../data/option_keys.md).

## Condition encoding ❓ (first look)
Histogram (all 223,873 nodes): (6,1) 125,410 · (3,n) 83k with n = 3..17 · (4,n) 7k · (5,4) 7,175 · (7,1) 1,356.
So **6 = option leaf, 7 = other leaf, 3 = AND, 4 = OR (n-ary, size = subtree node count), 5 = NOT** (size 4 = itself + a 3-node subtree).
Nodes are stored flat, in **prefix order**, `(code u32, size u32, option-pointer byte)`. The first nodes read
`(3,3) (6,1) (6,1) (3,3) (6,1) (6,1) …`, which suggests **code 3 = a binary operator spanning `size` nodes
(itself + 2 leaves)** and **code 6 = a leaf "player has option X"**, with X given by the pointer fixup. Other codes still
need listing (histogram of `code`), for example NOT / OR / TRUE.

## How to finish the decode (plan)
1. ✅ DONE. Histogram `code`/`size` over all 223,873 nodes; work out the grammar (which codes are operators, arity = size).
2. ✅ DONE (see the Options section). Read the **1,177 Option names** (category name/id + option name/id). The strings sit in the PString / IString
   arrays. This alone gives the human-readable list of every editor choice and its numeric ids, so it should line up
   with the save keys (`mCategoryID` ↔ optionKey? `mOptionID` ↔ value?). **Check against the 23 confirmed keys.**
3. ✅ DONE (2026-11-25, `smb4.fixups`). Resolve the `option` pointers: decode this file's pointer-fixup table (same family as the physics file; see
   [cluster.md](cluster.md#fixup-tables--unsolved)). Each node → Option index.
4. ✅ DONE. Pointer fixup from the owner (part mesh source 21, material argument source 6) into the node list:
   target = first node, array_index = node count (= root size for all 36,834; they tile all 223,873 nodes). Owners with
   no such pointer have no condition (only 2 part meshes: the umpire shoes, which carry an Option pointer at source 29 ❓).
   Assign each `mCondition` (part mesh and material argument) its node range. Each ConditionExpression is a
   PSharray (count + pointer into the node array, also via fixups).
5. ✅ DONE as a generator (output is game-derived, so it stays out of git):
   `python -I tools/smb4/charmac.py lab/structure/Characters.mac.phyre lab/work/character_rules.csv` → 39,203 rows
   (4,480 part meshes + all material arguments). Examples: `Head_Female_01.DAE` ← `Gender=Female AND HeadShape=Shape01`;
   `…_Hair_01_NoHat.DAE` ← `… AND HairStyle=Style01 AND (HeadGear=None OR IsMapBakedown=True)`; helmet Left/Right meshes
   follow `BattingHand` and `CurrentBattingHand`. `IsMapBakedown=True` acts as "show everything" (most likely the texture-bake pass) ❓.
   Code 7 = "is NOT this option" (a leaf; the stock rules use it on HeadGear, FieldingPosition and PlayerState) 🔬 2026-12-27.
   Output a rule table, `knowledge-base/data/character_rules.md` plus a CSV: part mesh / material argument → condition in words
   (for example `Physique=Skinny AND Pants=Knee Cut → Player_Male_Skinny_Pants_KneeCut.DAE`).
6. Modding uses after decoding: re-point a part mesh path (same-length string, in place); swap which option shows
   which mesh; later (with the cluster writer) add rules.

## Adding rules: one team's own pictures ✅ (2026-12-21)
- `tools/smb4/charrules.py`: `team_picture` (copy of a stock picture rule + the uniform, stock rule gets NOT) and
  `sleeve_layer` (a see-through full-colour picture on jersey layer 8).
- AND (3) / OR (4) have exactly two children, NOT (5) one; nest pairs. One-node conditions are stored in the object.
- A uniform is known by JerseyStyle + PantPattern + SockPattern + Stirrups (away and alternate uniforms use the same
  options ✅ in game 2026-12-22). There is no team id in the rules. In the saves: `tools/smb4/teams.py` (READ ONLY).
  83 nodes too (4 different uniforms with ten values each ✅ 2026-12-22, chest protector).
- **One team only** ✅ in game 2026-12-22: rules can also name options no stock rule reads. The game answers JerseyLabelFont,
  JerseyLabelOutlineStyle (the away uniform's own value too), FrontNumberLoc, HomePark (the team's, whatever park is played
  in), AudioStrikeout and AudioCrossingHome; wrong values showed nothing. HomeTeamUniform / AwayTeamUniform (0-7) are never
  answered, and the per-slot options (`JerseyStyle_Alt_2`...) are always all answered, so nothing says which uniform is worn
  (✅ in game 2026-12-23, `lab/gear/uniform_id/`). Uniforms of a team that differ in colours only can't be told apart; the way out is a
  hidden difference (next point). AudioStolenBase
  not tried. With the uniform's four, that is ten values: no two different teams have them all the same (138 teams checked);
  only a copy of a team does. `charrules.TEAM`; optional, so packs with the four alone still load.
- **One player only** ✅ in game 2026-12-23: the team's ten values + the player's own options (`charrules.PLAYER`: face, hair, body, hands).
  The game also answers JerseyNumber (stored value = shirt number + 1). The player rule must be excluded from the team rule (NOT).
- **Hidden difference between two uniforms** (`teams.tell_apart`; looks ✅ in the editor 2026-12-23; made in a league save with backup and undo by `smb4mm uniform`, [team_looks.md](../../tutorials/team_looks.md) 🔬): sock stripes 1-5
  are only colour masks, so in the sock's colour they can't be seen; on AnkleCut stirrups stripes 1-3 lie all on the stirrup (use its colour),
  4-5 leave a faint line, ShinCut holds none whole. Pants styles 04, 05, 06 are one cut and differ in colour masks only. Text outline: 1 thin,
  2 medium, 3 thick, 4 thin + thin, 5 medium + thin, 6 thin + medium; an outline in the jersey's colour can't be seen.
- One picture for several uniforms = one rule each, and the stock rule gets one NOT per uniform. Conditions that long
  work: 1, 2 and 3 uniforms (up to 28 nodes; stock rules have 11 at most) all ✅ in game 2026-12-21 on the home uniform.
- **`IsMapBakedown=True` shows every shape at once while the game bakes a player's picture** (✅ in game 2026-12-27: with it in our picture rules, all pants
  lengths took the boot-cut one). Stock picture rules never ask for it: leave it out of ours (`charrules._unbaked`).
- Player part files with more points load fine (✅ in game 2026-12-27: pants, heads, jerseys, socks).
- **Free material layers** (🔬 2026-12-27): `Pants` 4 and up, `Socks` 4 and up, `HeadMesh` 7 and up, `JerseyMesh` 9 to 11. `LayerOptions` bits:
  1 picture, 128 normal map, 256 the picture's own see-through, 512 mask, 2048 drawn by the game at run time (logo, name, number); 16 metalness
  value and 32 skinness map are guesses ❓. Mix: 0 on top, 1 overlay, 2 multiply. UV sets count from 1.
- **Settings no stock rule touches** (🔬 2026-12-30; ours: finish of collars, necklaces, open jerseys) need a new name record each. Their order is part of
  the bytes, so of `FrontEndShared`'s file name: `charrules.add_rules` adds them in row order (a set's order changed the name on each apply). The user's own mods, built
  twice from nothing and applied in the game: the same name three times (2026-12-31).
- **Colours in the saves** (🔬 2026-12-27): a colour option has the same id as `colorKey`; type 1 = another colour id, 2 = one of the preset choices,
  3 = an exact colour. Values are linear light. `colorKey` 0 to 4 = the team's palette (team colours 1 to 3, home cloth, away cloth), exact in all
  130 teams looked at (`teams._palette`).
- smb4mm ops: `team_picture`, `sleeve_logo` (new loose files + FrontEndShared; restored like any other op).
