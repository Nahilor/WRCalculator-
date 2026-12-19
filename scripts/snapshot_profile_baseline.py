"""Snapshot champion-profile outputs and optimizer results for the M3 regression test.

Run from the repo root:  uv run python scripts/snapshot_profile_baseline.py

The committed fixture (tests/fixtures/profile_baseline.json) was generated *before* the M3
profile-service migration, so the regression test proves the migration preserved behaviour.
Regenerate only for a deliberate, documented change (record it in docs/DECISIONS.md).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from wr_damage_lab.champions import classify_combat_style, classify_kit_damage_profile, kit_prefers_ap
from wr_damage_lab.data_loader import load_all_kits, load_game_database
from wr_damage_lab.optimizer import (
    OptimizationObjective,
    OptimizerConfig,
    analyze_enemy_champion,
    analyze_enemy_team,
    optimize_champion_build,
)
from wr_damage_lab.optimizer.team_comp import PRESET_ENEMY_COMPS
from wr_damage_lab.simulator import parse_combo_string

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "profile_baseline.json"

# (champion, combo) pairs covering AD carry, AP mage, fighter, tank and a dedicated kit.
OPTIMIZER_CASES: tuple[tuple[str, str], ...] = (
    ("jinx", "AA, Q, AA, W, AA, AA, R"),
    ("ahri", "E, Q, W, R, Q, AA"),
    ("darius", "E, AA, W, Q, AA, R"),
    ("leona", "E, Q, AA, W, R, AA"),
    ("yone", "E, AA, Q, AA, W, R, AA, E2"),
)
OPTIMIZER_ENEMY_TEAM = ("aatrox", "soraka", "lulu", "orianna", "jinx")


def _round(obj: object) -> object:
    if isinstance(obj, float):
        return round(obj, 6)
    if isinstance(obj, dict):
        return {k: _round(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_round(v) for v in obj]
    return obj


def collect() -> dict[str, object]:
    db = load_game_database()
    kits = load_all_kits(expected_patch=db.metadata.patch_version)
    champions: dict[str, object] = {}
    for cid in sorted(kits):
        if cid not in db.champions:
            continue
        kit = kits[cid]
        champ = db.get_champion(cid)
        champions[cid] = {
            "combat_style": classify_combat_style(kit).value,
            "damage_profile": classify_kit_damage_profile(kit).model_dump(),
            "prefers_ap": kit_prefers_ap(kit),
            "enemy_l15": analyze_enemy_champion(champ, kit, enemy_level=15).model_dump(mode="json"),
            "enemy_l9": analyze_enemy_champion(champ, kit, enemy_level=9).model_dump(mode="json"),
        }
    comps = {name: list(ids) for name, ids in PRESET_ENEMY_COMPS.items()}
    comps["mixed_sample"] = list(OPTIMIZER_ENEMY_TEAM)
    teams = {
        name: analyze_enemy_team(ids, db.champions, kits, enemy_level=15).model_dump(mode="json")
        for name, ids in comps.items()
    }

    team = analyze_enemy_team(OPTIMIZER_ENEMY_TEAM, db.champions, kits, enemy_level=15)
    optimizer: dict[str, object] = {}
    for cid, combo in OPTIMIZER_CASES:
        cfg = OptimizerConfig(
            objective=OptimizationObjective.TOTAL_DAMAGE,
            top_k=3,
            beam_width=6,
            enemy_heal_threat_count=len(team.healing_threats),
            enemy_shield_threat_count=len(team.shield_threats),
            enemy_damage_phys_share=team.physical_threat_share,
        )
        res = optimize_champion_build(
            db.get_champion(cid),
            kits[cid],
            list(db.items.values()),
            parse_combo_string(combo),
            config=cfg,
            rune_catalog=list(db.runes.values()),
        )
        optimizer[cid] = {
            "combo": combo,
            "recommended_enchant_id": res.recommended_enchant_id,
            "recommendations": [
                {"item_ids": r.item_ids, "keystone_id": r.keystone_id, "score": r.score} for r in res.recommendations
            ],
        }
    return _round({"champions": champions, "teams": teams, "optimizer": optimizer})  # type: ignore[return-value]


if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else FIXTURE
    out.write_text(json.dumps(collect(), indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {out}")
