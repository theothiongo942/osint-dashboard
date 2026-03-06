"""
config.py — Central configuration for the OSINT Dashboard backend.
"""

import os
from dotenv import load_dotenv

load_dotenv()


class Config:

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
    FLASK_ENV = os.getenv("FLASK_ENV", "production")
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    PORT = int(os.getenv("PORT", "5050"))

    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    CLAUDE_MODEL = "claude-sonnet-4-20250514"
    CLAUDE_MAX_TOKENS = 2048

    NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")
    NEWS_API_BASE_URL = "https://newsapi.org/v2"
    NEWS_MAX_RESULTS = int(os.getenv("NEWS_MAX_RESULTS", "20"))

    REDDIT_CLIENT_ID = os.getenv("REDDIT_CLIENT_ID", "")
    REDDIT_CLIENT_SECRET = os.getenv("REDDIT_CLIENT_SECRET", "")
    REDDIT_USER_AGENT = os.getenv("REDDIT_USER_AGENT", "OSINTDashboard/1.0")
    REDDIT_MAX_RESULTS = int(os.getenv("REDDIT_MAX_RESULTS", "25"))

    TWITTER_BEARER_TOKEN = os.getenv("TWITTER_BEARER_TOKEN", "")
    TWITTER_MAX_RESULTS = int(os.getenv("TWITTER_MAX_RESULTS", "20"))

    GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")
    GOOGLE_PLACES_MAX_RESULTS = int(os.getenv("GOOGLE_PLACES_MAX_RESULTS", "20"))

    NOMINATIM_BASE_URL = "https://nominatim.openstreetmap.org"
    NOMINATIM_USER_AGENT = "OSINTDashboard/1.0"

    TRENDS_TIMEFRAME = os.getenv("TRENDS_TIMEFRAME", "today 3-m")

    SQLITE_DB_PATH = os.getenv("SQLITE_DB_PATH", "osint_cache.db")
    CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "3600"))

    QUERY_MIN_LENGTH = 2
    QUERY_MAX_LENGTH = 200
    MAX_SEARCH_HISTORY = 100

    CORS_ORIGINS = os.getenv(
        "CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
    ).split(",")

    @classmethod
    def validate_required_keys(cls):
        return {
            "anthropic": bool(cls.ANTHROPIC_API_KEY),
            "news_api": bool(cls.NEWS_API_KEY),
            "reddit": bool(cls.REDDIT_CLIENT_ID and cls.REDDIT_CLIENT_SECRET),
            "twitter": bool(cls.TWITTER_BEARER_TOKEN),
            "google_maps": bool(cls.GOOGLE_MAPS_API_KEY),
        }

    @classmethod
    def as_dict(cls):
        return {
            "flask_env": cls.FLASK_ENV,
            "debug": cls.DEBUG,
            "claude_model": cls.CLAUDE_MODEL,
            "cache_ttl_seconds": cls.CACHE_TTL_SECONDS,
            "news_max_results": cls.NEWS_MAX_RESULTS,
            "configured_keys": cls.validate_required_keys(),
        }


config = Config()