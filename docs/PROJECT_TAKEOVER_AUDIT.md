# Project Takeover Audit — Wild Rift Intelligence Platform

**Audit date:** 2026-12-19  
**Repository:** `https://github.com/Nahilor/WRCalculator-` (the handover note's `wrcalculator` URL does not exist; this is the real repo)  
**Audited commit:** `95841a4` on `main` (2026-12-18, "Complete Phases 1-6 …")  
**Work branch for follow-up changes:** `dev/takeover-m1`

Every statement below is labelled:

- **[V]** Verified: I checked it against the code, data or a test run in this audit.
- **[H]** Historical: claimed by earlier documents or the handover, and not independently confirmed.

---

## A. Current state

| Item | Finding |
|---|---|
| Git history | **[V]** 12 commits, single branch `main`, 2026-12-17 → 2026-12-18. |
| Historical commit IDs | **[V]** `a41c3f9` exists ("Upgrade Wild Rift Build Lab…"). **[V]** `122c3f9` does **not** exist in this repository. |
| Product | **[V]** "Wild Rift Damage Lab": a Streamlit app + `wr-lab` CLI for damage calculation, combo simulation, build optimization and a champion leaderboard. |
| Target patch | **[V]** All data files are stamped `7.3h`. |
| Data counts | **[V]** 144 champion stat files, 144 kits, 103 items (81 core + 14 boots + 8 enchantments), 53 runes (13 keystones + 40 minor). These match the historical numbers. |
| Tests | **[V]** 134 test functions. In this audit environment 115 ran and **all 115 passed** (≈57 s). 19 tests in 4 modules could not be collected because `plotly`/`streamlit` were not installable here (see F). The historical "122 passing" figure **[H]** predates the last commit. |
| Draft / matchup engine | **[V]** Does not exist. The only team-level logic is enemy-team-aware *item* selection (`optimizer/team_comp.py`). |
| Size | **[V]** ≈30k lines in `src/`, `tests/`, `data/` (excluding icons). |

## B. Architecture

```
data/                     JSON game data (patch-stamped)
  champions/ (144)        base stats + linear L1-15 growth
  kits/ (144)             ability kits — 2 hand-built (yone, hwei), 142 auto-imported
  items/items.json        103 items
  runes/runes.json        53 runes
  verification/           practice_tool_benchmarks.json (14 cases)
src/wr_damage_lab/
  engine/                 pure math: mitigation, penetration, crit, sustain, effect specs
  models/                 Pydantic models: champion, item, rune, build, stats, provenance
  data_loader/            JSON → models, patch checks
  champions/              Yone/Hwei calculators, GenericChampionCalculator,
                          39 mechanic plugins, bespoke stat overrides, CombatStyle
  simulator/              yone_simulator, hwei_simulator, generic_simulator,
                          event queue, timing, Monte Carlo
  optimizer/              build optimizer (exhaustive / beam / swap refinement),
                          rune optimization, Pareto, team-comp analysis,
                          sequence search, attribution, leaderboard
  database/               SQLite saved builds/history
  validation.py           benchmark runner
  cli.py, ui/             CLI and Streamlit UI (app.py 2.7k lines, helpers.py 1.5k)
```

**[V]** Layering is mostly clean: `engine/` has no game-data coupling, `models/` is Pydantic, the UI is the only layer importing Streamlit/Plotly.

**[V]** Despite its name, `optimizer/yone_optimizer.py` (2.4k lines) holds the **general** optimizer (`optimize_champion_build`) for all champions.

## C. Implemented features

| Capability | Status |
|---|---|
| Resistance/penetration pipeline (flat red → % red → % pen → flat pen), crit (200% base, WR 7.3), AS cap 3.0, tenacity, EHP | **[V]** Implemented and unit-tested; the code matches the documented formulas. |
| Yone, Hwei | **[V]** Dedicated, hand-modelled kits, calculators and simulators. |
| Other 142 champions | **[V]** Generic data-driven kits; 39 champions have mechanic plugins; ~11 have bespoke stat overrides. **Kit data quality is the main weakness (see D).** |
| Items / runes | **[V]** Stats and declarative + imperative passives; 1-boot/1-enchant/5-core and 1+3+1 rune legality enforced. |
| Simulation | **[V]** Chronological combos, timed fights with an event queue, theoretical vs realistic mode, Monte Carlo crits, multi-scenario targets. |
| Optimization | **[V]** Exhaustive (auto-narrowed), beam search with synergy shortlist, 1-swap/2-swap refinement, keystone tournament + minor-rune coordinate ascent, Pareto front, buy order, enemy-comp aware weighting, 10+ objectives. |
| Attribution / sequence search | **[V]** Leave-one-out item attribution; ability-order search. |
| Leaderboard | **[V]** Ranks all 144 champions by simulated damage. **Partly** trustworthy: it ranks champions whose kits are inaccurate (D). |
| Draft optimizer, matchup stats, synergy, win probability, ML | **Missing.** |
| Patch history / snapshots / ingestion pipeline | **Missing** (single patch, no versioned snapshots; importer cannot run offline). |

## D. Data quality

1. **Kit import errors are systematic [V].** `scripts/import_wr_champions.py` regex-parses Chinese tooltip text from Tencent's lrlib API and emits **at most one damage component per ability**. Measured across the 144 kits:
   - 520 components; **no ability has more than one component**, so multi-part spells (e.g. outbound + return, initial + DoT, magic + true) are collapsed.
   - `_detect_damage_type` returns `true` if the tooltip mentions true damage anywhere. Example: **Ahri Q is stored as 40/75/110/145 *true* damage with a 0 AP ratio**, but its own stored description says the orb deals magic damage outbound and true damage on return. 24 components are typed true; several are mixed spells where true damage is only one part.
   - 200 ability slots have **no damage component at all** (82 passives, 48 W, 32 R, 31 E, 7 Q). Some are utility spells, others are damaging spells the parser missed.
   - 31 damaging components have **every scaling ratio = 0** (flat damage only).
   - **All 576 non-passive abilities have `mana_cost = [0]`**: the importer hard-codes it. The generic simulator then substitutes **65 mana (basic) / 100 mana (ult)**. Those values are invented placeholders, not game data.
   - `cast_time` is a constant 0.25 s placeholder for every imported ability.
2. **Mixed provenance [V].** Champion stats cite the Tencent WR API *and* "Riot Data Dragon 16.24.1" (PC). Base attack speed came from PC data, so WR-specific differences may be wrong.
3. **No per-record source for items/runes [V].** Items and runes carry a patch stamp and occasional `unverified_notes`, but no source URL or collection date.
4. **"Practice Tool" benchmarks are not observations [V].** All 14 benchmarks hold values calculated from formulas (`status: verified_formula` / `calibrated_plugin`). None records an in-game measurement, so the validation lab proves the code matches its own formulas, **not that it matches Wild Rift**.
5. **Freshness [V].** Data is stamped 7.3h and verified 2026-12-17. Whether 7.3h is still the live patch is unknown.
6. **Ability names are Chinese** in imported kits (e.g. "欺诈宝珠"), which weakens UI/debugging for English users.

## E. Technical debt

- **[V]** Three simulators (`yone_simulator`, `hwei_simulator`, `generic_simulator` = 1.8k lines) duplicate item/rune proc handling. The previous audit noted this and only partly fixed it with a shared proc engine.
- **[V]** The general optimizer lives in `yone_optimizer.py`. Naming is misleading and the file is 2.4k lines.
- **[V]** `ui/app.py` (2.7k lines) and `ui/helpers.py` (1.5k lines) are monolithic.
- **[V]** Hidden fabricated defaults: the 65/100 mana fallback, and stack counts in `bespoke_mechanics.py` (e.g. "~140 Veigar AP at L15") that are assumptions, not data.
- **[V]** Hard-coded champion lists in `team_comp.py` (`_HEAVY_HEAL_CHAMPIONS`, `_HEAVY_SHIELD_CHAMPIONS`) duplicate knowledge that should be champion metadata. The draft engine will need the same metadata.
- **[V]** Four core test modules import Plotly/Streamlit at module level, so 10 non-UI tests are silently uncollectable without the UI stack.
- **[V]** The importer cannot be re-run from a sandboxed/CI environment (live Tencent + Data Dragon calls), and has no offline tests.

## F. Testing

- **[V]** 134 tests, spread across unit (engine), champion, simulator, optimizer, rune, validation-lab and Streamlit `AppTest` UI tests.
- **[V]** This environment: 115 collected → 115 passed. Not collected: `test_phase1_foundation.py` (4), `test_phase3_simulation.py` (3), `test_phase5_monte_carlo.py` (3), `tests/ui/test_ui_helpers.py` (9), because `plotly`/`streamlit` could not be installed.
- **Missing:** data-quality tests (would have caught the kit issues above), property tests for mitigation/penetration invariants, optimizer benchmarks against exhaustive ground truth on small pools (only partial), any validation against real in-game observations.

## G. Integration opportunities (for the Draft Optimizer)

Reusable as-is:
- `data_loader` + `models` (champion definitions, kits, patch stamps), `models/provenance.py` (verification status / confidence enums).
- `champions/combat_style.py` (`classify_combat_style`) and `optimizer/team_comp.py::analyze_enemy_team` (physical/magic split, heal/shield heaviness, CC). These are the seed of a **champion-profile** service.
- Simulation outputs (burst/DPS/EHP per champion at a level/gold point) as *features* for composition analysis.

Should remain independent:
- Draft search (composition space, win-probability model) must be a separate package (`wr_damage_lab.draft`) that consumes champion profiles through an interface, not through optimizer internals.
- Matchup/synergy **statistics** need their own provenance-tracked data store (none exists; see `docs/DATA_SOURCES.md`).

## H. Recommended development priorities

1. **Data-quality gate (Milestone 1).** Make every known kit defect machine-detectable, surface it in confidence reports and the leaderboard, ratchet it in tests, and fix the importer's damage-type bug. This comes first because every optimizer result depends on it.
2. **Test-suite hygiene.** Core tests must run without the UI stack.
3. **Kit corrections.** Fix the highest-impact kits (popular champions, error-level issues), with sources, plus multi-component spells. Real mana costs.
4. **Shared champion-profile service.** Move hard-coded champion tags to data; this feeds both team-comp item logic and the draft engine.
5. **Draft engine v0.** Transparent heuristic composition analysis (damage split, frontline, CC, engage/peel) built on the profile service and clearly labelled heuristic. No fabricated win rates.
6. **Matchup statistics ingestion.** Only when a permitted WR-specific source is available, with sample sizes and shrinkage.
7. Simulator consolidation, optimizer rename/split, UI decomposition. These are worthwhile, but behaviour-preserving refactors come after correctness work.

---

## Milestone 1 outcome (2026-12-19)

Delivered on branch `dev/takeover-m1`; details in `ROADMAP.md` and `DECISIONS.md`.

- The kit data-quality audit is live. On 144 kits: **2 HIGH, 109 MEDIUM, 33 LOW** confidence. Findings: **37 errors, 170 warnings, 852 info**.
- The audit result is now part of every simulation's confidence report, the leaderboard and `wr-lab --audit-data`. A ratchet test blocks regressions.
- Importer damage-type bug fixed; the importer now snapshots history and never overwrites verified kits. The committed kit data is unchanged until a re-import, which needs network access to Tencent's API.
- Test suite in this environment: **133 passed, 5 skipped (UI stack unavailable), 0 failed**, up from 115 collected.
