"""
test_news_collector.py — Full test suite for Module 2

Run from backend folder:
    python -m unittest module2_news.tests.test_news_collector -v
"""

import sys
import os
import unittest
from unittest.mock import patch, MagicMock, PropertyMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from module2_news.news_collector import (
    NewsCollector,
    NewsArticle,
    NewsResult,
    NewsAPIClient,
    RSSFallbackClient,
    _make_article_id,
    _score_relevance,
    news_bp,
)
from flask import Flask


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_test_app():
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(news_bp)
    return app


def make_article(**kwargs):
    defaults = dict(
        article_id="abc123def456",
        title="Floods hit Nairobi after heavy rains",
        description="Several areas in Nairobi reported flooding",
        url="https://example.com/floods-nairobi",
        source="BBC News",
        published_at="2025-01-01T10:00:00Z",
    )
    defaults.update(kwargs)
    return NewsArticle(**defaults)


MOCK_NEWSAPI_RESPONSE = {
    "status": "ok",
    "totalResults": 2,
    "articles": [
        {
            "source": {"id": "bbc-news", "name": "BBC News"},
            "author": "Reporter A",
            "title": "Floods hit Nairobi after heavy rains",
            "description": "Several areas in Nairobi reported flooding on Tuesday.",
            "url": "https://bbc.com/nairobi-floods",
            "urlToImage": "https://bbc.com/image.jpg",
            "publishedAt": "2025-01-01T10:00:00Z",
            "content": "Full article content here...",
        },
        {
            "source": {"id": "reuters", "name": "Reuters"},
            "author": "Reporter B",
            "title": "Kenya government responds to flooding crisis",
            "description": "The Kenyan government has pledged aid to flood victims.",
            "url": "https://reuters.com/kenya-floods",
            "urlToImage": "",
            "publishedAt": "2025-01-01T09:00:00Z",
            "content": "More content here...",
        },
    ],
}

MOCK_RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>BBC News</title>
    <item>
      <title>Breaking: Major floods in East Africa</title>
      <link>https://bbc.com/floods-east-africa</link>
      <description>Heavy rains have caused widespread flooding across East Africa.</description>
      <pubDate>Wed, 01 Jan 2025 10:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Kenya disaster relief efforts underway</title>
      <link>https://bbc.com/kenya-relief</link>
      <description>Relief teams have been deployed to affected regions.</description>
      <pubDate>Wed, 01 Jan 2025 09:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>"""


# ── Mock SearchQuery ──────────────────────────────────────────────────────────

class MockGeoLocation:
    display_name = "Nairobi, Kenya"
    lat = -1.286389
    lon = 36.817223
    country_code = "KE"


class MockSearchQuery:
    search_terms = "floods Nairobi"
    keywords = ["floods", "nairobi"]
    clean_query = "floods in Nairobi"
    location = MockGeoLocation()


class MockSearchQueryNoLocation:
    search_terms = "cryptocurrency regulations"
    keywords = ["cryptocurrency", "regulations"]
    clean_query = "cryptocurrency regulations"
    location = None


# ══════════════════════════════════════════════════════════════════════════════
# 1. _make_article_id
# ══════════════════════════════════════════════════════════════════════════════

class TestMakeArticleId(unittest.TestCase):

    def test_returns_string(self):
        self.assertIsInstance(_make_article_id("http://example.com", "Title"), str)

    def test_returns_12_chars(self):
        self.assertEqual(len(_make_article_id("http://example.com", "Title")), 12)

    def test_same_inputs_same_id(self):
        id1 = _make_article_id("http://example.com", "Title")
        id2 = _make_article_id("http://example.com", "Title")
        self.assertEqual(id1, id2)

    def test_different_inputs_different_id(self):
        id1 = _make_article_id("http://example.com/a", "Title A")
        id2 = _make_article_id("http://example.com/b", "Title B")
        self.assertNotEqual(id1, id2)

    def test_empty_inputs(self):
        result = _make_article_id("", "")
        self.assertIsInstance(result, str)
        self.assertEqual(len(result), 12)


# ══════════════════════════════════════════════════════════════════════════════
# 2. _score_relevance
# ══════════════════════════════════════════════════════════════════════════════

class TestScoreRelevance(unittest.TestCase):

    def setUp(self):
        self.article = make_article(
            title="Floods hit Nairobi after heavy rains",
            description="Several areas in Nairobi reported flooding",
        )

    def test_full_match_returns_high_score(self):
        score = _score_relevance(self.article, ["floods", "nairobi"])
        self.assertGreater(score, 0.5)

    def test_no_match_returns_zero(self):
        score = _score_relevance(self.article, ["cryptocurrency", "bitcoin"])
        self.assertEqual(score, 0.0)

    def test_empty_keywords_returns_one(self):
        score = _score_relevance(self.article, [])
        self.assertEqual(score, 1.0)

    def test_score_between_zero_and_one(self):
        score = _score_relevance(self.article, ["floods", "london", "paris"])
        self.assertGreaterEqual(score, 0.0)
        self.assertLessEqual(score, 1.0)

    def test_case_insensitive(self):
        score = _score_relevance(self.article, ["FLOODS", "NAIROBI"])
        self.assertGreater(score, 0.0)

    def test_partial_match(self):
        score_full = _score_relevance(self.article, ["floods", "nairobi"])
        score_partial = _score_relevance(self.article, ["floods", "nairobi", "missing"])
        self.assertGreater(score_full, score_partial)


# ══════════════════════════════════════════════════════════════════════════════
# 3. NewsArticle dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestNewsArticle(unittest.TestCase):

    def setUp(self):
        self.article = make_article()

    def test_to_dict_returns_dict(self):
        self.assertIsInstance(self.article.to_dict(), dict)

    def test_to_dict_has_required_keys(self):
        d = self.article.to_dict()
        for key in ["article_id", "title", "description", "url", "source", "published_at"]:
            self.assertIn(key, d)

    def test_default_relevance_score(self):
        self.assertEqual(self.article.relevance_score, 0.0)

    def test_default_author_empty(self):
        self.assertEqual(self.article.author, "")

    def test_default_image_url_empty(self):
        self.assertEqual(self.article.image_url, "")

    def test_title_is_string(self):
        self.assertIsInstance(self.article.title, str)


# ══════════════════════════════════════════════════════════════════════════════
# 4. NewsResult dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestNewsResult(unittest.TestCase):

    def test_auto_generates_fetched_at(self):
        result = NewsResult(query="test")
        self.assertIsNotNone(result.fetched_at)
        self.assertGreater(len(result.fetched_at), 0)

    def test_to_dict_has_required_keys(self):
        result = NewsResult(query="test")
        d = result.to_dict()
        for key in ["query", "articles", "total_results", "source_used", "fetched_at", "error"]:
            self.assertIn(key, d)

    def test_to_dict_articles_is_list(self):
        result = NewsResult(query="test", articles=[make_article()])
        d = result.to_dict()
        self.assertIsInstance(d["articles"], list)

    def test_articles_serialized_as_dicts(self):
        result = NewsResult(query="test", articles=[make_article()])
        d = result.to_dict()
        self.assertIsInstance(d["articles"][0], dict)

    def test_default_error_is_none(self):
        result = NewsResult(query="test")
        self.assertIsNone(result.error)

    def test_default_articles_is_empty_list(self):
        result = NewsResult(query="test")
        self.assertEqual(result.articles, [])


# ══════════════════════════════════════════════════════════════════════════════
# 5. NewsAPIClient
# ══════════════════════════════════════════════════════════════════════════════

class TestNewsAPIClient(unittest.TestCase):

    def setUp(self):
        self.client = NewsAPIClient(api_key="test_key_123")

    def test_parse_articles_returns_list(self):
        articles = NewsAPIClient.parse_articles(MOCK_NEWSAPI_RESPONSE)
        self.assertIsInstance(articles, list)

    def test_parse_articles_correct_count(self):
        articles = NewsAPIClient.parse_articles(MOCK_NEWSAPI_RESPONSE)
        self.assertEqual(len(articles), 2)

    def test_parse_articles_returns_news_article_objects(self):
        articles = NewsAPIClient.parse_articles(MOCK_NEWSAPI_RESPONSE)
        for a in articles:
            self.assertIsInstance(a, NewsArticle)

    def test_parse_articles_extracts_title(self):
        articles = NewsAPIClient.parse_articles(MOCK_NEWSAPI_RESPONSE)
        titles = [a.title for a in articles]
        self.assertIn("Floods hit Nairobi after heavy rains", titles)

    def test_parse_articles_extracts_source(self):
        articles = NewsAPIClient.parse_articles(MOCK_NEWSAPI_RESPONSE)
        sources = [a.source for a in articles]
        self.assertIn("BBC News", sources)

    def test_parse_articles_skips_removed(self):
        raw = {
            "status": "ok",
            "articles": [
                {"title": "[Removed]", "url": "", "source": {"name": ""}},
                {"title": "Real Article", "url": "http://x.com", "source": {"name": "Test"}},
            ]
        }
        articles = NewsAPIClient.parse_articles(raw)
        titles = [a.title for a in articles]
        self.assertNotIn("[Removed]", titles)

    def test_parse_articles_skips_empty_title(self):
        raw = {
            "status": "ok",
            "articles": [
                {"title": "", "url": "http://x.com", "source": {"name": "Test"}},
            ]
        }
        articles = NewsAPIClient.parse_articles(raw)
        self.assertEqual(len(articles), 0)

    def test_parse_empty_response(self):
        articles = NewsAPIClient.parse_articles({"status": "ok", "articles": []})
        self.assertEqual(articles, [])

    @patch("module2_news.news_collector.requests.Session.get")
    def test_everything_makes_request(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NEWSAPI_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.client.everything("floods nairobi")
        self.assertTrue(mock_get.called)

    @patch("module2_news.news_collector.requests.Session.get")
    def test_top_headlines_makes_request(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NEWSAPI_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.client.top_headlines("floods")
        self.assertTrue(mock_get.called)


# ══════════════════════════════════════════════════════════════════════════════
# 6. RSSFallbackClient
# ══════════════════════════════════════════════════════════════════════════════

class TestRSSFallbackClient(unittest.TestCase):

    def setUp(self):
        self.client = RSSFallbackClient()

    def test_parse_rss_returns_list(self):
        articles = RSSFallbackClient._parse_rss(MOCK_RSS_XML, "https://bbc.com/rss")
        self.assertIsInstance(articles, list)

    def test_parse_rss_extracts_articles(self):
        articles = RSSFallbackClient._parse_rss(MOCK_RSS_XML, "https://bbc.com/rss")
        self.assertGreater(len(articles), 0)

    def test_parse_rss_extracts_title(self):
        articles = RSSFallbackClient._parse_rss(MOCK_RSS_XML, "https://bbc.com/rss")
        titles = [a.title for a in articles]
        self.assertIn("Breaking: Major floods in East Africa", titles)

    def test_parse_rss_extracts_link(self):
        articles = RSSFallbackClient._parse_rss(MOCK_RSS_XML, "https://bbc.com/rss")
        urls = [a.url for a in articles]
        self.assertTrue(any("bbc.com" in u for u in urls))

    def test_parse_rss_article_ids_unique(self):
        articles = RSSFallbackClient._parse_rss(MOCK_RSS_XML, "https://bbc.com/rss")
        ids = [a.article_id for a in articles]
        self.assertEqual(len(ids), len(set(ids)))

    def test_parse_rss_empty_xml(self):
        articles = RSSFallbackClient._parse_rss("", "https://bbc.com/rss")
        self.assertEqual(articles, [])

    def test_parse_rss_no_items(self):
        xml = "<rss><channel><title>Test</title></channel></rss>"
        articles = RSSFallbackClient._parse_rss(xml, "https://test.com/rss")
        self.assertEqual(articles, [])

    @patch("module2_news.news_collector.requests.get")
    def test_fetch_returns_list_on_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.text = MOCK_RSS_XML
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        articles = self.client.fetch("https://bbc.com/rss")
        self.assertIsInstance(articles, list)

    @patch("module2_news.news_collector.requests.get")
    def test_fetch_returns_empty_on_error(self, mock_get):
        import requests as req_lib
        mock_get.side_effect = req_lib.exceptions.ConnectionError()
        articles = self.client.fetch("https://bad-url.invalid/rss")
        self.assertEqual(articles, [])

    @patch("module2_news.news_collector.requests.get")
    def test_fetch_many_deduplicates(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.text = MOCK_RSS_XML
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        # Same feed twice — should deduplicate
        articles = self.client.fetch_many(
            ["https://bbc.com/rss", "https://bbc.com/rss"]
        )
        ids = [a.article_id for a in articles]
        self.assertEqual(len(ids), len(set(ids)))


# ══════════════════════════════════════════════════════════════════════════════
# 7. NewsCollector — no API key (RSS mode)
# ══════════════════════════════════════════════════════════════════════════════

class TestNewsCollectorRSSMode(unittest.TestCase):

    def setUp(self):
        self.collector = NewsCollector(api_key="", rss_feeds=["https://bbc.com/rss"])

    @patch("module2_news.news_collector.requests.get")
    def test_collect_returns_news_result(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.text = MOCK_RSS_XML
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.collector.collect(MockSearchQuery())
        self.assertIsInstance(result, NewsResult)

    @patch("module2_news.news_collector.requests.get")
    def test_collect_source_is_rss_fallback(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.text = MOCK_RSS_XML
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.collector.collect(MockSearchQuery())
        self.assertEqual(result.source_used, "rss_fallback")

    @patch("module2_news.news_collector.requests.get")
    def test_collect_articles_is_list(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.text = MOCK_RSS_XML
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.collector.collect(MockSearchQuery())
        self.assertIsInstance(result.articles, list)

    @patch("module2_news.news_collector.requests.get")
    def test_collect_by_string(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.text = MOCK_RSS_XML
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.collector.collect_by_string("floods nairobi")
        self.assertIsInstance(result, NewsResult)
        self.assertEqual(result.query, "floods nairobi")

    @patch("module2_news.news_collector.requests.get")
    def test_collect_no_location(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.text = MOCK_RSS_XML
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.collector.collect(MockSearchQueryNoLocation())
        self.assertIsInstance(result, NewsResult)

    @patch("module2_news.news_collector.requests.get")
    def test_rss_connection_error_returns_error_result(self, mock_get):
        import requests as req_lib
        mock_get.side_effect = req_lib.exceptions.ConnectionError()
        result = self.collector.collect_by_string("floods")
        self.assertIsInstance(result, NewsResult)


# ══════════════════════════════════════════════════════════════════════════════
# 8. NewsCollector — with NewsAPI key (mocked)
# ══════════════════════════════════════════════════════════════════════════════

class TestNewsCollectorAPIMode(unittest.TestCase):

    def setUp(self):
        self.collector = NewsCollector(api_key="fake_key_123")

    @patch("module2_news.news_collector.requests.Session.get")
    def test_collect_uses_newsapi(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NEWSAPI_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.collector.collect(MockSearchQuery())
        self.assertEqual(result.source_used, "newsapi")

    @patch("module2_news.news_collector.requests.Session.get")
    def test_collect_returns_articles(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NEWSAPI_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.collector.collect(MockSearchQuery())
        self.assertGreater(len(result.articles), 0)

    @patch("module2_news.news_collector.requests.Session.get")
    def test_articles_are_news_article_objects(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NEWSAPI_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.collector.collect(MockSearchQuery())
        for a in result.articles:
            self.assertIsInstance(a, NewsArticle)

    @patch("module2_news.news_collector.requests.Session.get")
    def test_articles_sorted_by_relevance(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NEWSAPI_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.collector.collect(MockSearchQuery())
        scores = [a.relevance_score for a in result.articles]
        self.assertEqual(scores, sorted(scores, reverse=True))

    @patch("module2_news.news_collector.requests.Session.get")
    def test_401_falls_back_to_rss(self, mock_get):
        import requests as req_lib
        mock_resp = MagicMock()
        mock_resp.status_code = 401
        http_err = req_lib.exceptions.HTTPError(response=mock_resp)
        mock_get.side_effect = http_err

        with patch.object(self.collector, "_collect_from_rss") as mock_rss:
            mock_rss.return_value = NewsResult(query="test", source_used="rss_fallback")
            result = self.collector.collect_by_string("test query")
            mock_rss.assert_called_once()

    @patch("module2_news.news_collector.requests.Session.get")
    def test_timeout_falls_back_to_rss(self, mock_get):
        import requests as req_lib
        mock_get.side_effect = req_lib.exceptions.Timeout()
        with patch.object(self.collector, "_collect_from_rss") as mock_rss:
            mock_rss.return_value = NewsResult(query="test", source_used="rss_fallback")
            result = self.collector.collect_by_string("test query")
            mock_rss.assert_called_once()

    @patch("module2_news.news_collector.requests.Session.get")
    def test_total_results_from_api(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_NEWSAPI_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        result = self.collector.collect(MockSearchQuery())
        self.assertEqual(result.total_results, 2)


# ══════════════════════════════════════════════════════════════════════════════
# 9. Score and sort
# ══════════════════════════════════════════════════════════════════════════════

class TestScoreAndSort(unittest.TestCase):

    def test_articles_sorted_descending(self):
        articles = [
            make_article(title="floods nairobi rain", description="flooding"),
            make_article(
                article_id="id2", title="weather update", description="sunny day",
                url="http://b.com"
            ),
        ]
        keywords = ["floods", "nairobi"]
        sorted_articles = NewsCollector._score_and_sort(articles, keywords)
        scores = [a.relevance_score for a in sorted_articles]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_all_articles_have_scores(self):
        articles = [make_article(), make_article(article_id="id2", url="http://b.com")]
        scored = NewsCollector._score_and_sort(articles, ["floods"])
        for a in scored:
            self.assertIsNotNone(a.relevance_score)

    def test_empty_list_returns_empty(self):
        result = NewsCollector._score_and_sort([], ["test"])
        self.assertEqual(result, [])


# ══════════════════════════════════════════════════════════════════════════════
# 10. Flask Blueprint
# ══════════════════════════════════════════════════════════════════════════════

class TestNewsBlueprintEndpoints(unittest.TestCase):

    def setUp(self):
        self.app = make_test_app()
        self.client = self.app.test_client()

    def test_health_returns_200(self):
        resp = self.client.get("/api/news/health")
        self.assertEqual(resp.status_code, 200)

    def test_health_returns_ok_status(self):
        data = self.client.get("/api/news/health").get_json()
        self.assertEqual(data["status"], "ok")

    def test_health_has_newsapi_configured_field(self):
        data = self.client.get("/api/news/health").get_json()
        self.assertIn("newsapi_configured", data)

    def test_get_missing_query_returns_400(self):
        self.assertEqual(self.client.get("/api/news").status_code, 400)

    def test_post_missing_query_returns_400(self):
        resp = self.client.post("/api/news", json={}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    def test_post_empty_query_returns_400(self):
        resp = self.client.post("/api/news", json={"query": ""}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    @patch("module2_news.news_collector._collector")
    def test_get_with_query_returns_200(self, mock_collector):
        mock_collector.collect_by_string.return_value = NewsResult(
            query="floods", articles=[], source_used="rss_fallback"
        )
        resp = self.client.get("/api/news?q=floods")
        self.assertEqual(resp.status_code, 200)

    @patch("module2_news.news_collector._collector")
    def test_post_with_query_returns_200(self, mock_collector):
        mock_collector.collect_by_string.return_value = NewsResult(
            query="floods nairobi", articles=[], source_used="rss_fallback"
        )
        resp = self.client.post(
            "/api/news",
            json={"query": "floods nairobi"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

    @patch("module2_news.news_collector._collector")
    def test_response_contains_articles_key(self, mock_collector):
        mock_collector.collect_by_string.return_value = NewsResult(
            query="test", articles=[make_article()], source_used="rss_fallback"
        )
        resp = self.client.get("/api/news?q=test")
        data = resp.get_json()
        self.assertIn("articles", data)

    @patch("module2_news.news_collector._collector")
    def test_response_contains_source_used(self, mock_collector):
        mock_collector.collect_by_string.return_value = NewsResult(
            query="test", source_used="rss_fallback"
        )
        resp = self.client.get("/api/news?q=test")
        data = resp.get_json()
        self.assertIn("source_used", data)

    def test_response_is_json(self):
        with patch("module2_news.news_collector._collector") as mock_collector:
            mock_collector.collect_by_string.return_value = NewsResult(query="test")
            resp = self.client.get("/api/news?q=test")
            self.assertIn("application/json", resp.content_type)


if __name__ == "__main__":
    unittest.main(verbosity=2)