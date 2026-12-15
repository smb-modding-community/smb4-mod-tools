# CPU gameplay and contact behavior

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

Steam 17068112, Windows x64 executable 1.0.67709.0. Findings recorded through 2026-12-09.

## Baserunning and throws 🔬

- The stock AI aggression value uses a uniform random draw raised to 1.5 when the override is negative.
  A nonnegative override supplies a fixed value. The runner's decision state caches it at initialization
  or reset. Static traces lead to in-play advance decisions and a step-off or pickoff steal check.
  Ordinary steal frequency during delivery is unmeasured. An identified debug JSON setting still needs
  a retail startup/load test. The staged research tool only proved the stock read and write/restore
  in isolated memory. Differences in gameplay remain unmeasured.
- Cannon Arm's stock full-power speed bonus uses a value of 4.5 before chemistry multipliers of 0.5,
  1 or 2. A prototype varied this coefficient while preserving the stock activation threshold.
  The combined build and relay passed offline checks. Live speed and the units of the coefficient
  require calibration against the release vector.
- To verify advance decisions, keep teams, Ego, park and base/out states matched. Compare borderline
  extra-base attempts over repeated plays after new runner state is initialized. For Cannon Arm
  compare matched full-power throws at each chemistry tier using [release measurements](../gameplay_telemetry.md).

## Batting and catching 🔬

- A confirmed contact branch feeds random variation in the range −20 to +20 into a component of
  `HitParams` that reaches the angular-velocity vector. The scheduled-swing path has a −60 to +60
  draw feeding that spin component, a separate broken-bat draw, and a distance-dependent random
  contact check near the edge of the reticle. Initial linear velocity has separate inputs. These
  traces establish the destinations of the random values. Their live distributions and later
  broken-bat effects are open.
- The `ChasingBall` state uses an active ball forecast when selecting a pursuit target. `ActiveCatch`
  also samples the forecast and compares a random draw with deflection and miss thresholds. Its
  success path grants possession and emits `BallFielded`. Fielder selection, reaction delay and
  the frequency of failures have yet to be measured.
- For ordinary contact, let `t` be signed contact depth divided by 1.8, positive on the mound side,
  and `h` be lateral pitch location in meters, positive inside. The reconstructed batter-relative
  yaw is `y = 105*sign(t)*abs(t)^1.5 + 36*h` degrees, mirrored for left-handed batting. Internal hand
  values for left, right and switch were 0, 1 and 2. Earlier contact increases pull-side yaw.
- Two multipliers in the contact-quality calculation are
  `exp(-max(min(abs(y-15),80)-10,0)^2/12800)` and `exp(-(y-150*h)^2/45000)`.
  Holding other terms fixed, numerical evaluation found an earlier speed peak at 0.20 m inside
  than at 0.20 m outside. This is a calculation from a static trace. Live testing should hold the hitter,
  pitch type and velocity constant and compare batted-ball metrics for mirrored locations and timing bins.
