# Decision Log

Newest first. Each entry records the context, the decision, and its consequences.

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
