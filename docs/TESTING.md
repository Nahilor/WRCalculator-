# Testing

## Running

```bash
uv sync                    # installs dev deps incl. pytest, streamlit, plotly
uv run pytest              # full suite (verbose by default via pyproject addopts)
uv run pytest -q -o addopts=""   # quiet
uv run python scripts/audit_kit_data.py --check   # data-quality ratchet only
```

Without Streamlit/Plotly installed, the core suite still runs. UI-dependent tests **skip**; they don't error.

## Suite layout (245 tests after the patch overlays)

| Area | Location | Notes |
|---|---|---|
| Engine math | `tests/engine/` | mitigation, penetration, crit, damage pipeline |
| Models / stat aggregation | `tests/models/` | |
| Data loading | `tests/data_loader/` | |
| Data quality | `tests/data_quality/` | **New in M1.** Detector unit tests, roster ratchet, importer offline tests, confidence integration. **M2:** `test_wr_tooltip_parser.py`: clause parser on real API tooltips, provenance (every component's `source_text` is in the raw API record), byte-level reproducibility of committed kits from `data/raw/`, override validation |
| Profiles | `tests/profiles/` | **M3.** `test_profile_regression.py`: the pre-migration baseline (`tests/fixtures/profile_baseline.json`, from `scripts/snapshot_profile_baseline.py`) must be reproduced exactly. `test_profile_service.py`: data validity, quoted tooltip evidence, status model, new-champion handling, and proof that both consumers read through the service |
| Draft Optimizer UI (M4.1) | `tests/ui/test_draft_ui.py` | The UI result is the engine result (same picks, scores, ties); memoised identical requests; exhaustive by default; validation of duplicates, pick/ban conflicts, unknown positions, champions and bans, with off-position and incomplete-enemy warnings; empty, partial and full drafts; a clear error when no candidates remain; dimension points sum to the score and reasons are the evaluator's; tie ranks; tied explanations and disclosure of capped values; difference explanations match the points; comparison table; directional real-world scenarios (damage mix, frontline, peel); effective patch 7.3h and trait source 7.3f shown; AppTest flow (empty state, validation error, results, stale-input warning, clear); full app keeps the Build Optimizer working and adds the tab |
| Draft scoring (M4.2, D-021) | `tests/draft/test_draft_engine.py` (end of file), `tests/ui/test_draft_ui.py` | Gain curve: increasing, diminishing, never capped; CC weighted by reliability; previously saturated drafts separated; every enemy rule records condition, observation, evidence and contribution; scored rules match their dimension's activity; advisory rules add no points; unknown heal/shield flags are not counted; no enemy means no response rule; existing weights unchanged; UI shows every engine dimension and the rule table. Scenario report: `scripts/draft_scenarios.py` |
| Build Optimizer API (D-026) | `tests/api/test_api.py` | Champion/item/option lists; unknown input rejected; `/api/optimize` returns exactly the builds a direct optimizer call finds |
| Role defaults (D-026) | `tests/optimizer/test_role_defaults.py` | Goal and fight model per role; Yone/Hwei keep their combos; the API applies defaults only when the user does not override |
| Kit heals/shields (D-026) | `tests/optimizer/test_kit_utility.py` | Official phrasings parsed (heal, shield, overflow conditional, merged cast modes); unknown scaling noted; every utility quotes its tooltip verbatim; inferred ratios noted; kit utility scales with AP, fight length and haste; tank and enchanter default builds fit the role |
| Importer port (D-025) | `tests/data_quality/test_import_port_d025.py` | Percent-of-health growth blocks keep flat + percent; `armour_ratio` is armour; bare ratios resolved only with level-1 or kit evidence (Leona left unknown); bare "额外" bonus health only when level-1 values agree (Lee Sin not), Ryze mana; own max health only in blocks or with 自身, verified by arithmetic; Vladimir 7.3h overlay; per-rank ratios read by the calculator; per-tick totals; Shyvana Q override cited; shield-as-damage, passive effects and PC names not ported; no private parser keys leak into kits |
| Capability accounting (D-024) | `tests/draft/test_capability_accounting.py` | Ally-protecting knock-backs, teamwide disengage and engage-interrupting CC give no self-escape; self-targeted dashes/blinks do; abilities with both keep both; engage dashes are not escape; every reposition ability reviewed for self-escape, with provenance; one ability with CC+engage+gap closer counts once, independent abilities add up, reliability and conditional weights applied; composition CC/engage/gap-closer inputs unchanged; lane explanation names per-ability credit |
| Reliability (M4.3, D-023) | `tests/draft/test_reliability.py` | Darius Q blade modelled and handle kept as a conditional alternative, both quoted from the official tooltip; override cited and unverified; simulated trade includes the blade; every review AI-marked, none human-confirmed; confirmations need a person and a valid result; reviewer kind must match the reviewer; spot-check and trade-reliability reports reproducible; disagreements first in the worksheet |
| Best next pick (M4.3) | `tests/draft/test_next_pick.py` | Invalid states rejected (positions, duplicates, bans, shared enemy position, full team); phase from revealed picks; unknown enemy positions listed, never scored as laners; never recommends picked, banned or out-of-pool champions; my-position filter and flexible champions; geometric combination punishes a disastrous perspective and leaves unknown out; lane uses the lane engine; team value = composition + completion; strategic = active response dimensions, advisory ignored; early flexibility and blind safety; priorities change documented weights only; requirements read heuristics targets; responds to new enemy information; deterministic; explanation sections; confidence never High, unknowns lower it; label never a probability; bounded cost; gap detection; lookahead reorders the immediate ranking; beam completion equals exhaustive |
| Lane engine (M4.2) | `tests/draft/test_lane_engine.py`, lane tests in `tests/ui/test_draft_ui.py` | Label is never a win rate; candidates play the lane, respect pool, bans and enemy; invalid requests rejected; per-lane weights match the data file; trade dimensions follow the simulation and are antisymmetric; same-range pairs sum to 100; range and gap closers; peel vs engage both directions; CC avoidance; unknown data inactive and not negative; counter inactive when no rule fires; confidence never High, Low on low kit quality; preferences change only documented weights; ties reported and alphabetical; UI validation, points sum to the score, mode separation and pool/comparison flow |
| Ability traits (M4.2) | `tests/draft/test_ability_traits.py` | Review files consistent and every excerpt found verbatim in the official text; validator rejects fabricated excerpts, unknown traits, bad qualifiers, unaccounted keyword matches; every ability reviewed for CC and mobility; reviewed traits override derived ones and the disagreement is kept; review-only finds; unreviewed families stay derived; keyword "none" is not a verified absence; several traits and CC types on one ability; conditional CC weighted below reliable; dash is not engage; role judgements assumed; champion traits aggregated from ability records; builder vocabulary; review report reproducible |
| Draft engine (M4) | `tests/draft/test_draft_engine.py` | Trait data reproducible from the raw snapshot; official positions and ratings match Tencent; keyword CC matches a reviewed sample; immunity clauses ignored; score labelled heuristic (never a probability) and equal to the weighted mean of the data-file weights; evidence on every dimension, scaling unknown; enemy-response triggers; off-position penalty; partial drafts; invalid input rejected; candidates respect bans, picks and positions; exhaustive >= beam, wide beam == exhaustive; deterministic output with tie count; CLI |
| Patch overlays | `tests/patching/test_patch_overlays.py` | Raw Tencent snapshot byte-identical (and its manifest checksum recorded in the baseline); overlays apply in patch order; earlier patches cannot overwrite later corrections; one field per patch; only listed fields change (deep diff of all 449 records); every set entry is applied or verified; valid provenance and rejection of invalid entries and untrusted sources; historical 7.3f/7.3g reconstruction and reverse/forward round trip; unapplied changes reported; every champion in the notes covered; effective 7.3h values; report reproducible |
| Data integrity | `tests/data_quality/test_data_integrity.py` | Tencent snapshot balance state (7.3f markers); sourced item corrections; Infinity Edge conflict stays flagged; project items follow 7.3g; linked items agree with official stats (second pass also price); outdated official descriptions are flagged, hidden and require evidence |
| Localization | `tests/localization/` | Champion, ability, item and rune coverage; missing-translation rules; duplicate ids and invalid mappings rejected; patch/source versions; byte-level reproducibility of the layer and coverage report; both raw snapshots match their manifests; EN/ZH slot cross-check; simulator events in English while kit data is unchanged |
| Tooltip-only plugins | `tests/champions/test_passive_plugins.py` | **M2.** Corki 16% true on attacks; Amumu curse (10% of later magic damage, 3 s, not the cursing attack) |
| Plugin/kit overlap | `tests/champions/test_plugin_kit_overlap.py` | **M2.** Isolates each plugin's contribution (sim minus kit-only cast) to prove there is no double counting (KNOWN_ISSUES D10) |
| Champions | `tests/champions/` | Yone, generic roster, CLI |
| Simulators | `tests/simulator/`, `tests/test_phase3_*` | |
| Optimizer | `tests/optimizer/`, `tests/test_phase4_*`, `tests/test_champion_dependent_optimizer.py`, `tests/test_rune_*` | |
| Validation lab | `tests/test_phase5_*` | benchmarks are formula-derived (KNOWN_ISSUES D12) |
| UI | `tests/ui/`, parts of `tests/test_phase1_*` | need streamlit + plotly |

## Last recorded result

2026-12-19 (M4 draft engine v0), Windows, full UI stack: **263 passed, 0 skipped, 0 failed** (~120 s).

2026-12-19 (patch overlays), Windows, full UI stack: **245 passed, 0 skipped, 0 failed** (~205 s).

2026-12-19 (data-integrity investigation), Windows, full UI stack: **221 passed, 0 skipped, 0 failed** (~170 s).

2026-12-19 (localization layer), Windows, full UI stack: **211 passed, 0 skipped, 0 failed** (~115 s).

2026-12-19 (end of M3), Windows, full UI stack: **192 passed, 0 skipped, 0 failed** (~140 s).

2026-12-19 (end of M2), Windows, full UI stack: **176 passed, 0 skipped, 0 failed** (~110 s).

2026-12-19 (M2 step 4, error fixes), Windows, full UI stack: **170 passed, 0 skipped, 0 failed** (~170 s).

2026-12-19 (M2 kit corrections), Windows, full UI stack: **166 passed, 0 skipped, 0 failed** (~110 s).

2026-12-19 (start of M2), Windows, full UI stack installed: **149 passed, 0 skipped, 0 failed** (~135 s).
One stale UI assertion (verification-matrix row count) was fixed first; see DECISIONS D-002.

Earlier:
2026-12-19, Python 3.13, no streamlit/plotly available: **133 passed, 5 skipped, 0 failed** (~58 s).
The 5 skips are the UI tests (the `tests/ui` module counts as one skip, plus 4 chart/AppTest tests).
Before M1, the same environment collected only 115 tests, because 4 modules failed to import.

## The data-quality ratchet

`tests/data_quality/test_kit_audit.py::test_roster_counts_never_exceed_committed_report` compares current audit counts with `data/verification/kit_quality_report.json`.

- If you **fixed** kit data, run `python scripts/audit_kit_data.py` and commit the regenerated report and `docs/KIT_DATA_QUALITY.md`. Regenerate only at commit time, and compare per-code counts with the report in `HEAD`; an intermediate regeneration can hide a growth.
- Kits are generated: change `src/wr_damage_lab/importers/`, `scripts/import_wr_champions.py` or `data/kit_overrides.json`, then run `uv run python scripts/import_wr_champions.py build`. Hand-editing `data/kits/*.json` fails `test_committed_kits_are_reproducible_from_the_raw_snapshot`. Kits marked `verification_status: verified` are skipped by the importer and by that test.
- The profile regression fixture is regenerated only for a deliberate, documented behaviour change (DECISIONS). Otherwise a diff there is a regression.
- If a count **grew**, the test fails. Treat it as a regression; don't regenerate the report to hide it.

## Gaps (planned)

- Property tests for mitigation/penetration invariants (monotonicity, bounds).
- Optimizer quality benchmarks: beam/heuristic vs exhaustive ground truth on small pools, with a fixed seed.
- Real in-game observation benchmarks (Practice Tool measurements with date, patch and method).
- Draft engine tests once it exists.
