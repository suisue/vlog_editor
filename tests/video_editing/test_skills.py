"""Smoke tests for video editing skills (dedup, style cache)."""

import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from shared.schemas.video_contracts import StyleProfile
from video_editing.skills.dedup import (
    FootageClip,
    deduplicate_footage,
    get_safe_intervals,
    _compute_overlap,
)
from video_editing.skills.style_cache import (
    get_cached_style,
    save_style_cache,
    _compute_cache_key,
)
from video_editing.style_extractor import DEFAULT_STYLE


# ---------------------------------------------------------------------------
# Dedup
# ---------------------------------------------------------------------------

class TestDedup:
    def test_no_files_returns_empty(self):
        result = deduplicate_footage([])
        assert result == []

    def test_single_file_no_overlap(self, tmp_path):
        # Can't test with real files without ffprobe, but test the data structures
        clip = FootageClip(
            path=Path("test.mp4"),
            duration=30.0,
            record_start=datetime(2026, 3, 1, 10, 0, 0),
            record_end=datetime(2026, 3, 1, 10, 0, 30),
        )
        assert clip.overlap_group == 0
        assert clip.skip_regions == []

    def test_safe_intervals_no_skip(self):
        clip = FootageClip(path=Path("x.mp4"), duration=30.0)
        intervals = get_safe_intervals(clip)
        assert intervals == [(0.0, 30.0)]

    def test_safe_intervals_with_skip(self):
        clip = FootageClip(
            path=Path("x.mp4"),
            duration=30.0,
            skip_regions=[(0.0, 5.0)],
        )
        intervals = get_safe_intervals(clip)
        assert intervals == [(5.0, 30.0)]

    def test_safe_intervals_middle_skip(self):
        clip = FootageClip(
            path=Path("x.mp4"),
            duration=30.0,
            skip_regions=[(10.0, 15.0)],
        )
        intervals = get_safe_intervals(clip)
        assert intervals == [(0.0, 10.0), (15.0, 30.0)]

    def test_overlap_computation(self):
        a = FootageClip(
            path=Path("a.mp4"), duration=30.0,
            record_start=datetime(2026, 3, 1, 10, 0, 0),
            record_end=datetime(2026, 3, 1, 10, 0, 30),
        )
        b = FootageClip(
            path=Path("b.mp4"), duration=30.0,
            record_start=datetime(2026, 3, 1, 10, 0, 25),
            record_end=datetime(2026, 3, 1, 10, 0, 55),
        )
        overlap = _compute_overlap(a, b)
        assert overlap == pytest.approx(5.0)

    def test_no_overlap(self):
        a = FootageClip(
            path=Path("a.mp4"), duration=10.0,
            record_start=datetime(2026, 3, 1, 10, 0, 0),
            record_end=datetime(2026, 3, 1, 10, 0, 10),
        )
        b = FootageClip(
            path=Path("b.mp4"), duration=10.0,
            record_start=datetime(2026, 3, 1, 10, 0, 20),
            record_end=datetime(2026, 3, 1, 10, 0, 30),
        )
        overlap = _compute_overlap(a, b)
        assert overlap == 0.0


# ---------------------------------------------------------------------------
# Style cache
# ---------------------------------------------------------------------------

class TestStyleCache:
    def test_no_cache_returns_none(self, tmp_path):
        result = get_cached_style(tmp_path)
        assert result is None

    def test_save_and_load_cache(self, tmp_path):
        # Create a fake video file so cache key computation works
        fake_video = tmp_path / "example.mov"
        fake_video.write_bytes(b"fake video content")

        profile = DEFAULT_STYLE
        notes = "Test style notes"

        save_style_cache(tmp_path, profile, notes)
        result = get_cached_style(tmp_path)

        assert result is not None
        loaded_profile, loaded_notes = result
        assert loaded_profile.avg_clip_duration == profile.avg_clip_duration
        assert loaded_notes == notes

    def test_cache_invalidates_on_change(self, tmp_path):
        fake_video = tmp_path / "example.mov"
        fake_video.write_bytes(b"fake video content")

        save_style_cache(tmp_path, DEFAULT_STYLE, "notes")

        # Add a new "video" file
        (tmp_path / "new_example.mp4").write_bytes(b"new content")

        # Cache should be invalidated
        result = get_cached_style(tmp_path)
        assert result is None

    def test_cache_key_deterministic(self, tmp_path):
        fake_video = tmp_path / "example.mov"
        fake_video.write_bytes(b"content")

        key1 = _compute_cache_key(tmp_path)
        key2 = _compute_cache_key(tmp_path)
        assert key1 == key2
