# Wild Rift Damage & Stat Formulas

**Reference Patch:** Wild Rift Patch `7.3h` (verified against patch documentation on 2026-12-17)

---

## Phase 1: Mathematical Damage Engine

### 1. Damage Types

1. **Physical Damage (`PHYSICAL`)**: Mitigated by Armor.
2. **Magic Damage (`MAGICAL`)**: Mitigated by Magic Resistance (MR).
3. **True Damage (`TRUE`)**: Ignores Armor and Magic Resistance (`multiplier = 1.0`).

### 2. Resistance Reduction and Penetration Order

Applied identically for Armor (against physical damage) and Magic Resistance (against magic damage) in strict order:

1. **Flat Resistance Reduction**:
   $$R_1 = R_0 - \text{FlatReduction}$$
   - Can reduce resistance below `0`.
2. **Percentage Resistance Reduction**:
   - Combined multiplicatively across independent sources $r_i \in [0, 1]$:
     $$r_{\text{total}} = 1 - \prod_i (1 - r_i)$$
   - Applied **only if** $R_1 > 0$:
     $$R_2 = R_1 \cdot (1 - r_{\text{total}})$$
3. **Percentage Penetration**:
   - Combined multiplicatively across independent sources $p_i \in [0, 1]$:
     $$p_{\text{total}} = 1 - \prod_i (1 - p_i)$$
   - Applied **only if** $R_2 > 0$:
     $$R_3 = R_2 \cdot (1 - p_{\text{total}})$$
4. **Flat Penetration**:
   - In Wild Rift, flat armor penetration applies directly without PC-style level-scaled Lethality.
   - Cannot push resistance below `0` (and leaves already-negative resistance unchanged):
     $$R_{\text{eff}} = \begin{cases} \max(0, R_3 - \text{FlatPen}) & \text{if } R_3 > 0 \\ R_3 & \text{if } R_3 \le 0 \end{cases}$$

### 3. Resistance Damage Multiplier

$$\text{Multiplier}(R_{\text{eff}}) = \begin{cases} \dfrac{100}{100 + R_{\text{eff}}} & \text{if } R_{\text{eff}} \ge 0 \\ 2 - \dfrac{100}{100 - R_{\text{eff}}} & \text{if } R_{\text{eff}} < 0 \end{cases}$$

### 4. Critical Strike Multiplier

- **Base Critical Strike Multiplier**: `2.0` (200%) as of **Wild Rift Patch 7.3** (previously `1.75` in Patches 4.2–7.2).
- **Additive Bonus Crit Damage**: e.g. Infinity Edge adds `+0.30` in Patch 7.3 -> `2.30` (230%).
- **Multiplicative Crit Modifier**: Champion-specific scaling (default `1.0`).

$$M_{\text{crit}} = (\text{BaseCrit} + \text{BonusCrit}) \cdot \text{CritModifier}$$

---

## Phase 2: Champion & Item Stat Aggregation

### 1. Linear Per-Level Champion Growth (Levels 1–15)

Unlike PC League of Legends' curved growth formula (Levels 1–18), Wild Rift champion base stats scale **linearly** from Level 1 to Level 15:

$$\text{Stat}(L) = \text{Stat}(1) + \text{Growth} \cdot (L - 1), \quad L \in [1, 15]$$

### 2. Attack Speed Calculation (Patch 7.3+ Cap `3.0`)

$$\text{TotalAS} = \min\Big(\text{AS}_{\text{cap}}, \;\text{BaseAS} + \text{ASRatio} \cdot \big(\text{BaseBonusAS} + \text{ASGrowth} \cdot (L - 1) + \sum \text{BonusAS}_{\text{items,runes,buffs}}\big)\Big)$$

- Standard `AS_cap` is `3.0` attacks/sec (raised from `2.5` in Wild Rift Patch 7.3).

### 3. Ability Haste & Movement Speed

$$\text{CDR} = \frac{\text{AbilityHaste}}{100 + \text{AbilityHaste}}$$

$$\text{MoveSpeed}_{\text{raw}} = (\text{BaseMS} + \text{FlatMS}) \cdot (1 + \text{PctMS})$$

### 4. Build Validation Constraints

- Maximum **6** total items: at most **1** boots item and **5** non-boots items.
- Duplicate completed items are disallowed.
- Items sharing an `exclusive_group` (e.g., `armor_pen` for Mortal Reminder / Serylda's Grudge / Terminus / Black Cleaver; `lifeline` for Immortal Shieldbow) cannot be equipped together.
- Maximum **5** runes, with at most **1** keystone rune and no duplicate runes.

---

## Phase 3: Yone Passive & Abilities (`data/kits/yone.json`)

### 1. Passive — Way of the Hunter

- **Critical Chance Doubling & Excess AD Conversion (Patch 7.3)**:
  $$\text{Crit}_{\text{eff}} = \min(1.0,\; 2 \cdot \text{Crit}_{\text{raw}})$$
  $$\text{BonusAD}_{\text{excess}} = \max(0.0,\; 2 \cdot \text{Crit}_{\text{raw}} - 1.0) \times 100 \times 0.5$$
- **Critical Strike Damage Penalty (Patch 7.3)**: Basic attacks and **Mortal Steel (Q)** deal `90%` of normal critical strike damage (`crit_damage_modifier = 0.90`):
  - Without Infinity Edge: $2.0 \times 0.90 = 1.80$ (`180%`)
  - With Infinity Edge: $(2.0 + 0.30) \times 0.90 = 2.07$ (`207%`)
- **Steel and Spirit**: Every 2nd basic attack splits its base AD damage into `50%` Physical and `50%` Magic damage (both parts scale with critical strike).

### 2. Q — Mortal Steel

- **Damage**: Base damage (`30 / 50 / 70 / 90`) does **not** critically strike; only the `100% Total AD` ratio critically strikes:
  $$\text{Raw}_{\text{Q}} = \text{Base}_r + \text{AD}_{\text{total}} \cdot M_{\text{crit, Yone}}$$
- **On-Hit**: Applies on-hit effects (BotRK `9%` current HP, Wit's End `40` magic, Terminus `30` magic, Brutal `6 + 8% bonus AD`) to the first target hit.
- **Cooldown**: Scales linearly from `4.0s` down to `1.33s` at `111.11%` bonus attack speed (excluding Yone's Level-1 `0.28` base bonus AS offset):
  $$\text{CD}_{\text{Q}} = \max\big(1.33,\; 4.0 \cdot (1 - 0.60 \cdot \text{BonusAS}_{\text{Q}})\big)$$

### 3. W — Spirit Cleave

- **Damage (Patch 7.3)**: Split `50%` Physical and `50%` Magic:
  $$\text{Raw}_{\text{W}} = \text{Base}_r + \text{TargetMaxHP} \cdot \text{Ratio}_r, \quad \text{Base} = [20, 35, 50, 65], \;\text{Ratio} = [9\%, 10\%, 11\%, 12\%]$$

### 4. E — Soul Unbound

- **Echo True Damage**: Repeats `[27.5%, 30%, 32.5%, 35%]` of accumulated **post-mitigation** damage dealt during Spirit Form as True Damage (ignoring resistances).

### 5. R — Fate Sealed

- **Damage**: Split `50%` Physical and `50%` Magic:
  $$\text{Raw}_{\text{R}} = \text{Base}_r + 0.60 \cdot \text{AD}_{\text{total}}, \quad \text{Base} = [200, 375, 550]$$

---

## Phase 4: Chronological Combo Simulator

- **Timeline & Intervals**: Basic attacks advance time by `1 / TotalAS`; Q advances by `q_cast_time`; W (`0.40s`), R (`0.75s`), and E cast (`0.25s`) use configurable cast-time defaults. In `simulate_timed_yone_fight`, separate `next_aa_at`, `q_ready_at`, and `w_ready_at` timers track basic-attack cadence so casting Q/W/R pushes back the next auto rather than granting instant phantom autos.
- **Energized Charge Rate (Patch 7.3b)**: Energized stacks advance by `7` per basic attack plus `12 * dt` movement charging per elapsed second, capping and firing at `100`.
- **Pre-Stacked Scaling Items (`assume_stacked_items=True`)**: Completed Yun Tal Wildarrows (`+25%` Crit), Manamune / Muramana (`+700` Mana -> `+10.5` AD shock scaling), Rod of Ages (`+250` HP, `+250` Mana, `+40` AP), and Mejai's (`+70` AP) default to stacked mid/late-game values (toggleable).
- **Sequential Target HP**: Target current HP updates after every event so current-HP procs (e.g., BotRK `9%` current HP) and low-HP thresholds (e.g., Coup de Grace `< 40%` HP) evaluate against real post-hit HP.
- **Soul Unbound (E) Window**: Tracks post-mitigation damage while Spirit Form is active (`include_e_item_rune_damage` controls whether item/rune procs are stored) and detonates either on `E_RECAST` or automatically at `e_start + 5.0s`.
- **Dynamic Stacking**: Tracks per-hit stacks for Conqueror (`2..6` AD/lvl), Lethal Tempo (`+8%` AS/stack + 6-stack adaptive bullet), Phantom Dancer (`+6%` AS/stack), Black Cleaver (`+6%` armor shred/stack), and Terminus (alternating Light/Dark stacks).

---

## Phase 5: Automatic Item Build Optimizer

- **Objectives**:
  - `total_damage`: Maximize total combo damage.
  - `dps`: Maximize combo DPS (`total_damage / duration_seconds`).
  - `gold_efficiency`: Maximize `(total_damage / total_gold_cost) * 1000`.
  - `burst_ttk`: Prioritize killing the target (`target_killed`) with minimum `time_to_kill`, breaking ties by highest `total_damage`.
- **Survivability & EHP (`compute_build_ehp`)**:
  - Computes effective HP with Shieldbow / Sterak's / Maw / Bloodthirster Ichorshield / Rookern / Tier-3 boots shields, Plated Steelcaps (`-10%` physical) & Mercury's Treads (`-12%` magic), Death's Dance Cauterize stagger (`×1.15`), and fight-window lifesteal/omnivamp/Conqueror sustain capped at `60%` max HP.
- **Constraints & Synergy-Bucketed Search**:
  - Enforces Wild Rift build constraints (`<= 1` boots, `<= 5` non-boots, unique item IDs, `exclusive_group` mutual exclusion, `max_gold` budget, `min_effective_crit_chance`, `fixed_item_ids`, `excluded_item_ids`).
  - Supports exact pruned backtracking (`beam_width=None`), synergy-bucketed staged beam search (with 1-item solo + synergy shortlist pre-filtering `beam_shortlist_core` / `beam_shortlist_boots`, canonical `eval_cache`, `collect_events=False` during search + top-K event hydration, and 1-swap local search refinement), multi-target `WeightedTarget` aggregation, and level-scaled progression targets (`scale_target_by_level=True` from `0.35x` to `1.00x`).
- **Strongest Champion Leaderboard (`rank_strongest_champions`)**:
  - Evaluates all **144** champions (hand-verified `yone` and `hwei` + 142 official Tencent Wild Rift v7.3 / Data Dragon `GenericChampionKitDefinition` kits) with role & AD/AP-scaling-matched candidate item/rune pools (`kit_prefers_ap`) and ranks champions by `burst_ttk` (Fastest Kill), `total_damage`, or `dps`.
  - Automatically imported champion kits (`data/kits/*.json`, excluding `yone` and `hwei`) preserve raw source provenance in `sources` and parser disclaimers in `unverified_notes` for complex multi-form/stacking mechanics.

---

## Unverified Mechanics (Flagged for Practice Tool Verification)

- **Floating combat text rounding**: Exact in-game display rounding vs. internal HP float precision.
- **True damage amplification**: Per-rune and per-item exceptions (`apply_modifiers_to_true_damage` defaults to `False`).
- **Yone Level 1–15 MR / Armor growth**: Secondary wikis disagree slightly on base MR (`36` vs `38`) and Armor growth (`4.3` vs `4.4`); flagged in `data/champions/yone.json`.
- **Movement speed soft caps**: Wild Rift movement speed soft-cap thresholds above 415/490 MS are unverified in-game; Phase 2 computes raw linear MS before soft caps.
- **Lethal Tempo & Giant Slayer intermediate curves**: Exact per-level curve for Lethal Tempo Patch 7.3b bullet damage (9–30 melee) and Giant Slayer's intermediate curve up to 12% at 1500 bonus HP are marked unverified until Practice Tool testing.
- **Yone Q cast time & W cooldown AS scaling**: Exact intermediate Q cast-time slope (`0.40s -> 0.133s`) and whether W cooldown (`14s`) scales with bonus attack speed in Patch `7.3h` are marked unverified in `data/kits/yone.json`.
- **Yone W shield & E item/rune echo storage**: Exact Patch `7.3h` W shield values and whether E (`Soul Unbound`) stores item/rune on-hit damage alongside attacks/abilities require Practice Tool verification.
