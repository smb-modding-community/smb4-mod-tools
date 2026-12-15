# Wwise music and crowd events

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

Build 17068112, Windows x64 executable 1.0.67709.0, Wwise bank version 140. Findings recorded through
2026-12-09. Bank IDs below identify serialized audio objects in the installed data.
For authoring tool compatibility, see [Wwise soundbank versions](https://github.com/rehan-remade/universal-modder/blob/main/knowledge/techniques/wwise-soundbank-versions-and-open-toolchain.md).

## Home-run music 🔬 (2026-12-04)

`D3D12/assets/audio/wwise/sb_music.bnk` defines a music switch, playlists and timing. `HomerunRuled`
dispatches `play_homerun` below four scored runs and `play_grandslam` at four or more. The bank's
switch object 519315565 routes those states to playlists 662466690 and 854192142 respectively. Both
use 11 equal-weight choices, step-random shuffle and a five-item repeat exclusion. Corresponding
segments share the same source media, and a third state shares it too. Its gameplay role is open.

| Streamed WEM ID | Segment entry (s, rounded) |
| ---: | ---: |
| 57904961 | 98.75 |
| 272381468 | 123.43 |
| 299671584 | 113.10 |
| 435477412 | 123.33 |
| 474801350 | 107.41 |
| 552355306 | 91.27 |
| 747461168 | 107.38 |
| 878157518 | 143.25 |
| 892723392 | 90.68 |
| 938897901 | 121.49 |
| 974814619 | 86.02 |

Stock media is stereo 48 kHz Wwise Vorbis. Segment entry is a timeline position. Inspect track clip start,
source offset, trim and exit as well. Replacing a shared WEM affects the other states that reference it.
A temporary bank redirected one regular-home-run track's media and clip source, keeping grand-slam and
third-state sources. The diagnostic WEM matched the original 6,382,080 samples and placed a chime at
107.407 s. This passed bank parsing only. The community `stream` op targets existing streamed media.
New music states and playlist-tree rewrites are separate research. [Mod manager Wwise operation](../../mod-manager/mod_json_reference.md)

## Team-scoped cue experiments ✅ / 🔬 (2026-12-04)

- ✅ In a live sample, both HUD team definitions shared active and source GUIDs with their corresponding
  character-build records. The offense selector identified the batting team even when it was the opponent.
  A revised custom bank test reached the intended team callback but played stock audio. The first bank
  trial caused missing music and a crash entering a mode. Restoring stock recovered the game. Ordering
  child objects ahead of parents made the revised bank closer to stock but did not establish playback.
- ✅ Using a separate WAV voice on the ruled event worked audibly with the stock bank. Stock music
  could still play underneath even when the ordinary scoring state request was skipped.
  🔬 A later standalone XAudio2 test used `CinematicEnding` for fade-out and `AtBatStarting` as a
  fallback. It muted the stock music parameter during playback and restored the latest slider level
  on voice cleanup. Interruption, early fade, slider changes and playback failure were tested in a harness.
  In-game verification of the fade and mix fix is pending.
- Reproduce with an original chime and separate regular-homer and grand-slam cases. Verify trigger,
  audible output, transition, opponent fallback and the original mix after the next batter.
  A callback log and a parseable bank establish different parts of the chain.

## Anticipation and downtime 🔬 (2026-12-09)

- In `sb_sfx_crowd.bnk`, event `0x20E00C87` starts crowd switch `0x0C7FC956`. The game's
  `HitPredictionAvailable` dispatch reaches that path for observed static hit categories 3–6. The
  separate home-run ruling event routes to bank event `0x7D843EED`, which includes a stop for the
  switch. A harness tested projected-home-run and deep-fly tiers and canceling a pending cue on a stop.
  Live custom crowd playback remains open. Use [prediction and ruling](../gameplay_telemetry.md) to
  test a long flyout alongside a confirmed homer.
- `PlayStarting` arms a repeating 20-second downtime timer and `BallPitched` clears it according to
  static tracing. The English bank event `0x86B20F82` has one Play action at 33% and targets random
  container `0x3E59FACD`. Two child pools contain 48 and 51 distinct WEMs respectively. This path
  uses the shared crowd bank. WEM 729732275 is one identifiable example, and is also used by event
  `0x3C4EF070`. To verify, inspect the event-action and child link chain in the local bank, then
  time repeated waits before and after delivery in offline play. A silent 20-second interval can
  occur by design.
