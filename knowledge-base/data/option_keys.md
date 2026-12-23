# Option keys: the master table (from Characters.mac)

**Key fact 🔬 (2026-11-25):** every Characters.mac `Option` has `mCategoryID` (u32 @1 of the 28-byte packed object)
and `mOptionID` (u32 @6). **`mCategoryID` is the `optionKey` used in the saves**, for players
(`t_baseball_player_options`) **and teams** (`t_team_attributes`), and `mOptionID` is the stored value. This was
cross-checked against the 23 keys read in the in-game editor and three players' saves (disposition, jersey number,
undershirt, bat style/grip all line up). Names come from the Option string data (category+option back to back, in the
same order as the objects; split by hand below). Reader: `tools/smb4/charmac.py` (name splitting there is still WIP).

Status: ✅ = also seen in the in-game editor; 🔬 = from the rulebook + consistent save data; ❓ = name/order not certain.

## Player keys
| Key | Category (count) | Values / notes |
|---|---|---|
| 0 | Gender (2) | Male 0, Female 1 ✅ |
| 4 | ThrowingHand (2) | Left 0, Right 1 ✅ |
| 5 | BattingHand (3) | Left, Right, Switch ✅ |
| 6 | CurrentBattingHand (2) | runtime |
| 7 | FieldingPosition (10) | (none), P, C, 1B, 2B, 3B, SS, LF, CF, RF 🔬 |
| 8 | Disposition (7) | Competitive 0, Jolly 1, Droopy 2, Tough 3, Egotistical 4, Relaxed 5, Timid 6 ✅ (personality) |
| 9 | HeadGear (4) | None, Defensive, HeadGear, Helmet/Hat. ✅ **Runtime only** (B2, 2026-11-26): no editor control and no rows in league saves (also none for 6, 10, 11); value order not checkable this way |
| 10 | PlayerState (5) | Offense_Batting, Offense_Baserunning, Defense, Bench, BenchWithHat (runtime) |
| 11 | IsMapBakedown (2) | runtime |
| 12 | HeadShape (46) | Shape01-32, C001-C014; editor shows +1 ✅ |
| 14 | EyebrowShape (4) | editor +1 ✅ |
| 15 | HairStyle (23) | None + 22 ✅ |
| 16 | FacialHairStyle (23) | None + 22 ✅ |
| 17 | EyeblackStyle (13) | None + 12 ✅ |
| 18 | HelmetTar (2) | Speck 0, Gobs 1 ✅ |
| **19** | **EyewearStyle (16)** | None + 15 🔬 (*not* 28) |
| **20** | **JerseyNumber (101)** | "00" = 0, "0" = 1, … "n" = n+1 (#31 → 32) ✅ |
| 22 | Body (7) | FemaleAthletic 0, FemalePetite 1, FemaleBeefy 2, MaleSkinny 3, MaleAverage 4, MaleBeefy 5, MaleRipped 6 ✅ |
| 25 / 26 | ElbowGuard / AnkleGuard | No 0, Yes 1 ✅ |
| **27** | **Undershirt (5)** | None, Shoulder, Elbow, Forearm, Wrist length ✅ |
| **28** | **LeftArmTattoo (15)** | None + 14 🔬 |
| 29 | RightArmTattoo (15) | None + 14 ✅ |
| 30 / 31 | CompressionSleeve Left / Right (10) | None + 9 ✅ |
| 100 / 101 | CompressionSleeve Left/Right length (3) | Short, Medium, Long 🔬 |
| 102 / 103 | CompressionSleeve Left/Right pattern (5) | Plain + 4 🔬 |
| 32 | PantLength (4) | BootCut 0, AnkleCut 1, ShinCut 2, KneeCut 3 ✅ |
| **36** | **Wristband (4)** | None, Left, Right, Left+Right 🔬 |
| 37 / 38 | WristTape Left / Right (3) | None, WristOnly, WristAndHand 🔬 |
| 39 | BattingGloves (7) | None + 6 ✅ |
| 40 | Cleats (8) | LowCut_01, MidCut_01, HighCut_01, LowCut_02, MidCut_02, MidCut_03, HighCut_02, HighCut_03; editor +1 ✅ |
| 41 | WristTapeStyle (9) | ✅ |
| 42 | UmpireType (2) | Base, Plate |
| 43 | BatBranding (6) | 🔬 |
| 44 | BatGripTape (2) | 🔬 |
| 45 | BatPaintStyle (6) | None + 5 🔬 |
| 46 | BatPineTar (3) | None, Light, Heavy 🔬 |
| **92** | **BatStyle (6)** | editor +1 ✅ |
| **93** | **BatGripStyle (4)** | editor +1 ✅ |
| 50 | BattingRoutine (16) | editor +1 ✅ |
| **104** | **HelmetStyle (6)** | 🔬 (*not* wristband) |
| 105 | Helmet (2) | Style01/02 🔬 |
| 106 | FaceGuard (3) | None + 2 🔬 |
| 108 / 109 / 110 | Audio Strikeout / StolenBase / CrossingHome (35) | team SFX picks 🔬 |
| 111 | PlayerVoice (50) | editor +1 ✅ |
| 114 | StubbleStyle (6) | None + 5 ✅ |

Not in Characters.mac (gameplay/text, not appearance): 48, 49, 51 (stance ✅), 52 (walk-up song ✅), 53 float, 54, 55,
57-65 (pitches), 66/67 names, 107.

## Team keys (`t_team_attributes`, same namespace)
| Key | Category | Notes |
|---|---|---|
| **2** | **HomePark (23)** | ✅ (B2, 2026-11-26) Moose 15 = Stade Royale; HOME PARK ▶ → 16 = Battery Bay (+1 per ▶). Test league: 20 teams have the values 0-19 with no repeats (test `team_key2_is_home_park`). Rest of the slot order 🔬. **The earlier "23 = home park" (MODLOG 2026-11-24) was wrong.** |
| 163 / 164 | Away / Home TeamUniform (8) | 🔬 |
| 21, 76, 115, 123, 131, 139, 147, 155 | JerseyCut home, away, alt 1-6 (Classic, Sleeveless) | 🔬 |
| **23**, 77, 116, 124, 132, 140, 148, 156 | **JerseyStyle** home, away, alt 1-6 (26 each) | 🔬 Moose 23=0, 77=0, 116=24; Sirloins 4/4/4 |
| 94, 95, 121, 129, 137, 145, 153, 161 | JerseyLabelOutlineStyle (7) | 🔬 |
| 96, 97, 122, 130, 138, 146, 154, 162 | FrontNumberLoc (None, Left, Right) | 🔬 |
| 86, 91, 120, 128, 136, 144, 152, 160 | JerseyLabelFont (10 fonts, ids 0-19 sparse) | ✅ **86 = home uniform, Torso "Text Font"** (B2): editor 8 = id 12, editor 9 = id 13. Ids used: 0,2,3,4,5,7,9,12,13,19; editor number = 1-based rank in that list fits both points 🔬. Others 🔬 (91 away, 120-160 alternates likely). Saving the uniform editor also adds keys 163 = 0 / 164 = 1 (type 5, Away/Home TeamUniform) if missing |
| 33, 79, 117, 125, 133, 141, 149, 157 | PantPattern (10) | 🔬 value + 1 = editor number; picture style = value + 1 except **5 = Style07, 6 = Style06** (Characters.mac, seen in the editor 2026-12-23) |
| 34, 80, 118, 126, 134, 142, 150, 158 | SockPattern (6) | 🔬 |
| 35, 81, 119, 127, 135, 143, 151, 159 | Stirrups (None, AnkleCut, ShinCut) | 🔬 |
| 108 / 109 / 110 | Team SFX: strikeout / stolen base / run scored | 🔬 |

**One team's uniform = 10 values** (what `team_picture` / `sleeve_logo` can see ✅ 2026-12-22): the 4 below + name font, outline
and number side of that uniform + team keys 2, 108, 110. The uniform's 4, read by `tools/smb4/teams.py`: home 23/33/34/35,
away 77/79/80/81, alternate k 116/117/118/119 + 8*(k-1); jersey cut 21 / 76 / 115 + 8*(k-1), 1 = Sleeveless. Home values
matched the game's picture rules ✅ (Sirloins, Moose 2026-12-21).

**To verify in game:** the home-park slot order (key 2 value → park; Moose 15 = Stade Royale), and one jersey-style change.
