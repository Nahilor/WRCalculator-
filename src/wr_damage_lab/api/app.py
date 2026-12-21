"""FastAPI backend: champion/item lists, the build optimizer, player builds and the build calculator."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from wr_damage_lab.champions.yone import TargetProfile
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.optimizer import OptimizationObjective, OptimizerConfig, optimize_champion_build
from wr_damage_lab.optimizer.yone_optimizer import evaluate_builds
from wr_damage_lab.optimizer.leaderboard import champion_archetype
from wr_damage_lab.optimizer.role_defaults import role_defaults
from wr_damage_lab.optimizer.team_comp import analyze_enemy_team, estimate_enemy_incoming_dps
from wr_damage_lab.simulator import parse_combo_string
from wr_damage_lab.ui.helpers import OBJECTIVE_LABELS, TARGET_PRESETS

ROOT = Path(__file__).resolve().parents[3]
ICONS = ROOT / "assets" / "icons"
FRONTEND_DIST = ROOT / "frontend" / "dist"

app = FastAPI(title="Wild Rift Build Optimizer API")

FINALISTS = 10  # the search's best builds that are reranked with fight-length averaging (D-027)
FIGHT_LENGTH_SPREAD = 1.0  # seconds either side of the fight length (D-027)


@lru_cache(maxsize=1)
def _data():  # type: ignore[no-untyped-def]
    db = load_game_database()
    return db, load_all_kits(expected_patch=db.metadata.patch_version)


class TargetIn(BaseModel):
    max_hp: float = Field(gt=0)
    armor: float = Field(ge=0)
    magic_resist: float = Field(ge=0)
    bonus_hp: float = Field(default=0.0, ge=0)


class FightRequest(BaseModel):
    """Who you are and what you fight: shared by the optimizer and the build calculator."""

    champion_id: str
    level: int = Field(default=15, ge=1, le=15)
    goal: OptimizationObjective | None = None  # None: the champion's default goal
    target_preset: str | None = "Practice Dummy"
    target: TargetIn | None = None  # overrides target_preset
    combo: str | None = None  # a scripted combo; overrides fight_seconds
    fight_seconds: float | None = Field(default=None, gt=0, le=30)  # a timed fight
    # combo and fight_seconds both None: the champion's role default
    enemies: list[str] = Field(default_factory=list, max_length=5)  # enemy champion ids; overrides the target
    focus_count: int = Field(default=1, ge=1, le=5)  # how many enemies hit you at once (the hardest hitters)


class OptimizeRequest(FightRequest):
    num_core_items: int = Field(default=5, ge=1, le=5)
    include_boots: bool = True
    fixed_item_ids: list[str] = Field(default_factory=list)
    excluded_item_ids: list[str] = Field(default_factory=list)
    max_gold: int | None = Field(default=None, ge=0)
    top_k: int = Field(default=5, ge=1, le=10)


class BuildIn(BaseModel):
    label: str = ""
    items: list[str] = Field(min_length=1, max_length=7)  # boots, up to 5 items, optional boots enchantment


class EvaluateRequest(FightRequest):
    builds: list[BuildIn] = Field(min_length=1, max_length=6)
    suggest_swaps: bool = True  # best replacement for each item of the first build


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


class _Fight:
    """A request resolved into the optimizer's terms: goal, fight model, target and enemy team."""

    def __init__(self, req: FightRequest) -> None:
        db, kits = _data()
        if req.champion_id not in kits:
            raise HTTPException(404, f"Unknown champion '{req.champion_id}'")
        unknown = [e for e in req.enemies if e not in kits]
        if unknown:
            raise HTTPException(404, f"Unknown enemy champion(s): {', '.join(unknown)}")
        if req.target is not None:
            self.target = TargetProfile(**req.target.model_dump())
        elif req.target_preset in TARGET_PRESETS:
            self.target = TargetProfile(**TARGET_PRESETS[req.target_preset])
        else:
            raise HTTPException(422, f"Unknown target preset '{req.target_preset}'")
        self.req = req
        self.champion, self.kit = db.get_champion(req.champion_id), kits[req.champion_id]
        self.defaults = champion_defaults(req.champion_id)
        self.goal = req.goal or OptimizationObjective(str(self.defaults["goal"]))
        if req.combo:
            self.combo, self.fight = req.combo, None
        elif req.fight_seconds:
            self.combo, self.fight = None, req.fight_seconds
        else:
            self.combo, self.fight = self.defaults["combo"], self.defaults["fight_seconds"]
        try:
            self.steps = parse_combo_string(str(self.combo)) if self.combo else []
        except (KeyError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc
        self.enemy_cfg: dict[str, object] = {}
        self.enemies: dict[str, object] | None = None
        if req.enemies:
            self._enemy_team(req)

    def _enemy_team(self, req: FightRequest) -> None:
        # D-027/D-028: the enemy team sets the targets, the damage type you take, and how long you live.
        db, kits = _data()
        comp = analyze_enemy_team(req.enemies, db.champions, kits, enemy_level=req.level)
        dps = {e: estimate_enemy_incoming_dps(db.get_champion(e), kits[e], list(db.items.values()), level=req.level)
               for e in req.enemies}
        # The N hardest-hitting enemies focus you (N is the user's setting, default 1).
        focus = sorted(req.enemies, key=lambda e: -dps[e])[: min(req.focus_count, len(req.enemies))]
        share = {e.champion_id: e.physical_share for e in comp.enemies}
        incoming = sum(dps[e] for e in focus)
        phys = sum(dps[e] * share[e] for e in focus) / incoming if incoming > 0 else 0.5
        self.enemy_cfg = {
            "target_weights": comp.weighted_targets,
            "physical_threat_share": phys,
            "magical_threat_share": 1.0 - phys,
            "enemy_heal_threat_count": len(comp.healing_threats),
            "enemy_shield_threat_count": len(comp.shield_threats),
            "enemy_incoming_dps": incoming,
            "enemy_damage_phys_share": phys,
        }
        names = {e.champion_id: e.champion_name for e in comp.enemies}
        self.enemies = {
            "champions": [{"id": e.champion_id, "name": e.champion_name, "archetype": e.archetype,
                           "damage": e.damage_bias, "max_hp": round(e.target_profile.max_hp),
                           "armor": round(e.target_profile.armor), "magic_resist": round(e.target_profile.magic_resist),
                           "dps": round(dps[e.champion_id]), "focusing": e.champion_id in focus}
                          for e in comp.enemies],
            "focus": [names[e] for e in focus],
            "physical_share": round(phys, 3),
            "incoming_dps": round(incoming),
            "healers": comp.healing_threats,
            "shielders": comp.shield_threats,
            "cc": comp.cc_threats,
        }

    def config(self, **extra: object) -> OptimizerConfig:
        return OptimizerConfig(
            fight_duration_seconds=self.fight,
            survivability_weight=float(self.defaults["survivability_weight"]) if self.req.goal is None else 0.0,
            objective=self.goal, **self.enemy_cfg, **extra,  # type: ignore[arg-type]
        )

    def final_config(self, **extra: object) -> OptimizerConfig:
        """For scoring given builds: fight-length averaging on (D-028)."""
        return self.config(fight_length_spread=FIGHT_LENGTH_SPREAD if self.fight else 0.0, **extra)

    def evaluate(self, builds: list[list[str]]):  # type: ignore[no-untyped-def]
        db, _ = _data()
        try:
            return evaluate_builds(self.champion, self.kit, list(db.items.values()), self.steps, builds,
                                   level=self.req.level, target=self.target, config=self.final_config())
        except (KeyError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc

    def assumptions(self) -> list[str]:
        fight_text = (f"a {self.fight:g}-second timed fight (attack speed and cooldowns), averaged over 1 s shorter "
                      "and longer so a cast landing just inside the cut-off does not decide it"
                      if self.fight else f"one combo ({self.combo})")
        e = self.enemies
        return [
            (f"Level {self.req.level}, {fight_text}, against the enemy team's estimated stats (weighted by role). "
             f"{' and '.join(e['focus'])} focus you: about {e['incoming_dps']} damage per second, "  # type: ignore[arg-type,index]
             f"{round(100 * float(e['physical_share']))}% physical (estimated); a build only scores while it is alive. "  # type: ignore[arg-type,index]
             "Enemy items are a standard set per role, not their real build; no runes."
             if e else
             f"Level {self.req.level}, {fight_text}, against a stationary target that does not fight back; no runes."),
            "Item passives marked 'not simulated' count only for their stats.",
            "A close call is within 3% of the best on damage (and toughness or heal/shield where the goal uses them): "
            "small model errors can swap their order, so pick by what you prefer.",
            "The score is a heuristic for comparing builds, not a win probability.",
        ]

    def header(self) -> dict[str, object]:
        return {
            "champion_id": self.req.champion_id,
            "goal": {"id": self.goal.value, "label": OBJECTIVE_LABELS.get(self.goal.value, self.goal.value)},
            "combo": self.combo,
            "fight_seconds": self.fight,
            "defaults_reason": (self.defaults["reason"] if self.req.goal is None and not self.req.combo
                                and not self.req.fight_seconds else None),
            "target": self.target.model_dump(include={"max_hp", "armor", "magic_resist", "bonus_hp"}),
            "enemies": self.enemies,
            "assumptions": self.assumptions(),
            "kit_notes": [n for n in getattr(self.kit, "unverified_notes", []) if n.startswith(("[inferred]", "[unknown]"))],
        }


def _build_out(rec, best, goal: OptimizationObjective, label: str = "") -> dict[str, object]:  # type: ignore[no-untyped-def]
    items_by_id = _data()[0].items
    t = rec.simulation.totals
    total = t.total or 1.0
    return {
        "label": label,
        "items": [{"id": iid, "name": items_by_id[iid].name, "cost": items_by_id[iid].cost,
                   "simulated": not any(n.startswith("[not simulated]") for n in items_by_id[iid].unverified_notes)}
                  for iid in rec.item_ids if not items_by_id[iid].is_enchantment],
        "enchantment": next((items_by_id[i].name for i in rec.item_ids if items_by_id[i].is_enchantment), None),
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
    }


@app.post("/api/optimize")
def optimize(req: OptimizeRequest) -> dict[str, object]:
    db, _ = _data()
    f = _Fight(req)
    catalog = list(db.items.values())
    try:
        cfg = f.config(num_core_items=req.num_core_items, include_boots=req.include_boots,
                       fixed_item_ids=req.fixed_item_ids, excluded_item_ids=req.excluded_item_ids, max_gold=req.max_gold,
                       top_k=max(req.top_k, FINALISTS), beam_width=10, analyze_attribution=False)
        res = optimize_champion_build(f.champion, f.kit, catalog, f.steps, level=req.level, target=f.target, config=cfg,
                                      rune_catalog=list(db.runes.values()))
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    # D-028: rerank the finalists on one fixed reference, averaging the fight over T-1, T, T+1 s.
    finalists = []  # each build with its boots enchantment, which carries real stats (e.g. Stasis)
    for r in res.recommendations:
        full = list(r.item_ids)
        if r.enchantment_id and r.enchantment_id not in full:
            full.append(r.enchantment_id)
        finalists.append(full)
    ranked = f.evaluate(finalists)[: req.top_k] if finalists else []
    best = ranked[0] if ranked else None
    final_cfg = f.final_config()
    return {
        **f.header(),
        "builds": [{**_build_out(r, best, f.goal), "rank": i} for i, r in enumerate(ranked, start=1)],
        "why_top_build": _why(req, best, final_cfg, f.steps, f.target),
        "boot_options": _boot_options(req, best, final_cfg, f.steps, f.target, req.excluded_item_ids, req.include_boots),
        "evaluated_builds": res.evaluated_builds,
        "elapsed_ms": round(res.elapsed_ms),
    }


@app.get("/api/builds/{champion_id}")
def player_builds(champion_id: str) -> dict[str, object]:
    """Builds players use, from community guides (D-030). Empty when none are saved for the champion."""
    entry = _player_builds().get(champion_id)
    return entry or {"builds": []}


@lru_cache(maxsize=1)
def _player_builds() -> dict[str, dict[str, object]]:
    p = ROOT / "data" / "builds" / "wildriftfire.json"
    if not p.exists():
        return {}
    d = json.loads(p.read_text(encoding="utf-8"))
    return {cid: {**e, "source": d["source"], "note": d["note"]} for cid, e in d["champions"].items()}


@app.post("/api/evaluate")
def evaluate(req: EvaluateRequest) -> dict[str, object]:
    """Build calculator (D-030): score the given builds against your fight; suggest a swap for each item."""
    f = _Fight(req)
    db, _ = _data()
    bad = sorted({i for b in req.builds for i in b.items if i not in db.items})
    if bad:
        raise HTTPException(422, f"Unknown item(s): {', '.join(bad)}")
    recs = [f.evaluate([b.items])[0] for b in req.builds]
    best = max(recs, key=lambda r: r.score)
    out = {**f.header(), "builds": [_build_out(r, best, f.goal, b.label) for r, b in zip(recs, req.builds, strict=True)]}
    if req.suggest_swaps:
        out["swaps"] = _swaps(f, recs[0])
    return out


def _swaps(f: _Fight, rec) -> list[dict[str, object]]:  # type: ignore[no-untyped-def]
    """For each item of the build: the best replacement and what it changes (one swap at a time)."""
    db, _ = _data()
    ids = list(rec.item_ids)
    pool = [i for i in db.items.values() if i.tier == 3 and not i.is_enchantment and i.id not in ids]
    rows = []
    for x in ids:
        old = db.items[x]
        if old.is_enchantment:
            continue
        others = {db.items[i].exclusive_group for i in ids if i != x and db.items[i].exclusive_group}
        cands = [c for c in pool if c.is_boots == old.is_boots and (not c.exclusive_group or c.exclusive_group not in others)
                 and (old.is_boots or c.category in {db.items[i].category for i in ids} | {"defense"})]
        if not cands:
            continue
        trial = f.evaluate([[c.id if i == x else i for i in ids] for c in cands])
        top = trial[0]
        new = next(i for i in top.item_ids if i not in ids)
        rows.append({"replace": {"id": x, "name": old.name}, "with": {"id": new, "name": db.items[new].name},
                     "score_change_pct": round(100.0 * (top.score - rec.score) / abs(rec.score), 1) if rec.score else 0.0,
                     "vs_current": _vs_best(top, rec, f.goal)})
    return sorted(rows, key=lambda r: -float(r["score_change_pct"]))


def _boot_options(req: FightRequest, best, cfg: OptimizerConfig, steps, target, excluded: list[str],  # type: ignore[no-untyped-def]
                  include_boots: bool = True) -> list[dict[str, object]]:
    """Every boot on the best build's other items, best first, with real differences (D-027)."""
    db, kits = _data()
    if best is None or not include_boots or not any(db.items[i].is_boots for i in best.item_ids):
        return []
    core = [i for i in best.item_ids if not db.items[i].is_boots]  # keeps the enchantment
    boots = [i.id for i in db.items.values() if i.is_boots and i.id not in excluded]
    recs = evaluate_builds(db.get_champion(req.champion_id), kits[req.champion_id], list(db.items.values()), steps,
                           [[b, *core] for b in boots], level=req.level, target=target, config=cfg)
    boot_of = lambda r: next(i for i in r.item_ids if db.items[i].is_boots)  # noqa: E731
    return [{"id": boot_of(r), "name": db.items[boot_of(r)].name, "cost": db.items[boot_of(r)].cost,
             "vs_best": _vs_best(r, recs[0], cfg.objective)} for r in recs]


def _why(req: FightRequest, best, cfg: OptimizerConfig, steps, target) -> list[dict[str, object]]:  # type: ignore[no-untyped-def]
    """What the best build loses without each item (leave-one-out on the same fixed reference)."""
    db, kits = _data()
    if best is None or len(best.item_ids) < 2:
        return []
    ids = list(best.item_ids)

    def drop(x: str) -> list[str]:  # an enchantment needs boots, so removing the boots removes it too
        return [i for i in ids if i != x and not (db.items[x].is_boots and db.items[i].is_enchantment)]

    without = evaluate_builds(db.get_champion(req.champion_id), kits[req.champion_id], list(db.items.values()), steps,
                              [drop(x) for x in ids], level=req.level, target=target, config=cfg)
    by_items = {tuple(sorted(r.item_ids)): r for r in without}
    rows = []
    for x in ids:
        r = by_items[tuple(sorted(drop(x)))]
        rows.append({
            "item_id": x, "item_name": db.items[x].name,
            "score_pct": round(100.0 * (best.score - r.score) / abs(best.score), 1) if best.score else 0.0,
            "damage_pct": round(-_pct(r.simulation.totals.total, best.simulation.totals.total), 1),
            "ehp": round(best.average_ehp - r.average_ehp),
            "heal_shield": round(best.support_utility_score - r.support_utility_score),
        })
    return sorted(rows, key=lambda w: -float(w["score_pct"]))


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
