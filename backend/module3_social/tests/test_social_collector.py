"""
test_social_collector.py — Full test suite for Module 3

Run from backend folder:
    python -m unittest module3_social.tests.test_social_collector -v
"""

import sys
import os
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from module3_social.social_collector import (
    SocialCollector,
    SocialPost,
    SocialResult,
    RedditPublicClient,
    RedditOAuthClient,
    TwitterClient,
    _make_post_id,
    _extract_hashtags,
    _score_relevance,
    _ts_to_iso,
    social_bp,
    PLATFORM_REDDIT,
    PLATFORM_TWITTER,
)
from flask import Flask


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_test_app():
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(social_bp)
    return app


def make_post(**kwargs):
    defaults = dict(
        post_id="abc123def456",
        platform=PLATFORM_REDDIT,
        author="testuser",
        content="Floods in Nairobi after heavy rains",
        url="https://reddit.com/r/kenya/abc123",
        created_at="2025-01-01T10:00:00+00:00",
        score=100,
        comment_count=25,
        subreddit="kenya",
    )
    defaults.update(kwargs)
    return SocialPost(**defaults)


MOCK_REDDIT_RESPONSE = {
    "data": {
        "children": [
            {
                "data": {
                    "id": "abc123",
                    "title": "Floods hit Nairobi after heavy rains",
                    "selftext": "Several areas flooded on Tuesday.",
                    "author": "kenyauser1",
                    "permalink": "/r/kenya/comments/abc123/floods/",
                    "score": 250,
                    "num_comments": 45,
                    "subreddit": "kenya",
                    "created_utc": 1735725600.0,
                }
            },
            {
                "data": {
                    "id": "def456",
                    "title": "Government responds to Nairobi flooding",
                    "selftext": "",
                    "author": "newsbot",
                    "permalink": "/r/worldnews/comments/def456/govt/",
                    "score": 180,
                    "num_comments": 30,
                    "subreddit": "worldnews",
                    "created_utc": 1735722000.0,
                }
            }
        ]
    }
}

MOCK_TWITTER_RESPONSE = {
    "data": [
        {
            "id": "1234567890",
            "text": "Massive floods in #Nairobi today. Residents urged to stay home. #Kenya #floods",
            "author_id": "user001",
            "created_at": "2025-01-01T10:00:00.000Z",
            "public_metrics": {
                "like_count": 500,
                "reply_count": 45,
                "retweet_count": 200,
            }
        },
        {
            "id": "9876543210",
            "text": "Nairobi flooding update: roads blocked, emergency services deployed",
            "author_id": "user002",
            "created_at": "2025-01-01T09:30:00.000Z",
            "public_metrics": {
                "like_count": 300,
                "reply_count": 20,
                "retweet_count": 150,
            }
        }
    ],
    "includes": {
        "users": [
            {"id": "user001", "username": "nairobiupdates"},
            {"id": "user002", "username": "kenyabreaking"},
        ]
    }
}


class MockSearchQuery:
    search_terms = "floods Nairobi"
    keywords = ["floods", "nairobi"]
    clean_query = "floods in Nairobi"
    location = None


# ══════════════════════════════════════════════════════════════════════════════
# 1. Helper functions
# ══════════════════════════════════════════════════════════════════════════════

class TestHelpers(unittest.TestCase):

    def test_make_post_id_returns_string(self):
        self.assertIsInstance(_make_post_id("reddit", "abc123"), str)

    def test_make_post_id_returns_12_chars(self):
        self.assertEqual(len(_make_post_id("reddit", "abc123")), 12)

    def test_make_post_id_same_inputs_same_output(self):
        self.assertEqual(
            _make_post_id("reddit", "abc123"),
            _make_post_id("reddit", "abc123")
        )

    def test_make_post_id_different_platforms_different_ids(self):
        self.assertNotEqual(
            _make_post_id("reddit", "abc123"),
            _make_post_id("twitter", "abc123")
        )

    def test_extract_hashtags_finds_hashtags(self):
        tags = _extract_hashtags("Floods in #Nairobi today #Kenya")
        self.assertIn("#Nairobi", tags)
        self.assertIn("#Kenya", tags)

    def test_extract_hashtags_empty_string(self):
        self.assertEqual(_extract_hashtags(""), [])

    def test_extract_hashtags_no_hashtags(self):
        self.assertEqual(_extract_hashtags("No hashtags here"), [])

    def test_extract_hashtags_returns_list(self):
        self.assertIsInstance(_extract_hashtags("test #tag"), list)

    def test_ts_to_iso_valid_timestamp(self):
        result = _ts_to_iso(1735725600.0)
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)

    def test_ts_to_iso_zero(self):
        result = _ts_to_iso(0)
        self.assertIsInstance(result, str)

    def test_ts_to_iso_invalid(self):
        result = _ts_to_iso("not_a_number")
        self.assertEqual(result, "")

    def test_score_relevance_full_match(self):
        post = make_post(content="floods hit nairobi hard")
        score = _score_relevance(post, ["floods", "nairobi"])
        self.assertGreater(score, 0.5)

    def test_score_relevance_no_match(self):
        post = make_post(content="sunny weather today")
        score = _score_relevance(post, ["floods", "nairobi"])
        self.assertEqual(score, 0.0)

    def test_score_relevance_empty_keywords(self):
        post = make_post()
        self.assertEqual(_score_relevance(post, []), 1.0)

    def test_score_relevance_between_zero_and_one(self):
        post = make_post(content="floods but not nairobi or anything else")
        score = _score_relevance(post, ["floods", "nairobi", "missing"])
        self.assertGreaterEqual(score, 0.0)
        self.assertLessEqual(score, 1.0)


# ══════════════════════════════════════════════════════════════════════════════
# 2. SocialPost dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestSocialPost(unittest.TestCase):

    def setUp(self):
        self.post = make_post()

    def test_to_dict_returns_dict(self):
        self.assertIsInstance(self.post.to_dict(), dict)

    def test_to_dict_has_required_keys(self):
        d = self.post.to_dict()
        for key in ["post_id", "platform", "author", "content", "url", "created_at"]:
            self.assertIn(key, d)

    def test_default_relevance_score(self):
        self.assertEqual(self.post.relevance_score, 0.0)

    def test_default_hashtags_empty(self):
        self.assertEqual(self.post.hashtags, [])

    def test_platform_is_string(self):
        self.assertIsInstance(self.post.platform, str)


# ══════════════════════════════════════════════════════════════════════════════
# 3. SocialResult dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestSocialResult(unittest.TestCase):

    def test_auto_generates_fetched_at(self):
        result = SocialResult(query="test")
        self.assertGreater(len(result.fetched_at), 0)

    def test_to_dict_has_required_keys(self):
        result = SocialResult(query="test")
        d = result.to_dict()
        for key in ["query", "posts", "total_posts", "platforms", "fetched_at", "error"]:
            self.assertIn(key, d)

    def test_posts_serialized_as_dicts(self):
        result = SocialResult(query="test", posts=[make_post()])
        d = result.to_dict()
        self.assertIsInstance(d["posts"][0], dict)

    def test_default_error_is_none(self):
        self.assertIsNone(SocialResult(query="test").error)

    def test_default_posts_is_empty_list(self):
        self.assertEqual(SocialResult(query="test").posts, [])

    def test_default_platforms_is_empty_list(self):
        self.assertEqual(SocialResult(query="test").platforms, [])


# ══════════════════════════════════════════════════════════════════════════════
# 4. RedditPublicClient
# ══════════════════════════════════════════════════════════════════════════════

class TestRedditPublicClient(unittest.TestCase):

    def setUp(self):
        self.client = RedditPublicClient()

    def test_parse_returns_list(self):
        posts = self.client._parse(MOCK_REDDIT_RESPONSE)
        self.assertIsInstance(posts, list)

    def test_parse_correct_count(self):
        posts = self.client._parse(MOCK_REDDIT_RESPONSE)
        self.assertEqual(len(posts), 2)

    def test_parse_returns_social_post_objects(self):
        posts = self.client._parse(MOCK_REDDIT_RESPONSE)
        for p in posts:
            self.assertIsInstance(p, SocialPost)

    def test_parse_extracts_title(self):
        posts = self.client._parse(MOCK_REDDIT_RESPONSE)
        titles = [p.content for p in posts]
        self.assertTrue(any("Floods hit Nairobi" in t for t in titles))

    def test_parse_platform_is_reddit(self):
        posts = self.client._parse(MOCK_REDDIT_RESPONSE)
        for p in posts:
            self.assertEqual(p.platform, PLATFORM_REDDIT)

    def test_parse_extracts_score(self):
        posts = self.client._parse(MOCK_REDDIT_RESPONSE)
        scores = [p.score for p in posts]
        self.assertIn(250, scores)

    def test_parse_extracts_subreddit(self):
        posts = self.client._parse(MOCK_REDDIT_RESPONSE)
        subreddits = [p.subreddit for p in posts]
        self.assertIn("kenya", subreddits)

    def test_parse_url_contains_reddit(self):
        posts = self.client._parse(MOCK_REDDIT_RESPONSE)
        for p in posts:
            self.assertIn("reddit.com", p.url)

    def test_parse_empty_response(self):
        posts = self.client._parse({"data": {"children": []}})
        self.assertEqual(posts, [])

    def test_parse_unique_post_ids(self):
        posts = self.client._parse(MOCK_REDDIT_RESPONSE)
        ids = [p.post_id for p in posts]
        self.assertEqual(len(ids), len(set(ids)))

    @patch("module3_social.social_collector.requests.get")
    def test_search_returns_list(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_REDDIT_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        posts = self.client.search("floods nairobi")
        self.assertIsInstance(posts, list)

    @patch("module3_social.social_collector.requests.get")
    def test_search_timeout_returns_empty(self, mock_get):
        import requests as req_lib
        mock_get.side_effect = req_lib.exceptions.Timeout()
        posts = self.client.search("floods nairobi")
        self.assertEqual(posts, [])

    @patch("module3_social.social_collector.requests.get")
    def test_search_connection_error_returns_empty(self, mock_get):
        import requests as req_lib
        mock_get.side_effect = req_lib.exceptions.ConnectionError()
        posts = self.client.search("floods nairobi")
        self.assertEqual(posts, [])


# ══════════════════════════════════════════════════════════════════════════════
# 5. RedditOAuthClient
# ══════════════════════════════════════════════════════════════════════════════

class TestRedditOAuthClient(unittest.TestCase):

    def setUp(self):
        self.client = RedditOAuthClient("client_id", "client_secret", "TestAgent/1.0")

    @patch("module3_social.social_collector.requests.post")
    def test_get_token_returns_token(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"access_token": "test_token_xyz", "expires_in": 3600}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        token = self.client._get_token()
        self.assertEqual(token, "test_token_xyz")

    @patch("module3_social.social_collector.requests.post")
    def test_get_token_caches_token(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"access_token": "cached_token", "expires_in": 3600}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        self.client._get_token()
        self.client._get_token()
        self.assertEqual(mock_post.call_count, 1)

    @patch("module3_social.social_collector.requests.post")
    def test_get_token_failure_returns_none(self, mock_post):
        import requests as req_lib
        mock_post.side_effect = req_lib.exceptions.ConnectionError()
        token = self.client._get_token()
        self.assertIsNone(token)

    @patch("module3_social.social_collector.requests.get")
    @patch("module3_social.social_collector.requests.post")
    def test_search_with_valid_token(self, mock_post, mock_get):
        mock_token_resp = MagicMock()
        mock_token_resp.json.return_value = {"access_token": "tok", "expires_in": 3600}
        mock_token_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_token_resp

        mock_search_resp = MagicMock()
        mock_search_resp.json.return_value = MOCK_REDDIT_RESPONSE
        mock_search_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_search_resp

        posts = self.client.search("floods nairobi")
        self.assertIsInstance(posts, list)


# ══════════════════════════════════════════════════════════════════════════════
# 6. TwitterClient
# ══════════════════════════════════════════════════════════════════════════════

class TestTwitterClient(unittest.TestCase):

    def setUp(self):
        self.client = TwitterClient(bearer_token="test_bearer_token")

    def test_parse_returns_list(self):
        posts = self.client._parse(MOCK_TWITTER_RESPONSE)
        self.assertIsInstance(posts, list)

    def test_parse_correct_count(self):
        posts = self.client._parse(MOCK_TWITTER_RESPONSE)
        self.assertEqual(len(posts), 2)

    def test_parse_platform_is_twitter(self):
        posts = self.client._parse(MOCK_TWITTER_RESPONSE)
        for p in posts:
            self.assertEqual(p.platform, PLATFORM_TWITTER)

    def test_parse_extracts_content(self):
        posts = self.client._parse(MOCK_TWITTER_RESPONSE)
        contents = [p.content for p in posts]
        self.assertTrue(any("Nairobi" in c for c in contents))

    def test_parse_resolves_username(self):
        posts = self.client._parse(MOCK_TWITTER_RESPONSE)
        authors = [p.author for p in posts]
        self.assertIn("nairobiupdates", authors)

    def test_parse_extracts_likes_as_score(self):
        posts = self.client._parse(MOCK_TWITTER_RESPONSE)
        scores = [p.score for p in posts]
        self.assertIn(500, scores)

    def test_parse_extracts_hashtags(self):
        posts = self.client._parse(MOCK_TWITTER_RESPONSE)
        all_tags = []
        for p in posts:
            all_tags.extend(p.hashtags)
        self.assertIn("#Nairobi", all_tags)

    def test_parse_url_contains_twitter(self):
        posts = self.client._parse(MOCK_TWITTER_RESPONSE)
        for p in posts:
            self.assertIn("twitter.com", p.url)

    def test_parse_empty_response(self):
        posts = self.client._parse({})
        self.assertEqual(posts, [])

    @patch("module3_social.social_collector.requests.Session.get")
    def test_search_returns_list(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = MOCK_TWITTER_RESPONSE
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp
        posts = self.client.search("floods nairobi")
        self.assertIsInstance(posts, list)

    @patch("module3_social.social_collector.requests.Session.get")
    def test_search_timeout_returns_empty(self, mock_get):
        import requests as req_lib
        mock_get.side_effect = req_lib.exceptions.Timeout()
        posts = self.client.search("floods nairobi")
        self.assertEqual(posts, [])

    @patch("module3_social.social_collector.requests.Session.get")
    def test_search_connection_error_returns_empty(self, mock_get):
        import requests as req_lib
        mock_get.side_effect = req_lib.exceptions.ConnectionError()
        posts = self.client.search("floods")
        self.assertEqual(posts, [])


# ══════════════════════════════════════════════════════════════════════════════
# 7. SocialCollector
# ══════════════════════════════════════════════════════════════════════════════

class TestSocialCollector(unittest.TestCase):

    def setUp(self):
        self.collector = SocialCollector(
            reddit_client_id="",
            reddit_client_secret="",
            twitter_bearer_token="",
        )

    def test_returns_social_result(self):
        with patch.object(self.collector._reddit, "search", return_value=[]):
            result = self.collector.collect(MockSearchQuery())
            self.assertIsInstance(result, SocialResult)

    def test_collect_by_string_returns_social_result(self):
        with patch.object(self.collector._reddit, "search", return_value=[]):
            result = self.collector.collect_by_string("floods nairobi")
            self.assertIsInstance(result, SocialResult)

    def test_collect_query_preserved(self):
        with patch.object(self.collector._reddit, "search", return_value=[]):
            result = self.collector.collect_by_string("floods nairobi")
            self.assertEqual(result.query, "floods nairobi")

    def test_reddit_posts_included(self):
        posts = [make_post(), make_post(post_id="id2", url="http://b.com")]
        with patch.object(self.collector._reddit, "search", return_value=posts):
            result = self.collector.collect_by_string("floods")
            self.assertEqual(len(result.posts), 2)

    def test_platform_reddit_in_platforms(self):
        posts = [make_post()]
        with patch.object(self.collector._reddit, "search", return_value=posts):
            result = self.collector.collect_by_string("floods")
            self.assertIn(PLATFORM_REDDIT, result.platforms)

    def test_posts_sorted_by_relevance(self):
        posts = [
            make_post(content="floods nairobi rain"),
            make_post(post_id="id2", url="http://b.com", content="unrelated topic"),
        ]
        with patch.object(self.collector._reddit, "search", return_value=posts):
            result = self.collector.collect_by_string("floods nairobi")
            scores = [p.relevance_score for p in result.posts]
            self.assertEqual(scores, sorted(scores, reverse=True))

    def test_reddit_error_returns_result_not_exception(self):
        with patch.object(self.collector._reddit, "search", side_effect=Exception("fail")):
            result = self.collector.collect_by_string("floods")
            self.assertIsInstance(result, SocialResult)

    def test_twitter_disabled_when_no_token(self):
        self.assertFalse(self.collector._twitter_enabled)

    def test_total_posts_matches_posts_length(self):
        posts = [make_post()]
        with patch.object(self.collector._reddit, "search", return_value=posts):
            result = self.collector.collect_by_string("floods")
            self.assertEqual(result.total_posts, len(result.posts))

    def test_collect_with_twitter_enabled(self):
        collector = SocialCollector(twitter_bearer_token="fake_token")
        reddit_posts = [make_post()]
        twitter_posts = [make_post(post_id="tw1", platform=PLATFORM_TWITTER, url="http://twitter.com/1")]

        with patch.object(collector._reddit, "search", return_value=reddit_posts):
            with patch.object(collector._twitter, "search", return_value=twitter_posts):
                result = collector.collect_by_string("floods nairobi")
                platforms = result.platforms
                self.assertIn(PLATFORM_REDDIT, platforms)
                self.assertIn(PLATFORM_TWITTER, platforms)


# ══════════════════════════════════════════════════════════════════════════════
# 8. Flask Blueprint
# ══════════════════════════════════════════════════════════════════════════════

class TestSocialBlueprintEndpoints(unittest.TestCase):

    def setUp(self):
        self.app = make_test_app()
        self.client = self.app.test_client()

    def test_health_returns_200(self):
        resp = self.client.get("/api/social/health")
        self.assertEqual(resp.status_code, 200)

    def test_health_returns_ok_status(self):
        data = self.client.get("/api/social/health").get_json()
        self.assertEqual(data["status"], "ok")

    def test_health_has_platform_fields(self):
        data = self.client.get("/api/social/health").get_json()
        self.assertIn("reddit_configured", data)
        self.assertIn("twitter_configured", data)

    def test_get_missing_query_returns_400(self):
        self.assertEqual(self.client.get("/api/social").status_code, 400)

    def test_post_missing_query_returns_400(self):
        resp = self.client.post("/api/social", json={}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    def test_post_empty_query_returns_400(self):
        resp = self.client.post("/api/social", json={"query": ""}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    @patch("module3_social.social_collector._collector")
    def test_get_with_query_returns_200(self, mock_collector):
        mock_collector.collect_by_string.return_value = SocialResult(
            query="floods", posts=[], platforms=[]
        )
        resp = self.client.get("/api/social?q=floods")
        self.assertEqual(resp.status_code, 200)

    @patch("module3_social.social_collector._collector")
    def test_post_with_query_returns_200(self, mock_collector):
        mock_collector.collect_by_string.return_value = SocialResult(
            query="floods nairobi", posts=[], platforms=[]
        )
        resp = self.client.post(
            "/api/social",
            json={"query": "floods nairobi"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

    @patch("module3_social.social_collector._collector")
    def test_response_contains_posts_key(self, mock_collector):
        mock_collector.collect_by_string.return_value = SocialResult(
            query="test", posts=[make_post()], platforms=[PLATFORM_REDDIT]
        )
        data = self.client.get("/api/social?q=test").get_json()
        self.assertIn("posts", data)

    @patch("module3_social.social_collector._collector")
    def test_response_contains_platforms_key(self, mock_collector):
        mock_collector.collect_by_string.return_value = SocialResult(
            query="test", platforms=[PLATFORM_REDDIT]
        )
        data = self.client.get("/api/social?q=test").get_json()
        self.assertIn("platforms", data)

    def test_response_is_json(self):
        with patch("module3_social.social_collector._collector") as mock_collector:
            mock_collector.collect_by_string.return_value = SocialResult(query="test")
            resp = self.client.get("/api/social?q=test")
            self.assertIn("application/json", resp.content_type)


if __name__ == "__main__":
    unittest.main(verbosity=2)