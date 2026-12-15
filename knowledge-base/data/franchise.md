# Franchise saves and offseason

*Contributed by AnthonyPFAVG (public branch `knowledge-base/runtime-research`, 2026-12-09); not yet checked by us.*

Steam 17068112, Windows x64 executable version 1.0.67709.0, sampled SQLite schema version 1625. Research
recorded through 2026-12-09. See [save framing and GUID encoding](saves_and_dbs.md) and
[ratings, traits and grades](ratings_traits_grades.md).

## State and joins 🔬

Identify Franchise by a populated `t_franchise` row. Ordinary leagues can have the same table definitions.
The row links a league GUID to the controlled team GUID. Editing the source customization league after creation
does not change this Franchise copy.

| State | Table or view and interpretation |
| --- | --- |
| Phase | `t_franchise.inOffSeason`, `offSeasonTicksCompleted`, `ticksUntilTrainingRespawn` |
| Current salary and budget | `t_salary` by Franchise and player GUID. Salary and `t_franchise.incomePerTick` use units of $200. The latter is the league budget. |
| Development funds | `t_franchise_team_cash` by Franchise and team GUID, credited in dollars. `t_franchise_training` tracks cost, slot, lifetime, purchase and optional trait, pitch or position rewards. Manager Moment queues track choices and loyalty deltas. |
| Rostered players | `t_baseball_players.teamGUID` and `t_franchise_unavailable_players` by Franchise and player GUID, including loyalty and `fairMarketSalaryAtSeasonStart`. |
| Available players | `t_franchise_available_players` by Franchise and player GUID, with `ticksSinceAdded`, `ticksSinceLastSalaryDrop` and `watched`. `t_league_available_players` is a separate pool keyed by local IDs. |
| Pending state | `t_franchise_player_extensions` and separate tables for pending arrivals, retirements, resignations and controlled-team departures. `v_franchise_players_including_pending_players` includes pending entries omitted from the ordinary roster view. |
| Next season | `t_franchise_season_creation_params` stores season length, innings, playoff rounds, series length and extra-innings runner setting. `t_franchise_seasons` links generated seasons. |
| Existing seasons | `t_seasons` has a GUID and local ID. Fixtures join the local season ID. Game and playoff records point to results through game IDs. Older seasons can retain standings snapshots with no active schedule rows. |
| Stats and news | `t_stats_players` is a statistical career identity with an optional live-player link. Follow aggregator and season associations to batting and pitching totals. `t_franchise_news` joins typed records on `newsEntryID`, then to historical player snapshots by snapshot ID. Salaries there describe past events. |

### Editing on a disposable copy 🔬

Read the actual triggers in `sqlite_schema` before changing assignments. Deleting an available-player row
can delete the unassigned base player and cascade to options, colors and traits. In a tested signing
transaction, assigning the team GUID before deleting the market row preserved the player. Reconcile
salary, availability, loyalty, pending extensions, lineup variants, defense, rotation and current-team
links for career aggregates in the same transaction. Historical snapshots can survive retirement with
null live-player links. Compare the whole GUID-to-local-ID map, not just the edited player.

An offline companion prototype tested sign-and-release and multi-team roster swaps on copies of two
Franchise databases. It reopened compressed results and checked identity, lineups, options, traits, colors,
historical news and game stats. It also exercised a constructed season rollover. Retail opening and resaving
these edited files remains open. For a first live test use an isolated Franchise and one loyalty change, then
compare the displayed value, advance one game, reload and inspect the new save.

## Economy and retirement formulas 🔬

These are static reconstructions checked against representative saved fields and arithmetic. Controlled
live UI inputs and outputs are still needed. Dollar values below are shown after conversion from internal
salary units where applicable.

| Calculation | Reconstructed behavior |
| --- | --- |
| Starting league budget | Round mean starting payroll plus $9M to the nearest million. If that falls below maximum starting payroll plus $2.5M, round that maximum-plus-margin upward to a million. |
| Development credit after regular-season game `g` of `N` | With `S = max(0, budget - current payroll)`, use `floor(S*g/N) - floor(S*(g-1)/N)` with single-precision intermediates. Payroll is recalculated, so a roster move can affect later credits. |
| Valuation | Clamp the continuous salary input score to 0–1, then apply a role multiplier of 1, 1, 0.975, 0.95 or 0.9 for role values 0–4. For the adjusted score `s`, use `$500,000 + $49,500,000*s^2.7` and round to $100,000. Role labels and upstream rating mappings remain open. The age term has zero weight on this build. |
| Asking salary in retention | Start with current valuation. Add a loyalty adjustment falling linearly from +$3M at loyalty 0 to zero at 80 and approximately −$712,500 at 99. Apply a $500,000 floor and round to $100,000, then use at least the current salary. |
| Acceptance at current salary | Subtract `min(1, ((ask - current salary)/$3M)^2)` from 1. At $6M current, $9M valuation and loyalty 99 the reconstructed ask is $8.3M and acceptance is about 41.2%. Display rounding remains open. |

The retained `fairMarketSalaryAtSeasonStart` is a historical valuation baseline. Retention recomputes
current valuation. An older migration introduced `t_franchise_next_season_asking_salaries` and a later one
removed it. To check the distinction, compare an unchanged player's retention screen with one whose
valuation changed through development after the season began.

The retirement helper takes age. Put `x = clamp((age - 19)/31, 0, 1)`. Below 39 its probability is
`7.5*x^8`. At 39 and above use `2.17*(x - 0.57419354)^0.4 - 0.54`. Example outputs are 3.78% at
35, 14.93% at 38 and 21.32% at 39. The roll always succeeds by age 50. The main offseason pass can
consume a precomputed retirement result. The age increment is queued before the retirement/resignation
pass. Which age the pending and direct paths see in practice remains open. Arresting skill decline is
a separate problem from the retirement roll.

## Negotiation and rollover evidence 🔬

Five complete saved offseason windows from two Franchises each show final playoff result, championship,
retirement news, re-signing decisions, rounds 1–31 and the next opener. The five windows contained 40
retirements and 733 reported CPU pickups, 613 in rounds 10–20. One round 31 still recorded a pickup.
One watched free agent's retained ask fell from $19.7M to $15.8M before the round 1 summary and $7.2M
before the round 15 summary, with a $7.2M signing before that summary. The four other windows retained
no price-change rows. A decay formula and CPU signing strategy require active-state evidence.

`t_franchise_news_traded` records one team's signed and released player snapshots. Treat it as a roster
replacement event. Its row count differs from the CPU pickups in round summaries. Separate rejected
extensions and departures can refer to the same player. Retained retirement ages spanned 30–43, without a
denominator by age for estimating rates. One window had additional signing news after the last round and
before the opener. Another useful checkpoint is after game 1, when saved income and development news may
appear.

To reproduce, select a championship and the following regular-season game 1 in
`t_franchise_news_game_result`, then join the typed round and salary records by `newsEntryID` in order.
Require all 31 distinct round values before treating the window as complete. Join through the news player
identity to follow a single player across snapshots. For a fresh run, record the pool, salaries, pending
states and scheduled games before retention, after each round, at Opening Day and after game 1. The
original fresh-launch attempt yielded no visible game process, so the observed sequence comes from saved
news. Prospect generation, training selection, skill-arc probabilities and season-generator limits are open.

With the opener and championship IDs selected and `:franchise_id` bound to the Franchise local ID,
this read-only query retrieves the per-round part of the timeline. Use strict bounds so the two
endpoint events remain separate from the negotiation data.

```sql
SELECT rounds.round, rounds.playersPickedUpByAITeams
FROM t_franchise_news AS news
JOIN t_franchise_news_negotiation_round_result AS rounds USING (newsEntryID)
WHERE news.franchiseLocalID = :franchise_id
  AND news.newsEntryID > :championship
  AND news.newsEntryID < :opener
ORDER BY news.newsEntryID;
```
