"""Champion profiles: classification data (``profiles.data``) and the shared profile service.

``profiles.data`` has no dependency on ``wr_damage_lab.champions`` (the champion classifiers
import it). The service does depend on ``champions``, so it is exported lazily to avoid an
import cycle.
"""

from __future__ import annotations

from typing import Any

from wr_damage_lab.profiles.data import (
    ChampionClassificationData,
    ClassificationAssignment,
    ClassificationKind,
    ClassificationSpec,
    ClassificationStatus,
    default_classification_data,
    default_profile_data_path,
    load_classification_data,
)

_SERVICE_EXPORTS = {
    "ChampionProfile",
    "ChampionProfileService",
    "ProfileValue",
    "default_profile_service",
    "kit_damage_split",
    "profiles_for",
}


def __getattr__(name: str) -> Any:
    if name in _SERVICE_EXPORTS:
        from wr_damage_lab.profiles import service

        return getattr(service, name)
    raise AttributeError(name)


__all__ = [
    "ChampionClassificationData",
    "ClassificationAssignment",
    "ClassificationKind",
    "ClassificationSpec",
    "ClassificationStatus",
    "default_classification_data",
    "default_profile_data_path",
    "load_classification_data",
    *sorted(_SERVICE_EXPORTS),
]
