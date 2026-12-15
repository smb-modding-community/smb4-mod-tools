# Offline gameplay telemetry

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

Windows x64, Steam build 17068112, executable 1.0.67709.0. Live observations come from local offline
Exhibition and Season sessions in November and December 2026. The following notes describe measured
behavior and recorder design for research. The community mod manager installs data mods.

## Runtime architecture ✅ / 🔬 (2026-11-27)

The research used an external read-only sampler and a separate in-process HUD prototype. The sampler
revalidated the game build and process across launches, then treated simulation identity as a session
boundary. The HUD prototype initialized after the forwarded system DirectInput call succeeded. Its
activation was explicit and per launch, with executable fingerprint and expected-call validation before
using the callbacks. The prototype relied on manually choosing offline Exhibition. The callbacks used the
stock widget and returned to the original behavior when the event, current state or localization was
unavailable. Its in-memory state ended with the process. The stock HUD was observed independently of
the sampler, and the matching algorithm also had synthetic collision and distance checks.

For an offline observation run, confirm the build, open a disposable Exhibition, capture a pitch and
turn over to a second game or process before trusting the next sample. Record both game rulings and
the associated flight. [In-game test loop](testing_in_game.md)

## Ball and path lifetimes ✅ (2026-12-03)

The normal gameplay ball supplies current position and instantaneous velocity. The flight path is reused
across pitch, contact, fielding throws and previews. Live motion can already be in one flight while the
buffer describes another. Observed ball modes 2, 3 and 4 identified throws, pitches and contact respectively.
Mode 0 sometimes retained old velocity and mode 1 had zero velocity during preparation. Recheck mode and
simulation identity around a read. Clear flight state across simulation changes and game or play rewinds.

🔬 The sampled flight model uses a 240 Hz position sequence and an initial velocity vector. A reader can
compare the finite-difference first step with that vector, interpolate the path at the predicted collision
time and compare it with the predicted hit point. For pitches and throws, also match the origin, speed and
direction to the active ball near release. The private recorder used a 2 cm collision tolerance and kept a
first-observed speed as an explicitly approximate fallback. Samples from process polling arrive at the
recorder's cadence and should keep their own timestamps.

✅ Live release matches included a 101.8 mph pitch, 92.7 mph contact and 118.8 mph throw. A different pitch
slowed from 89.0 to 79.1 mph and a fielding throw from 79.8 to 70.2 mph. Use the release vector for the
throw metric and the instantaneous vector for a live speed indicator. Return throws can also occupy throw
mode. Classifying game-action throws requires play and fielding context.

## Coordinates, contact and pitch movement ✅ / 🔬 (2026-12-03)

Ground is X/Y, up is +Z, position is in meters and velocity in m/s. Center field is the +X,+Y diagonal
from home. For initial vector `(vx, vy, vz)`:

| Metric | Calculation |
| --- | --- |
| Release speed or exit velocity (mph) | `hypot(vx, vy, vz) * 3600 / 1609.344` |
| Vertical launch angle (degrees) | `degrees(atan2(vz, hypot(vx, vy)))` |
| Spray from center (degrees) | `degrees(atan2(vx - vy, vx + vy))`, negative toward left field in the observed orientation |
| Feet | Meters divided by `0.3048` |

✅ A matched left-center home run used initial vector `(21.594753, 36.625751, 26.700626)` m/s. It gives
112.31 mph, 32.13° launch and −14.48° spray. The predicted distance was 409.475 ft and the game showed
409 ft. Twelve additional matched contact samples were within 7 µm of the predicted collision point and
the first-step mean speed vector differed by at most 0.117 m/s from the stored launch vector. The game's
internal batted-ball direction classifier uses a world-position bearing half a second into the path.
That bearing and initial-vector spray answer different questions. Likewise, predicted first contact,
sampled carry, observed max height and the distance on a ruled home run are different measurements.

🔬 The game defines a strike plane at `x+y=0.66` m. Interpolate between consecutive pitch samples whose
plane distances cross from positive to nonpositive. Use an early live sample near release to project a
straight-line reference to that plane. If `S` is its position, `V` its velocity and `C` the observed
crossing, take `t=(Cx+Cy-Sx-Sy)/(Vx+Vy)` and `D=C-S-V*t`. Catcher's-right movement in inches is
`(Dx-Dy)/(sqrt(2)*0.0254)`, and up is `Dz/0.0254`. This includes gravity. A gravity-only reference uses
9.81 m/s² downward and answers a different question, without isolating spin from drag.

✅ The prediction snapshot remained zero in a live pitch test. Live interpolation produced a result for
all four deliveries in a follow-up sample. If contact replaces the pitch before the crossing, the tool
can briefly extrapolate the last live position and velocity. Mark that estimate separately. When verifying
the arithmetic, use a constructed path at known lateral and vertical displacements, then compare live
output with recorded crossing samples.

## Plays, game state and player tracking ✅ / 🔬 (2026-12-09)

- Resolve batter and pitcher through active batting order and defensive assignment at delivery, and the
  pitch type through the current pitch context. Roster GUIDs can be resolved against the active league
  or stock roster databases. Treat missing names as gaps. Names alone cannot identify a player.
- Keep play number, batting side, batter GUID and the active plate-appearance record. A live example
  had the active appearance in slot 6 while the scoreboard read 7. The last allocated matching record
  can finish after the scoreboard advances. Validate the side and player before updating an old play,
  and preserve a prior foul within that same plate appearance. Rule queues and finalized appearance
  results take precedence over an early generic display such as “Ball” or “Batter out.”
- Map `BallFielded` and `BallThrown` defensive-position values through the fielding lineup captured for
  that play. The catcher of a throw and the fielder who handled the batted ball can be different players.
  Verify credited results against the score state, including flyouts, putouts, relays and double plays.
- Active defensive slots plus current offensive runners and batter give the player set to track.
  Check each actor and transform type, match the actor's player GUID to the roster entry and reject
  unstable snapshots when half-inning or play changes during the read. A null actor or invalid transform
  leaves a gap. Keep timestamped player frames through the end of the play, since movement can outlast
  the last ball flight. A substitution changes lineup roles while the GUID still identifies the person.
  One live bases-loaded play resolved all 13 active players. A separate catch replay resolved the batter
  and all nine defenders at the first recorded contact frame.
- Store pitches, contact, throws and standalone baserunning on one timeline, allowing rulings without a
  captured flight. A resumed match may reuse the match identity. Distinguish continuation from a rewind
  and flag incomplete recordings. The archive's lineout and popup labels were display rules applied
  to ruled flyouts, not native scoring categories.

Running reads matched rosters, defensive roles and sampled active players. Desktop fixtures covered
delayed results, event turnover, lineup changes and replay scrubbing. Full coverage of all rulings and
visual verification of every recorder view were outside those tests. Check strikeout, foul, groundout,
flyout and extra-base hit transitions in the same session. Add a substitution and a runner-only play,
then compare snapshots with the visible lineups, score and replay.

## Ruled home runs and native HUD ✅ (2026-11-27 to 2026-12-04)

`HomerunRuled` provides distance and runs. The prediction in `HitPrediction` can appear early and can
be superseded by physical play. One right-field home run had a 4.414-second lead from first predicted
home run to ruling. Treat that value as one sample. The offline HUD prototype cached matched launch
telemetry and associated it with the ruled event using simulation, collision, direction and distance.
It kept the localized heading, distance and RBI text and added metrics only for a valid match.

Live checks saw telemetry in the distance notification and RBI banner. English reused the game's
formatted feet value. Japanese in the tested prototype used feet with English telemetry labels.
The Step Out screen failed to associate telemetry reliably and was removed from the prototype.
Test ordinary homers, grand slams and a long ball that stays in play. Compare with independent
flight data, and check the stock presentation when telemetry is missing. See [GUI layouts](formats/gui_layouts.md)
and [home-run audio states](formats/wwise_events.md).

## Pitch charts and scoring cues (2026-12-11)

- 🔬 The HUD brackets use collision-box half extents of 0.243 m horizontally and 0.207 m
  vertically, plus 0.064 m on each side. With a center 0.797 m above ground, the display
  rectangle is 0.614 × 0.542 m (24.17 × 21.34 in), with the bottom at 0.526 m (20.71 in).
  Plot the ball center at the strike plane. These are display extents. The pitch call comes
  from the game's ruling.
- 🔬 The chart prefers a complete game projection. When an incoming sample is available, the
  projection must match it within 0.04 m at the same depth. If the projection is missing or disagrees, interpolate
  a recorded crossing or, for a short admissible gap, extrapolate from the last incoming velocity
  and label the estimate. Keep rows with unavailable crossings in the pitch list. In one archived
  changeup the projected height was 19.29 in and the recorded crossing was 19.32 in. Both were
  below the 20.71 in bracket. The prior projection-only chart and chronological playback were
  tested in a desktop fixture. The current fallback order is from source inspection.
- 🔬 The recorder associates called and swinging strike and strikeout rulings with the active
  pitch and checks the count on strikes. Older generic results remain unclassified. Keep
  pickoff and disengagement signals together for a single attempt, then split a later attempt.
  Associate steal intent and outcome with the runner GUID and destination base. An attempt
  during delivery belongs with that pitch. Between-pitches events can form a standalone play,
  and player-only replays can represent plays with no recorded throw. Fixtures covered
  consecutive disengagements, the limit balk, safe and inning-ending pickoffs, a steal between
  pitches and a caught stealing during a delivery. Fresh captures of these rulings are open.

## Watching, simulation and saved results 🔬 / ❓ (2026-12-11)

The read-only recorder requires an active game identity, score state and both lineups. It does
not require a human controller or foreground focus. ❓ Watch Game looks compatible with those
requirements. The saved recorder metadata lacks a Watch Mode flag and the attempted test did
not reach a visible game, so there is no confirmed Watch Game capture. Schedule simulation can
produce outcome records, but supplying pitch or player trajectories would require a separate
source of samples. [Saved-season results](data/saves_and_dbs.md#cpu-games-and-schedule-results-2026-12-11)

## Offline camera observations (2026-12-11)

- ✅ The first offline free-camera trial could toggle and return control, but the player saw
  severe white flashing. 🔬 Investigation found that the trial shared storage for the world pose
  and inverse view. The stock camera uses distinct storage, and the renderer rebuilds the view.
  The revised fixture checked that rebuilding the view and view-projection caches leaves world
  pose intact. Visual verification of the revised camera remains pending.
- 🔬 The private prototype starts at the active camera pose and restores the normal viewport
  binding when disabled. A home-plate preset puts the camera 7 m behind the plate and 3 m above
  the ground, aimed toward pitcher height at mound depth. A fixture checked position, aim and
  repeated reset. For a live comparison, check batting view, pauses, camera cuts, culling and
  restoration during a disposable offline Exhibition. Preset placement across parks remains open.
