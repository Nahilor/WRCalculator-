"""SQLite repository for saved builds, recent champions, and optimization history."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
import json
from pathlib import Path

from pydantic import BaseModel, Field

from wr_damage_lab.database.connection import get_connection


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class SavedBuildRecord(BaseModel):
    """Persistent user-saved Wild Rift build snapshot."""

    id: int | None = None
    name: str
    champion_id: str
    patch_version: str = "7.3h"
    level: int = Field(default=15, ge=1, le=15)
    boots_id: str | None = None
    enchantment_id: str | None = None
    core_item_ids: list[str] = Field(default_factory=list)
    keystone_id: str | None = None
    minor_rune_ids: list[str] = Field(default_factory=list)
    combo_tokens: list[str] = Field(default_factory=list)
    total_damage: float = 0.0
    dps: float = 0.0
    average_ehp: float = 0.0
    total_gold_cost: int = 0
    notes: str = ""
    created_at: str = ""


class AnalysisHistoryEntry(BaseModel):
    """Persistent log entry for recently analyzed champions or optimization runs."""

    id: int | None = None
    entry_type: str
    champion_id: str
    objective: str = ""
    summary: str
    best_score: float = 0.0
    best_dps: float = 0.0
    payload: dict[str, object] = Field(default_factory=dict)
    created_at: str = ""


class BuildLabRepository:
    """High-level repository wrapping SQLite persistence for Wild Rift Build Lab."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = db_path

    def save_build(self, build: SavedBuildRecord) -> SavedBuildRecord:
        """Persist a build record and return the stored record with assigned ID."""
        created = build.created_at or _utc_now_iso()
        with get_connection(self.db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO saved_builds (
                    name, champion_id, patch_version, level, boots_id, enchantment_id,
                    core_item_ids_json, keystone_id, minor_rune_ids_json, combo_tokens_json,
                    total_damage, dps, average_ehp, total_gold_cost, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    build.name,
                    build.champion_id,
                    build.patch_version,
                    int(build.level),
                    build.boots_id,
                    build.enchantment_id,
                    json.dumps(list(build.core_item_ids)),
                    build.keystone_id,
                    json.dumps(list(build.minor_rune_ids)),
                    json.dumps(list(build.combo_tokens)),
                    float(build.total_damage),
                    float(build.dps),
                    float(build.average_ehp),
                    int(build.total_gold_cost),
                    build.notes,
                    created,
                ),
            )
            conn.commit()
            row_id = int(cur.lastrowid or 0)
        return build.model_copy(update={"id": row_id, "created_at": created})

    def list_saved_builds(
        self,
        *,
        champion_id: str | None = None,
        limit: int = 50,
    ) -> list[SavedBuildRecord]:
        """List saved builds newest-first, optionally filtered by champion ID."""
        query = "SELECT * FROM saved_builds"
        params: list[object] = []
        if champion_id:
            query += " WHERE champion_id = ?"
            params.append(champion_id)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(max(1, int(limit)))

        with get_connection(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            SavedBuildRecord(
                id=int(r["id"]),
                name=str(r["name"]),
                champion_id=str(r["champion_id"]),
                patch_version=str(r["patch_version"]),
                level=int(r["level"]),
                boots_id=r["boots_id"],
                enchantment_id=r["enchantment_id"],
                core_item_ids=list(json.loads(r["core_item_ids_json"])),
                keystone_id=r["keystone_id"],
                minor_rune_ids=list(json.loads(r["minor_rune_ids_json"])),
                combo_tokens=list(json.loads(r["combo_tokens_json"])),
                total_damage=float(r["total_damage"]),
                dps=float(r["dps"]),
                average_ehp=float(r["average_ehp"]),
                total_gold_cost=int(r["total_gold_cost"]),
                notes=str(r["notes"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]

    def delete_build(self, build_id: int) -> bool:
        """Delete a saved build by ID; return True if a row was removed."""
        with get_connection(self.db_path) as conn:
            cur = conn.execute("DELETE FROM saved_builds WHERE id = ?", (int(build_id),))
            conn.commit()
            return cur.rowcount > 0

    def record_analysis(
        self,
        *,
        entry_type: str,
        champion_id: str,
        summary: str,
        objective: str = "",
        best_score: float = 0.0,
        best_dps: float = 0.0,
        payload: dict[str, object] | None = None,
    ) -> AnalysisHistoryEntry:
        """Insert a history event (e.g. champion view or optimization run)."""
        created = _utc_now_iso()
        payload_dict = payload or {}
        with get_connection(self.db_path) as conn:
            if entry_type == "champion_view":
                conn.execute(
                    "DELETE FROM analysis_history WHERE entry_type = 'champion_view' AND champion_id = ?",
                    (champion_id,),
                )
            cur = conn.execute(
                """
                INSERT INTO analysis_history (
                    entry_type, champion_id, objective, summary, best_score, best_dps, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry_type,
                    champion_id,
                    objective,
                    summary,
                    float(best_score),
                    float(best_dps),
                    json.dumps(payload_dict),
                    created,
                ),
            )
            conn.commit()
            row_id = int(cur.lastrowid or 0)
        return AnalysisHistoryEntry(
            id=row_id,
            entry_type=entry_type,
            champion_id=champion_id,
            objective=objective,
            summary=summary,
            best_score=best_score,
            best_dps=best_dps,
            payload=payload_dict,
            created_at=created,
        )

    def list_history(
        self,
        *,
        entry_type: str | None = None,
        limit: int = 20,
    ) -> list[AnalysisHistoryEntry]:
        """List recent analysis history entries newest-first."""
        query = "SELECT * FROM analysis_history"
        params: list[object] = []
        if entry_type:
            query += " WHERE entry_type = ?"
            params.append(entry_type)
        query += " ORDER BY id DESC LIMIT ?"
        params.append(max(1, int(limit)))
        with get_connection(self.db_path) as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            AnalysisHistoryEntry(
                id=int(r["id"]),
                entry_type=str(r["entry_type"]),
                champion_id=str(r["champion_id"]),
                objective=str(r["objective"]),
                summary=str(r["summary"]),
                best_score=float(r["best_score"]),
                best_dps=float(r["best_dps"]),
                payload=dict(json.loads(r["payload_json"])),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]

    def list_recent_champions(self, *, limit: int = 8) -> Sequence[AnalysisHistoryEntry]:
        """Return deduplicated recently inspected champions."""
        return self.list_history(entry_type="champion_view", limit=limit)

    def list_recent_optimizations(self, *, limit: int = 10) -> Sequence[AnalysisHistoryEntry]:
        """Return recent optimization runs."""
        return self.list_history(entry_type="optimization", limit=limit)
