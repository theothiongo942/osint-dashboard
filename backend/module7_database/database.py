"""
module7_database/database.py
Module 7 — Database and Caching

Responsibilities:
  - SQLite database for caching all module results
  - Store and retrieve search history
  - Cache news, social, maps, trends, and analysis results
  - Auto-expire stale cache entries based on TTL
  - Expose a Flask Blueprint at /api/database
"""

from __future__ import annotations

import json
import logging
import hashlib
import sqlite3
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Optional
from contextlib import contextmanager

from flask import Blueprint, jsonify, request

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import config

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────

MODULE_NEWS     = "news"
MODULE_SOCIAL   = "social"
MODULE_MAPS     = "maps"
MODULE_TRENDS   = "trends"
MODULE_ANALYSIS = "analysis"

ALL_MODULES = [MODULE_NEWS, MODULE_SOCIAL, MODULE_MAPS, MODULE_TRENDS, MODULE_ANALYSIS]


# ── Dataclasses ───────────────────────────────────────────────────────────────

@dataclass
class CachedResult:
    """A single cached result from any module."""
    cache_key: str
    module: str
    query: str
    data: dict
    created_at: str
    expires_at: str
    hit_count: int = 0

    def to_dict(self):
        return {
            "cache_key": self.cache_key,
            "module": self.module,
            "query": self.query,
            "data": self.data,
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "hit_count": self.hit_count,
        }

    @property
    def is_expired(self) -> bool:
        try:
            expiry = datetime.fromisoformat(self.expires_at)
            return datetime.now(timezone.utc) > expiry
        except (ValueError, TypeError):
            return True


@dataclass
class SearchRecord:
    """A record of a user search stored in history."""
    search_id: str
    query: str
    query_type: str
    location_name: str
    searched_at: str
    result_count: int = 0
    modules_used: list = None

    def __post_init__(self):
        if self.modules_used is None:
            self.modules_used = []

    def to_dict(self):
        return {
            "search_id": self.search_id,
            "query": self.query,
            "query_type": self.query_type,
            "location_name": self.location_name,
            "searched_at": self.searched_at,
            "result_count": self.result_count,
            "modules_used": self.modules_used,
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_cache_key(module: str, query: str) -> str:
    raw = f"{module}:{query.lower().strip()}"
    return hashlib.md5(raw.encode()).hexdigest()


def _make_search_id(query: str) -> str:
    raw = f"{query}{time.time()}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _expiry_iso(ttl_seconds: int) -> str:
    from datetime import timedelta
    expiry = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds)
    return expiry.isoformat()


# ── Database ──────────────────────────────────────────────────────────────────

class Database:
    """
    SQLite-backed cache and search history store.

    Usage:
        db = Database()
        db.init()

        # Cache a result
        db.set_cache("news", "floods nairobi", {"articles": [...]})

        # Retrieve from cache
        result = db.get_cache("news", "floods nairobi")

        # Save search history
        db.save_search("floods nairobi", "mixed", "Nairobi, Kenya")

        # Get search history
        history = db.get_search_history(limit=20)
    """

    def __init__(self, db_path: str = "", ttl_seconds: int = 0):
        self.db_path = db_path or config.SQLITE_DB_PATH
        self.ttl = ttl_seconds or config.CACHE_TTL_SECONDS
        self._initialized = False

    # ── Setup ─────────────────────────────────────────────────────────────────

    def init(self):
        """Create tables if they do not exist."""
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cache (
                    cache_key   TEXT PRIMARY KEY,
                    module      TEXT NOT NULL,
                    query       TEXT NOT NULL,
                    data        TEXT NOT NULL,
                    created_at  TEXT NOT NULL,
                    expires_at  TEXT NOT NULL,
                    hit_count   INTEGER DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS search_history (
                    search_id     TEXT PRIMARY KEY,
                    query         TEXT NOT NULL,
                    query_type    TEXT NOT NULL,
                    location_name TEXT,
                    searched_at   TEXT NOT NULL,
                    result_count  INTEGER DEFAULT 0,
                    modules_used  TEXT DEFAULT '[]'
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_cache_module
                ON cache(module)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_cache_expires
                ON cache(expires_at)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_history_searched
                ON search_history(searched_at)
            """)
            conn.commit()
        self._initialized = True
        logger.info("Database initialised at %s", self.db_path)

    @contextmanager
    def _connect(self):
        """Context manager for safe SQLite connections."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ── Cache operations ──────────────────────────────────────────────────────

    def set_cache(self, module: str, query: str, data: dict) -> str:
        """
        Store a result in the cache.
        Returns the cache key.
        Overwrites any existing entry for the same module+query.
        """
        self._ensure_init()
        cache_key = _make_cache_key(module, query)
        now = _now_iso()
        expires = _expiry_iso(self.ttl)

        with self._connect() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO cache
                    (cache_key, module, query, data, created_at, expires_at, hit_count)
                VALUES (?, ?, ?, ?, ?, ?, 0)
            """, (cache_key, module, query, json.dumps(data), now, expires))
            conn.commit()

        logger.debug("Cache SET %s:%s key=%s", module, query[:40], cache_key)
        return cache_key

    def get_cache(self, module: str, query: str) -> Optional[CachedResult]:
        """
        Retrieve a cached result.
        Returns None if not found or expired.
        Increments hit_count on successful retrieval.
        """
        self._ensure_init()
        cache_key = _make_cache_key(module, query)

        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cache WHERE cache_key = ?", (cache_key,)
            ).fetchone()

            if not row:
                return None

            result = CachedResult(
                cache_key=row["cache_key"],
                module=row["module"],
                query=row["query"],
                data=json.loads(row["data"]),
                created_at=row["created_at"],
                expires_at=row["expires_at"],
                hit_count=row["hit_count"],
            )

            if result.is_expired:
                conn.execute(
                    "DELETE FROM cache WHERE cache_key = ?", (cache_key,)
                )
                conn.commit()
                logger.debug("Cache EXPIRED %s", cache_key)
                return None

            conn.execute(
                "UPDATE cache SET hit_count = hit_count + 1 WHERE cache_key = ?",
                (cache_key,)
            )
            conn.commit()

        logger.debug("Cache HIT %s:%s", module, query[:40])
        return result

    def delete_cache(self, module: str, query: str) -> bool:
        """Delete a specific cache entry. Returns True if deleted."""
        self._ensure_init()
        cache_key = _make_cache_key(module, query)
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM cache WHERE cache_key = ?", (cache_key,)
            )
            conn.commit()
            return cursor.rowcount > 0

    def clear_cache(self, module: str = "") -> int:
        """
        Clear all cache entries or just entries for a specific module.
        Returns number of rows deleted.
        """
        self._ensure_init()
        with self._connect() as conn:
            if module:
                cursor = conn.execute(
                    "DELETE FROM cache WHERE module = ?", (module,)
                )
            else:
                cursor = conn.execute("DELETE FROM cache")
            conn.commit()
            return cursor.rowcount

    def purge_expired(self) -> int:
        """Delete all expired cache entries. Returns number deleted."""
        self._ensure_init()
        now = _now_iso()
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM cache WHERE expires_at < ?", (now,)
            )
            conn.commit()
            deleted = cursor.rowcount
        logger.info("Purged %d expired cache entries", deleted)
        return deleted

    def get_cache_stats(self) -> dict:
        """Return cache statistics."""
        self._ensure_init()
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM cache").fetchone()[0]
            now = _now_iso()
            expired = conn.execute(
                "SELECT COUNT(*) FROM cache WHERE expires_at < ?", (now,)
            ).fetchone()[0]
            by_module = conn.execute(
                "SELECT module, COUNT(*) as count FROM cache GROUP BY module"
            ).fetchall()

        return {
            "total_entries": total,
            "expired_entries": expired,
            "active_entries": total - expired,
            "by_module": {row["module"]: row["count"] for row in by_module},
        }

    # ── Search history ────────────────────────────────────────────────────────

    def save_search(
        self,
        query: str,
        query_type: str = "topic",
        location_name: str = "",
        result_count: int = 0,
        modules_used: list = None,
    ) -> str:
        """Save a search to history. Returns search_id."""
        self._ensure_init()
        search_id = _make_search_id(query)
        now = _now_iso()
        modules_json = json.dumps(modules_used or [])

        with self._connect() as conn:
            conn.execute("""
                INSERT INTO search_history
                    (search_id, query, query_type, location_name,
                     searched_at, result_count, modules_used)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (search_id, query, query_type, location_name,
                  now, result_count, modules_json))
            conn.commit()

        return search_id

    def get_search_history(self, limit: int = 20) -> list[SearchRecord]:
        """Return most recent searches, newest first."""
        self._ensure_init()
        limit = min(limit, config.MAX_SEARCH_HISTORY)
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT * FROM search_history
                ORDER BY searched_at DESC
                LIMIT ?
            """, (limit,)).fetchall()

        records = []
        for row in rows:
            try:
                modules = json.loads(row["modules_used"] or "[]")
            except (json.JSONDecodeError, TypeError):
                modules = []
            records.append(SearchRecord(
                search_id=row["search_id"],
                query=row["query"],
                query_type=row["query_type"],
                location_name=row["location_name"] or "",
                searched_at=row["searched_at"],
                result_count=row["result_count"],
                modules_used=modules,
            ))
        return records

    def delete_search(self, search_id: str) -> bool:
        """Delete a search history entry. Returns True if deleted."""
        self._ensure_init()
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM search_history WHERE search_id = ?", (search_id,)
            )
            conn.commit()
            return cursor.rowcount > 0

    def clear_search_history(self) -> int:
        """Clear all search history. Returns number of rows deleted."""
        self._ensure_init()
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM search_history")
            conn.commit()
            return cursor.rowcount

    def get_history_stats(self) -> dict:
        """Return search history statistics."""
        self._ensure_init()
        with self._connect() as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM search_history"
            ).fetchone()[0]
            by_type = conn.execute("""
                SELECT query_type, COUNT(*) as count
                FROM search_history
                GROUP BY query_type
            """).fetchall()
            recent = conn.execute("""
                SELECT query FROM search_history
                ORDER BY searched_at DESC LIMIT 5
            """).fetchall()

        return {
            "total_searches": total,
            "by_query_type": {row["query_type"]: row["count"] for row in by_type},
            "recent_queries": [row["query"] for row in recent],
        }

    # ── Utility ───────────────────────────────────────────────────────────────

    def _ensure_init(self):
        if not self._initialized:
            self.init()

    def health_check(self) -> dict:
        """Return database health status."""
        try:
            self._ensure_init()
            cache_stats = self.get_cache_stats()
            history_stats = self.get_history_stats()
            return {
                "status": "ok",
                "db_path": self.db_path,
                "cache": cache_stats,
                "history": history_stats,
            }
        except Exception as exc:
            return {"status": "error", "error": str(exc)}


# ── Flask Blueprint ───────────────────────────────────────────────────────────

database_bp = Blueprint("database", __name__, url_prefix="/api/database")
_db = Database()


@database_bp.route("/health", methods=["GET"])
def health():
    status = _db.health_check()
    code = 200 if status["status"] == "ok" else 500
    return jsonify({
        "module": "database",
        "version": "1.0.0",
        **status,
    }), code


@database_bp.route("/history", methods=["GET"])
def get_history():
    """GET /api/database/history?limit=20"""
    limit = int(request.args.get("limit", 20))
    records = _db.get_search_history(limit=limit)
    return jsonify({
        "history": [r.to_dict() for r in records],
        "total": len(records),
    }), 200


@database_bp.route("/history/<search_id>", methods=["DELETE"])
def delete_history(search_id):
    """DELETE /api/database/history/<search_id>"""
    deleted = _db.delete_search(search_id)
    if deleted:
        return jsonify({"deleted": True, "search_id": search_id}), 200
    return jsonify({"error": "Search record not found."}), 404


@database_bp.route("/history", methods=["DELETE"])
def clear_history():
    """DELETE /api/database/history"""
    count = _db.clear_search_history()
    return jsonify({"cleared": True, "rows_deleted": count}), 200


@database_bp.route("/cache/stats", methods=["GET"])
def cache_stats():
    """GET /api/database/cache/stats"""
    return jsonify(_db.get_cache_stats()), 200


@database_bp.route("/cache", methods=["DELETE"])
def clear_cache():
    """DELETE /api/database/cache?module=news"""
    module = request.args.get("module", "").strip()
    count = _db.clear_cache(module=module)
    return jsonify({
        "cleared": True,
        "module": module or "all",
        "rows_deleted": count,
    }), 200


@database_bp.route("/cache/purge", methods=["POST"])
def purge_expired():
    """POST /api/database/cache/purge"""
    count = _db.purge_expired()
    return jsonify({"purged": True, "expired_rows_deleted": count}), 200