"""Smoke tests for the new LLM-powered analytics skills.

All tests use stub mode — no API key needed.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from shared.schemas.analytics_contracts import (
    AnalyticsSummary,
    HashtagSuggestion,
    TitleSuggestion,
)
from online_analytics.skills.trend_fetch import TrendSnapshot, fetch_trends
from online_analytics.skills.content_analyze import ContentAnalysis, analyze_content
from online_analytics.skills.title_suggest import suggest_titles
from online_analytics.skills.hashtag_suggest import suggest_hashtags
from online_analytics.skills.rank import rank_titles, rank_hashtags, build_summary


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def stub_trends() -> TrendSnapshot:
    return fetch_trends("youtube_shorts", stub=True)


@pytest.fixture
def stub_content() -> ContentAnalysis:
    return analyze_content(stub=True)


# ---------------------------------------------------------------------------
# Trend fetching
# ---------------------------------------------------------------------------

class TestTrendFetch:
    def test_stub_returns_snapshot(self, stub_trends):
        assert isinstance(stub_trends, TrendSnapshot)
        assert stub_trends.platform == "youtube_shorts"

    def test_stub_has_trends(self, stub_trends):
        assert len(stub_trends.trends) > 0

    def test_trend_summary_is_string(self, stub_trends):
        summary = stub_trends.trend_summary()
        assert isinstance(summary, str)
        assert "youtube_shorts" in summary

    def test_all_platforms(self):
        for p in ("youtube_shorts", "tiktok", "instagram_reels", "rednote"):
            snap = fetch_trends(p, stub=True)
            assert snap.platform == p
            assert len(snap.trends) > 0

    def test_roundtrip_dict(self, stub_trends):
        d = stub_trends.to_dict()
        loaded = TrendSnapshot.from_dict(d)
        assert loaded.platform == stub_trends.platform
        assert len(loaded.trends) == len(stub_trends.trends)


# ---------------------------------------------------------------------------
# Content analysis
# ---------------------------------------------------------------------------

class TestContentAnalyze:
    def test_stub_returns_analysis(self, stub_content):
        assert isinstance(stub_content, ContentAnalysis)

    def test_has_topics(self, stub_content):
        assert len(stub_content.topics) > 0

    def test_has_themes(self, stub_content):
        assert len(stub_content.themes) > 0

    def test_has_mood(self, stub_content):
        assert isinstance(stub_content.mood, str)
        assert len(stub_content.mood) > 0

    def test_context_for_llm(self, stub_content):
        ctx = stub_content.context_for_llm()
        assert "Topics:" in ctx
        assert "Themes:" in ctx


# ---------------------------------------------------------------------------
# Title suggestions
# ---------------------------------------------------------------------------

class TestTitleSuggest:
    def test_stub_returns_titles(self, stub_content, stub_trends):
        titles = suggest_titles(stub_content, stub_trends, stub=True)
        assert len(titles) > 0

    def test_titles_are_valid(self, stub_content, stub_trends):
        titles = suggest_titles(stub_content, stub_trends, stub=True)
        for t in titles:
            assert isinstance(t, TitleSuggestion)
            assert len(t.text) > 0
            assert 0.0 <= t.score <= 1.0

    def test_titles_sorted_by_score(self, stub_content, stub_trends):
        titles = suggest_titles(stub_content, stub_trends, stub=True)
        scores = [t.score for t in titles]
        assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------------------------------
# Hashtag suggestions
# ---------------------------------------------------------------------------

class TestHashtagSuggest:
    def test_stub_returns_hashtags(self, stub_content, stub_trends):
        tags = suggest_hashtags(stub_content, stub_trends, stub=True)
        assert len(tags) > 0

    def test_hashtags_start_with_hash(self, stub_content, stub_trends):
        tags = suggest_hashtags(stub_content, stub_trends, stub=True)
        for t in tags:
            assert t.tag.startswith("#")

    def test_hashtags_have_buckets(self, stub_content, stub_trends):
        tags = suggest_hashtags(stub_content, stub_trends, stub=True)
        buckets = {t.bucket for t in tags}
        assert len(buckets) >= 2  # at least 2 different buckets


# ---------------------------------------------------------------------------
# Ranking
# ---------------------------------------------------------------------------

class TestRank:
    def test_rank_titles_dedup(self, stub_content, stub_trends):
        titles = suggest_titles(stub_content, stub_trends, stub=True)
        ranked = rank_titles(titles, top_n=3)
        assert len(ranked) <= 3

    def test_rank_hashtags_diversity(self, stub_content, stub_trends):
        tags = suggest_hashtags(stub_content, stub_trends, stub=True)
        ranked = rank_hashtags(tags, top_n=10)
        assert len(ranked) <= 10
        buckets = {t.bucket for t in ranked}
        assert len(buckets) >= 2

    def test_build_summary(self, stub_content, stub_trends):
        titles = rank_titles(suggest_titles(stub_content, stub_trends, stub=True))
        hashtags = rank_hashtags(suggest_hashtags(stub_content, stub_trends, stub=True))
        summary = build_summary("youtube_shorts", stub_content, titles, hashtags)
        assert isinstance(summary, AnalyticsSummary)
        assert summary.platform == "youtube_shorts"
        assert len(summary.top_title) > 0
        assert len(summary.top_hashtags) > 0
