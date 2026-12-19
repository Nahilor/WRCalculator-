"""Registered Wild Rift ChampionMechanic plugins for multi-hit, stack, bleed, and empowerment passives."""

from __future__ import annotations

from wr_damage_lab.champions.mechanic_registry import (
    ChampionMechanic,
    MechanicContext,
    register_champion_mechanic,
)
from wr_damage_lab.patching import mechanic_param


def _lvl_scale(start: float, end: float, level: int) -> float:
    clamped = max(1, min(15, level))
    return start + ((end - start) / 14.0) * (clamped - 1)


@register_champion_mechanic("vayne")
class VayneMechanic(ChampionMechanic):
    """Silver Bolts (W): Every 3rd basic attack deals bonus True damage.

    Minimum damage and max-Health ratio per rank come from data/mechanics/parameters.json
    (patch overlays apply, e.g. 7.3g 6/7/8/9% -> 5.5/7/8.5/10%).
    """

    def after_attack(self, ctx: MechanicContext) -> None:
        rings = ctx.counters.get("vayne_rings", 0) + 1
        if rings >= 3:
            ctx.counters["vayne_rings"] = 0
            w_rank = max(1, min(4, ctx.ability_ranks[1]))
            base = mechanic_param("vayne", "silver_bolts_min_true")[w_rank - 1]
            max_hp_pct = mechanic_param("vayne", "silver_bolts_max_hp_ratio")[w_rank - 1]
            ctx.bonus_raw_true += max(base, max_hp_pct * ctx.target_max_hp)
        else:
            ctx.counters["vayne_rings"] = rings


@register_champion_mechanic("darius")
class DariusMechanic(ChampionMechanic):
    """Hemorrhage + Noxian Might: 5 stacks grant massive bonus AD and 2x R true damage."""

    def _add_bleed(self, ctx: MechanicContext) -> None:
        stacks = min(5, ctx.counters.get("hemorrhage", 0) + 1)
        ctx.counters["hemorrhage"] = stacks
        if stacks >= 5:
            ctx.extra_bonus_ad = _lvl_scale(32.0, 220.0, ctx.level)

    def after_attack(self, ctx: MechanicContext) -> None:
        self._add_bleed(ctx)

    def before_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "r":
            stacks = min(5, ctx.counters.get("hemorrhage", 0))
            ctx.damage_multiplier = 1.0 + 0.20 * stacks

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot in ("q", "w"):
            self._add_bleed(ctx)


@register_champion_mechanic("jhin")
class JhinMechanic(ChampionMechanic):
    """Whisper: Every 4th shot guarantees a crit and adds 12% target missing-HP physical damage."""

    def before_attack(self, ctx: MechanicContext) -> None:
        shot = ctx.counters.get("jhin_shot", 0)
        if shot % 4 == 3:
            ctx.force_guaranteed_crit = True
            missing_hp = max(0.0, ctx.target_max_hp - ctx.target_current_hp)
            ctx.bonus_raw_physical += 0.12 * missing_hp
        ctx.counters["jhin_shot"] = shot + 1


@register_champion_mechanic("kaisa")
class KaisaMechanic(ChampionMechanic):
    """Second Skin (Caustic Wounds): 5 plasma marks detonate for missing-HP magic damage."""

    def _trigger_if_ready(self, ctx: MechanicContext) -> None:
        marks = ctx.counters.get("plasma", 0)
        if marks >= 5:
            ctx.counters["plasma"] = 0
            missing_hp = max(0.0, ctx.target_max_hp - ctx.target_current_hp)
            pct = 0.15 + 0.00025 * ctx.effective_ap
            ctx.bonus_raw_magical += pct * missing_hp

    def after_attack(self, ctx: MechanicContext) -> None:
        ctx.counters["plasma"] = ctx.counters.get("plasma", 0) + 1
        self._trigger_if_ready(ctx)

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "w":
            ctx.counters["plasma"] = min(5, ctx.counters.get("plasma", 0) + 2)
            self._trigger_if_ready(ctx)


@register_champion_mechanic("varus")
class VarusMechanic(ChampionMechanic):
    """Blighted Quiver: Basic attacks apply up to 3 Blight stacks consumed by Q/E."""

    def after_attack(self, ctx: MechanicContext) -> None:
        ctx.counters["blight"] = min(3, ctx.counters.get("blight", 0) + 1)

    def after_ability(self, ctx: MechanicContext) -> None:
        blight = ctx.counters.get("blight", 0)
        if ctx.ability_slot in ("q", "e") and blight > 0:
            ctx.counters["blight"] = 0
            w_rank = max(1, min(4, ctx.ability_ranks[1]))
            pct = (0.04 + 0.01 * (w_rank - 1) + 0.00015 * ctx.effective_ap) * blight
            ctx.bonus_raw_magical += pct * ctx.target_max_hp


@register_champion_mechanic("draven")
class DravenMechanic(ChampionMechanic):
    """Spinning Axe: Empowers basic attacks after Q activation with bonus physical AD ratio."""

    def before_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "q":
            ctx.counters["axes"] = min(2, ctx.counters.get("axes", 0) + 1)

    def before_attack(self, ctx: MechanicContext) -> None:
        axes = ctx.counters.get("axes", 0)
        if axes > 0:
            q_rank = max(1, min(4, ctx.ability_ranks[0]))
            flat = 35.0 + 5.0 * (q_rank - 1)
            ratio = 0.70 + 0.10 * (q_rank - 1)
            ctx.bonus_raw_physical += flat + ratio * ctx.effective_bonus_ad


@register_champion_mechanic("katarina")
class KatarinaMechanic(ChampionMechanic):
    """Voracity: Picking up Q/W daggers deals AoE magic damage on shunpo / combo weaves."""

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot in ("q", "w"):
            ctx.counters["daggers"] = min(2, ctx.counters.get("daggers", 0) + 1)
        elif ctx.ability_slot == "e" and ctx.counters.get("daggers", 0) > 0:
            ctx.counters["daggers"] = ctx.counters["daggers"] - 1
            ctx.bonus_raw_magical += _lvl_scale(68.0, 240.0, ctx.level) + 0.65 * ctx.effective_ap


@register_champion_mechanic("kayle")
class KayleMechanic(ChampionMechanic):
    """Divine Ascent / Starfire Spellblade: Exalted basic attacks launch magic fire waves."""

    def after_attack(self, ctx: MechanicContext) -> None:
        zeal = min(5, ctx.counters.get("zeal", 0) + 1)
        ctx.counters["zeal"] = zeal
        if zeal >= 3:
            e_rank = max(1, min(4, ctx.ability_ranks[2]))
            base = 15.0 + 2.0 * (e_rank - 1) + _lvl_scale(10.0, 35.0, ctx.level)
            ctx.bonus_raw_magical += base + 0.25 * ctx.effective_ap


@register_champion_mechanic("brand")
class BrandMechanic(ChampionMechanic):
    """Blaze: Ability hits scorch the target for percent max-HP magic DoT ticks over 3s."""

    def after_ability(self, ctx: MechanicContext) -> None:
        ctx.counters["blaze_ticks"] = 3

    def on_tick(self, ctx: MechanicContext) -> None:
        ticks = ctx.counters.get("blaze_ticks", 0)
        if ticks > 0:
            ctx.counters["blaze_ticks"] = ticks - 1
            # ~1% target max HP per tick (~3% over 3 ticks)
            ctx.bonus_raw_magical += 0.01 * ctx.target_max_hp


@register_champion_mechanic("teemo")
class TeemoMechanic(ChampionMechanic):
    """Toxic Shot: Basic attacks apply 4s magic poison ticking every second."""

    def after_attack(self, ctx: MechanicContext) -> None:
        ctx.counters["poison_ticks"] = 4

    def on_tick(self, ctx: MechanicContext) -> None:
        ticks = ctx.counters.get("poison_ticks", 0)
        if ticks > 0:
            ctx.counters["poison_ticks"] = ticks - 1
            e_rank = max(1, min(4, ctx.ability_ranks[2]))
            per_tick = 8.0 + 4.0 * (e_rank - 1) + 0.125 * ctx.effective_ap
            ctx.bonus_raw_magical += per_tick


@register_champion_mechanic("master_yi")
class MasterYiMechanic(ChampionMechanic):
    """Double Strike & Wuju Style: Every 4th AA strikes twice + active E true damage on-hit."""

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "e":
            ctx.counters["wuju_active"] = 5

    def after_attack(self, ctx: MechanicContext) -> None:
        hits = ctx.counters.get("yi_hits", 0) + 1
        if hits >= 4:
            ctx.counters["yi_hits"] = 0
            # Second strike deals 50% AD physical damage
            ctx.bonus_raw_physical += 0.50 * ctx.effective_total_ad
        else:
            ctx.counters["yi_hits"] = hits
        if ctx.counters.get("wuju_active", 0) > 0:
            e_rank = max(1, min(4, ctx.ability_ranks[2]))
            true_on_hit = (20.0 + 10.0 * (e_rank - 1)) + 0.30 * ctx.effective_bonus_ad
            ctx.bonus_raw_true += true_on_hit * (1.5 if hits == 0 else 1.0)
            ctx.counters["wuju_active"] -= 1


@register_champion_mechanic("lucian")
class LucianMechanic(ChampionMechanic):
    """Lightslinger: Ability casts empower next basic attack to fire a second crittable shot."""

    def after_ability(self, ctx: MechanicContext) -> None:
        ctx.counters["lightslinger"] = 1

    def before_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("lightslinger", 0) > 0:
            ctx.counters["lightslinger"] = 0
            ratio = _lvl_scale(0.50, 0.65, ctx.level)
            crit_scale = 1.0 + 0.75 * min(1.0, ctx.effective_crit_chance)
            ctx.bonus_raw_physical += ratio * ctx.effective_total_ad * crit_scale


@register_champion_mechanic("fiora")
class FioraMechanic(ChampionMechanic):
    """Duelist's Dance: Periodic Vital strikes deal bonus max-HP true damage & heal Fiora."""

    def after_attack(self, ctx: MechanicContext) -> None:
        count = ctx.counters.get("vital_cd", 0)
        if count % 2 == 0:
            pct = 0.03 + 0.045 * (max(0.0, ctx.effective_bonus_ad) / 100.0)
            ctx.bonus_raw_true += pct * ctx.target_max_hp
            ctx.healing_done += _lvl_scale(35.0, 110.0, ctx.level)
        ctx.counters["vital_cd"] = count + 1


@register_champion_mechanic("camille")
class CamilleMechanic(ChampionMechanic):
    """Precision Protocol: the Q cast is the empowered first attack (kit Q component, 130% AD).

    WR tooltip: "第一次攻击的1.6秒后，精准礼仪会自动强化下一次普通攻击，将伤害的40%（随等级成长）转化为真实伤害"
    -> Q2 empowers the first basic attack at least 1.6 s after the Q1 attack (not the attack right
    after Q). The Q2 damage amount is not in the WR tooltip; the constants below are an
    unsourced assumption (KNOWN_ISSUES D9).
    """

    Q2_DELAY_SECONDS = 1.6
    kit_damage_types = {"q": frozenset({"true"})}  # Q2 conversion, added in before_attack

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "q":
            ctx.counters["q2_ready"] = 1
            ctx.floats["q2_at"] = ctx.time + self.Q2_DELAY_SECONDS

    def before_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("q2_ready", 0) > 0 and ctx.time + 1e-9 >= ctx.floats.get("q2_at", 0.0):
            ctx.counters["q2_ready"] = 0
            q_rank = max(1, min(4, ctx.ability_ranks[0]))
            true_frac = min(1.0, 0.40 + 0.04 * (ctx.level - 1))
            q2_raw = (0.40 + 0.15 * (q_rank - 1)) * ctx.effective_total_ad
            ctx.bonus_raw_true += q2_raw * true_frac
            ctx.bonus_raw_physical += q2_raw * (1.0 - true_frac)


@register_champion_mechanic("irelia")
class IreliaMechanic(ChampionMechanic):
    """Ionian Fervor: Reaching 4 passive stacks grants bonus magic damage on basic attacks."""

    def _add_stack(self, ctx: MechanicContext) -> None:
        ctx.counters["ionian_stacks"] = min(4, ctx.counters.get("ionian_stacks", 0) + 1)

    def after_ability(self, ctx: MechanicContext) -> None:
        self._add_stack(ctx)

    def after_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("ionian_stacks", 0) >= 4:
            ctx.bonus_raw_magical += _lvl_scale(15.0, 66.0, ctx.level) + 0.25 * ctx.effective_bonus_ad
        self._add_stack(ctx)


@register_champion_mechanic("jax")
class JaxMechanic(ChampionMechanic):
    """Grandmaster's Might: Every 3rd basic attack deals AP-scaling bonus magic damage."""

    def after_attack(self, ctx: MechanicContext) -> None:
        cnt = ctx.counters.get("jax_aa", 0) + 1
        if cnt >= 3:
            ctx.counters["jax_aa"] = 0
            r_rank = max(1, min(3, ctx.ability_ranks[3]))
            base = (80.0, 130.0, 180.0)[r_rank - 1]
            ctx.bonus_raw_magical += base + 0.60 * ctx.effective_ap
        else:
            ctx.counters["jax_aa"] = cnt


@register_champion_mechanic("gwen")
class GwenMechanic(ChampionMechanic):
    """Thousand Cuts: Basic attacks deal AP-scaling max-HP magic damage and heal Gwen."""

    def after_attack(self, ctx: MechanicContext) -> None:
        pct = 0.01 + 0.0065 * (max(0.0, ctx.effective_ap) / 100.0)
        raw_cut = pct * ctx.target_max_hp
        ctx.bonus_raw_magical += raw_cut
        ctx.healing_done += max(12.0, raw_cut * 0.50)


@register_champion_mechanic("ekko")
class EkkoMechanic(ChampionMechanic):
    """Z-Drive Resonance: Every 3rd ability/AA hit detonates AP burst magic damage."""

    def _hit(self, ctx: MechanicContext) -> None:
        stacks = ctx.counters.get("z_drive", 0) + 1
        if stacks >= 3:
            ctx.counters["z_drive"] = 0
            ctx.bonus_raw_magical += _lvl_scale(30.0, 140.0, ctx.level) + 0.80 * ctx.effective_ap
        else:
            ctx.counters["z_drive"] = stacks

    def after_attack(self, ctx: MechanicContext) -> None:
        self._hit(ctx)

    def after_ability(self, ctx: MechanicContext) -> None:
        self._hit(ctx)


@register_champion_mechanic("miss_fortune")
class MissFortuneMechanic(ChampionMechanic):
    """Love Tap: Opening hit / ability weave adds Total AD bonus physical damage."""

    def on_combat_start(self, ctx: MechanicContext) -> None:
        ctx.counters["love_tap"] = 1

    def before_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("love_tap", 0) > 0:
            ctx.counters["love_tap"] = 0
            ctx.bonus_raw_physical += _lvl_scale(0.50, 1.00, ctx.level) * ctx.effective_total_ad

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot in ("q", "e"):
            ctx.counters["love_tap"] = 1


@register_champion_mechanic("caitlyn")
class CaitlynMechanic(ChampionMechanic):
    """Headshot: Every 6th basic attack deals crit-scaling bonus physical damage."""

    def before_attack(self, ctx: MechanicContext) -> None:
        hs = ctx.counters.get("headshot_stacks", 0) + 1
        if hs >= 6:
            ctx.counters["headshot_stacks"] = 0
            ratio = _lvl_scale(0.60, 1.10, ctx.level) * (1.0 + 0.85 * min(1.0, ctx.effective_crit_chance))
            ctx.bonus_raw_physical += ratio * ctx.effective_total_ad
        else:
            ctx.counters["headshot_stacks"] = hs


@register_champion_mechanic("kog_maw")
class KogMawMechanic(ChampionMechanic):
    """Bio-Arcane Barrage (W): Empowered AAs deal % max-HP AP-scaling magic damage."""

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "w":
            ctx.counters["w_rounds"] = 8

    def after_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("w_rounds", 0) > 0:
            ctx.counters["w_rounds"] -= 1
            w_rank = max(1, min(4, ctx.ability_ranks[1]))
            pct = (0.03 + 0.01 * (w_rank - 1)) + 0.0001 * ctx.effective_ap
            ctx.bonus_raw_magical += pct * ctx.target_max_hp


@register_champion_mechanic("khazix")
class KhazixMechanic(ChampionMechanic):
    """Unseen Threat & Isolated Q: First AA adds magic damage; Q gains isolation amp."""

    def on_combat_start(self, ctx: MechanicContext) -> None:
        ctx.counters["unseen_threat"] = 1

    def before_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("unseen_threat", 0) > 0:
            ctx.counters["unseen_threat"] = 0
            ctx.bonus_raw_magical += _lvl_scale(14.0, 116.0, ctx.level) + 0.40 * ctx.effective_bonus_ad

    def before_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "q":
            ctx.damage_multiplier = 1.65
        elif ctx.ability_slot == "r":
            ctx.counters["unseen_threat"] = 1


@register_champion_mechanic("zed")
class ZedMechanic(ChampionMechanic):
    """Contempt for the Weak (<50% HP 7% max HP magic on AA, 10s CD) & Death Mark R store."""

    def on_combat_start(self, ctx: MechanicContext) -> None:
        ctx.floats["passive_ready_at"] = 0.0
        ctx.floats["r_detonate_at"] = -1.0
        ctx.floats["r_stored"] = 0.0

    def before_attack(self, ctx: MechanicContext) -> None:
        hp_frac = ctx.target_current_hp / max(1.0, ctx.target_max_hp)
        if hp_frac < 0.50 and ctx.time >= ctx.floats.get("passive_ready_at", 0.0):
            ctx.floats["passive_ready_at"] = ctx.time + 10.0
            ctx.bonus_raw_magical += 0.07 * ctx.target_max_hp

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "r":
            ctx.counters["r_active"] = 1
            ctx.floats["r_detonate_at"] = ctx.time + 3.0
            ctx.floats["r_stored"] = 0.0

    def on_damage_dealt(self, ctx: MechanicContext, total_damage: float) -> None:
        if ctx.counters.get("r_active", 0) > 0 and ctx.ability_slot != "r":
            ctx.floats["r_stored"] = ctx.floats.get("r_stored", 0.0) + total_damage

    def on_tick(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("r_active", 0) > 0 and ctx.time >= ctx.floats.get("r_detonate_at", 1e9):
            ctx.counters["r_active"] = 0
            r_rank = max(1, min(3, ctx.ability_ranks[3]))
            store_pct = (0.30, 0.42, 0.55)[r_rank - 1]
            ctx.bonus_raw_physical += ctx.effective_total_ad + store_pct * ctx.floats.get("r_stored", 0.0)
            ctx.floats["r_stored"] = 0.0


@register_champion_mechanic("lux")
class LuxMechanic(ChampionMechanic):
    """Illumination: Damaging abilities mark target; AA or R detonates bonus magic damage."""

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot in ("q", "e"):
            ctx.counters["illumination"] = 1
        elif ctx.ability_slot == "r":
            # Final Spark automatically triggers and refreshes Illumination
            if ctx.counters.get("illumination", 0) > 0:
                ctx.bonus_raw_magical += _lvl_scale(25.5, 190.0, ctx.level) + 0.25 * ctx.effective_ap
            ctx.counters["illumination"] = 1

    def before_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("illumination", 0) > 0:
            ctx.counters["illumination"] = 0
            ctx.bonus_raw_magical += _lvl_scale(25.5, 190.0, ctx.level) + 0.25 * ctx.effective_ap


@register_champion_mechanic("orianna")
class OriannaMechanic(ChampionMechanic):
    """Clockwork Windup: Every AA deals bonus magic damage that ramps on consecutive hits."""

    def before_attack(self, ctx: MechanicContext) -> None:
        stacks = min(2, ctx.counters.get("windup_stacks", 0))
        ctx.counters["windup_stacks"] = min(2, stacks + 1)
        mult = 1.0 + 0.20 * stacks
        ctx.bonus_raw_magical += (_lvl_scale(13.0, 55.0, ctx.level) + 0.15 * ctx.effective_ap) * mult


@register_champion_mechanic("akali")
class AkaliMechanic(ChampionMechanic):
    """Assassin's Mark: Ability casts prime an empowered magic AA scaling with bonus AD + AP."""

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot in ("q", "e", "r"):
            ctx.counters["assassins_mark"] = 1

    def before_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("assassins_mark", 0) > 0:
            ctx.counters["assassins_mark"] = 0
            ctx.bonus_raw_magical += (
                _lvl_scale(35.0, 175.0, ctx.level) + 0.60 * ctx.effective_bonus_ad + 0.55 * ctx.effective_ap
            )


@register_champion_mechanic("aatrox")
class AatroxMechanic(ChampionMechanic):
    """Deathbringer Stance + World Ender (R): Max-HP physical stab + self-healing."""

    def on_combat_start(self, ctx: MechanicContext) -> None:
        ctx.floats["db_ready_at"] = 0.0

    def before_attack(self, ctx: MechanicContext) -> None:
        if ctx.time >= ctx.floats.get("db_ready_at", 0.0):
            ctx.floats["db_ready_at"] = ctx.time + _lvl_scale(16.0, 10.0, ctx.level)
            pct = _lvl_scale(0.05, 0.12, ctx.level)
            bonus_raw = pct * ctx.target_max_hp
            ctx.bonus_raw_physical += bonus_raw
            ctx.healing_done += max(25.0, bonus_raw * 0.70)

    def after_ability(self, ctx: MechanicContext) -> None:
        # Sweetspot Q/W hits shave 2s off Deathbringer cooldown
        ctx.floats["db_ready_at"] = max(ctx.time, ctx.floats.get("db_ready_at", 0.0) - 2.0)


@register_champion_mechanic("garen")
class GarenMechanic(ChampionMechanic):
    """Judgment (E): 8-11 spin hits by level (+20% closest-target bonus) + armor shred.

    The shred comes from data/mechanics/parameters.json (7.3g: 10% -> 15%).
    """

    def provides_utility_cast(self, slot: str) -> bool:
        return slot == "w"

    def before_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "e":
            spins = min(11, 8 + (ctx.level // 4))
            ctx.damage_multiplier = float(spins)
            ctx.bonus_target_armor_shred = max(
                ctx.bonus_target_armor_shred, float(mechanic_param("garen", "judgment_armor_shred"))
            )

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "w":
            w_rank = max(1, min(4, ctx.ability_ranks[1]))
            ctx.shielding_done += (70.0 + 25.0 * (w_rank - 1)) + 0.14 * max(0.0, ctx.target_max_hp * 0.35)


@register_champion_mechanic("ezreal")
class EzrealMechanic(ChampionMechanic):
    """Rising Spell Force: Each ability cast grants +10% AS up to 5 stacks (50%)."""

    def after_ability(self, ctx: MechanicContext) -> None:
        rsf = min(5, ctx.counters.get("rsf_stacks", 0) + 1)
        ctx.counters["rsf_stacks"] = rsf
        ctx.bonus_attack_speed = max(ctx.bonus_attack_speed, 0.10 * rsf)


@register_champion_mechanic("tristana")
class TristanaMechanic(ChampionMechanic):
    """Explosive Charge (E): Builds up to 4 stacks on AAs and detonates for heavy AD/crit burst."""

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "e":
            ctx.counters["e_stacks"] = 1

    def after_attack(self, ctx: MechanicContext) -> None:
        st = ctx.counters.get("e_stacks", 0)
        if st > 0:
            st += 1
            if st >= 4:
                ctx.counters["e_stacks"] = 0
                e_rank = max(1, min(4, ctx.ability_ranks[2]))
                base = (70.0, 95.0, 120.0, 145.0)[e_rank - 1]
                ratio = (0.75, 0.95, 1.15, 1.35)[e_rank - 1]
                crit_amp = 1.0 + 0.33 * min(1.0, ctx.effective_crit_chance)
                ctx.bonus_raw_physical += (base + ratio * ctx.effective_bonus_ad) * 2.2 * crit_amp
            else:
                ctx.counters["e_stacks"] = st


@register_champion_mechanic("xayah")
class XayahMechanic(ChampionMechanic):
    """Clean Cuts + Bladecaller (E): Feather pull scales directly with Critical Strike Chance."""

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot in ("q", "w"):
            ctx.counters["feathers"] = min(8, ctx.counters.get("feathers", 0) + 2)
        elif ctx.ability_slot == "r":
            ctx.counters["feathers"] = min(8, ctx.counters.get("feathers", 0) + 5)
        elif ctx.ability_slot == "e":
            feathers = max(3, ctx.counters.get("feathers", 3))
            ctx.counters["feathers"] = 0
            e_rank = max(1, min(4, ctx.ability_ranks[2]))
            per_feather = ((55.0, 65.0, 75.0, 85.0)[e_rank - 1] + 0.60 * ctx.effective_bonus_ad) * (
                1.0 + 0.75 * min(1.0, ctx.effective_crit_chance)
            )
            # The kit E component already deals the first feather (tooltip numbers); add only the
            # others. Falloff/crit constants are unsourced assumptions (KNOWN_ISSUES D9).
            ctx.bonus_raw_physical += per_feather * 0.55 * (feathers - 1)

    def after_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("feathers", 0) < 8:
            ctx.counters["feathers"] = ctx.counters.get("feathers", 0) + 1


@register_champion_mechanic("kalista")
class KalistaMechanic(ChampionMechanic):
    """Rend (E): Accumulates spears on each AA and extracts them when E is cast."""

    def after_attack(self, ctx: MechanicContext) -> None:
        ctx.counters["spears"] = min(20, ctx.counters.get("spears", 0) + 1)

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "e":
            spears = ctx.counters.get("spears", 0)
            if spears > 0:
                ctx.counters["spears"] = 0
                e_rank = max(1, min(4, ctx.ability_ranks[2]))
                extra_per = (14.0, 22.0, 30.0, 38.0)[e_rank - 1] + 0.30 * ctx.effective_total_ad
                ctx.bonus_raw_physical += extra_per * spears


@register_champion_mechanic("rumble")
class RumbleMechanic(ChampionMechanic):
    """Junkyard Titan: Heat (+20 Q/W, +15 E), Danger Zone (>=50 -> 1.5x Q/W/E + MR shred), Overheat (>=150 -> +AS + on-hit magic)."""

    def provides_utility_cast(self, slot: str) -> bool:
        return slot == "w"

    def _add_heat(self, ctx: MechanicContext, amount: int) -> None:
        heat = min(150, ctx.counters.get("heat", 0) + amount)
        ctx.counters["heat"] = heat
        if heat >= 150 and ctx.time >= ctx.floats.get("overheat_until", -1.0):
            ctx.floats["overheat_until"] = ctx.time + 4.0
            ctx.bonus_attack_speed = max(ctx.bonus_attack_speed, _lvl_scale(0.55, 0.95, ctx.level))

    def before_attack(self, ctx: MechanicContext) -> None:
        if ctx.time <= ctx.floats.get("overheat_until", -1.0):
            ctx.bonus_raw_magical += _lvl_scale(5.0, 55.0, ctx.level) + 0.25 * ctx.effective_ap + 0.05 * ctx.target_max_hp

    def before_ability(self, ctx: MechanicContext) -> None:
        heat = ctx.counters.get("heat", 0)
        if heat >= 50 and ctx.ability_slot in ("q", "e"):
            ctx.damage_multiplier = 1.50
        if ctx.ability_slot == "e":
            shred = 0.15 if heat >= 50 else 0.10
            ctx.bonus_target_magic_shred = max(getattr(ctx, "bonus_target_magic_shred", 0.0), shred)

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot in ("q", "w"):
            self._add_heat(ctx, 20)
            if ctx.ability_slot == "w":
                base_shield = 67.0 + 25.0 * (max(1, min(4, ctx.ability_ranks[1])) - 1)
                ctx.shielding_done += base_shield * (1.5 if ctx.counters.get("heat", 0) >= 50 else 1.0)
        elif ctx.ability_slot == "e":
            self._add_heat(ctx, 15)


@register_champion_mechanic("vladimir")
class VladimirMechanic(ChampionMechanic):
    """Crimson Rush (every 3rd Q +85% dmg & heal), full-charge E (2.0x), and Hemoplague R (+10% amp)."""

    def on_combat_start(self, ctx: MechanicContext) -> None:
        ctx.floats["r_amp_until"] = -1.0

    def before_ability(self, ctx: MechanicContext) -> None:
        mult = 1.10 if ctx.time <= ctx.floats.get("r_amp_until", -1.0) else 1.0
        if ctx.ability_slot == "q":
            q_cnt = ctx.counters.get("q_casts", 0) + 1
            if q_cnt >= 3:
                ctx.counters["q_casts"] = 0
                mult *= 1.85
                ctx.counters["crimson_rush"] = 1
            else:
                ctx.counters["q_casts"] = q_cnt
                ctx.counters["crimson_rush"] = 0
        elif ctx.ability_slot == "e":
            # Model charged Tides of Blood release (+100% max charge)
            mult *= 2.0
        ctx.damage_multiplier = mult

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "q":
            q_rank = max(1, min(4, ctx.ability_ranks[0]))
            base_heal = (15.0, 20.0, 25.0, 30.0)[q_rank - 1] + 0.30 * ctx.effective_ap
            if ctx.counters.get("crimson_rush", 0) > 0:
                base_heal += _lvl_scale(30.0, 180.0, ctx.level) + 0.35 * ctx.effective_ap
            ctx.healing_done += base_heal
        elif ctx.ability_slot == "r":
            ctx.floats["r_amp_until"] = ctx.time + 4.0
            ctx.healing_done += 100.0 + 0.50 * ctx.effective_ap


@register_champion_mechanic("sett")
class SettMechanic(ChampionMechanic):
    """Knuckle Down (2x Q max-HP AAs), Showstopper, and Haymaker Grit true-damage + shield override."""

    kit_scaling_slots = frozenset({"w"})  # Haymaker scales with Grit spent, modelled below

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "q":
            ctx.counters["q_punches"] = 2

    def before_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("q_punches", 0) > 0:
            ctx.counters["q_punches"] -= 1
            q_rank = max(1, min(4, ctx.ability_ranks[0]))
            pct = (0.016, 0.020, 0.024, 0.028)[q_rank - 1] + 0.0002 * ctx.effective_total_ad
            ctx.bonus_raw_physical += pct * ctx.target_max_hp

    def before_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "w":
            # The kit W component carries the tooltip's flat base (80/105/130/155 true damage); this
            # hook adds only the Grit part. WR tooltip: "80加上相当于豪意消耗25%（25%+0.275%额外攻击力）
            # 的真实伤害". The Grit pool itself is an assumption (KNOWN_ISSUES D9), not WR data.
            grit = 240.0 + 18.0 * ctx.level
            grit_ratio = 0.25 + 0.00275 * ctx.effective_bonus_ad
            ctx.bonus_raw_true += grit * grit_ratio
            ctx.shielding_done += grit


@register_champion_mechanic("morgana")
class MorganaMechanic(ChampionMechanic):
    """Tormented Shadow (W multi-tick DoT scaling with target missing HP) + Soul Siphon 20% healing."""

    def before_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "w":
            missing_pct = max(0.0, 1.0 - (ctx.target_current_hp / max(1.0, ctx.target_max_hp)))
            # ~6 ticks over 3s in real fights, each tick amplified up to +170% by missing HP
            ctx.damage_multiplier = 6.0 * (1.0 + 1.40 * missing_pct)

    def on_damage_dealt(self, ctx: MechanicContext, total_damage: float) -> None:
        if ctx.action_kind == "ability" and total_damage > 0.0:
            ctx.healing_done += 0.20 * total_damage


@register_champion_mechanic("riven")
class RivenMechanic(ChampionMechanic):
    """Runic Blade (up to 3 empowered AA charges from abilities) + 3-cast Broken Wings Q + E shield."""

    def provides_utility_cast(self, slot: str) -> bool:
        return slot == "e"

    def before_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "q":
            ctx.damage_multiplier = 3.0

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot in ("q", "w", "e", "r"):
            add = 3 if ctx.ability_slot == "q" else 1
            ctx.counters["rb_charges"] = min(3, ctx.counters.get("rb_charges", 0) + add)
        if ctx.ability_slot == "e":
            e_rank = max(1, min(4, ctx.ability_ranks[2]))
            ctx.shielding_done += (75.0, 105.0, 135.0, 165.0)[e_rank - 1] + 0.90 * ctx.effective_bonus_ad

    def before_attack(self, ctx: MechanicContext) -> None:
        if ctx.counters.get("rb_charges", 0) > 0:
            ctx.counters["rb_charges"] -= 1
            ctx.bonus_raw_physical += _lvl_scale(0.22, 0.48, ctx.level) * ctx.effective_total_ad


@register_champion_mechanic("swain")
class SwainMechanic(ChampionMechanic):
    """Nevermove (E) return + Demonic Ascension (R) periodic drain ticks & heal."""

    def on_combat_start(self, ctx: MechanicContext) -> None:
        ctx.floats["r_until"] = -1.0

    def before_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "e":
            ctx.damage_multiplier = 2.0

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "r":
            ctx.floats["r_until"] = ctx.time + 6.0

    def on_tick(self, ctx: MechanicContext) -> None:
        if ctx.time <= ctx.floats.get("r_until", -1.0):
            r_rank = max(1, min(3, ctx.ability_ranks[3]))
            ctx.bonus_raw_magical += (20.0, 35.0, 50.0)[r_rank - 1] + 0.12 * ctx.effective_ap
            ctx.healing_done += (15.0, 25.0, 35.0)[r_rank - 1] + 0.10 * ctx.effective_ap


@register_champion_mechanic("fiddlesticks")
class FiddlesticksMechanic(ChampionMechanic):
    """Bountiful Harvest (W multi-tick drain & heal) + Crowstorm (R) 5s AoE channel ticks."""

    def on_combat_start(self, ctx: MechanicContext) -> None:
        ctx.floats["r_until"] = -1.0

    def before_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "w":
            ctx.damage_multiplier = 2.2

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot == "w":
            ctx.healing_done += 60.0 + 0.25 * ctx.effective_ap
        elif ctx.ability_slot == "r":
            ctx.floats["r_until"] = ctx.time + 5.0

    def on_tick(self, ctx: MechanicContext) -> None:
        if ctx.time <= ctx.floats.get("r_until", -1.0):
            r_rank = max(1, min(3, ctx.ability_ranks[3]))
            ctx.bonus_raw_magical += (120.0, 225.0, 330.0)[r_rank - 1] + 0.45 * ctx.effective_ap


@register_champion_mechanic("mordekaiser")
class MordekaiserMechanic(ChampionMechanic):
    """Darkness Rise (3%-15% Magic Pen, +30% AP magic AA on-hit, 1s aura DoT) + Indestructible (W)."""

    def on_combat_start(self, ctx: MechanicContext) -> None:
        ctx.bonus_target_magic_shred = _lvl_scale(0.03, 0.15, ctx.level)
        ctx.counters["dr_stacks"] = 0
        ctx.floats["dr_until"] = -1.0
        ctx.floats["w_stored"] = 0.0

    def provides_utility_cast(self, slot: str) -> bool:
        return slot == "w"

    def _add_darkness_stack(self, ctx: MechanicContext) -> None:
        stacks = min(3, ctx.counters.get("dr_stacks", 0) + 1)
        ctx.counters["dr_stacks"] = stacks
        if stacks >= 3:
            ctx.floats["dr_until"] = ctx.time + 5.0

    def before_attack(self, ctx: MechanicContext) -> None:
        # Darkness Rise adds +30% AP as magical on-hit damage on every basic attack.
        if ctx.effective_ap > 0.0:
            ctx.bonus_raw_magical += 0.30 * ctx.effective_ap
        self._add_darkness_stack(ctx)

    def after_ability(self, ctx: MechanicContext) -> None:
        if ctx.ability_slot in ("q", "e", "r"):
            self._add_darkness_stack(ctx)
        elif ctx.ability_slot == "w":
            stored = max(120.0, min(750.0, ctx.floats.get("w_stored", 0.0)))
            ctx.floats["w_stored"] = 0.0
            w_rank = max(1, min(4, ctx.ability_ranks[1]))
            heal_ratio = (0.35, 0.37, 0.40, 0.42)[w_rank - 1]
            ctx.shielding_done += stored
            ctx.healing_done += stored * heal_ratio

    def on_damage_dealt(self, ctx: MechanicContext, total_damage: float) -> None:
        if total_damage > 0.0:
            ctx.floats["w_stored"] = min(750.0, ctx.floats.get("w_stored", 0.0) + 0.35 * total_damage)

    def on_tick(self, ctx: MechanicContext) -> None:
        if ctx.time <= ctx.floats.get("dr_until", -1.0):
            base_tick = _lvl_scale(5.0, 15.0, ctx.level)
            hp_pct = _lvl_scale(0.01, 0.05, ctx.level)
            ctx.bonus_raw_magical += base_tick + 0.30 * ctx.effective_ap + hp_pct * ctx.target_max_hp


@register_champion_mechanic("corki")
class CorkiMechanic(ChampionMechanic):
    """Hextech Munitions (WR API hero/10060.js, version 7.3, passive tooltip):

    "普通攻击和咒刃效果造成16%额外真实伤害" - basic attacks and Spellblade effects deal 16% extra
    true damage.

    The tooltip gives 16% with no level scaling. It does not say what the 16% is taken of. This
    plugin applies it to the attack's mitigated physical damage after item procs, which include
    Spellblade. Other on-hit physical procs are therefore also counted (KNOWN_ISSUES D9).
    """

    PASSIVE_TRUE_RATIO = 0.16  # tooltip value
    kit_damage_types = {"passive": frozenset({"true"})}

    def after_attack(self, ctx: MechanicContext) -> None:
        ctx.bonus_raw_true += self.PASSIVE_TRUE_RATIO * ctx.hit_physical


@register_champion_mechanic("amumu")
class AmumuMechanic(ChampionMechanic):
    """Cursed Touch (WR API hero/10004.js, version 7.3, passive tooltip):

    "普通攻击会诅咒被命中的敌人，短时间内，其后续承受魔法伤害时将额外承受10%的真实伤害，持续3秒。
    …若再次对目标施加诅咒，会重置此技能效果的持续时间。" Basic attacks curse the target for 3 s.
    Magic damage the target takes *afterwards* adds 10% of it as true damage. Re-applying the curse
    refreshes the duration.

    "承受" means damage taken, so 10% of the mitigated magic damage is used. The attack that applies
    the curse does not benefit from it ("后续"). A curse from an earlier attack does apply to an
    attack's on-hit magic damage. Only the champion's own damage is modelled; allies' magic damage
    on the cursed target is out of scope.
    """

    CURSE_DURATION = 3.0  # tooltip value
    CURSE_TRUE_RATIO = 0.10  # tooltip value
    kit_damage_types = {"passive": frozenset({"true"})}

    def _cursed(self, ctx: MechanicContext) -> bool:
        return ctx.time < ctx.floats.get("curse_until", -1.0)

    def after_attack(self, ctx: MechanicContext) -> None:
        if self._cursed(ctx):
            ctx.bonus_raw_true += self.CURSE_TRUE_RATIO * ctx.hit_magical
        ctx.floats["curse_until"] = ctx.time + self.CURSE_DURATION

    def after_ability(self, ctx: MechanicContext) -> None:
        if self._cursed(ctx):
            ctx.bonus_raw_true += self.CURSE_TRUE_RATIO * ctx.hit_magical
