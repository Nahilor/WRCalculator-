# Known Issues

Last updated: 2026-12-19 (takeover Milestone 1). Severity: **High** distorts results, **Medium** limits accuracy or coverage, **Low** is cosmetic or tooling.

## Data

| # | Severity | Issue | Status |
|---|---|---|---|
| D1 | High | 142 auto-imported kits model at most **one damage component per ability**; multi-part spells are collapsed. | Detected by the kit audit (`mixed_damage_types_collapsed`, 24 abilities). Not fixed: needs per-kit correction with sources. |
| D2 | High | Old importer set the damage type to `true` whenever true damage appeared anywhere in a tooltip (e.g. **Ahri Q stored as pure true damage, no AP ratio**). | Importer fixed in M1. Committed kits still contain the old data until a re-import or manual correction. |
| D3 | High | 14 ability slots describe damage but model none (`damage_described_no_component`). | Detected; not fixed. |
| D4 | Medium | **All imported abilities have mana cost 0.** The generic simulator substitutes assumed costs (`PLACEHOLDER_BASIC_MANA_COST = 65`, `PLACEHOLDER_ULT_MANA_COST = 100`). | Flagged per champion (`mana_cost_missing`, 119 kits). Not fixed: needs real WR mana data. |
| D5 | Medium | 31 components have base damage but no scaling ratio (`no_scaling_ratio`). | Detected; not fixed. |
| D6 | Medium | Cast times are a constant 0.25 s placeholder in all imported kits. | Detected (info). |
| D7 | Medium | Champion base attack speed comes from PC Data Dragon, not Wild Rift. | Documented; unverified. |
| D8 | Medium | Items and runes have no per-record source or collection date. | Open. |
| D9 | Medium | Mechanic plugins and `bespoke_mechanics.py` contain assumed constants (e.g. Sett "65% stacked Grit", Veigar "~140 AP at L15") with no cited source. | Open. Plugins are reported as `calibrated_plugin`, which overstates certainty. |
| D10 | Medium | Possible double counting: some plugins add damage for a slot whose kit component also deals damage (Sett W, Camille Q). | Needs investigation. |
| D11 | Low | Imported ability names are Chinese (710 info findings). | Open. |
| D12 | High | The "Practice Tool" benchmarks are **formula-derived**, not in-game observations; there is **no** validation against real Wild Rift numbers. | Open. Needs real measurements. |

Full per-champion detail: `docs/KIT_DATA_QUALITY.md` and `data/verification/kit_quality_report.json`.

## Code

| # | Severity | Issue |
|---|---|---|
| C1 | Medium | Three simulators duplicate parts of item/rune proc handling (Yone, Hwei, generic). |
| C2 | Low | `optimizer/yone_optimizer.py` holds the general optimizer for all champions (misleading name, 2.4k lines). |
| C3 | Low | `ui/app.py` (2.7k lines) and `ui/helpers.py` (1.5k lines) are monolithic. |
| C4 | Medium | Champion tags (heavy heal / heavy shield) are hard-coded sets in `optimizer/team_comp.py`. They should be profile data. |
| C6 | Low | `ui/helpers.py` held a second, byte-identical copy of 8 helper functions (from commit `e8f5409`). **Fixed** at the start of M2 by removing the copy. |
| C5 | Medium | The leaderboard ranks champions whose kits have known errors. Since M1 it shows `data_confidence` and warns, but rankings for LOW-confidence champions are not reliable. |

## Environment

| # | Severity | Issue |
|---|---|---|
| E1 | Low | The importer needs live access to `game.gtimg.cn` and `ddragon.leagueoflegends.com`. It cannot run in sandboxed CI. Its parsing helpers are now testable offline. |
| E2 | Low | UI tests need `streamlit` + `plotly`. They skip cleanly when those are absent; the core suite runs without them. |
