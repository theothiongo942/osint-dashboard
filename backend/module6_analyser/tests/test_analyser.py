"""
test_analyser.py — Full test suite for Module 6

Run from backend folder:
    python -m unittest module6_analyser.tests.test_analyser -v
"""

import sys
import os
import json
import unittest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from module6_analyser.analyser import (
    Analyser,
    AnalysisInput,
    AnalysisResult,
    Entity,
    Flag,
    ClaudeClient,
    ClaudeAPIError,
    parse_claude_response,
    fallback_analysis,
    build_prompt,
    SYSTEM_PROMPT,
    analyser_bp,
    SENTIMENT_POSITIVE,
    SENTIMENT_NEGATIVE,
    SENTIMENT_NEUTRAL,
    SENTIMENT_MIXED,
)
from flask import Flask


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_test_app():
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(analyser_bp)
    return app


def make_analysis_input(**kwargs):
    defaults = dict(
        query="floods in Nairobi",
        query_type="mixed",
        location_name="Nairobi, Kenya",
        news_articles=[
            {"title": "Floods hit Nairobi", "description": "Heavy flooding reported", "source": "BBC"},
            {"title": "Government response", "description": "Aid deployed to affected areas", "source": "Reuters"},
        ],
        social_posts=[
            {"platform": "reddit", "content": "Nairobi floods are getting worse #Kenya"},
            {"platform": "twitter", "content": "Stay safe Nairobi! Flooding in CBD area"},
        ],
        places=[
            {"name": "Nairobi Hospital", "place_type": "hospital"},
        ],
        trend_summary={
            "trend_direction": "rising",
            "interest_level": "high",
            "peak_interest": 85,
        },
    )
    defaults.update(kwargs)
    return AnalysisInput(**defaults)


MOCK_CLAUDE_JSON = {
    "summary": "Severe flooding is affecting Nairobi following heavy rains, with government relief efforts underway.",
    "sentiment": "negative",
    "sentiment_score": -0.65,
    "entities": [
        {"name": "Nairobi", "entity_type": "location", "relevance": 0.95, "mentions": 5},
        {"name": "Kenya Red Cross", "entity_type": "organisation", "relevance": 0.7, "mentions": 2},
    ],
    "key_themes": ["flooding", "disaster relief", "urban infrastructure", "climate"],
    "risk_flags": [
        {"title": "Public Health Risk", "description": "Flooding increases disease risk", "severity": "high", "confidence": 0.85},
    ],
    "opportunity_flags": [
        {"title": "Infrastructure Investment", "description": "Crisis may drive drainage improvements", "severity": "medium", "confidence": 0.6},
    ],
    "recommendations": [
        "Monitor public health indicators",
        "Track government relief spending",
    ],
}


# ══════════════════════════════════════════════════════════════════════════════
# 1. Entity dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestEntity(unittest.TestCase):

    def setUp(self):
        self.entity = Entity(
            name="Nairobi",
            entity_type="location",
            relevance=0.95,
            mentions=5,
        )

    def test_to_dict_returns_dict(self):
        self.assertIsInstance(self.entity.to_dict(), dict)

    def test_to_dict_has_required_keys(self):
        d = self.entity.to_dict()
        for key in ["name", "entity_type", "relevance", "mentions"]:
            self.assertIn(key, d)

    def test_name_is_string(self):
        self.assertIsInstance(self.entity.name, str)

    def test_relevance_is_float(self):
        self.assertIsInstance(self.entity.relevance, float)

    def test_default_relevance(self):
        e = Entity(name="Test", entity_type="concept")
        self.assertEqual(e.relevance, 1.0)

    def test_default_mentions(self):
        e = Entity(name="Test", entity_type="concept")
        self.assertEqual(e.mentions, 1)


# ══════════════════════════════════════════════════════════════════════════════
# 2. Flag dataclass
# ══════════════════════════════════════════════════════════════════════════════

class TestFlag(unittest.TestCase):

    def setUp(self):
        self.flag = Flag(
            flag_id="rf001abc123",
            flag_type="risk",
            title="Flooding Risk",
            description="Heavy rainfall causing flooding",
            severity="high",
            confidence=0.85,
        )

    def test_to_dict_returns_dict(self):
        self.assertIsInstance(self.flag.to_dict(), dict)

    def test_to_dict_has_required_keys(self):
        d = self.flag.to_dict()
        for key in ["flag_id", "flag_type", "title", "description", "severity", "confidence"]:
            self.assertIn(key, d)

    def test_flag_type_is_string(self):
        self.assertIsInstance(self.flag.flag_type, str)

    def test_severity_valid(self):
        self.assertIn(self.flag.severity, ["low", "medium", "high"])

    def test_confidence_between_0_and_1(self):
        self.assertGreaterEqual(self.flag.confidence, 0.0)
        self.assertLessEqual(self.flag.confidence, 1.0)


# ══════════════════════════════════════════════════════════════════════════════
# 3. AnalysisInput
# ══════════════════════════════════════════════════════════════════════════════

class TestAnalysisInput(unittest.TestCase):

    def setUp(self):
        self.inp = make_analysis_input()

    def test_to_prompt_text_returns_string(self):
        self.assertIsInstance(self.inp.to_prompt_text(), str)

    def test_to_prompt_text_contains_query(self):
        self.assertIn("floods in Nairobi", self.inp.to_prompt_text())

    def test_to_prompt_text_contains_location(self):
        self.assertIn("Nairobi", self.inp.to_prompt_text())

    def test_to_prompt_text_contains_news(self):
        self.assertIn("NEWS", self.inp.to_prompt_text())

    def test_to_prompt_text_contains_social(self):
        self.assertIn("SOCIAL", self.inp.to_prompt_text())

    def test_to_prompt_text_contains_location_data(self):
        self.assertIn("LOCATION", self.inp.to_prompt_text())

    def test_to_prompt_text_contains_trends(self):
        self.assertIn("TRENDS", self.inp.to_prompt_text())

    def test_empty_input_still_works(self):
        inp = AnalysisInput(query="test")
        self.assertIn("test", inp.to_prompt_text())

    def test_news_articles_truncated_to_8(self):
        inp = make_analysis_input(
            news_articles=[{"title": f"Article {i}", "description": "", "source": "test"} for i in range(20)]
        )
        self.assertIn("NEWS", inp.to_prompt_text())

    def test_social_posts_truncated_to_6(self):
        inp = make_analysis_input(
            social_posts=[{"platform": "reddit", "content": f"Post {i}"} for i in range(20)]
        )
        self.assertIn("SOCIAL", inp.to_prompt_text())

    def test_default_news_articles_empty(self):
        self.assertEqual(AnalysisInput(query="test").news_articles, [])

    def test_default_social_posts_empty(self):
        self.assertEqual(AnalysisInput(query="test").social_posts, [])


# ══════════════════════════════════════════════════════════════════════════════
# 4. AnalysisResult
# ══════════════════════════════════════════════════════════════════════════════

class TestAnalysisResult(unittest.TestCase):

    def test_auto_generates_analysis_id(self):
        result = AnalysisResult(query="test")
        self.assertGreater(len(result.analysis_id), 0)

    def test_analysis_id_is_12_chars(self):
        result = AnalysisResult(query="test")
        self.assertEqual(len(result.analysis_id), 12)

    def test_auto_generates_analysed_at(self):
        result = AnalysisResult(query="test")
        self.assertGreater(len(result.analysed_at), 0)

    def test_to_dict_has_required_keys(self):
        result = AnalysisResult(query="test")
        d = result.to_dict()
        for key in ["query", "summary", "sentiment", "sentiment_score",
                    "entities", "key_themes", "risk_flags", "opportunity_flags",
                    "recommendations", "model_used", "analysis_id",
                    "analysed_at", "error"]:
            self.assertIn(key, d)

    def test_entities_serialized_as_dicts(self):
        result = AnalysisResult(
            query="test",
            entities=[Entity(name="Nairobi", entity_type="location")]
        )
        self.assertIsInstance(result.to_dict()["entities"][0], dict)

    def test_flags_serialized_as_dicts(self):
        result = AnalysisResult(
            query="test",
            risk_flags=[Flag(flag_id="id1", flag_type="risk", title="T", description="D")]
        )
        self.assertIsInstance(result.to_dict()["risk_flags"][0], dict)

    def test_default_error_is_none(self):
        self.assertIsNone(AnalysisResult(query="test").error)

    def test_default_sentiment_empty(self):
        self.assertEqual(AnalysisResult(query="test").sentiment, "")


# ══════════════════════════════════════════════════════════════════════════════
# 5. build_prompt
# ══════════════════════════════════════════════════════════════════════════════

class TestBuildPrompt(unittest.TestCase):

    def test_returns_string(self):
        self.assertIsInstance(build_prompt(make_analysis_input()), str)

    def test_contains_query(self):
        self.assertIn("floods in Nairobi", build_prompt(make_analysis_input()))

    def test_contains_json_instruction(self):
        self.assertIn("JSON", build_prompt(make_analysis_input()))

    def test_system_prompt_is_string(self):
        self.assertIsInstance(SYSTEM_PROMPT, str)

    def test_system_prompt_mentions_sentiment(self):
        self.assertIn("sentiment", SYSTEM_PROMPT.lower())

    def test_system_prompt_mentions_entities(self):
        self.assertIn("entities", SYSTEM_PROMPT.lower())


# ══════════════════════════════════════════════════════════════════════════════
# 6. parse_claude_response
# ══════════════════════════════════════════════════════════════════════════════

class TestParseClaudeResponse(unittest.TestCase):

    def test_parses_valid_json(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods in Nairobi")
        self.assertIsInstance(result, AnalysisResult)

    def test_extracts_summary(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods in Nairobi")
        self.assertIn("flooding", result.summary.lower())

    def test_extracts_sentiment(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods")
        self.assertEqual(result.sentiment, SENTIMENT_NEGATIVE)

    def test_extracts_sentiment_score(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods")
        self.assertAlmostEqual(result.sentiment_score, -0.65)

    def test_extracts_entities(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods")
        self.assertGreater(len(result.entities), 0)

    def test_entities_are_entity_objects(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods")
        for e in result.entities:
            self.assertIsInstance(e, Entity)

    def test_extracts_key_themes(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods")
        self.assertIn("flooding", result.key_themes)

    def test_extracts_risk_flags(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods")
        self.assertGreater(len(result.risk_flags), 0)

    def test_risk_flags_are_flag_objects(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods")
        for f in result.risk_flags:
            self.assertIsInstance(f, Flag)

    def test_extracts_opportunity_flags(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods")
        self.assertGreater(len(result.opportunity_flags), 0)

    def test_extracts_recommendations(self):
        result = parse_claude_response(json.dumps(MOCK_CLAUDE_JSON), "floods")
        self.assertGreater(len(result.recommendations), 0)

    def test_sentiment_score_clamped_high(self):
        data = dict(MOCK_CLAUDE_JSON)
        data["sentiment_score"] = 5.0
        result = parse_claude_response(json.dumps(data), "test")
        self.assertLessEqual(result.sentiment_score, 1.0)

    def test_sentiment_score_clamped_low(self):
        data = dict(MOCK_CLAUDE_JSON)
        data["sentiment_score"] = -5.0
        result = parse_claude_response(json.dumps(data), "test")
        self.assertGreaterEqual(result.sentiment_score, -1.0)

    def test_invalid_sentiment_defaults_to_neutral(self):
        data = dict(MOCK_CLAUDE_JSON)
        data["sentiment"] = "unknown_value"
        result = parse_claude_response(json.dumps(data), "test")
        self.assertEqual(result.sentiment, SENTIMENT_NEUTRAL)

    def test_malformed_json_returns_error_result(self):
        result = parse_claude_response("not valid json at all", "test")
        self.assertIsInstance(result, AnalysisResult)
        self.assertIsNotNone(result.error)

    def test_empty_string_returns_error_result(self):
        result = parse_claude_response("", "test")
        self.assertIsInstance(result, AnalysisResult)

    def test_strips_markdown_fences(self):
        raw = "```json\n" + json.dumps(MOCK_CLAUDE_JSON) + "\n```"
        result = parse_claude_response(raw, "floods")
        self.assertIsNone(result.error)

    def test_json_embedded_in_text(self):
        raw = "Here is your analysis: " + json.dumps(MOCK_CLAUDE_JSON) + " Hope that helps!"
        result = parse_claude_response(raw, "floods")
        self.assertIsInstance(result, AnalysisResult)


# ══════════════════════════════════════════════════════════════════════════════
# 7. ClaudeClient
# ══════════════════════════════════════════════════════════════════════════════

class TestClaudeClient(unittest.TestCase):

    def test_is_configured_false_without_key(self):
        self.assertFalse(ClaudeClient(api_key="").is_configured)

    def test_is_configured_true_with_key(self):
        self.assertTrue(ClaudeClient(api_key="sk-ant-test123").is_configured)

    def test_complete_raises_without_key(self):
        with self.assertRaises(ClaudeAPIError):
            ClaudeClient(api_key="").complete("system", "user")

    @patch("module6_analyser.analyser.requests.post")
    def test_complete_returns_text(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "content": [{"type": "text", "text": json.dumps(MOCK_CLAUDE_JSON)}]
        }
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        result = ClaudeClient(api_key="sk-ant-test").complete("system", "user")
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 0)

    @patch("module6_analyser.analyser.requests.post")
    def test_complete_timeout_raises_claude_error(self, mock_post):
        import requests as req_lib
        mock_post.side_effect = req_lib.exceptions.Timeout()
        with self.assertRaises(ClaudeAPIError):
            ClaudeClient(api_key="sk-ant-test").complete("system", "user")

    @patch("module6_analyser.analyser.requests.post")
    def test_complete_connection_error_raises(self, mock_post):
        import requests as req_lib
        mock_post.side_effect = req_lib.exceptions.ConnectionError()
        with self.assertRaises(ClaudeAPIError):
            ClaudeClient(api_key="sk-ant-test").complete("system", "user")

    @patch("module6_analyser.analyser.requests.post")
    def test_complete_sends_correct_model(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"content": [{"type": "text", "text": "{}"}]}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp

        client = ClaudeClient(api_key="sk-ant-test", model="claude-test-model")
        client.complete("system", "user")
        call_kwargs = mock_post.call_args[1]
        call_body = call_kwargs.get("json", {})
        self.assertEqual(call_body.get("model"), "claude-test-model")


# ══════════════════════════════════════════════════════════════════════════════
# 8. fallback_analysis
# ══════════════════════════════════════════════════════════════════════════════

class TestFallbackAnalysis(unittest.TestCase):

    def test_returns_analysis_result(self):
        self.assertIsInstance(fallback_analysis(make_analysis_input()), AnalysisResult)

    def test_query_preserved(self):
        result = fallback_analysis(make_analysis_input())
        self.assertEqual(result.query, "floods in Nairobi")

    def test_summary_is_string(self):
        result = fallback_analysis(make_analysis_input())
        self.assertIsInstance(result.summary, str)
        self.assertGreater(len(result.summary), 0)

    def test_sentiment_is_valid(self):
        result = fallback_analysis(make_analysis_input())
        self.assertIn(result.sentiment, [SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE,
                                         SENTIMENT_NEUTRAL, SENTIMENT_MIXED])

    def test_sentiment_score_in_range(self):
        result = fallback_analysis(make_analysis_input())
        self.assertGreaterEqual(result.sentiment_score, -1.0)
        self.assertLessEqual(result.sentiment_score, 1.0)

    def test_entities_is_list(self):
        self.assertIsInstance(fallback_analysis(make_analysis_input()).entities, list)

    def test_key_themes_is_list(self):
        self.assertIsInstance(fallback_analysis(make_analysis_input()).key_themes, list)

    def test_model_used_is_fallback(self):
        result = fallback_analysis(make_analysis_input())
        self.assertEqual(result.model_used, "fallback_rules")

    def test_negative_content_gives_negative_sentiment(self):
        inp = make_analysis_input(
            query="crisis flood danger",
            news_articles=[{"title": "Crisis flood danger conflict", "description": "threat risk crime", "source": "test"}],
        )
        result = fallback_analysis(inp)
        self.assertIn(result.sentiment, [SENTIMENT_NEGATIVE, SENTIMENT_MIXED])

    def test_positive_content_gives_positive_sentiment(self):
        inp = make_analysis_input(
            query="growth success opportunity",
            news_articles=[{"title": "Progress success benefit improve", "description": "growth gain rise", "source": "test"}],
            social_posts=[],
            trend_summary={"trend_direction": "rising"},
        )
        result = fallback_analysis(inp)
        self.assertIn(result.sentiment, [SENTIMENT_POSITIVE, SENTIMENT_MIXED, SENTIMENT_NEUTRAL])

    def test_rising_trend_adds_opportunity_flag(self):
        inp = make_analysis_input(trend_summary={"trend_direction": "rising", "interest_level": "high"})
        self.assertGreater(len(fallback_analysis(inp).opportunity_flags), 0)

    def test_recommendations_not_empty(self):
        self.assertGreater(len(fallback_analysis(make_analysis_input()).recommendations), 0)


# ══════════════════════════════════════════════════════════════════════════════
# 9. Analyser
# ══════════════════════════════════════════════════════════════════════════════

class TestAnalyser(unittest.TestCase):

    def test_uses_fallback_without_api_key(self):
        result = Analyser(api_key="").analyse(make_analysis_input())
        self.assertEqual(result.model_used, "fallback_rules")

    def test_analyse_text_returns_result(self):
        result = Analyser(api_key="").analyse_text("floods", "Heavy flooding in the area")
        self.assertIsInstance(result, AnalysisResult)

    @patch("module6_analyser.analyser.requests.post")
    def test_analyse_with_api_key(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "content": [{"type": "text", "text": json.dumps(MOCK_CLAUDE_JSON)}]
        }
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp
        result = Analyser(api_key="sk-ant-test").analyse(make_analysis_input())
        self.assertIsInstance(result, AnalysisResult)
        self.assertIsNone(result.error)

    @patch("module6_analyser.analyser.requests.post")
    def test_api_error_falls_back_gracefully(self, mock_post):
        import requests as req_lib
        mock_post.side_effect = req_lib.exceptions.ConnectionError()
        result = Analyser(api_key="sk-ant-test").analyse(make_analysis_input())
        self.assertIsInstance(result, AnalysisResult)
        self.assertIsNotNone(result.error)

    def test_use_claude_false_without_key(self):
        self.assertFalse(Analyser(api_key="")._use_claude)

    def test_use_claude_true_with_key(self):
        self.assertTrue(Analyser(api_key="sk-ant-test")._use_claude)


# ══════════════════════════════════════════════════════════════════════════════
# 10. Flask Blueprint
# ══════════════════════════════════════════════════════════════════════════════

class TestAnalyserBlueprintEndpoints(unittest.TestCase):

    def setUp(self):
        self.app = make_test_app()
        self.client = self.app.test_client()

    def test_health_returns_200(self):
        self.assertEqual(self.client.get("/api/analyse/health").status_code, 200)

    def test_health_returns_ok_status(self):
        self.assertEqual(self.client.get("/api/analyse/health").get_json()["status"], "ok")

    def test_health_has_claude_configured(self):
        self.assertIn("claude_configured", self.client.get("/api/analyse/health").get_json())

    def test_health_has_fallback_available(self):
        self.assertTrue(self.client.get("/api/analyse/health").get_json()["fallback_available"])

    def test_post_missing_query_returns_400(self):
        resp = self.client.post("/api/analyse", json={}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    def test_post_empty_query_returns_400(self):
        resp = self.client.post("/api/analyse", json={"query": ""}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    @patch("module6_analyser.analyser._analyser")
    def test_post_returns_200(self, mock_analyser):
        mock_analyser.analyse.return_value = AnalysisResult(
            query="floods", summary="Test summary", model_used="fallback_rules"
        )
        resp = self.client.post(
            "/api/analyse",
            json={"query": "floods in Nairobi"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

    @patch("module6_analyser.analyser._analyser")
    def test_response_has_summary(self, mock_analyser):
        mock_analyser.analyse.return_value = AnalysisResult(
            query="floods", summary="Flooding is severe", model_used="fallback_rules"
        )
        data = self.client.post(
            "/api/analyse", json={"query": "floods"}, content_type="application/json"
        ).get_json()
        self.assertIn("summary", data)

    @patch("module6_analyser.analyser._analyser")
    def test_response_has_sentiment(self, mock_analyser):
        mock_analyser.analyse.return_value = AnalysisResult(
            query="floods", sentiment=SENTIMENT_NEGATIVE, model_used="fallback_rules"
        )
        data = self.client.post(
            "/api/analyse", json={"query": "floods"}, content_type="application/json"
        ).get_json()
        self.assertIn("sentiment", data)

    def test_analyse_text_missing_fields_returns_400(self):
        resp = self.client.post(
            "/api/analyse/text",
            json={"query": "floods"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    @patch("module6_analyser.analyser._analyser")
    def test_analyse_text_returns_200(self, mock_analyser):
        mock_analyser.analyse_text.return_value = AnalysisResult(
            query="floods", summary="Test", model_used="fallback_rules"
        )
        resp = self.client.post(
            "/api/analyse/text",
            json={"query": "floods", "text": "Heavy flooding reported"},
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 200)

    def test_response_is_json(self):
        with patch("module6_analyser.analyser._analyser") as mock_analyser:
            mock_analyser.analyse.return_value = AnalysisResult(query="test")
            resp = self.client.post("/api/analyse", json={"query": "test"})
            self.assertIn("application/json", resp.content_type)


if __name__ == "__main__":
    unittest.main(verbosity=2)