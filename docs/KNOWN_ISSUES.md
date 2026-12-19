# Known Issues

Last updated: 2026-12-19 (Milestone 2 in progress). Severity: **High** distorts results, **Medium** limits accuracy or coverage, **Low** is cosmetic or tooling.

## Data

| # | Severity | Issue | Status |
|---|---|---|---|
| D1 | High | Imported kits modelled at most **one damage component per ability**. | **Mostly fixed (M2).** Clause-level parser (DECISIONS D-006): 517 summed components plus 172 recorded `conditional_components`. `mixed_damage_types_collapsed` 24 → 4 (cited conditional overrides, D-011). Remaining: K'Santé W (10–80% bonus true by channel time) and Smolder Q/W/E (stack-scaled "&Smolder&" parts). |
| D2 | High | The old importer typed a whole ability as `true` whenever true damage appeared in the tooltip (Ahri Q). | **Fixed (M2).** Each component takes the type of its own clause. The M1 "first-mentioned type" rule was itself wrong for e.g. Pantheon R and was replaced. |
| D3 | High | Ability slots describe damage but model none (`damage_described_no_component`). | 14 → 8. Remaining are percent-of-damage riders or stack/level-scaled effects with no flat number: Amumu P, Aurelion Sol P, Corki P, Kayn P, Mel W (reflect), Smolder P, Yunara P. They need plugins. |
| D4 | Medium | Imported abilities had mana cost 0; the simulator substituted 65/100. | **Fixed (M2, D-005).** Per-rank MP costs from the API for 464 abilities. `mana_cost_missing` went from 119 to 0. |
| D5 | Medium | Components with base damage but no scaling ratio (`no_scaling_ratio`). | 31 → 26. Many are tooltips that write "(40+45%)" without naming the stat. The parser does not guess AP vs AD. |
| D6 | Medium | Cast times are a constant 0.25 s placeholder in all imported kits. | Open (info). The API has no cast-time field. |
| D7 | Medium | Champion base attack speed comes from PC Data Dragon, not Wild Rift. | Documented; unverified. |
| D8 | Medium | Items and runes have no per-record source or collection date. | Open. Official item (186) and rune (55) lists are now preserved in the raw snapshot (`equip/equip.js`, `rune/rune.js`) but not yet compared with or used for `data/items` / `data/runes`. |
| D9 | Medium | Mechanic plugins and `bespoke_mechanics.py` contain assumed constants with no cited source (e.g. Sett Grit pool `240 + 18·level`, Camille Q2 damage, Xayah feather falloff, Veigar "~140 AP"). **Kalista E plugin uses 14/22/30/38 + 30% AD per extra spear, but the WR tooltip says 12/22/32/42 + 36% AD.** | Open. Plugins are reported as `calibrated_plugin`, which overstates certainty. |
| D10 | Medium | Plugins re-adding damage the kit already deals for the same slot. | **Fixed (M2).** Confirmed and fixed for Sett W (base counted twice), Xayah E (first feather twice) and Camille Q (Q2 applied to the Q1 attack). Tests: `tests/champions/test_plugin_kit_overlap.py`. A scan of all `before/after_ability` hooks found no other additive overlap: the Varus, Katarina, Lux and Kalista hooks add separate effects. |
| D11 | Low | Imported ability names are Chinese (710 info findings). | Open. |
| D12 | High | The "Practice Tool" benchmarks are **formula-derived**, not in-game observations; there is **no** validation against real Wild Rift numbers. | Open. Needs real measurements. |
| D13 | High | **The official API disagrees with itself.** In 82 kits, the tooltip text's base damage differs from the same response's `基础伤害` field (e.g. Lux Q 60/120/180/240 vs 70/130/190/250). Which matches live 7.3 is unknown. | Open. The tooltip value is kept (as before) and the conflict is written into the kit's `unverified_notes`. Needs in-game measurement of a sample to learn which source is current. |
| D14 | Medium | Damage from the passive part of an active ability (Twisted Fate E every-4th-attack, Rammus W on-hit; Varus/Ekko/Zoe/Kalista W) used to be dealt on cast. Since M2 it is recorded as `passive_effect` and not dealt. TF and Rammus have no plugin to model it as on-hit damage. | Open. Needs a data-driven on-hit/every-N-attacks mechanism for active slots. |
| D16 | Medium | Conditional / alternate-form components (Rek'Sai E full Fury, Vel'Koz R Researched, Shyvana E Inferno, Pyke R non-execute, Sett W off-centre, Gwen Q centre) are recorded but never dealt. There is no scenario toggle to use them. | Open. |
| D15 | Low | "%-of-% per stat" scalings such as Fiora passive "4%（4%+0.055%额外攻击力）" are read as tiny AD ratios (0.0006). | Open (inherited from the old importer). |

Full per-champion detail: `docs/KIT_DATA_QUALITY.md` and `data/verification/kit_quality_report.json`.

## Code

| # | Severity | Issue |
|---|---|---|
| C1 | Medium | Three simulators duplicate parts of item/rune proc handling (Yone, Hwei, generic). |
| C2 | Low | `optimizer/yone_optimizer.py` holds the general optimizer for all champions (misleading name, 2.4k lines). |
| C3 | Low | `ui/app.py` (2.7k lines) and `ui/helpers.py` (1.5k lines) are monolithic. |
| C4 | Medium | Champion tags (heavy heal / heavy shield) are hard-coded sets in `optimizer/team_comp.py`. They should be profile data. |
| C5 | Medium | The leaderboard ranks champions whose kits have known errors. Since M1 it shows `data_confidence` and warns, but rankings for LOW-confidence champions are not reliable. |
| C6 | Low | `ui/helpers.py` held a second, byte-identical copy of 8 helper functions (from commit `e8f5409`). **Fixed** at the start of M2 by removing the copy. |

## Environment

| # | Severity | Issue |
|---|---|---|
| E1 | Low | Fetching needs live access to `game.gtimg.cn` and `ddragon.leagueoflegends.com`. **Since M2** the build step runs offline from the committed raw snapshot, and CI can check reproducibility. |
| E2 | Low | UI tests need `streamlit` + `plotly`. They skip cleanly when those are absent; the core suite runs without them. |
