"""
test_maps_collector.py — Full test suite for Module 4

Run from backend folder:
    python -m unittest module4_maps.tests.test_maps_collector -v
"""

import sys
import os
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from module4_maps.maps_collector import (
    MapsCollector,
    Place,
    MapsResult,
    GooglePlacesClient,
    OSMClient,
    _make_place_id,
    _haversine_km,
    _clean_place_type,
    maps_bp,
    SOURCE_GOOGLE,
    SOURCE_OSM,
)
from flask import Flask


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_test_app():
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(maps_bp)
    return app


def make_place(**kwargs):
    defaults = dict(
        place_id="abc123def456",
        name="Nairobi Hospital",
        address="Argwings Kodhek Rd, Nairobi",
        lat=-1.2921,
        lon=36.8219,
        place_type="hospital",
        source=SOURCE_OSM,
        rating=4.2,
        review_count=150,
        distance_km=1.2,
    )
    defaults.update(kwargs)
    return Place(**defaults)


MOCK_GOOGLE_RESPONSE = {
    "status": "OK",
    "results": [
        {
            "place_id": "ChIJgTwKgJcRLxgRhp4BNgMtbME",
            "name": "Nairobi Hospital",
            "vicinity": "Argwings Kodhek Rd, Nairobi",
            "geometry": {"location": {"lat": -1.2921, "lng": 36.8219}},
            "types": ["hospital", "health", "point_of_interest", "establishment"],
            "rating": 4.2,
            "user_ratings_total": 150,
            "opening_hours": {"open_now": True},
        },
        {
            "place_id": "ChIJabc456",
            "name": "Aga Khan Hospital",
            "vicinity": "3rd Parklands Ave, Nairobi",
            "geometry": {"location": {"lat": -1.2634, "lng": 36.8172}},
            "types": ["hospital", "health", "point_of_interest"],
            "rating": 4.5,
            "user_ratings_total": 320,
            "opening_hours": {"open_now": True},
        },
    ]
}

MOCK_OVERPASS_RESPONSE = {
    "elements": [
        {
            "type": "node",
            "id": 12345678,
            "lat": -1.2921,
            "lon": 36.8219,
            "tags": {
                "name": "Nairobi Hospital",
                "amenity": "hospital",
                "phone": "+254 20 2845000",
                "website": "https://nairobihospital.org",
                "addr:street": "Argwings Kodhek Rd",
                "addr:city": "Nairobi",
            }
        },
        {
            "type": "way",
            "id": 87654321,
            "center": {"lat": -1.2634, "lon": 36.8172},
            "tags": {
                "name": "Aga Khan Hospital",
                "amenity": "hospital",
                "addr:street": "3rd Parklands Ave",
            }
        }
    ]
}

MOCK_NOMINATIM_RESPONSE = [
    {
        "osm_id": "12345",
        "display_name": "Nairobi, Nairobi City County, Kenya",
        "lat": "-1.2863889",
        "lon": "36.8172449",
        "type": "city",
        "address": {
            "road": "",
            "city": "Nairobi",
            "country": "Kenya",
        }
    }
]


class MockSearchQuery:
    clean_query = "hospitals in Nairobi"
    topic = "hospitals"
    lat = -1.2863889
    lon = 36.8172449

    class location:
        display_name = "Nairobi, Kenya"


class MockSearchQueryNoLocation:
    clean_query = "tech companies"
    topic = "tech companies"
    lat = None
    lon = None
    location = None


# ══════════════════════════════════════════════════════════════════════════════
# 1. Helper functions
# ══════════════════════════════════════════════════════════════════════════════

class TestHelpers(unittest.TestCase):

    def test_make_place_id_returns_string(self):
        self.assertIsInstance(_make_place_id("google", "ChIJabc"), str)

    def test_make_place_id_returns_12_chars(self):
        self.assertEqual(len(_make_place_id("google", "ChIJabc")), 12)

    def test_make_place_id_consistent(self):
        self.assertEqual(
            _make_place_id("osm", "12345"),
            _make_place_id("osm", "12345")
        )

    def test_make_place_id_different_sources(self):
        self.assertNotEqual(
            _make_place_id("google", "123"),
            _make_place_id("osm", "123")
        )

    def test_haversine_same_point_is_zero(self):
        self.assertEqual(_haversine_km(-1.286, 36.817, -1.286, 36.817), 0.0)

    def test_haversine_london_paris(self):
        dist = _haversine_km(51.5074, -0.1278, 48.8566, 2.3522)
        self.assertGreater(dist, 300)
        self.assertLess(dist, 400)

    def test_haversine_returns_float(self):
        self.assertIsInstance(_haversine_km(0, 0, 1, 1), float)

    def test_haversine_always_positive(self):
        self.assertGreaterEqual(_haversine_km(-1.286, 36.817, -1.300, 36.900), 0)

    def test_clean_place_type_skips_generic(self):
        result = _clean_place_type(["point_of_interest", "hospital", "establishment"])
        self.assertEqual(result, "hospital")

    def test_clean_place_type_replaces_underscores(self):
        result = _clean_place_type(["grocery_store"])
        self.assertEqual(result, "grocery store")

    def test_clean_place_type_empty_list(self):
        result = _clean_place_type([])
        self.assertEqual(result, "place")

    def test_clean_place_type_all_generic(self):
        result = _clean_place_type(["point_of_interest", "establishment"])
        self.assertIsInstance(result, str)


# ══════════════════════════════════════════════════════════════════════════════
# 2. Place dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestPlace(unittest.TestCase):

    def setUp(self):
        self.place = make_place()

    def test_to_dict_returns_dict(self):
        self.assertIsInstance(self.place.to_dict(), dict)

    def test_to_dict_has_required_keys(self):
        d = self.place.to_dict()
        for key in ["place_id", "name", "address", "lat", "lon", "place_type", "source"]:
            self.assertIn(key, d)

    def test_lat_lon_are_float(self):
        self.assertIsInstance(self.place.lat, float)
        self.assertIsInstance(self.place.lon, float)

    def test_default_phone_empty(self):
        self.assertEqual(self.place.phone, "")

    def test_default_website_empty(self):
        self.assertEqual(self.place.website, "")

    def test_name_is_string(self):
        self.assertIsInstance(self.place.name, str)


# ══════════════════════════════════════════════════════════════════════════════
# 3. MapsResult dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestMapsResult(unittest.TestCase):

    def test_auto_generates_fetched_at(self):
        result = MapsResult(query="test")
        self.assertGreater(len(result.fetched_at), 0)

    def test_to_dict_has_required_keys(self):
        result = MapsResult(query="test")
        d = result.to_dict()
        for key in ["query", "places", "total_places", "center_lat",
                    "center_lon", "source_used", "fetched_at", "error"]:
            self.assertIn(key, d)

    def test_places_serialized_as_dicts(self):
        result = MapsResult(query="test", places=[make_place()])
        d = result.to_dict()
        self.assertIsInstance(d["places"][0], dict)

    def test_default_error_is_none(self):
        self.assertIsNone(MapsResult(query="test").error)

    def test_default_places_empty(self):
        self.assertEqual(MapsResult(query="test").places, [])


# ══════════════════════════════════════════════════════════════════════════════
# 4. GooglePlacesClient
# ══════════════════════════════════════════════════════════════════════════════

class TestGooglePlacesClient(unittest.TestCase):

    def setUp(self):
        self.client = GooglePlacesClient(api_key="fake_key")

    def test_parse_places_returns_list(self):
        places = self.client._parse_places(MOCK_GOOGLE_RESPONSE, -1.286, 36.817, SOURCE_GOOGLE)
        self.assertIsInstance(places, list)

    def test_parse_places_correct_count(self):
        places = self.client._parse_places(MOCK_GOOGLE_RESPONSE, -1.286, 36.817, SOURCE_GOOGLE)
        self.assertEqual(len(places), 2)

    def test_parse_places_returns_place_objects(self):
        places = self.client._parse_places(MOCK_GOOGLE_RESPONSE, -1.286, 36.817, SOURCE_GOOGLE)
        for p in places:
            self.assertIsInstance(p, Place)

    def test_parse_places_extracts_name(self):
        places = self.client._parse_places(MOCK_GOOGLE_RESPONSE, -1.286, 36.817, SOURCE_GOOGLE)
        names = [p.name for p in places]
        self.assertIn("Nairobi Hospital", names)

    def test_parse_places_source_is_google(self):
        places = self.client._parse_places(MOCK_GOOGLE_RESPONSE, -1.286, 36.817, SOURCE_GOOGLE)
        for p in places:
            self.assertEqual(p.source, SOURCE_GOOGLE)

    def test_parse_places_extracts_rating(self):
        places = self.client._parse_places(MOCK_GOOGLE_RESPONSE, -1.286, 36.817, SOURCE_GOOGLE)
        ratings = [p.rating for p in places]
        self.assertIn(4.2, ratings)

    def test_parse_places_calculates_distance(self):
        places = self.client._parse_places(MOCK_GOOGLE_RESPONSE, -1.286, 36.817, SOURCE_GOOGLE)
        for p in places:
            self.assertGreaterEqual(p.distance_km, 0.0)

    def test_parse_places_empty_response(self):
        places = self.client._parse_places({"results": []}, -1.286, 36.817, SOURCE_GOOGLE)
        self.assertEqual(places, [])

    def test_parse_places_type_cleaned(self):
        places = self.client._parse_places(MOCK_GOOGLE_RESPONSE, -1.286, 36.817, SOURCE_GOOGLE)
        for p in places:
            self.assertNotIn("point_of_interest", p.place_type)

    @patch("module4_maps.maps_collector.requests.Session.get")
    def test_nearby_search_returns_list(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_GOOGLE_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        places = self.client.nearby_search(-1.286, 36.817, keyword="hospital")
        self.assertIsInstance(places, list)

    @patch("module4_maps.maps_collector.requests.Session.get")
    def test_nearby_search_timeout_returns_empty(self, mock_get):
        import requests as req_lib
        mock_get.side_effect = req_lib.exceptions.Timeout()
        places = self.client.nearby_search(-1.286, 36.817)
        self.assertEqual(places, [])

    @patch("module4_maps.maps_collector.requests.Session.get")
    def test_text_search_returns_list(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_GOOGLE_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        places = self.client.text_search("hospitals in Nairobi")
        self.assertIsInstance(places, list)


# ══════════════════════════════════════════════════════════════════════════════
# 5. OSMClient
# ══════════════════════════════════════════════════════════════════════════════

class TestOSMClient(unittest.TestCase):

    def setUp(self):
        self.client = OSMClient()

    def test_parse_overpass_returns_list(self):
        places = self.client._parse_overpass(MOCK_OVERPASS_RESPONSE, -1.286, 36.817)
        self.assertIsInstance(places, list)

    def test_parse_overpass_correct_count(self):
        places = self.client._parse_overpass(MOCK_OVERPASS_RESPONSE, -1.286, 36.817)
        self.assertEqual(len(places), 2)

    def test_parse_overpass_returns_place_objects(self):
        places = self.client._parse_overpass(MOCK_OVERPASS_RESPONSE, -1.286, 36.817)
        for p in places:
            self.assertIsInstance(p, Place)

    def test_parse_overpass_extracts_name(self):
        places = self.client._parse_overpass(MOCK_OVERPASS_RESPONSE, -1.286, 36.817)
        names = [p.name for p in places]
        self.assertIn("Nairobi Hospital", names)

    def test_parse_overpass_source_is_osm(self):
        places = self.client._parse_overpass(MOCK_OVERPASS_RESPONSE, -1.286, 36.817)
        for p in places:
            self.assertEqual(p.source, SOURCE_OSM)

    def test_parse_overpass_extracts_phone(self):
        places = self.client._parse_overpass(MOCK_OVERPASS_RESPONSE, -1.286, 36.817)
        phones = [p.phone for p in places]
        self.assertIn("+254 20 2845000", phones)

    def test_parse_overpass_extracts_website(self):
        places = self.client._parse_overpass(MOCK_OVERPASS_RESPONSE, -1.286, 36.817)
        websites = [p.website for p in places]
        self.assertIn("https://nairobihospital.org", websites)

    def test_parse_overpass_handles_way_with_center(self):
        places = self.client._parse_overpass(MOCK_OVERPASS_RESPONSE, -1.286, 36.817)
        names = [p.name for p in places]
        self.assertIn("Aga Khan Hospital", names)

    def test_parse_overpass_skips_nameless_elements(self):
        data = {"elements": [{"type": "node", "id": 1, "lat": -1.0, "lon": 36.0, "tags": {}}]}
        places = self.client._parse_overpass(data, -1.0, 36.0)
        self.assertEqual(places, [])

    def test_parse_overpass_empty_response(self):
        places = self.client._parse_overpass({"elements": []}, -1.286, 36.817)
        self.assertEqual(places, [])

    def test_parse_overpass_distance_calculated(self):
        places = self.client._parse_overpass(MOCK_OVERPASS_RESPONSE, -1.286, 36.817)
        for p in places:
            self.assertGreaterEqual(p.distance_km, 0.0)

    @patch("module4_maps.maps_collector.requests.get")
    def test_geocode_returns_tuple(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NOMINATIM_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.client._geocode("Nairobi")
        self.assertIsNotNone(result)
        self.assertIsInstance(result, tuple)
        self.assertEqual(len(result), 2)

    @patch("module4_maps.maps_collector.requests.get")
    def test_geocode_empty_results_returns_none(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = []
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.client._geocode("xyznonexistent")
        self.assertIsNone(result)

    @patch("module4_maps.maps_collector.requests.get")
    def test_nominatim_search_returns_list(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NOMINATIM_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        places = self.client._nominatim_search("Nairobi", 10)
        self.assertIsInstance(places, list)

    @patch("module4_maps.maps_collector.requests.post")
    def test_overpass_timeout_returns_empty(self, mock_post):
        import requests as req_lib
        mock_post.side_effect = req_lib.exceptions.Timeout()
        places = self.client._overpass_query("hospital", -1.286, 36.817, 5000, 10)
        self.assertEqual(places, [])

    @patch("module4_maps.maps_collector.requests.post")
    def test_overpass_connection_error_returns_empty(self, mock_post):
        import requests as req_lib
        mock_post.side_effect = req_lib.exceptions.ConnectionError()
        places = self.client._overpass_query("hospital", -1.286, 36.817, 5000, 10)
        self.assertEqual(places, [])


# ══════════════════════════════════════════════════════════════════════════════
# 6. MapsCollector
# ══════════════════════════════════════════════════════════════════════════════

class TestMapsCollector(unittest.TestCase):

    def setUp(self):
        self.collector = MapsCollector(google_api_key="")

    def test_returns_maps_result(self):
        with patch.object(self.collector._osm, "search_places", return_value=[]):
            result = self.collector.collect(MockSearchQuery())
            self.assertIsInstance(result, MapsResult)

    def test_collect_by_string_returns_maps_result(self):
        with patch.object(self.collector._osm, "search_places", return_value=[]):
            result = self.collector.collect_by_string("hospitals Nairobi")
            self.assertIsInstance(result, MapsResult)

    def test_collect_query_preserved(self):
        with patch.object(self.collector._osm, "search_places", return_value=[]):
            result = self.collector.collect_by_string("hospitals Nairobi")
            self.assertIn("hospitals", result.query)

    def test_places_returned(self):
        places = [make_place(), make_place(place_id="id2", name="Clinic", lat=-1.30, lon=36.82)]
        with patch.object(self.collector._osm, "search_places", return_value=places):
            result = self.collector.collect_by_string("hospitals")
            self.assertEqual(len(result.places), 2)

    def test_source_is_osm_without_google_key(self):
        with patch.object(self.collector._osm, "search_places", return_value=[]):
            result = self.collector.collect_by_string("hospitals")
            self.assertEqual(result.source_used, SOURCE_OSM)

    def test_places_sorted_by_distance(self):
        places = [
            make_place(distance_km=5.0),
            make_place(place_id="id2", name="Clinic", lat=-1.30, lon=36.82, distance_km=1.0),
        ]
        with patch.object(self.collector._osm, "search_places", return_value=places):
            result = self.collector.collect_by_string("hospitals")
            distances = [p.distance_km for p in result.places]
            self.assertEqual(distances, sorted(distances))

    def test_total_places_matches_list_length(self):
        places = [make_place()]
        with patch.object(self.collector._osm, "search_places", return_value=places):
            result = self.collector.collect_by_string("hospitals")
            self.assertEqual(result.total_places, len(result.places))

    def test_google_enabled_when_key_provided(self):
        collector = MapsCollector(google_api_key="fake_key_123")
        self.assertTrue(collector._google_enabled)

    def test_google_disabled_when_no_key(self):
        self.assertFalse(self.collector._google_enabled)

    def test_collect_with_google(self):
        collector = MapsCollector(google_api_key="fake_key")
        places = [make_place(source=SOURCE_GOOGLE)]
        with patch.object(collector._google, "nearby_search", return_value=places):
            result = collector.collect(MockSearchQuery())
            self.assertEqual(result.source_used, SOURCE_GOOGLE)

    def test_google_falls_back_to_osm_on_empty(self):
        collector = MapsCollector(google_api_key="fake_key")
        with patch.object(collector._google, "nearby_search", return_value=[]):
            with patch.object(collector._osm, "search_places", return_value=[]):
                result = collector.collect(MockSearchQuery())
                self.assertEqual(result.source_used, SOURCE_OSM)

    def test_osm_error_returns_error_result(self):
        with patch.object(self.collector._osm, "search_places", side_effect=Exception("fail")):
            result = self.collector.collect_by_string("hospitals")
            self.assertIsInstance(result, MapsResult)

    def test_collect_no_location_query(self):
        with patch.object(self.collector._osm, "search_places", return_value=[]):
            result = self.collector.collect(MockSearchQueryNoLocation())
            self.assertIsInstance(result, MapsResult)


# ══════════════════════════════════════════════════════════════════════════════
# 7. Flask Blueprint
# ══════════════════════════════════════════════════════════════════════════════

class TestMapsBlueprintEndpoints(unittest.TestCase):

    def setUp(self):
        self.app = make_test_app()
        self.client = self.app.test_client()

    def test_health_returns_200(self):
        self.assertEqual(self.client.get("/api/maps/health").status_code, 200)

    def test_health_returns_ok_status(self):
        data = self.client.get("/api/maps/health").get_json()
        self.assertEqual(data["status"], "ok")

    def test_health_has_google_field(self):
        data = self.client.get("/api/maps/health").get_json()
        self.assertIn("google_places_configured", data)

    def test_health_has_osm_fallback_field(self):
        data = self.client.get("/api/maps/health").get_json()
        self.assertIn("osm_fallback", data)
        self.assertTrue(data["osm_fallback"])

    def test_get_missing_query_returns_400(self):
        self.assertEqual(self.client.get("/api/maps").status_code, 400)

    def test_post_missing_query_returns_400(self):
        resp = self.client.post("/api/maps", json={}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    def test_post_empty_query_returns_400(self):
        resp = self.client.post("/api/maps", json={"query": ""}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    @patch("module4_maps.maps_collector._collector")
    def test_get_with_query_returns_200(self, mock_collector):
        mock_collector.collect_by_string.return_value = MapsResult(
            query="hospitals", places=[], source_used=SOURCE_OSM
        )
        resp = self.client.get("/api/maps?q=hospitals+nairobi")
        self.assertEqual(resp.status_code, 200)

    @patch("module4_maps.maps_collector._collector")
    def test_post_with_query_returns_200(self, mock_collector):
        mock_collector.collect_by_string.return_value = MapsResult(
            query="hospitals nairobi", source_used=SOURCE_OSM
        )
        resp = self.client.post(
            "/api/maps",
            json={"query": "hospitals nairobi"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

    @patch("module4_maps.maps_collector._collector")
    def test_response_contains_places_key(self, mock_collector):
        mock_collector.collect_by_string.return_value = MapsResult(
            query="test", places=[make_place()], source_used=SOURCE_OSM
        )
        data = self.client.get("/api/maps?q=test").get_json()
        self.assertIn("places", data)

    @patch("module4_maps.maps_collector._collector")
    def test_response_contains_source_used(self, mock_collector):
        mock_collector.collect_by_string.return_value = MapsResult(
            query="test", source_used=SOURCE_OSM
        )
        data = self.client.get("/api/maps?q=test").get_json()
        self.assertIn("source_used", data)

    def test_response_is_json(self):
        with patch("module4_maps.maps_collector._collector") as mock_collector:
            mock_collector.collect_by_string.return_value = MapsResult(query="test")
            resp = self.client.get("/api/maps?q=test")
            self.assertIn("application/json", resp.content_type)


if __name__ == "__main__":
    unittest.main(verbosity=2)