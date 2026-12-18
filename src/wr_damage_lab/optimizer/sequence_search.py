"""Build-aware legal combat sequence search for Yone, Hwei, and generic Wild Rift kits."""

from __future__ import annotations

from collections.abc import Sequence

from wr_damage_lab.champions import (
    CombatStyle,
    GenericChampionCalculator,
    GenericChampionKitDefinition,
    GenericSkillRanks,
    HweiCalculator,
    HweiKitDefinition,
    HweiSkillRanks,
    TargetProfile,
    YoneCalculator,
    YoneKitDefinition,
    YoneSkillRanks,
    classify_combat_style,
    is_generic_kit,
    is_hwei_kit,
    is_yone_kit,
    mechanic_for_champion,
)
from wr_damage_lab.models import (
    ChampionDefinition,
    ItemDefinition,
    RuneDefinition,
    aggregate_champion_stats,
)
from wr_damage_lab.optimizer.models import (
    CombatSequenceResult,
    CustomObjectiveWeights,
    OptimizationObjective,
    SequenceEvaluation,
)
from wr_damage_lab.simulator import (
    ComboActionType,
    ComboSimulationResult,
    ComboStep,
    SimulationOptions,
    parse_combo_string,
    simulate_generic_combo,
    simulate_hwei_combo,
    simulate_yone_combo,
    static_build_bonus_stats,
)

AnyKit = YoneKitDefinition | HweiKitDefinition | GenericChampionKitDefinition
AnyRanks = YoneSkillRanks | HweiSkillRanks | GenericSkillRanks


def _steps_notation(steps: Sequence[ComboStep]) -> str:
    tokens: list[str] = []
    for st in steps:
        if st.action == ComboActionType.WAIT:
            tokens.append(f"WAIT:{st.delay_seconds:.2f}")
        elif st.action == ComboActionType.E_START:
            tokens.append("E")
        elif st.action == ComboActionType.E_RECAST:
            tokens.append("E2")
        else:
            tokens.append(st.action.value.upper())
    return ", ".join(tokens)


def _cooldowns_for_kit(
    champion: ChampionDefinition,
    kit: AnyKit,
    level: int,
    items: Sequence[ItemDefinition],
    runes: Sequence[RuneDefinition],
    ranks: AnyRanks,
    options: SimulationOptions,
) -> tuple[dict[str, float], dict[str, float], float, set[str]]:
    """Return ``(cooldowns, cast_times, attack_period, aa_reset_slots)`` for legal sequence gating."""
    item_ids = {i.id for i in items}
    rune_ids = {r.id for r in runes}
    is_ap = is_hwei_kit(kit) or (
        is_generic_kit(kit) and sum(i.stats.ability_power for i in items) > sum(i.stats.attack_damage for i in items)
    )
    extra = static_build_bonus_stats(item_ids, rune_ids, level=level, is_ap=is_ap, options=options)
    agg = aggregate_champion_stats(
        champion=champion,
        level=level,
        items=items,
        runes=runes,
        extra_stats=extra,
        attack_speed_cap=options.attack_speed_cap,
    )
    aa_period = 1.0 / max(0.25, agg.total_attack_speed)

    if is_yone_kit(kit):
        y_ranks = ranks if isinstance(ranks, YoneSkillRanks) else YoneSkillRanks()
        ycalc = YoneCalculator(kit, agg, items=items, runes=runes, ranks=y_ranks, base_crit_multiplier=options.base_crit_multiplier)
        eff = ycalc.effective_stats
        ah_factor = 100.0 / (100.0 + agg.ability_haste) if agg.ability_haste > 0.0 else 1.0
        ult_ah_factor = (
            100.0 / (100.0 + agg.ability_haste + agg.ultimate_haste)
            if (agg.ability_haste + agg.ultimate_haste) > 0.0
            else 1.0
        )
        e_base_cd = kit.e.cooldown[max(0, min(len(kit.e.cooldown) - 1, y_ranks.e - 1))]
        r_base_cd = kit.r.cooldown[max(0, min(len(kit.r.cooldown) - 1, y_ranks.r - 1))]
        cds = {
            "q": eff.q_cooldown,
            "w": kit.w.base_cooldown * ah_factor,
            "e": e_base_cd * ah_factor,
            "e2": 0.5,
            "r": r_base_cd * ult_ah_factor,
        }
        casts = {"q": eff.q_cast_time, "w": options.w_cast_time, "e": options.e_cast_time, "e2": 0.0, "r": options.r_cast_time}
        return cds, casts, aa_period, set()

    if is_hwei_kit(kit):
        h_ranks = ranks if isinstance(ranks, HweiSkillRanks) else HweiSkillRanks()
        hcalc = HweiCalculator(kit, agg, items=items, runes=runes, ranks=h_ranks, base_crit_multiplier=options.base_crit_multiplier)
        eff = hcalc.effective_stats
        cds = {"q": eff.q_cooldown, "w": eff.w_cooldown, "e": eff.e_cooldown, "r": eff.r_cooldown}
        casts = {"q": options.spell_cast_time, "w": 0.15, "e": options.spell_cast_time, "r": options.spell_cast_time}
        return cds, casts, aa_period, set()

    g_ranks = ranks if isinstance(ranks, GenericSkillRanks) else GenericSkillRanks()
    gcalc = GenericChampionCalculator(kit, agg, items=items, runes=runes, ranks=g_ranks, base_crit_multiplier=options.base_crit_multiplier)
    eff = gcalc.effective_stats
    cds = {
        "q": eff.q_cooldown or 5.0,
        "w": eff.w_cooldown or 8.0,
        "e": eff.e_cooldown or 8.0,
        "r": eff.r_cooldown or 55.0,
    }
    casts = {"q": kit.q.cast_time, "w": kit.w.cast_time, "e": kit.e.cast_time, "r": kit.r.cast_time}
    resets = {ab.slot for ab in (kit.q, kit.w, kit.e, kit.r) if ab.aa_reset}
    return cds, casts, aa_period, resets


def _normalize_legal_steps(
    raw_steps: Sequence[ComboStep],
    *,
    cds: dict[str, float],
    casts: dict[str, float],
    aa_period: float,
    aa_reset_slots: set[str],
    max_duration: float,
    is_hwei: bool = False,
) -> list[ComboStep]:
    """Validate and schedule only legal steps respecting cooldowns, AA timers, and time budget."""
    elapsed = 0.0
    ready_at: dict[str, float] = {"q": 0.0, "w": 0.0, "e": 0.0, "r": 0.0, "e2": 0.0}
    next_aa = 0.0
    legal: list[ComboStep] = []
    e_started = False

    def _slot_key(act: ComboActionType) -> str:
        if act in (ComboActionType.QQ, ComboActionType.QW, ComboActionType.QE, ComboActionType.Q):
            return "q"
        if act in (ComboActionType.WQ, ComboActionType.WW, ComboActionType.WE, ComboActionType.W):
            return "w"
        if act in (ComboActionType.EQ, ComboActionType.EW, ComboActionType.EE, ComboActionType.E_START):
            return "e"
        if act == ComboActionType.E_RECAST:
            return "e2"
        if act == ComboActionType.R:
            return "r"
        return ""

    for st in raw_steps:
        if elapsed > max_duration + 1e-6:
            break
        if st.action == ComboActionType.WAIT:
            if elapsed + st.delay_seconds <= max_duration:
                legal.append(st)
                elapsed += st.delay_seconds
            continue
        if st.action == ComboActionType.AA:
            wait_needed = max(0.0, next_aa - elapsed)
            if elapsed + wait_needed > max_duration + 1e-6:
                continue
            if wait_needed > 1e-4:
                legal.append(ComboStep(action=ComboActionType.WAIT, delay_seconds=round(wait_needed, 4)))
                elapsed += wait_needed
            legal.append(ComboStep(action=ComboActionType.AA))
            elapsed += aa_period
            next_aa = elapsed
            continue

        slot = _slot_key(st.action)
        if not slot:
            continue
        if st.action == ComboActionType.E_RECAST and not e_started:
            continue
        cd_ready = ready_at.get(slot, 0.0)
        wait_needed = max(0.0, cd_ready - elapsed)
        # Skip repeated cast attempts whose cooldown exceeds max remaining fight window
        if wait_needed > 1.75 or elapsed + wait_needed > max_duration + 1e-6:
            continue
        if wait_needed > 1e-4:
            legal.append(ComboStep(action=ComboActionType.WAIT, delay_seconds=round(wait_needed, 4)))
            elapsed += wait_needed
        cast_dt = casts.get(slot, 0.25)
        legal.append(ComboStep(action=st.action, is_first_target=st.is_first_target, champions_hit=st.champions_hit))
        if slot == "e":
            e_started = True
        ready_at[slot] = elapsed + cds.get(slot, 6.0)
        elapsed += cast_dt
        next_aa = elapsed if slot in aa_reset_slots else max(next_aa, elapsed)

    return legal


def generate_legal_sequence_candidates(
    champion: ChampionDefinition,
    kit: AnyKit,
    items: Sequence[ItemDefinition],
    *,
    level: int = 15,
    runes: Sequence[RuneDefinition] = (),
    ranks: AnyRanks | None = None,
    options: SimulationOptions | None = None,
    max_duration_seconds: float = 5.0,
    include_e: bool = True,
    include_r: bool = True,
) -> list[tuple[str, str, list[ComboStep]]]:
    """Generate distinct legal tactical action sequences tailored to champion mechanics & items."""
    opts = options or SimulationOptions()
    resolved_ranks: AnyRanks
    if ranks is not None:
        resolved_ranks = ranks
    elif is_yone_kit(kit):
        resolved_ranks = YoneSkillRanks()
    elif is_hwei_kit(kit):
        resolved_ranks = HweiSkillRanks()
    else:
        resolved_ranks = GenericSkillRanks()

    cds, casts, aa_period, resets = _cooldowns_for_kit(
        champion, kit, level, items, runes, resolved_ranks, opts
    )
    templates: list[tuple[str, str, list[ComboStep]]] = []

    if is_yone_kit(kit):
        e_prefix = "E, " if include_e else ""
        e_suffix = ", E2" if include_e else ""
        r_mid = "R, " if include_r else ""
        raw_specs = [
            ("Assassin All-In", "Engages with E + R gap-close, Q/W weave, E2 snap", f"{e_prefix}AA, {r_mid}Q, AA, W, AA, Q, AA{e_suffix}"),
            ("Immediate Frontload Burst", "Fastest burst combo frontloading R and Q/W", f"{r_mid}Q, AA, W, AA, Q"),
            ("Q-Stack Weave Trade", "Builds Q casts quickly around AA weaving & E2 store", f"{e_prefix}Q, AA, W, Q, AA, AA, Q{e_suffix}"),
            ("Tempo Auto-DPS", "Maximizes basic attacks & Q resets across the fight window", f"{e_prefix}AA, Q, AA, AA, W, AA, AA, Q, AA{e_suffix}"),
        ]
        for name, desc, txt in raw_specs:
            legal = _normalize_legal_steps(
                parse_combo_string(txt),
                cds=cds,
                casts=casts,
                aa_period=aa_period,
                aa_reset_slots=resets,
                max_duration=max_duration_seconds,
            )
            if legal:
                templates.append((name, desc, legal))
        return templates

    if is_hwei_kit(kit):
        r_tok = "R, " if include_r else ""
        raw_specs = [
            ("Single-Target Pick Burst", "WE amplify -> EQ fear pick -> R -> QW execute + AA weaves", f"WE, EQ, {r_tok}QW, AA, AA"),
            ("AoE / Lava Control", "WE -> EE pull into QE molten zone + R passive triggers", f"WE, EE, {r_tok}QE, AA, QW"),
            ("Poke-Weave Rotation", "Leads with QQ poke + AA procs -> EE -> QW finisher", f"WE, QQ, AA, EE, AA, QW"),
            ("Sustained On-Hit Weave", "Interleaves AAs between every spellbook cast for Nashor's/Lich", f"WE, AA, QQ, AA, EQ, AA, {r_tok}AA"),
        ]
        for name, desc, txt in raw_specs:
            legal = _normalize_legal_steps(
                parse_combo_string(txt),
                cds=cds,
                casts=casts,
                aa_period=aa_period,
                aa_reset_slots=resets,
                max_duration=max_duration_seconds,
                is_hwei=True,
            )
            if legal:
                templates.append((name, desc, legal))
        return templates

    assert is_generic_kit(kit)
    mech = mechanic_for_champion(champion.id)
    style = classify_combat_style(kit)
    action_map = {"q": ComboActionType.Q, "w": ComboActionType.W, "e": ComboActionType.E_START, "r": ComboActionType.R}

    def _usable(ab) -> bool:
        return bool(ab.components or ab.buff_attack_speed or ab.buff_ad_pct or ab.buff_ap_pct or mech.provides_utility_cast(ab.slot))

    basics = [ab for ab in (kit.q, kit.w, kit.e) if _usable(ab)]
    buffs = [ab for ab in basics if (ab.buff_attack_speed or ab.buff_ad_pct or ab.buff_ap_pct)]
    setups = [ab for ab in basics if ab not in buffs and (ab.applies_cc or ab.is_dash)]
    damage_first = sorted(
        basics,
        key=lambda a: (len(a.components), sum(c.ap_ratio + c.total_ad_ratio + c.bonus_ad_ratio for c in a.components)),
        reverse=True,
    )
    burst_order = sorted(
        basics,
        key=lambda a: (
            sum(max(c.base_damage or [0.0]) for c in a.components),
            sum(c.ap_ratio + c.total_ad_ratio + c.bonus_ad_ratio for c in a.components),
        ),
        reverse=True,
    )
    r_usable = include_r and _usable(kit.r)
    r_is_execute = any(c.target_missing_hp_ratio > 0.0 or c.max_missing_hp_multiplier > 1.0 for c in kit.r.components)

    # 1. Setup -> Burst -> Finisher R (no unnecessary AA delays for fast spell burst)
    seq1: list[ComboStep] = [ComboStep(action=action_map[ab.slot]) for ab in buffs]
    if r_usable and not r_is_execute:
        seq1.append(ComboStep(action=ComboActionType.R))
    for ab in damage_first:
        if ab not in buffs:
            seq1.append(ComboStep(action=action_map[ab.slot]))
    if r_usable and r_is_execute:
        seq1.append(ComboStep(action=ComboActionType.R))
    seq1.extend([ComboStep(action=ComboActionType.AA), ComboStep(action=ComboActionType.AA)])
    # Add second cast of lowest-cooldown skill if time allows
    if basics:
        fastest = min(basics, key=lambda a: cds.get(a.slot, 10.0))
        seq1.append(ComboStep(action=action_map[fastest.slot]))

    # 2. Spellblade / AA-Weave Rotation (alternates AA between every ability)
    seq2: list[ComboStep] = []
    if r_usable and not r_is_execute:
        seq2.extend([ComboStep(action=ComboActionType.R), ComboStep(action=ComboActionType.AA)])
    for ab in damage_first:
        seq2.extend([ComboStep(action=action_map[ab.slot]), ComboStep(action=ComboActionType.AA)])
    if r_usable and r_is_execute:
        seq2.extend([ComboStep(action=ComboActionType.R), ComboStep(action=ComboActionType.AA)])
    seq2.extend([ComboStep(action=ComboActionType.AA)] * 2)

    # 3. Immediate Frontload Burst (highest-base spells first, optional R immediate)
    seq3: list[ComboStep] = []
    if r_usable:
        seq3.append(ComboStep(action=ComboActionType.R))
    for ab in burst_order:
        seq3.append(ComboStep(action=action_map[ab.slot]))
    seq3.append(ComboStep(action=ComboActionType.AA))

    # 4. Sustained Auto-Attack DPS (steroids/CC -> continuous AA stream with shortest CD weaves)
    seq4: list[ComboStep] = [ComboStep(action=action_map[ab.slot]) for ab in buffs]
    if r_usable and (kit.r.buff_attack_speed or kit.r.buff_ad_pct or not r_is_execute):
        seq4.append(ComboStep(action=ComboActionType.R))
    for ab in setups:
        seq4.append(ComboStep(action=action_map[ab.slot]))
    aa_count = max(4, min(14, int(max_duration_seconds / max(0.35, aa_period))))
    fastest_dmg = min(damage_first, key=lambda a: cds.get(a.slot, 10.0)) if damage_first else None
    for idx in range(aa_count):
        seq4.append(ComboStep(action=ComboActionType.AA))
        if idx in (2, 6) and fastest_dmg is not None:
            seq4.append(ComboStep(action=action_map[fastest_dmg.slot]))

    # 5. Pure Spellcaster Sequence (avoids close-range AAs beyond 1 weave when mage/caster)
    seq5: list[ComboStep] = [ComboStep(action=action_map[ab.slot]) for ab in setups]
    for ab in burst_order:
        if ab not in setups:
            seq5.append(ComboStep(action=action_map[ab.slot]))
    if r_usable:
        seq5.append(ComboStep(action=ComboActionType.R))
    if style != CombatStyle.ARTILLERY_MAGE:
        seq5.append(ComboStep(action=ComboActionType.AA))
    for ab in burst_order[:2]:
        seq5.append(ComboStep(action=action_map[ab.slot]))

    raw_defs = [
        ("Setup Burst Rotation", "Opens with buffs/CC before highest-scaling damage & finisher", seq1),
        ("Spellblade Weave Rotation", "Alternates basic attacks between spell casts for on-hit/Spellblade procs", seq2),
        ("Immediate Frontload Burst", "Frontloads R + highest burst abilities for fastest TTK", seq3),
        ("Sustained Auto-DPS", "Activates steroids/setup then maintains continuous AA cadence", seq4),
        ("Pure Ability Rotation", "Prioritizes spell cooldown cycling without extended AA commitment", seq5),
    ]
    seen_notations: set[str] = set()
    for name, desc, raw in raw_defs:
        legal = _normalize_legal_steps(
            raw,
            cds=cds,
            casts=casts,
            aa_period=aa_period,
            aa_reset_slots=resets,
            max_duration=max_duration_seconds,
        )
        if not legal:
            continue
        notation = _steps_notation(legal)
        if notation in seen_notations:
            continue
        seen_notations.add(notation)
        templates.append((name, desc, legal))
    return templates


def optimize_combat_sequence(
    champion: ChampionDefinition,
    kit: AnyKit,
    *,
    level: int = 15,
    items: Sequence[ItemDefinition] = (),
    runes: Sequence[RuneDefinition] = (),
    ranks: AnyRanks | None = None,
    target: TargetProfile | None = None,
    options: SimulationOptions | None = None,
    objective: OptimizationObjective = OptimizationObjective.TOTAL_DAMAGE,
    custom_weights: CustomObjectiveWeights | None = None,
    max_duration_seconds: float = 5.0,
    include_e: bool = True,
    include_r: bool = True,
    custom_candidates: Sequence[tuple[str, str, Sequence[ComboStep]]] | None = None,
) -> CombatSequenceResult:
    """Evaluate legal tactical sequences for ``(champion, build, target, objective)`` and return ranked results."""
    from wr_damage_lab.optimizer.yone_optimizer import score_simulation

    opts = options or SimulationOptions()
    tgt = target or TargetProfile()
    candidates = (
        list(custom_candidates)
        if custom_candidates is not None
        else generate_legal_sequence_candidates(
            champion,
            kit,
            items,
            level=level,
            runes=runes,
            ranks=ranks,
            options=opts,
            max_duration_seconds=max_duration_seconds,
            include_e=include_e,
            include_r=include_r,
        )
    )

    evals: list[SequenceEvaluation] = []
    for name, desc, steps in candidates:
        sim: ComboSimulationResult
        if is_yone_kit(kit):
            y_ranks = ranks if isinstance(ranks, YoneSkillRanks) else YoneSkillRanks()
            sim = simulate_yone_combo(
                champion=champion,
                kit=kit,
                steps=steps,
                level=level,
                items=items,
                runes=runes,
                ranks=y_ranks,
                target=tgt,
                options=opts,
                collect_events=True,
            )
        elif is_hwei_kit(kit):
            h_ranks = ranks if isinstance(ranks, HweiSkillRanks) else HweiSkillRanks()
            sim = simulate_hwei_combo(
                champion=champion,
                kit=kit,
                steps=steps,
                level=level,
                items=items,
                runes=runes,
                ranks=h_ranks,
                target=tgt,
                options=opts,
                collect_events=True,
            )
        else:
            g_ranks = ranks if isinstance(ranks, GenericSkillRanks) else GenericSkillRanks()
            sim = simulate_generic_combo(
                champion=champion,
                kit=kit,
                steps=steps,
                level=level,
                items=items,
                runes=runes,
                ranks=g_ranks,
                target=tgt,
                options=opts,
                collect_events=True,
            )

        burst_1_5 = sum(ev.total_damage for ev in sim.events if ev.timestamp <= 1.5001)
        horizon_dps = (
            sim.totals.total / max_duration_seconds
            if (not sim.target_killed and max_duration_seconds > sim.duration_seconds)
            else sim.dps
        )
        scored_sim = (
            sim.model_copy(update={"dps": horizon_dps})
            if horizon_dps != sim.dps
            else sim
        )
        sc = score_simulation(scored_sim, objective, custom_weights=custom_weights)
        evals.append(
            SequenceEvaluation(
                sequence_name=name,
                description=desc,
                steps_notation=_steps_notation(steps),
                score=round(sc, 2),
                total_damage=round(sim.totals.total, 2),
                dps=round(horizon_dps, 2),
                burst_1_5s_damage=round(burst_1_5, 2),
                duration_seconds=sim.duration_seconds,
                target_killed=sim.target_killed,
                time_to_kill=sim.time_to_kill,
                simulation=sim,
            )
        )

    evals.sort(key=lambda e: (e.score, e.total_damage), reverse=True)
    return CombatSequenceResult(
        champion_id=champion.id,
        evaluated_sequences=len(evals),
        best_sequence=evals[0],
        alternatives=evals[1:],
    )
