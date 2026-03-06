"""
test_trends_collector.py — Full test suite for Module 5

Run from backend folder:
    python -m unittest module5_trends.tests.test_trends_collector -v
"""

import sys
import os
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from module5_trends.trends_collector import (
    TrendsCollector,
    TrendTopic,
    TrendPoint,
    TrendsResult,
    PyTrendsClient,
    FallbackTrendsClient,
    _make_topic_id,
    _classify_interest,
    _detect_trend_direction,
    _compute_stats,
    trends_bp,
    INTEREST_HIGH,
    INTEREST_MEDIUM,
    INTEREST_LOW,
    SOURCE_PYTRENDS,
    SOURCE_FALLBACK,
)
from flask import Flask


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_test_app():
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(trends_bp)
    return app


def make_timeline(values=None):
    if values is None:
        values = [20, 35, 50, 65, 80, 70, 60, 55, 45, 40, 50, 60, 75]
    return [
        TrendPoint(date=f"2025-0{(i % 9) + 1}-01", value=v)
        for i, v in enumerate(values)
    ]


def make_trend_topic(**kwargs):
    defaults = dict(
        topic_id="abc123def456",
        title="Nairobi floods",
        topic_type="rising",
        value=150,
    )
    defaults.update(kwargs)
    return TrendTopic(**defaults)


class MockSearchQuery:
    clean_query = "floods in Nairobi"
    keywords = ["floods", "nairobi"]
    location = None


class MockSearchQueryWithLocation:
    clean_query = "floods in Nairobi"
    keywords = ["floods", "nairobi"]

    class location:
        country_code = "KE"
        display_name = "Nairobi, Kenya"


# ══════════════════════════════════════════════════════════════════════════════
# 1. Helper functions
# ══════════════════════════════════════════════════════════════════════════════

class TestHelpers(unittest.TestCase):

    def test_make_topic_id_returns_string(self):
        self.assertIsInstance(_make_topic_id("floods", "rising"), str)

    def test_make_topic_id_returns_12_chars(self):
        self.assertEqual(len(_make_topic_id("floods", "rising")), 12)

    def test_make_topic_id_consistent(self):
        self.assertEqual(
            _make_topic_id("floods", "rising"),
            _make_topic_id("floods", "rising")
        )

    def test_make_topic_id_different_types(self):
        self.assertNotEqual(
            _make_topic_id("floods", "rising"),
            _make_topic_id("floods", "top")
        )

    def test_classify_interest_high(self):
        self.assertEqual(_classify_interest(75.0), INTEREST_HIGH)

    def test_classify_interest_medium(self):
        self.assertEqual(_classify_interest(50.0), INTEREST_MEDIUM)

    def test_classify_interest_low(self):
        self.assertEqual(_classify_interest(10.0), INTEREST_LOW)

    def test_classify_interest_boundary_high(self):
        self.assertEqual(_classify_interest(70.0), INTEREST_HIGH)

    def test_classify_interest_boundary_medium(self):
        self.assertEqual(_classify_interest(30.0), INTEREST_MEDIUM)

    def test_classify_interest_zero(self):
        self.assertEqual(_classify_interest(0.0), INTEREST_LOW)

    def test_detect_trend_rising(self):
        values = [10, 15, 12, 20, 25, 30, 40, 50, 60, 70, 80, 85, 90]
        timeline = [TrendPoint(date="2025-01-01", value=v) for v in values]
        self.assertEqual(_detect_trend_direction(timeline), "rising")

    def test_detect_trend_falling(self):
        values = [90, 85, 80, 70, 60, 50, 40, 30, 25, 20, 15, 12, 10]
        timeline = [TrendPoint(date="2025-01-01", value=v) for v in values]
        self.assertEqual(_detect_trend_direction(timeline), "falling")

    def test_detect_trend_stable(self):
        values = [50, 52, 48, 51, 49, 50, 51, 48, 52, 50, 49, 51, 50]
        timeline = [TrendPoint(date="2025-01-01", value=v) for v in values]
        self.assertEqual(_detect_trend_direction(timeline), "stable")

    def test_detect_trend_too_short_returns_stable(self):
        timeline = [TrendPoint(date="2025-01-01", value=50)]
        self.assertEqual(_detect_trend_direction(timeline), "stable")

    def test_detect_trend_empty_returns_stable(self):
        self.assertEqual(_detect_trend_direction([]), "stable")

    def test_compute_stats_returns_tuple(self):
        result = _compute_stats(make_timeline())
        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 3)

    def test_compute_stats_peak_value(self):
        timeline = make_timeline([10, 50, 80, 30, 20])
        peak_val, peak_date, avg = _compute_stats(timeline)
        self.assertEqual(peak_val, 80)

    def test_compute_stats_average(self):
        timeline = make_timeline([40, 60])
        _, _, avg = _compute_stats(timeline)
        self.assertEqual(avg, 50.0)

    def test_compute_stats_empty_timeline(self):
        peak_val, peak_date, avg = _compute_stats([])
        self.assertEqual(peak_val, 0)
        self.assertEqual(peak_date, "")
        self.assertEqual(avg, 0.0)

    def test_compute_stats_peak_date_is_string(self):
        timeline = make_timeline([10, 80, 30])
        _, peak_date, _ = _compute_stats(timeline)
        self.assertIsInstance(peak_date, str)


# ══════════════════════════════════════════════════════════════════════════════
# 2. TrendPoint dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestTrendPoint(unittest.TestCase):

    def setUp(self):
        self.point = TrendPoint(date="2025-01-15", value=75)

    def test_to_dict_returns_dict(self):
        self.assertIsInstance(self.point.to_dict(), dict)

    def test_to_dict_has_required_keys(self):
        d = self.point.to_dict()
        for key in ["date", "value", "is_partial"]:
            self.assertIn(key, d)

    def test_value_is_int(self):
        self.assertIsInstance(self.point.value, int)

    def test_default_is_partial_false(self):
        self.assertFalse(self.point.is_partial)

    def test_date_is_string(self):
        self.assertIsInstance(self.point.date, str)


# ══════════════════════════════════════════════════════════════════════════════
# 3. TrendTopic dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestTrendTopic(unittest.TestCase):

    def setUp(self):
        self.topic = make_trend_topic()

    def test_to_dict_returns_dict(self):
        self.assertIsInstance(self.topic.to_dict(), dict)

    def test_to_dict_has_required_keys(self):
        d = self.topic.to_dict()
        for key in ["topic_id", "title", "topic_type", "value"]:
            self.assertIn(key, d)

    def test_title_is_string(self):
        self.assertIsInstance(self.topic.title, str)

    def test_topic_type_is_string(self):
        self.assertIsInstance(self.topic.topic_type, str)

    def test_default_link_empty(self):
        self.assertEqual(self.topic.link, "")


# ══════════════════════════════════════════════════════════════════════════════
# 4. TrendsResult dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestTrendsResult(unittest.TestCase):

    def test_auto_generates_fetched_at(self):
        result = TrendsResult(query="test")
        self.assertGreater(len(result.fetched_at), 0)

    def test_to_dict_has_required_keys(self):
        result = TrendsResult(query="test")
        d = result.to_dict()
        for key in ["query", "keywords", "timeline", "related_topics",
                    "related_queries", "peak_interest", "peak_date",
                    "average_interest", "interest_level", "trend_direction",
                    "source_used", "fetched_at", "error"]:
            self.assertIn(key, d)

    def test_timeline_serialized_as_dicts(self):
        result = TrendsResult(query="test", timeline=make_timeline([50, 60]))
        d = result.to_dict()
        self.assertIsInstance(d["timeline"][0], dict)

    def test_related_topics_serialized_as_dicts(self):
        result = TrendsResult(query="test", related_topics=[make_trend_topic()])
        d = result.to_dict()
        self.assertIsInstance(d["related_topics"][0], dict)

    def test_default_error_is_none(self):
        self.assertIsNone(TrendsResult(query="test").error)

    def test_default_timeline_empty(self):
        self.assertEqual(TrendsResult(query="test").timeline, [])

    def test_default_keywords_empty(self):
        self.assertEqual(TrendsResult(query="test").keywords, [])


# ══════════════════════════════════════════════════════════════════════════════
# 5. FallbackTrendsClient
# ══════════════════════════════════════════════════════════════════════════════

class TestFallbackTrendsClient(unittest.TestCase):

    def setUp(self):
        self.client = FallbackTrendsClient()

    def test_fetch_returns_dict(self):
        result = self.client.fetch(["floods"])
        self.assertIsInstance(result, dict)

    def test_fetch_has_timeline(self):
        result = self.client.fetch(["floods"])
        self.assertIn("timeline", result)

    def test_fetch_has_related_queries(self):
        result = self.client.fetch(["floods"])
        self.assertIn("related_queries", result)

    def test_fetch_timeline_is_list(self):
        result = self.client.fetch(["floods"])
        self.assertIsInstance(result["timeline"], list)

    def test_fetch_timeline_has_13_points(self):
        result = self.client.fetch(["floods"])
        self.assertEqual(len(result["timeline"]), 13)

    def test_fetch_timeline_points_are_trend_points(self):
        result = self.client.fetch(["floods"])
        for p in result["timeline"]:
            self.assertIsInstance(p, TrendPoint)

    def test_fetch_values_between_0_and_100(self):
        result = self.client.fetch(["floods"])
        for p in result["timeline"]:
            self.assertGreaterEqual(p.value, 0)
            self.assertLessEqual(p.value, 100)

    def test_fetch_related_queries_not_empty(self):
        result = self.client.fetch(["floods"])
        self.assertGreater(len(result["related_queries"]), 0)

    def test_fetch_related_queries_are_trend_topics(self):
        result = self.client.fetch(["floods"])
        for t in result["related_queries"]:
            self.assertIsInstance(t, TrendTopic)

    def test_fetch_same_keyword_same_timeline(self):
        result1 = self.client.fetch(["floods"])
        result2 = self.client.fetch(["floods"])
        vals1 = [p.value for p in result1["timeline"]]
        vals2 = [p.value for p in result2["timeline"]]
        self.assertEqual(vals1, vals2)

    def test_fetch_different_keywords_different_timelines(self):
        result1 = self.client.fetch(["floods"])
        result2 = self.client.fetch(["bitcoin"])
        vals1 = [p.value for p in result1["timeline"]]
        vals2 = [p.value for p in result2["timeline"]]
        self.assertNotEqual(vals1, vals2)

    def test_fetch_empty_keywords_still_works(self):
        result = self.client.fetch([])
        self.assertIn("timeline", result)

    def test_fetch_related_queries_contain_keyword(self):
        result = self.client.fetch(["nairobi"])
        titles = [t.title for t in result["related_queries"]]
        self.assertTrue(any("nairobi" in t.lower() for t in titles))


# ══════════════════════════════════════════════════════════════════════════════
# 6. PyTrendsClient
# ══════════════════════════════════════════════════════════════════════════════

class TestPyTrendsClient(unittest.TestCase):

    def test_check_pytrends_returns_bool(self):
        client = PyTrendsClient()
        self.assertIsInstance(client._available, bool)

    def test_fetch_returns_dict_when_unavailable(self):
        client = PyTrendsClient()
        client._available = False
        result = client.fetch(["floods"])
        self.assertIsInstance(result, dict)
        self.assertEqual(result, {})

    def test_parse_related_empty_dict(self):
        client = PyTrendsClient()
        result = client._parse_related({}, "floods", "topic")
        self.assertEqual(result, [])

    def test_parse_related_missing_keyword(self):
        client = PyTrendsClient()
        result = client._parse_related({"other_keyword": {}}, "floods", "topic")
        self.assertEqual(result, [])


# ══════════════════════════════════════════════════════════════════════════════
# 7. TrendsCollector
# ══════════════════════════════════════════════════════════════════════════════

class TestTrendsCollector(unittest.TestCase):

    def setUp(self):
        self.collector = TrendsCollector()
        # Always use fallback in tests
        self.collector._use_pytrends = False

    def test_returns_trends_result(self):
        result = self.collector.collect(MockSearchQuery())
        self.assertIsInstance(result, TrendsResult)

    def test_collect_by_string_returns_trends_result(self):
        result = self.collector.collect_by_string("floods nairobi")
        self.assertIsInstance(result, TrendsResult)

    def test_collect_query_preserved(self):
        result = self.collector.collect_by_string("floods nairobi")
        self.assertEqual(result.query, "floods nairobi")

    def test_collect_keywords_populated(self):
        result = self.collector.collect_by_string("floods nairobi")
        self.assertIsInstance(result.keywords, list)
        self.assertGreater(len(result.keywords), 0)

    def test_collect_timeline_populated(self):
        result = self.collector.collect_by_string("floods")
        self.assertGreater(len(result.timeline), 0)

    def test_collect_peak_interest_is_int(self):
        result = self.collector.collect_by_string("floods")
        self.assertIsInstance(result.peak_interest, int)

    def test_collect_average_interest_is_float(self):
        result = self.collector.collect_by_string("floods")
        self.assertIsInstance(result.average_interest, float)

    def test_collect_interest_level_is_valid(self):
        result = self.collector.collect_by_string("floods")
        self.assertIn(result.interest_level, [INTEREST_HIGH, INTEREST_MEDIUM, INTEREST_LOW])

    def test_collect_trend_direction_is_valid(self):
        result = self.collector.collect_by_string("floods")
        self.assertIn(result.trend_direction, ["rising", "falling", "stable"])

    def test_collect_source_is_fallback(self):
        result = self.collector.collect_by_string("floods")
        self.assertEqual(result.source_used, SOURCE_FALLBACK)

    def test_collect_with_location(self):
        result = self.collector.collect(MockSearchQueryWithLocation())
        self.assertIsInstance(result, TrendsResult)

    def test_collect_related_queries_is_list(self):
        result = self.collector.collect_by_string("floods")
        self.assertIsInstance(result.related_queries, list)

    def test_collect_fetched_at_populated(self):
        result = self.collector.collect_by_string("floods")
        self.assertGreater(len(result.fetched_at), 0)

    def test_collect_peak_date_is_string(self):
        result = self.collector.collect_by_string("floods")
        self.assertIsInstance(result.peak_date, str)

    def test_collect_short_keyword_works(self):
        result = self.collector.collect_by_string("AI")
        self.assertIsInstance(result, TrendsResult)

    def test_pytrends_fallback_used_when_pytrends_empty(self):
        self.collector._use_pytrends = True
        with patch.object(self.collector._pytrends, "fetch", return_value={}):
            result = self.collector.collect_by_string("floods")
            self.assertEqual(result.source_used, SOURCE_FALLBACK)

    def test_pytrends_used_when_available(self):
        self.collector._use_pytrends = True
        mock_timeline = make_timeline([50, 60, 70])
        with patch.object(self.collector._pytrends, "fetch", return_value={
            "timeline": mock_timeline,
            "related_topics": [],
            "related_queries": [],
        }):
            result = self.collector.collect_by_string("floods")
            self.assertEqual(result.source_used, SOURCE_PYTRENDS)


# ══════════════════════════════════════════════════════════════════════════════
# 8. Flask Blueprint
# ══════════════════════════════════════════════════════════════════════════════

class TestTrendsBlueprintEndpoints(unittest.TestCase):

    def setUp(self):
        self.app = make_test_app()
        self.client = self.app.test_client()

    def test_health_returns_200(self):
        self.assertEqual(self.client.get("/api/trends/health").status_code, 200)

    def test_health_returns_ok_status(self):
        data = self.client.get("/api/trends/health").get_json()
        self.assertEqual(data["status"], "ok")

    def test_health_has_pytrends_field(self):
        data = self.client.get("/api/trends/health").get_json()
        self.assertIn("pytrends_available", data)

    def test_health_has_fallback_field(self):
        data = self.client.get("/api/trends/health").get_json()
        self.assertIn("fallback_available", data)
        self.assertTrue(data["fallback_available"])

    def test_get_missing_query_returns_400(self):
        self.assertEqual(self.client.get("/api/trends").status_code, 400)

    def test_post_missing_query_returns_400(self):
        resp = self.client.post("/api/trends", json={}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    def test_post_empty_query_returns_400(self):
        resp = self.client.post("/api/trends", json={"query": ""}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    @patch("module5_trends.trends_collector._collector")
    def test_get_with_query_returns_200(self, mock_collector):
        mock_collector.collect_by_string.return_value = TrendsResult(
            query="floods", source_used=SOURCE_FALLBACK
        )
        resp = self.client.get("/api/trends?q=floods")
        self.assertEqual(resp.status_code, 200)

    @patch("module5_trends.trends_collector._collector")
    def test_post_with_query_returns_200(self, mock_collector):
        mock_collector.collect_by_string.return_value = TrendsResult(
            query="floods nairobi", source_used=SOURCE_FALLBACK
        )
        resp = self.client.post(
            "/api/trends",
            json={"query": "floods nairobi"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

    @patch("module5_trends.trends_collector._collector")
    def test_response_contains_timeline(self, mock_collector):
        mock_collector.collect_by_string.return_value = TrendsResult(
            query="floods", timeline=make_timeline(), source_used=SOURCE_FALLBACK
        )
        data = self.client.get("/api/trends?q=floods").get_json()
        self.assertIn("timeline", data)

    @patch("module5_trends.trends_collector._collector")
    def test_response_contains_interest_level(self, mock_collector):
        mock_collector.collect_by_string.return_value = TrendsResult(
            query="floods", interest_level=INTEREST_MEDIUM, source_used=SOURCE_FALLBACK
        )
        data = self.client.get("/api/trends?q=floods").get_json()
        self.assertIn("interest_level", data)

    @patch("module5_trends.trends_collector._collector")
    def test_response_contains_trend_direction(self, mock_collector):
        mock_collector.collect_by_string.return_value = TrendsResult(
            query="floods", trend_direction="rising", source_used=SOURCE_FALLBACK
        )
        data = self.client.get("/api/trends?q=floods").get_json()
        self.assertIn("trend_direction", data)

    @patch("module5_trends.trends_collector._collector")
    def test_geo_param_passed(self, mock_collector):
        mock_collector.collect_by_string.return_value = TrendsResult(
            query="floods", source_used=SOURCE_FALLBACK
        )
        resp = self.client.get("/api/trends?q=floods&geo=KE")
        self.assertEqual(resp.status_code, 200)
        mock_collector.collect_by_string.assert_called_with("floods", geo="KE")

    def test_response_is_json(self):
        with patch("module5_trends.trends_collector._collector") as mock_collector:
            mock_collector.collect_by_string.return_value = TrendsResult(query="test")
            resp = self.client.get("/api/trends?q=test")
            self.assertIn("application/json", resp.content_type)


if __name__ == "__main__":
    unittest.main(verbosity=2)