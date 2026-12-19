"""Parsers that turn official Wild Rift API data into kit data (pure functions, no network)."""

from wr_damage_lab.importers.wr_tooltip import (
    Clause,
    extract_damage_components,
    find_damage_clauses,
    parse_mana_costs,
    parse_slash_numbers,
)

__all__ = [
    "Clause",
    "extract_damage_components",
    "find_damage_clauses",
    "parse_mana_costs",
    "parse_slash_numbers",
]
