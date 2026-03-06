"""
module2_news/news_collector.py
Module 2 — News Collector

Responsibilities:
  - Accept a SearchQuery from Module 1
  - Fetch news articles from NewsAPI
  - Fallback to RSS feeds if NewsAPI key is missing
  - Return structured NewsResult with list of NewsArticle objects
  - Expose a Flask Blueprint at /api/news
"""

from __future__ import annotations

import logging
import hashlib
import time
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

# RSS feeds used as fallback when no NewsAPI key is configured
RSS_FEEDS = [
    "https://feeds.bbci.co.uk/news/rss.xml",
    "https://rss.reuters.com/reuters/topNews",
    "https://feeds.skynews.com/feeds/rss/world.xml",
]


@dataclass
class NewsArticle:
    """A single news article."""
    article_id: str
    title: str
    description: str
    url: str
    source: str
    published_at: str
    author: str = ""
    image_url: str = ""
    content: str = ""
    relevance_score: float = 0.0

    def to_dict(self):
        return asdict(self)


@dataclass
class NewsResult:
    """Full result returned by the NewsCollector."""
    query: str
    articles: list = field(default_factory=list)
    total_results: int = 0
    source_used: str = ""
    fetched_at: str = ""
    error: Optional[str] = None

    def __post_init__(self):
        if not self.fetched_at:
            self.fetched_at = datetime.now(timezone.utc).isoformat()

    def to_dict(self):
        return {
            "query": self.query,
            "articles": [
                a.to_dict() if isinstance(a, NewsArticle) else a
                for a in self.articles
            ],
            "total_results": self.total_results,
            "source_used": self.source_used,
            "fetched_at": self.fetched_at,
            "error": self.error,
        }


def _make_article_id(url: str, title: str) -> str:
    """Generate a stable ID for an article from its URL and title."""
    raw = f"{url}{title}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]


def _score_relevance(article: NewsArticle, keywords: list) -> float:
    """
    Score an article 0.0-1.0 based on how many query keywords
    appear in its title and description.
    """
    if not keywords:
        return 1.0
    text = f"{article.title} {article.description}".lower()
    matches = sum(1 for kw in keywords if kw.lower() in text)
    return round(matches / len(keywords), 3)


class NewsAPIClient:
    """
    Thin wrapper around the NewsAPI v2 REST API.
    Docs: https://newsapi.org/docs
    """

    BASE_URL = "https://newsapi.org/v2"

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.session = requests.Session()
        self.session.headers.update({"X-Api-Key": api_key})

    def everything(
        self,
        query: str,
        page_size: int = 20,
        sort_by: str = "relevancy",
        language: str = "en",
    ) -> dict:
        """Call /everything endpoint."""
        params = {
            "q": query,
            "pageSize": min(page_size, 100),
            "sortBy": sort_by,
            "language": language,
        }
        url = f"{self.BASE_URL}/everything?{urlencode(params)}"
        resp = self.session.get(url, timeout=10)
        resp.raise_for_status()
        return resp.json()

    def top_headlines(
        self,
        query: str = "",
        country: str = "",
        page_size: int = 20,
    ) -> dict:
        """Call /top-headlines endpoint."""
        params: dict = {"pageSize": min(page_size, 100)}
        if query:
            params["q"] = query
        if country:
            params["country"] = country.lower()
        url = f"{self.BASE_URL}/top-headlines?{urlencode(params)}"
        resp = self.session.get(url, timeout=10)
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def parse_articles(raw: dict) -> list[NewsArticle]:
        """Convert raw NewsAPI response into NewsArticle list."""
        articles = []
        for item in raw.get("articles", []):
            source_name = ""
            if isinstance(item.get("source"), dict):
                source_name = item["source"].get("name", "")

            url = item.get("url") or ""
            title = item.get("title") or ""
            if not title or title == "[Removed]":
                continue

            articles.append(NewsArticle(
                article_id=_make_article_id(url, title),
                title=title,
                description=item.get("description") or "",
                url=url,
                source=source_name,
                published_at=item.get("publishedAt") or "",
                author=item.get("author") or "",
                image_url=item.get("urlToImage") or "",
                content=item.get("content") or "",
            ))
        return articles


class RSSFallbackClient:
    """
    Fetches and parses RSS feeds when NewsAPI is not available.
    Uses only the standard library + requests + basic XML parsing.
    """

    def fetch(self, feed_url: str, timeout: int = 8) -> list[NewsArticle]:
        """Fetch one RSS feed and return parsed articles."""
        try:
            resp = requests.get(
                feed_url,
                timeout=timeout,
                headers={"User-Agent": "OSINTDashboard/1.0"},
            )
            resp.raise_for_status()
            return self._parse_rss(resp.text, feed_url)
        except Exception as exc:
            logger.warning("RSS feed failed (%s): %s", feed_url, exc)
            return []

    def fetch_many(self, feed_urls: list, query: str = "") -> list[NewsArticle]:
        """Fetch multiple RSS feeds, deduplicate, optionally filter by query."""
        seen_ids: set = set()
        all_articles: list[NewsArticle] = []

        for url in feed_urls:
            for article in self.fetch(url):
                if article.article_id not in seen_ids:
                    seen_ids.add(article.article_id)
                    all_articles.append(article)
            time.sleep(0.3)

        if query:
            keywords = query.lower().split()
            all_articles = [
                a for a in all_articles
                if any(kw in a.title.lower() or kw in a.description.lower()
                       for kw in keywords)
            ] or all_articles  # fallback to all if nothing matches

        return all_articles

    @staticmethod
    def _parse_rss(xml_text: str, feed_url: str) -> list[NewsArticle]:
        """
        Parse RSS XML without lxml. Uses simple regex extraction
        to avoid extra dependencies.
        """
        import re

        articles = []
        source = feed_url.split("/")[2].replace("www.", "").replace("feeds.", "")

        # Split into <item> blocks
        items = re.findall(r"<item>(.*?)</item>", xml_text, re.DOTALL)

        for item in items[:20]:

            def extract(tag: str) -> str:
                m = re.search(
                    rf"<{tag}(?:[^>]*)?>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{tag}>",
                    item, re.DOTALL
                )
                return m.group(1).strip() if m else ""

            title = extract("title")
            link = extract("link")
            description = re.sub(r"<[^>]+>", "", extract("description"))
            pub_date = extract("pubDate")

            if not title:
                continue

            articles.append(NewsArticle(
                article_id=_make_article_id(link, title),
                title=title,
                description=description[:300],
                url=link,
                source=source,
                published_at=pub_date,
            ))

        return articles


class NewsCollector:
    """
    Main entry point for Module 2.

    Usage:
        from module1_search import SearchEngine
        from module2_news import NewsCollector

        engine = SearchEngine()
        sq = engine.process("floods in Nairobi")
        collector = NewsCollector()
        result = collector.collect(sq)
        # result.articles — list of NewsArticle
    """

    def __init__(
        self,
        api_key: str = "",
        rss_feeds: list = None,
        max_results: int = None,
    ):
        self.api_key = api_key or config.NEWS_API_KEY
        self.max_results = max_results or config.NEWS_MAX_RESULTS
        self.rss_feeds = rss_feeds or RSS_FEEDS
        self._newsapi = NewsAPIClient(self.api_key) if self.api_key else None
        self._rss = RSSFallbackClient()

    def collect(self, search_query) -> NewsResult:
        """
        Collect news for a SearchQuery object.
        Automatically uses NewsAPI if key is available, else RSS fallback.
        """
        query_str = getattr(search_query, "search_terms", str(search_query))
        keywords = getattr(search_query, "keywords", [])
        country_code = ""
        if hasattr(search_query, "location") and search_query.location:
            country_code = search_query.location.country_code.lower()

        if self._newsapi:
            return self._collect_from_newsapi(query_str, keywords, country_code)
        else:
            return self._collect_from_rss(query_str, keywords)

    def collect_by_string(self, query: str) -> NewsResult:
        """Collect news directly from a plain string query."""
        keywords = query.lower().split()
        if self._newsapi:
            return self._collect_from_newsapi(query, keywords, "")
        return self._collect_from_rss(query, keywords)

    def _collect_from_newsapi(
        self,
        query: str,
        keywords: list,
        country_code: str,
    ) -> NewsResult:
        try:
            raw = self._newsapi.everything(
                query=query,
                page_size=self.max_results,
            )

            if raw.get("status") != "ok":
                # Fallback to top-headlines
                raw = self._newsapi.top_headlines(
                    query=query,
                    country=country_code,
                    page_size=self.max_results,
                )

            articles = NewsAPIClient.parse_articles(raw)
            articles = self._score_and_sort(articles, keywords)

            return NewsResult(
                query=query,
                articles=articles[: self.max_results],
                total_results=raw.get("totalResults", len(articles)),
                source_used="newsapi",
            )

        except requests.exceptions.HTTPError as exc:
            status = exc.response.status_code if exc.response else 0
            if status == 401:
                logger.warning("NewsAPI: invalid API key — falling back to RSS")
                return self._collect_from_rss(query, keywords)
            if status == 429:
                logger.warning("NewsAPI: rate limited — falling back to RSS")
                return self._collect_from_rss(query, keywords)
            return NewsResult(
                query=query,
                error=f"NewsAPI HTTP error {status}: {exc}",
                source_used="newsapi_error",
            )

        except requests.exceptions.Timeout:
            logger.warning("NewsAPI timed out — falling back to RSS")
            return self._collect_from_rss(query, keywords)

        except requests.exceptions.ConnectionError:
            logger.warning("NewsAPI connection error — falling back to RSS")
            return self._collect_from_rss(query, keywords)

        except Exception as exc:
            logger.exception("NewsAPI unexpected error: %s", exc)
            return NewsResult(
                query=query,
                error=f"Unexpected error: {exc}",
                source_used="error",
            )

    def _collect_from_rss(self, query: str, keywords: list) -> NewsResult:
        try:
            articles = self._rss.fetch_many(self.rss_feeds, query=query)
            articles = self._score_and_sort(articles, keywords)
            return NewsResult(
                query=query,
                articles=articles[: self.max_results],
                total_results=len(articles),
                source_used="rss_fallback",
            )
        except Exception as exc:
            logger.exception("RSS fallback error: %s", exc)
            return NewsResult(
                query=query,
                error=f"RSS fallback error: {exc}",
                source_used="rss_error",
            )

    @staticmethod
    def _score_and_sort(
        articles: list,
        keywords: list,
    ) -> list:
        """Score each article by keyword relevance and sort descending."""
        for article in articles:
            article.relevance_score = _score_relevance(article, keywords)
        return sorted(articles, key=lambda a: a.relevance_score, reverse=True)


# ── Flask Blueprint ────────────────────────────────────────────────────────────

news_bp = Blueprint("news", __name__, url_prefix="/api/news")
_collector = NewsCollector()


@news_bp.route("", methods=["GET", "POST"])
def news_endpoint():
    """
    POST /api/news   body: {"query": "floods in Nairobi"}
    GET  /api/news?q=floods+in+Nairobi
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


@news_bp.route("/health", methods=["GET"])
def health():
    return jsonify({
        "module": "news_collector",
        "status": "ok",
        "version": "1.0.0",
        "newsapi_configured": bool(config.NEWS_API_KEY),
    }), 200