"""M4 draft engine v0: transparent heuristic composition analysis and draft search.

Outputs a **heuristic composition score (0-100)**: a weighted set of documented rules over
official ratings/positions, keyword-derived ability control and assumed classifications. It is
never a win probability. See docs/DECISIONS.md D-017 and data/draft/heuristics.json.
"""

from wr_damage_lab.draft.composition import (
    CompositionAnalysis,
    DimensionScore,
    HeuristicScore,
    analyze,
    load_heuristics,
    score_composition,
)
from wr_damage_lab.draft.search import (
    DraftOption,
    DraftRequest,
    DraftResult,
    beam_search,
    benchmark,
    exhaustive_search,
    generate_candidates,
)
from wr_damage_lab.draft.traits import (
    POSITIONS,
    ChampionDraftTraits,
    DraftDataProvenance,
    Evidence,
    draft_data_provenance,
    load_draft_traits,
)

__all__ = [
    "POSITIONS",
    "ChampionDraftTraits",
    "DraftDataProvenance",
    "CompositionAnalysis",
    "DimensionScore",
    "DraftOption",
    "DraftRequest",
    "DraftResult",
    "Evidence",
    "HeuristicScore",
    "analyze",
    "beam_search",
    "benchmark",
    "draft_data_provenance",
    "exhaustive_search",
    "generate_candidates",
    "load_draft_traits",
    "load_heuristics",
    "score_composition",
]
