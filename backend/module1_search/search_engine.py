"""
module1_search/search_engine.py
Module 1 — Search Engine

Responsibilities:
  - Accept a raw query string (location or topic)
  - Validate and sanitize the input
  - Classify query type: LOCATION | TOPIC | MIXED | COORDS
  - Geocode location queries via Nominatim (OpenStreetMap, free, no key required)
  - Build a structured SearchQuery object consumed by all downstream modules
  - Expose a Flask Blueprint at /api/search
"""

from __future__ import annotations

import re
import time
import hashlib
import logging
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from urllib.parse import urlencode

import requests
from flask import Blueprint, jsonify, request

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import config

logger = logging.getLogger(__name__)


_LOCATION_KEYWORDS = frozenset([
    "in", "near", "around", "at", "from", "city", "town", "country",
    "street", "avenue", "road", "district", "region", "state", "province",
    "capital", "suburb", "village", "north", "south", "east", "west",
    "central", "downtown", "uptown", "neighborhood",
])

_GEO_SIGNALS_RE = re.compile(
    r"\b(usa|uk|us|uae|eu|africa|europe|asia|london|paris|tokyo|berlin|"
    r"dubai|nairobi|cairo|lagos|mumbai|delhi|sydney|toronto|mexico|beijing|"
    r"shanghai|moscow|istanbul|riyadh|jakarta|manila|seoul|singapore)\b",
    re.IGNORECASE,
)

_COORDS_RE = re.compile(
    r"(-?\d{1,3}(?:\.\d+)?)[°\s]*[NSns]?[,\s]+(-?\d{1,3}(?:\.\d+)?)[°\s]*[EWew]?",
)

_UNSAFE_RE = re.compile(r"[<>\"'%;()&+]")


class QueryType(str, Enum):
    LOCATION = "location"
    TOPIC    = "topic"
    MIXED    = "mixed"
    COORDS   = "coords"


@dataclass
class GeoLocation:
    display_name: str
    lat: float
    lon: float
    place_type: str
    country: str
    country_code: str
    bounding_box: list = field(default_factory=list)
    osm_id: Optional[int] = None
    raw: dict = field(default_factory=dict, repr=False)

    def to_dict(self):
        return {
            "display_name": self.display_name,
            "lat": self.lat,
            "lon": self.lon,
            "place_type": self.place_type,
            "country": self.country,
            "country_code": self.country_code,
            "bounding_box": self.bounding_box,
            "osm_id": self.osm_id,
        }


@dataclass
class SearchQuery:
    raw_query: str
    clean_query: str
    query_type: QueryType
    keywords: list = field(default_factory=list)
    location: Optional[GeoLocation] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    topic: Optional[str] = None
    query_id: str = ""
    timestamp: str = ""
    geocoded: bool = False
    geocode_attempted: bool = False
    error: Optional[str] = None

    def __post_init__(self):
        if not self.query_id:
            self.query_id = hashlib.md5(
                f"{self.clean_query}{time.time()}".encode()
            ).hexdigest()[:12]
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_dict(self):
        d = asdict(self)
        d["query_type"] = self.query_type.value
        if self.location:
            d["location"] = self.location.to_dict()
        return d

    @property
    def search_terms(self):
        if self.topic and self.location:
            return f"{self.topic} {self.location.display_name}"
        return self.clean_query


class QueryValidationError(ValueError):
    pass


class GeocoderError(RuntimeError):
    pass


def validate_query(raw):
    if not isinstance(raw, str):
        raise QueryValidationError("Query must be a string.")
    cleaned = raw.strip()
    if len(cleaned) < config.QUERY_MIN_LENGTH:
        raise QueryValidationError(
            f"Query too short — minimum {config.QUERY_MIN_LENGTH} characters."
        )
    if len(cleaned) > config.QUERY_MAX_LENGTH:
        raise QueryValidationError(
            f"Query too long — maximum {config.QUERY_MAX_LENGTH} characters."
        )
    cleaned = _UNSAFE_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        raise QueryValidationError("Query is empty after sanitization.")
    return cleaned


def classify_query(query):
    lower = query.lower()
    words = lower.split()

    coord_match = _COORDS_RE.search(query)
    if coord_match and len(words) <= 4:
        return QueryType.COORDS, query, None

    mixed_re = re.compile(
        r"^(?P<topic>.+?)\s+(?:in|near|around|at|from)\s+(?P<location>.+)$",
        re.IGNORECASE,
    )
    m = mixed_re.match(query.strip())
    if m:
        topic_frag = m.group("topic").strip()
        loc_frag = m.group("location").strip()
        if len(topic_frag.split()) >= 1 and len(loc_frag.split()) >= 1:
            return QueryType.MIXED, loc_frag, topic_frag

    has_geo_signal = bool(_GEO_SIGNALS_RE.search(query))
    has_location_kw = bool(set(words) & _LOCATION_KEYWORDS)

    if has_geo_signal and len(words) <= 5:
        return QueryType.LOCATION, query, None

    if has_location_kw and has_geo_signal:
        return QueryType.LOCATION, query, None

    return QueryType.TOPIC, None, query


def geocode_location(location_str, timeout=5):
    params = {
        "q": location_str,
        "format": "json",
        "limit": 1,
        "addressdetails": 1,
    }
    headers = {"User-Agent": config.NOMINATIM_USER_AGENT}
    url = f"{config.NOMINATIM_BASE_URL}/search?{urlencode(params)}"

    try:
        resp = requests.get(url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        results = resp.json()
    except requests.exceptions.Timeout:
        logger.warning("Nominatim geocoding timed out for: %s", location_str)
        return None
    except requests.exceptions.ConnectionError:
        logger.warning("Nominatim geocoding connection error — offline?")
        return None
    except requests.exceptions.HTTPError as exc:
        raise GeocoderError(f"Nominatim HTTP error: {exc}") from exc
    except Exception as exc:
        raise GeocoderError(f"Nominatim unexpected error: {exc}") from exc

    if not results:
        return None

    r = results[0]
    addr = r.get("address", {})
    place_type = r.get("type") or r.get("class") or "unknown"

    raw_bb = r.get("boundingbox", [])
    try:
        bounding_box = [float(x) for x in raw_bb]
    except (ValueError, TypeError):
        bounding_box = []

    return GeoLocation(
        display_name=r.get("display_name", location_str),
        lat=float(r["lat"]),
        lon=float(r["lon"]),
        place_type=place_type,
        country=addr.get("country", ""),
        country_code=addr.get("country_code", "").upper(),
        bounding_box=bounding_box,
        osm_id=int(r.get("osm_id", 0)) or None,
        raw=r,
    )


def geocode_coordinates(query):
    m = _COORDS_RE.search(query)
    if not m:
        return None
    lat, lon = float(m.group(1)), float(m.group(2))
    return GeoLocation(
        display_name=f"{lat:.4f}, {lon:.4f}",
        lat=lat,
        lon=lon,
        place_type="coordinates",
        country="",
        country_code="",
        bounding_box=[],
        osm_id=None,
    )


class SearchEngine:

    def __init__(self, geocode=True):
        self._geocode_enabled = geocode

    def process(self, raw_query):
        try:
            clean = validate_query(raw_query)
        except QueryValidationError as exc:
            return SearchQuery(
                raw_query=raw_query,
                clean_query=raw_query,
                query_type=QueryType.TOPIC,
                error=str(exc),
            )

        q_type, location_frag, topic_frag = classify_query(clean)
        keywords = self._extract_keywords(clean)

        sq = SearchQuery(
            raw_query=raw_query,
            clean_query=clean,
            query_type=q_type,
            keywords=keywords,
            topic=topic_frag,
        )

        if self._geocode_enabled:
            sq = self._apply_geocoding(sq, q_type, location_frag, clean)
        else:
            sq.geocode_attempted = False

        return sq

    def process_many(self, queries):
        results = []
        for q in queries:
            results.append(self.process(q))
            time.sleep(0.2)
        return results

    def _apply_geocoding(self, sq, q_type, location_frag, clean):
        sq.geocode_attempted = True

        if q_type == QueryType.COORDS:
            geo = geocode_coordinates(clean)
            if geo:
                sq.location = geo
                sq.lat = geo.lat
                sq.lon = geo.lon
                sq.geocoded = True

        elif q_type in (QueryType.LOCATION, QueryType.MIXED):
            loc_str = location_frag or clean
            try:
                geo = geocode_location(loc_str)
            except GeocoderError as exc:
                sq.error = f"Geocoding failed: {exc}"
                geo = None

            if geo:
                sq.location = geo
                sq.lat = geo.lat
                sq.lon = geo.lon
                sq.geocoded = True

        return sq

    @staticmethod
    def _extract_keywords(query):
        stopwords = frozenset([
            "a", "an", "the", "and", "or", "but", "in", "on", "at", "to",
            "for", "of", "with", "by", "from", "is", "are", "was", "were",
            "be", "been", "being", "have", "has", "had", "do", "does", "did",
            "will", "would", "could", "should", "may", "might", "about",
            "what", "who", "where", "when", "how", "near", "around",
        ])
        words = re.findall(r"\b[a-zA-Z]{2,}\b", query.lower())
        seen = set()
        keywords = []
        for w in words:
            if w not in stopwords and w not in seen:
                seen.add(w)
                keywords.append(w)
        return keywords


# Flask Blueprint

search_bp = Blueprint("search", __name__, url_prefix="/api/search")
_engine = SearchEngine(geocode=True)


@search_bp.route("", methods=["GET", "POST"])
def search_endpoint():
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        raw_query = body.get("query", "").strip()
    else:
        raw_query = request.args.get("q", "").strip()

    if not raw_query:
        return jsonify({"error": "Missing query parameter 'query' (POST) or 'q' (GET)."}), 400

    sq = _engine.process(raw_query)

    if sq.error and not sq.geocoded:
        if "too short" in sq.error or "too long" in sq.error or "empty" in sq.error:
            return jsonify({"error": sq.error}), 400

    return jsonify(sq.to_dict()), 200


@search_bp.route("/health", methods=["GET"])
def health():
    return jsonify({"module": "search_engine", "status": "ok", "version": "1.0.0"}), 200


@search_bp.route("/classify", methods=["POST"])
def classify_only():
    body = request.get_json(silent=True) or {}
    raw_query = body.get("query", "").strip()
    if not raw_query:
        return jsonify({"error": "Missing 'query' in request body."}), 400

    try:
        clean = validate_query(raw_query)
    except QueryValidationError as exc:
        return jsonify({"error": str(exc)}), 400

    q_type, location_frag, topic_frag = classify_query(clean)
    keywords = SearchEngine._extract_keywords(clean)

    return jsonify({
        "raw_query": raw_query,
        "clean_query": clean,
        "query_type": q_type.value,
        "location_fragment": location_frag,
        "topic_fragment": topic_frag,
        "keywords": keywords,
    }), 200