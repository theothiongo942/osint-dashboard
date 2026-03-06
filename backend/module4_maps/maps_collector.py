"""
module4_maps/maps_collector.py
Module 4 — Maps Collector

Responsibilities:
  - Accept a SearchQuery from Module 1
  - Fetch nearby places from Google Places API if key configured
  - Fallback to OpenStreetMap Nominatim + Overpass API (free, no key needed)
  - Return structured MapsResult with list of Place objects
  - Expose a Flask Blueprint at /api/maps
"""

from __future__ import annotations

import logging
import hashlib
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode

import requests
from flask import Blueprint, jsonify, request

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import config

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────

GOOGLE_PLACES_URL = "https://maps.googleapis.com/maps/api/place"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
NOMINATIM_URL = "https://nominatim.openstreetmap.org"

SOURCE_GOOGLE = "google_places"
SOURCE_OSM = "openstreetmap"


# ── Dataclasses ───────────────────────────────────────────────────────────────

@dataclass
class Place:
    """A single place or point of interest."""
    place_id: str
    name: str
    address: str
    lat: float
    lon: float
    place_type: str
    source: str
    rating: float = 0.0
    review_count: int = 0
    phone: str = ""
    website: str = ""
    opening_hours: str = ""
    distance_km: float = 0.0

    def to_dict(self):
        return asdict(self)


@dataclass
class MapsResult:
    """Full result returned by the MapsCollector."""
    query: str
    places: list = field(default_factory=list)
    total_places: int = 0
    center_lat: Optional[float] = None
    center_lon: Optional[float] = None
    source_used: str = ""
    fetched_at: str = ""
    error: Optional[str] = None

    def __post_init__(self):
        if not self.fetched_at:
            self.fetched_at = datetime.now(timezone.utc).isoformat()

    def to_dict(self):
        return {
            "query": self.query,
            "places": [
                p.to_dict() if isinstance(p, Place) else p
                for p in self.places
            ],
            "total_places": self.total_places,
            "center_lat": self.center_lat,
            "center_lon": self.center_lon,
            "source_used": self.source_used,
            "fetched_at": self.fetched_at,
            "error": self.error,
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_place_id(source: str, raw_id: str) -> str:
    raw = f"{source}{raw_id}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance in km between two lat/lon points."""
    import math
    R = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (math.sin(d_lat / 2) ** 2 +
         math.cos(math.radians(lat1)) *
         math.cos(math.radians(lat2)) *
         math.sin(d_lon / 2) ** 2)
    return round(R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 3)


def _clean_place_type(raw_types: list) -> str:
    """Extract a human-readable place type from a list of Google/OSM type tags."""
    skip = {"point_of_interest", "establishment", "political", "locality"}
    for t in raw_types:
        if t not in skip:
            return t.replace("_", " ")
    return raw_types[0].replace("_", " ") if raw_types else "place"


# ── Google Places Client ──────────────────────────────────────────────────────

class GooglePlacesClient:
    """
    Wraps the Google Places API (Nearby Search + Text Search).
    Requires GOOGLE_MAPS_API_KEY.
    """

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.session = requests.Session()

    def nearby_search(
        self,
        lat: float,
        lon: float,
        keyword: str = "",
        radius_m: int = 5000,
        max_results: int = 20,
    ) -> list[Place]:
        params = {
            "location": f"{lat},{lon}",
            "radius": radius_m,
            "key": self.api_key,
        }
        if keyword:
            params["keyword"] = keyword

        url = f"{GOOGLE_PLACES_URL}/nearbysearch/json?{urlencode(params)}"
        try:
            resp = self.session.get(url, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            return self._parse_places(data, lat, lon, SOURCE_GOOGLE)[:max_results]
        except requests.exceptions.Timeout:
            logger.warning("Google Places nearby search timed out")
            return []
        except requests.exceptions.ConnectionError:
            logger.warning("Google Places connection error")
            return []
        except Exception as exc:
            logger.warning("Google Places error: %s", exc)
            return []

    def text_search(
        self,
        query: str,
        lat: float = 0.0,
        lon: float = 0.0,
        max_results: int = 20,
    ) -> list[Place]:
        params = {"query": query, "key": self.api_key}
        if lat and lon:
            params["location"] = f"{lat},{lon}"

        url = f"{GOOGLE_PLACES_URL}/textsearch/json?{urlencode(params)}"
        try:
            resp = self.session.get(url, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            return self._parse_places(data, lat, lon, SOURCE_GOOGLE)[:max_results]
        except requests.exceptions.Timeout:
            logger.warning("Google Places text search timed out")
            return []
        except Exception as exc:
            logger.warning("Google Places text search error: %s", exc)
            return []

    def _parse_places(
        self,
        data: dict,
        center_lat: float,
        center_lon: float,
        source: str,
    ) -> list[Place]:
        places = []
        for item in data.get("results", []):
            geometry = item.get("geometry", {}).get("location", {})
            lat = float(geometry.get("lat", 0))
            lon = float(geometry.get("lng", 0))
            raw_types = item.get("types", ["place"])
            place_type = _clean_place_type(raw_types)
            raw_id = item.get("place_id", "")

            distance = 0.0
            if center_lat and center_lon and lat and lon:
                distance = _haversine_km(center_lat, center_lon, lat, lon)

            hours_info = item.get("opening_hours", {})
            opening = "Open now" if hours_info.get("open_now") else ""

            places.append(Place(
                place_id=_make_place_id(source, raw_id),
                name=item.get("name", ""),
                address=item.get("vicinity", item.get("formatted_address", "")),
                lat=lat,
                lon=lon,
                place_type=place_type,
                source=source,
                rating=float(item.get("rating", 0.0)),
                review_count=int(item.get("user_ratings_total", 0)),
                opening_hours=opening,
                distance_km=distance,
            ))
        return places


# ── OpenStreetMap / Overpass Client ───────────────────────────────────────────

class OSMClient:
    """
    Free maps client using Nominatim (search) and Overpass API (POI lookup).
    No API key required.
    """

    def search_places(
        self,
        query: str,
        lat: Optional[float] = None,
        lon: Optional[float] = None,
        radius_m: int = 5000,
        max_results: int = 20,
    ) -> list[Place]:
        """
        First geocode the query, then query Overpass for POIs nearby.
        Falls back to Nominatim search results if Overpass fails.
        """
        # If we have coordinates use them directly
        center_lat = lat
        center_lon = lon

        # If no coordinates, geocode the query
        if not center_lat or not center_lon:
            coords = self._geocode(query)
            if coords:
                center_lat, center_lon = coords
            else:
                return self._nominatim_search(query, max_results)

        # Try Overpass for POIs
        places = self._overpass_query(
            query, center_lat, center_lon, radius_m, max_results
        )
        if places:
            return places

        # Fallback to Nominatim search
        return self._nominatim_search(query, max_results)

    def _geocode(self, query: str) -> Optional[tuple]:
        """Return (lat, lon) for a query string or None."""
        params = {"q": query, "format": "json", "limit": 1}
        headers = {"User-Agent": config.NOMINATIM_USER_AGENT}
        url = f"{NOMINATIM_URL}/search?{urlencode(params)}"
        try:
            resp = requests.get(url, headers=headers, timeout=8)
            resp.raise_for_status()
            results = resp.json()
            if results:
                return float(results[0]["lat"]), float(results[0]["lon"])
        except Exception as exc:
            logger.warning("Nominatim geocode error: %s", exc)
        return None

    def _overpass_query(
        self,
        keyword: str,
        lat: float,
        lon: float,
        radius_m: int,
        max_results: int,
    ) -> list[Place]:
        """Query Overpass API for nodes matching keyword near lat/lon."""
        overpass_ql = f"""
        [out:json][timeout:15];
        (
          node["name"~"{keyword}",i](around:{radius_m},{lat},{lon});
          way["name"~"{keyword}",i](around:{radius_m},{lat},{lon});
        );
        out center {max_results};
        """
        try:
            resp = requests.post(
                OVERPASS_URL,
                data={"data": overpass_ql},
                headers={"User-Agent": config.NOMINATIM_USER_AGENT},
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            return self._parse_overpass(data, lat, lon)[:max_results]
        except requests.exceptions.Timeout:
            logger.warning("Overpass API timed out")
            return []
        except requests.exceptions.ConnectionError:
            logger.warning("Overpass API connection error")
            return []
        except Exception as exc:
            logger.warning("Overpass API error: %s", exc)
            return []

    def _parse_overpass(
        self,
        data: dict,
        center_lat: float,
        center_lon: float,
    ) -> list[Place]:
        places = []
        for element in data.get("elements", []):
            tags = element.get("tags", {})
            name = tags.get("name", "")
            if not name:
                continue

            # Nodes have lat/lon directly; ways have a center
            if element.get("type") == "node":
                elat = float(element.get("lat", 0))
                elon = float(element.get("lon", 0))
            else:
                center = element.get("center", {})
                elat = float(center.get("lat", 0))
                elon = float(center.get("lon", 0))

            if not elat or not elon:
                continue

            raw_id = str(element.get("id", ""))
            place_type = (
                tags.get("amenity")
                or tags.get("shop")
                or tags.get("tourism")
                or tags.get("building")
                or "place"
            )
            address_parts = [
                tags.get("addr:housenumber", ""),
                tags.get("addr:street", ""),
                tags.get("addr:city", ""),
            ]
            address = ", ".join(p for p in address_parts if p) or ""
            distance = _haversine_km(center_lat, center_lon, elat, elon)

            places.append(Place(
                place_id=_make_place_id(SOURCE_OSM, raw_id),
                name=name,
                address=address,
                lat=elat,
                lon=elon,
                place_type=place_type,
                source=SOURCE_OSM,
                phone=tags.get("phone", ""),
                website=tags.get("website", ""),
                distance_km=distance,
            ))
        return places

    def _nominatim_search(self, query: str, max_results: int) -> list[Place]:
        """Fallback: use Nominatim search results as places."""
        params = {
            "q": query,
            "format": "json",
            "limit": max_results,
            "addressdetails": 1,
        }
        headers = {"User-Agent": config.NOMINATIM_USER_AGENT}
        url = f"{NOMINATIM_URL}/search?{urlencode(params)}"
        try:
            resp = requests.get(url, headers=headers, timeout=8)
            resp.raise_for_status()
            results = resp.json()
            places = []
            for r in results:
                raw_id = str(r.get("osm_id", ""))
                addr = r.get("address", {})
                address = ", ".join(filter(None, [
                    addr.get("road", ""),
                    addr.get("city", addr.get("town", "")),
                    addr.get("country", ""),
                ]))
                places.append(Place(
                    place_id=_make_place_id(SOURCE_OSM, raw_id),
                    name=r.get("display_name", query)[:80],
                    address=address,
                    lat=float(r.get("lat", 0)),
                    lon=float(r.get("lon", 0)),
                    place_type=r.get("type", "place"),
                    source=SOURCE_OSM,
                ))
            return places
        except Exception as exc:
            logger.warning("Nominatim search fallback error: %s", exc)
            return []


# ── Maps Collector ────────────────────────────────────────────────────────────

class MapsCollector:
    """
    Main entry point for Module 4.

    Usage:
        from module1_search import SearchEngine
        from module4_maps import MapsCollector

        engine = SearchEngine()
        sq = engine.process("hospitals in Nairobi")
        collector = MapsCollector()
        result = collector.collect(sq)
    """

    def __init__(
        self,
        google_api_key: str = "",
        max_results: int = None,
    ):
        self.max_results = max_results or config.GOOGLE_PLACES_MAX_RESULTS
        api_key = google_api_key or config.GOOGLE_MAPS_API_KEY
        self._google = GooglePlacesClient(api_key) if api_key else None
        self._osm = OSMClient()
        self._google_enabled = bool(api_key)

    def collect(self, search_query) -> MapsResult:
        """Collect map places for a SearchQuery object."""
        query_str = getattr(search_query, "clean_query", str(search_query))
        topic = getattr(search_query, "topic", None) or query_str
        lat = getattr(search_query, "lat", None)
        lon = getattr(search_query, "lon", None)
        location = getattr(search_query, "location", None)
        location_name = location.display_name if location else query_str

        return self._collect(topic, location_name, lat, lon)

    def collect_by_string(self, query: str) -> MapsResult:
        """Collect map places from a plain string."""
        return self._collect(query, query, None, None)

    def _collect(
        self,
        keyword: str,
        location_name: str,
        lat: Optional[float],
        lon: Optional[float],
    ) -> MapsResult:
        full_query = f"{keyword} {location_name}".strip()

        if self._google_enabled and self._google:
            return self._collect_google(full_query, keyword, lat, lon)
        return self._collect_osm(full_query, keyword, lat, lon)

    def _collect_google(
        self,
        full_query: str,
        keyword: str,
        lat: Optional[float],
        lon: Optional[float],
    ) -> MapsResult:
        try:
            if lat and lon:
                places = self._google.nearby_search(
                    lat, lon, keyword=keyword, max_results=self.max_results
                )
            else:
                places = self._google.text_search(
                    full_query, max_results=self.max_results
                )

            if not places:
                return self._collect_osm(full_query, keyword, lat, lon)

            places.sort(key=lambda p: p.distance_km)
            return MapsResult(
                query=full_query,
                places=places,
                total_places=len(places),
                center_lat=lat,
                center_lon=lon,
                source_used=SOURCE_GOOGLE,
            )
        except Exception as exc:
            logger.warning("Google Places collection error: %s", exc)
            return self._collect_osm(full_query, keyword, lat, lon)

    def _collect_osm(
        self,
        full_query: str,
        keyword: str,
        lat: Optional[float],
        lon: Optional[float],
    ) -> MapsResult:
        try:
            places = self._osm.search_places(
                keyword,
                lat=lat,
                lon=lon,
                max_results=self.max_results,
            )
            places.sort(key=lambda p: p.distance_km)
            return MapsResult(
                query=full_query,
                places=places,
                total_places=len(places),
                center_lat=lat,
                center_lon=lon,
                source_used=SOURCE_OSM,
            )
        except Exception as exc:
            logger.exception("OSM collection error: %s", exc)
            return MapsResult(
                query=full_query,
                error=f"Maps collection error: {exc}",
                source_used="error",
            )


# ── Flask Blueprint ───────────────────────────────────────────────────────────

maps_bp = Blueprint("maps", __name__, url_prefix="/api/maps")
_collector = MapsCollector()


@maps_bp.route("", methods=["GET", "POST"])
def maps_endpoint():
    """
    POST /api/maps   body: {"query": "hospitals in Nairobi"}
    GET  /api/maps?q=hospitals+in+Nairobi
    Optional: lat=, lon= for coordinate-based search
    """
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        query = body.get("query", "").strip()
    else:
        query = request.args.get("q", "").strip()

    if not query:
        return jsonify({"error": "Missing query parameter."}), 400

    if len(query) < 2:
        return jsonify({"error": "Query too short."}), 400

    result = _collector.collect_by_string(query)
    return jsonify(result.to_dict()), 200


@maps_bp.route("/health", methods=["GET"])
def health():
    return jsonify({
        "module": "maps_collector",
        "status": "ok",
        "version": "1.0.0",
        "google_places_configured": bool(config.GOOGLE_MAPS_API_KEY),
        "osm_fallback": True,
    }), 200