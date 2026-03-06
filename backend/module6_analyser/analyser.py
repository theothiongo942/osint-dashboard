"""
module6_analyser/analyser.py
Module 6 — Claude AI Analyser

Responsibilities:
  - Accept collected data from Modules 2-5
  - Build a structured prompt and send to Claude API
  - Parse the response into structured fields:
      summary, sentiment score, key entities,
      trends, risk flags, opportunity flags
  - Expose a Flask Blueprint at /api/analyse
"""

from __future__ import annotations

import json
import logging
import hashlib
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Optional

import requests
from flask import Blueprint, jsonify, request

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import config

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────

ANTHROPIC_API_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"

SENTIMENT_POSITIVE = "positive"
SENTIMENT_NEGATIVE = "negative"
SENTIMENT_NEUTRAL  = "neutral"
SENTIMENT_MIXED    = "mixed"


# ── Dataclasses ───────────────────────────────────────────────────────────────

@dataclass
class Entity:
    """A named entity extracted from the analysed content."""
    name: str
    entity_type: str    # person, organisation, location, event, concept
    relevance: float = 1.0
    mentions: int = 1

    def to_dict(self):
        return asdict(self)


@dataclass
class Flag:
    """A risk or opportunity flag raised by the analysis."""
    flag_id: str
    flag_type: str      # "risk" or "opportunity"
    title: str
    description: str
    severity: str = "medium"   # low, medium, high
    confidence: float = 0.7

    def to_dict(self):
        return asdict(self)


@dataclass
class AnalysisInput:
    """
    Bundled input passed to the Analyser.
    Collects outputs from all previous modules.
    """
    query: str
    query_type: str = "topic"
    location_name: str = ""
    news_articles: list = field(default_factory=list)
    social_posts: list = field(default_factory=list)
    places: list = field(default_factory=list)
    trend_summary: dict = field(default_factory=dict)

    def to_prompt_text(self) -> str:
        """Convert input data into a readable text block for the prompt."""
        lines = [f"Search Query: {self.query}"]

        if self.location_name:
            lines.append(f"Location: {self.location_name}")

        if self.news_articles:
            lines.append(f"\nNEWS ({len(self.news_articles)} articles):")
            for i, a in enumerate(self.news_articles[:8], 1):
                title = a.get("title", "") if isinstance(a, dict) else getattr(a, "title", "")
                desc = a.get("description", "") if isinstance(a, dict) else getattr(a, "description", "")
                source = a.get("source", "") if isinstance(a, dict) else getattr(a, "source", "")
                lines.append(f"  {i}. [{source}] {title}: {desc[:150]}")

        if self.social_posts:
            lines.append(f"\nSOCIAL MEDIA ({len(self.social_posts)} posts):")
            for i, p in enumerate(self.social_posts[:6], 1):
                platform = p.get("platform", "") if isinstance(p, dict) else getattr(p, "platform", "")
                content = p.get("content", "") if isinstance(p, dict) else getattr(p, "content", "")
                lines.append(f"  {i}. [{platform}] {content[:150]}")

        if self.places:
            lines.append(f"\nLOCATION DATA ({len(self.places)} places):")
            for i, p in enumerate(self.places[:5], 1):
                name = p.get("name", "") if isinstance(p, dict) else getattr(p, "name", "")
                place_type = p.get("place_type", "") if isinstance(p, dict) else getattr(p, "place_type", "")
                lines.append(f"  {i}. {name} ({place_type})")

        if self.trend_summary:
            direction = self.trend_summary.get("trend_direction", "")
            interest = self.trend_summary.get("interest_level", "")
            peak = self.trend_summary.get("peak_interest", 0)
            lines.append(f"\nGOOGLE TRENDS: direction={direction}, interest={interest}, peak={peak}/100")

        return "\n".join(lines)


@dataclass
class AnalysisResult:
    """Full structured result from the Claude AI Analyser."""
    query: str
    summary: str = ""
    sentiment: str = ""
    sentiment_score: float = 0.0
    entities: list = field(default_factory=list)
    key_themes: list = field(default_factory=list)
    risk_flags: list = field(default_factory=list)
    opportunity_flags: list = field(default_factory=list)
    recommendations: list = field(default_factory=list)
    model_used: str = ""
    analysis_id: str = ""
    analysed_at: str = ""
    error: Optional[str] = None

    def __post_init__(self):
        if not self.analysis_id:
            self.analysis_id = hashlib.md5(
                f"{self.query}{datetime.now().isoformat()}".encode()
            ).hexdigest()[:12]
        if not self.analysed_at:
            self.analysed_at = datetime.now(timezone.utc).isoformat()

    def to_dict(self):
        return {
            "query": self.query,
            "summary": self.summary,
            "sentiment": self.sentiment,
            "sentiment_score": self.sentiment_score,
            "entities": [
                e.to_dict() if isinstance(e, Entity) else e
                for e in self.entities
            ],
            "key_themes": self.key_themes,
            "risk_flags": [
                f.to_dict() if isinstance(f, Flag) else f
                for f in self.risk_flags
            ],
            "opportunity_flags": [
                f.to_dict() if isinstance(f, Flag) else f
                for f in self.opportunity_flags
            ],
            "recommendations": self.recommendations,
            "model_used": self.model_used,
            "analysis_id": self.analysis_id,
            "analysed_at": self.analysed_at,
            "error": self.error,
        }


# ── Prompt Builder ────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an OSINT (Open Source Intelligence) analyst.
You receive collected public data about a search query and produce a
structured intelligence report. Always respond with valid JSON only —
no markdown, no preamble, no explanation outside the JSON object.

Your JSON response must have exactly these keys:
{
  "summary": "2-3 sentence plain English summary of the situation",
  "sentiment": "positive|negative|neutral|mixed",
  "sentiment_score": float between -1.0 (most negative) and 1.0 (most positive),
  "entities": [
    {"name": "...", "entity_type": "person|organisation|location|event|concept", "relevance": 0.0-1.0, "mentions": integer}
  ],
  "key_themes": ["theme1", "theme2", "theme3"],
  "risk_flags": [
    {"title": "...", "description": "...", "severity": "low|medium|high", "confidence": 0.0-1.0}
  ],
  "opportunity_flags": [
    {"title": "...", "description": "...", "severity": "low|medium|high", "confidence": 0.0-1.0}
  ],
  "recommendations": ["action1", "action2"]
}

Guidelines:
- Keep the summary factual and concise
- Extract up to 8 entities, 5 themes, 3 risk flags, 3 opportunity flags
- Base everything only on the provided data
- If data is sparse, still produce a best-effort analysis
"""


def build_prompt(analysis_input: AnalysisInput) -> str:
    return f"""Analyse the following OSINT data and produce a structured intelligence report.

{analysis_input.to_prompt_text()}

Respond with a valid JSON object only."""


# ── Claude API Client ─────────────────────────────────────────────────────────

class ClaudeClient:
    """
    Thin wrapper around the Anthropic Messages API.
    """

    def __init__(self, api_key: str = "", model: str = ""):
        self.api_key = api_key or config.ANTHROPIC_API_KEY
        self.model = model or config.CLAUDE_MODEL
        self.max_tokens = config.CLAUDE_MAX_TOKENS

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def complete(self, system: str, user: str) -> str:
        """
        Send a messages request to Claude and return the text response.
        Raises ClaudeAPIError on failure.
        """
        if not self.api_key:
            raise ClaudeAPIError("Anthropic API key not configured.")

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": ANTHROPIC_VERSION,
            "content-type": "application/json",
        }
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }

        try:
            resp = requests.post(
                ANTHROPIC_API_URL,
                headers=headers,
                json=body,
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            content = data.get("content", [])
            if content and isinstance(content, list):
                return content[0].get("text", "")
            return ""
        except requests.exceptions.Timeout:
            raise ClaudeAPIError("Claude API request timed out.")
        except requests.exceptions.ConnectionError:
            raise ClaudeAPIError("Claude API connection error.")
        except requests.exceptions.HTTPError as exc:
            status = exc.response.status_code if exc.response else 0
            raise ClaudeAPIError(f"Claude API HTTP {status}: {exc}")
        except Exception as exc:
            raise ClaudeAPIError(f"Claude API unexpected error: {exc}")


class ClaudeAPIError(RuntimeError):
    pass


# ── Response Parser ───────────────────────────────────────────────────────────

def parse_claude_response(raw: str, query: str) -> AnalysisResult:
    """
    Parse Claude's JSON response into an AnalysisResult.
    Handles malformed JSON gracefully.
    """
    # Strip any accidental markdown fences
    cleaned = re.sub(r"```(?:json)?", "", raw).strip()

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        # Try to extract JSON object from the response
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group())
            except json.JSONDecodeError:
                return AnalysisResult(
                    query=query,
                    error="Failed to parse Claude response as JSON.",
                    summary=cleaned[:500] if cleaned else "",
                )
        else:
            return AnalysisResult(
                query=query,
                error="Claude response contained no valid JSON.",
                summary=cleaned[:500] if cleaned else "",
            )

    # Build entities
    entities = []
    for e in data.get("entities", []):
        if isinstance(e, dict) and e.get("name"):
            entities.append(Entity(
                name=str(e.get("name", "")),
                entity_type=str(e.get("entity_type", "concept")),
                relevance=float(e.get("relevance", 1.0)),
                mentions=int(e.get("mentions", 1)),
            ))

    # Build flags
    def parse_flags(raw_flags: list, flag_type: str) -> list:
        flags = []
        for i, f in enumerate(raw_flags):
            if not isinstance(f, dict):
                continue
            flag_id = hashlib.md5(
                f"{flag_type}{f.get('title', i)}".encode()
            ).hexdigest()[:12]
            flags.append(Flag(
                flag_id=flag_id,
                flag_type=flag_type,
                title=str(f.get("title", "")),
                description=str(f.get("description", "")),
                severity=str(f.get("severity", "medium")),
                confidence=float(f.get("confidence", 0.7)),
            ))
        return flags

    risk_flags = parse_flags(data.get("risk_flags", []), "risk")
    opportunity_flags = parse_flags(data.get("opportunity_flags", []), "opportunity")

    # Validate sentiment
    sentiment = str(data.get("sentiment", SENTIMENT_NEUTRAL)).lower()
    if sentiment not in (SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE,
                         SENTIMENT_NEUTRAL, SENTIMENT_MIXED):
        sentiment = SENTIMENT_NEUTRAL

    # Clamp sentiment score
    try:
        score = float(data.get("sentiment_score", 0.0))
        score = max(-1.0, min(1.0, score))
    except (ValueError, TypeError):
        score = 0.0

    return AnalysisResult(
        query=query,
        summary=str(data.get("summary", "")),
        sentiment=sentiment,
        sentiment_score=score,
        entities=entities,
        key_themes=list(data.get("key_themes", [])),
        risk_flags=risk_flags,
        opportunity_flags=opportunity_flags,
        recommendations=list(data.get("recommendations", [])),
        model_used=config.CLAUDE_MODEL,
    )


# ── Fallback Analyser (no API key) ────────────────────────────────────────────

def fallback_analysis(analysis_input: AnalysisInput) -> AnalysisResult:
    """
    Produce a basic rule-based analysis when no Claude API key is configured.
    Used in development / testing so the dashboard always has data to show.
    """
    query = analysis_input.query
    article_count = len(analysis_input.news_articles)
    post_count = len(analysis_input.social_posts)
    place_count = len(analysis_input.places)

    summary = (
        f"Analysis of '{query}' based on {article_count} news articles, "
        f"{post_count} social posts, and {place_count} location records. "
        f"Configure ANTHROPIC_API_KEY for full AI-powered analysis."
    )

    # Simple keyword-based sentiment
    all_text = analysis_input.to_prompt_text().lower()
    positive_words = ["growth", "success", "improve", "opportunity", "benefit",
                      "positive", "rise", "gain", "progress", "strong"]
    negative_words = ["crisis", "flood", "risk", "danger", "fail", "crime",
                      "conflict", "threat", "concern", "drop", "loss"]

    pos_count = sum(1 for w in positive_words if w in all_text)
    neg_count = sum(1 for w in negative_words if w in all_text)

    if pos_count > neg_count + 1:
        sentiment = SENTIMENT_POSITIVE
        score = round(min(0.8, pos_count * 0.15), 2)
    elif neg_count > pos_count + 1:
        sentiment = SENTIMENT_NEGATIVE
        score = round(max(-0.8, neg_count * -0.15), 2)
    elif pos_count > 0 and neg_count > 0:
        sentiment = SENTIMENT_MIXED
        score = 0.0
    else:
        sentiment = SENTIMENT_NEUTRAL
        score = 0.0

    # Extract simple entities from query words
    words = [w.strip(".,") for w in query.split() if len(w) > 3]
    entities = [
        Entity(name=w.title(), entity_type="concept", relevance=0.8)
        for w in words[:4]
    ]

    trend_dir = analysis_input.trend_summary.get("trend_direction", "stable")
    risk_flags = []
    if neg_count > 2:
        risk_flags.append(Flag(
            flag_id="rf001",
            flag_type="risk",
            title="Negative Sentiment Detected",
            description=f"Content analysis indicates negative themes around '{query}'.",
            severity="medium",
            confidence=0.6,
        ))

    opportunity_flags = []
    if trend_dir == "rising" or pos_count > 2:
        opportunity_flags.append(Flag(
            flag_id="of001",
            flag_type="opportunity",
            title="Rising Interest",
            description=f"Interest in '{query}' appears to be growing.",
            severity="low",
            confidence=0.6,
        ))

    return AnalysisResult(
        query=query,
        summary=summary,
        sentiment=sentiment,
        sentiment_score=score,
        entities=entities,
        key_themes=words[:5],
        risk_flags=risk_flags,
        opportunity_flags=opportunity_flags,
        recommendations=[
            "Configure API keys for richer data collection.",
            "Add ANTHROPIC_API_KEY for full AI analysis.",
        ],
        model_used="fallback_rules",
    )


# ── Analyser ──────────────────────────────────────────────────────────────────

class Analyser:
    """
    Main entry point for Module 6.

    Usage:
        from module6_analyser import Analyser, AnalysisInput

        analyser = Analyser()
        inp = AnalysisInput(
            query="floods in Nairobi",
            news_articles=[...],
            social_posts=[...],
        )
        result = analyser.analyse(inp)
    """

    def __init__(self, api_key: str = ""):
        self._claude = ClaudeClient(api_key=api_key)
        self._use_claude = self._claude.is_configured

    def analyse(self, analysis_input: AnalysisInput) -> AnalysisResult:
        """Run full AI analysis on the collected input data."""
        if not self._use_claude:
            logger.info("No Claude API key — using fallback analyser")
            return fallback_analysis(analysis_input)

        try:
            prompt = build_prompt(analysis_input)
            raw = self._claude.complete(SYSTEM_PROMPT, prompt)
            result = parse_claude_response(raw, analysis_input.query)
            result.model_used = self._claude.model
            return result

        except ClaudeAPIError as exc:
            logger.warning("Claude API error: %s — using fallback", exc)
            result = fallback_analysis(analysis_input)
            result.error = str(exc)
            return result

        except Exception as exc:
            logger.exception("Unexpected analyser error: %s", exc)
            return AnalysisResult(
                query=analysis_input.query,
                error=f"Analysis error: {exc}",
                model_used="error",
            )

    def analyse_text(self, query: str, text: str) -> AnalysisResult:
        """Convenience method: analyse a plain text string directly."""
        inp = AnalysisInput(
            query=query,
            news_articles=[{"title": query, "description": text, "source": "direct"}],
        )
        return self.analyse(inp)


# ── Flask Blueprint ───────────────────────────────────────────────────────────

analyser_bp = Blueprint("analyser", __name__, url_prefix="/api/analyse")
_analyser = Analyser()


@analyser_bp.route("", methods=["POST"])
def analyse_endpoint():
    """
    POST /api/analyse
    Body: {
        "query": "floods in Nairobi",
        "news_articles": [...],
        "social_posts": [...],
        "places": [...],
        "trend_summary": {...}
    }
    """
    body = request.get_json(silent=True) or {}
    query = body.get("query", "").strip()

    if not query:
        return jsonify({"error": "Missing 'query' in request body."}), 400

    if len(query) < 2:
        return jsonify({"error": "Query too short."}), 400

    inp = AnalysisInput(
        query=query,
        query_type=body.get("query_type", "topic"),
        location_name=body.get("location_name", ""),
        news_articles=body.get("news_articles", []),
        social_posts=body.get("social_posts", []),
        places=body.get("places", []),
        trend_summary=body.get("trend_summary", {}),
    )

    result = _analyser.analyse(inp)
    return jsonify(result.to_dict()), 200


@analyser_bp.route("/text", methods=["POST"])
def analyse_text_endpoint():
    """
    POST /api/analyse/text
    Body: {"query": "...", "text": "..."}
    Quick single-text analysis.
    """
    body = request.get_json(silent=True) or {}
    query = body.get("query", "").strip()
    text = body.get("text", "").strip()

    if not query or not text:
        return jsonify({"error": "Both 'query' and 'text' are required."}), 400

    result = _analyser.analyse_text(query, text)
    return jsonify(result.to_dict()), 200


@analyser_bp.route("/health", methods=["GET"])
def health():
    return jsonify({
        "module": "analyser",
        "status": "ok",
        "version": "1.0.0",
        "claude_configured": _analyser._use_claude,
        "model": config.CLAUDE_MODEL,
        "fallback_available": True,
    }), 200