"""SQLite database connection and schema initialization for Wild Rift Build Lab."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS saved_builds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    champion_id TEXT NOT NULL,
    patch_version TEXT NOT NULL,
    level INTEGER NOT NULL,
    boots_id TEXT,
    enchantment_id TEXT,
    core_item_ids_json TEXT NOT NULL,
    keystone_id TEXT,
    minor_rune_ids_json TEXT NOT NULL,
    combo_tokens_json TEXT NOT NULL,
    total_damage REAL NOT NULL DEFAULT 0.0,
    dps REAL NOT NULL DEFAULT 0.0,
    average_ehp REAL NOT NULL DEFAULT 0.0,
    total_gold_cost INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_saved_builds_champ
    ON saved_builds (champion_id, created_at DESC);

CREATE TABLE IF NOT EXISTS analysis_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_type TEXT NOT NULL,
    champion_id TEXT NOT NULL,
    objective TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL,
    best_score REAL NOT NULL DEFAULT 0.0,
    best_dps REAL NOT NULL DEFAULT 0.0,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_analysis_history_type
    ON analysis_history (entry_type, created_at DESC);
"""


def default_db_path() -> Path:
    """Resolve the default local SQLite database path under ``data/build_lab.db``."""
    env_override = os.environ.get("WR_BUILD_LAB_DB", "").strip()
    if env_override:
        return Path(env_override)
    return Path(__file__).resolve().parents[3] / "data" / "build_lab.db"


def ensure_schema(conn: sqlite3.Connection) -> None:
    """Create Build Lab SQLite tables and indexes if missing."""
    conn.executescript(SCHEMA_SQL)
    conn.commit()


@contextmanager
def get_connection(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Open a row-factory-enabled SQLite connection with schema guaranteed."""
    target = Path(db_path) if db_path is not None else default_db_path()
    if str(target) != ":memory:":
        target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        ensure_schema(conn)
        yield conn
    finally:
        conn.close()
