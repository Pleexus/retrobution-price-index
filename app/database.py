"""SQLite persistence layer: local inventory cache and sync bookkeeping."""
from __future__ import annotations

import logging
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional

from app import config

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id            TEXT PRIMARY KEY,
    category      TEXT NOT NULL,
    section       TEXT,
    name          TEXT NOT NULL,
    name_norm     TEXT NOT NULL,
    level         INTEGER,
    rarity        TEXT,
    price_raw     TEXT,
    price_value   REAL,
    trend         TEXT,
    demand        TEXT,
    source_label  TEXT,
    source_value  TEXT,
    source_sheet  TEXT,
    source_cell   TEXT,
    raw_json      TEXT NOT NULL,
    image         BLOB,
    content_hash  TEXT NOT NULL,
    favorite      INTEGER NOT NULL DEFAULT 0,
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_items_category ON items(category);
CREATE INDEX IF NOT EXISTS idx_items_name     ON items(name_norm);

CREATE TABLE IF NOT EXISTS sync_meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS wiki_info (
    item_id   TEXT PRIMARY KEY,
    wiki_json TEXT NOT NULL
);
"""

_ITEM_COLUMNS = (
    "id, category, section, name, name_norm, level, rarity, price_raw, "
    "price_value, trend, demand, source_label, source_value, source_sheet, "
    "source_cell, raw_json, image, content_hash, favorite, first_seen, last_seen"
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


class InventoryDatabase:
    """Thin, well-encapsulated wrapper around the inventory SQLite DB."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path or config.DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    # -- infrastructure -----------------------------------------------------
    def _init_schema(self) -> None:
        try:
            with self._conn:
                self._conn.executescript(_SCHEMA)
        except sqlite3.Error:
            log.exception("Failed to initialize database schema")
            raise

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self._conn
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise

    def close(self) -> None:
        try:
            self._conn.close()
        except sqlite3.Error:
            log.exception("Error closing database")

    # -- reads ---------------------------------------------------------------
    def get_all_items(self) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            f"SELECT {_ITEM_COLUMNS} FROM items"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_item(self, item_id: str) -> Optional[Dict[str, Any]]:
        row = self._conn.execute(
            f"SELECT {_ITEM_COLUMNS} FROM items WHERE id = ?", (item_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_meta(self, key: str) -> Optional[str]:
        row = self._conn.execute(
            "SELECT value FROM sync_meta WHERE key = ?", (key,)
        ).fetchone()
        return row["value"] if row else None

    def set_meta(self, key: str, value: str) -> None:
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO sync_meta(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def item_count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM items").fetchone()[0]

    # -- writes ---------------------------------------------------------------
    def set_favorite(self, item_id: str, favorite: bool) -> None:
        with self.transaction() as conn:
            conn.execute(
                "UPDATE items SET favorite = ? WHERE id = ?",
                (1 if favorite else 0, item_id),
            )

    # -- wiki enrichment ------------------------------------------------------
    def set_wiki(self, item_id: str, wiki_json: str) -> None:
        with self.transaction() as conn:
            conn.execute(
                "INSERT INTO wiki_info(item_id, wiki_json) VALUES(?, ?) "
                "ON CONFLICT(item_id) DO UPDATE SET wiki_json = excluded.wiki_json",
                (item_id, wiki_json),
            )

    def get_wiki(self, item_id: str) -> Optional[Dict[str, Any]]:
        import json

        row = self._conn.execute(
            "SELECT wiki_json FROM wiki_info WHERE item_id = ?", (item_id,)
        ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row["wiki_json"])
        except json.JSONDecodeError:
            return None

    def clear_wiki_missing(self, known_ids: set) -> int:
        """Drop wiki rows whose item no longer exists. Returns removed count."""
        with self.transaction() as conn:
            rows = conn.execute("SELECT item_id FROM wiki_info").fetchall()
            stale = [r["item_id"] for r in rows if r["item_id"] not in known_ids]
            for item_id in stale:
                conn.execute("DELETE FROM wiki_info WHERE item_id = ?", (item_id,))
        return len(stale)

    def sync_items(self, items: Iterable[Dict[str, Any]]) -> Dict[str, int]:
        """Upsert the full item set, returning {added, updated, removed}.

        Favorites of already-known items are preserved. Items missing from
        the new payload are removed.
        """
        import json

        from app.data_processor import normalize_name

        now = _utc_now()
        existing = {
            row["id"]: dict(row)
            for row in self._conn.execute(
                "SELECT id, content_hash, favorite FROM items"
            ).fetchall()
        }

        added = updated = removed = 0
        new_ids = set()

        with self.transaction() as conn:
            for item in items:
                item_id = item["id"]
                new_ids.add(item_id)
                field_values = (
                    item.get("category", ""),
                    item.get("section"),
                    item.get("name", ""),
                    normalize_name(item.get("name", "")),
                    item.get("level"),
                    item.get("rarity"),
                    item.get("price_raw"),
                    item.get("price_value"),
                    item.get("trend"),
                    item.get("demand"),
                    item.get("source_label"),
                    item.get("source_value"),
                    item.get("source_sheet"),
                    item.get("source_cell"),
                    json.dumps(item.get("raw", {}), ensure_ascii=False),
                    item.get("image"),
                    item.get("content_hash", ""),
                )
                prev = existing.get(item_id)
                if prev is None:
                    conn.execute(
                        "INSERT INTO items (id, category, section, name, "
                        "name_norm, level, rarity, price_raw, price_value, "
                        "trend, demand, source_label, source_value, "
                        "source_sheet, source_cell, raw_json, image, "
                        "content_hash, favorite, first_seen, last_seen) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                        "?, ?, ?, ?, ?, ?, ?)",
                        (item_id, *field_values, 0, now, now),
                    )
                    added += 1
                elif prev["content_hash"] != item.get("content_hash", ""):
                    conn.execute(
                        "UPDATE items SET category=?, section=?, name=?, "
                        "name_norm=?, level=?, rarity=?, price_raw=?, "
                        "price_value=?, trend=?, demand=?, source_label=?, "
                        "source_value=?, source_sheet=?, source_cell=?, "
                        "raw_json=?, image=?, content_hash=?, last_seen=? "
                        "WHERE id=?",
                        (*field_values, now, item_id),
                    )
                    updated += 1

            for item_id in existing.keys() - new_ids:
                conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
                removed += 1

        self.set_meta("last_sync", now)
        log.info("Sync complete: +%d new, ~%d updated, -%d removed",
                 added, updated, removed)
        return {"added": added, "updated": updated, "removed": removed}

    # -- diagnostics -----------------------------------------------------------
    def health_check(self) -> bool:
        try:
            self._conn.execute("SELECT 1")
            return True
        except sqlite3.Error:
            return False