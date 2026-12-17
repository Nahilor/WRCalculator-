"""Unit tests for the JSON game database loader and patch validation."""

import json
from pathlib import Path

import pytest

from wr_damage_lab.data_loader import load_game_database


def test_load_default_game_database() -> None:
    db = load_game_database()
    assert db.metadata.patch_version == "7.3h"
    assert db.metadata.system_constants.base_crit_multiplier == pytest.approx(2.0)
    assert db.metadata.system_constants.attack_speed_cap == pytest.approx(3.0)
    assert "yone" in db.champions
    assert "infinity_edge" in db.items
    assert "lethal_tempo" in db.runes
    # Full catalog coverage checks across boots, physical, magical, defense, support & all rune trees
    categories = {item.category for item in db.items.values()}
    assert {"boots", "physical", "magical", "defense", "support"}.issubset(categories)
    assert len(db.items) >= 60
    rune_slots = {rune.slot.value for rune in db.runes.values()}
    assert rune_slots == {"keystone", "domination", "precision", "resolve", "sorcery", "inspiration"}
    assert len(db.runes) >= 50


def test_unknown_ids_raise_key_error() -> None:
    db = load_game_database()
    with pytest.raises(KeyError, match="Unknown champion"):
        db.get_champion("nonexistent")
    with pytest.raises(KeyError, match="Unknown item"):
        db.get_item("nonexistent")
    with pytest.raises(KeyError, match="Unknown rune"):
        db.get_rune("nonexistent")


def test_strict_patch_mismatch_raises(tmp_path: Path) -> None:
    (tmp_path / "champions").mkdir()
    (tmp_path / "items").mkdir()
    (tmp_path / "runes").mkdir()

    (tmp_path / "metadata.json").write_text(
        json.dumps(
            {
                "game": "League of Legends: Wild Rift",
                "patch_version": "7.3h",
                "verified_date": "2026-12-17",
                "system_constants": {},
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "items" / "items.json").write_text(
        json.dumps({"patch_version": "7.2", "items": []}),
        encoding="utf-8",
    )
    (tmp_path / "runes" / "runes.json").write_text(
        json.dumps({"patch_version": "7.3h", "runes": []}),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Items catalog patch 7.2 != metadata 7.3h"):
        load_game_database(tmp_path, strict_patch_match=True)
