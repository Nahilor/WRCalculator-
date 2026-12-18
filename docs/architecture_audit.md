# Wild Rift Build Lab — Architecture Audit & Roadmap Assessment

## 1. Existing Codebase & Uploaded Reference Optimizer Audit

### Existing `WRCalculator` Baseline (`92 passed`)
- **Game Data (`data/`, `data_loader/`)**: Validated Patch `7.3h` catalog with `144` champions (`base_stats` + linear level 1–15 scaling), `144` champion kits (`yone` & `hwei` hand-verified, `142` imported), `103` items (including `14` Tier 2/3 boots & `8` boot enchantments) with PNG icons, `53` runes (keystones + 5 minor trees), and `data/verification/practice_tool_benchmarks.json`.
- **Math Engine (`engine/`)**: Pure Wild Rift calculations — 4-step resistance/penetration (`pct_reduction -> flat_reduction -> pct_pen -> flat_pen`), Patch `7.3` `200%` crit multiplier, and damage curve sweeps.
- **Simulation (`simulator/`)**: Dedicated Yone and Hwei simulators plus `GenericChampionCalculator`/`generic_simulator` supporting `CombatStyle`, dynamic item/rune proc stacking, active boot enchantments, optional mana budgeting, and bespoke passive overrides (`yasuo`, `jhin`, `zeri`, `senna`, `ashe`, `veigar`, `nasus`, `vayne`, `darius`, `kaisa`, `varus`, `tryndamere`, `smolder`, `aurelion_sol`, `kindred`).
- **Optimizer (`optimizer/`)**: Beam search + 1-swap refinement + exhaustive search with auto-shortlisting + 1v1 duel survival + 5-champion Enemy Team Comp threat analysis + `1->5` buy order progression + 144-champion leaderboard.

### Uploaded `wildrift_optimizer.zip` Baseline (`2 passed` + CLI demo)
- Contributed clean structural primitives missing in `WRCalculator`:
  1. **Champion Mechanic Plugin Registry** (`ChampionMechanic` / `MechanicContext` / `MECHANICS` dict hooks: `on_combat_start`, `before_attack`, `after_attack`, `before_ability`, `after_ability`, `modify_damage`, `on_damage_dealt`, `on_tick`).
  2. **Strict Non-Dominated Pareto Frontier Filtering** (`pareto_front`) + **Normalized Multi-Metric Scoring** + **Multi-Pass Iterative Refinement** (`refine_search` with configurable iterations).
  3. **Explicit `lethality_burst` optimization focus** alongside normalized multi-objective weights.

### Gaps Identified Before Phase 1
1. No SQLite persistence layer (`database/`) for saved builds, recently viewed champions, or optimization history.
2. Root entrypoint was `streamlit_app.py` only; `uv run streamlit run app.py` was not yet wired.
3. Charts relied on basic Streamlit charts rather than interactive **Plotly** visualizations highlighting Pareto frontiers, cumulative timelines, and side-by-side build diffs.
4. UI tabs lacked a dedicated **Dashboard** and standalone **Build Comparison** hub.
5. `ParetoPoint` list in `OptimizationResult` lacked strict non-dominated Pareto filtering.

## 2. Incremental Roadmap
- **Phase 1 (Current)**: Architecture audit, `app.py` root entrypoint, SQLite persistence (`database/`), Plotly visualization layer (`ui/charts.py`), Dashboard + 6-section streamlined workspace, `ChampionMechanic` plugin registry, true non-dominated Pareto frontier + `lethality_burst` objective + multi-pass local refinement hooks.
- **Phase 2**: Audit remaining formula edge cases (true damage amps, healing/shielding mitigation) and port bespoke mechanics cleanly onto `ChampionMechanic` plugins.
- **Phase 3**: Unified priority-queue event scheduler & full buff/debuff/DoT state machine across simulators.
- **Phase 4**: Real-time progress callbacks, cancellation, custom user-defined weighted/lexicographic objectives, and full build-order search.
- **Phase 5**: Monte Carlo combat sampling (variance/percentiles for crit & random procs), multi-scenario matrices, and saved comparison suites.
