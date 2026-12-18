"""Phase 4 (Champion #2): Chronological combo & timed-fight simulator for Hwei."""

from collections.abc import Sequence
import random

from wr_damage_lab.champions import (
    HweiCalculator,
    HweiKitDefinition,
    HweiSkillRanks,
    TargetProfile,
)
from wr_damage_lab.engine import DamageModifiers, DamageType, EnemyDefenseTracker, calculate_damage
from wr_damage_lab.models import (
    AttackRangeType,
    ChampionDefinition,
    ItemDefinition,
    RuneDefinition,
    StatBlock,
    aggregate_champion_stats,
    assess_simulation_verification,
)
from wr_damage_lab.simulator.models import (
    ComboActionType,
    ComboSimulationResult,
    ComboStep,
    DamageBreakdownTotals,
    DamageEvent,
)
from wr_damage_lab.simulator.timing import (
    RealisticCombatTracker,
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


def _gathering_storm_ap(game_minutes: float) -> float:
    if game_minutes < 3.0:
        return 0.0
    tiers = int(game_minutes // 3.0)
    return float(sum(2 * (t + 1) for t in range(1, tiers + 1)))


class _HweiCombatState:
    """Mutable combat state tracked across Hwei's chronological combo timeline."""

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

        self.hit_count = 0
        self.conq_stacks = 0
        self.we_charges = 0
        self.cc_until = -1.0

        # Passive: Signature of the Visionary
        self.passive_mark_slot: str | None = None
        self.passive_mark_expires_at = -1.0

        # Item & Rune proc cooldown trackers
        self.spellblade_armed = False
        self.spellblade_ready_at = 0.0
        self.ludens_ready_at = 0.0
        self.horizon_active = False
        self.malignance_shred_until = -1.0
        self.liandrys_first_hit_at: float | None = None
        self.riftmaker_first_hit_at: float | None = None
        self.enchant_triggered = False

        self.comet_ready_at = 0.0
        self.electrocute_hits: list[float] = []
        self.electrocute_ready_at = 0.0
        self.dark_harvest_ready_at = 0.0
        self.scorch_ready_at = 0.0
        self.cheap_shot_ready_at = 0.0
        self.chain_assault_charges = 0
        self.chain_assault_ready_at = 0.0

    def active_bonus_stats(self, *, elapsed_time: float) -> StatBlock:
        """Compute dynamic AP, haste, and magic shred active at the current timestamp."""
        static_blk = static_build_bonus_stats(
            self.item_ids,
            self.rune_ids,
            level=self.level,
            is_ap=True,
            options=self.options,
        )
        blocks: list[StatBlock] = [static_blk]

        if "conqueror" in self.rune_ids and self.conq_stacks > 0:
            ap_per_stack = _level_scale(3.0, 9.0, self.level)
            blocks.append(StatBlock(ability_power=ap_per_stack * self.conq_stacks))

        if "malignance" in self.item_ids and elapsed_time <= self.malignance_shred_until:
            blocks.append(StatBlock(flat_magic_reduction=10.0))

        return blocks[0] if len(blocks) == 1 else StatBlock.combine(blocks)

    def build_damage_modifiers(
        self,
        target: TargetProfile,
        current_hp: float,
        *,
        elapsed_time: float,
        is_ability: bool,
        is_ultimate: bool,
    ) -> DamageModifiers:
        """Compute active pre-mitigation multipliers for Hwei's current hit."""
        pre_mults: list[float] = []

        if "coup_de_grace" in self.rune_ids and (current_hp / target.max_hp) < 0.40:
            pre_mults.append(1.08)

        if "cut_down" in self.rune_ids and (current_hp / target.max_hp) > 0.60:
            pre_mults.append(1.08)

        if "giant_slayer" in self.rune_ids and target.bonus_hp > 0.0:
            gs_bonus = min(0.12, 0.12 * (target.bonus_hp / 1500.0))
            pre_mults.append(1.0 + gs_bonus)

        if "last_stand" in self.rune_ids and self.options.attacker_hp_pct < 0.60:
            progress = max(0.0, min(1.0, (0.60 - self.options.attacker_hp_pct) / 0.30))
            pre_mults.append(1.05 + 0.06 * progress)

        if "battle_zeal" in self.rune_ids and is_ability and not is_ultimate:
            zeal_stacks = min(3, int(elapsed_time))
            if zeal_stacks > 0:
                pre_mults.append(1.0 + 0.02 * zeal_stacks)

        if "axiom_arcanist" in self.rune_ids and is_ultimate:
            pre_mults.append(1.05)

        if "horizon_focus" in self.item_ids and self.horizon_active:
            pre_mults.append(1.10)

        if "infinity_orb" in self.item_ids and is_ability and (current_hp / target.max_hp) < 0.40:
            pre_mults.append(1.20)

        if "liandrys_torment" in self.item_ids and self.liandrys_first_hit_at is not None:
            ramp_secs = min(3, int(elapsed_time - self.liandrys_first_hit_at))
            if ramp_secs > 0:
                pre_mults.append(1.0 + 0.02 * ramp_secs)

        if "riftmaker" in self.item_ids and self.riftmaker_first_hit_at is not None:
            ramp_secs = min(4, int(elapsed_time - self.riftmaker_first_hit_at))
            if ramp_secs > 0:
                pre_mults.append(1.0 + 0.02 * ramp_secs)

        if "immortal_treads" in self.item_ids and self.options.attacker_hp_pct > 0.50:
            pre_mults.append(1.05)

        return DamageModifiers(pre_mitigation_multipliers=pre_mults)


class _HweiComboExecutor:
    """Chronological execution engine shared by fixed-combo and timed Hwei fights."""

    def __init__(
        self,
        *,
        champion: ChampionDefinition,
        kit: HweiKitDefinition,
        level: int,
        items: Sequence[ItemDefinition],
        runes: Sequence[RuneDefinition],
        ranks: HweiSkillRanks,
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

        self.state = _HweiCombatState(
            level=level,
            item_ids=self.item_ids,
            rune_ids=self.rune_ids,
            options=options,
        )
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
        self.total_gold_cost = sum(i.cost for i in items)
        self._validated_once = False
        self._calc_cache: dict[tuple[int, bool], HweiCalculator] = {}
        self._rng = random.Random(options.crit_rng_seed) if options.crit_rng_seed is not None else None
        self.realistic = RealisticCombatTracker(
            combat_mode=options.combat_mode,
            profile=options.realistic_profile,
            is_melee=(champion.range_type == AttackRangeType.MELEE),
            sample_rng=self._rng,
        )

        self.totals = DamageBreakdownTotals()
        self.by_action: dict[str, DamageBreakdownTotals] = {}
        self.events: list[DamageEvent] = []

    def step_target(self) -> TargetProfile:
        return TargetProfile(
            max_hp=self.base_target.max_hp,
            current_hp=self.current_hp,
            armor=self.base_target.armor,
            magic_resist=self.base_target.magic_resist,
            bonus_hp=self.base_target.bonus_hp,
        )

    def calculator(self) -> HweiCalculator:
        has_mal = "malignance" in self.item_ids and self.elapsed <= self.state.malignance_shred_until
        key = (self.state.conq_stacks, has_mal)
        cached = self._calc_cache.get(key)
        if cached is not None:
            return cached

        extra = self.state.active_bonus_stats(elapsed_time=self.elapsed)
        agg = aggregate_champion_stats(
            champion=self.champion,
            level=self.level,
            items=self.items,
            runes=self.runes,
            extra_stats=extra,
            attack_speed_cap=self.options.attack_speed_cap,
            validate_loadout=not self._validated_once,
        )
        self._validated_once = True
        calc = HweiCalculator(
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
            is_ranged=True,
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

        self.totals.physical += phys
        self.totals.magical += mag
        self.totals.true += true_dmg
        self.totals.total += total
        self.totals.count += 1

        bucket = self.by_action.setdefault(action.value, DamageBreakdownTotals())
        bucket.physical += phys
        bucket.magical += mag
        bucket.true += true_dmg
        bucket.total += total
        bucket.count += 1

    def _apply_hit_procs(
        self,
        calc: HweiCalculator,
        target: TargetProfile,
        mods: DamageModifiers,
        base_phys: float,
        base_mag: float,
        base_true: float,
        *,
        is_aa: bool,
        is_ability: bool,
        did_cc: bool,
    ) -> tuple[float, float, float]:
        extra_p = 0.0
        extra_m = 0.0
        extra_t = 0.0
        self.state.hit_count += 1

        mag_pen = calc.effective_stats.base_stats.to_penetration_profile(DamageType.MAGICAL)
        phys_pen = calc.effective_stats.base_stats.to_penetration_profile(DamageType.PHYSICAL)
        ap = calc.effective_stats.effective_ap
        bonus_ad = calc.effective_stats.base_stats.bonus_ad

        # WE Stirring Lights charge (applied cleanly on abilities or basic attacks)
        if self.state.we_charges > 0:
            self.state.we_charges -= 1
            we_res = calc.we_stirring_lights_hit(target, modifiers=mods)
            extra_m += we_res.magical_damage

        if is_aa and "lich_bane" in self.item_ids and self.state.spellblade_armed and self.elapsed >= self.state.spellblade_ready_at:
            self.state.spellblade_armed = False
            self.state.spellblade_ready_at = self.elapsed + 1.5
            lb_raw = 0.75 * calc.effective_stats.base_stats.base_ad + 0.50 * ap
            extra_m += calculate_damage(
                raw_damage=lb_raw,
                damage_type=DamageType.MAGICAL,
                target_resistance=target.magic_resist,
                penetration=mag_pen,
                modifiers=mods,
            ).final_damage

        if self.options.dynamic_stacking:
            if (is_ability or (is_aa and "lich_bane" in self.item_ids)) and "ludens_echo" in self.item_ids and self.elapsed >= self.state.ludens_ready_at:
                self.state.ludens_ready_at = self.elapsed + 9.0
                luden_raw = 80.0 + 0.09 * ap
                extra_m += calculate_damage(
                    raw_damage=luden_raw,
                    damage_type=DamageType.MAGICAL,
                    target_resistance=target.magic_resist,
                    penetration=mag_pen,
                    modifiers=mods,
                ).final_damage

            if is_ability and "liandrys_torment" in self.item_ids:
                if self.state.liandrys_first_hit_at is None:
                    self.state.liandrys_first_hit_at = self.elapsed
                # 2% target max HP magic burn per spell
                extra_m += calculate_damage(
                    raw_damage=0.02 * target.max_hp,
                    damage_type=DamageType.MAGICAL,
                    target_resistance=target.magic_resist,
                    penetration=mag_pen,
                    modifiers=mods,
                ).final_damage

            if "riftmaker" in self.item_ids and self.state.riftmaker_first_hit_at is None:
                self.state.riftmaker_first_hit_at = self.elapsed

        if not self.state.enchant_triggered and (
            "protobelt_enchant" in self.item_ids or "meteor_enchant" in self.item_ids
        ):
            self.state.enchant_triggered = True
            extra_m += enchantment_active_burst_damage(
                self.item_ids,
                level=self.level,
                effective_ap=ap,
                target_max_hp=target.max_hp,
                target_mr=target.magic_resist,
                mag_pen=mag_pen,
                modifiers=mods,
            )

            if is_ability and "horizon_focus" in self.item_ids:
                self.state.horizon_active = True

            if is_ability and "arcane_comet" in self.rune_ids and self.elapsed >= self.state.comet_ready_at:
                comet_cd = max(8.0, 16.0 - ((8.0 / 14.0) * (self.level - 1)))
                self.state.comet_ready_at = self.elapsed + comet_cd
                comet_raw = _level_scale(15.0, 100.0, self.level) + 0.10 * bonus_ad + 0.05 * ap
                extra_m += calculate_damage(
                    raw_damage=comet_raw,
                    damage_type=DamageType.MAGICAL,
                    target_resistance=target.magic_resist,
                    penetration=mag_pen,
                    modifiers=mods,
                ).final_damage

            if "electrocute" in self.rune_ids and self.elapsed >= self.state.electrocute_ready_at:
                self.state.electrocute_hits = [t for t in self.state.electrocute_hits if (self.elapsed - t) <= 3.0]
                self.state.electrocute_hits.append(self.elapsed)
                if len(self.state.electrocute_hits) >= 3:
                    self.state.electrocute_hits.clear()
                    self.state.electrocute_ready_at = self.elapsed + max(13.0, _level_scale(20.0, 13.0, self.level))
                    elec_raw = _level_scale(40.0, 194.0, self.level) + 0.35 * bonus_ad + 0.20 * ap
                    extra_m += calculate_damage(
                        raw_damage=elec_raw,
                        damage_type=DamageType.MAGICAL,
                        target_resistance=target.magic_resist,
                        penetration=mag_pen,
                        modifiers=mods,
                    ).final_damage

            if (
                "dark_harvest" in self.rune_ids
                and (self.current_hp / target.max_hp) < 0.50
                and self.elapsed >= self.state.dark_harvest_ready_at
            ):
                self.state.dark_harvest_ready_at = self.elapsed + 20.0
                dh_raw = 35.0 + 0.10 * bonus_ad + 0.05 * ap
                extra_m += calculate_damage(
                    raw_damage=dh_raw,
                    damage_type=DamageType.MAGICAL,
                    target_resistance=target.magic_resist,
                    penetration=mag_pen,
                    modifiers=mods,
                ).final_damage

            if is_ability and "scorch" in self.rune_ids and self.elapsed >= self.state.scorch_ready_at:
                self.state.scorch_ready_at = self.elapsed + 10.0
                extra_m += calculate_damage(
                    raw_damage=_level_scale(17.0, 38.0, self.level),
                    damage_type=DamageType.MAGICAL,
                    target_resistance=target.magic_resist,
                    penetration=mag_pen,
                    modifiers=mods,
                ).final_damage

            if did_cc and "cheap_shot" in self.rune_ids and self.elapsed >= self.state.cheap_shot_ready_at:
                self.state.cheap_shot_ready_at = self.elapsed + 5.0
                extra_t += _level_scale(10.0, 45.0, self.level)

            if "chain_assault" in self.rune_ids:
                if self.state.chain_assault_charges > 0:
                    self.state.chain_assault_charges -= 1
                    ca_raw = _level_scale(12.0, 38.0, self.level) + 0.03 * bonus_ad + 0.015 * ap
                    extra_p += calculate_damage(
                        raw_damage=ca_raw,
                        damage_type=DamageType.PHYSICAL,
                        target_resistance=target.armor,
                        penetration=phys_pen,
                        modifiers=mods,
                    ).final_damage
                if is_ability and self.elapsed >= self.state.chain_assault_ready_at:
                    self.state.chain_assault_ready_at = self.elapsed + 15.0
                    self.state.chain_assault_charges = 2

            if "first_strike" in self.rune_ids and self.elapsed <= 3.0:
                extra_t += 0.07 * (base_phys + base_mag + base_true + extra_p + extra_m)

        return base_phys + extra_p, base_mag + extra_m, base_true + extra_t

    def _handle_signature_passive(self, slot: str, target: TargetProfile, mods: DamageModifiers) -> None:
        if (
            self.state.passive_mark_slot is not None
            and self.elapsed <= self.state.passive_mark_expires_at
            and self.state.passive_mark_slot != slot
        ):
            self.state.passive_mark_slot = None
            self.state.passive_mark_expires_at = -1.0
            calc = self.calculator()
            p_res = calc.passive_signature(target, modifiers=mods)
            p_true = 0.07 * p_res.magical_damage if (self.options.dynamic_stacking and "first_strike" in self.rune_ids and self.elapsed <= 3.0) else 0.0
            det_time = self.elapsed + self.kit.passive.detonation_delay_seconds
            self._record_event(
                ComboActionType.PASSIVE,
                "Signature of the Visionary (Passive)",
                det_time,
                0.0,
                p_res.magical_damage,
                p_true,
            )
            if self.options.dynamic_stacking and "conqueror" in self.rune_ids:
                self.state.conq_stacks = min(6, self.state.conq_stacks + 1)
        else:
            self.state.passive_mark_slot = slot
            self.state.passive_mark_expires_at = self.elapsed + self.kit.passive.mark_duration_seconds

    def execute_step(self, step: ComboStep) -> float:
        """Execute a single Hwei combo step and return elapsed cast/attack duration."""
        self.elapsed += step.delay_seconds
        if self.realistic.target_has_escaped(self.elapsed):
            return 0.0
        calc = self.calculator()
        target = self.step_target()

        if step.action == ComboActionType.WAIT:
            return 0.0

        if step.action == ComboActionType.WE:
            self.state.we_charges = self.kit.w.we.charges
            self.state.spellblade_armed = True
            self._record_event(ComboActionType.WE, f"WE: Stirring Lights (+{self.kit.w.we.charges} charges)", self.elapsed, 0.0, 0.0, 0.0)
            dt = self.realistic.record_downtime_delta(0.15)
            self.elapsed += dt
            return dt

        if step.action in (ComboActionType.WQ, ComboActionType.WW):
            self.state.spellblade_armed = True
            label = "WQ: Fleeting Current" if step.action == ComboActionType.WQ else "WW: Pool of Reflection"
            self._record_event(step.action, label, self.elapsed, 0.0, 0.0, 0.0)
            dt = self.realistic.record_downtime_delta(0.15)
            self.elapsed += dt
            return dt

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
            mods = self.state.build_damage_modifiers(
                target, self.current_hp, elapsed_time=self.elapsed, is_ability=False, is_ultimate=False
            )
            aa_crit = resolve_stochastic_crit_mode(
                self.options.crit_mode,
                calc.effective_stats.base_stats.crit_chance,
                self._rng,
            )
            res = calc.basic_attack(target, crit_mode=aa_crit, modifiers=mods)
            phys, mag, true_d = self._apply_hit_procs(
                calc, target, mods, res.physical_damage, res.magical_damage, res.true_damage, is_aa=True, is_ability=False, did_cc=False
            )
            self._record_event(ComboActionType.AA, "Basic Attack", self.elapsed, phys, mag, true_d)
            if self.options.dynamic_stacking and "conqueror" in self.rune_ids:
                self.state.conq_stacks = min(6, self.state.conq_stacks + 1)
            self.elapsed += max(0.0, dt - impact_offset)
            return dt

        if step.action == ComboActionType.PASSIVE:
            mods = self.state.build_damage_modifiers(
                target, self.current_hp, elapsed_time=self.elapsed, is_ability=True, is_ultimate=False
            )
            res = calc.passive_signature(target, modifiers=mods)
            self._record_event(ComboActionType.PASSIVE, "Signature of the Visionary (Passive)", self.elapsed, 0.0, res.magical_damage, 0.0)
            return 0.0

        # Spellbook abilities (Q, E, R) — all offensive spellbook subjects are skillshots in Wild Rift.
        hit_mult, did_hit = self.realistic.resolve_hit_multiplier(is_skillshot=True)
        dt = self.realistic.record_downtime_delta(self.options.spell_cast_time)
        if not did_hit:
            self.elapsed += dt
            return dt

        self.state.spellblade_armed = True
        is_ult = step.action == ComboActionType.R
        mods = self.state.build_damage_modifiers(
            target, self.current_hp, elapsed_time=self.elapsed, is_ability=True, is_ultimate=is_ult
        )

        slot = ""
        desc = ""
        did_cc = False

        if step.action in (ComboActionType.QQ, ComboActionType.Q):
            res = calc.qq_devastating_fire(target, modifiers=mods)
            slot, desc = "q", f"QQ: Devastating Fire (Rank {self.ranks.q})"
        elif step.action == ComboActionType.QW:
            is_emp = self.options.hwei_qw_empowered or (self.elapsed <= self.state.cc_until)
            res = calc.qw_severing_bolt(target, is_isolated_or_cc=is_emp, modifiers=mods)
            slot, desc = "q", f"QW: Severing Bolt (Rank {self.ranks.q})"
        elif step.action == ComboActionType.QE:
            res = calc.qe_molten_fissure(target, lava_seconds=self.options.hwei_qe_lava_seconds, modifiers=mods)
            slot, desc, did_cc = "q", f"QE: Molten Fissure (Rank {self.ranks.q})", True
            self.state.cc_until = max(self.state.cc_until, self.elapsed + self.options.hwei_qe_lava_seconds)
        elif step.action == ComboActionType.EQ:
            res = calc.eq_grim_visage(target, modifiers=mods)
            slot, desc, did_cc = "e", f"EQ: Grim Visage (Rank {self.ranks.e})", True
            self.state.cc_until = max(self.state.cc_until, self.elapsed + 1.5)
        elif step.action == ComboActionType.EW:
            res = calc.ew_gaze_of_abyss(target, modifiers=mods)
            slot, desc, did_cc = "e", f"EW: Gaze of the Abyss (Rank {self.ranks.e})", True
            self.state.cc_until = max(self.state.cc_until, self.elapsed + 2.0)
        elif step.action in (ComboActionType.EE, ComboActionType.E_START):
            res = calc.ee_crushing_maw(target, modifiers=mods)
            slot, desc, did_cc = "e", f"EE: Crushing Maw (Rank {self.ranks.e})", True
            self.state.cc_until = max(self.state.cc_until, self.elapsed + 1.5)
        elif step.action == ComboActionType.R:
            if "malignance" in self.item_ids:
                self.state.malignance_shred_until = self.elapsed + self.kit.r.duration_seconds
                calc = self.calculator()
            res = calc.r_spiraling_despair(target, modifiers=mods)
            if "malignance" in self.item_ids:
                # 60 + 5% AP DPS over 3s hatefog
                fog_raw = (60.0 + 0.05 * calc.effective_stats.effective_ap) * self.kit.r.duration_seconds
                fog_dmg = calculate_damage(
                    raw_damage=fog_raw,
                    damage_type=DamageType.MAGICAL,
                    target_resistance=target.magic_resist,
                    penetration=calc.effective_stats.base_stats.to_penetration_profile(DamageType.MAGICAL),
                    modifiers=mods,
                ).final_damage
                res = res.model_copy(
                    update={"magical_damage": res.magical_damage + fog_dmg, "total_damage": res.total_damage + fog_dmg}
                )
            slot, desc, did_cc = "r", f"R: Spiraling Despair (Rank {self.ranks.r})", True
            self.state.cc_until = max(self.state.cc_until, self.elapsed + self.kit.r.duration_seconds)
        else:
            return 0.0

        phys, mag, true_d = self._apply_hit_procs(
            calc, target, mods, res.physical_damage, res.magical_damage, res.true_damage, is_aa=False, is_ability=True, did_cc=did_cc
        )
        if hit_mult < 1.0:
            phys *= hit_mult
            mag *= hit_mult
            true_d *= hit_mult
        self._record_event(step.action, desc, self.elapsed, phys, mag, true_d)
        if self.options.dynamic_stacking and "conqueror" in self.rune_ids:
            self.state.conq_stacks = min(6, self.state.conq_stacks + 1)

        if slot:
            self._handle_signature_passive(slot, self.step_target(), mods)

        self.elapsed += dt
        return dt

    def finalize(self) -> ComboSimulationResult:
        duration = max(self.elapsed, 1e-9) if (self.events or self.totals.count > 0) else 0.0
        dps = self.totals.total / duration if duration > 0.0 else 0.0
        shares = {
            "physical": (self.totals.physical / self.totals.total * 100.0) if self.totals.total > 0.0 else 0.0,
            "magical": (self.totals.magical / self.totals.total * 100.0) if self.totals.total > 0.0 else 0.0,
            "true": (self.totals.true / self.totals.total * 100.0) if self.totals.total > 0.0 else 0.0,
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
        return ComboSimulationResult(
            champion_id=self.champion.id,
            level=self.level,
            total_gold_cost=self.total_gold_cost,
            duration_seconds=round(self.elapsed, 4),
            dps=dps,
            target_initial_hp=self.initial_hp,
            target_remaining_hp=self.current_hp,
            target_killed=(self.current_hp == 0.0),
            time_to_kill=round(self.time_to_kill, 4) if self.time_to_kill is not None else None,
            totals=self.totals,
            damage_type_shares=shares,
            breakdown_by_action=self.by_action,
            events=self.events,
            combat_mode=self.options.combat_mode.value,
            missed_actions=self.realistic.missed_actions,
            downtime_seconds=round(self.realistic.downtime_seconds, 4),
            mode_assumptions=self.realistic.assumptions() if self.collect_events else [],
            verification=verif,
        )


def simulate_hwei_combo(
    champion: ChampionDefinition,
    kit: HweiKitDefinition,
    steps: Sequence[ComboStep],
    *,
    level: int = 15,
    items: Sequence[ItemDefinition] = (),
    runes: Sequence[RuneDefinition] = (),
    ranks: HweiSkillRanks | None = None,
    target: TargetProfile | None = None,
    options: SimulationOptions | None = None,
    collect_events: bool = True,
) -> ComboSimulationResult:
    """Simulate a fixed chronological Hwei ability combo."""
    executor = _HweiComboExecutor(
        champion=champion,
        kit=kit,
        level=level,
        items=items,
        runes=runes,
        ranks=ranks or HweiSkillRanks(),
        target=target or TargetProfile(),
        options=options or SimulationOptions(),
        collect_events=collect_events,
    )
    for step in steps:
        executor.execute_step(step)
    return executor.finalize()


def simulate_timed_hwei_fight(
    champion: ChampionDefinition,
    kit: HweiKitDefinition,
    fight_duration_seconds: float,
    *,
    level: int = 15,
    items: Sequence[ItemDefinition] = (),
    runes: Sequence[RuneDefinition] = (),
    ranks: HweiSkillRanks | None = None,
    target: TargetProfile | None = None,
    options: SimulationOptions | None = None,
    include_r: bool = True,
    collect_events: bool = True,
) -> ComboSimulationResult:
    """Simulate an Ability-Haste-aware Hwei spell rotation over a fixed time window."""
    if fight_duration_seconds <= 0.0:
        raise ValueError(f"fight_duration_seconds must be positive, got {fight_duration_seconds}")

    executor = _HweiComboExecutor(
        champion=champion,
        kit=kit,
        level=level,
        items=items,
        runes=runes,
        ranks=ranks or HweiSkillRanks(),
        target=target or TargetProfile(),
        options=options or SimulationOptions(),
        collect_events=collect_events,
    )

    w_ready_at = 0.0
    e_ready_at = 0.0
    q_ready_at = 0.0
    r_ready_at = 0.0
    next_aa_at = 0.0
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
            executor.elapsed += cc_pause
            next_aa_at = max(next_aa_at, executor.elapsed)
            continue
        calc = executor.calculator()
        eff = calc.effective_stats
        now = executor.elapsed

        if now >= w_ready_at:
            dt = executor.execute_step(ComboStep(action=ComboActionType.WE))
            w_ready_at = now + eff.w_cooldown
            next_aa_at = max(next_aa_at, now + dt)
            continue

        if include_r and now >= r_ready_at:
            dt = executor.execute_step(ComboStep(action=ComboActionType.R))
            r_ready_at = now + eff.r_cooldown
            next_aa_at = max(next_aa_at, now + dt)
            continue

        if now >= e_ready_at:
            dt = executor.execute_step(ComboStep(action=ComboActionType.EQ))
            e_ready_at = now + eff.e_cooldown
            next_aa_at = max(next_aa_at, now + dt)
            continue

        if now >= q_ready_at:
            # Prefer QW finisher on low-HP immobilized targets, QQ otherwise for %max-HP poke.
            low_hp_cc = (executor.current_hp / executor.base_target.max_hp) < 0.45 and (
                now <= executor.state.cc_until or executor.options.hwei_qw_empowered
            )
            q_act = ComboActionType.QW if low_hp_cc else ComboActionType.QQ
            dt = executor.execute_step(ComboStep(action=q_act))
            q_ready_at = now + eff.q_cooldown
            next_aa_at = max(next_aa_at, now + dt)
            continue

        can_weave_aa = (
            (
                "lich_bane" in executor.item_ids
                and executor.state.spellblade_armed
                and now >= executor.state.spellblade_ready_at
            )
            or (executor.state.we_charges > 0)
        )
        if can_weave_aa and now >= next_aa_at:
            dt = executor.execute_step(ComboStep(action=ComboActionType.AA))
            next_aa_at = now + dt
            continue

        ready_candidates = [
            w_ready_at,
            e_ready_at,
            q_ready_at,
            r_ready_at if include_r else effective_limit,
            effective_limit,
        ]
        if can_weave_aa:
            ready_candidates.append(next_aa_at)
        cc_wake = executor.realistic.pending_cc_time(now, effective_limit)
        if cc_wake is not None:
            ready_candidates.append(cc_wake)
        next_ready = min(ready_candidates)
        if next_ready <= now:
            break
        executor.elapsed = next_ready

    return executor.finalize()
