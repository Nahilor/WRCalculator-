"""Versioned patch overlays: baseline game data + official per-patch changes = effective data.

See ``data/patches/manifest.json`` (baselines, patch order, overlay files) and
``docs/DATA_SOURCES.md`` ("Patch overlays"). This package imports no game-mechanics package.
"""

from wr_damage_lab.patching.engine import (
    PatchConflictError,
    PatchPathError,
    PatchSet,
    get_path,
    patch_set_for,
    set_path,
)
from wr_damage_lab.patching.models import (
    BaselineSpec,
    EntityProvenance,
    EntryStatus,
    FieldChange,
    OverlayAction,
    OverlayEntry,
    PatchManifest,
    PatchOverlay,
)
from wr_damage_lab.patching.parameters import effective_mechanic_parameters, mechanic_param

__all__ = [
    "BaselineSpec",
    "EntityProvenance",
    "EntryStatus",
    "FieldChange",
    "OverlayAction",
    "OverlayEntry",
    "PatchConflictError",
    "PatchManifest",
    "PatchOverlay",
    "PatchPathError",
    "PatchSet",
    "effective_mechanic_parameters",
    "get_path",
    "mechanic_param",
    "patch_set_for",
    "set_path",
]
