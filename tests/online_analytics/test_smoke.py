"""Smoke tests for the online analytics pipeline.

These tests run without any external APIs or real video files.
They verify that every stage produces valid output schemas.
"""

import json
import sys
import tempfile
from pathlib import Path

import pytest

# Make src/ importable (shared/, video_editing/, online_analytics/)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from shared.schemas.analytics_contracts import (
    AnalyticsSummary,
    HashtagSuggestions,
    TitleSuggestions,
)
from shared.schemas.video_contracts import TranscriptData, TranscriptSegment
from shared.utils.io import load_json, save_json
from online_analytics.hashtag_generator import generate_hashtags
from online_analytics.keyword_extractor import extract_keywords, extract_themes
from online_analytics.ranker import build_summary, rank_hashtags, rank_titles
from online_analytics.title_generator import generate_titles
from online_analytics.transcript_loader import get_full_text, load_transcript


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_TEXT = (
    "Hey everyone welcome back to my channel. Today I'm showing you my morning routine. "
    "I wake up early do a workout drink coffee and then start working. "
    "This routine has improved my productivity and focus so much. "
    "Let me know in the comments what your morning looks like."
)


@pytest.fixture
def sample_transcript() -> TranscriptData:
    return TranscriptData(
        source_file="sample.mp4",
        language="en",
        duration=20.0,
        segments=[
            TranscriptSegment(id=0, text=SAMPLE_TEXT, start=0.0, end=20.0),
        ],
        full_text=SAMPLE_TEXT,
    )


@pytest.fixture
def sample_keywords(sample_transcript) -> list[str]:
    return extract_keywords(sample_transcript)


@pytest.fixture
def sample_themes(sample_keywords) -> list[str]:
    return extract_themes(sample_keywords)


@pytest.fixture
def tmp_output(tmp_path: Path) -> Path:
    return tmp_path / "analytics_outputs"


# ---------------------------------------------------------------------------
# Stage 1: Transcript loading
# ---------------------------------------------------------------------------

class TestTranscriptLoader:
    def test_load_json_transcript(self, sample_transcript, tmp_path):
        path = tmp_path / "transcript.json"
        save_json(sample_transcript, path)
        loaded = load_transcript(path)
        assert isinstance(loaded, TranscriptData)
        assert loaded.full_text == SAMPLE_TEXT

    def test_load_txt_transcript(self, tmp_path):
        path = tmp_path / "transcript.txt"
        path.write_text(SAMPLE_TEXT)
        loaded = load_transcript(path)
        assert isinstance(loaded, TranscriptData)
        assert len(loaded.segments) == 1
        assert SAMPLE_TEXT in loaded.full_text

    def test_missing_file_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            load_transcript(tmp_path / "nonexistent.json")

    def test_get_full_text(self, sample_transcript):
        text = get_full_text(sample_transcript)
        assert len(text) > 0
        assert "morning" in text.lower()


# ---------------------------------------------------------------------------
# Stage 2: Keyword extraction
# ---------------------------------------------------------------------------

class TestKeywordExtractor:
    def test_extracts_keywords(self, sample_transcript):
        kws = extract_keywords(sample_transcript)
        assert isinstance(kws, list)
        assert len(kws) > 0

    def test_no_stop_words(self, sample_transcript):
        kws = extract_keywords(sample_transcript)
        stop = {"the", "and", "or", "to", "a", "an", "in", "is"}
        for kw in kws:
            assert kw not in stop, f"Stop word found: {kw}"

    def test_keywords_are_strings(self, sample_transcript):
        kws = extract_keywords(sample_transcript)
        assert all(isinstance(k, str) for k in kws)

    def test_extract_themes(self, sample_keywords):
        themes = extract_themes(sample_keywords)
        assert isinstance(themes, list)
        assert len(themes) > 0
        # Sample text is lifestyle/productivity — at least one should match
        assert any(t in ("lifestyle", "productivity", "fitness", "vlog") for t in themes)

    def test_empty_transcript_graceful(self):
        empty = TranscriptData(
            source_file="x.mp4", language="en", duration=0.0,
            segments=[], full_text=""
        )
        kws = extract_keywords(empty)
        assert isinstance(kws, list)


# ---------------------------------------------------------------------------
# Stage 3: Title generation
# ---------------------------------------------------------------------------

class TestTitleGenerator:
    def test_generates_titles(self, sample_keywords, sample_themes):
        titles = generate_titles(sample_keywords, sample_themes)
        assert len(titles) > 0

    def test_titles_have_required_fields(self, sample_keywords, sample_themes):
        titles = generate_titles(sample_keywords, sample_themes)
        for t in titles:
            assert isinstance(t.text, str) and len(t.text) > 0
            assert 0.0 <= t.score <= 1.0
            assert isinstance(t.reason, str)
            assert isinstance(t.template, str)

    def test_titles_sorted_by_score(self, sample_keywords, sample_themes):
        titles = generate_titles(sample_keywords, sample_themes)
        scores = [t.score for t in titles]
        assert scores == sorted(scores, reverse=True)

    def test_titles_with_platform(self, sample_keywords, sample_themes):
        for platform in ("tiktok", "instagram_reels", "youtube_shorts", "rednote"):
            titles = generate_titles(sample_keywords, sample_themes, platform=platform)
            assert len(titles) > 0

    def test_seed_words_influence_titles(self, sample_keywords, sample_themes):
        titles = generate_titles(sample_keywords, sample_themes, seed_words=["fitness"])
        assert any("fitness" in t.text.lower() for t in titles)


# ---------------------------------------------------------------------------
# Stage 4: Hashtag generation
# ---------------------------------------------------------------------------

class TestHashtagGenerator:
    def test_generates_hashtags(self, sample_keywords, sample_themes):
        tags = generate_hashtags(sample_keywords, sample_themes)
        assert len(tags) > 0

    def test_hashtags_start_with_hash(self, sample_keywords, sample_themes):
        tags = generate_hashtags(sample_keywords, sample_themes)
        for t in tags:
            assert t.tag.startswith("#"), f"Tag missing #: {t.tag}"

    def test_hashtags_have_buckets(self, sample_keywords, sample_themes):
        tags = generate_hashtags(sample_keywords, sample_themes)
        buckets = {t.bucket for t in tags}
        assert "broad" in buckets
        assert "niche" in buckets

    def test_platform_tags_included(self, sample_keywords, sample_themes):
        tags = generate_hashtags(sample_keywords, sample_themes, platform="tiktok")
        tag_set = {t.tag for t in tags}
        assert "#fyp" in tag_set or "#tiktok" in tag_set


# ---------------------------------------------------------------------------
# Stage 5: Ranking
# ---------------------------------------------------------------------------

class TestRanker:
    def test_rank_titles_returns_top_n(self, sample_keywords, sample_themes):
        raw = generate_titles(sample_keywords, sample_themes)
        ranked = rank_titles(raw, top_n=3)
        assert len(ranked) <= 3

    def test_rank_hashtags_diversity(self, sample_keywords, sample_themes):
        raw = generate_hashtags(sample_keywords, sample_themes)
        ranked = rank_hashtags(raw, top_n=10)
        assert len(ranked) <= 10
        buckets = [t.bucket for t in ranked]
        # Should have at least 2 different buckets in top 10
        assert len(set(buckets)) >= 2

    def test_build_summary(self, sample_keywords, sample_themes):
        titles = rank_titles(generate_titles(sample_keywords, sample_themes))
        hashtags = rank_hashtags(generate_hashtags(sample_keywords, sample_themes))
        summary = build_summary("youtube_shorts", sample_keywords, sample_themes, titles, hashtags)
        assert isinstance(summary, AnalyticsSummary)
        assert summary.platform == "youtube_shorts"
        assert summary.title_count == len(titles)
        assert summary.hashtag_count == len(hashtags)
        assert len(summary.top_title) > 0
        assert len(summary.top_hashtags) > 0


# ---------------------------------------------------------------------------
# Output serialization
# ---------------------------------------------------------------------------

class TestOutputSerialization:
    def test_title_suggestions_json(self, sample_keywords, sample_themes, tmp_output):
        tmp_output.mkdir()
        titles = rank_titles(generate_titles(sample_keywords, sample_themes))
        output = TitleSuggestions(platform="youtube_shorts", titles=titles)
        path = tmp_output / "title_suggestions.json"
        save_json(output, path)

        assert path.exists()
        data = load_json(path)
        assert data["platform"] == "youtube_shorts"
        assert len(data["titles"]) > 0
        assert "text" in data["titles"][0]
        assert "score" in data["titles"][0]

    def test_hashtag_suggestions_json(self, sample_keywords, sample_themes, tmp_output):
        tmp_output.mkdir()
        hashtags = rank_hashtags(generate_hashtags(sample_keywords, sample_themes))
        output = HashtagSuggestions(platform="youtube_shorts", hashtags=hashtags)
        path = tmp_output / "hashtag_suggestions.json"
        save_json(output, path)

        assert path.exists()
        data = load_json(path)
        assert len(data["hashtags"]) > 0
        assert "tag" in data["hashtags"][0]
        assert "bucket" in data["hashtags"][0]

    def test_analytics_summary_json(self, sample_keywords, sample_themes, tmp_output):
        tmp_output.mkdir()
        titles = rank_titles(generate_titles(sample_keywords, sample_themes))
        hashtags = rank_hashtags(generate_hashtags(sample_keywords, sample_themes))
        summary = build_summary("youtube_shorts", sample_keywords, sample_themes, titles, hashtags)
        path = tmp_output / "analytics_summary.json"
        save_json(summary, path)

        assert path.exists()
        data = load_json(path)
        assert "top_title" in data
        assert "top_hashtags" in data
        assert "keywords" in data
