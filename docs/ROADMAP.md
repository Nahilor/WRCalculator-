# Roadmap

Ordered by dependency and impact. Status: ✅ done · 🔄 in progress · ⏳ planned.

## M1: Data-quality gate & test hygiene ✅ (2026-12-19)

- ✅ `wr_damage_lab.data_quality` kit audit (9 issue codes, 3 severities, per-kit confidence)
- ✅ Audit feeds per-simulation confidence reports, the leaderboard (`data_confidence`) and the CLI (`--audit-data`)
- ✅ Committed report + ratchet test; `scripts/audit_kit_data.py`
- ✅ Importer: damage-type bug fixed; history snapshots before overwrite; verified kits never overwritten; parse helpers testable offline
- ✅ Core tests no longer need streamlit/plotly
- ✅ Takeover audit and project docs

## M2: Kit corrections, highest impact first ✅ (closed with documented limitations)

- ✅ Importer split into `fetch` (raw snapshot, committed) and offline `build`; kits are reproducible from `data/raw/` (test-enforced)
- ✅ Re-import reviewed field by field. The M1 "first-mentioned type" rule was itself wrong, so it was replaced by clause-level parsing.
- ✅ Multiple components per ability: summed `components` + recorded `conditional_components` with `condition` tags; schema backward compatible
- ✅ Real mana costs from the API (`mana_cost_missing` 119 → 0)
- ✅ Parser bugs removed: "130%攻击力" read as base 13; shields parsed as damage (Morgana E, Kassadin P); monster damage caps used as base damage; passive parts of actives dealt on cast
- ✅ D10 double counting confirmed and fixed (Sett W, Xayah E, Camille Q2), with tests
- ✅ `data/kit_overrides.json` for cited field-level corrections that survive re-imports
- ✅ Error-level findings **37 → 9**. Cited conditional overrides (D-011), plugin-declared damage types, Singed R false positive removed, Corki and Amumu passives as tooltip-only plugins (D-012).
- ⛔ The remaining 9 (Smolder ×4, Kayn P, Aurelion Sol P, Yunara P, K'Santé W, Mel W) need information the official API does not contain; evidence in KNOWN_ISSUES. Not forced to zero.
- ✅ Official item and rune lists are preserved in the raw snapshot (`equip/equip.js`, `rune/rune.js`); using them is future work (D8).
- Follow-ups carried forward: D13 (needs in-game data), D14/D16 (scenario toggles, on-hit for active slots), D9 (cite or replace plugin constants).
- ⏳ Resolve D13 (tooltip vs `基础伤害` conflicts in 82 kits). Needs in-game measurements; cannot be settled from the API alone.

## M3: Shared champion-profile service ✅

- ✅ `wr_damage_lab.profiles`: classification data (`data/profiles/champion_classifications.json`) plus `ChampionProfileService` / `ChampionProfile`. Every field carries value + status (verified / assumed / derived / unknown), rationale, source and evidence.
- ✅ Migrated from code to data, with unchanged membership: heavy healing (21), heavy shielding (25), combat-style overrides (140), AP auto-attackers (5), AD-itemized tanks (3), Warwick's AD exception, Mordekaiser's scaling label, crit conversion (6). Heal, shield, AP-attacker and crit entries cite tooltip evidence from the official API, which is checked by tests.
- ✅ Consumers use the service: build optimizer (`yone_optimizer`, `leaderboard`, `champion_context`) and matchup analysis (`team_comp`). The `champions.classify_*` functions read the same data, so the CLI, UI and simulator stay consistent.
- ✅ Behaviour preserved: a pre-migration baseline (all 144 profiles, enemy analyses at two levels, 5 team analyses, 5 optimizer top-3 results) is reproduced exactly.
- Carried forward: C7 (define "heavy"), C8 (review style assignments), C9 (archetype-level assumptions), C10 (optimizer build quality). Later profile fields: engage/peel, mobility, range, scaling curve. Add them when the draft engine needs them, with the same status model.

## Localization layer (between M3 and M4) ✅

- ✅ Official English champion and ability text snapshot (Riot WR site), immutable and manifest-hashed
- ✅ `wr_damage_lab.localization` + `data/localization/en_us.json`: stable ids → Chinese original, English name/title/description, source, version and status. Coverage report in `docs/LOCALIZATION_COVERAGE.md`
- ✅ UI, CLI, simulator event descriptions and profiles show English names
- Open: official English item/rune text (D17), item data vs official records (D18), partial slot-order verification (D19)

## Data-integrity investigation (before M4) ✅

- ✅ D18: BotRK cost and Essence Reaver AD corrected from official patch notes; Infinity Edge conflict flagged; Berserker's confirmed
- ✅ D19: Corki discrepancy resolved (stale official English text); outdated descriptions flagged and hidden
- ✅ Item mapping: second pass (stat signature + price) links 8 more; ambiguous candidates listed for review
- ✅ D21 resolved by versioned patch overlays (D-016): Tencent baseline 7.3f + 7.3g + 7.3h overlays = effective 7.3h

## M4: Draft engine v0, heuristic and transparent ✅ (v0)

- ✅ Composition analysis (1–5 champions by position): position fit, damage split, frontline, hard CC, engage, damage threat, utility, and enemy-response rules. Scaling is shown as unknown. Every dimension carries its evidence status
- ✅ Candidate generation per position (official positions, bans, picks); exhaustive search on reduced sets, beam search, and a benchmark comparing them (`scripts/benchmark_draft_search.py`)
- ✅ Output labelled **heuristic composition score**, never a win probability; ties at the top are reported
- ✅ CLI `--draft`
- ✅ M4.1: "Draft Optimizer" tab with picks and bans by position, open positions, validation, recommendations with per-dimension points, reasons, evidence and confidence; side-by-side comparison with honest ties; data-version transparency (D-018)
- M4.2 (`docs/M4_2_DRAFT_INTELLIGENCE.md`):
  1. ✅ Ability-level trait records: all 720 abilities reviewed for hard CC and mobility against quoted official text. This is an AI review, not human-confirmed. Soft CC and defense are keyword-derived only (D-019).
  2. ✅ Lane Counter-Pick mode: a separate heuristic lane assessment with per-lane weights, named counter rules and explanations (D-020).
  3. ✅ Diminishing returns, reliability-weighted CC, three new scored enemy-response rules and three advisory ones (D-021).
  4. ✅ Best next pick: M4.3 (`docs/M4_3_NEXT_PICK.md`, D-022). Team, lane and strategic perspectives, completion lookahead, Draft-tab mode, scenario benchmark. Reliability workstream in D-023.
- Next (recommended order):
  1. Human confirmation of the ability reviews (a sample at least), then review of defense and soft CC.
  2. Per-rank damage ratios (D32), then the ranked kit gaps in `docs/TRADE_RELIABILITY.md` (D30).
  3. Pick-order awareness (ranked draft sequence) for the next-pick engine.
  4. Calibration against match outcomes only once a permitted data source exists (M5).

## M5: Statistics layer ⏳ (blocked on a permitted WR-specific data source)

- Provenance-tracked store (see `DATA_SOURCES.md`); Bayesian shrinkage of matchup/synergy rates by sample size.

## M6: Integration ⏳

- Draft recommendation → build optimizer with the full enemy composition (`analyze_enemy_team` already accepts 5 enemies).

## M7: Predictive models ⏳ (only with reliable match data)

- Logistic regression baseline → gradient-boosted trees; patch-held-out validation; calibration tracking.

## Ongoing refactors (behaviour-preserving, opportunistic)

- Rename/split `yone_optimizer.py`; consolidate simulator proc handling; decompose `ui/app.py`.
- Property tests; optimizer quality benchmarks against exhaustive ground truth.
