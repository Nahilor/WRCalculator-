# Wild Rift Universal Combat Simulation & Build Optimization Engine — Phase 1 Technical Audit & Roadmap

**Baseline Commit:** `a41c3f9` (`main`) • **Target Patch:** `7.3h` • **Test Status:** `122 passed` (`pytest`)

---

## 1. Current Architecture & What Is Already Implemented

The codebase separates game data, math formulas, champion logic, combat simulation, optimization algorithms, SQLite persistence, and Streamlit UI into distinct layers:

### A. Game Data & Patch Validation (`data/`, `src/wr_damage_lab/data_loader/`, `src/wr_damage_lab/models/`)
- **`144` Champions & `144` Kits**: Linear level `1–15` stat scaling (`ChampionDefinition`, `champion_base_stats_at_level`), `2` dedicated hand-verified modules (`yone`, `hwei`), and `142` JSON kits (`GenericChampionKitDefinition` in `data/kits/`).
- **`103` Items & `53` Runes**: `81` core items + `14` Tier 2/3 boots + `8` boot enchantments with local icons; `13` Keystones + `40` minor runes across 5 trees (`precision`, `domination`, `resolve`, `sorcery`, `inspiration`).
- **Wild Rift Rules Enforced (`models/build.py`)**:
  - Patch `7.3+` `200%` base crit multiplier, `3.0` attack speed cap, flat armor penetration without Lethality scaling, and strict `validate_build_items` (1 boots, 1 enchant requiring boots, max 5 core, exclusive groups).
  - Strict `1 + 3 + 1` rune legality (`validate_build_runes`, `can_add_rune`, `classify_rune_page_slots`): `1` keystone + `3` primary runes from one characteristic + `1` secondary rune from a different characteristic.
- **Persistence (`database/`)**: SQLite repository (`BuildLabRepository` in `database/repositories.py`) backing saved builds, recent champions, and optimization history.

### B. Damage & Sustain Engine (`src/wr_damage_lab/engine/`)
- Unified mitigation (`calculate_damage`, `calculate_mixed_damage`), 4-step resistance/penetration (`pct_reduction -> flat_reduction -> pct_pen -> flat_pen`), crit modes (`NONE`, `EXPECTED`, `GUARANTEED`, `RANDOM` in `monte_carlo`), multiplicative tenacity, movement speed soft-caps, heal/shield power amplification, vamp healing, and shared `EnemyDefenseTracker` (`applied_grievous_wounds`, `applied_anti_shield_reduction`).

### C. Champion Mechanics Layer (`src/wr_damage_lab/champions/`)
- **Hybrid Data + Plugin Design**:
  - `GenericChampionCalculator` handles base attacks, `apply_generic_stats` (`bespoke_mechanics.py` overrides for `yasuo`, `jhin`, `zeri`, `senna`, `ashe`, `veigar`, `nasus`, `smolder`, `aurelion_sol`, `kindred`, `tryndamere`), and JSON ability/passive formulas (`passive_trigger`, `passive_every_n`).
  - `ChampionMechanic` registry (`mechanic_registry.py` + `mechanic_plugins.py`) provides lifecycle hooks (`on_combat_start`, `before_attack`, `after_attack`, `before_ability`, `after_ability`, `modify_damage`, `on_damage_dealt`, `on_tick`) for **32** registered champions (`vayne`, `darius`, `jhin`, `kaisa`, `varus`, `draven`, `katarina`, `kayle`, `brand`, `teemo`, `master_yi`, `lucian`, `fiora`, `camille`, `irelia`, `jax`, `gwen`, `ekko`, `miss_fortune`, `caitlyn`, `kog_maw`, `khazix`, `zed`, `lux`, `orianna`, `akali`, `aatrox`, `garen`, `ezreal`, `tristana`, `xayah`, `kalista`), plus dedicated `YoneCalculator` and `HweiCalculator` (`34` bespoke champions total).

### D. Combat Simulators (`src/wr_damage_lab/simulator/`)
- **3 Chronological Executors**: `yone_simulator.py`, `hwei_simulator.py`, and `generic_simulator.py` (with `CombatEventQueue` min-heap scheduler in `event_queue.py` supporting priority ordering, DoTs, passive ticks, cancellation, mana budgeting, and dynamic enemy healing/shield tracking).
- **Probabilistic Layer (`monte_carlo.py`)**: Multi-trial stochastic crit & multi-scenario evaluation (`DEFAULT_EVALUATION_SCENARIOS`), reporting mean/std/p10/p50/p90 damage and kill probability.

### E. Champion-Aware Optimization Engine (`src/wr_damage_lab/optimizer/`)
- **Champion Context (`champion_context.py`)**: Empirical stat-axis sensitivity probing (`build_champion_optimization_context`) guiding item/keystone discovery without static champion-item tables.
- **Search Stack (`yone_optimizer.py`, `pareto.py`, `team_comp.py`, `leaderboard.py`)**:
  - Exhaustive search (with auto-narrowing safety guard), synergy-bucketed Beam search (`_shortlist_beam_pools` with 2-item pair lookahead), iterative 1-swap + bounded 2-swap local refinement, simulated boot enchantments, unrestricted 2-stage Keystone Tournament + 3-phase `3+1` coordinate-ascent minor rune optimization, strict non-dominated Pareto filtering, `1->5` buy-order progression, 5-champion Enemy Comp analysis, and 144-champion leaderboard.

### F. User Interface & Validation (`src/wr_damage_lab/ui/`, `tests/`)
- 6-tab Streamlit workspace (`app.py`, `ui/app.py`, `ui/charts.py`) with Plotly charts, Dashboard, Build & Combo Lab, Auto Build Optimizer, Build Comparison, Leaderboard, and `practice_tool_benchmarks.json` (`122` tests passing).

---

## 2. Prioritized Audit of Bugs, Limitations & Accuracy Gaps

Ordered by impact on optimization and simulation accuracy against Wild Rift reality:

### Priority 1 (Highest Accuracy Impact): Incomplete Champion Mechanics & Simulator Duplication
1. **Only `~34/144` champions have bespoke mechanic fidelity**: Roughly **100+ champions** rely on auto-imported single-component JSON kits in `data/kits/` without bespoke stacks, resets, form swaps (`Jayce`, `Nidalee`, `Elise`, `Shyvana`, `Gnar`, `Kayn`), multi-tick channel durations (`Fiddlesticks`, `Lucian R`, `Aurelion Sol`, `Morgana W`, `Swain R`), shield/heal casts (`Lulu`, `Janna`, `Soraka`, `Nami`, `Sett`, `Shen`, `Riven`), or accurate passive damage triggers. As seen with `garen` pre-plugin, single-tick JSON DoTs can severely under-estimate champion output.
2. **Three Separate Simulator Executors (`yone`, `hwei`, `generic`)**: Item/rune passive implementations (e.g., Spellblade, Energized, Conqueror, Grasp, Horizon Focus, Eclipse, Liandry's) are duplicated across three files. Updating an item or rune in one simulator without syncing all three causes drift, and Yone/Hwei still diverge structurally from `CombatEventQueue` (`event_queue.py`) and generic `Item/RuneEffect` trigger rules.
3. **Imperative Item/Rune Logic & Trigger Mis-Gating**: Item and rune passives (`liandrys_torment`, `riftmaker`, `ludens_echo`, `black_cleaver`, `manamune`, `electrocute`) are hardcoded `if` branches rather than declarative `EffectSpec` (`Trigger -> Condition -> Cooldown -> Stack -> Damage/Buff`) rules distinguishing AA vs ability vs DoT vs crit vs on-hit cleanly.

### Priority 2: Heuristic Combat Sequences Instead of Optimized Action Sequences
- `simulate_generic_timed_fight` uses a fixed priority order (`passive -> R -> AA weave -> basic abilities by heuristic key -> capped AA budget by CombatStyle`).
- Consequence: It **does not optimize ability order, cast buffering, R timing, or weave vs spam sequences** per build (e.g., AP vs AD vs Lethality builds can have different optimal cast/weave sequences), and `CombatStyle` AA caps can either under-credit weave-heavy casters or miss true animation/windup recovery constraints (`Attack windup`, `Attack recovery`, projectile impact delay).

### Priority 3: Optimizer Search Completeness & Early-Pruning Gaps
1. **Unverified 2-Item / 3-Item Pair Completeness**: Although `_shortlist_beam_pools` now probes 8 synergy pairs against the top 1 anchor item and `refine_by_2_swap` searches top 5 non-equipped candidates, full 5-slot builds with **3-item breakpoints** or unconventional hybrid/utility builds can still be missed if both key pieces fall outside `beam_shortlist_core=20` or if Keystones interact differently with late items than with the 2-item tournament seed (`ks_seed_items`).
2. **No Explicit Item Marginal Contribution & Interaction Panel (Section 14)**: `_evaluate_loadout` measures full builds, but users cannot yet run a dedicated controlled leave-one-out / 2-item synergy delta breakdown on an existing or optimized build.

### Priority 4: Missing Realistic Mode, Verification Confidence Metadata, and UI Surface
1. **Theoretical-Only Combat Assumptions (Section 12)**: No explicit **Realistic Mode** yet for skillshot hit probability (`%`), kiting/movement downtime, target escape windows, or CC interruption duration.
2. **False Precision Risk & Missing Per-Record Confidence Schema (Sections 16 & 18)**: `ChampionDefinition`, `ItemDefinition`, `RuneDefinition`, and `GenericChampionKitDefinition` only store optional `unverified_notes: list[str]` without structured `verification_status` (`verified`, `estimated`, `implemented_unverified`, `missing`), `last_verified_date`, or `confidence_level` surfaced in simulation outputs.
3. **Unexposed UI Controls**: `ui/app.py` does not yet expose custom Target Dummy fields for `enemy_heal_per_sec`, `enemy_shield_amount`, `enemy_shield_cooldown`, `refine_by_2_swap`, or Marginal Item Attribution / Verification Matrix views.

---

## 3. Prioritized Incremental Migration Plan (Preserving All Working Code)

Each phase preserves all existing APIs, UI workflows, and passing tests before starting the next:

- **Phase 1 (Current — Completed Here):** Codebase audit, gap prioritization against all 22 specification sections, and migration roadmap (`docs/architecture_audit.md`).
- **Phase 2: Unified Data Confidence Schema & Declarative Item/Rune/Kit Effect Layer**
  - Add structured verification/confidence metadata (`VerificationStatus`, `last_verified`, `confidence`) to champion, kit, item, and rune schemas (with backward-compatible defaults for existing JSONs).
  - Introduce declarative `EffectSpec` (`Trigger`, `DamageSourceKind`, `Cooldown`, `Stacking`, `Scaling`) + shared `ItemRuneProcEngine` reused across `yone`, `hwei`, and `generic` simulators (eliminating 3-way drift).
  - Audit and close multi-tick DoT / channel / shield / heal kits across priority champions (extending `mechanic_plugins.py` and `data/kits/*.json` multi-hit fields).
- **Phase 3: Unified Discrete-Event Simulator & Realistic vs Theoretical Modes**
  - Refactor timing around windup/recovery/cast/projectile travel + buff expiration/DoT ticks on `CombatEventQueue`, adding **Theoretical vs Realistic Mode** (`CombatModeSettings`: skillshot accuracy, downtime %, CC disruption) cleanly without mixing outputs.
- **Phase 4: Sequence Optimization, Marginal Attribution & Multi-Seed Search**
  - Add build-aware **Combat Sequence Search** (valid legal cast/weave rotation search over cooldown/resource state for burst & sustained windows).
  - Add dedicated **Marginal Item Contribution & 2-Item Synergy Attribution** analyzer (leave-one-out + pair delta).
  - Upgrade Keystone Tournament to test multiple build archetypes/seeds rather than a single 2-item seed.
- **Phase 5: Validation Laboratory & Confidence Reporting**
  - Expand Level 1–4 validation tests (`tests/`) and `practice_tool_benchmarks.json` with explicit `Relative Error = |Predicted - Observed| / Observed * 100` reporting and structured per-simulation `VerificationReport` summarizing verified vs estimated/unverified components.
- **Phase 6: Streamlit UI Integration**
  - Surface Enemy Heal/Shield Dummy sliders, Theoretical vs Realistic Mode toggle, Marginal Item Contribution chart/table, Combat Sequence comparison, and Simulation Confidence Matrix cleanly inside existing tabs without breaking workflows.
