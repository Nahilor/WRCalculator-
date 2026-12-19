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
