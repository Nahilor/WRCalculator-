"""Effective mechanic constants (``data/mechanics/parameters.json`` + patch overlays).

Mechanic code (champion plugins, item/rune effects) reads patch-sensitive numbers through
``mechanic_param`` instead of hard-coding them, so a patch overlay can change them with
provenance like any other game data.
"""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Any

from wr_damage_lab.patching.engine import patch_set_for


def default_data_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "data"


@lru_cache(maxsize=4)
def effective_mechanic_parameters(data_dir: str | None = None, target: str | None = None) -> dict[str, dict[str, Any]]:
    """{entity id: {parameter: value}} at the target patch (default: the manifest's target)."""
    root = Path(data_dir) if data_dir else default_data_dir()
    raw = json.loads((root / "mechanics" / "parameters.json").read_text(encoding="utf-8"))
    ps = patch_set_for(root)
    out: dict[str, dict[str, Any]] = {}
    for eid, rec in raw.items():
        if not isinstance(rec, dict) or "values" not in rec:
            continue
        eff, _ = ps.apply("mechanic", eid, rec, target=target)
        out[eid] = eff["values"]
    return out


def mechanic_param(entity_id: str, name: str) -> Any:
    """Effective value of one mechanic constant; KeyError if it is not defined."""
    return effective_mechanic_parameters()[entity_id][name]
