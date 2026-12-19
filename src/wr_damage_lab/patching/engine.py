"""Apply versioned patch overlays to baseline game-data records.

Records are plain JSON dicts (as stored in ``data/``); the engine never touches files. For an
entity whose baseline is at patch B and a target patch T:

* T > B: overlays B+1 .. T are applied in ``patch_sequence`` order. Each ``set`` entry first
  checks that the field still holds the entry's ``previous`` value. A later correction can
  therefore never be overwritten by an earlier patch: replaying out of order, or an entry whose
  ``previous`` no longer matches, raises ``PatchConflictError``.
* T < B: overlays T+1 .. B are reverted newest first (value -> previous), reconstructing the
  historical record from a later baseline.
* T == B: nothing changes.

If an overlay in the range is missing, the walk stops and the record's effective patch is the
last patch reached, so a gap is visible instead of silently labelled as the target.
"""

from __future__ import annotations

import copy
from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Any

from wr_damage_lab.patching.models import (
    EntityProvenance,
    FieldChange,
    OverlayAction,
    OverlayEntry,
    PatchManifest,
    PatchOverlay,
)

_SEGMENT = re.compile(r"^(?P<key>[A-Za-z0-9_]+)(?:\[(?P<sel_key>[A-Za-z0-9_]+)=(?P<sel_val>[^\]]+)\])?$")


class PatchConflictError(ValueError):
    """An overlay entry does not match the record it is applied to."""


class PatchPathError(KeyError):
    """An overlay field path does not resolve in the record."""


def _walk(record: Any, path: str) -> tuple[Any, str]:
    """Return (container, last key) for a dotted path; list items are selected by label."""
    parts = path.split(".")
    node = record
    for i, part in enumerate(parts):
        m = _SEGMENT.match(part)
        if not m:
            raise PatchPathError(f"bad path segment {part!r} in {path!r}")
        key = m.group("key")
        last = i == len(parts) - 1
        if m.group("sel_key"):
            seq = node.get(key) if isinstance(node, dict) else None
            if not isinstance(seq, list):
                raise PatchPathError(f"{path!r}: {key!r} is not a list")
            matches = [x for x in seq if isinstance(x, dict) and str(x.get(m.group("sel_key"))) == m.group("sel_val")]
            if len(matches) != 1:
                raise PatchPathError(f"{path!r}: selector {part!r} matched {len(matches)} items")
            if last:
                raise PatchPathError(f"{path!r}: a path cannot end on a list item")
            node = matches[0]
            continue
        if not isinstance(node, dict) or key not in node:
            raise PatchPathError(f"{path!r}: {key!r} not found")
        if last:
            return node, key
        node = node[key]
    raise PatchPathError(path)  # pragma: no cover - empty path


def get_path(record: Any, path: str) -> Any:
    container, key = _walk(record, path)
    return container[key]


def set_path(record: Any, path: str, value: Any) -> None:
    container, key = _walk(record, path)
    container[key] = copy.deepcopy(value)


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(float(a) - float(b)) < 1e-9
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return bool(a == b)


class PatchSet:
    """A validated manifest plus its overlays; applies them to records."""

    def __init__(self, manifest: PatchManifest | None, overlays: dict[str, PatchOverlay]) -> None:
        self.manifest = manifest
        self.overlays = overlays
        if manifest is not None:
            self._validate()

    # ---- construction -------------------------------------------------------------------
    @classmethod
    def load(cls, data_dir: Path) -> PatchSet:
        """Load ``<data_dir>/patches``; an absent manifest gives an identity PatchSet."""
        root = data_dir / "patches"
        mpath = root / "manifest.json"
        if not mpath.exists():
            return cls(None, {})
        manifest = PatchManifest.model_validate(json.loads(mpath.read_text(encoding="utf-8")))
        overlays: dict[str, PatchOverlay] = {}
        for name in manifest.overlays:
            ov = PatchOverlay.model_validate(json.loads((root / name).read_text(encoding="utf-8")))
            if ov.patch in overlays:
                raise ValueError(f"two overlay files for patch {ov.patch}")
            overlays[ov.patch] = ov
        return cls(manifest, overlays)

    def _validate(self) -> None:
        m = self.manifest
        assert m is not None
        listed = [ov.patch for ov in self.overlays.values()]
        if [m.order(p) for p in listed] != sorted(m.order(p) for p in listed):
            raise ValueError(f"overlays must be listed in patch order, got {listed}")
        for ov in self.overlays.values():
            idx = m.order(ov.patch)
            if idx == 0 or m.patch_sequence[idx - 1] != ov.previous_patch:
                raise ValueError(f"overlay {ov.patch}: previous_patch {ov.previous_patch} does not precede it")
            for e in ov.entries:
                url = e.source_url or ov.source_url
                if not any(url.startswith(p) for p in m.trusted_source_prefixes):
                    raise ValueError(f"overlay {ov.patch}: untrusted source {url}")

    @property
    def target_patch(self) -> str | None:
        return self.manifest.target_patch if self.manifest else None

    def entries_for(self, patch: str, entity_type: str, entity_id: str) -> list[OverlayEntry]:
        ov = self.overlays.get(patch)
        if ov is None:
            return []
        return [e for e in ov.entries if e.entity_type == entity_type and e.entity_id == entity_id]

    # ---- application --------------------------------------------------------------------
    def apply(
        self,
        entity_type: str,
        entity_id: str,
        record: dict[str, Any],
        *,
        target: str | None = None,
    ) -> tuple[dict[str, Any], EntityProvenance | None]:
        """Return (effective copy of record, provenance). The input record is not modified."""
        rec = copy.deepcopy(record)
        m = self.manifest
        if m is None:
            return rec, None
        target = target or m.target_patch
        base = m.baseline_for(entity_type, entity_id)
        b, t = m.order(base.effective_patch), m.order(target)
        prov = EntityProvenance(
            entity_type=entity_type, entity_id=entity_id, baseline=base.id, baseline_patch=base.effective_patch,
            effective_patch=base.effective_patch, target_patch=target,
        )
        if t > b:
            for patch in m.patch_sequence[b + 1 : t + 1]:
                ov = self.overlays.get(patch)
                if ov is None:
                    break
                for e in self.entries_for(patch, entity_type, entity_id):
                    self._apply_entry(rec, e, ov, prov, forward=True)
                prov.applied_overlays.append(patch)
                prov.effective_patch = patch
        elif t < b:
            for patch in reversed(m.patch_sequence[t + 1 : b + 1]):
                ov = self.overlays.get(patch)
                if ov is None:
                    break
                for e in reversed(self.entries_for(patch, entity_type, entity_id)):
                    self._apply_entry(rec, e, ov, prov, forward=False)
                prov.applied_overlays.append(patch)
                prov.effective_patch = ov.previous_patch
        if "patch_version" in rec:
            rec["patch_version"] = prov.effective_patch
        return rec, prov

    @staticmethod
    def _apply_entry(rec: dict[str, Any], e: OverlayEntry, ov: PatchOverlay, prov: EntityProvenance, *, forward: bool) -> None:
        if e.action != OverlayAction.SET:
            prov.unapplied.append(e)
            return
        assert e.field is not None
        expected, new = (e.previous, e.value) if forward else (e.value, e.previous)
        try:
            current = get_path(rec, e.field)
        except PatchPathError as exc:
            raise PatchConflictError(f"{ov.patch} {e.entity_type}:{e.entity_id}: {exc}") from exc
        if not _same(current, expected):
            raise PatchConflictError(
                f"{ov.patch} {e.entity_type}:{e.entity_id}.{e.field}: expected {expected!r}, found {current!r} "
                f"({'forward' if forward else 'reverse'}); overlays applied out of order or the baseline changed"
            )
        set_path(rec, e.field, new)
        prov.changes.append(FieldChange(
            field=e.field, patch=ov.patch, direction="forward" if forward else "reverse", before=current, after=new,
            status=e.status, source_url=e.source_url or ov.source_url, notes_text=e.notes_text,
        ))

    def baseline_conflicts(self, entity_type: str, entity_id: str, record: dict[str, Any]) -> list[str]:
        """For a baseline at or after an overlay's patch: does it hold the post-patch values?

        A hand-entered 7.3h record must already contain every 7.3g/7.3h value. Returns one
        message per field whose stored value disagrees with the latest listed value.
        """
        m = self.manifest
        if m is None:
            return []
        b = m.order(m.baseline_for(entity_type, entity_id).effective_patch)
        expected: dict[str, tuple[str, Any]] = {}
        for patch in m.patch_sequence[: b + 1]:
            for e in self.entries_for(patch, entity_type, entity_id):
                if e.action == OverlayAction.SET and e.field:
                    expected[e.field] = (patch, e.value)
        out = []
        for field, (patch, value) in expected.items():
            try:
                current = get_path(record, field)
            except PatchPathError as exc:
                out.append(f"{entity_type}:{entity_id}.{field}: {exc}")
                continue
            if not _same(current, value):
                out.append(f"{entity_type}:{entity_id}.{field}: baseline holds {current!r}, {patch} value is {value!r}")
        return out


@lru_cache(maxsize=8)
def _cached(data_dir: str) -> PatchSet:
    return PatchSet.load(Path(data_dir))


def patch_set_for(data_dir: Path) -> PatchSet:
    """Cached PatchSet for a data directory (identity if it has no ``patches/manifest.json``)."""
    return _cached(str(Path(data_dir).resolve()))
