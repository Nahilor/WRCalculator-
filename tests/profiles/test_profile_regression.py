"""M3 regression: moving champion classifications into data + the profile service must not
change any profile, enemy analysis or optimizer result.

The fixture was generated *before* the migration (commit fc593d5) by
``scripts/snapshot_profile_baseline.py``. Regenerate it only for a deliberate, documented
behaviour change (docs/DECISIONS.md).
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "profile_baseline.json"


def _snapshot_module():
    spec = importlib.util.spec_from_file_location("snapshot_profile_baseline", ROOT / "scripts" / "snapshot_profile_baseline.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


@pytest.fixture(scope="module")
def current() -> dict[str, object]:
    return _snapshot_module().collect()


@pytest.fixture(scope="module")
def baseline() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _normalise(obj: object) -> object:
    return json.loads(json.dumps(obj, sort_keys=True, ensure_ascii=False))


def test_every_champion_profile_and_enemy_analysis_is_unchanged(current, baseline) -> None:
    cur, base = _normalise(current["champions"]), baseline["champions"]
    assert set(cur) == set(base)
    changed = sorted(cid for cid in base if cur[cid] != base[cid])
    assert changed == [], f"profiles changed for: {changed}"


def test_enemy_team_analyses_are_unchanged(current, baseline) -> None:
    assert _normalise(current["teams"]) == baseline["teams"]


def test_optimizer_recommendations_are_unchanged(current, baseline) -> None:
    assert _normalise(current["optimizer"]) == baseline["optimizer"]
