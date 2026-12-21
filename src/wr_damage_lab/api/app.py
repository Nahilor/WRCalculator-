"""FastAPI backend for the Build Optimizer: champion/item lists and one optimize endpoint."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from wr_damage_lab.champions.yone import TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.optimizer import OptimizationObjective, OptimizerConfig, optimize_champion_build
from wr_damage_lab.optimizer.leaderboard import champion_archetype
from wr_damage_lab.optimizer.role_defaults import role_defaults
from wr_damage_lab.optimizer.team_comp import analyze_enemy_team, estimate_enemy_incoming_dps
from wr_damage_lab.simulator import parse_combo_string
from wr_damage_lab.ui.helpers import OBJECTIVE_LABELS, TARGET_PRESETS

ROOT = Path(__file__).resolve().parents[3]
ICONS = ROOT / "assets" / "icons"
FRONTEND_DIST = ROOT / "frontend" / "dist"

app = FastAPI(title="Wild Rift Build Optimizer API")


@lru_cache(maxsize=1)
def _data():  # type: ignore[no-untyped-def]
    db = load_game_database()
    return db, load_all_kits(expected_patch=db.metadata.patch_version)


class TargetIn(BaseModel):
    max_hp: float = Field(gt=0)
    armor: float = Field(ge=0)
    magic_resist: float = Field(ge=0)
    bonus_hp: float = Field(default=0.0, ge=0)


class OptimizeRequest(BaseModel):
    champion_id: str
    level: int = Field(default=15, ge=1, le=15)
    goal: OptimizationObjective | None = None  # None: the champion's default goal
    target_preset: str | None = "Practice Dummy"
    target: TargetIn | None = None  # overrides target_preset
    combo: str | None = None  # a scripted combo; overrides fight_seconds
    fight_seconds: float | None = Field(default=None, gt=0, le=30)  # a timed fight
    # combo and fight_seconds both None: the champion's role default
    num_core_items: int = Field(default=5, ge=1, le=5)
    include_boots: bool = True
    fixed_item_ids: list[str] = Field(default_factory=list)
    excluded_item_ids: list[str] = Field(default_factory=list)
    max_gold: int | None = Field(default=None, ge=0)
    top_k: int = Field(default=5, ge=1, le=10)
    enemies: list[str] = Field(default_factory=list, max_length=5)  # enemy champion ids; overrides the target


def champion_defaults(champion_id: str) -> dict[str, object]:
    """Role-aware default goal and fight model, with the reason shown to the user (D-026)."""
    _, kits = _data()
    return role_defaults(kits[champion_id]).model_dump(mode="json")


@app.get("/api/champions")
def champions() -> list[dict[str, object]]:
    db, kits = _data()
    return [
        {
            "id": c.id,
            "name": c.name,
            "title": c.title,
            "archetype": champion_archetype(kits[c.id]),
            "icon": f"/icons/champions/{c.id}.png" if (ICONS / "champions" / f"{c.id}.png").exists() else None,
            "defaults": champion_defaults(c.id),
        }
        for c in sorted(db.champions.values(), key=lambda c: c.name)
        if c.id in kits
    ]


@app.get("/api/items")
def items() -> list[dict[str, object]]:
    db, _ = _data()
    return [
        {
            "id": i.id,
            "name": i.name,
            "cost": i.cost,
            "category": i.category,
            "is_boots": i.is_boots,
            "is_enchantment": i.is_enchantment,
            "icon": f"/icons/items/{i.id}.png" if (ICONS / "items" / f"{i.id}.png").exists() else None,
        }
        for i in sorted(db.items.values(), key=lambda i: i.name)
    ]


@app.get("/api/options")
def options() -> dict[str, object]:
    return {
        "goals": [{"id": g.value, "label": OBJECTIVE_LABELS.get(g.value, g.value)} for g in OptimizationObjective
                  if g != OptimizationObjective.CUSTOM_WEIGHTED],
        "target_presets": TARGET_PRESETS,
    }


@app.post("/api/optimize")
def optimize(req: OptimizeRequest) -> dict[str, object]:
    db, kits = _data()
    if req.champion_id not in kits:
        raise HTTPException(404, f"Unknown champion '{req.champion_id}'")
    unknown = [e for e in req.enemies if e not in kits]
    if unknown:
        raise HTTPException(404, f"Unknown enemy champion(s): {', '.join(unknown)}")
    if req.target is not None:
        target = TargetProfile(**req.target.model_dump())
    elif req.target_preset in TARGET_PRESETS:
        target = TargetProfile(**TARGET_PRESETS[req.target_preset])
    else:
        raise HTTPException(422, f"Unknown target preset '{req.target_preset}'")
    defaults = champion_defaults(req.champion_id)
    goal = req.goal or OptimizationObjective(str(defaults["goal"]))
    if req.combo:
        combo, fight = req.combo, None
    elif req.fight_seconds:
        combo, fight = None, req.fight_seconds
    else:
        combo, fight = defaults["combo"], defaults["fight_seconds"]
    fight_text = f"a {fight:g}-second timed fight (attack speed and cooldowns)" if fight else f"one combo ({combo})"
    enemy_cfg: dict[str, object] = {}
    enemy_out: dict[str, object] | None = None
    if req.enemies:
        # D-027: the enemy team sets the targets, the damage type you take, and how long you live.
        comp = analyze_enemy_team(req.enemies, db.champions, kits, enemy_level=req.level)
        dps = [estimate_enemy_incoming_dps(db.get_champion(e), kits[e], list(db.items.values()), level=req.level)
               for e in req.enemies]
        incoming = sum(dps) / len(dps)
        enemy_cfg = {
            "target_weights": comp.weighted_targets,
            "physical_threat_share": comp.physical_threat_share,
            "magical_threat_share": comp.magical_threat_share,
            "enemy_heal_threat_count": len(comp.healing_threats),
            "enemy_shield_threat_count": len(comp.shield_threats),
            "enemy_incoming_dps": incoming,
            "enemy_damage_phys_share": comp.physical_threat_share,
        }
        enemy_out = {
            "champions": [{"id": e.champion_id, "name": e.champion_name, "archetype": e.archetype,
                           "damage": e.damage_bias, "max_hp": round(e.target_profile.max_hp),
                           "armor": round(e.target_profile.armor), "magic_resist": round(e.target_profile.magic_resist)}
                          for e in comp.enemies],
            "physical_share": comp.physical_threat_share,
            "incoming_dps": round(incoming),
            "healers": comp.healing_threats,
            "shielders": comp.shield_threats,
        }
    try:
        steps = parse_combo_string(str(combo)) if combo else []
        cfg = OptimizerConfig(
            fight_duration_seconds=fight,
            survivability_weight=float(defaults["survivability_weight"]) if req.goal is None else 0.0,
            objective=goal, num_core_items=req.num_core_items, include_boots=req.include_boots,
            fixed_item_ids=req.fixed_item_ids, excluded_item_ids=req.excluded_item_ids, max_gold=req.max_gold,
            top_k=req.top_k, beam_width=10, analyze_attribution=True, **enemy_cfg,
        )
        res = optimize_champion_build(
            db.get_champion(req.champion_id), kits[req.champion_id], list(db.items.values()), steps,
            level=req.level, target=target, config=cfg, rune_catalog=list(db.runes.values()),
        )
        boot_options = _boot_options(req, res.recommendations[0] if res.recommendations else None, cfg, steps, target)
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc

    items_by_id = db.items
    builds = []
    best = res.recommendations[0] if res.recommendations else None
    for rec in res.recommendations:
        t = rec.simulation.totals
        total = t.total or 1.0
        builds.append({
            "rank": rec.rank,
            "items": [{"id": iid, "name": items_by_id[iid].name, "cost": items_by_id[iid].cost} for iid in rec.item_ids],
            "enchantment": rec.enchantment_name,
            "total_cost": rec.total_gold_cost,
            "score": round(rec.score, 1),
            "vs_best": _vs_best(rec, best, goal),
            "alive_fraction": round(rec.alive_fraction, 3) if rec.alive_fraction is not None else None,
            "damage": round(t.total),
            "dps": round(rec.simulation.dps, 1),
            "damage_split": {"physical": round(t.physical / total, 3), "magical": round(t.magical / total, 3),
                             "true": round(t.true / total, 3)},
            "damage_by_action": {k: round(v.total) for k, v in rec.simulation.breakdown_by_action.items()},
            "average_ehp": round(rec.average_ehp),
            "ability_haste": round(rec.ability_haste),
            "support_utility": round(rec.support_utility_score),
        })
    why = [
        {"item_id": c.item_id, "item_name": c.item_name, "score_pct": round(c.score_delta_pct, 1),
         "damage_pct": round(c.damage_delta_pct, 1), "ehp": round(c.ehp_delta),
         "heal_shield": round(c.healing_delta + c.shielding_delta)}
        for c in (res.attribution.contributions if res.attribution else [])
    ]
    kit = kits[req.champion_id]
    return {
        "champion_id": req.champion_id,
        "goal": {"id": goal.value, "label": OBJECTIVE_LABELS.get(goal.value, goal.value)},
        "combo": combo,
        "fight_seconds": fight,
        "defaults_reason": defaults["reason"] if req.goal is None and not req.combo and not req.fight_seconds else None,
        "target": target.model_dump(include={"max_hp", "armor", "magic_resist", "bonus_hp"}),
        "builds": builds,
        "why_top_build": why,
        "boot_options": boot_options,
        "enemies": enemy_out,
        "evaluated_builds": res.evaluated_builds,
        "elapsed_ms": round(res.elapsed_ms),
        "assumptions": [
            (f"Level {req.level}, {fight_text} against the enemy team's estimated stats (weighted by role). "
             f"You take the average enemy's estimated damage ({enemy_out['incoming_dps']} per second, "
             f"{round(100 * float(enemy_out['physical_share']))}% physical); a build only scores while it is alive. "
             "Enemy items are a standard set per role, not their real build; no runes."
             if enemy_out else
             f"Level {req.level}, {fight_text} against a stationary target that does not fight back; no runes."),
            "A close call is within 3% of the best on damage (and toughness or heal/shield where the goal uses them): "
            "small model errors can swap their order, so pick by what you prefer.",
            "The score is a heuristic for comparing builds, not a win probability.",
        ],
        "kit_notes": [n for n in getattr(kit, "unverified_notes", []) if n.startswith(("[inferred]", "[unknown]"))],
    }


def _boot_options(req: OptimizeRequest, best, cfg: OptimizerConfig, steps, target) -> list[dict[str, object]]:  # type: ignore[no-untyped-def]
    """Every boot on the best build's other items, scored relative to the best boot (D-027)."""
    db, kits = _data()
    if best is None or not req.include_boots:
        return []
    core = [i for i in best.item_ids if not db.items[i].is_boots and not db.items[i].is_enchantment]
    boots = [i.id for i in db.items.values() if i.is_boots and i.id not in req.excluded_item_ids]
    bcfg = cfg.model_copy(update={
        # Only the build's own items and the boots are allowed, so the boot is the only free choice.
        "fixed_item_ids": [], "candidate_item_ids": core + boots, "num_core_items": len(core), "beam_width": None,
        "include_boots": True, "include_enchantment": False, "top_k": len(boots), "max_gold": None,
        "analyze_attribution": False, "refine_by_1_swap": False, "refine_by_2_swap": False,
    })
    res = optimize_champion_build(
        db.get_champion(req.champion_id), kits[req.champion_id], list(db.items.values()), steps,
        level=req.level, target=target, config=bcfg,
    )
    rows = []
    for rec in res.recommendations:
        boot = next((i for i in rec.item_ids if db.items[i].is_boots), None)
        if boot and all(r["id"] != boot for r in rows):
            rows.append({"id": boot, "name": db.items[boot].name, "cost": db.items[boot].cost,
                         "vs_best": _vs_best(rec, res.recommendations[0], bcfg.objective)})
    return rows  # already in score order


def _pct(a: float, b: float) -> float:
    return round(100.0 * (a - b) / b, 1) if b > 0 else 0.0


def _vs_best(rec, best, goal: OptimizationObjective) -> dict[str, object]:  # type: ignore[no-untyped-def]
    """Real differences from the best build, and whether it is a close call (D-027).

    Scores are rescaled against the other results, so their ratios mean little; these are the
    quantities the score is built from. A close call is within 3% on every one the goal uses.
    """
    d = {"damage_pct": _pct(rec.simulation.totals.total, best.simulation.totals.total),
         "ehp_pct": _pct(rec.average_ehp, best.average_ehp)}
    if goal == OptimizationObjective.ENCHANTER_UTILITY:
        d["utility_pct"] = _pct(rec.support_utility_score, best.support_utility_score)
    used = [] if goal == OptimizationObjective.ENCHANTER_UTILITY else ["damage_pct"]
    if goal in (OptimizationObjective.BALANCED_BRUISER, OptimizationObjective.ENCHANTER_UTILITY) or (
        rec.alive_fraction is not None
    ):
        used.append("ehp_pct")
    if "utility_pct" in d:
        used.append("utility_pct")
    return {**d, "close_call": all(abs(float(d[k])) <= 3.0 for k in used)}


if ICONS.exists():
    app.mount("/icons", StaticFiles(directory=ICONS), name="icons")
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
