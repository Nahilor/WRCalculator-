# Testing

## Running

```bash
uv sync                    # installs dev deps incl. pytest, streamlit, plotly
uv run pytest              # full suite (verbose by default via pyproject addopts)
uv run pytest -q -o addopts=""   # quiet
uv run python scripts/audit_kit_data.py --check   # data-quality ratchet only
```

Without Streamlit/Plotly installed, the core suite still runs. UI-dependent tests **skip**; they don't error.

## Suite layout (146 test functions after M1)

| Area | Location | Notes |
|---|---|---|
| Engine math | `tests/engine/` | mitigation, penetration, crit, damage pipeline |
| Models / stat aggregation | `tests/models/` | |
| Data loading | `tests/data_loader/` | |
| Data quality | `tests/data_quality/` | **New in M1.** Detector unit tests, roster ratchet, importer offline tests, confidence integration |
| Champions | `tests/champions/` | Yone, generic roster, CLI |
| Simulators | `tests/simulator/`, `tests/test_phase3_*` | |
| Optimizer | `tests/optimizer/`, `tests/test_phase4_*`, `tests/test_champion_dependent_optimizer.py`, `tests/test_rune_*` | |
| Validation lab | `tests/test_phase5_*` | benchmarks are formula-derived (KNOWN_ISSUES D12) |
| UI | `tests/ui/`, parts of `tests/test_phase1_*` | need streamlit + plotly |

## Last recorded result

2026-12-19 (start of M2), Windows, full UI stack installed: **149 passed, 0 skipped, 0 failed** (~135 s).
One stale UI assertion (verification-matrix row count) was fixed first; see DECISIONS D-002.

Earlier:
2026-12-19, Python 3.13, no streamlit/plotly available: **133 passed, 5 skipped, 0 failed** (~58 s).
The 5 skips are the UI tests (the `tests/ui` module counts as one skip, plus 4 chart/AppTest tests).
Before M1, the same environment collected only 115 tests, because 4 modules failed to import.

## The data-quality ratchet

`tests/data_quality/test_kit_audit.py::test_roster_counts_never_exceed_committed_report` compares current audit counts with `data/verification/kit_quality_report.json`.

- If you **fixed** kit data, run `python scripts/audit_kit_data.py` and commit the regenerated report and `docs/KIT_DATA_QUALITY.md`.
- If a count **grew**, the test fails. Treat it as a regression; don't regenerate the report to hide it.

## Gaps (planned)

- Property tests for mitigation/penetration invariants (monotonicity, bounds).
- Optimizer quality benchmarks: beam/heuristic vs exhaustive ground truth on small pools, with a fixed seed.
- Real in-game observation benchmarks (Practice Tool measurements with date, patch and method).
- Draft engine tests once it exists.
