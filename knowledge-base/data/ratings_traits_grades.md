# Ratings, traits, positions and grades (build 17068112)

Probe 2026-12-06 (test league, probe save via `lab/ratings/make_grade_probe.py`, restored after). Full tables,
all trait descriptions and screenshots: `lab/work/gradeprobe/results.md` (+ png). Status: ✅ = read in game.

## Save storage ✅
- Ratings: `t_baseball_players` power, contact, speed, fielding, arm, velocity, junk, accuracy (1-99).
- Primary position = player option key 54: 1 P, 2 C, 3 1B, 4 2B, 5 3B, 6 SS, 7 LF, 8 CF, 9 RF.
- Secondary position = key 55: 2-9 as above, 10 IF, 11 OF, 12 1B/OF, 13 IF/OF (none = no row).
- Traits: `t_baseball_player_traits` (trait, subType); names from localization `Trait/<ENUM>/<variant>/Name`.
  trait/subType -> name mapping not decoded yet ❓.

## Grades ✅ (no numeric overall or team grade is shown anywhere in the UI)
Batters, all five skills = v, 2B, bats R: F <=6, E- 9-11, E 14-16, E+ 19, D- 22-27, D 29-32, D+ 35-40, C- 42-45,
C 47-50, C+ 53-55, B- 58-60, B 63-65, B+ 68-73, A- 76, A 78-84, A+ 86-89, S >=91 (steps of ~2.5, so edges +-2).
- Primary position does not move the letter (all 8 positions same grade at 24 and at 50). Batting hand does:
  switch hitters grade higher (Liane, all 50: R = C, L = C, S = C+).
- Pitchers: grade is not v alone (VEL=JNK=ACC=v): v 1-20 all C, roles/arsenal shift it; S from about 88.

## Traits ✅
Three tiers per trait, picked by Team Chemistry (count of teammates of the trait's chemistry type; bar split
2 | 5 | 2). Positives 1x/2x/4x; negatives listed worst first (more same-chemistry players = smaller penalty).
Elite <pitch> only offered for pitches in the arsenal. Per-trait numbers: results.md section 2.
