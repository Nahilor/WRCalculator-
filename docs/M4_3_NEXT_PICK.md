# M4.3 Best Next Pick

Status: engine, UI mode, reliability workstream and benchmark (see sections). Decisions: D-022 (engine), D-023 (reliability).

## 1. Architecture assessment (before M4.3)

| Need | Existing system reused | Gap found |
|---|---|---|
| Ability traits (CC, mobility, roles) | `draft/abilities.py` records → `ChampionDraftTraits` | Reviews are AI-made; there is no human-review status (addressed in §6) |
| Lane matchup | `draft/lane.py` `evaluate_matchup` | It re-read `champion_traits.json` on every call (15 ms per matchup); now cached (0.8 ms), results unchanged |
| Team composition | `composition.analyze` / `_total` (partial teams scale their targets) | None |
| Enemy response | `analyze(..., enemy=)` response dimensions and `enemy_rules` (D-021) | Needs enemy positions; unknown positions are placed on free positions, which affects nothing position-dependent (see `enemy_members`) |
| Availability and roles | official positions (`plays`), bans, picks | Ally-side only; no user champion pool → new `DraftState.pool` |
| Search | `generate_candidates`, `beam_search`, `exhaustive_search` | Fills *every* open position; there was no single-pick evaluator |
| Kit simulation for trades | generic, Yone and Hwei simulators | 92 "unclassified" conditional damage clauses are never simulated (e.g. Darius Q blade; §6) |

Conclusion: `draft/next_pick.py` orchestrates these systems and holds no champion knowledge or scoring of its own. All of its numbers are in `data/draft/next_pick.json`.

## 2. Draft-state schema

`DraftState`:
- `allies`: position → champion (ally positions are known).
- `enemies`: list of `EnemyPick(champion, position | None)`.
- `bans`.
- `my_position`: optional; `None` means any open ally position.
- `pool`: optional; `None` means the whole available roster.
- `phase`: `auto | early | mid | late`. With `auto`, 0–1 revealed enemy picks is early, 2–3 is mid, 4–5 is late.

`validate_state` rejects:
- unknown positions or champions;
- duplicate picks;
- picked-and-banned champions;
- more than 5 enemy picks;
- two enemy picks in one position;
- no open ally position, or a `my_position` that is not open.

It warns about enemies off their official position and about pool champions already gone.

The state handles:
- empty drafts;
- partial drafts;
- flexible champions: each champion is evaluated at every open position it plays, and the best one is kept with `other_positions` listed;
- unknown enemy positions: these are listed as "possible laners" and never scored as a matchup;
- incomplete pools: pool champions that cannot play an open position are skipped.

## 3. Scoring methodology

For every eligible (champion, position) pair:

| Perspective | Definition | When unknown |
|---|---|---|
| Team value | Mean of (a) the composition score of the allies plus the candidate, without enemy, and (b) the composition score of the best completion of the remaining positions from `beam_search` (4 candidates per position, beam 10). | never |
| Lane counter | `evaluate_matchup` against the enemy confirmed at that position | no enemy confirmed there |
| Strategic counter | Weighted mean of the active enemy-response dimensions (peel vs engage, sustained damage vs frontline, peel vs dive, lockdown vs mobility, escape vs pick) for the allies plus the candidate | no rule active |
| Flexibility (early) | Open positions the candidate officially plays: 1 → 0, 2 → 50, 3+ → 100 | n/a |
| Blind-pick lane safety (early/mid, laner unknown) | 25th percentile of the candidate's lane assessments against every available champion officially playing the position. Low means easy to counter. | no opponents left |

**Combined score.** A weighted geometric mean of the known perspectives. With equal weights, 90/90/20 gives 55 and 70/70/70 gives 70, so one disastrous perspective cannot be hidden. Unknown perspectives are left out and reported, never counted as low.

**Priority weights** (team / lane / strategic):

| Priority | Team | Lane | Strategic |
|---|---|---|---|
| balanced | 1 | 1 | 1 |
| lane | 0.75 | 2 | 0.75 |
| teamfight | 2 | 0.5 | 1 |
| counter | 0.75 | 1.5 | 2 |
| scaling | 1 | 1 | 1, and the lane assessment uses its kit level-curve preference, with a warning that no late-game data exists |

**Phase adjustments:**
- early: strategic × 0.75, plus flexibility 0.5 and blind safety 0.75;
- mid: plus blind safety 0.5;
- late: lane × 1.25 and strategic × 1.25.

**Search** runs in two stages:
1. Every pair gets the cheap perspectives. That is 47–209 pairs, at about 0.5 ms per composition analysis and 0.8 ms per lane matchup.
2. The best 12 champions get the completion search (about 0.1–0.2 s each) and blind safety.

This is a limited-depth lookahead. The ally side is completed by the existing search; enemy picks still to come are **not** predicted, because there are no pick-rate data and the project does not invent them.

## 4. UI

The Draft Optimizer tab now has a third mode, **Best next pick**, next to Full draft optimization and Lane counter-pick.

**Inputs:**
- ally picks by position;
- up to five enemy picks, each with an optional position ("Unknown");
- bans;
- picking position (any open position, or a specific one);
- priority;
- pick timing (auto, early, mid, late);
- entire roster or own pool.

**Outputs:**
- the ranking table: combined score, team, lane, strategic, blind lane safety, flexibility, confidence and coverage;
- what the team still needs;
- for each candidate, an expander with the perspective table (unknown perspectives marked "left out, not counted as low"), every explanation section and the evidence mix.

Helpers are in `ui/next_pick_helpers.py`, rendering in `ui/next_pick_tab.py`. Results are memoised on the normalised state.

## 5. Evidence and confidence

- **Evidence mix.** Each scored perspective spreads its weight evenly over its evidence statuses, giving shares of official, verified (AI-reviewed against quoted official text), derived, assumed and unknown.
- **Coverage.** The scored weight as a share of the configured weight.
- **Confidence levels.**
  - Never High: the system is not calibrated.
  - Low when team value is unknown, two or more perspectives are unknown, assumed inputs exceed 50%, the candidate's kit-data quality is low, or coverage is below 60%.
  - Medium otherwise.
- A high score with Low confidence is normal and is shown as such.

## 6. Mechanical reliability

See D-023:
- the Darius Q correction;
- `docs/TRADE_RELIABILITY.md` (91 ranked unsimulated clauses);
- `docs/ABILITY_REVIEW_SPOTCHECK.md` and the confirmations file;
- review levels in `docs/DRAFT_TRAIT_REVIEW.md`.

## 7. Scenario benchmark

`uv run python scripts/next_pick_benchmark.py` writes `docs/NEXT_PICK_BENCHMARK.md`. It covers 10 scenarios: engage, dive, poke, frontline and mobile enemies; allies with little CC; a balanced last pick; first pick; a small pool with unknown enemy positions; and a known mid laner.

**Summary of the current run:**
- 0 failed checks.
- 6 distinct top picks (Galio 4, Nautilus 2; Maokai 0 after D-024, previously 7).
- 0 ties at the top.
- Median top-5 overlap when one more enemy pick is revealed: 60%.
- Median coverage 71%.
- Median time 3.3 s.

**"Before" column.** This is the M4.1 approach: fill every open position with the full-draft search and read off the pick. It agrees with the new top pick in 4 of 10 scenarios (5 of 10 before D-024). It also has no pool concept: in `small_pool_unknowns` it picks Yone, who is outside the pool. Where they differ, the cause is the lane counter, blind-pick safety or flexibility, none of which the full-draft search sees.

## 8. Known limitations

- Enemy picks still to come are not predicted. There are no pick-rate data and none are invented.
- Galio tops 4 of 10 scenarios after D-024 (Maokai topped 7 before the disengage/self-escape separation). Reported, not tuned.
- Lane counters are scored only against a confirmed laner. Unknown positions get blind-pick safety, which is a spread over possible opponents, not a matchup.
- The completion search is a heuristic beam (4 candidates per position, width 10). It is correct for one open position (tested against exhaustive search), but approximate for more.
- About 10 s on a cold first call (trade simulations), then 1.4–6 s per recommendation.
- All CC, mobility and role data are AI-reviewed. Nothing is human-confirmed yet (D33).
- Kit simulations still miss 91 clauses (`docs/TRADE_RELIABILITY.md`), ratio growth per rank (D32), items and runes.
- No calibration against match outcomes (M5).

## 9. Recommended next milestone

1. Human spot-check of `docs/ABILITY_REVIEW_SPOTCHECK.md`, starting with the 4 language disagreements and the 64 conditional grades.
2. Per-rank damage ratios in the kit schema and importer (D32), then work down `docs/TRADE_RELIABILITY.md` from the top.
3. Pick-order awareness from the Wild Rift ranked sequence. Enemy "next pick" prediction only once a permitted statistics source exists (M5).

## 10. Pre-push validation

### Shortlist accuracy

Script: `scripts/validate_next_pick_shortlist.py`; full table in `docs/NEXT_PICK_SHORTLIST_VALIDATION.md`.

**Setup.**
- 18 states: the 10 benchmark scenarios plus 8 seeded random partial drafts.
- **Reference:** stage 2 for every eligible champion.
- The reference is exhaustive over *candidates* but not over completions. Each completion is still the configured beam search, which matches exhaustive completion for one open position (tested) and is approximate for more.

| Shortlist | Misses the reference best pick | Worst score loss | Median time (warm) |
|---|---|---|---|
| 6 | 2/18 | 0.81 | 0.35 s |
| **12 (default)** | **1/18** | **0.25** | 0.60 s |
| 24 | 0/18 | 0.00 | 1.11 s |
| all | n/a | 0 | 4.86 s |

The default shortlist of 12 missed once: random_2, where Pantheon (77.50) was picked over Maokai (77.75). Maokai ranked 18th at stage 1, and the completion search lifted him. The default is unchanged. The trade-off is documented here; a larger shortlist would cost about 2× time for a measured worst loss of 0.25 points.

**The search is approximate twice over, and is not described as exhaustive:**
- a shortlist of candidates;
- a beam completion.

### Maokai dominance (7/10 benchmark top picks)

Per-perspective breakdown against the best other champion at the same position:

| Scenario | Maokai (team / lane / strategic) | Best other at that position | Gap |
|---|---|---|---|
| engage_enemy, support | 93 / 68 / 95 | Nautilus 93 / 59 / 88 | +6.1 |
| dive_enemy, support | 87 / 71 / 95 | Galio 84 / 54 / 90 | +9.9 |
| poke_enemy, support | 95 / 84 / ? | Thresh 92 / 81 / ? | +3.1 |
| mobile_enemy, baron | 84 / 70 / 100 | Poppy 93 / 65 / 96 | +1.0 |
| low_cc_allies, jungle | 91 / ? / ?, blind 70 | Nautilus 88 / ? / ?, blind 63 | +4.3 |
| balanced_late, support | 91 / 75 / 95 | Rakan 91 / 57 / 92 | +8.9 |
| first_pick, baron | 86 / ? / ?, flexibility 100 | Yone 84, flexibility 100 | +3.4 |

**Where the edge comes from: the lane perspective.** Team value is close to other engage supports.

Against Thresh, Maokai scores 74.7 vs Nautilus 59.7. The factors:
- *Early trade:* 0.83, the second-highest mean early-trade damage among supports. This comes from the official Q (60 + 2.5% max HP), W and E numbers.
- *Escape tools:* 0.88 vs Nautilus 0.18. The reviews grade Maokai Q (knockback) and R as *disengage*.

**Overlap check** (counterfactual runs; the engine was not changed):

| Variant (analysis only) | Maokai top picks |
|---|---|
| Current rules | 7/10 |
| A: kill threat counts each ability once instead of summing CC, engage and gap-closer credit for the same ability | 7/10 |
| B: A, and an ability already credited as threat is not also credited as escape | 5/10 |
| C: flexibility scored 0 for everyone | 6/10 (first pick goes to Poppy) |

**Conclusion.**
- **Within-threat overlap.** Summing CC, engage and gap-closer credit for the same ability is real double counting. It affects every engage support about equally (Nautilus 5.0 → 3.25 like Maokai), so it does not explain Maokai.
- **Threat-and-escape reuse.** The same Q and R count as kill threat and as escape in the lane engine. This accounts for 2 of the 7 wins.
- **Flexibility.** Accounts for 1 win.
- **The rest** follows from the official kit numbers and reliable CC.

This is a legitimate consequence of the current assumptions, and the weights are unchanged. Whether a disengage tool should also count as the user's own escape is a modelling decision for the next milestone (KNOWN_ISSUES D34).

## 11. Capability accounting (D-024)

Two corrections resolve D34:

1. **Disengage vs self-escape.** These are now separate reviewed traits; see DECISIONS D-024 for the definitions and the review of 180 abilities.
2. **Kill threat.** Each ability counts once, at the best of its CC, engage or half-gap-closer credit.

Composition dimensions keep their CC, engage and gap-closer value. The tables in §10 describe the engine before this change.

| | Before | After |
|---|---|---|
| Maokai top picks | 7/10 | 0/10 (rank 2–9 where he led) |
| Distinct top picks | 4 | 6 |
| Top-1 mean score | 82.6 | 79.3 |
| Shortlist 12: misses, worst loss | 1/18, 0.25 | 1/18, 3.61 |
| Agrees with M4.1 exhaustive full-draft search | 5/10 | 4/10 |
| Deterministic (two runs, all candidates) | yes | yes |

**Counterfactual attribution:**
- threat fix alone: Maokai 7/10;
- escape fix alone: 1/10;
- both: 0/10.

The old Maokai lead rested on Q and R being counted as his own escape. Under the definitions they are not: both move only the enemy.

The k=12 miss loss of 3.61 (random_2: Galio found only from stage-1 rank 19) is reported. It is not tuned away, and k=24 would remove it at about 2× time.

