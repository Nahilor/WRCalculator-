# Known Issues

Last updated: 2026-12-19 (end of Milestone 2). Severity: **High** distorts results, **Medium** limits accuracy or coverage, **Low** is cosmetic or tooling.

## Data

| # | Severity | Issue | Status |
|---|---|---|---|
| D1 | High | Imported kits modelled at most **one damage component per ability**. | **Mostly fixed (M2).** Clause-level parser (DECISIONS D-006): 517 summed components plus 174 parsed `conditional_components`. `mixed_damage_types_collapsed` 24 → 4 (cited conditional overrides, D-011). Remaining: K'Santé W (10–80% bonus true by channel time) and Smolder Q/W/E (stack-scaled "&Smolder&" parts). |
| D2 | High | The old importer typed a whole ability as `true` whenever true damage appeared in the tooltip (Ahri Q). | **Fixed (M2).** Each component takes the type of its own clause. The M1 "first-mentioned type" rule was itself wrong for e.g. Pantheon R and was replaced. |
| D3 | High | Ability slots describe damage but model none (`damage_described_no_component`). | 14 → 7 (5 of them errors). Corki P and Amumu P are now plugins. Amumu P stays a *warning*, because its tooltip mentions magic damage only as the trigger. The remaining errors cannot be resolved from available sources; see "Unresolved error-level findings" below. |
| D4 | Medium | Imported abilities had mana cost 0; the simulator substituted 65/100. | **Fixed (M2, D-005).** Per-rank MP costs from the API for 464 abilities. `mana_cost_missing` went from 119 to 0. |
| D5 | Medium | Components with base damage but no scaling ratio (`no_scaling_ratio`). | 31 → 26. Many are tooltips that write "(40+45%)" without naming the stat. The parser does not guess AP vs AD. |
| D6 | Medium | Cast times are a constant 0.25 s placeholder in all imported kits. | Open (info). The API has no cast-time field. |
| D7 | Medium | Champion base attack speed comes from PC Data Dragon, not Wild Rift. | Documented; unverified. |
| D8 | Medium | Items and runes have no per-record source or collection date. | Open. Official item (186) and rune (55) lists are now preserved in the raw snapshot (`equip/equip.js`, `rune/rune.js`) but not yet compared with or used for `data/items` / `data/runes`. |
| D9 | Medium | Most mechanic plugins and `bespoke_mechanics.py` contain constants with no cited source, for example Sett's Grit pool `240 + 18·level`, Camille's Q2 true-damage share, Xayah's feather falloff (0.55) and Veigar's "~140 AP". **Kalista E plugin uses 14/22/30/38 + 30% AD per extra spear, but the WR tooltip says 12/22/32/42 + 36% AD.** Only the Corki and Amumu plugins (M2) take every constant from their WR tooltip, but each still rests on one stated interpretation. Corki: the 16% applies to the attack's *mitigated physical damage after item procs*, so on-hit procs other than Spellblade are also counted. Amumu: 10% of *mitigated* magic damage taken; allies' damage is not modelled. | Open. Plugins are reported as `calibrated_plugin`, which overstates certainty for every plugin except Corki and Amumu. |
| D10 | Medium | Plugins re-adding damage the kit already deals for the same slot. | **Fixed (M2).** Confirmed and fixed for Sett W (base counted twice), Xayah E (first feather twice) and Camille Q (Q2 applied to the Q1 attack). Tests: `tests/champions/test_plugin_kit_overlap.py`. A scan of all `before/after_ability` hooks found no other additive overlap: the Varus, Katarina, Lux and Kalista hooks add separate effects. |
| D11 | Low | Imported ability names are Chinese (710 info findings). | **Fixed for display (localization layer, DECISIONS D-014).** All 720 abilities have official English names and descriptions. Kit data keeps the Chinese tooltip as its mechanics source, so the kit audit still reports the info finding. |
| D17 | Medium | **No official English item or rune data exists** (Tencent is Chinese-only; the Riot WR site has no item/rune pages). English item/rune names come from hand-entered project records. 64 items and 31 runes are linked to official Tencent ids by a documented one-to-one rule (`matched_unverified`). 122 official item records and 24 official rune records have no English text (`missing`, Chinese shown). 39 project items and 22 project runes are not linked to any official record. | Open. Needs a reviewed mapping (or a future official English source). |
| D18 | Medium | Hand-entered item data disagrees with the official Tencent records where they could be compared. Matched items: Infinity Edge 3500 vs 3400 gold, Blade of the Ruined King 3000 vs 3100. Unmatched examples: Berserker's Greaves attack speed 30% vs 35%. The stat comparison cannot see ability haste (Tencent has no field for it). | Open (extends D8). Item data should be rebuilt from `equip.js` with sources. |
| D19 | Low | Ability slot order is not labelled by either official source. It is cross-checked on the 186 of 720 slots where both texts name a damage type; 185 agree. The one disagreement, Corki's passive (EN "magic damage", ZH "true damage"), is a content difference between the official sources and is recorded on the entry. | Open (partial verification). |
| D20 | Low | The official English site is not patch-stamped. The snapshot records its fetch date, so English text could lag or lead Tencent patch 7.3. | Documented. Re-fetch together with the Tencent snapshot each patch. |
| D12 | High | The "Practice Tool" benchmarks are **formula-derived**, not in-game observations; there is **no** validation against real Wild Rift numbers. | Open. Needs real measurements. |
| D13 | High | **The official API may disagree with itself.** For 116 abilities in 82 kits, the base damage in the tooltip text differs from the `基础伤害` field of the same response (e.g. Lux Q 60/120/180/240 vs 70/130/190/250). At max rank the tooltip is higher in 60 cases and lower in 53, so there is no systematic offset. Some cases are not real contradictions: the two numbers measure different things (Amumu W tooltip 1.2% max HP vs field 20 flat). Which value matches live 7.3 is unknown. | Open. The tooltip value is used (as before M2) and each difference is written into the kit's `unverified_notes`. Resolving it needs in-game measurements of a sample. The API alone cannot settle it. |
| D14 | Medium | Damage from the passive part of an active ability was wrongly dealt on every cast before M2. Since M2 it is recorded as `passive_effect` and **not dealt by the kit**. 18 clauses in 16 champions are affected. 7 of these champions have a mechanic plugin (Ekko, Jax, Kalista, Kayle, Tristana, Varus, Vayne), but whether each plugin models exactly that passive has not been checked clause by clause. **9 have no plugin, so that damage is now not modelled at all:** Blitzcrank R, Gnar W, Kennen W, Norra Q, Rammus W, Thresh E, Twisted Fate E (every-4th-attack bonus), Viego Q, Zoe W. These champions' damage is therefore under-estimated, not over-estimated. | Open. Needs an on-hit / every-N-attacks mechanism for active slots, or per-champion plugins. |
| D16 | Medium | `conditional_components` (174 parsed + 7 cited overrides = 181) are recorded but **never dealt**. Examples: Rek'Sai E at full Fury, Vel'Koz R on a Researched target, Shyvana E Inferno, Pyke R above the execute threshold, Sett W off-centre, Gwen Q centre. Simulated damage is therefore a lower bound for these champions, and the leaderboard does not see situational upside. Off-centre Sett W and above-threshold Pyke R are *alternatives* to summed parts, not additions, so a toggle must replace rather than add. | Open. Needs a scenario toggle per condition. |
| D15 | Low | "%-of-% per stat" scalings such as Fiora passive "4%（4%+0.055%额外攻击力）" are read as tiny AD ratios (0.0006). | Open (inherited from the old importer). |

Full per-champion detail: `docs/KIT_DATA_QUALITY.md` and `data/verification/kit_quality_report.json`.

### Unresolved error-level findings (end of M2: 9)

Each item was checked against the tooltip text and the structured `variType/variValue` fields in `data/raw/tencent_lrlib/7.3`. None of them can be modelled without information the official source does not contain. The audit keeps them as errors on purpose.

| Champion · slot | Finding | Evidence | What would resolve it |
|---|---|---|---|
| Smolder Q, W, E, passive (4) | magic part missing | The API tooltip contains an **unrendered template placeholder**: "附加30% `&Smolder&` 的魔法伤害", "(5+1.54% `&Smolder&`)". The stat it stands for (probably stacks) is missing from the text, and the `vari` fields only hold cd, MP and the physical bases. It is the only hero file with this placeholder. | A rendered tooltip or an official patch note stating the formula, plus a stack count chosen as a scenario input. |
| Kayn passive | no component | "额外52%魔法伤害（随等级成长）": a single value, said to scale with level, with no per-level table (`vari` is empty). It also only applies in Shadow Assassin form after transforming. | Per-level values from an official source, plus a form scenario. |
| Aurelion Sol passive | no component | "额外0%（3%星尘层数）目标最大生命值": rendered at 0 stacks. The unit of "3%星尘层数" (per stack or per 100?) is not stated, and `vari` is empty. | Confirmation of the unit, plus a stack count chosen as a scenario input. |
| Yunara passive | no component | "暴击额外造成8%魔法伤害（8%每100法术强度）": the tooltip does not say what the 8% is a percentage of, and `vari` is empty. | An official statement of the base. |
| K'Santé W | true part missing | "全盛姿态…造成额外10% ~ 80%真实伤害（伤害随蓄力时间增加）": R-form only, given as a percentage of unstated damage, and depending on channel time. | The base of the percentage, plus form and channel-time scenario inputs. |
| Mel W | no component | Reflects 40/45/50/55% of an **enemy's** projectile damage. That amount depends on the opponent's kit, which a single dummy target cannot provide. | A matchup simulator (out of scope for the damage lab). |


## Code

| # | Severity | Issue |
|---|---|---|
| C1 | Medium | Three simulators duplicate parts of item/rune proc handling (Yone, Hwei, generic). |
| C2 | Low | `optimizer/yone_optimizer.py` holds the general optimizer for all champions (misleading name, 2.4k lines). |
| C3 | Low | `ui/app.py` (2.7k lines) and `ui/helpers.py` (1.5k lines) are monolithic. |
| C4 | Medium | Champion tags (heavy heal / heavy shield) were hard-coded sets in `optimizer/team_comp.py`. **Fixed (M3):** they are now classification data read through `ChampionProfileService`, along with the combat-style overrides, AP/tank exceptions and crit-conversion set (DECISIONS D-013). |
| C7 | Medium | Every manual classification is `assumed` and none is `verified`. Tooltip evidence shows each heavy-heal/shield champion *does* heal or shield, but "heavy" is a judgement. 53 champions whose kits mention healing and 29 whose kits mention shields are not tagged (e.g. Ahri, Camille's healing); the tags were never assessed for them (status `unknown`). | Open. Needs a defined threshold (e.g. healing per 5 s at level 15) or reviewed per-champion decisions. |
| C8 | Medium | 140 combat-style assignments carry only a group rationale (playstyle judgement). 38 of them disagree with the kit's archetype rule, and 4 champions (Fiddlesticks, Janna, Rek'Sai, Sylas) have no manual style and use the rule. | Open. |
| C9 | Low | Still in code as assumptions: enemy gear by archetype (`team_comp._ARCHETYPE_ENEMY_GEAR`), preset enemy comps, enemy item loadouts by style, and the Yone/Hwei damage splits and profiles (dedicated kits). These are archetype- or kit-level, not per-champion classifications. | Open. |
| C10 | Medium | The optimizer can produce questionable builds, e.g. Leona (tank support) gets an AD lethality build under TOTAL_DAMAGE against the sample comp. M3 deliberately preserved this (regression baseline). | Open (optimizer quality, not profile data). |
| C5 | Medium | The leaderboard ranks champions whose kits have known errors. Since M1 it shows `data_confidence` and warns, but rankings for LOW-confidence champions are not reliable. |
| C6 | Low | `ui/helpers.py` held a second, byte-identical copy of 8 helper functions (from commit `e8f5409`). **Fixed** at the start of M2 by removing the copy. |

## Environment

| # | Severity | Issue |
|---|---|---|
| E1 | Low | Fetching needs live access to `game.gtimg.cn` and `ddragon.leagueoflegends.com`. **Since M2** the build step runs offline from the committed raw snapshot, and CI can check reproducibility. |
| E2 | Low | UI tests need `streamlit` + `plotly`. They skip cleanly when those are absent; the core suite runs without them. |
