"""
module3_social/social_collector.py
Module 3 — Social Collector

Responsibilities:
  - Accept a SearchQuery from Module 1
  - Fetch posts from Reddit API
  - Fetch posts from Twitter/X API v2
  - Fallback to Reddit public JSON if no credentials configured
  - Return structured SocialResult with list of SocialPost objects
  - Expose a Flask Blueprint at /api/social
"""

from __future__ import annotations

import logging
import hashlib
import time
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode, quote

import requests
from flask import Blueprint, jsonify, request

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import config

logger = logging.getLogger(__name__)


# ── Constants ─────────────────────────────────────────────────────────────────

REDDIT_BASE_URL = "https://www.reddit.com"
REDDIT_OAUTH_URL = "https://oauth.reddit.com"
TWITTER_BASE_URL = "https://api.twitter.com/2"

PLATFORM_REDDIT = "reddit"
PLATFORM_TWITTER = "twitter"


# ── Dataclasses ───────────────────────────────────────────────────────────────

@dataclass
class SocialPost:
    """A single social media post from any platform."""
    post_id: str
    platform: str
    author: str
    content: str
    url: str
    created_at: str
    score: int = 0
    comment_count: int = 0
    subreddit: str = ""
    hashtags: list = field(default_factory=list)
    relevance_score: float = 0.0

    def to_dict(self):
        return asdict(self)


@dataclass
class SocialResult:
    """Full result returned by the SocialCollector."""
    query: str
    posts: list = field(default_factory=list)
    total_posts: int = 0
    platforms: list = field(default_factory=list)
    fetched_at: str = ""
    error: Optional[str] = None

    def __post_init__(self):
        if not self.fetched_at:
            self.fetched_at = datetime.now(timezone.utc).isoformat()

    def to_dict(self):
        return {
            "query": self.query,
            "posts": [
                p.to_dict() if isinstance(p, SocialPost) else p
                for p in self.posts
            ],
            "total_posts": self.total_posts,
            "platforms": self.platforms,
            "fetched_at": self.fetched_at,
            "error": self.error,
        }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_post_id(platform: str, raw_id: str) -> str:
    raw = f"{platform}{raw_id}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]


def _extract_hashtags(text: str) -> list:
    return re.findall(r"#\w+", text)


def _score_relevance(post: SocialPost, keywords: list) -> float:
    if not keywords:
        return 1.0
    text = f"{post.content} {post.author}".lower()
    matches = sum(1 for kw in keywords if kw.lower() in text)
    return round(matches / len(keywords), 3)


def _ts_to_iso(timestamp) -> str:
    """Convert a Unix timestamp to ISO 8601 string."""
    try:
        return datetime.fromtimestamp(float(timestamp), tz=timezone.utc).isoformat()
    except (ValueError, TypeError, OSError):
        return ""


# ── Reddit Public Client (no credentials needed) ─────────────────────────────

class RedditPublicClient:
    """
    Uses Reddit's public JSON endpoints — no OAuth required.
    Rate limited to ~1 req/sec. Good for fallback / testing.
    """

    SEARCH_URL = "https://www.reddit.com/search.json"

    def search(self, query: str, limit: int = 25) -> list[SocialPost]:
        params = {
            "q": query,
            "limit": min(limit, 100),
            "sort": "relevance",
            "type": "link",
        }
        url = f"{self.SEARCH_URL}?{urlencode(params)}"
        headers = {"User-Agent": config.REDDIT_USER_AGENT}

        try:
            resp = requests.get(url, headers=headers, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            return self._parse(data)
        except requests.exceptions.Timeout:
            logger.warning("Reddit public search timed out")
            return []
        except requests.exceptions.ConnectionError:
            logger.warning("Reddit public search connection error")
            return []
        except Exception as exc:
            logger.warning("Reddit public search error: %s", exc)
            return []

    def _parse(self, data: dict) -> list[SocialPost]:
        posts = []
        children = data.get("data", {}).get("children", [])
        for child in children:
            item = child.get("data", {})
            title = item.get("title", "")
            selftext = item.get("selftext", "")
            content = f"{title} {selftext}".strip()
            if not content:
                continue

            raw_id = item.get("id", "")
            permalink = item.get("permalink", "")
            full_url = f"https://www.reddit.com{permalink}" if permalink else ""
            created = _ts_to_iso(item.get("created_utc", 0))

            posts.append(SocialPost(
                post_id=_make_post_id(PLATFORM_REDDIT, raw_id),
                platform=PLATFORM_REDDIT,
                author=item.get("author", ""),
                content=content[:500],
                url=full_url,
                created_at=created,
                score=int(item.get("score", 0)),
                comment_count=int(item.get("num_comments", 0)),
                subreddit=item.get("subreddit", ""),
                hashtags=_extract_hashtags(content),
            ))
        return posts


# ── Reddit OAuth Client ───────────────────────────────────────────────────────

class RedditOAuthClient:
    """
    Reddit API client using OAuth2 application credentials.
    Provides higher rate limits than the public endpoint.
    """

    TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
    SEARCH_URL = "https://oauth.reddit.com/search"

    def __init__(self, client_id: str, client_secret: str, user_agent: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.user_agent = user_agent
        self._token: Optional[str] = None
        self._token_expiry: float = 0.0

    def _get_token(self) -> Optional[str]:
        """Fetch or return cached OAuth token."""
        if self._token and time.time() < self._token_expiry:
            return self._token
        try:
            resp = requests.post(
                self.TOKEN_URL,
                auth=(self.client_id, self.client_secret),
                data={"grant_type": "client_credentials"},
                headers={"User-Agent": self.user_agent},
                timeout=10,
            )
            resp.raise_for_status()
            data = resp.json()
            self._token = data.get("access_token")
            self._token_expiry = time.time() + data.get("expires_in", 3600) - 60
            return self._token
        except Exception as exc:
            logger.warning("Reddit OAuth token error: %s", exc)
            return None

    def search(self, query: str, limit: int = 25) -> list[SocialPost]:
        token = self._get_token()
        if not token:
            logger.warning("Reddit OAuth: no token — falling back to public")
            return RedditPublicClient().search(query, limit)

        params = {
            "q": query,
            "limit": min(limit, 100),
            "sort": "relevance",
            "type": "link",
        }
        url = f"{self.SEARCH_URL}?{urlencode(params)}"
        headers = {
            "Authorization": f"bearer {token}",
            "User-Agent": self.user_agent,
        }

        try:
            resp = requests.get(url, headers=headers, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            return RedditPublicClient()._parse(data)
        except Exception as exc:
            logger.warning("Reddit OAuth search error: %s", exc)
            return RedditPublicClient().search(query, limit)


# ── Twitter/X Client ──────────────────────────────────────────────────────────

class TwitterClient:
    """
    Twitter/X API v2 client using Bearer Token authentication.
    """

    SEARCH_URL = f"{TWITTER_BASE_URL}/tweets/search/recent"

    def __init__(self, bearer_token: str):
        self.bearer_token = bearer_token
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {bearer_token}",
        })

    def search(self, query: str, max_results: int = 20) -> list[SocialPost]:
        params = {
            "query": f"{query} -is:retweet lang:en",
            "max_results": min(max(max_results, 10), 100),
            "tweet.fields": "created_at,author_id,public_metrics,text",
            "expansions": "author_id",
            "user.fields": "username",
        }
        url = f"{self.SEARCH_URL}?{urlencode(params)}"

        try:
            resp = self.session.get(url, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            return self._parse(data)
        except requests.exceptions.HTTPError as exc:
            status = exc.response.status_code if exc.response else 0
            logger.warning("Twitter API HTTP error %d: %s", status, exc)
            return []
        except requests.exceptions.Timeout:
            logger.warning("Twitter API timed out")
            return []
        except requests.exceptions.ConnectionError:
            logger.warning("Twitter API connection error")
            return []
        except Exception as exc:
            logger.warning("Twitter API error: %s", exc)
            return []

    def _parse(self, data: dict) -> list[SocialPost]:
        posts = []
        tweets = data.get("data", [])
        users = {
            u["id"]: u.get("username", "")
            for u in data.get("includes", {}).get("users", [])
        }

        for tweet in tweets:
            text = tweet.get("text", "")
            if not text:
                continue

            tweet_id = tweet.get("id", "")
            author_id = tweet.get("author_id", "")
            username = users.get(author_id, author_id)
            metrics = tweet.get("public_metrics", {})

            posts.append(SocialPost(
                post_id=_make_post_id(PLATFORM_TWITTER, tweet_id),
                platform=PLATFORM_TWITTER,
                author=username,
                content=text[:500],
                url=f"https://twitter.com/i/web/status/{tweet_id}",
                created_at=tweet.get("created_at", ""),
                score=metrics.get("like_count", 0),
                comment_count=metrics.get("reply_count", 0),
                hashtags=_extract_hashtags(text),
            ))
        return posts


# ── Social Collector ──────────────────────────────────────────────────────────

class SocialCollector:
    """
    Main entry point for Module 3.

    Usage:
        from module1_search import SearchEngine
        from module3_social import SocialCollector

        engine = SearchEngine()
        sq = engine.process("protests in Nairobi")
        collector = SocialCollector()
        result = collector.collect(sq)
    """

    def __init__(
        self,
        reddit_client_id: str = "",
        reddit_client_secret: str = "",
        twitter_bearer_token: str = "",
        max_results: int = None,
    ):
        self.max_results = max_results or config.REDDIT_MAX_RESULTS

        # Reddit — use OAuth if credentials provided, else public
        rid = reddit_client_id or config.REDDIT_CLIENT_ID
        rsecret = reddit_client_secret or config.REDDIT_CLIENT_SECRET
        if rid and rsecret:
            self._reddit = RedditOAuthClient(rid, rsecret, config.REDDIT_USER_AGENT)
            self._reddit_mode = "oauth"
        else:
            self._reddit = RedditPublicClient()
            self._reddit_mode = "public"

        # Twitter — only if bearer token provided
        token = twitter_bearer_token or config.TWITTER_BEARER_TOKEN
        self._twitter = TwitterClient(token) if token else None
        self._twitter_enabled = bool(token)

    def collect(self, search_query) -> SocialResult:
        """Collect social posts for a SearchQuery object."""
        query_str = getattr(search_query, "search_terms", str(search_query))
        keywords = getattr(search_query, "keywords", [])
        return self._collect(query_str, keywords)

    def collect_by_string(self, query: str) -> SocialResult:
        """Collect social posts from a plain string query."""
        keywords = [w for w in query.lower().split() if len(w) > 2]
        return self._collect(query, keywords)

    def _collect(self, query: str, keywords: list) -> SocialResult:
        all_posts: list[SocialPost] = []
        platforms_used: list[str] = []
        errors: list[str] = []

        # Reddit
        try:
            reddit_posts = self._reddit.search(query, limit=self.max_results)
            if reddit_posts:
                all_posts.extend(reddit_posts)
                platforms_used.append(PLATFORM_REDDIT)
        except Exception as exc:
            errors.append(f"Reddit error: {exc}")
            logger.warning("Reddit collection error: %s", exc)

        # Twitter/X
        if self._twitter_enabled and self._twitter:
            try:
                twitter_posts = self._twitter.search(query, max_results=self.max_results)
                if twitter_posts:
                    all_posts.extend(twitter_posts)
                    platforms_used.append(PLATFORM_TWITTER)
            except Exception as exc:
                errors.append(f"Twitter error: {exc}")
                logger.warning("Twitter collection error: %s", exc)

        # Score and sort
        for post in all_posts:
            post.relevance_score = _score_relevance(post, keywords)
        all_posts.sort(key=lambda p: (p.relevance_score, p.score), reverse=True)
        all_posts = all_posts[: self.max_results]

        return SocialResult(
            query=query,
            posts=all_posts,
            total_posts=len(all_posts),
            platforms=platforms_used,
            error="; ".join(errors) if errors and not all_posts else None,
        )


# ── Flask Blueprint ───────────────────────────────────────────────────────────

social_bp = Blueprint("social", __name__, url_prefix="/api/social")
_collector = SocialCollector()


@social_bp.route("", methods=["GET", "POST"])
def social_endpoint():
    """
    POST /api/social   body: {"query": "protests in Nairobi"}
    GET  /api/social?q=protests+in+Nairobi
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


@social_bp.route("/health", methods=["GET"])
def health():
    return jsonify({
        "module": "social_collector",
        "status": "ok",
        "version": "1.0.0",
        "reddit_configured": bool(config.REDDIT_CLIENT_ID),
        "twitter_configured": bool(config.TWITTER_BEARER_TOKEN),
    }), 200