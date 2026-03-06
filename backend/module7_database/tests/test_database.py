"""
test_database.py — Full test suite for Module 7

Run from backend folder:
    python -m unittest module7_database.tests.test_database -v
"""

import sys
import os
import json
import time
import unittest
import tempfile
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from module7_database.database import (
    Database,
    CachedResult,
    SearchRecord,
    _make_cache_key,
    _make_search_id,
    _now_iso,
    _expiry_iso,
    database_bp,
    MODULE_NEWS,
    MODULE_SOCIAL,
    MODULE_MAPS,
    MODULE_TRENDS,
    MODULE_ANALYSIS,
    ALL_MODULES,
)
from flask import Flask


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_test_app():
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(database_bp)
    return app


def make_temp_db() -> Database:
    """Create a Database instance using a temp file — deleted after test."""
    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()
    db = Database(db_path=tmp.name, ttl_seconds=3600)
    db.init()
    return db


def make_cached_result(**kwargs):
    defaults = dict(
        cache_key="abc123def456",
        module=MODULE_NEWS,
        query="floods nairobi",
        data={"articles": [{"title": "Test"}]},
        created_at=_now_iso(),
        expires_at=_expiry_iso(3600),
        hit_count=0,
    )
    defaults.update(kwargs)
    return CachedResult(**defaults)


SAMPLE_DATA = {
    "articles": [
        {"title": "Floods in Nairobi", "source": "BBC"},
        {"title": "Relief efforts", "source": "Reuters"},
    ]
}


# ══════════════════════════════════════════════════════════════════════════════
# 1. Helper functions
# ══════════════════════════════════════════════════════════════════════════════

class TestHelpers(unittest.TestCase):

    def test_make_cache_key_returns_string(self):
        self.assertIsInstance(_make_cache_key("news", "floods"), str)

    def test_make_cache_key_returns_32_chars(self):
        self.assertEqual(len(_make_cache_key("news", "floods")), 32)

    def test_make_cache_key_consistent(self):
        self.assertEqual(
            _make_cache_key("news", "floods nairobi"),
            _make_cache_key("news", "floods nairobi"),
        )

    def test_make_cache_key_case_insensitive(self):
        self.assertEqual(
            _make_cache_key("news", "Floods Nairobi"),
            _make_cache_key("news", "floods nairobi"),
        )

    def test_make_cache_key_different_modules(self):
        self.assertNotEqual(
            _make_cache_key("news", "floods"),
            _make_cache_key("social", "floods"),
        )

    def test_make_search_id_returns_string(self):
        self.assertIsInstance(_make_search_id("floods nairobi"), str)

    def test_make_search_id_returns_12_chars(self):
        self.assertEqual(len(_make_search_id("floods nairobi")), 12)

    def test_now_iso_returns_string(self):
        self.assertIsInstance(_now_iso(), str)

    def test_now_iso_contains_timezone(self):
        self.assertIn("+", _now_iso())

    def test_expiry_iso_returns_string(self):
        self.assertIsInstance(_expiry_iso(3600), str)

    def test_expiry_iso_is_after_now(self):
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        expiry = datetime.fromisoformat(_expiry_iso(3600))
        self.assertGreater(expiry, now)


# ══════════════════════════════════════════════════════════════════════════════
# 2. CachedResult dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestCachedResult(unittest.TestCase):

    def setUp(self):
        self.result = make_cached_result()

    def test_to_dict_returns_dict(self):
        self.assertIsInstance(self.result.to_dict(), dict)

    def test_to_dict_has_required_keys(self):
        d = self.result.to_dict()
        for key in ["cache_key", "module", "query", "data",
                    "created_at", "expires_at", "hit_count"]:
            self.assertIn(key, d)

    def test_not_expired_when_future_expiry(self):
        self.assertFalse(self.result.is_expired)

    def test_expired_when_past_expiry(self):
        result = make_cached_result(expires_at=_expiry_iso(-100))
        self.assertTrue(result.is_expired)

    def test_expired_with_invalid_date(self):
        result = make_cached_result(expires_at="not-a-date")
        self.assertTrue(result.is_expired)

    def test_data_is_dict(self):
        self.assertIsInstance(self.result.data, dict)

    def test_default_hit_count_zero(self):
        self.assertEqual(self.result.hit_count, 0)


# ══════════════════════════════════════════════════════════════════════════════
# 3. SearchRecord dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestSearchRecord(unittest.TestCase):

    def setUp(self):
        self.record = SearchRecord(
            search_id="abc123def456",
            query="floods in Nairobi",
            query_type="mixed",
            location_name="Nairobi, Kenya",
            searched_at=_now_iso(),
            result_count=42,
            modules_used=[MODULE_NEWS, MODULE_SOCIAL],
        )

    def test_to_dict_returns_dict(self):
        self.assertIsInstance(self.record.to_dict(), dict)

    def test_to_dict_has_required_keys(self):
        d = self.record.to_dict()
        for key in ["search_id", "query", "query_type", "location_name",
                    "searched_at", "result_count", "modules_used"]:
            self.assertIn(key, d)

    def test_modules_used_is_list(self):
        self.assertIsInstance(self.record.modules_used, list)

    def test_default_modules_used_empty(self):
        record = SearchRecord(
            search_id="x", query="test", query_type="topic",
            location_name="", searched_at=_now_iso()
        )
        self.assertEqual(record.modules_used, [])

    def test_query_is_string(self):
        self.assertIsInstance(self.record.query, str)


# ══════════════════════════════════════════════════════════════════════════════
# 4. Database — init and connection
# ══════════════════════════════════════════════════════════════════════════════

class TestDatabaseInit(unittest.TestCase):

    def test_init_creates_db_file(self):
        db = make_temp_db()
        self.assertTrue(os.path.exists(db.db_path))
        os.unlink(db.db_path)

    def test_init_sets_initialized_flag(self):
        db = make_temp_db()
        self.assertTrue(db._initialized)
        os.unlink(db.db_path)

    def test_init_idempotent(self):
        db = make_temp_db()
        db.init()
        db.init()
        self.assertTrue(db._initialized)
        os.unlink(db.db_path)

    def test_auto_init_on_first_use(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        db = Database(db_path=tmp.name)
        self.assertFalse(db._initialized)
        db.set_cache("news", "test", {})
        self.assertTrue(db._initialized)
        os.unlink(tmp.name)


# ══════════════════════════════════════════════════════════════════════════════
# 5. Cache — set and get
# ══════════════════════════════════════════════════════════════════════════════

class TestCacheSetGet(unittest.TestCase):

    def setUp(self):
        self.db = make_temp_db()

    def tearDown(self):
        os.unlink(self.db.db_path)

    def test_set_cache_returns_string_key(self):
        key = self.db.set_cache(MODULE_NEWS, "floods nairobi", SAMPLE_DATA)
        self.assertIsInstance(key, str)

    def test_set_cache_returns_32_char_key(self):
        key = self.db.set_cache(MODULE_NEWS, "floods nairobi", SAMPLE_DATA)
        self.assertEqual(len(key), 32)

    def test_get_cache_returns_cached_result(self):
        self.db.set_cache(MODULE_NEWS, "floods nairobi", SAMPLE_DATA)
        result = self.db.get_cache(MODULE_NEWS, "floods nairobi")
        self.assertIsInstance(result, CachedResult)

    def test_get_cache_returns_correct_data(self):
        self.db.set_cache(MODULE_NEWS, "floods nairobi", SAMPLE_DATA)
        result = self.db.get_cache(MODULE_NEWS, "floods nairobi")
        self.assertEqual(result.data, SAMPLE_DATA)

    def test_get_cache_miss_returns_none(self):
        result = self.db.get_cache(MODULE_NEWS, "nonexistent query xyz")
        self.assertIsNone(result)

    def test_get_cache_increments_hit_count(self):
        self.db.set_cache(MODULE_NEWS, "floods", SAMPLE_DATA)
        self.db.get_cache(MODULE_NEWS, "floods")
        result = self.db.get_cache(MODULE_NEWS, "floods")
        self.assertGreaterEqual(result.hit_count, 1)

    def test_set_cache_overwrites_existing(self):
        self.db.set_cache(MODULE_NEWS, "floods", {"v": 1})
        self.db.set_cache(MODULE_NEWS, "floods", {"v": 2})
        result = self.db.get_cache(MODULE_NEWS, "floods")
        self.assertEqual(result.data["v"], 2)

    def test_different_modules_different_cache(self):
        self.db.set_cache(MODULE_NEWS, "floods", {"source": "news"})
        self.db.set_cache(MODULE_SOCIAL, "floods", {"source": "social"})
        news = self.db.get_cache(MODULE_NEWS, "floods")
        social = self.db.get_cache(MODULE_SOCIAL, "floods")
        self.assertEqual(news.data["source"], "news")
        self.assertEqual(social.data["source"], "social")

    def test_expired_cache_returns_none(self):
        self.db.set_cache(MODULE_NEWS, "expiring query", SAMPLE_DATA)
        # Manually set expiry to the past
        import sqlite3
        from datetime import datetime, timezone, timedelta
        past = (datetime.now(timezone.utc) - timedelta(seconds=100)).isoformat()
        conn = sqlite3.connect(self.db.db_path)
        conn.execute(
            "UPDATE cache SET expires_at = ? WHERE query = ?",
            (past, "expiring query")
        )
        conn.commit()
        conn.close()
        result = self.db.get_cache(MODULE_NEWS, "expiring query")
        self.assertIsNone(result)

    def test_cache_query_preserved(self):
        self.db.set_cache(MODULE_NEWS, "floods nairobi", SAMPLE_DATA)
        result = self.db.get_cache(MODULE_NEWS, "floods nairobi")
        self.assertEqual(result.query, "floods nairobi")

    def test_cache_module_preserved(self):
        self.db.set_cache(MODULE_TRENDS, "floods", SAMPLE_DATA)
        result = self.db.get_cache(MODULE_TRENDS, "floods")
        self.assertEqual(result.module, MODULE_TRENDS)

    def test_all_modules_can_be_cached(self):
        for module in ALL_MODULES:
            self.db.set_cache(module, "test query", {"module": module})
            result = self.db.get_cache(module, "test query")
            self.assertIsNotNone(result)


# ══════════════════════════════════════════════════════════════════════════════
# 6. Cache — delete and clear
# ══════════════════════════════════════════════════════════════════════════════

class TestCacheDeleteClear(unittest.TestCase):

    def setUp(self):
        self.db = make_temp_db()

    def tearDown(self):
        os.unlink(self.db.db_path)

    def test_delete_cache_returns_true_when_found(self):
        self.db.set_cache(MODULE_NEWS, "floods", SAMPLE_DATA)
        deleted = self.db.delete_cache(MODULE_NEWS, "floods")
        self.assertTrue(deleted)

    def test_delete_cache_returns_false_when_not_found(self):
        deleted = self.db.delete_cache(MODULE_NEWS, "nonexistent xyz")
        self.assertFalse(deleted)

    def test_delete_cache_removes_entry(self):
        self.db.set_cache(MODULE_NEWS, "floods", SAMPLE_DATA)
        self.db.delete_cache(MODULE_NEWS, "floods")
        result = self.db.get_cache(MODULE_NEWS, "floods")
        self.assertIsNone(result)

    def test_clear_cache_all_returns_count(self):
        self.db.set_cache(MODULE_NEWS, "floods", SAMPLE_DATA)
        self.db.set_cache(MODULE_SOCIAL, "floods", SAMPLE_DATA)
        count = self.db.clear_cache()
        self.assertGreaterEqual(count, 2)

    def test_clear_cache_by_module(self):
        self.db.set_cache(MODULE_NEWS, "floods", SAMPLE_DATA)
        self.db.set_cache(MODULE_SOCIAL, "floods", SAMPLE_DATA)
        self.db.clear_cache(module=MODULE_NEWS)
        self.assertIsNone(self.db.get_cache(MODULE_NEWS, "floods"))
        self.assertIsNotNone(self.db.get_cache(MODULE_SOCIAL, "floods"))

    def test_purge_expired_removes_expired(self):
        self.db.set_cache(MODULE_NEWS, "old query", SAMPLE_DATA)
        import sqlite3
        from datetime import datetime, timezone, timedelta
        past = (datetime.now(timezone.utc) - timedelta(seconds=100)).isoformat()
        conn = sqlite3.connect(self.db.db_path)
        conn.execute(
            "UPDATE cache SET expires_at = ? WHERE query = ?",
            (past, "old query")
        )
        conn.commit()
        conn.close()
        deleted = self.db.purge_expired()
        self.assertGreaterEqual(deleted, 1)

    def test_purge_expired_keeps_valid(self):
        self.db.set_cache(MODULE_NEWS, "fresh query", SAMPLE_DATA)
        self.db.purge_expired()
        result = self.db.get_cache(MODULE_NEWS, "fresh query")
        self.assertIsNotNone(result)


# ══════════════════════════════════════════════════════════════════════════════
# 7. Cache — stats
# ══════════════════════════════════════════════════════════════════════════════

class TestCacheStats(unittest.TestCase):

    def setUp(self):
        self.db = make_temp_db()

    def tearDown(self):
        os.unlink(self.db.db_path)

    def test_get_cache_stats_returns_dict(self):
        self.assertIsInstance(self.db.get_cache_stats(), dict)

    def test_get_cache_stats_has_required_keys(self):
        stats = self.db.get_cache_stats()
        for key in ["total_entries", "expired_entries", "active_entries", "by_module"]:
            self.assertIn(key, stats)

    def test_stats_total_increases_after_set(self):
        before = self.db.get_cache_stats()["total_entries"]
        self.db.set_cache(MODULE_NEWS, "floods", SAMPLE_DATA)
        after = self.db.get_cache_stats()["total_entries"]
        self.assertGreater(after, before)

    def test_stats_by_module_is_dict(self):
        self.assertIsInstance(self.db.get_cache_stats()["by_module"], dict)

    def test_stats_active_entries_correct(self):
        self.db.clear_cache()
        self.db.set_cache(MODULE_NEWS, "floods", SAMPLE_DATA)
        stats = self.db.get_cache_stats()
        self.assertEqual(stats["active_entries"], 1)


# ══════════════════════════════════════════════════════════════════════════════
# 8. Search history — save and get
# ══════════════════════════════════════════════════════════════════════════════

class TestSearchHistory(unittest.TestCase):

    def setUp(self):
        self.db = make_temp_db()

    def tearDown(self):
        os.unlink(self.db.db_path)

    def test_save_search_returns_search_id(self):
        sid = self.db.save_search("floods nairobi", "mixed", "Nairobi")
        self.assertIsInstance(sid, str)
        self.assertEqual(len(sid), 12)

    def test_get_history_returns_list(self):
        self.assertIsInstance(self.db.get_search_history(), list)

    def test_get_history_returns_search_records(self):
        self.db.save_search("floods nairobi", "mixed", "Nairobi")
        records = self.db.get_search_history()
        for r in records:
            self.assertIsInstance(r, SearchRecord)

    def test_saved_search_appears_in_history(self):
        self.db.save_search("floods nairobi", "mixed", "Nairobi")
        queries = [r.query for r in self.db.get_search_history()]
        self.assertIn("floods nairobi", queries)

    def test_history_newest_first(self):
        self.db.save_search("first query", "topic", "")
        time.sleep(0.05)
        self.db.save_search("second query", "topic", "")
        records = self.db.get_search_history()
        self.assertEqual(records[0].query, "second query")

    def test_history_limit_respected(self):
        for i in range(10):
            self.db.save_search(f"query {i}", "topic", "")
        records = self.db.get_search_history(limit=5)
        self.assertLessEqual(len(records), 5)

    def test_search_record_has_correct_query_type(self):
        self.db.save_search("floods nairobi", "mixed", "Nairobi")
        records = self.db.get_search_history()
        types = [r.query_type for r in records]
        self.assertIn("mixed", types)

    def test_search_record_has_location(self):
        self.db.save_search("floods nairobi", "mixed", "Nairobi, Kenya")
        records = self.db.get_search_history()
        locations = [r.location_name for r in records]
        self.assertIn("Nairobi, Kenya", locations)

    def test_modules_used_saved_correctly(self):
        self.db.save_search("test", "topic", "", modules_used=[MODULE_NEWS, MODULE_SOCIAL])
        records = self.db.get_search_history()
        self.assertIn(MODULE_NEWS, records[0].modules_used)

    def test_delete_search_returns_true(self):
        sid = self.db.save_search("floods", "topic", "")
        self.assertTrue(self.db.delete_search(sid))

    def test_delete_search_removes_from_history(self):
        sid = self.db.save_search("floods", "topic", "")
        self.db.delete_search(sid)
        ids = [r.search_id for r in self.db.get_search_history()]
        self.assertNotIn(sid, ids)

    def test_delete_nonexistent_returns_false(self):
        self.assertFalse(self.db.delete_search("nonexistent_id"))

    def test_clear_history_returns_count(self):
        self.db.save_search("floods", "topic", "")
        self.db.save_search("crime", "topic", "")
        count = self.db.clear_search_history()
        self.assertGreaterEqual(count, 2)

    def test_clear_history_empties_table(self):
        self.db.save_search("floods", "topic", "")
        self.db.clear_search_history()
        self.assertEqual(len(self.db.get_search_history()), 0)


# ══════════════════════════════════════════════════════════════════════════════
# 9. History stats
# ══════════════════════════════════════════════════════════════════════════════

class TestHistoryStats(unittest.TestCase):

    def setUp(self):
        self.db = make_temp_db()

    def tearDown(self):
        os.unlink(self.db.db_path)

    def test_get_history_stats_returns_dict(self):
        self.assertIsInstance(self.db.get_history_stats(), dict)

    def test_stats_has_required_keys(self):
        stats = self.db.get_history_stats()
        for key in ["total_searches", "by_query_type", "recent_queries"]:
            self.assertIn(key, stats)

    def test_total_searches_increases(self):
        before = self.db.get_history_stats()["total_searches"]
        self.db.save_search("floods", "topic", "")
        after = self.db.get_history_stats()["total_searches"]
        self.assertGreater(after, before)

    def test_recent_queries_is_list(self):
        self.assertIsInstance(self.db.get_history_stats()["recent_queries"], list)


# ══════════════════════════════════════════════════════════════════════════════
# 10. Health check
# ══════════════════════════════════════════════════════════════════════════════

class TestDatabaseHealthCheck(unittest.TestCase):

    def setUp(self):
        self.db = make_temp_db()

    def tearDown(self):
        os.unlink(self.db.db_path)

    def test_health_check_returns_dict(self):
        self.assertIsInstance(self.db.health_check(), dict)

    def test_health_check_status_ok(self):
        self.assertEqual(self.db.health_check()["status"], "ok")

    def test_health_check_has_cache_key(self):
        self.assertIn("cache", self.db.health_check())

    def test_health_check_has_history_key(self):
        self.assertIn("history", self.db.health_check())

    def test_health_check_has_db_path(self):
        self.assertIn("db_path", self.db.health_check())


# ══════════════════════════════════════════════════════════════════════════════
# 11. Constants
# ══════════════════════════════════════════════════════════════════════════════

class TestConstants(unittest.TestCase):

    def test_all_modules_is_list(self):
        self.assertIsInstance(ALL_MODULES, list)

    def test_all_modules_has_5_entries(self):
        self.assertEqual(len(ALL_MODULES), 5)

    def test_all_module_constants_in_list(self):
        for m in [MODULE_NEWS, MODULE_SOCIAL, MODULE_MAPS, MODULE_TRENDS, MODULE_ANALYSIS]:
            self.assertIn(m, ALL_MODULES)

    def test_module_names_are_strings(self):
        for m in ALL_MODULES:
            self.assertIsInstance(m, str)


# ══════════════════════════════════════════════════════════════════════════════
# 12. Flask Blueprint
# ══════════════════════════════════════════════════════════════════════════════

class TestDatabaseBlueprintEndpoints(unittest.TestCase):

    def setUp(self):
        self.app = make_test_app()
        self.client = self.app.test_client()

    def test_health_returns_200(self):
        self.assertEqual(self.client.get("/api/database/health").status_code, 200)

    def test_health_returns_ok(self):
        data = self.client.get("/api/database/health").get_json()
        self.assertEqual(data["status"], "ok")

    def test_get_history_returns_200(self):
        self.assertEqual(self.client.get("/api/database/history").status_code, 200)

    def test_get_history_has_history_key(self):
        data = self.client.get("/api/database/history").get_json()
        self.assertIn("history", data)

    def test_get_history_has_total_key(self):
        data = self.client.get("/api/database/history").get_json()
        self.assertIn("total", data)

    def test_clear_history_returns_200(self):
        resp = self.client.delete("/api/database/history")
        self.assertEqual(resp.status_code, 200)

    def test_clear_history_returns_cleared_true(self):
        data = self.client.delete("/api/database/history").get_json()
        self.assertTrue(data["cleared"])

    def test_cache_stats_returns_200(self):
        self.assertEqual(self.client.get("/api/database/cache/stats").status_code, 200)

    def test_clear_cache_returns_200(self):
        resp = self.client.delete("/api/database/cache")
        self.assertEqual(resp.status_code, 200)

    def test_clear_cache_with_module_param(self):
        resp = self.client.delete("/api/database/cache?module=news")
        data = resp.get_json()
        self.assertEqual(data["module"], "news")

    def test_purge_expired_returns_200(self):
        resp = self.client.post("/api/database/cache/purge")
        self.assertEqual(resp.status_code, 200)

    def test_purge_expired_returns_purged_true(self):
        data = self.client.post("/api/database/cache/purge").get_json()
        self.assertTrue(data["purged"])

    def test_delete_nonexistent_history_returns_404(self):
        resp = self.client.delete("/api/database/history/nonexistent_id_xyz")
        self.assertEqual(resp.status_code, 404)

    def test_response_is_json(self):
        resp = self.client.get("/api/database/health")
        self.assertIn("application/json", resp.content_type)


if __name__ == "__main__":
    unittest.main(verbosity=2)