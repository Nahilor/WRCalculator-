# Decision Log

Newest first. Each entry records the context, the decision, and its consequences.

## D-030 (2026-12-21): player builds as the baseline; build calculator

Context: the optimizer's own picks are only as good as the model (item passives not simulated, D42-D44). Players'
builds are a better starting point; the simulator's job is to compare them, and changes to them, against your fight.

Decision:
- `scripts/import_wrf_builds.py` reads saved WildRiftFire guide pages (`data/raw/wildriftfire/<date>/guide_<id>.html`,
  never edited) into `data/builds/wildriftfire.json`: each build's final items, core, boots and situational swaps
  ("vs Healing: Lord Dominik's -> Mortal Reminder"), with author, patch, URL and date. Item names are matched to the
  catalog by name; unmatched names are listed, never guessed. Only Yone so far (author iTzSTU4RT, 7.3h).
- `GET /api/builds/{id}` returns them; `POST /api/evaluate` scores up to 6 given builds against the same fight as the
  optimizer (enemy team, focus, fight length with averaging) and suggests the best single swap for each item of the
  first build. `optimize` and `evaluate` share one request-to-fight step (`_Fight`) so both score the same way.
- UI: a "Builds to compare" panel. Guide builds are loaded and editable, and users can add their own. Items whose
  passive is not simulated are marked.

Labelled as what a guide author recommends, not win rates. Swaps are a heuristic comparison, not advice to trust
blindly. Against Zed and Jinx, most suggested swaps are Gargoyle Stoneplate, the same toughness bias as D42; its
active is not simulated.

## D-029 (2026-12-21): 23 missing finished items added; community wiki approved for English item names

Context: real Yone builds (WildRiftFire, 7.3h) use Lord Dominik's Regard and Mercurial Scimitar, which were not in
`data/items/items.json`. 29 finished items in the official Tencent snapshot were missing, so the optimizer could never
recommend them. No official English item source exists.

Decision (user-approved 2026-12-21): the community LoL wiki's Wild Rift item data (snapshot
`data/raw/lol_wiki/2026-12-21/WRItemData_data.lua`) supplies **English names only**. `scripts/import_missing_items.py`
adds 23 items: stats and cost from the official record; the name from the wiki entry with the same id, checked against
cost; four names (Lord Dominik's, Zhonya's, Mikael's, Bloodletter's Curse) from their official passive text, because the
wiki has no id for them or gives the wrong one. Passive/active effects are wiki text marked "not simulated". Exclusive
groups by passive: Lord Dominik's in armor_pen, Mantle of the Twelfth Hour in lifeline, Archangel's and Winter's
Approach in tear. Guinsoo's Rageblade takes the 7.3g attack-speed cut (30% -> 25%); that overlay entry is now applied.
Skipped as ambiguous: 2179, 2263 (Manamune or Muramana), 2118, 2119 and two 500-gold support upgrades.

Consequences: catalog 126 items (was 103); localization links 118. With the full catalog the optimizer picks Lord
Dominik's and Essence Reaver for Yone, as real builds do. The anti-heal test now checks the counter mechanism, because a
Lord Dominik's build out-scores Mortal Reminder against healers (KNOWN_ISSUES D43).

## D-028 (2026-12-21): Focus fire, fight-length averaging, finalist reranking, item links by passive text

Fixes KNOWN_ISSUES D39-D41.

- **Focus fire (D39).** Incoming damage is the sum of the N hardest-hitting enemies, not one average enemy; the damage type is
  weighted by their damage. N is a visible setting, "Enemies hitting you at once", default 1 (a duel with the hardest hitter).
  Default 1, not 2: with 2, every carry and mage went full tank (Ahri with Thornmail and Sunfire), because the model has no
  positioning or peel. This is an assumption the user can change, not a fact.
- **Fight-length edge (D40).** `OptimizerConfig.fight_length_spread` averages a timed fight's damage rate over T-1, T and T+1 s.
  It triples simulation cost, so the search runs without it and the API reranks the search's top 10 with it.
- **Finalist reranking.** New `evaluate_builds()` scores given builds on one fixed reference (the champion with no items), so a
  build's score does not depend on which other builds are in the list. The API uses it for the final ranking, the boots
  comparison and "why these items" (leave-one-out; removing the boots removes the enchantment). Builds keep their enchantment:
  dropping it hid most of a tank's effective HP (Stasis).
- **Item links (D41).** `scripts/build_localization.py` gains a third pass: 13 items linked by their official passive text
  (`MANUAL_ITEM_LINKS`, read by hand, not an authoritative translation), with stat differences noted. Linked items: 95 (was 82).
  The 8 boot enchantments have no official record. Oceanid's Trident: the unsourced 7% magic pen removed (official record
  [2170]; no patch overlay). Gluttonous/Immortal Treads: the official AD is a `{0}` placeholder, so the 12 AD is noted unsourced.
- **Tests changed on purpose:** `test_api` (the API's order comes from reranking, so it checks every build comes from the
  search); `test_team_comp` Hwei anti-shield (Oceanid's no longer wins without the unsourced pen, so it checks the counter
  bonus applies and raises the score). Profile baseline: two scores lower on Oceanid's builds, same items.

## D-027 (2026-12-21): Build scoring fixes, enemy team input, honest near-ties, item stats from the official snapshot

Problem: Armorcrusher Boots won almost every AD build, and Yone never took attack-speed boots.

Causes found, and what changed:
- **Item data.** Armorcrusher was entered with the pre-7.2a stats (25 AD, 12 armor pen); the official 7.3 snapshot says 20 / 10.
  Twelve items not touched by any 7.3g/7.3h patch overlay were set to the snapshot, each with a `[corrected] ... (D-027)` note:
  Armorcrusher, Boots of Mana, Ionian Boots, Mercury's Treads, Plated Steelcaps, Dead Man's Plate, Rod of Ages, Hullbreaker,
  Mejai's, Staff of Flowing Waters, Warmog's, Zeke's. Items a patch overlay changes (Berserker's, Gunmetal, Harmonic Echo)
  keep the newer patch-note values; the Infinity Edge cost conflict stays flagged. Localization links 82 items (was 72).
- **Scripted combos.** Mages, assassins, Yone and Hwei defaulted to one scripted combo that casts each step once, so attack speed
  and ability haste were worth nothing. Every role now defaults to the 6-second timed fight (`role_defaults`; tests updated).
- **Fastest-kill cliff.** A kill scored about 1,000,000 and anything short of it scored its damage. `kill_progress` is now smooth:
  share of HP removed below a kill, 1 + share of the fight left after a kill.
- **Enemy team.** The API and UI take up to 5 enemies. They set the weighted targets (`analyze_enemy_team`), the damage type you
  take, heal/shield threats, and the incoming damage (mean of `estimate_enemy_incoming_dps`). With an enemy team, the score is
  multiplied by the share of the fight the build survives (`alive_fraction`).
- **Score display.** Final scores are min-max rescaled within the result list, so "% of best" was meaningless (the worst boot showed 0%).
  The app now shows real differences from the best build (damage, effective HP, heal/shield) and marks a **close call** when every
  quantity the goal uses is within 3%. A boots comparison scores every boot on the best build's other items.

Profile baseline regenerated: same builds with lower scores where Armorcrusher appears, and a few near-tied alternatives swapped.

Result: Yone defaults to Gunmetal Greaves (Armorcrusher a close call at -2% damage); Jinx takes armor boots against an all-AD team.
No weights were tuned to reach these results.

## D-026 (2026-12-21): React Build Optimizer; role-aware defaults; heals and shields from the kit

**Context.** A 32-champion diagnostic of the Build Optimizer on its defaults found 5 distinct top builds across 32 champions, from 27 of 103 items:
- Every champion was scored on the total damage of one 8-step burst combo ("R, Q, E, W, AA, AA, Q, AA") against a dummy.
- Effective HP and heals/shields contributed nothing to the score.
- So supports got mage or lethality builds and tanks got damage builds. Leona got AD lethality because her abilities carry no known ratios and 73% of her combo damage was basic attacks.
- The Enchanter goal was a fixed formula (320 + 0.65 AP + 0.12 bonus HP), the same for every champion.

**Decision.**
1. **Product UI.** The app is now only the Build Optimizer:
   - a FastAPI backend (`src/wr_damage_lab/api`) and a React + TypeScript frontend (`frontend/`);
   - the Streamlit app, with the Draft/matchup optimizer, moved unchanged to `legacy/streamlit_app/`;
   - the draft engine and all its tests stay in `src/` and keep running.
2. **Role-aware defaults** (`optimizer/role_defaults.py`). Each role's default follows its job; no item choice is encoded, and nothing was tuned to the diagnostic:
   - marksman: DPS in a 6 s timed fight;
   - fighter: damage + effective HP (Balanced Bruiser) in a 6 s fight;
   - mage and assassin: fastest kill on one rotation ("Q, W, E, R, AA");
   - tank: Balanced Bruiser with survivability weight 0.65 (fighters get the goal's 0.35);
   - support: Enchanter utility.
   - The user can override goal, fight model and combo.
3. **Heals and shields imported from official 7.3 tooltips.** New `utility` list per ability: kind, target, per-rank base, ratios, `conditional`, verbatim `source_text`.
   - Overflow, upper bounds, empowered forms and "if" clauses are conditional and not scored.
   - Duplicate cast modes are merged (Milio W).
   - Unnamed stats follow the D-025 evidence rules, each noted `[inferred]` or `[unknown]`. Level-1 arithmetic gives own max health for Nautilus W (146 = 70 + 11% × 690), Sion W, Rell W and Gragas passive. AP is used where every named ratio in the kit is AP (Zilean W, Diana W). Bare "额外" is read as bonus health.
   - Scaling the parser does not know (missing health, Thresh souls) is noted, not guessed.
4. **Enchanter score from the kit.** The fixed formula is replaced by the kit's own unconditional heals and shields:
   - each amount uses the build's stats, times the casts that fit in the fight (cooldown after ability haste), times heal and shield power;
   - the old `haste × 6` stand-in for extra casts is dropped, since casts are now modelled;
   - support-item effects remain fixed estimates (KNOWN_ISSUES D35).
5. **WildRiftFire as a secondary source.** The user allowed it for values that are missing or only available in another language. Official Tencent numbers stay primary; any WildRiftFire value must carry `source: "wildriftfire"` and is never marked verified. No value needed it in this change.

**Consequences.** Same 32 champions, Practice Dummy, level 15:

| | Before | Fix 1 | Fix 1 + 2 |
|---|---|---|---|
| Distinct top builds | 5/32 | 24/32 | 23/32 |
| Items used in top-5 builds | 27 | 49 | 57 |
| Defensive items in tank builds (avg) | 0/6 | 1.2/6 | 6.0/6 |
| Distinct enchanter builds | 2/4 | 2/4 | 4/4 |

- Fix 2 changes no marksman, mage, assassin or fighter build.
- Tanks now share one or two defensive builds: crowd control and engage are not scored, and the default enemy is a 50/50 damage mix (D36).
- Item and rune scoring for explicit goals is unchanged, so the profile baseline (fixed Total Damage runs) does not move.
- Tests: `tests/api`, `tests/optimizer/test_role_defaults.py`, `tests/optimizer/test_kit_utility.py`.

## D-025 (2026-12-20): Port of the external importer patch: parser fixes kept, PC text and liberal summing rejected

**Context.** A two-commit patch (`fix-imported-champion-data.patch`, written by another session on the old `main`) re-parsed every kit. It applies cleanly only to `main` (95841a4), not to this branch, whose importer builds offline from raw snapshots and keeps situational damage as `conditional_components`.

The audit compared each of its kit changes with ours on a fixed stat profile:
- 80 abilities differ at rank 1;
- in 34 of them our parser has a real gap;
- in the others the patch either sums hits we deliberately keep conditional, or it is wrong:
  - Nunu R: it took the shield value (65) as the damage;
  - Ornn W: it took the minion damage floor;
  - Kindred E: it read the wrong numbers;
  - Fiora R, Jayce E, Kog'Maw W, Evelynn E: it dropped the %-max-health part.

**Decision.** Port the parser fixes into `importers/wr_tooltip.py` and `scripts/import_wr_champions.py`, rebuild the kits from the 7.3 raw snapshot, and do not apply the patch.

*Ported.* Every number comes from official Tencent 7.3 tooltips.
1. **Percent-of-health with per-stat growth (D15).** "1.2%（1.2+0.4%法术强度）最大生命值" was read as base 1.2 + 0.4% AP; it is now 25 + 1.2% max health. Fixed: Amumu W, K'Sante W, Rell E, Sett Q, Aurora passive and others. The tiny per-stat growth is not modelled (noted per kit).
2. **`armour_ratio`.** This placeholder printed in official tooltips is read as armour (Malphite W/E).
3. **Per-rank ratios (D32).** `DamageComponentSpec.ratio_by_rank` comes from the rank 1–4 tooltips and is used by the generic calculator (`ratio_at`). Scalar fields keep the rank-1 value. 35 components in 33 kits, plus the Darius Q override (blade 100/115/130/145% AD).
4. **Own max health.** New `max_hp_ratio`: a scaling block without 目标/其, or an explicit 自身, is the caster's health. Every case is checked by level-1 arithmetic: Vladimir E 49 = 30 + 3% × 630, Gnar E 86 = 50 + 6% × 600, Braum Q 79 = 60 + 3% × 630.
   - The 7.3h overlay "Tides of Blood – Max Health Damage Ratio 3% → 2%" now maps to `max_hp_ratio`. Its official text is unchanged.
5. **A per-tick hit with a stated total** uses the total, with the tick's ratios scaled by total/tick (Fiddlesticks R ×20, Corki W ×2.5, Corki E ×4). Full duration is assumed and noted; the tick is kept as a `per_tick` conditional.
6. **Shyvana Q's second hit** (20/40/60/80% AD) is a cited, unverified override, not a parser rule. Teaching the parser that phrasing would loosen the conservative same-type rule for every kit.

*Inferred.* Each inference is written to the kit's `unverified_notes` as `[inferred]` or `[unknown]`, and listed in the in-game checklist as priority 1.
- **Bare ratio** "（40+45%）": the official data never names the stat.
  - If the level-1 value exceeds the base, the excess pins the stat (Braum Q → own max health).
  - If it equals the base, AP is used only when every named damage ratio in the kit is AP (Ahri, Diana, Singed).
  - Otherwise it is not applied: Leona Q/W/E/R are `[unknown]`.
- **Bare "额外"** ("60+15%额外"): the caster's bonus health, but only if every such clause in the kit shows exactly base + total-AD part at level 1, when bonus health is 0.
  - Lee Sin R contradicts this (shown 150 vs base 125), so it is not applied there.
  - Ryze's are bonus mana: his official passive says his abilities deal extra damage based on bonus mana (基于额外法力值).

*Not ported.*
- **PC League names and descriptions** (Data Dragon, and a fan wiki for Norra). Wild Rift text stays; English names come from the official Wild Rift site localisation.
- **Summing extra hits that we keep as conditional** (Kalista W, Twisted Fate E passive effects per D14, Pyke R, Sylas Q, Graves Q, …). Promoting one remains a cited override (D16).
- **Hard-coded Kog'Maw R fix.** The parser already models the missing-health amplifier.
- **Camille benchmark 150 → 125.** Already fixed here in M2 (130 with the 1.6 s Q2 wait).
- **Online fetching in `main()`.** This branch builds offline from snapshots.

**Consequences.**
- Rank-1 damage changed for 34 abilities and max-rank damage for 61 (fixed stat profile).
- Kit audit: `no_scaling_ratio` 26 → 13, and no category grew. The report was regenerated.
- **Profile regression baseline** regenerated (`tests/fixtures/profile_baseline.json`); every change traces to the items above:
  - **Ahri:** Q and W now scale with AP (inferred). Her top builds change: Rabadon's Deathcap and Infinity Orb replace Malignance; scores 3831 → 5278.
  - **Darius:** per-rank Q ratios. Same builds; scores 5609 → 5917, 5518 → 5801, 5481 → 5794.
  - **Corki and Shyvana:** the damage mix moves from magical to mixed (stated totals; second hit).
  - **Ratio sums:** 23 more champions' damage-profile ratio sums change (Diana, Fiddlesticks, Singed AP; Malphite, Shen, Gnar and others tank/HP).
  - **Teams:** one team analysis changes, through Corki's damage mix.
- **Next-pick benchmark:** one top pick changes. mobile_enemy goes Riven → K'Sante (83.7; K'Sante W's 8% max-health hit raises his lane score). Agreement with the M4.1 exhaustive search: 4 → 5 of 10.
- **Trade-reliability and patch-overlay reports** regenerated. The Vladimir overlay assertion in `tests/patching/test_patch_overlays.py` now checks `max_hp_ratio` (deliberate).
- 31 tests in `tests/data_quality/test_import_port_d025.py`.

## D-024 (2026-12-19): Disengage is not self-escape; kill threat counts each ability once

**Context.** KNOWN_ISSUES D34. The lane engine credited an ability graded *disengage* as the caster's own escape, so a knock-back that only moves the enemy (Maokai Q, Janna R) counted as escape. Kill threat summed hard CC, engage and 0.5 × gap closer for the same ability, so Maokai W (root + engage + gap closer) counted 2.5 times.

**Decision.**
1. **New role trait `self_escape`** (`abilities.py` TRAITS). Definitions:
   - *disengage*: prevents, interrupts, reverses or creates distance from an enemy engagement;
   - *self_escape*: directly lets the caster avoid danger, break pursuit or leave a threatening position.
   Each is granted only on its own definition. Both are possible (Aurora E, Caitlyn E, Ziggs W, Taliyah R).
2. **Review.** All 149 abilities with a dash, blink, reposition or disengage, and all 31 with an untargetable, invulnerable or stealth effect, were read against the official texts.
   - 109 got `self_escape`: 49 reliable (free-direction movement, invisibility with speed, self-cast stasis) and 60 conditional (terrain, an ally or unit target, recast, enemy-collision charge, evolved form, lethal-damage trigger).
   - Each record's rationale gives the reason ("Self-escape (…, M4.3 review): …").
   - They stay AI-reviewed (batch `reviewer_kind: ai`; status assumed). None is human-confirmed (D33), and they appear in `docs/ABILITY_REVIEW_SPOTCHECK.md`.
   - Engage dashes toward the enemy (Maokai W, Darius R, Pantheon W, Rek'Sai R) are not self-escape.
   - Kayle R is not credited: the official text says "an ally" and does not say self-cast.
3. **Self-escape credit** (`self_escape_credit`) is the reviewed reliability weight (1 / 0.75 / 0.5), nothing else. It is never inferred from disengage, from a dash alone, or from a keyword-derived defensive effect. It is used by:
   - the lane *Escape tools* factor and the `lockdown_vs_no_escape` counter rule;
   - the composition `escape_vs_pick` dimension (`escape_tools` is now this weighted sum instead of a count of reposition-or-disengage abilities).
4. **Kill threat** (`kill_threat_credit`) is per ability: the best of its hard-CC weight, its engage weight, or 0.5 × its gap-closer weight. It is not their sum. Separate abilities still add up, and conditional activation stays in the weights (conditional 0.5).
   - Before: champion-level hard CC + engage + 0.5 × gap closers (gap closers counted unweighted).
   - `ChampionAbilitySummary.kill_threat` and the lane threat share this one function. The lane explanation names each ability's credit.
5. **Composition unchanged.** CC, engage, gap-closer, peel and disengage inputs keep their full value in their own dimensions. All 10 of those fields are identical for all 144 champions before and after. Only `escape_tools` changed.

**Consequences (benchmark, no weight changed).**
- **Maokai top picks** go from 7/10 to 0/10. He ranks 2nd–9th in the scenarios he led.
  - Lane threat 5.0 → 2.75; lane escape 2.25 → 0.
  - Attribution (counterfactual runs): threat fix alone 7/10; escape fix alone 1/10. **The escape separation is the driver.**
- **Distinct top picks:** 4 → 6 (Galio 4, Nautilus 2, K'Sante, Kalista, Riven, Yone).
- **Lane perspective:** 394 of 430 candidate scores changed, mean +2.7. Lane threat changed for 60/144 champions (mean −0.48); escape for 68 (mean −0.20).
- **Strategic perspective:** 76 of 286 changed, mean −2.3 (escape_vs_pick only).
- **Team perspective:** 36 of 682 changed, at most 0.6 points.
- **Top-1 mean score:** 82.6 → 79.3.
- **Agreement with the M4.1 exhaustive full-draft search:** 5/10 → 4/10. That search's own picks also moved: engage_enemy Maokai → Nautilus, balanced_late Maokai → Pyke.
- **Shortlist 12:** still 1/18 miss (random_2), but the worst loss grew from 0.25 to 3.61 points. Default kept and reported (`docs/NEXT_PICK_SHORTLIST_VALIDATION.md`).
- **Test fixture moved.** `test_tied_drafts_are_explained_as_ties` needs a draft with an exact tie. Lux mid no longer ties (escape_vs_pick input), so the fixture moved to Ahri mid. The assertion is unchanged.

## D-023 (2026-12-19): Reliability workstream: Darius Q, ranked kit gaps, explicit review levels

**Context.** The lane and next-pick engines rest on kit simulations and AI-made ability reviews. Two kinds of error can mislead them: damage clauses that are never simulated, and AI reviews read as if a human had checked them.

**Decision.**
1. **Darius Q** (`kit_overrides.json`, `verified: false`).
   - *Evidence.* The official English text says the blade and handle hits are alternatives ("Enemies struck by the blade take more damage than those struck by the handle"). The Tencent 7.3 tooltip gives the blade 50/90/130/170 + AD.
   - *Change.* The blade hit becomes the modelled cast and the handle-only hit is kept as a conditional clause. Assuming Darius aims the blade in a trade is a stated assumption.
   - *Effect.* Darius vs Garen early trade goes from 17% to 23% of Garen's health.
   - *Still missing.* Ratio growth per rank (D32) and the heal.
   - Only `data/kits/darius.json` changed in the offline rebuild. The kit audit reports no regressions; counts are unchanged, so the audit report was not regenerated.
2. **Ranked kit gaps.** `scripts/report_trade_reliability.py` produces `docs/TRADE_RELIABILITY.md`: the 91 remaining unclassified clauses ranked by size against the champion's simulated lane trade. Ultimates are compared against the all-in snapshot.
   - The clauses are not classified automatically. Whether a clause adds to the cast or replaces part of it needs evidence per ability, and inventing that would be fabrication.
3. **Review levels.**
   - Every review batch now declares `reviewer_kind` (all `ai`). The validator rejects a human batch that names an AI, and an AI batch that does not say so.
   - Human spot-checks go in `data/draft/ability_review_confirmations.json` (currently empty). An entry needs a named person, a date, a method, a result and, for corrections, notes; AI reviewers are rejected.
   - `ReviewMeta.review_status` reports AI-reviewed, human-confirmed, human-corrected or human-reviewed. All 720 records are AI-reviewed.
   - `docs/ABILITY_REVIEW_SPOTCHECK.md` lists the priorities: the 4 language disagreements, 64 conditional CC grades, 38 ultimates with hard CC and 33 engage tools.

**Why.** Fix only what the official text supports, rank the rest instead of guessing, and never let an AI review pass as a human one.

**Regression fixture.** `tests/fixtures/profile_baseline.json` was regenerated for this deliberate change. Only two Darius values differ:
- the profile `damage_profile.ad_ratio_sum` (1.8 → 2.45), from the blade's 100% AD;
- the Build Optimizer's Darius recommendations.

All three recommended builds keep the same item sets, combo (E, AA, W, Q, AA, R) and enchant (Stasis). Their scores rise 6.6-7.6%:

| Build | Before | After | Change |
|---|---|---|---|
| 1 | 5240.1 | 5609.2 | last two items swap order: Infinity Edge and Duskblade |
| 2 | 5177.3 | 5518.0 | none |
| 3 | 5100.3 | 5481.3 | none |

An earlier summary quoted build 3's score as the top build's and missed the order swap. No other champion changed. Regenerating the fixture reproduces the committed file exactly.

## D-022 (2026-12-19): Best next pick orchestrates existing evaluators; perspectives stay separate

**Context.** M4.3 asks for the most valuable *next* pick in an incomplete draft, as three separate perspectives (team, lane, strategic) plus awareness of the draft phase and the rest of the draft.

**Decision.** `draft/next_pick.py`:
- `DraftState`: enemy positions may be unknown, there is an optional pool, and the phase is derived from the number of revealed enemy picks.
- Two-stage evaluation over (champion, position) pairs.
- Every perspective calls an existing evaluator:
  - team value = composition now, averaged with the best completion from `beam_search`;
  - lane = `evaluate_matchup` against a *confirmed* laner only;
  - strategic = the active D-021 response dimensions;
  - early picks add flexibility (official positions) and blind-pick lane safety (25th percentile over all possible opponents).
- Combination is a weighted geometric mean of known perspectives, so a strong perspective cannot hide a disastrous one. Unknown perspectives are excluded and reported.
- Priorities and phases only change the documented weights in `data/draft/next_pick.json`.
- Confidence is never High. It is Low when team value is unknown, two or more perspectives are unknown, more than half the inputs are assumed, the kit-data quality is low, or coverage is below 60%.

**Why.** No pick-rate or matchup statistics exist, so the engine reasons only from facts the project already holds and says what it cannot see. Enemy picks still to come are not predicted.

**Consequences.**
- Runtime is 1.4–5.5 s per recommendation after the trade cache is warm. A cold first call takes about 10 s (lane simulations for blind safety).
- The lane engine's difficulty lookup is now cached (15 → 0.8 ms per matchup, identical results).
- The peel-vs-engage explanation now names the contributing champions; its score is unchanged.

## D-021 (2026-12-19): Diminishing returns, reliability-weighted CC and more enemy-response rules

**Context.** The composition score saturated (D25). Each count dimension was `min(1, value / target)`, so
every draft past the targets scored the same. In the D27 scenario (40 seeded random enemy drafts,
4 candidates per position) all 40 runs were tied at the top: median 12 tied drafts at 281b405 and 39
after D-019. The top-10 spread was 0.00. Only two rules responded to the enemy.

**Decision.**

1. **Curve.** Count dimensions (frontline, hard CC, engage, utility and the response dimensions) use
   `1 - exp(-ln 8 · x / target)`. This gives 87.5% of the credit at the target, 98.4% at twice the
   target and 64.6% at half of it.
   *Reasoning:* the first sources of a resource matter most, but a hard cap claims the fifth CC ability
   is worth nothing, which is not believable and is what causes the ties.
   *Weights and targets are unchanged.*
2. **Reliability over count.** Hard CC, engage and peel_vs_engage sum the reliability weights from
   D-019: reliable 1, skillshot 0.75, conditional 0.5. Two conditional CCs no longer equal two
   point-click ones.
3. **New scored response rules.** Each is active only when its enemy trigger is met, weight 1.0 like
   the existing response rules:
   * *peel vs dive:* enemy gap closers ≥ 4; own reviewed peel/disengage abilities, target 2.
   * *lockdown vs mobility:* enemy mobility abilities ≥ 6; own reliable hard CC, target 2.
   * *escape vs pick:* enemy skillshot hard CC ≥ 3; own reposition/disengage abilities, target 3.
   Triggers were set from the measured spread over 200 random enemy teams. Each rule fires in
   22-36% of teams; the existing rules fire in 62-71%.
4. **Advisory rules.** Anti-heal (≥ 2 enemy heavy healers), anti-shield (≥ 2 heavy shielders) and the
   enemy damage profile (magic share outside 30-70%) are item-level responses that a champion pick
   cannot supply. They are shown with condition, observation and evidence but add **0 points**.
   Heal/shield classifications marked unknown in the Profile Service (123/144 and 119/144) are
   reported as unknown and never counted.
5. Every rule, triggered or not, is listed in `CompositionAnalysis.enemy_rules` and in the UI.

**Result (D27 scenario):**

| | 281b405 | e9301b3 | after |
|---|---|---|---|
| Runs tied at the top | 40/40 | 40/40 | 10/40 |
| Median tied drafts | 12 | 39 | 1 |
| Max tied drafts | 42 | 61 | 2 |
| Distinct top drafts | 8 | 12 | 19 |
| Median top-10 spread | 0.00 | 0.00 | 0.36 |

Best scores fall from 97-99 to 95-97 because passing a target no longer yields exactly 1.0. Maokai
(support) is still in 38/40 top drafts: on these rules a durability-3, utility-3 support with
reliable CC is genuinely favoured.

**Test change.** `test_partial_compositions_scale_targets` asserted frontline == 1.0 for a lone Leona.
Under the curve the expected value is `_gain(2, 0.6)` = 0.999. The assertion now checks that formula
plus a full-team case; the target scaling it guards is unchanged.

## D-020 (2026-12-19): Lane counter-pick is a separate heuristic engine, not a mode of the composition score

**Context.** M4.2 asks for "which champion has the best lane matchup against this enemy", kept separate
from the team-composition score. No Wild Rift matchup statistics exist in the project and none may be invented.

**Decision.** `draft/lane.py` evaluates one candidate against one enemy on documented dimensions, all from
data already in the repo:

* Trades: the existing damage simulator (Yone and Hwei through their own simulators), each champion
  hitting the other's real base stats. Two snapshots, level 3 with no ultimate for 3 s and level 9 with
  the ultimate for 6 s. There are no items or runes, and the snapshots are assumed. The edge is the
  candidate's share of enemy health removed minus the reverse.
* Range: melee or ranged category (assumed), with a melee candidate credited for reviewed gap closers.
* Sustain: official durability plus derived heal, shield and defensive effects.
* Kill threat and escape tools: reviewed CC, mobility and role traits, weighted by reliability.
* Counter rules, each firing only on recorded traits and each named in the explanation:
  peel/disengage vs engage, reliable CC vs no escape, CC avoidance vs CC, poke vs melee.
* Jungle only: gank threat. With a preference only: kit level curve and official difficulty.
* Wave management and late game: no data, so always shown as unknown and never scored.

Each edge passes through `0.5 + 0.5·tanh(edge/scale)`, which gives diminishing returns with no hard cap.
Scales were set from the measured spread over all 9,226 same-lane pairs, so a 90th-percentile edge maps
to about 0.8-0.9. The lane score is the weighted mean on 0-100, where 50 means no edge found. Weights differ
per lane (support stresses kill threat and escape, jungle adds gank threat). Kill threat and escape are
compared like for like (threat vs threat, escape vs escape), so the pair scores sum to 100 when range
types match. Confidence is at most Medium and drops to Low on low kit-data quality or low coverage.
Team-composition value is printed next to the lane score, never inside it.

**Why.** Kit facts and simulations are what the project can stand behind. Calling the result a win rate
would be fabrication.

**Consequences.** The UI's Draft tab now has two modes. The results inherit kit-simulation gaps (see
D30) and the AI-reviewed trait status from D-019. All numbers live in `data/draft/lane_heuristics.json`
and are marked assumed.

## D-019 (2026-12-19): Ability-level trait records; reviewed CC and mobility replace keyword counts

**Context.** M4 counted crowd control and engage with keyword rules over the Chinese tooltip of active abilities only (D24). The rules mis-read conditions and other abilities' names as effects (D28) and could not grade reliability.
**Decision.**
- **Records:** every ability (passive, Q, W, E, R; 720 in all) is an `AbilityRecord` with typed traits, a status per trait and the discrepancies between layers (`draft/abilities.py`).
- **Derived layer:** keyword rules now run on both official texts (Tencent zh tooltip, Riot en description) and cover CC, mobility and defensive effects (`scripts/build_draft_data.py`, schema 2). The M4 rule is kept per ability as `v1`.
- **Reviewed layer:** `data/draft/ability_reviews/*.json`. Presence traits are `verified` only with an official excerpt that the validator finds verbatim; role judgements (engage, peel, disengage, ...) and reliability grades are `assumed`. Within a review's scope, each dropped keyword match needs a written reason. The reviewer (an AI reading the official texts) is recorded in every batch; nothing is marked human-confirmed.
- **Scope reviewed:** hard CC and mobility for all 720 abilities; defensive and soft-CC traits stay derived.
- **Engine:** `ChampionDraftTraits` counts come from the records. `hard_cc` counts abilities with reviewed hard CC (passives included); `engage` counts abilities reviewed as engage tools. New fields expose weighted counts, peel, disengage, mobility, shields, heals, review coverage and the melee/ranged category.
- **Evidence:** a new `Evidence.VERIFIED` level. The UI labels it "Reviewed: ... AI review, not yet human-confirmed" and ranks it between official and derived.
- **Official sources that disagree** (Camille E, Kalista R, Nami Q, Riven Q): the patch-versioned Tencent text is kept and the English reading is recorded as a rejected discrepancy for human review.
**Consequence.**
- Scores change where counts changed: false positives removed (91 keyword matches rejected) and misses added (24 traits found only by review), for example Diana R's pull and Thresh E's knock-back.
- Assertion updated: `tests/draft/test_draft_engine.py` reviewed sample. Ahri W is no longer counted (its "charm" names E as a targeting priority) and Nautilus's passive root is counted (passives are now included). The M4 sample had encoded the keyword false positive.
- Report: `docs/DRAFT_TRAIT_REVIEW.md` (generated, reproducibility-tested).
- Tests: `tests/draft/test_ability_traits.py`.

## D-018 (2026-12-19): Draft Optimizer UI is a thin, fragment-isolated layer over the M4 engine

**Context.** M4.1 adds the draft engine to the existing single-page Streamlit app (tabs in `ui/app.py`, pure helpers in `ui/helpers.py`, AppTest UI tests). A full app run takes about 35 s, because it recomputes the simulator and build-optimizer tabs.
**Decision.**
- **Tab placement:** a new "Draft Optimizer" tab, rendered by `ui/draft_tab.py` (`render_draft_tab`), sits next to the existing tabs. It adds no framework and no new state system: keys are prefixed `draft_`.
- **Partial reruns:** the tab is an `st.fragment`, so draft widget changes rerun only the tab (about 2–3 s in the browser) and never the simulator or optimizer.
- **Helpers:** pure, testable helpers live in `ui/draft_helpers.py`:
  - validation, catching duplicates, pick/ban conflicts and unknown positions, champions or bans;
  - an engine call memoised by request (`run_ui_draft`, LRU 32);
  - competition ranks with `=` for ties;
  - per-dimension points (weight × score ÷ active weight × 100, which sum to the score);
  - side-by-side comparison and difference explanations.
- **Engine as sole source:** the engine remains the only scoring and search implementation. Every explanation shown comes from the evaluator's dimension values, explanations, weights and evidence. Weights are unchanged.
- **Ties:** ties are shown as ties. Where raw values differ but points are equal (a dimension at its target), the explanation says so instead of implying a ranking.
- **Confidence (presentation rule):** a dimension's confidence is its weakest evidence: official → high (labelled "design ratings, not measured"), derived → medium, assumed → low, unknown → none.
- **Engine additions:** both are read-only.
  - `draft_data_provenance()` (source, source patch, statuses, effective combat patch);
  - `ChampionDraftTraits.hard_cc_types`, so the UI can show CC types in English beside the matched Chinese evidence.
- **Search default:** exhaustive search stays the default. Beam and off-position candidates are opt-in.
**Consequence.**
- 21 UI tests (`tests/ui/test_draft_ui.py`).
- Screenshots in `docs/screenshots/m4_1/`.
- Real-world validation findings in D27 and D28.

## D-017 (2026-12-19): Draft engine v0 is a transparent heuristic over evidenced traits

**Context.** M4 needs composition analysis and draft search, but no Wild Rift match statistics are available, kit CC flags are unreliable (Amumu shows no CC), and the score must never be presented as a win probability.
**Decision.**
- **Traits** (`data/draft/champion_traits.json`, built reproducibly by `scripts/build_draft_data.py` from the raw Tencent snapshot):
  - official positions (the `lane` field, in listed order) and official 1–3 damage, durability, utility and difficulty ratings;
  - per-ability hard CC, slows and mobility from keyword matches in the official tooltips, with the matched word kept as evidence and immunity clauses ignored (derived).
- **Kit-derived traits:** damage split and combat style come from the Champion Profile Service over effective 7.3h kits.
- **Score:** a weighted mean of documented dimensions (`data/draft/heuristics.json`, all weights `assumed`):
  - position fit, damage mix, frontline, hard CC, engage, damage threat and utility;
  - two enemy-response rules that apply only when triggered: peel against enemy engage, and sustained damage against enemy frontline;
  - scaling, shown as unknown and unscored.
- **Evidence and targets:** each dimension carries its evidence statuses. Targets scale with team size, so partial drafts are comparable.
- **Search:** candidates per open position are champions officially listed there, minus bans and picks, ranked by marginal score; the top *k* form the reduced set. Exhaustive search is exact over the reduced sets and is the default; beam search is available. `benchmark` and `scripts/benchmark_draft_search.py` compare the two.
- **Label:** output is always "Heuristic composition score (0–100) … NOT a win probability", with warnings and the size of any tie at the top score.
**Consequence.**
- `--draft` in the CLI.
- No UI yet.
- Known limits: D24 (coarse traits), D25 (saturation and ties, uncalibrated), D26 (beam gap).

## D-016 (2026-12-19): Versioned patch overlays; Tencent data is a 7.3f baseline

**Context.** D21: the Tencent snapshot is global 7.3f balance, but the records imported from it were labelled 7.3h. Relabelling alone would make the application run 7.3f data while claiming 7.3h.
**Decision.**
- **Baseline vs effective data:** committed records are *baseline* data, labelled with the patch they really reflect. `data/patches/manifest.json` records each baseline:
  - its source release, generation and collection dates, effective patch with evidence, and the raw snapshot's manifest checksum;
  - which records use it: Tencent-derived champions and kits at 7.3f; hand-entered items, runes, Hwei and Yone at 7.3h; mechanic constants at 7.3f, or 7.3h for item and rune constants.
- **Overlay files:** each overlay (`7.3g.json`, `7.3h.json`) lists every reviewed Summoner's Rift change of one patch, with entity, field path, previous value, new value, a verbatim quote from the notes, the official URL and a status:
  - `official_explicit` or `official_converted`, the latter with an explanation;
  - or `not_represented` / `unresolved`, which are documented but not applied.
- **Engine and loader:** `wr_damage_lab.patching` applies overlays on load in patch order, checking each field's previous value; going back in time it reverts them. `load_game_database(target_patch=...)` and the kit loaders reconstruct historical patches. Records whose baseline is already at or after a patch are *verified* against it, not changed.
- **Mechanic constants:** values hard-coded in code that 7.3g/7.3h changed now live in `data/mechanics/parameters.json`, read through `mechanic_param`.
- **Corrections along the way:**
  - Vayne W used the unsourced 4/6/8/10%; the baseline is now Tencent's 6/7/8/9%, which 7.3g changes to 5.5/7/8.5/10%.
  - Absolute Focus used 1.8–18 AD / 3–30 AP; it is now 2–18 / 3.3–30 (7.3g).
  - Ardent Censer's text now says 25% attack speed (7.3g).
- **Importer:** it labels records with the baseline's effective patch.
- **Raw snapshots:** not modified.
**Consequence.**
- Effective data is 7.3h for all 449 records. 28 field changes across 19 records (12 champions: champion records, kits and Vayne/Garen mechanic constants); 24 documented changes are not representable or are unresolved. All of this is listed in `docs/PATCH_COVERAGE.md`.
- `tests/fixtures/profile_baseline.json` was regenerated: 12 values changed (armor, ratio sums, Nocturne's damage split), each traceable to an overlay entry. No archetype, combat style, classification or optimizer recommendation changed.
- New patch: add `data/patches/<patch>.json`, list it in the manifest, update `target_patch` and `metadata.patch_version`, run `scripts/build_patch_report.py`. No code change is needed unless a patch touches a hard-coded constant (D23).

## D-015 (2026-12-19): Item corrections from official patch notes; Tencent snapshot is 7.3f

**Context.** The localization matching exposed conflicts between hand-entered item data and the Tencent snapshot (KNOWN_ISSUES D18), and between the official English site and Tencent on Corki's passive (D19).
**Evidence.** The official global patch notes 7.1–7.3h (wildrift.leagueoflegends.com/en-us/news/game-updates/wild-rift-patch-notes-7-x/) and 6.0c/6.2c (Corki).
- The Tencent equip/hero data contains every checked 7.3b/7.3d/7.3f change and no 7.3g/7.3h change, so it is global 7.3f balance (D21).
- Where Tencent is older than 7.3h, the patch notes decide. Where both official sources agree and contradict the project, the project is corrected.
**Decision.**
- **Blade of the Ruined King:** cost 3000 → 3100 (notes 7.3 + Tencent). Its description now says 6% ranged, matching the simulator and Tencent.
- **Essence Reaver:** AD 50 → 55 (notes 7.3d + Tencent).
- **Infinity Edge:** cost not changed (the sources conflict); a conflict note was added.
- **Berserker's Greaves:** unchanged (30% is the 7.3g value).
- Each change is recorded in the item's `unverified_notes`.
- **Corki:** the simulator is unchanged; the official English descriptions of Corki's passive and W are flagged outdated and hidden. They are not rewritten.
- **Localization matching:** a second one-to-one pass on stat signature + price links 8 more items. Unlinked items get same-stat review candidates in the report, never mappings.
**Consequence.**
- `tests/fixtures/profile_baseline.json` was regenerated. Only optimizer scores changed (by +0.4% to +0.8%, from Essence Reaver's +5 AD); every recommended build, profile and matchup output is identical.
- `test_build_aggregation` expects a gold total of 13800 (BotRK 3100; was 13700).
- Champion data still carries 7.3f values for 17 champions; that is a separate decision (D21).

## D-014 (2026-12-19): English localization is a separate, generated, display-only layer

**Context.** Ability names and descriptions reached the UI and the simulator event log in Chinese, and Norra's title was Chinese. Items and runes had English names with no source or link to the official ids. English champion names came from PC Data Dragon.
**Decision.**
- **Sources:** an official English snapshot of the Riot Wild Rift site is stored like the Tencent one (immutable, dated, sha256 manifest). `build_localization.py` builds `data/localization/en_us.json` offline from both snapshots. Each entry is keyed by a stable internal id and carries the Chinese original, the English text, its source and version, a status (official / matched_unverified / unverified / missing), evidence and notes.
- **Items and runes:** there is no official English source, so they are linked to Tencent ids only by documented one-to-one rules (stat signature; icon file name). Their English wording stays marked unverified. Unlinked official records are `missing` and display their Chinese name. The schema rejects English text on a missing entry and duplicate id mappings.
- **Separation from mechanics:** kits, items and runes are not modified. Kits keep the Chinese tooltip as their mechanics source, and calculations use ids only. Display points (UI, CLI, simulator event descriptions, `ChampionProfile.display_name`) call the localization helpers, which fall back to the Chinese original and never invent text.
- **Casing:** official names are upper case on the site. Project casing is used only when the letters are identical, and a note records it.
**Consequence.** All 144 champions and 720 abilities have official English text. Item/rune English text remains a known gap (KNOWN_ISSUES D17), and the comparison exposed hand-entered item data that disagrees with official records (D18).

## D-013 (2026-12-19): Champion classifications are data with provenance, served by one profile service

**Context.** Champion identity was spread across hard-coded sets with no rationale: `team_comp` (heavy heal/shield), `combat_style` (140 overrides), `damage_profile` (AP auto-attackers, non-AP tanks, Warwick and Mordekaiser special cases) and `champion_context` (crit conversion). The planned draft engine needs the same facts as the build optimizer.
**Decision.**
- The sets move unchanged into `data/profiles/champion_classifications.json`. Each assignment has a status, a rationale, `last_reviewed_patch` and, where one exists, a source and quoted evidence.
- Every assignment is `assumed`. The old code had no record of checks, so nothing was promoted to fact. The "Hand-verified" comment on Yone/Hwei is kept as a claim in the rationale, not as a status.
- Tooltip evidence was attached automatically from the raw snapshot and is verified by tests. It shows a kit *can* heal or shield, not that it does so "heavily".
- Rules stay in code (`classify_combat_style`, `classify_kit_damage_profile`); only the champion-specific exceptions became data. `ChampionProfileService` composes manual (assumed/verified), derived and unknown values into one `ChampionProfile`. Unknown flags behave as false, which is the old behaviour.
- Mechanics stay out of profiles (plugins and kit data). The service only reports whether a plugin exists.
- Archetype-level assumptions (enemy gear, preset comps, enemy loadouts) and the dedicated-kit numbers for Yone/Hwei stay in code. They are not per-champion classifications (KNOWN_ISSUES C9).
**Consequence.** All outputs equal the pre-migration baseline (floats compared at 6 decimals) (`tests/profiles/test_profile_regression.py`). Correcting a classification is now a reviewed data edit with a rationale. A new champion gets a full profile without code changes.

## D-012 (2026-12-19): M2 closes at 9 error-level findings; plugins see the per-type damage of each hit

**Context.** M2 targeted 0 error-level findings. After the cited fixes, 11 remained, and only Corki's and Amumu's passives can be built from their tooltips alone.
**Decision.**
- `MechanicContext.hit_physical/hit_magical/hit_true` carry the mitigated damage of the current hit into `after_attack` / `after_ability`. For attacks this is after item procs; for abilities, before them.
- The Corki and Amumu plugins use only tooltip constants and declare `kit_damage_types`. Their interpretations are written in the docstrings and in KNOWN_ISSUES D9.
- The audit treats a no-component slot as modelled only if *every* type its description names is dealt by a declared plugin type. Amumu passive mentions magic damage only as its trigger, so under the M1 rule (a plugin is present on the passive) it stays a warning, not "resolved". This moves one finding from error to warning: warnings go 43 → 44, total findings do not change.
- The other 9 errors stay as errors. Each has documented evidence (KNOWN_ISSUES, "Unresolved error-level findings") that the official source lacks the needed number. There is no suppression list: an artificial zero would hide real gaps.
**Consequence.** M2 is complete with errors 37 → 9. Reaching 0 needs data from outside the API (rendered tooltips, patch notes, in-game measurements) or a matchup simulator.

## D-011 (2026-12-19): Error-level kit fixes are recorded as conditional, cited and unverified

**Context.** M2 step 4 targets error-level findings. Most remaining errors were alternate-form or situational clauses that the parser could not number (Rek'Sai E full Fury, Shyvana E Inferno burn, Vel'Koz R vs Researched, Sett W off-centre, Pyke R above threshold, Gwen Q centre, Skarner passive).
**Decision.**
- Add them through `kit_overrides.json` `append.conditional_components`, each with the tooltip sentence as `source_text`.
- Numbers are either quoted from that champion's own API record or derived from it by stated arithmetic (e.g. 150% × base).
- All are `verified: false`. None are summed. They document the damage type and amount and close the audit gap without changing simulated damage.
- Camille Q's true damage is real, but it lives in the plugin. Plugins now declare `kit_damage_types` for slots where their code deals a type. A test requires every declared type to actually be dealt.
- Singed R ("造成的魔法伤害附带重伤") describes a property of other damage. The parser and detector now skip "造成的<type>伤害".
**Consequence.** Errors 20 → 11. These clauses do not yet affect simulated damage. Using them needs a scenario switch (e.g. "target Researched", "full Fury"), which is future work. The remaining 11 have no flat numbers (percent-of-damage riders, stack- or level-scaled passives) and need plugins.

## D-010 (2026-12-19): Plugins declare slots whose scaling they model (`kit_scaling_slots`)

**Context.** Removing Sett W's misread "0.275% bonus AD" ratio left the kit W component with no ratio, so `no_scaling_ratio` grew by one, even though the plugin models W's Grit scaling in code.
**Decision.** `ChampionMechanic.kit_scaling_slots` lets a plugin claim a slot's scaling explicitly. The audit skips `no_scaling_ratio` only for claimed slots. Sett claims `w`; nothing else does.
**Consequence.** A narrow, reviewable exemption instead of a fake ratio that hid the warning.

## D-009 (2026-12-19): `data/kit_overrides.json` for field-level manual corrections

**Context.** Re-importing overwrites hand edits (Mordekaiser passive by the owner in `e8f5409`; Kog'Maw R in `97f2d4c`). Marking a whole kit `verified` is too coarse for a one-field fix.
**Decision.** Field-level overrides are applied after parsing and survive re-imports. Each needs `reason` and `source`. A cited `hero/<id>.js` must be the champion's own API record (the loader rejects mismatches). `verified: true` only after a human check. Kog'Maw R needed no override: the parser now reads its "0% ~ 50% based on missing HP" amplifier from the tooltip.
**Consequence.** The Mordekaiser passive (owner's interpretation, labelled unverified) and the Sett W fix (D-007) are preserved and visible in each kit's notes.

## D-008 (2026-12-19): Raw API snapshots are committed; kits must be reproducible from them

**Context.** The importer needed live network access, so its output could not be checked or tested offline (E1).
**Decision.** `import_wr_champions.py fetch` stores the Tencent and Data Dragon responses byte-for-byte under `data/raw/tencent_lrlib/<version>/` (about 3 MB, with a sha256/URL/time manifest). `build` is fully offline. A test rebuilds into a temp dir and requires the committed kits and champion files to match exactly. `data/history/` (the importer's safety copies) is git-ignored, since git already keeps history.
**Consequence.** Every kit number traces to a committed official response. Hand edits outside `kit_overrides.json` fail the reproducibility test.

## D-007 (2026-12-19): Behaviour changes from the M2 re-import and the D10 fixes (assertions updated)

Intentional changes. Each assertion was updated with the reason, not removed:
- **Morgana E** is a shield ("可吸收70魔法伤害"). The old importer dealt 70–310 + 50% AP magic damage per cast. Morgana's 7 s fight dropped from >650 to ~537 (naked) and from >1200 to ~1030 (AP items). The test now asserts that E has no damage component, a 450 floor, and AP scaling ≥1.5×. The same removal applies to **Kassadin** passive (a shield).
- **Camille Q2** applies only to an attack ≥1.6 s after the Q1 attack (WR tooltip). "Q, AA" no longer deals true damage. The plugin test and the `camille_q2_precision_protocol` benchmark use "Q, wait:1.6, AA". The benchmark floor moved from 150 to 130: the old floor came from the mislabelled true-damage kit, and the benchmark is formula-derived anyway (D12).
- **Sett W**: the plugin no longer re-adds the base the kit already deals (it added 80/110/140/170 on top of the kit's 80/105/130/155). The Grit ratio is 25% + 0.275% per bonus AD, per the WR tooltip (it was 0.2%).
- **Xayah E**: the plugin no longer re-counts the first feather the kit E component deals.
- **Passive parts of active abilities** (Twisted Fate E's every-4th-attack damage, Varus/Rammus W on-hit, Ekko W, Zoe W, Kalista W) are no longer dealt as damage when the ability is cast. They are kept as `passive_effect` conditional components. TF and Rammus have no plugin for them yet (KNOWN_ISSUES D14).
- The Ahri tests now assert the fix (magical + true Q). The detector is still exercised on the reconstructed pre-M2 Ahri kit.

## D-006 (2026-12-19): Clause-level tooltip parsing; unclear clauses are recorded, not summed

**Context.** One component per ability (D1). The type was chosen by keyword presence (D2). The M1 "first-mentioned type" fix mislabelled clauses whose numbers came from a later clause (e.g. Pantheon R).
**Decision.** `wr_damage_lab.importers.wr_tooltip` finds every damage clause and keeps each clause's own type, numbers and verbatim `source_text`.
- The primary clause (the one the old importer picked) is always summed.
- An extra clause is summed only if it has a different damage type from the primary, is in the same sentence and section, and has no qualifier.
- Every other clause goes to `conditional_components` with a `condition` tag (non_champion, recast, passive_effect, conditional, upper_bound, per_tick, alternate_form, unclassified). The calculator never sums those.
- Components without real numbers are never emitted, because a placeholder would hide the gap from the audit.
- The audit counts conditional components as modelling their damage type.

`GenericChampionKitDefinition` stays backward compatible: both new fields are optional.
**Consequence.** Under-counting a situational clause is preferred to inventing damage. Promoting an `unclassified` clause to "always dealt" is a manual, cited correction via `kit_overrides.json`.

## D-005 (2026-12-19): Mana costs come from the API

**Context.** All imported abilities had mana 0, and the simulator substituted 65/100 (D4).
**Decision.** The lrlib API exposes `costtype='MP'` plus per-rank `variType='MP'` values. The importer uses them; non-mana costs (energy, none) stay 0.
**Consequence.** 464 abilities now have real per-rank mana costs. `mana_cost_missing` went from 119 to 0. The 65/100 placeholders remain in code for kits without data.

## D-004 (2026-12-19): Report kit defects; don't guess corrections

**Context.** The audit shows that imported kits contain wrong damage types and missing components. The obvious "fix" is to edit the numbers from memory of League of Legends.  
**Decision.** M1 only *detects and reports* defects. Corrections must come from Wild Rift sources (official API re-import with the fixed parser, or cited manual edits marked `verification_status: verified`).  
**Consequence.** Numbers for 33 LOW-confidence champions are unchanged but now clearly labelled. No fabricated values were introduced.

## D-003 (2026-12-19): The ratchet compares against a committed report

**Context.** Data quality needs a regression guard that doesn't block improvements.  
**Decision.** Commit `data/verification/kit_quality_report.json`. The test fails if any issue count *increases*, and allows decreases.  
**Consequence.** A data fix requires regenerating the report, which makes the improvement visible in review.

## D-002 (2026-12-19): Add kit data quality as a sixth confidence component

**Context.** Before M1, a champion with an obviously broken kit and a mechanic plugin could report HIGH confidence for "Passive & ability mechanics".  
**Decision.** Add an "Ability kit data quality" component. Overall confidence is the minimum across components.  
**Consequence.** Two existing assertions were updated to match intended behaviour, not removed: the row count changed from 5 to 6, and the unplugged-champion confidence is now LOW when its kit has errors. A third stale assertion of the same kind (`tests/ui/test_ui_helpers.py::test_phase6_ui_controls_charts_and_realistic_mode`, 5 → 6 rows) was missed because the UI stack was unavailable at the time; it was fixed at the start of M2, once the full suite could run.

## D-001 (2026-12-19): The core test suite must not require the UI stack

**Context.** Four test modules imported Plotly/Streamlit at module level. Without those packages, 10 core tests silently failed to collect.  
**Decision.** UI imports move inside the tests that need them, using `pytest.importorskip`.  
**Consequence.** Identical behaviour when the UI stack is installed. Without it, the core tests run and the UI tests skip.

## Inherited decisions (from the existing codebase, verified)

- Wild Rift-specific constants: 200% base crit (7.3), 3.0 AS cap, flat armor pen without level scaling.
- Linear level 1–15 stat growth.
- Data-driven generic kits plus opt-in mechanic plugins, instead of per-champion classes for everyone.
- Streamlit as the frontend. Kept: there's no demonstrated reason to change it.
