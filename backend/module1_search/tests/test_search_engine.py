"""
test_search_engine.py — Full test suite for Module 1

Run from backend folder:
    python -m unittest module1_search.tests.test_search_engine -v
"""

import sys
import os
import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from module1_search.search_engine import (
    SearchEngine, SearchQuery, QueryType, GeoLocation,
    QueryValidationError, GeocoderError,
    validate_query, classify_query,
    geocode_coordinates, geocode_location, search_bp,
)
from flask import Flask


def make_test_app():
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(search_bp)
    return app


def make_mock_geo(name="Nairobi, Kenya"):
    return GeoLocation(
        display_name=name, lat=-1.286389, lon=36.817223,
        place_type="city", country="Kenya", country_code="KE",
        bounding_box=[-1.444, -1.163, 36.651, 37.104], osm_id=12345,
    )


MOCK_NOMINATIM_RESPONSE = [{
    "place_id": 12345, "osm_id": 98765,
    "lat": "-1.2863888888889", "lon": "36.817222222222",
    "display_name": "Nairobi, Nairobi City County, Kenya",
    "type": "city", "class": "place",
    "boundingbox": ["-1.4440834", "-1.163216", "36.6509587", "37.1041228"],
    "address": {"city": "Nairobi", "country": "Kenya", "country_code": "ke"}
}]


class TestValidateQuery(unittest.TestCase):

    def test_valid_simple_query(self):
        self.assertEqual(validate_query("Nairobi"), "Nairobi")

    def test_strips_whitespace(self):
        self.assertEqual(validate_query("  London  "), "London")

    def test_collapses_internal_whitespace(self):
        self.assertEqual(validate_query("crime   in    Nairobi"), "crime in Nairobi")

    def test_removes_unsafe_characters(self):
        result = validate_query("Nairobi<script>")
        self.assertNotIn("<", result)

    def test_removes_sql_injection_chars(self):
        result = validate_query("query'; DROP TABLE--")
        self.assertNotIn("'", result)

    def test_too_short_raises(self):
        with self.assertRaises(QueryValidationError) as ctx:
            validate_query("x")
        self.assertIn("too short", str(ctx.exception).lower())

    def test_empty_string_raises(self):
        with self.assertRaises(QueryValidationError):
            validate_query("")

    def test_whitespace_only_raises(self):
        with self.assertRaises(QueryValidationError):
            validate_query("   ")

    def test_too_long_raises(self):
        with self.assertRaises(QueryValidationError) as ctx:
            validate_query("a" * 201)
        self.assertIn("too long", str(ctx.exception).lower())

    def test_exactly_max_length_ok(self):
        self.assertEqual(len(validate_query("a" * 200)), 200)

    def test_non_string_raises(self):
        with self.assertRaises(QueryValidationError):
            validate_query(12345)

    def test_none_raises(self):
        with self.assertRaises(QueryValidationError):
            validate_query(None)

    def test_returns_string_type(self):
        self.assertIsInstance(validate_query("London"), str)


class TestClassifyQuery(unittest.TestCase):

    def test_city_name_only(self):
        q_type, loc, topic = classify_query("Nairobi")
        self.assertEqual(q_type, QueryType.LOCATION)

    def test_plain_topic(self):
        q_type, loc, topic = classify_query("climate change")
        self.assertEqual(q_type, QueryType.TOPIC)
        self.assertEqual(topic, "climate change")

    def test_crime_in_nairobi(self):
        q_type, loc, topic = classify_query("crime in Nairobi")
        self.assertEqual(q_type, QueryType.MIXED)
        self.assertEqual(topic, "crime")
        self.assertEqual(loc, "Nairobi")

    def test_startups_near_london(self):
        q_type, loc, topic = classify_query("startups near London")
        self.assertEqual(q_type, QueryType.MIXED)
        self.assertEqual(topic.lower(), "startups")

    def test_decimal_coords(self):
        q_type, _, _ = classify_query("-1.286, 36.817")
        self.assertEqual(q_type, QueryType.COORDS)

    def test_floods_near_paris(self):
        q_type, loc, topic = classify_query("floods near Paris")
        self.assertEqual(q_type, QueryType.MIXED)

    def test_always_returns_tuple_of_three(self):
        result = classify_query("anything")
        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 3)

    def test_query_type_is_enum(self):
        q_type, _, _ = classify_query("London")
        self.assertIsInstance(q_type, QueryType)


class TestGeoLocation(unittest.TestCase):

    def setUp(self):
        self.geo = make_mock_geo()

    def test_to_dict_has_required_keys(self):
        d = self.geo.to_dict()
        for key in ["display_name", "lat", "lon", "place_type", "country", "country_code"]:
            self.assertIn(key, d)

    def test_lat_lon_are_float(self):
        self.assertIsInstance(self.geo.lat, float)
        self.assertIsInstance(self.geo.lon, float)


class TestGeocodeCoordinates(unittest.TestCase):

    def test_valid_decimal_coords(self):
        geo = geocode_coordinates("51.5074, -0.1278")
        self.assertIsNotNone(geo)
        self.assertAlmostEqual(geo.lat, 51.5074, places=3)

    def test_negative_lat_lon(self):
        geo = geocode_coordinates("-1.286, 36.817")
        self.assertAlmostEqual(geo.lat, -1.286, places=2)

    def test_place_type_is_coordinates(self):
        geo = geocode_coordinates("10.0, 20.0")
        self.assertEqual(geo.place_type, "coordinates")

    def test_invalid_string_returns_none(self):
        self.assertIsNone(geocode_coordinates("not a coordinate"))

    def test_empty_string_returns_none(self):
        self.assertIsNone(geocode_coordinates(""))


class TestGeocodeLocation(unittest.TestCase):

    @patch("module1_search.search_engine.requests.get")
    def test_successful_geocode(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NOMINATIM_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        geo = geocode_location("Nairobi")
        self.assertIsNotNone(geo)
        self.assertEqual(geo.country, "Kenya")

    @patch("module1_search.search_engine.requests.get")
    def test_empty_results_returns_none(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = []
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        self.assertIsNone(geocode_location("xyznonexistent"))

    @patch("module1_search.search_engine.requests.get")
    def test_timeout_returns_none(self, mock_get):
        import requests as req_lib
        mock_get.side_effect = req_lib.exceptions.Timeout()
        self.assertIsNone(geocode_location("Nairobi"))

    @patch("module1_search.search_engine.requests.get")
    def test_connection_error_returns_none(self, mock_get):
        import requests as req_lib
        mock_get.side_effect = req_lib.exceptions.ConnectionError()
        self.assertIsNone(geocode_location("Nairobi"))


class TestSearchQuery(unittest.TestCase):

    def _make_sq(self, **kwargs):
        defaults = dict(raw_query="test", clean_query="test", query_type=QueryType.TOPIC)
        defaults.update(kwargs)
        return SearchQuery(**defaults)

    def test_auto_generates_query_id(self):
        sq = self._make_sq()
        self.assertGreater(len(sq.query_id), 0)

    def test_query_id_is_12_chars(self):
        sq = self._make_sq()
        self.assertEqual(len(sq.query_id), 12)

    def test_auto_generates_timestamp(self):
        sq = self._make_sq()
        datetime.fromisoformat(sq.timestamp.replace("Z", "+00:00"))

    def test_to_dict_contains_expected_keys(self):
        sq = self._make_sq()
        d = sq.to_dict()
        for key in ["raw_query", "clean_query", "query_type", "query_id", "timestamp"]:
            self.assertIn(key, d)

    def test_to_dict_query_type_is_string(self):
        sq = self._make_sq(query_type=QueryType.LOCATION)
        self.assertEqual(sq.to_dict()["query_type"], "location")

    def test_search_terms_with_location_and_topic(self):
        geo = make_mock_geo("Nairobi, Kenya")
        sq = self._make_sq(query_type=QueryType.MIXED, topic="crime", location=geo)
        self.assertIn("crime", sq.search_terms)
        self.assertIn("Nairobi", sq.search_terms)

    def test_two_queries_have_different_ids(self):
        sq1 = self._make_sq(raw_query="q1", clean_query="q1")
        sq2 = self._make_sq(raw_query="q2", clean_query="q2")
        self.assertNotEqual(sq1.query_id, sq2.query_id)

    def test_default_geocoded_is_false(self):
        self.assertFalse(self._make_sq().geocoded)

    def test_default_error_is_none(self):
        self.assertIsNone(self._make_sq().error)


class TestSearchEngineOffline(unittest.TestCase):

    def setUp(self):
        self.engine = SearchEngine(geocode=False)

    def test_returns_search_query_object(self):
        self.assertIsInstance(self.engine.process("climate change"), SearchQuery)

    def test_topic_query(self):
        sq = self.engine.process("climate change")
        self.assertEqual(sq.query_type, QueryType.TOPIC)

    def test_location_query_not_geocoded(self):
        sq = self.engine.process("Nairobi")
        self.assertEqual(sq.query_type, QueryType.LOCATION)
        self.assertFalse(sq.geocoded)

    def test_mixed_query(self):
        sq = self.engine.process("crime in Nairobi")
        self.assertEqual(sq.query_type, QueryType.MIXED)
        self.assertEqual(sq.topic, "crime")

    def test_coords_query(self):
        sq = self.engine.process("51.5, -0.12")
        self.assertEqual(sq.query_type, QueryType.COORDS)

    def test_keywords_extracted(self):
        sq = self.engine.process("tech startups in Silicon Valley")
        self.assertIn("tech", sq.keywords)
        self.assertNotIn("in", sq.keywords)

    def test_validation_error_stored(self):
        sq = self.engine.process("x")
        self.assertIsNotNone(sq.error)

    def test_process_many_returns_list(self):
        results = self.engine.process_many(["London", "Paris", "Tokyo"])
        self.assertEqual(len(results), 3)

    def test_raw_query_preserved(self):
        sq = self.engine.process("  Crime in NAIROBI  ")
        self.assertEqual(sq.raw_query, "  Crime in NAIROBI  ")

    def test_timestamp_is_iso_format(self):
        sq = self.engine.process("London")
        datetime.fromisoformat(sq.timestamp.replace("Z", "+00:00"))


class TestSearchEngineWithMockedGeocode(unittest.TestCase):

    def setUp(self):
        self.engine = SearchEngine(geocode=True)
        self.mock_geo = make_mock_geo()

    @patch("module1_search.search_engine.geocode_location")
    def test_location_query_geocoded(self, mock_geocode):
        mock_geocode.return_value = self.mock_geo
        sq = self.engine.process("Nairobi")
        self.assertTrue(sq.geocoded)
        self.assertAlmostEqual(sq.lat, -1.286389, places=4)

    @patch("module1_search.search_engine.geocode_location")
    def test_mixed_query_geocoded(self, mock_geocode):
        mock_geocode.return_value = self.mock_geo
        sq = self.engine.process("crime in Nairobi")
        self.assertTrue(sq.geocoded)
        self.assertEqual(sq.topic, "crime")

    @patch("module1_search.search_engine.geocode_location")
    def test_geocode_failure_graceful(self, mock_geocode):
        mock_geocode.return_value = None
        sq = self.engine.process("Nairobi")
        self.assertFalse(sq.geocoded)

    def test_coords_geocoded_without_network(self):
        sq = self.engine.process("51.5074, -0.1278")
        self.assertTrue(sq.geocoded)
        self.assertAlmostEqual(sq.lat, 51.5074, places=3)


class TestSearchBlueprint(unittest.TestCase):

    def setUp(self):
        self.app = make_test_app()
        self.client = self.app.test_client()

    def test_health_endpoint(self):
        resp = self.client.get("/api/search/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["status"], "ok")

    def test_get_missing_query_returns_400(self):
        self.assertEqual(self.client.get("/api/search").status_code, 400)

    def test_post_missing_query_returns_400(self):
        resp = self.client.post("/api/search", json={}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    def test_classify_location(self):
        resp = self.client.post("/api/search/classify", json={"query": "Nairobi"}, content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["query_type"], "location")

    def test_classify_topic(self):
        resp = self.client.post("/api/search/classify", json={"query": "cryptocurrency news"}, content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["query_type"], "topic")

    def test_classify_mixed(self):
        resp = self.client.post("/api/search/classify", json={"query": "floods near Paris"}, content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["query_type"], "mixed")

    def test_classify_returns_keywords(self):
        resp = self.client.post("/api/search/classify", json={"query": "tech startups Silicon Valley"}, content_type="application/json")
        self.assertIsInstance(resp.get_json()["keywords"], list)

    def test_classify_missing_query_returns_400(self):
        resp = self.client.post("/api/search/classify", json={}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    def test_classify_too_short_returns_400(self):
        resp = self.client.post("/api/search/classify", json={"query": "x"}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)


class TestExtractKeywords(unittest.TestCase):

    def test_removes_stopwords(self):
        kw = SearchEngine._extract_keywords("what is the weather in London")
        self.assertNotIn("in", kw)
        self.assertNotIn("the", kw)

    def test_keeps_meaningful_words(self):
        kw = SearchEngine._extract_keywords("climate change London")
        self.assertIn("climate", kw)
        self.assertIn("change", kw)

    def test_no_duplicates(self):
        kw = SearchEngine._extract_keywords("london london london")
        self.assertEqual(kw.count("london"), 1)

    def test_empty_query_returns_empty_list(self):
        self.assertEqual(SearchEngine._extract_keywords(""), [])

    def test_returns_list(self):
        self.assertIsInstance(SearchEngine._extract_keywords("climate change"), list)


class TestConfig(unittest.TestCase):

    def test_config_imports(self):
        from config import config
        self.assertIsNotNone(config)

    def test_validate_keys_returns_dict(self):
        from config import config
        self.assertIsInstance(config.validate_required_keys(), dict)

    def test_query_limits_are_positive(self):
        from config import config
        self.assertGreater(config.QUERY_MIN_LENGTH, 0)
        self.assertGreater(config.QUERY_MAX_LENGTH, config.QUERY_MIN_LENGTH)


class TestQueryTypeEnum(unittest.TestCase):

    def test_all_values_exist(self):
        self.assertEqual(QueryType.LOCATION.value, "location")
        self.assertEqual(QueryType.TOPIC.value, "topic")
        self.assertEqual(QueryType.MIXED.value, "mixed")
        self.assertEqual(QueryType.COORDS.value, "coords")

    def test_is_str_enum(self):
        self.assertIsInstance(QueryType.LOCATION, str)


if __name__ == "__main__":
    unittest.main(verbosity=2)