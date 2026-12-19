"""Data-driven chronological combo & timed-fight simulator for all Wild Rift champions."""

from collections.abc import Sequence
import random

from wr_damage_lab.localization import ability_display_name
from wr_damage_lab.champions import (
    ChampionMechanic,
    CombatStyle,
    GenericChampionCalculator,
    GenericChampionKitDefinition,
    GenericSkillRanks,
    MechanicContext,
    TargetProfile,
    apply_generic_stats,
    classify_combat_style,
    kit_prefers_ap,
    mechanic_for_champion,
)
from wr_damage_lab.engine import (
    CritMode,
    DamageModifiers,
    DamageType,
    EffectTrigger,
    EnemyDefenseTracker,
    ProcEffectTracker,
    calculate_damage,
    calculate_heal_amount,
    calculate_shield_amount,
    calculate_vamp_healing,
    effective_move_speed,
)
from wr_damage_lab.models import (
    AttackRangeType,
    ChampionDefinition,
    ChampionLevelStats,
    ItemDefinition,
    RuneDefinition,
    StatBlock,
    aggregate_champion_stats,
    assess_simulation_verification,
    champion_base_stats_at_level,
)
from wr_damage_lab.simulator.event_queue import CombatEventQueue, EventKind
from wr_damage_lab.simulator.models import (
    CombatMode,
    ComboActionType,
    ComboSimulationResult,
    ComboStep,
    DamageBreakdownTotals,
    DamageEvent,
)
from wr_damage_lab.simulator.timing import (
    RealisticCombatTracker,
    ability_is_skillshot,
    compute_ability_timing,
    compute_attack_timing,
)
from wr_damage_lab.simulator.yone_simulator import (
    SimulationOptions,
    _level_scale,
    enchantment_active_burst_damage,
    prestacked_item_bonus_stats,
    resolve_stochastic_crit_mode,
    static_build_bonus_stats,
)

# Assumed (not data-backed) mana costs used only when a kit has no mana data.
PLACEHOLDER_BASIC_MANA_COST = 65.0
PLACEHOLDER_ULT_MANA_COST = 100.0


_EMPTY_STAT_BLOCK = StatBlock()
_STEP_PASSIVE = ComboStep(action=ComboActionType.PASSIVE)
_STEP_R = ComboStep(action=ComboActionType.R)
_STEP_Q = ComboStep(action=ComboActionType.Q)
_STEP_E_START = ComboStep(action=ComboActionType.E_START)
_STEP_W = ComboStep(action=ComboActionType.W)
_STEP_AA = ComboStep(action=ComboActionType.AA)


def _adaptive_is_ap(kit: GenericChampionKitDefinition, base_stats: StatBlock) -> bool:
    if base_stats.ability_power > base_stats.attack_damage * 1.4:
        return True
    if base_stats.attack_damage > base_stats.ability_power * 1.1:
        return False
    return kit_prefers_ap(kit)


class _GenericCombatState:
    """Tracks dynamic stacks, buffs, and proc cooldowns during a champion simulation."""

    def __init__(
        self,
        *,
        level: int,
        is_ap_champ: bool,
        item_ids: set[str],
        rune_ids: set[str],
        options: SimulationOptions,
    ) -> None:
        self.level = level
        self.is_ap_champ = is_ap_champ
        self.item_ids = item_ids
        self.rune_ids = rune_ids
        self.options = options

        self.hit_count = 0
        self.aa_index = 0
        self.conq_stacks = 0
        self.lt_stacks = 0
        self.pd_stacks = 0
        self.cleaver_stacks = 0
        self.shojin_stacks = 0
        self.yuntal_stacks = 0
        self.terminus_dark_stacks = 0
        self.terminus_next_light = True
        self.sundered_ready_at = 0.0
        self.fiendhunter_charges = 0
        self.empowerment_active = False
        self.duskblade_used = False
        self.eclipse_triggered = False
        self.enchant_triggered = False

        self.spellblade_armed = False
        self.spellblade_ready_at = 0.0
        self.energized_charge = 100.0 if "fleet_footwork" in rune_ids else 0.0
        self.last_energized_time = 0.0
        self.ludens_ready_at = 0.0
        self.horizon_active = False
        self.malignance_shred_until = -1.0
        self.liandrys_first_hit_at: float | None = None
        self.riftmaker_first_hit_at: float | None = None

        self.buff_as_bonus = 0.0
        self.buff_as_until = -1.0
        self.buff_ad_pct = 0.0
        self.buff_ad_until = -1.0
        self.mechanic_as = 0.0
        self.mechanic_armor_shred = 0.0
        self.mechanic_mr_shred = 0.0
        self.data_passive_ready_at = 0.0
        self.data_passive_hits = 0

        self.comet_ready_at = 0.0
        self.electrocute_hits: list[float] = []
        self.electrocute_ready_at = 0.0
        self.dark_harvest_ready_at = 0.0
        self.scorch_ready_at = 0.0
        self.cheap_shot_ready_at = 0.0
        self.sudden_impact_ready_at = 0.0
        self.grasp_ready_at = 2.0
        self.grasp_bonus_hp = 0.0
        self.aery_ready_at = 0.0
        self.ice_overlord_ready_at = 0.0
        self.guardian_ready_at = 0.0
        self.colossus_ready_at = 0.0
        self.empowered_attack_ready_at = 0.0
        self.tyrant_ready_at = 0.0
        self.chain_assault_charges = 0
        self.chain_assault_ready_at = 0.0

    def state_key(self, elapsed: float, extra_bonus_ad: float = 0.0) -> tuple[object, ...]:
        has_as_buff = elapsed <= self.buff_as_until and self.buff_as_bonus > 0.0
        has_ad_buff = elapsed <= self.buff_ad_until and self.buff_ad_pct > 0.0
        has_mal = elapsed <= self.malignance_shred_until
        has_yuntal_flurry = self.aa_index > 0 and "yun_tal_wildarrows" in self.item_ids
        return (
            self.conq_stacks,
            self.lt_stacks,
            self.pd_stacks,
            self.cleaver_stacks,
            self.terminus_dark_stacks,
            self.yuntal_stacks if not self.options.assume_stacked_items else 0,
            has_yuntal_flurry,
            self.buff_as_bonus if has_as_buff else 0.0,
            self.buff_ad_pct if has_ad_buff else 0.0,
            round(self.mechanic_as, 4),
            round(self.mechanic_armor_shred, 4),
            round(self.mechanic_mr_shred, 4),
            has_mal,
            round(extra_bonus_ad, 4),
        )

    def dynamic_bonus_stats(self, *, elapsed_time: float) -> StatBlock:
        ad = 0.0
        ap = 0.0
        hp = 0.0
        atk_spd = 0.0
        crit = 0.0
        ms_pct = 0.0
        flat_mred = 0.0
        pct_apen: list[float] = []
        pct_mpen: list[float] = []
        pct_ared: list[float] = []
        pct_mred: list[float] = []
        any_changed = False

        if self.mechanic_as > 0.0:
            atk_spd += self.mechanic_as
            any_changed = True
        if self.mechanic_armor_shred > 0.0:
            pct_ared.append(self.mechanic_armor_shred)
            any_changed = True
        if self.mechanic_mr_shred > 0.0:
            pct_mred.append(self.mechanic_mr_shred)
            any_changed = True

        if self.grasp_bonus_hp > 0.0:
            hp += self.grasp_bonus_hp
            any_changed = True

        if self.pd_stacks > 0 and "phantom_dancer" in self.item_ids:
            atk_spd += 0.06 * self.pd_stacks
            ms_pct += 0.01 * self.pd_stacks
            any_changed = True
        if self.lt_stacks > 0 and "lethal_tempo" in self.rune_ids:
            atk_spd += 0.08 * self.lt_stacks
            any_changed = True
        if self.conq_stacks > 0 and "conqueror" in self.rune_ids:
            if self.is_ap_champ:
                ap += _level_scale(3.0, 9.0, self.level) * self.conq_stacks
            else:
                ad += _level_scale(2.0, 6.0, self.level) * self.conq_stacks
            any_changed = True
        if self.terminus_dark_stacks > 0 and "terminus" in self.item_ids:
            pct_list = [0.10] * self.terminus_dark_stacks
            pct_apen = pct_list
            pct_mpen = pct_list
            any_changed = True
        if self.cleaver_stacks > 0 and "black_cleaver" in self.item_ids:
            pct_ared = [0.06 * self.cleaver_stacks]
            any_changed = True
        if "yun_tal_wildarrows" in self.item_ids:
            yuntal_crit = 0.0 if self.options.assume_stacked_items else min(0.25, 0.004 * self.yuntal_stacks)
            if self.aa_index > 0 or yuntal_crit > 0.0:
                if self.aa_index > 0:
                    atk_spd += 0.35
                crit += yuntal_crit
                any_changed = True
        if elapsed_time <= self.buff_as_until and self.buff_as_bonus > 0.0:
            atk_spd += self.buff_as_bonus
            any_changed = True
        if elapsed_time <= self.malignance_shred_until and "malignance" in self.item_ids:
            flat_mred += 10.0
            any_changed = True

        if not any_changed:
            return _EMPTY_STAT_BLOCK

        return StatBlock.model_construct(
            health=hp,
            mana=0.0,
            attack_damage=ad,
            ability_power=ap,
            armor=0.0,
            magic_resist=0.0,
            attack_speed=atk_spd,
            crit_chance=crit,
            bonus_crit_damage=0.0,
            ability_haste=0.0,
            ultimate_haste=0.0,
            flat_armor_pen=0.0,
            pct_armor_pen=pct_apen,
            flat_magic_pen=0.0,
            pct_magic_pen=pct_mpen,
            flat_armor_reduction=0.0,
            pct_armor_reduction=pct_ared,
            flat_magic_reduction=flat_mred,
            pct_magic_reduction=pct_mred,
            lifesteal=0.0,
            omnivamp=0.0,
            heal_and_shield_power=0.0,
            move_speed_flat=0.0,
            move_speed_pct=ms_pct,
            tenacity=0.0,
        )

    def build_damage_modifiers(
        self,
        target: TargetProfile,
        current_hp: float,
        *,
        elapsed_time: float,
        is_basic_ability: bool,
        is_ultimate: bool,
        effective_crit_chance: float,
    ) -> DamageModifiers:
        pre_mults: list[float] = []
        hp_frac = current_hp / target.max_hp
        if "coup_de_grace" in self.rune_ids and hp_frac < 0.40:
            pre_mults.append(1.08)
        if "cut_down" in self.rune_ids and hp_frac > 0.60:
            pre_mults.append(1.08)
        if "giant_slayer" in self.rune_ids and target.bonus_hp > 0.0:
            pre_mults.append(1.0 + min(0.12, 0.12 * (target.bonus_hp / 1500.0)))
        if "last_stand" in self.rune_ids and self.options.attacker_hp_pct < 0.60:
            progress = max(0.0, min(1.0, (0.60 - self.options.attacker_hp_pct) / 0.30))
            pre_mults.append(1.05 + 0.06 * progress)
        if "battle_zeal" in self.rune_ids and is_basic_ability:
            z = min(3, int(elapsed_time))
            if z > 0:
                pre_mults.append(1.0 + 0.02 * z)
        if "axiom_arcanist" in self.rune_ids and is_ultimate:
            pre_mults.append(1.08)
        if "empowerment" in self.rune_ids and self.empowerment_active:
            pre_mults.append(1.08)
        if "horizon_focus" in self.item_ids and self.horizon_active and (is_basic_ability or is_ultimate):
            pre_mults.append(1.10)
        if "infinity_orb" in self.item_ids and (is_basic_ability or is_ultimate) and hp_frac < 0.40:
            pre_mults.append(1.20)
        if "liandrys_torment" in self.item_ids and self.liandrys_first_hit_at is not None:
            ramp = min(3, int(elapsed_time - self.liandrys_first_hit_at))
            if ramp > 0:
                pre_mults.append(1.0 + 0.02 * ramp)
        if "riftmaker" in self.item_ids and self.riftmaker_first_hit_at is not None:
            ramp = min(4, int(elapsed_time - self.riftmaker_first_hit_at))
            if ramp > 0:
                pre_mults.append(1.0 + 0.02 * ramp)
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
        return DamageModifiers.model_construct(
            flat_pre_mitigation_bonus=0.0,
            pre_mitigation_multipliers=pre_mults,
            post_mitigation_multipliers=[],
            flat_post_mitigation_reduction=0.0,
            apply_modifiers_to_true_damage=False,
        )


def _fast_aggregate_from_static(
    base_lvl: ChampionLevelStats,
    champ_base_bonus_as: float,
    static_block: StatBlock,
    dynamic_block: StatBlock,
    *,
    champion_id: str,
    total_gold_cost: int,
    attack_speed_cap: float,
):
    from wr_damage_lab.models import AggregatedStats

    bonus = StatBlock.combine([static_block, dynamic_block]) if dynamic_block is not _EMPTY_STAT_BLOCK else static_block
    total_bonus_as = base_lvl.bonus_attack_speed_from_champion + bonus.attack_speed
    uncapped_as = base_lvl.base_attack_speed + (base_lvl.attack_speed_ratio * total_bonus_as)
    total_as = min(attack_speed_cap, uncapped_as)
    ah = bonus.ability_haste
    cdr = ah / (100.0 + ah) if ah > 0.0 else 0.0
    ms = (base_lvl.move_speed + bonus.move_speed_flat) * (1.0 + bonus.move_speed_pct)

    return AggregatedStats.model_construct(
        champion_id=champion_id,
        level=base_lvl.level,
        total_gold_cost=total_gold_cost,
        base_health=base_lvl.health,
        bonus_health=bonus.health,
        total_health=base_lvl.health + bonus.health,
        base_mana=base_lvl.mana,
        bonus_mana=bonus.mana,
        total_mana=base_lvl.mana + bonus.mana,
        base_ad=base_lvl.attack_damage,
        bonus_ad=bonus.attack_damage,
        total_ad=base_lvl.attack_damage + bonus.attack_damage,
        ability_power=bonus.ability_power,
        base_armor=base_lvl.armor,
        bonus_armor=bonus.armor,
        total_armor=base_lvl.armor + bonus.armor,
        base_magic_resist=base_lvl.magic_resist,
        bonus_magic_resist=bonus.magic_resist,
        total_magic_resist=base_lvl.magic_resist + bonus.magic_resist,
        base_attack_speed=base_lvl.base_attack_speed,
        attack_speed_ratio=base_lvl.attack_speed_ratio,
        champion_base_bonus_as=champ_base_bonus_as,
        bonus_attack_speed_pct=total_bonus_as,
        uncapped_attack_speed=uncapped_as,
        total_attack_speed=total_as,
        attack_speed_cap=attack_speed_cap,
        crit_chance=bonus.crit_chance,
        bonus_crit_damage=bonus.bonus_crit_damage,
        ability_haste=ah,
        ultimate_haste=bonus.ultimate_haste,
        cooldown_reduction_pct=cdr,
        flat_armor_pen=bonus.flat_armor_pen,
        pct_armor_pen=list(bonus.pct_armor_pen),
        flat_magic_pen=bonus.flat_magic_pen,
        pct_magic_pen=list(bonus.pct_magic_pen),
        flat_armor_reduction=bonus.flat_armor_reduction,
        pct_armor_reduction=list(bonus.pct_armor_reduction),
        flat_magic_reduction=bonus.flat_magic_reduction,
        pct_magic_reduction=list(bonus.pct_magic_reduction),
        lifesteal=bonus.lifesteal,
        omnivamp=bonus.omnivamp,
        heal_and_shield_power=bonus.heal_and_shield_power,
        move_speed=ms,
        effective_move_speed_capped=effective_move_speed(ms),
        tenacity=bonus.tenacity,
    )


class _GenericComboExecutor:
    """Chronological simulator for any GenericChampionKitDefinition with calculator caching."""

    def __init__(
        self,
        *,
        champion: ChampionDefinition,
        kit: GenericChampionKitDefinition,
        level: int,
        items: Sequence[ItemDefinition],
        runes: Sequence[RuneDefinition],
        ranks: GenericSkillRanks,
        target: TargetProfile,
        options: SimulationOptions,
        collect_events: bool = True,
    ) -> None:
        self.champion = champion
        self.kit = kit
        self.level = level
        self.items = items
        self.runes = runes
        self.item_ids = {i.id for i in items}
        self.rune_ids = {r.id for r in runes}
        self.ranks = ranks
        self.base_target = target
        self.options = options
        self.collect_events = collect_events

        self.base_level_stats = champion_base_stats_at_level(champion, level)
        self.champ_base_bonus_as = champion.base_stats.level_1.base_bonus_attack_speed
        self.total_gold_cost = sum(i.cost for i in items)

        # Precompute static build StatBlock once per build (using canonical static_build_bonus_stats)
        static_blocks: list[StatBlock] = [i.stats for i in items] + [r.stats for r in runes]
        prestacked = prestacked_item_bonus_stats(self.item_ids, assume_stacked_items=options.assume_stacked_items)
        if prestacked != _EMPTY_STAT_BLOCK:
            static_blocks.append(prestacked)
        self._static_pre = StatBlock.combine(static_blocks)
        is_ap = _adaptive_is_ap(kit, self._static_pre)
        full_static_bonus = static_build_bonus_stats(
            self.item_ids,
            self.rune_ids,
            level=level,
            is_ap=is_ap,
            options=options,
        )
        self.static_block = StatBlock.combine([*(i.stats for i in items), *(r.stats for r in runes), full_static_bonus])

        self.state = _GenericCombatState(
            level=level,
            is_ap_champ=is_ap,
            item_ids=self.item_ids,
            rune_ids=self.rune_ids,
            options=options,
        )
        self._calc_cache: dict[tuple[object, ...], GenericChampionCalculator] = {}

        self.elapsed = 0.0
        self.initial_hp = target.resolved_current_hp()
        self.enemy_tracker = EnemyDefenseTracker(
            initial_hp=self.initial_hp,
            enemy_heal_per_sec=target.enemy_heal_per_sec,
            enemy_shield_amount=target.enemy_shield_amount,
            enemy_shield_cooldown=target.enemy_shield_cooldown,
        )
        self.current_hp = self.initial_hp
        self.time_to_kill: float | None = None
        self.mana_pool_enabled = options.track_mana_budget and self.base_level_stats.mana > 0.0
        self.max_mana = self.base_level_stats.mana + self.static_block.mana
        self.current_mana = self.max_mana
        self.mana_regen_per_sec = (
            3.0
            + 0.25 * level
            + (8.0 if "boots_of_mana" in self.item_ids else 0.0)
            + (6.0 if ("manamune" in self.item_ids or "seraphs_embrace" in self.item_ids) else 0.0)
            + (3.0 if "ludens_echo" in self.item_ids or "archangels_staff" in self.item_ids else 0.0)
        )
        self._tot_phys = 0.0
        self._tot_mag = 0.0
        self._tot_true = 0.0
        self._tot_total = 0.0
        self._tot_cnt = 0
        self._tot_healing = 0.0
        self._tot_shielding = 0.0
        self._tot_dot_dmg = 0.0
        self._tot_mana_spent = 0.0
        self._action_acc: dict[str, list[float]] = {}
        self.events: list[DamageEvent] = []
        self.event_queue = CombatEventQueue()
        self._sunfire_started = False
        self._has_burn_aura = "sunfire_aegis" in self.item_ids
        self.proc_tracker = ProcEffectTracker(self.item_ids | self.rune_ids)
        self._rng = random.Random(options.crit_rng_seed) if options.crit_rng_seed is not None else None
        self.realistic = RealisticCombatTracker(
            combat_mode=options.combat_mode,
            profile=options.realistic_profile,
            is_melee=(champion.range_type == AttackRangeType.MELEE),
            sample_rng=self._rng,
        )

        self.mechanic = mechanic_for_champion(champion.id)
        self._is_custom_mechanic = type(self.mechanic).__name__ not in ("ChampionMechanic", "NoSpecialMechanic")
        self._has_on_tick = type(self.mechanic).on_tick is not ChampionMechanic.on_tick
        self.mechanic_ctx = MechanicContext(
            time=0.0,
            champion_id=champion.id,
            level=level,
            ability_ranks=(ranks.q, ranks.w, ranks.e, ranks.r),
            target_max_hp=target.max_hp,
            target_current_hp=self.initial_hp,
        )
        self.mechanic.on_combat_start(self.mechanic_ctx)
        self._sync_mechanic_buffs()
        if self._has_on_tick and self.options.dynamic_stacking:
            self.event_queue.schedule(1.0, EventKind.PASSIVE_TICK, source_id="champion_tick", description="Passive Tick")

    def step_target(self) -> TargetProfile:
        return TargetProfile.model_construct(
            max_hp=self.base_target.max_hp,
            current_hp=self.current_hp,
            armor=self.base_target.armor,
            magic_resist=self.base_target.magic_resist,
            bonus_hp=self.base_target.bonus_hp,
            grievous_wounds=self.base_target.grievous_wounds,
        )

    def calculator(self) -> GenericChampionCalculator:
        extra_ad = self.mechanic_ctx.extra_bonus_ad if self.options.dynamic_stacking else 0.0
        key = self.state.state_key(self.elapsed, extra_ad)
        cached = self._calc_cache.get(key)
        if cached is not None:
            return cached

        dyn = self.state.dynamic_bonus_stats(elapsed_time=self.elapsed)
        agg = _fast_aggregate_from_static(
            self.base_level_stats,
            self.champ_base_bonus_as,
            self.static_block,
            dyn,
            champion_id=self.champion.id,
            total_gold_cost=self.total_gold_cost,
            attack_speed_cap=self.options.attack_speed_cap,
        )
        ad_buff = self.state.buff_ad_pct if self.elapsed <= self.state.buff_ad_until else 0.0
        calc = GenericChampionCalculator(
            kit=self.kit,
            stats=agg,
            items=self.items,
            runes=self.runes,
            ranks=self.ranks,
            base_crit_multiplier=self.options.base_crit_multiplier,
            ad_pct_buff=ad_buff,
            champion_stacks=self.options.champion_stacks,
            assume_stacked=self.options.assume_stacked_items,
            extra_bonus_ad=extra_ad,
        )
        self._calc_cache[key] = calc
        return calc

    def _sync_mechanic_ctx(
        self,
        eff,
        *,
        action_kind: str,
        ability_slot: str | None = None,
    ) -> None:
        self.mechanic_ctx.reset_step_outputs()
        self.mechanic_ctx.time = self.elapsed
        self.mechanic_ctx.action_kind = action_kind
        self.mechanic_ctx.ability_slot = ability_slot
        self.mechanic_ctx.effective_ap = eff.effective_ap
        self.mechanic_ctx.effective_total_ad = eff.effective_total_ad
        self.mechanic_ctx.effective_bonus_ad = eff.effective_bonus_ad
        self.mechanic_ctx.effective_crit_chance = eff.effective_crit_chance or eff.base_stats.crit_chance
        self.mechanic_ctx.target_current_hp = self.current_hp

    def _sync_mechanic_buffs(self) -> None:
        if self.mechanic_ctx.bonus_attack_speed > self.state.mechanic_as:
            self.state.mechanic_as = self.mechanic_ctx.bonus_attack_speed
        if self.mechanic_ctx.bonus_target_armor_shred > self.state.mechanic_armor_shred:
            self.state.mechanic_armor_shred = self.mechanic_ctx.bonus_target_armor_shred
        if self.mechanic_ctx.bonus_target_magic_shred > self.state.mechanic_mr_shred:
            self.state.mechanic_mr_shred = self.mechanic_ctx.bonus_target_magic_shred

    def _maybe_trigger_data_passive(
        self,
        *,
        trigger_kind: str,
        calc: GenericChampionCalculator,
        target: TargetProfile,
        mods: DamageModifiers,
    ) -> None:
        """Fire recurring kit.passive procs driven by GenericAbilitySpec.passive_trigger / cooldown."""
        if self._is_custom_mechanic or not self.kit.passive.components:
            return
        trig = getattr(self.kit.passive, "passive_trigger", "once")
        if trig == "once":
            return
        cd = self.kit.passive.cooldown[0] if self.kit.passive.cooldown else 0.0
        should_fire = False
        if trig == "on_aa" and trigger_kind == "aa" and self.elapsed >= self.state.data_passive_ready_at:
            should_fire = True
        elif trig == "on_ability" and trigger_kind == "ability" and self.elapsed >= self.state.data_passive_ready_at:
            should_fire = True
        elif trig == "every_n_hits":
            self.state.data_passive_hits += 1
            if self.state.data_passive_hits >= self.kit.passive.passive_every_n:
                self.state.data_passive_hits = 0
                should_fire = True
        elif trig == "every_n_aas" and trigger_kind == "aa":
            self.state.data_passive_hits += 1
            if self.state.data_passive_hits >= self.kit.passive.passive_every_n:
                self.state.data_passive_hits = 0
                should_fire = True
        if not should_fire:
            return
        if cd > 0.0:
            self.state.data_passive_ready_at = self.elapsed + cd
        eff = calc.effective_stats
        p_res = calc.cast_ability(self.kit.passive, target, rank=1, crit_mode=CritMode.NONE, modifiers=mods)
        if p_res.total_damage > 0.0:
            self._accumulate_sustain(
                eff, p_res.physical_damage, p_res.magical_damage, p_res.true_damage, is_basic_attack=False
            )
            self._record_event(
                ComboActionType.PASSIVE,
                f"{ability_display_name(self.kit.champion_id, 'passive', self.kit.passive.name)} (PASSIVE)",
                self.elapsed,
                p_res.physical_damage,
                p_res.magical_damage,
                p_res.true_damage,
            )

    def _mitigate_mechanic_bonus(
        self,
        target: TargetProfile,
        eff,
        mods: DamageModifiers,
    ) -> tuple[float, float, float]:
        b_phys = 0.0
        b_mag = 0.0
        b_true = 0.0
        if self.mechanic_ctx.bonus_raw_physical > 0.0:
            b_phys = calculate_damage(
                raw_damage=self.mechanic_ctx.bonus_raw_physical,
                damage_type=DamageType.PHYSICAL,
                target_resistance=target.armor,
                penetration=eff.base_stats.to_penetration_profile(DamageType.PHYSICAL),
                modifiers=mods,
            ).final_damage
        if self.mechanic_ctx.bonus_raw_magical > 0.0:
            b_mag = calculate_damage(
                raw_damage=self.mechanic_ctx.bonus_raw_magical,
                damage_type=DamageType.MAGICAL,
                target_resistance=target.magic_resist,
                penetration=eff.base_stats.to_penetration_profile(DamageType.MAGICAL),
                modifiers=mods,
            ).final_damage
        if self.mechanic_ctx.bonus_raw_true > 0.0:
            b_true = self.mechanic_ctx.bonus_raw_true
        return b_phys, b_mag, b_true

    def _accumulate_sustain(
        self,
        eff,
        phys: float,
        mag: float,
        true_d: float,
        *,
        is_basic_attack: bool,
    ) -> None:
        base = eff.base_stats
        conq_omni = 0.0
        if "conqueror" in self.rune_ids and self.state.conq_stacks >= 6:
            conq_omni = 0.05 if self.champion.range_type.value == "ranged" else 0.08
        revitalize_bonus = (
            0.10 if ("revitalize" in self.rune_ids and self.options.attacker_hp_pct < 0.40) else 0.0
        )
        hsp = base.heal_and_shield_power + revitalize_bonus
        vamp = calculate_vamp_healing(
            physical_damage=phys,
            magical_damage=mag,
            true_damage=true_d,
            lifesteal=eff.effective_lifesteal,
            omnivamp=base.omnivamp + conq_omni,
            heal_power=hsp,
            grievous_wounds=self.base_target.grievous_wounds,
            is_basic_attack=is_basic_attack,
        )
        direct_heal = (
            calculate_heal_amount(
                self.mechanic_ctx.healing_done,
                heal_power=hsp,
                grievous_wounds=self.base_target.grievous_wounds,
            )
            if self.mechanic_ctx.healing_done > 0.0
            else 0.0
        )
        direct_shield = (
            calculate_shield_amount(
                self.mechanic_ctx.shielding_done,
                shield_power=hsp,
            )
            if self.mechanic_ctx.shielding_done > 0.0
            else 0.0
        )
        self._tot_healing += vamp + direct_heal
        self._tot_shielding += direct_shield

    def _record_event(
        self,
        action: ComboActionType,
        description: str,
        at_time: float,
        phys: float,
        mag: float,
        true_dmg: float,
    ) -> None:
        total = phys + mag + true_dmg
        hp_before, hp_after = self.enemy_tracker.apply_hit(
            at_time,
            phys,
            mag,
            true_dmg,
            item_ids=self.item_ids,
            is_ranged=(self.champion.range_type.value == "ranged"),
        )
        self.current_hp = self.enemy_tracker.current_hp
        self.time_to_kill = self.enemy_tracker.time_to_kill

        if self.collect_events:
            self.events.append(
                DamageEvent(
                    step_index=len(self.events),
                    timestamp=round(at_time, 4),
                    action=action,
                    description=description,
                    physical_damage=phys,
                    magical_damage=mag,
                    true_damage=true_dmg,
                    total_damage=total,
                    target_hp_before=hp_before,
                    target_hp_after=hp_after,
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

    def _apply_procs(
        self,
        calc: GenericChampionCalculator,
        target: TargetProfile,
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

        s = calc.effective_stats.base_stats
        phys_pen = s.to_penetration_profile(DamageType.PHYSICAL)
        mag_pen = s.to_penetration_profile(DamageType.MAGICAL)
        bonus_ad = calc.effective_stats.effective_bonus_ad
        ap = calc.effective_stats.effective_ap

        is_ranged_champ = self.champion.range_type.value == "ranged"
        hsp = s.heal_and_shield_power + (
            0.10 if ("revitalize" in self.rune_ids and self.options.attacker_hp_pct < 0.40) else 0.0
        )

        if is_aa and self.state.spellblade_armed and self.elapsed >= self.state.spellblade_ready_at:
            sb_raw = 0.0
            sb_type = DamageType.PHYSICAL
            sb_src = ""
            if "essence_reaver" in self.item_ids:
                sb_raw, sb_src = 1.35 * s.base_ad + 80.0 * s.crit_chance, "essence_reaver"
            if "trinity_force" in self.item_ids and 1.30 * s.base_ad > sb_raw:
                sb_raw, sb_src = 1.30 * s.base_ad, "trinity_force"
            if "lich_bane" in self.item_ids:
                lich_raw = 0.75 * s.base_ad + 0.50 * ap
                if lich_raw > sb_raw:
                    sb_raw, sb_type, sb_src = lich_raw, DamageType.MAGICAL, "lich_bane"
            if sb_raw > 0.0:
                self.state.spellblade_armed = False
                self.state.spellblade_ready_at = self.elapsed + 1.5
                res_sb = calculate_damage(
                    raw_damage=sb_raw,
                    damage_type=sb_type,
                    target_resistance=target.resistance_for(sb_type),
                    penetration=mag_pen if sb_type == DamageType.MAGICAL else phys_pen,
                    modifiers=mods,
                ).final_damage
                self.proc_tracker.damage_by_source[sb_src] = self.proc_tracker.damage_by_source.get(sb_src, 0.0) + res_sb
                if sb_type == DamageType.MAGICAL:
                    extra_m += res_sb
                else:
                    extra_p += res_sb

        if is_aa and "fiendhunter_bolts" in self.item_ids and self.state.fiendhunter_charges > 0:
            self.state.fiendhunter_charges -= 1
            fh_dmg = 0.175 * (base_phys + base_mag)
            extra_t += fh_dmg
            self.proc_tracker.damage_by_source["fiendhunter_bolts"] = (
                self.proc_tracker.damage_by_source.get("fiendhunter_bolts", 0.0) + fh_dmg
            )

        if is_aa:
            if any(eid in self.item_ids for eid in ("stormrazor", "rapid_firecannon", "statikk_shiv")) or "fleet_footwork" in self.rune_ids:
                dt_move = max(0.0, self.elapsed - self.state.last_energized_time)
                self.state.last_energized_time = self.elapsed
                self.state.energized_charge += self.options.energized_stacks_per_aa + dt_move * self.options.energized_movement_per_second
                if self.state.energized_charge >= 100.0:
                    self.state.energized_charge = 0.0
                    en_raw = 0.0
                    if "stormrazor" in self.item_ids:
                        en_raw += 65.0
                    if "rapid_firecannon" in self.item_ids:
                        en_raw += 65.0
                    if "statikk_shiv" in self.item_ids:
                        en_raw += _level_scale(50.0, 120.0, self.level)
                    if en_raw > 0.0:
                        en_dmg = calculate_damage(
                            raw_damage=en_raw,
                            damage_type=DamageType.MAGICAL,
                            target_resistance=target.magic_resist,
                            penetration=mag_pen,
                            modifiers=mods,
                        ).final_damage
                        extra_m += en_dmg
                        self.proc_tracker.damage_by_source["energized"] = (
                            self.proc_tracker.damage_by_source.get("energized", 0.0) + en_dmg
                        )
                    if "fleet_footwork" in self.rune_ids:
                        fleet_heal = _level_scale(15.0, 110.0, self.level) + 0.15 * bonus_ad + 0.10 * ap
                        self._tot_healing += calculate_heal_amount(
                            fleet_heal,
                            heal_power=hsp,
                            grievous_wounds=self.base_target.grievous_wounds,
                        )
                        self.state.buff_as_bonus = max(self.state.buff_as_bonus, 0.40)
                        self.state.buff_as_until = max(self.state.buff_as_until, self.elapsed + 1.0)
                        if self.mana_pool_enabled and self.max_mana > self.current_mana:
                            self.current_mana = min(
                                self.max_mana,
                                self.current_mana + 0.08 * (self.max_mana - self.current_mana),
                            )

            if "lethal_tempo" in self.rune_ids and self.state.lt_stacks >= 6:
                lt_raw = _level_scale(9.0, 30.0, self.level) * (1.0 + max(0.0, s.bonus_attack_speed_pct))
                lt_type = DamageType.MAGICAL if self.state.is_ap_champ else DamageType.PHYSICAL
                lt_dmg = calculate_damage(
                    raw_damage=lt_raw,
                    damage_type=lt_type,
                    target_resistance=target.resistance_for(lt_type),
                    penetration=mag_pen if lt_type == DamageType.MAGICAL else phys_pen,
                    modifiers=mods,
                ).final_damage
                self.proc_tracker.damage_by_source["lethal_tempo"] = (
                    self.proc_tracker.damage_by_source.get("lethal_tempo", 0.0) + lt_dmg
                )
                if lt_type == DamageType.MAGICAL:
                    extra_m += lt_dmg
                else:
                    extra_p += lt_dmg

            if "empowerment" in self.rune_ids and not self.state.empowerment_active and (self.state.aa_index + 1) >= 3:
                self.state.empowerment_active = True
                ew_dmg = calculate_damage(
                    raw_damage=_level_scale(40.0, 165.0, self.level),
                    damage_type=DamageType.PHYSICAL,
                    target_resistance=target.armor,
                    penetration=phys_pen,
                    modifiers=mods,
                ).final_damage
                extra_p += ew_dmg
                self.proc_tracker.damage_by_source["empowerment"] = (
                    self.proc_tracker.damage_by_source.get("empowerment", 0.0) + ew_dmg
                )

        if is_ability and "liandrys_torment" in self.item_ids and self.state.liandrys_first_hit_at is None:
            self.state.liandrys_first_hit_at = self.elapsed
        if "riftmaker" in self.item_ids and self.state.riftmaker_first_hit_at is None:
            self.state.riftmaker_first_hit_at = self.elapsed
        if is_ability and "horizon_focus" in self.item_ids:
            self.state.horizon_active = True

        if not self.state.enchant_triggered and (
            "protobelt_enchant" in self.item_ids or "meteor_enchant" in self.item_ids
        ):
            self.state.enchant_triggered = True
            ench_dmg = enchantment_active_burst_damage(
                self.item_ids,
                level=self.level,
                effective_ap=ap,
                target_max_hp=target.max_hp,
                target_mr=target.magic_resist,
                mag_pen=mag_pen,
                modifiers=mods,
            )
            extra_m += ench_dmg
            ench_src = "meteor_enchant" if "meteor_enchant" in self.item_ids else "protobelt_enchant"
            self.proc_tracker.damage_by_source[ench_src] = (
                self.proc_tracker.damage_by_source.get(ench_src, 0.0) + ench_dmg
            )

        # Declarative item & rune procs gated strictly by EffectTrigger (excluding DoT ticks)
        ev_triggers: set[EffectTrigger] = {EffectTrigger.ANY_HIT}
        if is_aa:
            ev_triggers.add(EffectTrigger.BASIC_ATTACK)
        if is_ability:
            ev_triggers.add(EffectTrigger.ABILITY)
        if did_cc:
            ev_triggers.add(EffectTrigger.CC)
        if did_dash:
            ev_triggers.add(EffectTrigger.DASH)
        if is_aa and "lich_bane" in self.item_ids and "ludens_echo" in self.item_ids and self.elapsed >= self.proc_tracker.ready_at.get("ludens_echo", 0.0):
            # Wild Rift Spellblade triggers Luden's Echo on Lich Bane AA without firing spell-only runes
            self.proc_tracker.ready_at["ludens_echo"] = self.elapsed + 9.0
            ld_dmg = calculate_damage(
                raw_damage=80.0 + 0.09 * ap,
                damage_type=DamageType.MAGICAL,
                target_resistance=target.magic_resist,
                penetration=mag_pen,
                modifiers=mods,
            ).final_damage
            extra_m += ld_dmg
            self.proc_tracker.damage_by_source["ludens_echo"] = (
                self.proc_tracker.damage_by_source.get("ludens_echo", 0.0) + ld_dmg
            )

        proc_res = self.proc_tracker.evaluate_hit(
            elapsed=self.elapsed,
            level=self.level,
            event_triggers=ev_triggers,
            is_ranged=is_ranged_champ,
            is_ap_champ=self.state.is_ap_champ,
            bonus_ad=bonus_ad,
            ap=ap,
            attacker_total_hp=s.total_health,
            attacker_bonus_hp=s.bonus_health,
            heal_and_shield_power=hsp,
            target_grievous_wounds=self.base_target.grievous_wounds,
            target_max_hp=target.max_hp,
            target_current_hp=self.current_hp,
            target_armor=target.armor,
            target_mr=target.magic_resist,
            phys_pen=phys_pen,
            mag_pen=mag_pen,
            modifiers=mods,
            pre_proc_hit_damage=(base_phys + base_mag + base_true + extra_p + extra_m),
        )
        extra_p += proc_res.physical_damage
        extra_m += proc_res.magical_damage
        extra_t += proc_res.true_damage
        self._tot_healing += proc_res.healing_done
        self._tot_shielding += proc_res.shielding_done
        if "grasp_of_the_undying" in proc_res.damage_by_source:
            self.state.grasp_bonus_hp += 10.0

        if "chain_assault" in self.rune_ids:
            if self.state.chain_assault_charges > 0:
                self.state.chain_assault_charges -= 1
                ca_raw = _level_scale(12.0, 38.0, self.level) + 0.03 * bonus_ad + 0.015 * ap
                ca_type = DamageType.MAGICAL if self.state.is_ap_champ else DamageType.PHYSICAL
                ca_dmg = calculate_damage(
                    raw_damage=ca_raw,
                    damage_type=ca_type,
                    target_resistance=target.resistance_for(ca_type),
                    penetration=mag_pen if ca_type == DamageType.MAGICAL else phys_pen,
                    modifiers=mods,
                ).final_damage
                self.proc_tracker.damage_by_source["chain_assault"] = (
                    self.proc_tracker.damage_by_source.get("chain_assault", 0.0) + ca_dmg
                )
                if ca_type == DamageType.MAGICAL:
                    extra_m += ca_dmg
                else:
                    extra_p += ca_dmg
            if is_ability and self.elapsed >= self.state.chain_assault_ready_at:
                self.state.chain_assault_ready_at = self.elapsed + 15.0
                self.state.chain_assault_charges = 2

        if self._has_burn_aura and not self._sunfire_started and "sunfire_aegis" in self.item_ids:
            self._sunfire_started = True
            immolate_raw = 18.0 + 1.0 * self.level + 0.01 * max(0.0, s.bonus_health)
            for offset in (1.0, 2.0, 3.0, 4.0, 5.0):
                self.event_queue.schedule(
                    self.elapsed + offset,
                    EventKind.DOT_TICK,
                    source_id="sunfire_aegis",
                    raw_damage=immolate_raw,
                    damage_type="magical",
                    description="Sunfire Immolate",
                )

        return base_phys + extra_p, base_mag + extra_m, base_true + extra_t

    def _advance_clock_only(self, dt: float) -> None:
        if dt > 0.0:
            self.elapsed += dt
            if self.mana_pool_enabled:
                self.current_mana = min(self.max_mana, self.current_mana + self.mana_regen_per_sec * dt)

    def _process_scheduled_tick(self, ev) -> None:
        calc = self.calculator()
        eff = calc.effective_stats
        target = self.step_target()
        mods = self.state.build_damage_modifiers(
            target,
            self.current_hp,
            elapsed_time=ev.timestamp,
            is_basic_ability=False,
            is_ultimate=False,
            effective_crit_chance=eff.base_stats.crit_chance,
        )
        if ev.kind == EventKind.DOT_TICK:
            dmg_type = DamageType(ev.damage_type)
            res_val = target.resistance_for(dmg_type)
            pen = eff.base_stats.to_penetration_profile(dmg_type)
            final = calculate_damage(
                raw_damage=ev.raw_damage,
                damage_type=dmg_type,
                target_resistance=res_val,
                penetration=pen,
                modifiers=mods,
            ).final_damage
            d_phys = final if dmg_type == DamageType.PHYSICAL else 0.0
            d_mag = final if dmg_type == DamageType.MAGICAL else 0.0
            d_true = final if dmg_type == DamageType.TRUE else 0.0
            if final > 0.0:
                self._tot_dot_dmg += final
                if ev.source_id:
                    self.proc_tracker.damage_by_source[ev.source_id] = (
                        self.proc_tracker.damage_by_source.get(ev.source_id, 0.0) + final
                    )
                self._accumulate_sustain(eff, d_phys, d_mag, d_true, is_basic_attack=False)
                self._record_event(
                    ComboActionType.DOT_TICK,
                    ev.description or "Damage Over Time",
                    ev.timestamp,
                    d_phys,
                    d_mag,
                    d_true,
                )
        elif ev.kind == EventKind.PROJECTILE_IMPACT:
            self._accumulate_sustain(
                eff,
                ev.phys_damage,
                ev.mag_damage,
                ev.true_damage,
                is_basic_attack=(ev.action_value == ComboActionType.AA.value),
            )
            act = ComboActionType(ev.action_value) if ev.action_value else ComboActionType.AA
            self._record_event(
                act,
                ev.description or "Projectile Impact",
                ev.timestamp,
                ev.phys_damage,
                ev.mag_damage,
                ev.true_damage,
            )
        elif ev.kind == EventKind.BUFF_EXPIRE:
            return
        elif ev.kind == EventKind.PASSIVE_TICK and self.options.dynamic_stacking:
            self._sync_mechanic_ctx(eff, action_kind="tick")
            self.mechanic.on_tick(self.mechanic_ctx)
            b_phys, b_mag, b_true = self._mitigate_mechanic_bonus(target, eff, mods)
            tot_b = b_phys + b_mag + b_true
            if tot_b > 0.0 or self.mechanic_ctx.healing_done > 0.0 or self.mechanic_ctx.shielding_done > 0.0:
                self._tot_dot_dmg += tot_b
                self._accumulate_sustain(eff, b_phys, b_mag, b_true, is_basic_attack=False)
                if tot_b > 0.0:
                    self._record_event(
                        ComboActionType.PASSIVE,
                        f"{self.champion.name} Passive Tick",
                        ev.timestamp,
                        b_phys,
                        b_mag,
                        b_true,
                    )
            if ev.timestamp + 1.0 <= 30.0:
                self.event_queue.schedule(
                    ev.timestamp + 1.0,
                    EventKind.PASSIVE_TICK,
                    source_id="champion_tick",
                    description="Passive Tick",
                )

    def advance_time(self, dt: float) -> None:
        if dt <= 0.0:
            return
        if self.event_queue.empty():
            self._advance_clock_only(dt)
            return
        target_time = self.elapsed + dt
        while True:
            next_t = self.event_queue.peek_time()
            if next_t is None or next_t > target_time + 1e-9:
                break
            ev = self.event_queue.pop_next()
            if ev is None:
                break
            self._advance_clock_only(max(0.0, ev.timestamp - self.elapsed))
            self._process_scheduled_tick(ev)
        self._advance_clock_only(max(0.0, target_time - self.elapsed))

    def _spell_mana_cost(self, ab, rank: int) -> float:
        if ab.slot == "passive" or not self.mana_pool_enabled:
            return 0.0
        if ab.mana_cost and any(c > 0.0 for c in ab.mana_cost):
            idx = max(0, min(len(ab.mana_cost) - 1, rank - 1))
            return ab.mana_cost[idx]
        # PLACEHOLDER: imported kits carry no mana costs (see docs/KNOWN_ISSUES.md). These are
        # assumed values, not game data; the kit audit flags affected champions as MANA_COST_MISSING.
        return PLACEHOLDER_ULT_MANA_COST if ab.slot == "r" else PLACEHOLDER_BASIC_MANA_COST

    def action_mana_cost(self, action: ComboActionType) -> float:
        if not self.mana_pool_enabled:
            return 0.0
        cost_map = {
            ComboActionType.Q: self._spell_mana_cost(self.kit.q, self.ranks.q),
            ComboActionType.W: self._spell_mana_cost(self.kit.w, self.ranks.w),
            ComboActionType.E_START: self._spell_mana_cost(self.kit.e, self.ranks.e),
            ComboActionType.R: self._spell_mana_cost(self.kit.r, self.ranks.r),
        }
        return cost_map.get(action, 0.0)

    def can_afford_action(self, action: ComboActionType) -> bool:
        return self.current_mana + 1e-6 >= self.action_mana_cost(action)

    def execute_step(self, step: ComboStep) -> float:
        """Execute a single step and return duration consumed."""
        self.advance_time(step.delay_seconds)
        if self.realistic.target_has_escaped(self.elapsed):
            return 0.0
        calc = self.calculator()
        target = self.step_target()
        eff = calc.effective_stats

        if step.action == ComboActionType.WAIT:
            return 0.0

        if step.action == ComboActionType.AA:
            eff_as = eff.effective_attack_speed if eff.effective_attack_speed > 0.0 else eff.base_stats.total_attack_speed
            use_timing = self.options.model_windup_and_projectile
            atk = (
                compute_attack_timing(
                    eff_as,
                    range_type=self.champion.range_type,
                    windup_ratio=self.options.attack_windup_ratio,
                )
                if use_timing
                else None
            )
            dt = self.realistic.record_downtime_delta(atk.period if atk is not None else (1.0 / max(0.2, eff_as)))
            impact_delay = atk.impact_offset if atk is not None else 0.0
            in_flight_after_cycle = bool(atk is not None and impact_delay > dt + 1e-9)
            if atk is not None:
                # Windup always finishes before projectile launch/hit.
                lead = atk.windup if in_flight_after_cycle else impact_delay
                self.advance_time(lead)
                calc = self.calculator()
                target = self.step_target()
                eff = calc.effective_stats

            crit_mode = self.options.crit_mode
            if self.options.dynamic_stacking:
                self._sync_mechanic_ctx(eff, action_kind="aa")
                self.mechanic.before_attack(self.mechanic_ctx)
                if self.mechanic_ctx.force_guaranteed_crit:
                    crit_mode = CritMode.GUARANTEED
                if (
                    ("sundered_sky" in self.item_ids and self.elapsed >= self.state.sundered_ready_at)
                    or ("fiendhunter_bolts" in self.item_ids and self.state.fiendhunter_charges > 0)
                ):
                    if "sundered_sky" in self.item_ids and self.elapsed >= self.state.sundered_ready_at:
                        self.state.sundered_ready_at = self.elapsed + 6.0
                    crit_mode = CritMode.GUARANTEED

            eff_crit = eff.effective_crit_chance or eff.base_stats.crit_chance
            crit_mode = resolve_stochastic_crit_mode(crit_mode, eff_crit, self._rng)
            mods = self.state.build_damage_modifiers(
                target,
                self.current_hp,
                elapsed_time=self.elapsed,
                is_basic_ability=False,
                is_ultimate=False,
                effective_crit_chance=eff_crit,
            )
            res = calc.basic_attack(target, crit_mode=crit_mode, modifiers=mods)
            phys, mag, true_d = self._apply_procs(
                calc, target, mods, res.physical_damage, res.magical_damage, res.true_damage, is_aa=True, is_ability=False, did_cc=False, did_dash=False
            )
            if self.options.dynamic_stacking:
                self.mechanic_ctx.hit_physical, self.mechanic_ctx.hit_magical, self.mechanic_ctx.hit_true = (
                    phys,
                    mag,
                    true_d,
                )
                self.mechanic.after_attack(self.mechanic_ctx)
                self._sync_mechanic_buffs()
                b_phys, b_mag, b_true = self._mitigate_mechanic_bonus(target, eff, mods)
                phys += b_phys
                mag += b_mag
                true_d += b_true
                self.mechanic.on_damage_dealt(self.mechanic_ctx, phys + mag + true_d)

            if in_flight_after_cycle and atk is not None:
                self.event_queue.schedule(
                    self.elapsed + atk.projectile_travel,
                    EventKind.PROJECTILE_IMPACT,
                    source_id=f"aa_proj_{self.state.aa_index}",
                    phys_damage=phys,
                    mag_damage=mag,
                    true_damage=true_d,
                    action_value=ComboActionType.AA.value,
                    description="Basic Attack (Projectile)",
                )
            else:
                self._accumulate_sustain(eff, phys, mag, true_d, is_basic_attack=True)
                self._record_event(ComboActionType.AA, "Basic Attack", self.elapsed, phys, mag, true_d)

            if self.options.dynamic_stacking:
                self.state.aa_index += 1
                self._maybe_trigger_data_passive(trigger_kind="aa", calc=calc, target=target, mods=mods)
                if "conqueror" in self.rune_ids:
                    self.state.conq_stacks = min(6, self.state.conq_stacks + 1)
                if "lethal_tempo" in self.rune_ids:
                    self.state.lt_stacks = min(6, self.state.lt_stacks + 1)
                if "phantom_dancer" in self.item_ids:
                    self.state.pd_stacks = min(4, self.state.pd_stacks + 1)
                if "yun_tal_wildarrows" in self.item_ids:
                    self.state.yuntal_stacks += 1
                if "black_cleaver" in self.item_ids:
                    self.state.cleaver_stacks = min(5, self.state.cleaver_stacks + 1)
                if "terminus" in self.item_ids:
                    if self.state.terminus_next_light:
                        self.state.terminus_next_light = False
                    else:
                        self.state.terminus_next_light = True
                        self.state.terminus_dark_stacks = min(3, self.state.terminus_dark_stacks + 1)
            remaining_dt = max(0.0, dt - ((atk.windup if in_flight_after_cycle else impact_delay) if atk is not None else 0.0))
            self.advance_time(remaining_dt)
            return dt

        slot_map = {
            ComboActionType.PASSIVE: (self.kit.passive, 1, False),
            ComboActionType.Q: (self.kit.q, self.ranks.q, False),
            ComboActionType.W: (self.kit.w, self.ranks.w, False),
            ComboActionType.E_START: (self.kit.e, self.ranks.e, False),
            ComboActionType.R: (self.kit.r, self.ranks.r, True),
        }
        if step.action not in slot_map:
            return 0.0

        ab, rank, is_ult = slot_map[step.action]
        mana_cost = self._spell_mana_cost(ab, rank)
        if self.mana_pool_enabled and mana_cost > self.current_mana + 1e-6:
            return 0.0
        if self.mana_pool_enabled:
            self.current_mana = max(0.0, self.current_mana - mana_cost)
            self._tot_mana_spent += mana_cost
        self.state.spellblade_armed = True
        if is_ult and self.options.dynamic_stacking:
            if "fiendhunter_bolts" in self.item_ids:
                self.state.fiendhunter_charges = 3
            if "malignance" in self.item_ids:
                self.state.malignance_shred_until = self.elapsed + 3.0
                if self.collect_events or self.options.model_windup_and_projectile:
                    self.event_queue.cancel_source("malignance_shred")
                    self.event_queue.schedule(
                        self.state.malignance_shred_until,
                        EventKind.BUFF_EXPIRE,
                        source_id="malignance_shred",
                        description="Malignance Shred Expire",
                    )
                calc = self.calculator()

        if ab.buff_attack_speed and self.options.dynamic_stacking:
            idx = max(0, min(len(ab.buff_attack_speed) - 1, rank - 1))
            self.state.buff_as_bonus = max(self.state.buff_as_bonus, ab.buff_attack_speed[idx])
            self.state.buff_as_until = max(self.state.buff_as_until, self.elapsed + 5.0)
            if self.collect_events or self.options.model_windup_and_projectile:
                self.event_queue.cancel_source("buff_as")
                self.event_queue.schedule(
                    self.state.buff_as_until,
                    EventKind.BUFF_EXPIRE,
                    source_id="buff_as",
                    description=f"{ability_display_name(self.kit.champion_id, ab.slot, ab.name)} AS Buff Expire",
                )
        if ab.buff_ad_pct and self.options.dynamic_stacking:
            idx = max(0, min(len(ab.buff_ad_pct) - 1, rank - 1))
            self.state.buff_ad_pct = max(self.state.buff_ad_pct, ab.buff_ad_pct[idx])
            self.state.buff_ad_until = max(self.state.buff_ad_until, self.elapsed + 8.0)
            if self.collect_events or self.options.model_windup_and_projectile:
                self.event_queue.cancel_source("buff_ad")
                self.event_queue.schedule(
                    self.state.buff_ad_until,
                    EventKind.BUFF_EXPIRE,
                    source_id="buff_ad",
                    description=f"{ability_display_name(self.kit.champion_id, ab.slot, ab.name)} AD Buff Expire",
                )

        is_skillshot = ability_is_skillshot(ab)
        hit_mult, did_hit = self.realistic.resolve_hit_multiplier(is_skillshot=is_skillshot)
        dt = self.realistic.record_downtime_delta(ab.cast_time)
        if not did_hit:
            self.advance_time(dt)
            return dt

        mods = self.state.build_damage_modifiers(
            target,
            self.current_hp,
            elapsed_time=self.elapsed,
            is_basic_ability=(not is_ult and ab.slot != "passive"),
            is_ultimate=is_ult,
            effective_crit_chance=eff.base_stats.crit_chance,
        )
        if self.options.dynamic_stacking:
            self._sync_mechanic_ctx(eff, action_kind="ability", ability_slot=ab.slot)
            self.mechanic.before_ability(self.mechanic_ctx)

        ab_crit_mode = resolve_stochastic_crit_mode(
            self.options.crit_mode,
            eff.effective_crit_chance or eff.base_stats.crit_chance,
            self._rng,
        )
        res = calc.cast_ability(ab, target, rank=rank, crit_mode=ab_crit_mode, modifiers=mods)
        amp = self.mechanic_ctx.damage_multiplier if self.options.dynamic_stacking else 1.0
        r_phys = res.physical_damage * amp
        r_mag = res.magical_damage * amp
        r_true = res.true_damage * amp
        if self.options.dynamic_stacking:
            # Abilities: mitigated damage before item procs (procs are applied later in this step).
            self.mechanic_ctx.hit_physical, self.mechanic_ctx.hit_magical, self.mechanic_ctx.hit_true = (
                r_phys,
                r_mag,
                r_true,
            )
            self.mechanic.after_ability(self.mechanic_ctx)
            self._sync_mechanic_buffs()
            b_phys, b_mag, b_true = self._mitigate_mechanic_bonus(target, eff, mods)
            r_phys += b_phys
            r_mag += b_mag
            r_true += b_true

        ab_timing = (
            compute_ability_timing(
                ab.cast_time,
                is_ranged_projectile=(
                    self.champion.range_type == AttackRangeType.RANGED
                    and is_skillshot
                    and ab.slot != "passive"
                ),
            )
            if self.options.model_windup_and_projectile
            else None
        )

        if res.total_damage > 0.0 or (r_phys + r_mag + r_true) > 0.0 or ab.buff_attack_speed or ab.buff_ad_pct or ab.applies_cc or ab.is_dash:
            phys, mag, true_d = self._apply_procs(
                calc,
                target,
                mods,
                r_phys,
                r_mag,
                r_true,
                is_aa=False,
                is_ability=(ab.slot != "passive"),
                did_cc=ab.applies_cc,
                did_dash=ab.is_dash,
            )
            if is_ult and "malignance" in self.item_ids:
                mag_pen = eff.base_stats.to_penetration_profile(DamageType.MAGICAL)
                fog_dmg = calculate_damage(
                    raw_damage=(60.0 + 0.05 * eff.effective_ap) * 3.0,
                    damage_type=DamageType.MAGICAL,
                    target_resistance=target.magic_resist,
                    penetration=mag_pen,
                    modifiers=mods,
                ).final_damage
                mag += fog_dmg
            if hit_mult < 1.0:
                phys *= hit_mult
                mag *= hit_mult
                true_d *= hit_mult
            if self.options.dynamic_stacking:
                self.mechanic.on_damage_dealt(self.mechanic_ctx, phys + mag + true_d)
            ab_label = ability_display_name(self.kit.champion_id, ab.slot, ab.name)  # display text only
            desc = ab_label if not self.collect_events else f"{ab_label} ({ab.slot.upper()} R{rank})"
            if ab_timing is not None and ab_timing.projectile_travel > 0.0 and (phys + mag + true_d) > 0.0:
                self.event_queue.schedule(
                    self.elapsed + ab_timing.impact_offset,
                    EventKind.PROJECTILE_IMPACT,
                    source_id=f"spell_{ab.slot}_{self.state.hit_count}",
                    phys_damage=phys,
                    mag_damage=mag,
                    true_damage=true_d,
                    action_value=step.action.value,
                    description=desc,
                )
            else:
                impact_ts = self.elapsed + (ab_timing.cast_time if ab_timing is not None else 0.0)
                if ab_timing is not None and ab_timing.cast_time > 0.0:
                    self.advance_time(ab_timing.cast_time)
                    impact_ts = self.elapsed
                self._accumulate_sustain(eff, phys, mag, true_d, is_basic_attack=False)
                self._record_event(step.action, desc, impact_ts, phys, mag, true_d)
                if self.options.dynamic_stacking and ab.slot != "passive":
                    self._maybe_trigger_data_passive(trigger_kind="ability", calc=calc, target=target, mods=mods)
                if self.options.dynamic_stacking:
                    if "conqueror" in self.rune_ids and res.total_damage > 0.0:
                        self.state.conq_stacks = min(6, self.state.conq_stacks + 1)
                    if "spear_of_shojin" in self.item_ids:
                        self.state.shojin_stacks = min(4, self.state.shojin_stacks + 1)
                    if "black_cleaver" in self.item_ids and phys > 0.0:
                        self.state.cleaver_stacks = min(5, self.state.cleaver_stacks + 1)
                if ab_timing is not None:
                    self.advance_time(max(0.0, dt - ab_timing.cast_time))
                    return dt
            if ab_timing is not None and ab_timing.projectile_travel > 0.0:
                if self.options.dynamic_stacking and ab.slot != "passive":
                    self._maybe_trigger_data_passive(trigger_kind="ability", calc=calc, target=target, mods=mods)
                if self.options.dynamic_stacking:
                    if "conqueror" in self.rune_ids and res.total_damage > 0.0:
                        self.state.conq_stacks = min(6, self.state.conq_stacks + 1)
                    if "spear_of_shojin" in self.item_ids:
                        self.state.shojin_stacks = min(4, self.state.shojin_stacks + 1)
                    if "black_cleaver" in self.item_ids and phys > 0.0:
                        self.state.cleaver_stacks = min(5, self.state.cleaver_stacks + 1)
        elif self.options.dynamic_stacking and (
            self.mechanic_ctx.shielding_done > 0.0 or self.mechanic_ctx.healing_done > 0.0
        ):
            self._accumulate_sustain(eff, 0.0, 0.0, 0.0, is_basic_attack=False)

        self.advance_time(dt)
        return dt

    def finalize(self) -> ComboSimulationResult:
        duration = max(self.elapsed, 1e-9) if self.events or self._tot_cnt > 0 else 0.0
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
        verif_report = (
            assess_simulation_verification(
                self.champion,
                self.kit,
                self.items,
                self.runes,
                has_bespoke_plugin=self._is_custom_mechanic,
                is_dedicated_kit=False,
                combat_mode=self.options.combat_mode.value,
            )
            if self.collect_events
            else None
        )
        proc_attr = (
            {k: round(v, 2) for k, v in self.proc_tracker.damage_by_source.items() if v > 0.0}
            if self.collect_events
            else {}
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
            dot_damage=round(self._tot_dot_dmg, 2),
            mana_spent=round(self._tot_mana_spent, 1),
            mana_remaining=round(self.current_mana, 1),
            events=self.events,
            proc_damage_by_source=proc_attr,
            combat_mode=self.options.combat_mode.value,
            missed_actions=self.realistic.missed_actions,
            downtime_seconds=round(self.realistic.downtime_seconds, 4),
            mode_assumptions=self.realistic.assumptions() if self.collect_events else [],
            verification=verif_report,
        )

    def drain_pending_projectiles(self) -> None:
        """Advance clock to resolve any in-flight projectile impacts at the end of a manual combo."""
        while True:
            next_t = self.event_queue.peek_time()
            if next_t is None:
                break
            ev = self.event_queue.pop_next()
            if ev is None:
                break
            if ev.kind == EventKind.PROJECTILE_IMPACT:
                self._advance_clock_only(max(0.0, ev.timestamp - self.elapsed))
                self._process_scheduled_tick(ev)


def simulate_generic_combo(
    champion: ChampionDefinition,
    kit: GenericChampionKitDefinition,
    steps: Sequence[ComboStep],
    *,
    level: int = 15,
    items: Sequence[ItemDefinition] = (),
    runes: Sequence[RuneDefinition] = (),
    ranks: GenericSkillRanks | None = None,
    target: TargetProfile | None = None,
    options: SimulationOptions | None = None,
    collect_events: bool = True,
) -> ComboSimulationResult:
    """Simulate a fixed chronological combo for any generic champion kit."""
    executor = _GenericComboExecutor(
        champion=champion,
        kit=kit,
        level=level,
        items=items,
        runes=runes,
        ranks=ranks or GenericSkillRanks(),
        target=target or TargetProfile(),
        options=options or SimulationOptions(),
        collect_events=collect_events,
    )
    for step in steps:
        executor.execute_step(step)
    if executor.options.model_windup_and_projectile:
        executor.drain_pending_projectiles()
    return executor.finalize()


def _ability_has_payload(ab) -> bool:
    return bool(ab.components or ab.buff_attack_speed or ab.buff_ad_pct or ab.buff_ap_pct)


def _ability_is_execute(ab) -> bool:
    return any(
        comp.target_missing_hp_ratio > 0.0 or comp.max_missing_hp_multiplier > 1.0
        for comp in ab.components
    )


def _ability_priority_key(ab) -> tuple[int, int, int, int]:
    """Order Q/W/E cleanly: AS/AD buffs first, then Dash/CC setup, then highest burst."""
    has_buff = 1 if (ab.buff_attack_speed or ab.buff_ad_pct or ab.buff_ap_pct) else 0
    is_setup = 1 if (ab.is_dash or ab.applies_cc) else 0
    slot_bias = {"q": 3, "e": 2, "w": 1}.get(ab.slot, 0)
    return (-has_buff, -is_setup, -len(ab.components), -slot_bias)


def simulate_generic_timed_fight(
    champion: ChampionDefinition,
    kit: GenericChampionKitDefinition,
    fight_duration_seconds: float,
    *,
    level: int = 15,
    items: Sequence[ItemDefinition] = (),
    runes: Sequence[RuneDefinition] = (),
    ranks: GenericSkillRanks | None = None,
    target: TargetProfile | None = None,
    options: SimulationOptions | None = None,
    include_r: bool = True,
    collect_events: bool = True,
) -> ComboSimulationResult:
    """Simulate a fighting-style and ability-aware fight over a fixed time window."""
    if fight_duration_seconds <= 0.0:
        raise ValueError(f"fight_duration_seconds must be positive, got {fight_duration_seconds}")

    style = classify_combat_style(kit)
    executor = _GenericComboExecutor(
        champion=champion,
        kit=kit,
        level=level,
        items=items,
        runes=runes,
        ranks=ranks or GenericSkillRanks(),
        target=target or TargetProfile(),
        options=options or SimulationOptions(),
        collect_events=collect_events,
    )

    ready_at: dict[str, float] = {"q": 0.0, "w": 0.0, "e": 0.0}
    r_ready_at = 0.0 if include_r else 1e9
    next_aa_at = 0.0
    passive_used = False
    basic_casts = 0
    aa_casts = 0
    weave_aa_pending = False

    basic_order = sorted(
        (
            ab
            for ab in (kit.q, kit.w, kit.e)
            if _ability_has_payload(ab) or executor.mechanic.provides_utility_cast(ab.slot)
        ),
        key=_ability_priority_key,
    )
    step_by_slot = {"q": _STEP_Q, "w": _STEP_W, "e": _STEP_E_START}
    r_has_payload = _ability_has_payload(kit.r)
    r_is_execute = _ability_is_execute(kit.r)
    r_is_steroid = bool(kit.r.buff_attack_speed or kit.r.buff_ad_pct or kit.r.buff_ap_pct)
    has_spellblade = bool({"trinity_force", "lich_bane", "essence_reaver", "iceborn_gauntlet"} & executor.item_ids)
    # Continuous basic-attack budget per fighting style
    # - AUTO_DPS_CARRY: unlimited continuous AA uptime
    # - ABILITY_FIGHTER: 1 AA weave per ability cast (continuous AA belongs to AUTO_DPS_CARRY)
    # - ABILITY_ASSASSIN: 1-2 burst AA weaves (dash/combo -> weave -> execute), no ADC AA duels
    # - ARTILLERY_MAGE: 1 AA weave per 5s window (or 2 weaves if building Spellblade), no AS turret spam
    # - TANK_VANGUARD: 1 AA weave per ability cast (up to 3 per 5s window)
    passive_cd = (kit.passive.cooldown[0] if kit.passive.cooldown else 0.0)
    passive_trig = getattr(kit.passive, "passive_trigger", "once")
    passive_is_periodic = bool(kit.passive.components) and (passive_trig == "cooldown" or passive_cd >= 1.5)
    passive_ready_at = 0.0
    has_aa_passive = (
        type(executor.mechanic).before_attack is not ChampionMechanic.before_attack
        or type(executor.mechanic).after_attack is not ChampionMechanic.after_attack
        or passive_trig in ("on_aa", "every_n_aas")
    )
    if style == CombatStyle.AUTO_DPS_CARRY:
        max_aas = 999
    elif style == CombatStyle.ARTILLERY_MAGE:
        max_aas = max(2, int(fight_duration_seconds // 1.75)) if (has_spellblade or has_aa_passive) else 1
    elif style == CombatStyle.ABILITY_ASSASSIN:
        max_aas = max(2, int(round(0.4 * fight_duration_seconds)))
    elif style == CombatStyle.TANK_VANGUARD:
        max_aas = max(3, int(round(0.6 * fight_duration_seconds)))
    else:  # ABILITY_FIGHTER
        max_aas = max(4, int(round(0.8 * fight_duration_seconds)))

    init_gap = executor.realistic.initial_engagement_delay()
    if init_gap > 0.0:
        executor.advance_time(init_gap)
        next_aa_at = max(next_aa_at, executor.elapsed)
    escape_cap = (
        executor.realistic.profile.target_escape_after_seconds
        if (executor.realistic.is_realistic and executor.realistic.profile.target_escape_after_seconds is not None)
        else fight_duration_seconds
    )
    effective_limit = min(fight_duration_seconds, escape_cap)

    while executor.elapsed < effective_limit:
        if executor.realistic.target_has_escaped(executor.elapsed):
            break
        cc_pause = executor.realistic.check_cc_disruption(executor.elapsed)
        if cc_pause > 0.0:
            executor.advance_time(cc_pause)
            next_aa_at = max(next_aa_at, executor.elapsed)
            continue

        eff = executor.calculator().effective_stats
        now = executor.elapsed

        if kit.passive.components and passive_trig == "once" and now >= passive_ready_at:
            passive_ready_at = (now + passive_cd) if passive_is_periodic else 1e9
            executor.execute_step(_STEP_PASSIVE)
            continue
        if kit.passive.components and passive_trig == "cooldown" and now >= passive_ready_at:
            passive_ready_at = now + max(1.5, passive_cd)
            executor.execute_step(_STEP_PASSIVE)
            continue

        # 1. Steroid Ultimates (Yi R, Vayne R, Aatrox R, Nasus R) open immediately;
        #    Execute Ultimates (Garen R, Jinx R, Veigar R, Pyke R) wait until target < 55% HP or combo primed.
        r_ready = include_r and r_has_payload and now >= r_ready_at and executor.can_afford_action(_STEP_R.action)
        if r_ready:
            hp_frac = executor.current_hp / executor.initial_hp if executor.initial_hp > 0.0 else 1.0
            should_fire_r = (
                r_is_steroid
                or not r_is_execute
                or hp_frac <= 0.55
                or basic_casts >= 2
                or now >= max(0.5, fight_duration_seconds - 1.0)
            )
            if should_fire_r:
                dt = executor.execute_step(_STEP_R)
                r_ready_at = now + (eff.r_cooldown or 50.0)
                next_aa_at = max(next_aa_at, now + dt) if not kit.r.aa_reset else now + dt
                if not r_is_steroid and style != CombatStyle.AUTO_DPS_CARRY:
                    weave_aa_pending = True
                continue

        # 2. If Spellblade or assassin/fighter weave AA is queued and ready, weave before next non-buff spell
        if (
            style in (CombatStyle.ABILITY_ASSASSIN, CombatStyle.ABILITY_FIGHTER, CombatStyle.TANK_VANGUARD)
            and weave_aa_pending
            and now >= next_aa_at
            and aa_casts < max_aas
            and (has_spellblade or basic_casts > 0)
        ):
            dt = executor.execute_step(_STEP_AA)
            next_aa_at = now + dt
            weave_aa_pending = False
            aa_casts += 1
            continue

        # 3. Priority-ordered basic abilities (Buffs -> Dash/CC setup -> Primary damage)
        casted_basic = False
        for ab in basic_order:
            slot = ab.slot
            if now >= ready_at[slot] and executor.can_afford_action(step_by_slot[slot].action):
                dt = executor.execute_step(step_by_slot[slot])
                base_cd = (
                    eff.q_cooldown if slot == "q" else (eff.w_cooldown if slot == "w" else eff.e_cooldown)
                )
                ready_at[slot] = now + (base_cd or 6.0)
                next_aa_at = max(next_aa_at, now + dt) if not ab.aa_reset else now + dt
                basic_casts += 1
                weave_aa_pending = True
                casted_basic = True
                break
        if casted_basic:
            continue

        # 4. Auto-attack cadence governed cleanly by CombatStyle
        allow_aa = False
        if aa_casts < max_aas:
            if style == CombatStyle.AUTO_DPS_CARRY:
                allow_aa = True
            elif style == CombatStyle.ARTILLERY_MAGE:
                allow_aa = weave_aa_pending and (
                    has_aa_passive
                    or (has_spellblade and executor.state.spellblade_armed and now >= executor.state.spellblade_ready_at)
                    or aa_casts == 0
                )
            else:
                allow_aa = weave_aa_pending

        if allow_aa and now >= next_aa_at:
            dt = executor.execute_step(_STEP_AA)
            next_aa_at = now + dt
            weave_aa_pending = False
            aa_casts += 1
            continue

        wait_targets: list[float] = [effective_limit]
        for ab in basic_order:
            act = step_by_slot[ab.slot].action
            if executor.can_afford_action(act):
                if ready_at[ab.slot] > now:
                    wait_targets.append(ready_at[ab.slot])
            elif executor.mana_regen_per_sec > 0.0:
                needed = executor.action_mana_cost(act) - executor.current_mana
                mana_ready = now + max(1e-4, needed / executor.mana_regen_per_sec)
                wait_targets.append(max(ready_at[ab.slot], mana_ready))
        if include_r and r_has_payload:
            if executor.can_afford_action(_STEP_R.action):
                if r_ready_at > now:
                    wait_targets.append(r_ready_at)
            elif executor.mana_regen_per_sec > 0.0:
                needed_r = executor.action_mana_cost(_STEP_R.action) - executor.current_mana
                wait_targets.append(max(r_ready_at, now + max(1e-4, needed_r / executor.mana_regen_per_sec)))
        if allow_aa and next_aa_at > now:
            wait_targets.append(next_aa_at)
        q_next = executor.event_queue.peek_time()
        if q_next is not None and q_next > now + 1e-6:
            wait_targets.append(q_next)
        cc_wake = executor.realistic.pending_cc_time(now, effective_limit)
        if cc_wake is not None:
            wait_targets.append(cc_wake)
        next_ready = min(wait_targets)
        if next_ready <= now + 1e-9:
            break
        executor.advance_time(next_ready - now)

    return executor.finalize()
