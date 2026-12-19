# Roadmap

Ordered by dependency and impact. Status: ✅ done · 🔄 in progress · ⏳ planned.

## M1: Data-quality gate & test hygiene ✅ (2026-12-19)

- ✅ `wr_damage_lab.data_quality` kit audit (9 issue codes, 3 severities, per-kit confidence)
- ✅ Audit feeds per-simulation confidence reports, the leaderboard (`data_confidence`) and the CLI (`--audit-data`)
- ✅ Committed report + ratchet test; `scripts/audit_kit_data.py`
- ✅ Importer: damage-type bug fixed; history snapshots before overwrite; verified kits never overwritten; parse helpers testable offline
- ✅ Core tests no longer need streamlit/plotly
- ✅ Takeover audit and project docs

## M2: Kit corrections, highest impact first ⏳

- Re-run the fixed importer on a machine with network access. Compare the diff with the audit (expect fewer `damage_type` errors; mixed abilities remain).
- Extend the importer and schema to emit **multiple components** per ability when the tooltip has several damage clauses.
- Parse real mana costs, if the Tencent API exposes them. Otherwise keep the placeholders flagged.
- Hand-correct the error-level kits (33 champions), with cited sources, and mark them `verified`.
- Investigate possible plugin double counting (Sett W, Camille Q).
- Target: error-level findings 37 → 0.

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
