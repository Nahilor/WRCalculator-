# Roadmap

Ordered by dependency and impact. Status: ✅ done · 🔄 in progress · ⏳ planned.

## M1: Data-quality gate & test hygiene ✅ (2026-12-19)

- ✅ `wr_damage_lab.data_quality` kit audit (9 issue codes, 3 severities, per-kit confidence)
- ✅ Audit feeds per-simulation confidence reports, the leaderboard (`data_confidence`) and the CLI (`--audit-data`)
- ✅ Committed report + ratchet test; `scripts/audit_kit_data.py`
- ✅ Importer: damage-type bug fixed; history snapshots before overwrite; verified kits never overwritten; parse helpers testable offline
- ✅ Core tests no longer need streamlit/plotly
- ✅ Takeover audit and project docs

## M2: Kit corrections, highest impact first 🔄

- ✅ Importer split into `fetch` (raw snapshot, committed) and offline `build`; kits are reproducible from `data/raw/` (test-enforced)
- ✅ Re-import reviewed field by field. The M1 "first-mentioned type" rule was itself wrong, so it was replaced by clause-level parsing.
- ✅ Multiple components per ability: summed `components` + recorded `conditional_components` with `condition` tags; schema backward compatible
- ✅ Real mana costs from the API (`mana_cost_missing` 119 → 0)
- ✅ Parser bugs removed: "130%攻击力" read as base 13; shields parsed as damage (Morgana E, Kassadin P); monster damage caps used as base damage; passive parts of actives dealt on cast
- ✅ D10 double counting confirmed and fixed (Sett W, Xayah E, Camille Q2), with tests
- ✅ `data/kit_overrides.json` for cited field-level corrections that survive re-imports
- 🔄 Error-level findings: **37 → 20 → 11**. Cited conditional overrides (D-011), plugin-declared damage types, Singed R false positive removed. Remaining 11 are percent/stack/level-scaled effects that need plugins (Corki P, Amumu P, Yunara P, Kayn P, Aurelion Sol P, Mel W, K'Santé W, Smolder ×4).
- ⏳ Resolve D13 (tooltip vs `基础伤害` conflicts in 82 kits). Needs in-game measurements; cannot be settled from the API alone.

## M3: Shared champion-profile service ⏳

- `wr_damage_lab.profiles`: role(s), damage profile (from kits + simulation), CC inventory, engage/disengage/peel, heal/shield tags, range, mobility, scaling curve. Each field carries a provenance/confidence flag.
- Replace the hard-coded sets in `optimizer/team_comp.py` with profile lookups (behaviour-preserving, tested).

## M4: Draft engine v0, heuristic and transparent ⏳

- Enemy 5 (by position) → composition analysis: damage split, frontline, CC, engage/peel, burst/DPS, scaling.
- Candidate generation per position; full-composition search (exhaustive on reduced sets, beam search), benchmarked against each other.
- Output labelled as a **heuristic composition score**, never as win probability.

## M5: Statistics layer ⏳ (blocked on a permitted WR-specific data source)

- Provenance-tracked store (see `DATA_SOURCES.md`); Bayesian shrinkage of matchup/synergy rates by sample size.

## M6: Integration ⏳

- Draft recommendation → build optimizer with the full enemy composition (`analyze_enemy_team` already accepts 5 enemies).

## M7: Predictive models ⏳ (only with reliable match data)

- Logistic regression baseline → gradient-boosted trees; patch-held-out validation; calibration tracking.

## Ongoing refactors (behaviour-preserving, opportunistic)

- Rename/split `yone_optimizer.py`; consolidate simulator proc handling; decompose `ui/app.py`.
- Property tests; optimizer quality benchmarks against exhaustive ground truth.
