# Architecture

Current state as of Milestone 3 (2026-12-19). For the original Phase 1–6 design notes, see `architecture_audit.md` (a historical record; some of its claims are outdated).

## Layers

```
data/ (JSON, patch-stamped)
  champions/  kits/  items/  runes/  metadata.json
  verification/  practice_tool_benchmarks.json, kit_quality_report.json (generated)
  raw/tencent_lrlib/<version>/   committed raw API snapshot (source of every imported kit)
  kit_overrides.json             cited field-level manual corrections applied on import
  profiles/champion_classifications.json   manual champion classifications (status, rationale, evidence)
  localization/en_us.json        generated English display text per stable id (status, source, Chinese original)
  patches/manifest.json, <patch>.json   baselines (effective patch + evidence) and per-patch overlays with provenance
  mechanics/parameters.json      patch-sensitive mechanic constants (read via patching.mechanic_param)
  draft/champion_traits.json, heuristics.json   M4 draft traits (generated) and assumed heuristic weights
  raw/wildrift_site/<locale>/<date>/   official English champion/ability text snapshot (immutable)
  history/<patch>/<timestamp>/   local safety copies made by the importer (git-ignored)

src/wr_damage_lab/
  engine/        Pure math. No game-data imports. Mitigation, penetration, crit, sustain, effect specs.
  models/        Pydantic models + stat aggregation + provenance (VerificationStatus, ConfidenceLevel).
  data_loader/   JSON -> models; patch consistency checks.
  data_quality/  NEW (M1). Deterministic audits of game data. Currently: kit audit.
  importers/     NEW (M2). Pure parsers from official API data to kit data (tooltip clauses, mana costs).
                 Used by scripts/import_wr_champions.py; no network, no file access.
  champions/     Yone/Hwei dedicated calculators; GenericChampionCalculator; mechanic plugins
                 (42 registered); bespoke stat overrides; CombatStyle + damage-profile classifiers
                 (rules in code, champion-specific exceptions read from profiles.data).
  profiles/      NEW (M3). `profiles.data`: classification data schema + loader (no champions import).
                 `profiles.service`: ChampionProfileService / ChampionProfile, the shared answer to
                 "what kind of champion is this?" for the build optimizer and matchup/draft analysis.
  simulator/     yone_simulator, hwei_simulator, generic_simulator (event queue), timing, Monte Carlo.
  optimizer/     optimize_champion_build (in yone_optimizer.py), rune optimization, Pareto,
                 team-comp item weighting, sequence search, attribution, leaderboard.
  ui/draft_tab.py, ui/draft_helpers.py   NEW (M4.1). "Draft Optimizer" tab (st.fragment) and pure helpers
                 (validation, memoised engine call, tie ranks, dimension points, comparison, explanations).
                 The engine in draft/ stays the only scoring/search implementation.
  draft/next_pick.py  NEW (M4.3). Best next pick: DraftState (unknown enemy positions, pool, phase) ->
                 team value (composition + beam-search completion), lane counter (confirmed laner only),
                 strategic counter (D-021 response dimensions), early flexibility / blind-pick safety ->
                 weighted geometric mean; explanations, evidence coverage, confidence (D-022).
  draft/lane.py  NEW (M4.2). Lane counter-pick engine: simulator trade snapshots, range, sustain, threat,
                 escape and named counter rules -> heuristic lane assessment (0-100, 50 = even; never a win rate),
                 lane-specific weights in data/draft/lane_heuristics.json (D-020). UI: ui/lane_tab.py + lane_helpers.py.
  draft/abilities.py  NEW (M4.2). Ability-level trait records: keyword-derived (zh + en official text) resolved
                 against reviewed records (data/draft/ability_reviews, quoted evidence, validator); champion
                 summaries are computed from them (D-019). Report: scripts/report_trait_review.py.
  draft/         NEW (M4). Draft engine v0: traits (official positions/ratings, derived tooltip CC, profile
                 damage split and style) -> composition analysis -> heuristic composition score (0-100, never a
                 win probability) -> candidate generation, exhaustive and beam search, benchmark. Uses data_loader,
                 profiles and localization; nothing imports it except the CLI.
  patching/      NEW. Versioned patch overlays: baseline records + data/patches -> effective data at a target
                 patch (forward or reverse, previous-value checked), field-level provenance, mechanic constants.
                 Imports no game-mechanics package; used by data_loader (all champion/kit/item/rune loading).
  localization/  NEW. English display text keyed by stable ids (champions, abilities, items, runes).
                 Pure data + display helpers; imports no game-mechanics package. Used by the UI, CLI,
                 simulator event descriptions and ChampionProfile.display_name/display_title.
  database/      SQLite saved builds / history.
  cli.py, ui/    `wr-lab` CLI and Streamlit app (the only layer importing streamlit/plotly).
```

## Dependency rules

- `engine` depends on nothing in the project.
- `models` depends on `engine`. `models.provenance` imports `data_quality` **lazily**, inside a function, to avoid a cycle.
- `data_quality` depends only on `models.provenance` enums and reads data through attribute access (duck typing). It never mutates data.
- `ui` is the only package allowed to import Streamlit/Plotly. Core tests must not import `ui.charts` at module level.
- `profiles.data` must not import `champions` (the classifiers import it). `profiles.service` imports `champions`; `wr_damage_lab.profiles` exports the service lazily to keep that one-way.
- Champion-specific *mechanics* (formulas, stacking, conversions in combat) belong in `champions/mechanic_plugins.py` and kit data, never in profile classifications.
- `localization` is display-only. Calculations, references and stored configurations use internal ids (`ahri`, `ahri.q`, `infinity_edge`, `conqueror`) and never display names. Kit data keeps the Chinese tooltip as its mechanics source.

## Champion Profile Service (M3)

```
data/profiles/champion_classifications.json ──> profiles.data (validated, cached)
                                                     │
        kits (data/kits, dedicated kits) ──┐         ▼
                                           ├──> champions.classify_combat_style / classify_kit_damage_profile
                                           │         │   (generic rules + data-driven exceptions)
                                           ▼         ▼
                                  profiles.service.ChampionProfileService ──> ChampionProfile
                                           │                                   (every field: value + status)
              ┌────────────────────────────┴───────────────────────────┐
   Build optimizer                                          Matchup / draft analysis
   yone_optimizer (AP preference, boots style)              team_comp.analyze_enemy_champion / _team
   leaderboard (AP preference, style pools)                 (archetype, damage split, CC, heavy
   champion_context (style, crit_conversion)                 healing/shielding, enemy loadout style)
                                                            M4 draft engine v0 (wr_damage_lab.draft)
```

Each `ChampionProfile` field is a `ProfileValue(value, status, rationale, source, evidence)`. `status` is one of:

- `verified`: checked against the game or an official source (none yet).
- `assumed`: a manual classification from the data file.
- `derived`: computed from kit data by a documented rule.
- `unknown`: not assessed. Flag consumers treat unknown as false, which is the pre-M3 behaviour.

A new champion or patch needs no code change. Every derived field comes from the kit, manual classifications default to `unknown`, and the combat style falls back to the archetype rule. The data file records `patch_version` and a per-assignment `last_reviewed_patch`.

## Confidence reporting flow

Every simulation calls `assess_simulation_verification(...)`. Since M1 its report has six components:

1. Champion base stats
2. Passive & ability mechanics (dedicated / plugin / data-driven)
3. **Ability kit data quality**, from `data_quality.cached_kit_audit`: LOW if the audit finds any error-level defect
4. Item statistics & procs
5. Rune effects
6. Combat mode assumptions

The overall confidence is the minimum across components, so a kit with known import errors can no longer be reported as MEDIUM or HIGH. The leaderboard shows the same audit result as `data_confidence`.

## Planned subsystems (not yet built)

- `wr_damage_lab.draft`: Draft & Matchup Intelligence Engine. It consumes profiles and, later, matchup statistics through interfaces, and stays independently testable from the build optimizer.
- `wr_damage_lab.stats_store`: provenance-tracked matchup/synergy statistics (source, date, patch, rank, region, sample size).
