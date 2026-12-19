"""Phase 4: Chronological combo & timed-fight simulator for Yone in Wild Rift."""

from collections.abc import Sequence
import random

from pydantic import BaseModel, Field

from wr_damage_lab.champions import (
    TargetProfile,
    YoneCalculator,
    YoneKitDefinition,
    YoneSkillRanks,
)
from wr_damage_lab.engine import (
    CritMode,
    DamageModifiers,
    DamageType,
    EnemyDefenseTracker,
    MixedDamageResult,
    calculate_damage,
    calculate_heal_amount,
    calculate_shield_amount,
    calculate_vamp_healing,
)
from wr_damage_lab.patching import mechanic_param
from wr_damage_lab.models import (
    ChampionDefinition,
    ItemDefinition,
    RuneDefinition,
    StatBlock,
    aggregate_champion_stats,
    assess_simulation_verification,
)
from wr_damage_lab.simulator.models import (
    CombatMode,
    ComboActionType,
    ComboSimulationResult,
    ComboStep,
    DamageBreakdownTotals,
    DamageEvent,
    RealisticModeProfile,
)
from wr_damage_lab.simulator.timing import (
    RealisticCombatTracker,
    ability_is_skillshot,
    compute_ability_timing,
    compute_attack_timing,
)


class SimulationOptions(BaseModel):
    """Configuration options controlling combat stacking, runes, and timing."""

    crit_mode: CritMode = CritMode.EXPECTED
    dynamic_stacking: bool = True
    assume_stacked_items: bool = True
    alacrity_stacks: int = Field(default=10, ge=0, le=10)
    eyeball_stacks: int = Field(default=10, ge=0, le=10)
    game_minutes: float = Field(default=12.0, ge=0.0)
    attacker_hp_pct: float = Field(default=1.0, gt=0.0, le=1.0)
    attack_speed_cap: float = Field(default=3.0, gt=0.0)
    base_crit_multiplier: float = Field(default=2.0, ge=1.0)
    w_cast_time: float = Field(default=0.40, ge=0.0)
    r_cast_time: float = Field(default=0.75, ge=0.0)
    e_cast_time: float = Field(default=0.25, ge=0.0)
    energized_stacks_per_aa: int = Field(default=7, ge=0, le=100)
    energized_movement_per_second: float = Field(default=12.0, ge=0.0)
    include_e_item_rune_damage: bool | None = None
    hwei_qw_empowered: bool = True
    hwei_qe_lava_seconds: float = Field(default=1.5, ge=0.0, le=2.5)
    spell_cast_time: float = Field(default=0.25, ge=0.0)
    champion_stacks: int | None = Field(default=None, ge=0)
    enemy_attack_dps: float = Field(default=0.0, ge=0.0)
    track_mana_budget: bool = False
    crit_rng_seed: int | None = None
    combat_mode: CombatMode = CombatMode.THEORETICAL
    realistic_profile: RealisticModeProfile | None = None
    model_windup_and_projectile: bool = False
    attack_windup_ratio: float | None = Field(default=None, ge=0.10, le=0.50)


def resolve_stochastic_crit_mode(
    crit_mode: CritMode,
    crit_chance: float,
    rng: random.Random | None,
) -> CritMode:
    """Resolve CritMode.EXPECTED into a Bernoulli crit roll when Monte Carlo RNG is enabled."""
    if rng is None or crit_mode != CritMode.EXPECTED:
        return crit_mode
    clamped = min(1.0, max(0.0, crit_chance))
    return CritMode.GUARANTEED if rng.random() < clamped else CritMode.NONE


_COMBO_ALIASES: dict[str, ComboActionType] = {
    "e": ComboActionType.E_START,
    "e_start": ComboActionType.E_START,
    "e1": ComboActionType.E_START,
    "aa": ComboActionType.AA,
    "auto": ComboActionType.AA,
    "q": ComboActionType.Q,
    "w": ComboActionType.W,
    "r": ComboActionType.R,
    "e_recast": ComboActionType.E_RECAST,
    "e_end": ComboActionType.E_RECAST,
    "e2": ComboActionType.E_RECAST,
    "wait": ComboActionType.WAIT,
    "qq": ComboActionType.QQ,
    "qw": ComboActionType.QW,
    "qe": ComboActionType.QE,
    "wq": ComboActionType.WQ,
    "ww": ComboActionType.WW,
    "we": ComboActionType.WE,
    "eq": ComboActionType.EQ,
    "ew": ComboActionType.EW,
    "ee": ComboActionType.EE,
    "passive": ComboActionType.PASSIVE,
}


def parse_combo_string(combo: str) -> list[ComboStep]:
    """Parse a comma/space-separated combo notation such as 'E, AA, Q, AA, W, R, E2'."""
    tokens = [tok.strip().lower() for tok in combo.replace(",", " ").split() if tok.strip()]
    steps: list[ComboStep] = []
    for token in tokens:
        if token.startswith("wait:"):
            delay = float(token.split(":", maxsplit=1)[1])
            steps.append(ComboStep(action=ComboActionType.WAIT, delay_seconds=delay))
            continue
        if token not in _COMBO_ALIASES:
            valid = ", ".join(sorted(_COMBO_ALIASES))
            raise ValueError(f"Unknown combo action '{token}'. Valid tokens: {valid}")
        steps.append(ComboStep(action=_COMBO_ALIASES[token]))
    return steps


def _level_scale(low: float, high: float, level: int) -> float:
    return low + ((high - low) / 14.0) * (level - 1)


def _gathering_storm_ad(game_minutes: float) -> float:
    if game_minutes < 3.0:
        return 0.0
    tiers = int(game_minutes // 3.0)
    return float(sum(t + 1 for t in range(1, tiers + 1)))


def enchantment_active_burst_damage(
    item_ids: set[str],
    *,
    level: int,
    effective_ap: float,
    target_max_hp: float,
    target_mr: float,
    mag_pen: object,
    modifiers: DamageModifiers,
) -> float:
    """Return single-use active magic damage from offensive boot enchantments."""
    dmg = 0.0
    if "protobelt_enchant" in item_ids:
        dmg += calculate_damage(
            raw_damage=_level_scale(75.0, 145.0, level) + 0.25 * effective_ap,
            damage_type=DamageType.MAGICAL,
            target_resistance=target_mr,
            penetration=mag_pen,  # type: ignore[arg-type]
            modifiers=modifiers,
        ).final_damage
    if "meteor_enchant" in item_ids:
        dmg += calculate_damage(
            raw_damage=0.25 * target_max_hp,
            damage_type=DamageType.MAGICAL,
            target_resistance=target_mr,
            penetration=mag_pen,  # type: ignore[arg-type]
            modifiers=modifiers,
        ).final_damage
    return dmg


def prestacked_item_bonus_stats(
    item_ids: set[str],
    *,
    assume_stacked_items: bool,
) -> StatBlock:
    """Return permanent pre-stacked item stats (e.g. stacked Yun Tal, Muramana, RoA)."""
    if not assume_stacked_items:
        return StatBlock()

    blocks: list[StatBlock] = []
    if "yun_tal_wildarrows" in item_ids:
        blocks.append(StatBlock(crit_chance=0.25))
    if "manamune" in item_ids:
        blocks.append(StatBlock(mana=700.0))
    if "rod_of_ages" in item_ids:
        blocks.append(StatBlock(health=200.0, mana=400.0, ability_power=60.0))
    if "mejais_soulstealer" in item_ids:
        blocks.append(StatBlock(ability_power=50.0, move_speed_pct=0.10))
    return StatBlock.combine(blocks)


def static_build_bonus_stats(
    item_ids: set[str],
    rune_ids: set[str],
    *,
    level: int = 15,
    is_ap: bool = False,
    options: SimulationOptions | None = None,
) -> StatBlock:
    """Return canonical static bonus StatBlock from pre-stacked items and passive scaling runes."""
    opts = options or SimulationOptions()
    hp = 0.0
    mana = 0.0
    ad = 0.0
    ap = 0.0
    atk_spd = 0.0
    crit = 0.0
    ah = 0.0
    ms_pct = 0.0
    omnivamp = 0.0

    if opts.assume_stacked_items:
        if "yun_tal_wildarrows" in item_ids:
            crit += 0.25
        if "manamune" in item_ids:
            mana += 700.0
        if "rod_of_ages" in item_ids:
            hp += 200.0
            mana += 400.0
            ap += 60.0
        if "mejais_soulstealer" in item_ids:
            ap += 50.0
            ms_pct += 0.10

    if "legend_alacrity" in rune_ids and opts.alacrity_stacks > 0:
        atk_spd += 0.015 * opts.alacrity_stacks
    if "legend_bloodline" in rune_ids:
        omnivamp += 0.07
    if "legend_haste" in rune_ids:
        ah += 15.0
    if "transcendence" in rune_ids and level >= 5:
        # Base Rune provides +5 AH at level 1; adds +5 AH at level 5 (10 total)
        ah += 5.0
    if "manaflow_band" in rune_ids:
        mana += 300.0
    if "overgrowth" in rune_ids and level >= 5:
        # Scales with absorbed minion/monster deaths across game progression
        hp += 140.0 + 8.0 * max(0, level - 5)
    if "hubris" in rune_ids and opts.eyeball_stacks > 0:
        if is_ap:
            ap += 14.0
        else:
            ad += 7.0
    if "eyeball_collector" in rune_ids and opts.eyeball_stacks > 0:
        if is_ap:
            ap += 2.0 * float(opts.eyeball_stacks) + (20.0 if opts.eyeball_stacks >= 10 else 0.0)
        else:
            ad += float(opts.eyeball_stacks) + (10.0 if opts.eyeball_stacks >= 10 else 0.0)
    if "absolute_focus" in rune_ids and opts.attacker_hp_pct > mechanic_param("absolute_focus", "hp_threshold"):
        if is_ap:
            ap += _level_scale(*mechanic_param("absolute_focus", "ap_range"), level)
        else:
            ad += _level_scale(*mechanic_param("absolute_focus", "ad_range"), level)
    if "gathering_storm" in rune_ids and opts.game_minutes >= 3.0:
        gs_ad = _gathering_storm_ad(opts.game_minutes)
        if is_ap:
            ap += 2.0 * gs_ad
        else:
            ad += gs_ad
    if "celerity" in rune_ids:
        ms_pct *= 1.07

    return StatBlock.model_construct(
        health=hp,
        mana=mana,
        attack_damage=ad,
        ability_power=ap,
        armor=0.0,
        magic_resist=0.0,
        attack_speed=atk_spd,
        crit_chance=crit,
        bonus_crit_damage=0.0,
        ability_haste=ah,
        ultimate_haste=0.0,
        flat_armor_pen=0.0,
        pct_armor_pen=[],
        flat_magic_pen=0.0,
        pct_magic_pen=[],
        flat_armor_reduction=0.0,
        pct_armor_reduction=[],
        flat_magic_reduction=0.0,
        pct_magic_reduction=[],
        lifesteal=0.0,
        omnivamp=omnivamp,
        heal_and_shield_power=0.0,
        move_speed_flat=0.0,
        move_speed_pct=ms_pct,
        tenacity=0.0,
    )


class _CombatState:
    """Mutable combat state tracked chronologically during a combo or timed fight."""

    def __init__(
        self,
        *,
        level: int,
        item_ids: set[str],
        rune_ids: set[str],
        options: SimulationOptions,
    ) -> None:
        self.level = level
        self.item_ids = item_ids
        self.rune_ids = rune_ids
        self.options = options

        self.aa_index = 0
        self.q_stacks = 0
        self.pd_stacks = 0
        self.lt_stacks = 0
        self.conq_stacks = 0
        self.shojin_stacks = 0
        self.terminus_total_hits = 0
        self.terminus_dark_stacks = 0
        self.cleaver_stacks = 0
        self.yuntal_stacks = 0
        self.hit_count = 0

        self.duskblade_used = False
        self.eclipse_triggered = False
        self.enchant_triggered = False
        self.empowerment_active = False

        self.spellblade_armed = False
        self.spellblade_ready_at = 0.0
        self.titanic_ready_at = 0.0
        self.sundered_ready_at = 0.0
        self.fiendhunter_charges = 0
        self.energized_charge = 100.0 if "fleet_footwork" in rune_ids else 0.0
        self.last_energized_time = 0.0
        self.tyrant_ready_at = 0.0
        self.chain_assault_charges = 0
        self.chain_assault_ready_at = 0.0
        self.empowered_attack_ready_at = 0.0
        self.cheap_shot_ready_at = 0.0
        self.sudden_impact_ready_at = 0.0
        self.scorch_ready_at = 0.0
        self.grasp_ready_at = 2.0
        self.aery_ready_at = 0.0
        self.ice_overlord_ready_at = 0.0
        self.guardian_ready_at = 0.0
        self.colossus_ready_at = 0.0
        self.fleet_as_until = -1.0

        self.e_active = False
        self.e_start_time = 0.0
        self.e_stored_attack_ability = 0.0
        self.e_stored_procs = 0.0

    def cache_key(self) -> tuple[int, ...]:
        return (
            self.pd_stacks,
            self.lt_stacks,
            self.conq_stacks,
            self.terminus_dark_stacks,
            self.cleaver_stacks,
            self.yuntal_stacks,
            1 if self.aa_index > 0 else 0,
        )

    def dynamic_stat_block(self) -> StatBlock:
        """Build bonus StatBlock from pre-stacked items, rune levels, and combat stacks."""
        blocks: list[StatBlock] = [
            static_build_bonus_stats(
                self.item_ids,
                self.rune_ids,
                level=self.level,
                is_ap=False,
                options=self.options,
            )
        ]

        if not self.options.dynamic_stacking:
            return blocks[0]

        if "phantom_dancer" in self.item_ids and self.pd_stacks > 0:
            blocks.append(
                StatBlock(
                    attack_speed=0.06 * self.pd_stacks,
                    move_speed_pct=0.01 * self.pd_stacks,
                )
            )

        if "lethal_tempo" in self.rune_ids and self.lt_stacks > 0:
            blocks.append(StatBlock(attack_speed=0.08 * self.lt_stacks))

        if "conqueror" in self.rune_ids and self.conq_stacks > 0:
            ad_per_stack = _level_scale(2.0, 6.0, self.level)
            blocks.append(StatBlock(attack_damage=ad_per_stack * self.conq_stacks))

        if "terminus" in self.item_ids and self.terminus_dark_stacks > 0:
            pct_list = [0.10] * self.terminus_dark_stacks
            blocks.append(StatBlock(pct_armor_pen=pct_list, pct_magic_pen=pct_list))

        if "black_cleaver" in self.item_ids and self.cleaver_stacks > 0:
            blocks.append(StatBlock(pct_armor_reduction=[0.06 * self.cleaver_stacks]))

        if "yun_tal_wildarrows" in self.item_ids:
            yuntal_extra_crit = (
                0.0
                if self.options.assume_stacked_items
                else min(0.25, 0.004 * self.yuntal_stacks)
            )
            blocks.append(
                StatBlock(
                    attack_speed=0.35 if self.aa_index > 0 else 0.0,
                    crit_chance=yuntal_extra_crit,
                )
            )

        return StatBlock.combine(blocks)

    def build_damage_modifiers(
        self,
        target: TargetProfile,
        current_hp: float,
        *,
        elapsed_time: float = 0.0,
        is_basic_ability: bool = False,
        is_ultimate: bool = False,
        effective_crit_chance: float = 0.0,
    ) -> DamageModifiers:
        """Compute pre-mitigation item & rune multipliers for the current action."""
        pre_mults: list[float] = []

        if "coup_de_grace" in self.rune_ids and (current_hp / target.max_hp) < 0.40:
            pre_mults.append(1.08)

        if "cut_down" in self.rune_ids and (current_hp / target.max_hp) > 0.60:
            pre_mults.append(1.08)

        if "giant_slayer" in self.rune_ids and target.bonus_hp > 0.0:
            gs_bonus = min(0.12, 0.12 * (target.bonus_hp / 1500.0))
            pre_mults.append(1.0 + gs_bonus)

        if "last_stand" in self.rune_ids and self.options.attacker_hp_pct < 0.60:
            if self.options.attacker_hp_pct <= 0.30:
                ls_bonus = 0.11
            else:
                progress = (0.60 - self.options.attacker_hp_pct) / 0.30
                ls_bonus = 0.05 + 0.06 * progress
            pre_mults.append(1.0 + ls_bonus)

        if "battle_zeal" in self.rune_ids and is_basic_ability:
            zeal_stacks = min(3, int(elapsed_time))
            if zeal_stacks > 0:
                pre_mults.append(1.0 + 0.02 * zeal_stacks)

        if "axiom_arcanist" in self.rune_ids and is_ultimate:
            pre_mults.append(1.05)

        if "empowerment" in self.rune_ids and self.empowerment_active:
            pre_mults.append(1.08)

        if "immortal_treads" in self.item_ids and self.options.attacker_hp_pct > 0.50:
            pre_mults.append(1.05)

        if "navori_quickblades" in self.item_ids and (is_basic_ability or is_ultimate):
            pre_mults.append(1.0 + 0.09 * min(1.0, effective_crit_chance))

        if (
            self.options.dynamic_stacking
            and "spear_of_shojin" in self.item_ids
            and (is_basic_ability or is_ultimate)
            and self.shojin_stacks > 0
        ):
            pre_mults.append(1.0 + 0.03 * self.shojin_stacks)

        return DamageModifiers(pre_mitigation_multipliers=pre_mults)


def _split_result_for_e_storage(result: MixedDamageResult) -> tuple[float, float]:
    """Separate attack/ability post-mitigation damage from item/rune proc damage."""
    proc_dmg = 0.0
    kit_dmg = 0.0
    for label, comp in result.components.items():
        if label.startswith("onhit_") or label.startswith("rune_"):
            proc_dmg += comp.final_damage
        else:
            kit_dmg += comp.final_damage
    return kit_dmg, proc_dmg


class _YoneComboExecutor:
    """Shared chronological execution engine for both fixed combos and timed fights."""

    def __init__(
        self,
        *,
        champion: ChampionDefinition,
        kit: YoneKitDefinition,
        level: int,
        items: Sequence[ItemDefinition],
        runes: Sequence[RuneDefinition],
        ranks: YoneSkillRanks,
        target: TargetProfile,
        options: SimulationOptions,
        collect_events: bool = True,
    ) -> None:
        self.champion = champion
        self.kit = kit
        self.level = level
        self.items = items
        self.runes = runes
        self.ranks = ranks
        self.base_target = target
        self.options = options
        self.collect_events = collect_events

        self.item_ids = {item.id for item in items}
        self.rune_ids = {rune.id for rune in runes}
        self.state = _CombatState(
            level=level,
            item_ids=self.item_ids,
            rune_ids=self.rune_ids,
            options=options,
        )

        self.initial_hp = target.resolved_current_hp()
        self.enemy_tracker = EnemyDefenseTracker(
            initial_hp=self.initial_hp,
            enemy_heal_per_sec=target.enemy_heal_per_sec,
            enemy_shield_amount=target.enemy_shield_amount,
            enemy_shield_cooldown=target.enemy_shield_cooldown,
        )
        self.current_hp = self.initial_hp
        self.elapsed = 0.0
        self.time_to_kill: float | None = None
        self.total_gold_cost = sum(item.cost for item in items)

        self.events: list[DamageEvent] = []
        self._tot_phys = 0.0
        self._tot_mag = 0.0
        self._tot_true = 0.0
        self._tot_total = 0.0
        self._tot_cnt = 0
        self._tot_healing = 0.0
        self._tot_shielding = 0.0
        self._action_acc: dict[str, list[float]] = {}
        self._calc_cache: dict[tuple[int, ...], YoneCalculator] = {}
        self._validated_once = False
        self._rng = random.Random(options.crit_rng_seed) if options.crit_rng_seed is not None else None
        self.realistic = RealisticCombatTracker(
            combat_mode=options.combat_mode,
            profile=options.realistic_profile,
            is_melee=True,
            sample_rng=self._rng,
        )

    def calculator(self) -> YoneCalculator:
        key = self.state.cache_key()
        cached = self._calc_cache.get(key)
        if cached is not None:
            return cached
        agg = aggregate_champion_stats(
            champion=self.champion,
            level=self.level,
            items=self.items,
            runes=self.runes,
            extra_stats=self.state.dynamic_stat_block(),
            attack_speed_cap=self.options.attack_speed_cap,
            validate_loadout=(not self._validated_once),
        )
        self._validated_once = True
        calc = YoneCalculator(
            kit=self.kit,
            stats=agg,
            items=self.items,
            runes=self.runes,
            ranks=self.ranks,
            base_crit_multiplier=self.options.base_crit_multiplier,
        )
        self._calc_cache[key] = calc
        return calc

    def _record_event(
        self,
        action: ComboActionType,
        description: str,
        timestamp: float,
        phys: float,
        mag: float,
        true_dmg: float,
    ) -> None:
        total = phys + mag + true_dmg
        hp_before, hp_after = self.enemy_tracker.apply_hit(
            timestamp,
            phys,
            mag,
            true_dmg,
            item_ids=self.item_ids,
            is_ranged=False,
        )
        self.current_hp = self.enemy_tracker.current_hp
        self.time_to_kill = self.enemy_tracker.time_to_kill

        if self.collect_events:
            include_procs = (
                self.kit.e.stores_item_and_rune_damage
                if self.options.include_e_item_rune_damage is None
                else self.options.include_e_item_rune_damage
            )
            stored = self.state.e_stored_attack_ability + (
                self.state.e_stored_procs if include_procs else 0.0
            )
            self.events.append(
                DamageEvent(
                    step_index=len(self.events),
                    timestamp=round(timestamp, 4),
                    action=action,
                    description=description,
                    physical_damage=phys,
                    magical_damage=mag,
                    true_damage=true_dmg,
                    total_damage=total,
                    target_hp_before=hp_before,
                    target_hp_after=hp_after,
                    e_active=self.state.e_active,
                    e_stored_damage=stored,
                )
            )

        self._tot_phys += phys
        self._tot_mag += mag
        self._tot_true += true_dmg
        self._tot_total += total
        self._tot_cnt += 1

        bucket = self._action_acc.get(action.value)
        if bucket is None:
            self._action_acc[action.value] = [phys, mag, true_dmg, total, 1.0]
        else:
            bucket[0] += phys
            bucket[1] += mag
            bucket[2] += true_dmg
            bucket[3] += total
            bucket[4] += 1.0

    def trigger_e_detonation(self, at_time: float, description: str) -> None:
        calc = self.calculator()
        e_res = calc.soul_unbound_detonation(
            self.state.e_stored_attack_ability,
            post_mitigation_item_and_rune_damage=self.state.e_stored_procs,
            include_item_and_rune_damage=self.options.include_e_item_rune_damage,
        )
        self.state.e_active = False
        self.state.e_stored_attack_ability = 0.0
        self.state.e_stored_procs = 0.0
        self._record_event(
            ComboActionType.E_RECAST,
            description,
            at_time,
            0.0,
            0.0,
            e_res.final_damage,
        )

    def _spellblade_proc(
        self,
        calc: YoneCalculator,
        step_target: TargetProfile,
        mods: DamageModifiers,
    ) -> tuple[float, float]:
        if not self.state.spellblade_armed or self.elapsed < self.state.spellblade_ready_at:
            return 0.0, 0.0

        base_ad = calc.effective_stats.base_stats.base_ad
        ap = calc.effective_stats.base_stats.ability_power
        bonus_hp = calc.effective_stats.base_stats.bonus_health
        crit_ch = calc.effective_stats.effective_crit_chance

        candidates: list[tuple[DamageType, float]] = []
        if "essence_reaver" in self.item_ids:
            candidates.append((DamageType.PHYSICAL, 1.35 * base_ad + 80.0 * crit_ch))
        if "trinity_force" in self.item_ids:
            candidates.append((DamageType.PHYSICAL, 1.30 * base_ad))
        if "divine_sunderer" in self.item_ids:
            candidates.append((DamageType.PHYSICAL, 0.10 * step_target.max_hp))
        if "iceborn_gauntlet" in self.item_ids:
            candidates.append((DamageType.PHYSICAL, 1.00 * base_ad + 0.25 * bonus_hp))
        if "lich_bane" in self.item_ids:
            candidates.append((DamageType.MAGICAL, 0.75 * base_ad + 0.50 * ap))

        if not candidates:
            return 0.0, 0.0

        self.state.spellblade_armed = False
        self.state.spellblade_ready_at = self.elapsed + 1.5

        best_phys = 0.0
        best_mag = 0.0
        best_total = -1.0
        for dtype, raw_dmg in candidates:
            res = calculate_damage(
                raw_damage=raw_dmg,
                damage_type=dtype,
                target_resistance=step_target.resistance_for(dtype),
                penetration=calc.effective_stats.base_stats.to_penetration_profile(dtype),
                modifiers=mods,
            ).final_damage
            if res > best_total:
                best_total = res
                best_phys = res if dtype == DamageType.PHYSICAL else 0.0
                best_mag = res if dtype == DamageType.MAGICAL else 0.0

        return best_phys, best_mag

    def _apply_hit_procs(
        self,
        calc: YoneCalculator,
        step_target: TargetProfile,
        mods: DamageModifiers,
        base_phys: float,
        base_mag: float,
        base_true: float,
        *,
        is_aa: bool,
        is_ability: bool,
        did_cc: bool,
        did_dash: bool,
    ) -> tuple[float, float, float]:
        extra_p = 0.0
        extra_m = 0.0
        extra_t = 0.0
        self.state.hit_count += 1

        if not self.options.dynamic_stacking:
            return base_phys, base_mag, base_true

        agg = calc.effective_stats.base_stats
        phys_pen = agg.to_penetration_profile(DamageType.PHYSICAL)
        mag_pen = agg.to_penetration_profile(DamageType.MAGICAL)
        bonus_ad = calc.effective_stats.effective_bonus_ad
        ap = agg.ability_power

        if is_aa:
            sp_p, sp_m = self._spellblade_proc(calc, step_target, mods)
            extra_p += sp_p
            extra_m += sp_m

            if "titanic_hydra" in self.item_ids and self.elapsed >= self.state.titanic_ready_at:
                self.state.titanic_ready_at = self.elapsed + 1.75
                cleave_raw = 25.0 + 0.03 * calc.effective_stats.base_stats.bonus_health
                extra_p += calculate_damage(
                    raw_damage=cleave_raw,
                    damage_type=DamageType.PHYSICAL,
                    target_resistance=step_target.armor,
                    penetration=phys_pen,
                    modifiers=mods,
                ).final_damage

            # Patch 7.3b Energized: 7 stacks per basic attack + movement charge over elapsed time
            if (self.item_ids & {"stormrazor", "rapid_firecannon", "statikk_shiv"}) or ("fleet_footwork" in self.rune_ids):
                dt_move = max(0.0, self.elapsed - self.state.last_energized_time)
                self.state.last_energized_time = self.elapsed
                self.state.energized_charge += (
                    self.options.energized_stacks_per_aa
                    + dt_move * self.options.energized_movement_per_second
                )
                if self.state.energized_charge >= 100.0:
                    self.state.energized_charge -= 100.0
                    energized_raw = (
                        (120.0 if "stormrazor" in self.item_ids else 0.0)
                        + (80.0 if "rapid_firecannon" in self.item_ids else 0.0)
                        + (60.0 if "statikk_shiv" in self.item_ids else 0.0)
                    )
                    if energized_raw > 0.0:
                        extra_m += calculate_damage(
                            raw_damage=energized_raw,
                            damage_type=DamageType.MAGICAL,
                            target_resistance=step_target.magic_resist,
                            penetration=mag_pen,
                            modifiers=mods,
                        ).final_damage
                    if "fleet_footwork" in self.rune_ids:
                        fleet_heal = _level_scale(15.0, 110.0, self.level) + 0.15 * bonus_ad + 0.10 * ap
                        self._tot_healing += calculate_heal_amount(
                            fleet_heal,
                            heal_power=agg.heal_and_shield_power,
                            grievous_wounds=step_target.grievous_wounds,
                        )

            if "grasp_of_the_undying" in self.rune_ids and self.elapsed >= self.state.grasp_ready_at:
                self.state.grasp_ready_at = self.elapsed + 4.0
                extra_m += calculate_damage(
                    raw_damage=0.03 * agg.total_health,
                    damage_type=DamageType.MAGICAL,
                    target_resistance=step_target.magic_resist,
                    penetration=mag_pen,
                    modifiers=mods,
                ).final_damage
                self._tot_healing += calculate_heal_amount(
                    0.025 * agg.total_health,
                    heal_power=agg.heal_and_shield_power,
                    grievous_wounds=step_target.grievous_wounds,
                )

            if "fiendhunter_bolts" in self.item_ids and self.state.fiendhunter_charges > 0:
                self.state.fiendhunter_charges -= 1
                extra_t += 0.175 * (base_phys + base_mag)

            if "duskblade_of_draktharr" in self.item_ids and not self.state.duskblade_used:
                self.state.duskblade_used = True
                dusk_raw = _level_scale(60.0, 160.0, self.level)
                extra_p += calculate_damage(
                    raw_damage=dusk_raw,
                    damage_type=DamageType.PHYSICAL,
                    target_resistance=step_target.armor,
                    penetration=phys_pen,
                    modifiers=mods,
                ).final_damage

            if "empowered_attack" in self.rune_ids and self.elapsed >= self.state.empowered_attack_ready_at:
                self.state.empowered_attack_ready_at = self.elapsed + 8.0
                emp_atk_raw = _level_scale(35.0, 50.0, self.level)
                extra_p += calculate_damage(
                    raw_damage=emp_atk_raw,
                    damage_type=DamageType.PHYSICAL,
                    target_resistance=step_target.armor,
                    penetration=phys_pen,
                    modifiers=mods,
                ).final_damage

            if "empowerment" in self.rune_ids and not self.state.empowerment_active and (self.state.aa_index + 1) >= 3:
                self.state.empowerment_active = True
                emp_raw = _level_scale(40.0, 165.0, self.level)
                extra_p += calculate_damage(
                    raw_damage=emp_raw,
                    damage_type=DamageType.PHYSICAL,
                    target_resistance=step_target.armor,
                    penetration=phys_pen,
                    modifiers=mods,
                ).final_damage

        if "eclipse" in self.item_ids and not self.state.eclipse_triggered and self.state.hit_count >= 2:
            self.state.eclipse_triggered = True
            extra_p += calculate_damage(
                raw_damage=0.07 * step_target.max_hp,
                damage_type=DamageType.PHYSICAL,
                target_resistance=step_target.armor,
                penetration=phys_pen,
                modifiers=mods,
            ).final_damage

        if not self.state.enchant_triggered and (
            "protobelt_enchant" in self.item_ids or "meteor_enchant" in self.item_ids
        ):
            self.state.enchant_triggered = True
            extra_m += enchantment_active_burst_damage(
                self.item_ids,
                level=self.level,
                effective_ap=agg.ability_power,
                target_max_hp=step_target.max_hp,
                target_mr=step_target.magic_resist,
                mag_pen=mag_pen,
                modifiers=mods,
            )

        if (
            "tyrant" in self.rune_ids
            and (self.current_hp / step_target.max_hp) < 0.50
            and self.elapsed >= self.state.tyrant_ready_at
        ):
            self.state.tyrant_ready_at = self.elapsed + 10.0
            tyrant_raw = _level_scale(20.0, 70.0, self.level) + 0.06 * bonus_ad + 0.03 * ap
            extra_p += calculate_damage(
                raw_damage=tyrant_raw,
                damage_type=DamageType.PHYSICAL,
                target_resistance=step_target.armor,
                penetration=phys_pen,
                modifiers=mods,
            ).final_damage

        if "chain_assault" in self.rune_ids:
            if self.state.chain_assault_charges > 0:
                self.state.chain_assault_charges -= 1
                ca_raw = _level_scale(12.0, 38.0, self.level) + 0.03 * bonus_ad + 0.015 * ap
                extra_p += calculate_damage(
                    raw_damage=ca_raw,
                    damage_type=DamageType.PHYSICAL,
                    target_resistance=step_target.armor,
                    penetration=phys_pen,
                    modifiers=mods,
                ).final_damage
            if is_ability and self.elapsed >= self.state.chain_assault_ready_at:
                self.state.chain_assault_ready_at = self.elapsed + 15.0
                self.state.chain_assault_charges = 2

        if is_ability and "scorch" in self.rune_ids and self.elapsed >= self.state.scorch_ready_at:
            self.state.scorch_ready_at = self.elapsed + 10.0
            scorch_raw = _level_scale(17.0, 38.0, self.level)
            extra_m += calculate_damage(
                raw_damage=scorch_raw,
                damage_type=DamageType.MAGICAL,
                target_resistance=step_target.magic_resist,
                penetration=mag_pen,
                modifiers=mods,
            ).final_damage

        if did_cc and "cheap_shot" in self.rune_ids and self.elapsed >= self.state.cheap_shot_ready_at:
            self.state.cheap_shot_ready_at = self.elapsed + 5.0
            extra_t += _level_scale(10.0, 45.0, self.level)

        if did_dash and "sudden_impact" in self.rune_ids and self.elapsed >= self.state.sudden_impact_ready_at:
            self.state.sudden_impact_ready_at = self.elapsed + 4.0
            extra_t += _level_scale(15.0, 65.0, self.level)

        if "first_strike" in self.rune_ids and self.elapsed <= 3.0:
            extra_t += 0.07 * (base_phys + base_mag + base_true + extra_p + extra_m)

        if "summon_aery" in self.rune_ids and self.elapsed >= self.state.aery_ready_at:
            self.state.aery_ready_at = self.elapsed + 2.5
            extra_p += calculate_damage(
                raw_damage=_level_scale(14.0, 46.0, self.level) + 0.15 * bonus_ad + 0.10 * ap,
                damage_type=DamageType.PHYSICAL,
                target_resistance=step_target.armor,
                penetration=phys_pen,
                modifiers=mods,
            ).final_damage

        if (did_cc or is_ability) and "ice_overlord" in self.rune_ids and self.elapsed >= self.state.ice_overlord_ready_at:
            self.state.ice_overlord_ready_at = self.elapsed + 12.0
            extra_m += calculate_damage(
                raw_damage=_level_scale(25.0, 125.0, self.level) + 0.05 * max(0.0, agg.bonus_health),
                damage_type=DamageType.MAGICAL,
                target_resistance=step_target.magic_resist,
                penetration=mag_pen,
                modifiers=mods,
            ).final_damage

        hsp = agg.heal_and_shield_power + (
            0.10 if ("revitalize" in self.rune_ids and self.options.attacker_hp_pct < 0.40) else 0.0
        )
        if "guardian" in self.rune_ids and self.elapsed >= self.state.guardian_ready_at:
            self.state.guardian_ready_at = self.elapsed + 35.0
            self._tot_shielding += calculate_shield_amount(
                _level_scale(70.0, 160.0, self.level) + 0.25 * ap + 0.12 * max(0.0, agg.bonus_health),
                shield_power=hsp,
            )
        if did_cc and "courage_of_the_colossus" in self.rune_ids and self.elapsed >= self.state.colossus_ready_at:
            self.state.colossus_ready_at = self.elapsed + 18.0
            self._tot_shielding += calculate_shield_amount(
                _level_scale(25.0, 45.0, self.level) + 0.01 * agg.total_health,
                shield_power=hsp,
            )

        out_p = base_phys + extra_p
        out_m = base_mag + extra_m
        out_t = base_true + extra_t
        conq_omni = 0.08 if ("conqueror" in self.rune_ids and self.state.conq_stacks >= 6) else 0.0
        self._tot_healing += calculate_vamp_healing(
            physical_damage=out_p,
            magical_damage=out_m,
            true_damage=out_t,
            lifesteal=agg.lifesteal,
            omnivamp=agg.omnivamp + conq_omni,
            heal_power=hsp,
            grievous_wounds=step_target.grievous_wounds,
            is_basic_attack=is_aa,
        )
        return out_p, out_m, out_t

    def execute_step(self, step: ComboStep) -> float:
        """Execute a single ComboStep and return the duration consumed by the action."""
        self.elapsed += step.delay_seconds

        if (
            self.state.e_active
            and step.action != ComboActionType.E_RECAST
            and (self.elapsed - self.state.e_start_time) >= self.kit.e.duration_seconds
        ):
            snap_time = self.state.e_start_time + self.kit.e.duration_seconds
            self.trigger_e_detonation(snap_time, "Soul Unbound (E) expired detonation")

        if self.realistic.target_has_escaped(self.elapsed):
            return 0.0

        if step.action == ComboActionType.WAIT:
            return 0.0

        if step.action == ComboActionType.E_START:
            if not self.state.e_active:
                self.state.e_active = True
                self.state.e_start_time = self.elapsed
                self.state.e_stored_attack_ability = 0.0
                self.state.e_stored_procs = 0.0
                self.state.spellblade_armed = True
                if "sudden_impact" in self.rune_ids and self.elapsed >= self.state.sudden_impact_ready_at:
                    self.state.sudden_impact_ready_at = self.elapsed + 4.0
                self._record_event(ComboActionType.E_START, "Soul Unbound (E) cast", self.elapsed, 0.0, 0.0, 0.0)
            self.elapsed += self.options.e_cast_time
            return self.options.e_cast_time

        if step.action == ComboActionType.E_RECAST:
            if self.state.e_active:
                det_time = min(self.elapsed, self.state.e_start_time + self.kit.e.duration_seconds)
                self.trigger_e_detonation(det_time, "Soul Unbound (E) recast detonation")
            return 0.0

        step_target = self.base_target.model_copy(update={"current_hp": max(0.0, self.current_hp)})
        calc = self.calculator()
        mods = self.state.build_damage_modifiers(
            step_target,
            step_target.resolved_current_hp(),
            elapsed_time=self.elapsed,
            is_basic_ability=(step.action in {ComboActionType.Q, ComboActionType.W}),
            is_ultimate=(step.action == ComboActionType.R),
            effective_crit_chance=calc.effective_stats.effective_crit_chance,
        )

        if step.action == ComboActionType.AA:
            atk = (
                compute_attack_timing(
                    calc.effective_stats.base_stats.total_attack_speed,
                    range_type=self.champion.range_type,
                    windup_ratio=self.options.attack_windup_ratio,
                )
                if self.options.model_windup_and_projectile
                else None
            )
            dt = self.realistic.record_downtime_delta(
                atk.period if atk is not None else (1.0 / calc.effective_stats.base_stats.total_attack_speed)
            )
            impact_offset = atk.impact_offset if atk is not None else 0.0
            if impact_offset > 0.0:
                self.elapsed += impact_offset

            is_second = (self.state.aa_index % 2) == 1
            aa_crit_mode = self.options.crit_mode
            if self.options.dynamic_stacking:
                if "sundered_sky" in self.item_ids and self.elapsed >= self.state.sundered_ready_at:
                    self.state.sundered_ready_at = self.elapsed + 6.0
                    aa_crit_mode = CritMode.GUARANTEED
                elif "fiendhunter_bolts" in self.item_ids and self.state.fiendhunter_charges > 0:
                    aa_crit_mode = CritMode.GUARANTEED
            aa_crit_mode = resolve_stochastic_crit_mode(
                aa_crit_mode, calc.effective_stats.effective_crit_chance, self._rng
            )

            res = calc.basic_attack(
                step_target,
                is_second_strike=is_second,
                crit_mode=aa_crit_mode,
                include_on_hit=True,
                modifiers=mods,
            )

            extra_phys = 0.0
            if self.options.dynamic_stacking and "lethal_tempo" in self.rune_ids and self.state.lt_stacks >= 6:
                base_bullet = _level_scale(9.0, 30.0, self.level)
                bullet_raw = base_bullet * (1.0 + calc.effective_stats.base_stats.bonus_attack_speed_pct)
                extra_phys = calculate_damage(
                    raw_damage=bullet_raw,
                    damage_type=DamageType.PHYSICAL,
                    target_resistance=step_target.armor,
                    penetration=calc.effective_stats.base_stats.to_penetration_profile(DamageType.PHYSICAL),
                    modifiers=mods,
                ).final_damage

            phys, mag, true_d = self._apply_hit_procs(
                calc,
                step_target,
                mods,
                res.physical_damage + extra_phys,
                res.magical_damage,
                res.true_damage,
                is_aa=True,
                is_ability=False,
                did_cc=False,
                did_dash=False,
            )

            if self.state.e_active:
                kit_d, proc_d = _split_result_for_e_storage(res)
                self.state.e_stored_attack_ability += kit_d
                self.state.e_stored_procs += (
                    proc_d + (phys - res.physical_damage) + (mag - res.magical_damage) + (true_d - res.true_damage)
                )

            strike_label = "Azakana (2nd)" if is_second else "Steel (1st)"
            self._record_event(
                ComboActionType.AA,
                f"Basic Attack #{self.state.aa_index + 1} - {strike_label}",
                self.elapsed,
                phys,
                mag,
                true_d,
            )

            self.state.aa_index += 1
            if self.options.dynamic_stacking:
                if "phantom_dancer" in self.item_ids:
                    self.state.pd_stacks = min(5, self.state.pd_stacks + 1)
                if "lethal_tempo" in self.rune_ids:
                    self.state.lt_stacks = min(6, self.state.lt_stacks + 1)
                if "conqueror" in self.rune_ids:
                    self.state.conq_stacks = min(6, self.state.conq_stacks + 1)
                if "yun_tal_wildarrows" in self.item_ids:
                    self.state.yuntal_stacks += 1
                if "terminus" in self.item_ids:
                    self.state.terminus_total_hits += 1
                    if self.state.terminus_total_hits % 2 == 0:
                        self.state.terminus_dark_stacks = min(3, self.state.terminus_dark_stacks + 1)
                if "black_cleaver" in self.item_ids and phys > 0.0:
                    self.state.cleaver_stacks = min(5, self.state.cleaver_stacks + 1)

            self.elapsed += max(0.0, dt - impact_offset)
            return dt

        if step.action == ComboActionType.Q:
            hit_mult, did_hit = self.realistic.resolve_hit_multiplier(is_skillshot=True)
            dt = self.realistic.record_downtime_delta(calc.effective_stats.q_cast_time)
            if not did_hit:
                self.elapsed += dt
                return dt
            is_q3 = self.state.q_stacks >= 2
            q_crit_mode = resolve_stochastic_crit_mode(
                self.options.crit_mode, calc.effective_stats.effective_crit_chance, self._rng
            )
            res = calc.mortal_steel(
                step_target,
                crit_mode=q_crit_mode,
                is_first_target=step.is_first_target,
                modifiers=mods,
            )
            self.state.spellblade_armed = True
            phys, mag, true_d = self._apply_hit_procs(
                calc,
                step_target,
                mods,
                res.physical_damage,
                res.magical_damage,
                res.true_damage,
                is_aa=False,
                is_ability=True,
                did_cc=is_q3,
                did_dash=is_q3,
            )
            if hit_mult < 1.0:
                phys *= hit_mult
                mag *= hit_mult
                true_d *= hit_mult
            if self.state.e_active:
                kit_d, proc_d = _split_result_for_e_storage(res)
                self.state.e_stored_attack_ability += kit_d * hit_mult
                self.state.e_stored_procs += (
                    proc_d * hit_mult + (phys - res.physical_damage * hit_mult) + (mag - res.magical_damage * hit_mult) + (true_d - res.true_damage * hit_mult)
                )

            q_tag = " [Q3 Whirlwind]" if is_q3 else ""
            self._record_event(
                ComboActionType.Q,
                f"Mortal Steel (Q) Rank {self.ranks.q}{q_tag}",
                self.elapsed,
                phys,
                mag,
                true_d,
            )
            self.state.q_stacks = 0 if is_q3 else self.state.q_stacks + 1
            if self.options.dynamic_stacking:
                if "conqueror" in self.rune_ids:
                    self.state.conq_stacks = min(6, self.state.conq_stacks + 1)
                if "spear_of_shojin" in self.item_ids:
                    self.state.shojin_stacks = min(4, self.state.shojin_stacks + 1)
                if "black_cleaver" in self.item_ids and phys > 0.0:
                    self.state.cleaver_stacks = min(5, self.state.cleaver_stacks + 1)

            self.elapsed += dt
            return dt

        if step.action == ComboActionType.W:
            res = calc.spirit_cleave(step_target, modifiers=mods)
            self.state.spellblade_armed = True
            phys, mag, true_d = self._apply_hit_procs(
                calc,
                step_target,
                mods,
                res.physical_damage,
                res.magical_damage,
                res.true_damage,
                is_aa=False,
                is_ability=True,
                did_cc=False,
                did_dash=False,
            )
            if self.state.e_active:
                kit_d, proc_d = _split_result_for_e_storage(res)
                self.state.e_stored_attack_ability += kit_d
                self.state.e_stored_procs += (
                    proc_d + (phys - res.physical_damage) + (mag - res.magical_damage) + (true_d - res.true_damage)
                )

            self._record_event(
                ComboActionType.W,
                f"Spirit Cleave (W) Rank {self.ranks.w}",
                self.elapsed,
                phys,
                mag,
                true_d,
            )
            if self.options.dynamic_stacking:
                if "conqueror" in self.rune_ids:
                    self.state.conq_stacks = min(6, self.state.conq_stacks + 1)
                if "spear_of_shojin" in self.item_ids:
                    self.state.shojin_stacks = min(4, self.state.shojin_stacks + 1)
                if "black_cleaver" in self.item_ids and phys > 0.0:
                    self.state.cleaver_stacks = min(5, self.state.cleaver_stacks + 1)

            dt = self.realistic.record_downtime_delta(self.options.w_cast_time)
            self.elapsed += dt
            return dt

        if step.action == ComboActionType.R:
            hit_mult, did_hit = self.realistic.resolve_hit_multiplier(is_skillshot=True)
            dt = self.realistic.record_downtime_delta(self.options.r_cast_time)
            if not did_hit:
                self.elapsed += dt
                return dt
            res = calc.fate_sealed(step_target, modifiers=mods)
            self.state.spellblade_armed = True
            if self.options.dynamic_stacking and "fiendhunter_bolts" in self.item_ids:
                self.state.fiendhunter_charges = 3

            phys, mag, true_d = self._apply_hit_procs(
                calc,
                step_target,
                mods,
                res.physical_damage,
                res.magical_damage,
                res.true_damage,
                is_aa=False,
                is_ability=True,
                did_cc=True,
                did_dash=True,
            )
            if hit_mult < 1.0:
                phys *= hit_mult
                mag *= hit_mult
                true_d *= hit_mult
            if self.state.e_active:
                kit_d, proc_d = _split_result_for_e_storage(res)
                self.state.e_stored_attack_ability += kit_d * hit_mult
                self.state.e_stored_procs += (
                    proc_d * hit_mult + (phys - res.physical_damage * hit_mult) + (mag - res.magical_damage * hit_mult) + (true_d - res.true_damage * hit_mult)
                )

            self._record_event(
                ComboActionType.R,
                f"Fate Sealed (R) Rank {self.ranks.r}",
                self.elapsed,
                phys,
                mag,
                true_d,
            )
            if self.options.dynamic_stacking:
                if "conqueror" in self.rune_ids:
                    self.state.conq_stacks = min(6, self.state.conq_stacks + 1)
                if "spear_of_shojin" in self.item_ids:
                    self.state.shojin_stacks = min(4, self.state.shojin_stacks + 1)
                if "black_cleaver" in self.item_ids and phys > 0.0:
                    self.state.cleaver_stacks = min(5, self.state.cleaver_stacks + 1)

            self.elapsed += dt
            return dt

        return 0.0

    def finalize(self) -> ComboSimulationResult:
        if self.state.e_active:
            det_time = max(self.elapsed, self.state.e_start_time + self.kit.e.duration_seconds)
            self.trigger_e_detonation(det_time, "Soul Unbound (E) end-of-combo detonation")
            self.elapsed = det_time

        duration = max(self.elapsed, 1e-9) if (self.events or self._tot_cnt > 0) else 0.0
        tot = self._tot_total
        dps = tot / duration if duration > 0.0 else 0.0
        shares = {
            "physical": (self._tot_phys / tot * 100.0) if tot > 0.0 else 0.0,
            "magical": (self._tot_mag / tot * 100.0) if tot > 0.0 else 0.0,
            "true": (self._tot_true / tot * 100.0) if tot > 0.0 else 0.0,
        }
        totals = DamageBreakdownTotals.model_construct(
            physical=self._tot_phys,
            magical=self._tot_mag,
            true=self._tot_true,
            total=tot,
            count=self._tot_cnt,
        )
        by_action = {
            k: DamageBreakdownTotals.model_construct(
                physical=v[0],
                magical=v[1],
                true=v[2],
                total=v[3],
                count=int(v[4]),
            )
            for k, v in self._action_acc.items()
        }

        verif = (
            assess_simulation_verification(
                self.champion,
                self.kit,
                self.items,
                self.runes,
                has_bespoke_plugin=True,
                is_dedicated_kit=True,
                combat_mode=self.options.combat_mode.value,
            )
            if self.collect_events
            else None
        )
        return ComboSimulationResult.model_construct(
            champion_id=self.champion.id,
            level=self.level,
            total_gold_cost=self.total_gold_cost,
            duration_seconds=round(self.elapsed, 4),
            dps=dps,
            target_initial_hp=self.initial_hp,
            target_remaining_hp=self.current_hp,
            target_killed=(self.current_hp == 0.0),
            time_to_kill=round(self.time_to_kill, 4) if self.time_to_kill is not None else None,
            totals=totals,
            damage_type_shares=shares,
            breakdown_by_action=by_action,
            healing_done=round(self._tot_healing, 2),
            shielding_done=round(self._tot_shielding, 2),
            dot_damage=0.0,
            mana_spent=0.0,
            mana_remaining=0.0,
            events=self.events,
            proc_damage_by_source={},
            combat_mode=self.options.combat_mode.value,
            missed_actions=self.realistic.missed_actions,
            downtime_seconds=round(self.realistic.downtime_seconds, 4),
            mode_assumptions=self.realistic.assumptions() if self.collect_events else [],
            verification=verif,
        )


def simulate_yone_combo(
    champion: ChampionDefinition,
    kit: YoneKitDefinition,
    steps: Sequence[ComboStep],
    *,
    level: int = 15,
    items: Sequence[ItemDefinition] = (),
    runes: Sequence[RuneDefinition] = (),
    ranks: YoneSkillRanks | None = None,
    target: TargetProfile | None = None,
    options: SimulationOptions | None = None,
    collect_events: bool = True,
) -> ComboSimulationResult:
    """Simulate a chronological Yone combo and return timeline + breakdowns."""
    executor = _YoneComboExecutor(
        champion=champion,
        kit=kit,
        level=level,
        items=items,
        runes=runes,
        ranks=ranks or YoneSkillRanks(),
        target=target or TargetProfile(),
        options=options or SimulationOptions(),
        collect_events=collect_events,
    )
    for step in steps:
        executor.execute_step(step)
    return executor.finalize()


_YONE_STEP_E = ComboStep(action=ComboActionType.E_START)
_YONE_STEP_Q = ComboStep(action=ComboActionType.Q)
_YONE_STEP_W = ComboStep(action=ComboActionType.W)
_YONE_STEP_R = ComboStep(action=ComboActionType.R)
_YONE_STEP_AA = ComboStep(action=ComboActionType.AA)


def simulate_timed_yone_fight(
    champion: ChampionDefinition,
    kit: YoneKitDefinition,
    *,
    fight_duration_seconds: float = 5.0,
    level: int = 15,
    items: Sequence[ItemDefinition] = (),
    runes: Sequence[RuneDefinition] = (),
    ranks: YoneSkillRanks | None = None,
    target: TargetProfile | None = None,
    options: SimulationOptions | None = None,
    include_e: bool = True,
    include_r: bool = True,
    collect_events: bool = True,
) -> ComboSimulationResult:
    """Simulate an AS- and cooldown-aware fight with realistic AA timer separation.

    Tracks `next_aa_at`, `q_ready_at`, and `w_ready_at` independently so ability casts
    do not grant phantom instant AAs, while Navori Deft Strikes reduces remaining Q/W cooldowns
    by 15% per basic attack.
    """
    if fight_duration_seconds <= 0.0:
        raise ValueError(f"fight_duration_seconds must be positive, got {fight_duration_seconds}")

    opts = options or SimulationOptions()
    executor = _YoneComboExecutor(
        champion=champion,
        kit=kit,
        level=level,
        items=items,
        runes=runes,
        ranks=ranks or YoneSkillRanks(),
        target=target or TargetProfile(),
        options=opts,
        collect_events=collect_events,
    )

    next_aa_at = 0.0
    q_ready_at = 0.0
    w_ready_at = 0.0
    r_used = not include_r
    e_snap_at = min(fight_duration_seconds, kit.e.duration_seconds)

    init_gap = executor.realistic.initial_engagement_delay()
    if init_gap > 0.0:
        executor.elapsed += init_gap
        next_aa_at = max(next_aa_at, executor.elapsed)
    escape_cap = (
        executor.realistic.profile.target_escape_after_seconds
        if (executor.realistic.is_realistic and executor.realistic.profile.target_escape_after_seconds is not None)
        else fight_duration_seconds
    )
    effective_limit = min(fight_duration_seconds, escape_cap)

    if include_e and executor.elapsed < effective_limit - 1e-6:
        executor.execute_step(_YONE_STEP_E)
        next_aa_at = max(next_aa_at, executor.elapsed)

    while executor.elapsed < effective_limit - 1e-6:
        if executor.realistic.target_has_escaped(executor.elapsed):
            break
        cc_pause = executor.realistic.check_cc_disruption(executor.elapsed)
        if cc_pause > 0.0:
            executor.elapsed += cc_pause
            next_aa_at = max(next_aa_at, executor.elapsed)
            continue
        if include_e and executor.state.e_active and executor.elapsed >= e_snap_at - 1e-6:
            executor.trigger_e_detonation(e_snap_at, "Soul Unbound (E) timed detonation")
            if executor.elapsed >= effective_limit - 1e-6:
                break

        calc = executor.calculator()
        base_ah = calc.effective_stats.base_stats.ability_haste
        if "spear_of_shojin" in executor.item_ids:
            base_ah += 20.0
        w_cd = kit.w.base_cooldown * (100.0 / (100.0 + base_ah)) if base_ah > 0 else kit.w.base_cooldown

        if executor.elapsed >= q_ready_at - 1e-6:
            dt = executor.execute_step(_YONE_STEP_Q)
            q_ready_at = executor.elapsed + calc.effective_stats.q_cooldown - dt
            next_aa_at = max(next_aa_at, executor.elapsed)
        elif executor.elapsed >= w_ready_at - 1e-6:
            dt = executor.execute_step(_YONE_STEP_W)
            w_ready_at = executor.elapsed + w_cd - dt
            next_aa_at = max(next_aa_at, executor.elapsed)
        elif not r_used and executor.elapsed >= 0.5:
            r_used = True
            executor.execute_step(_YONE_STEP_R)
            next_aa_at = max(next_aa_at, executor.elapsed)
        elif executor.elapsed >= next_aa_at - 1e-6:
            dt = executor.execute_step(_YONE_STEP_AA)
            next_aa_at = executor.elapsed
            # Note: AA already advanced executor.elapsed by `1 / TotalAS`; keep next_aa_at at that timestamp.
            if "navori_quickblades" in executor.item_ids:
                if q_ready_at > executor.elapsed:
                    q_ready_at = executor.elapsed + 0.85 * (q_ready_at - executor.elapsed)
                if w_ready_at > executor.elapsed:
                    w_ready_at = executor.elapsed + 0.85 * (w_ready_at - executor.elapsed)
        else:
            wake_targets = [
                next_aa_at,
                q_ready_at,
                w_ready_at,
                e_snap_at if (include_e and executor.state.e_active) else effective_limit,
                effective_limit,
            ]
            cc_wake = executor.realistic.pending_cc_time(executor.elapsed, effective_limit)
            if cc_wake is not None:
                wake_targets.append(cc_wake)
            next_event_at = min(wake_targets)
            if next_event_at <= executor.elapsed + 1e-9:
                break
            executor.elapsed = next_event_at

    if include_e and executor.state.e_active:
        det_t = min(max(executor.elapsed, e_snap_at), effective_limit)
        executor.trigger_e_detonation(
            det_t,
            "Soul Unbound (E) timed detonation",
        )
        executor.elapsed = max(executor.elapsed, det_t)

    return executor.finalize()
