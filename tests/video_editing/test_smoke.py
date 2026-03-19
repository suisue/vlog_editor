"""Smoke tests for the video editing pipeline.

These tests run without real video files, Whisper models, or an Anthropic API key.
They verify that every stage — both heuristic and LLM (stub) — can be called
and produces valid output schemas.
"""

import json
import sys
import tempfile
from pathlib import Path

import pytest

# Make src/ importable (shared/, video_editing/, online_analytics/)
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from shared.schemas.video_contracts import (
    EditMetadata,
    EditPlan,
    StyleProfile,
    TranscriptData,
)
from shared.utils.io import load_json, save_json
from video_editing.beat_planner import create_edit_plan
from video_editing.style_extractor import DEFAULT_STYLE, extract_style_profile
from video_editing.subtitle_styler import generate_subtitles
from video_editing.transcribe import transcribe_footage


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def stub_transcript() -> TranscriptData:
    return transcribe_footage(footage_files=[], stub=True)


@pytest.fixture
def default_style() -> StyleProfile:
    return DEFAULT_STYLE


@pytest.fixture
def tmp_output(tmp_path: Path) -> Path:
    return tmp_path / "outputs"


# ---------------------------------------------------------------------------
# Stage 2: Transcription
# ---------------------------------------------------------------------------

class TestTranscribe:
    def test_stub_returns_transcript_data(self, stub_transcript):
        assert isinstance(stub_transcript, TranscriptData)

    def test_stub_has_segments(self, stub_transcript):
        assert len(stub_transcript.segments) > 0

    def test_stub_has_full_text(self, stub_transcript):
        assert len(stub_transcript.full_text) > 0

    def test_stub_segment_timing(self, stub_transcript):
        for seg in stub_transcript.segments:
            assert seg.end > seg.start, f"Segment {seg.id} has invalid timing"

    def test_transcript_serializes_to_json(self, stub_transcript, tmp_output):
        tmp_output.mkdir()
        path = tmp_output / "transcript.json"
        save_json(stub_transcript, path)
        assert path.exists()
        data = load_json(path)
        assert "segments" in data
        assert "full_text" in data


# ---------------------------------------------------------------------------
# Stage 3: Style extraction
# ---------------------------------------------------------------------------

class TestStyleExtractor:
    def test_no_examples_returns_default(self):
        profile = extract_style_profile([])
        assert isinstance(profile, StyleProfile)
        assert profile.avg_clip_duration == DEFAULT_STYLE.avg_clip_duration

    def test_default_style_is_valid(self):
        assert DEFAULT_STYLE.font_size_ratio > 0
        assert DEFAULT_STYLE.cut_frequency_per_min > 0
        assert DEFAULT_STYLE.subtitle_density_per_min > 0


# ---------------------------------------------------------------------------
# Stage 4: Edit planning
# ---------------------------------------------------------------------------

class TestBeatPlanner:
    def test_creates_edit_plan(self, stub_transcript, default_style):
        plan = create_edit_plan(
            footage_files=[Path("stub.mp4")],
            transcript=stub_transcript,
            style=default_style,
            target_duration=30.0,
        )
        assert isinstance(plan, EditPlan)

    def test_plan_respects_target_duration(self, stub_transcript, default_style):
        target = 30.0
        plan = create_edit_plan(
            footage_files=[Path("stub.mp4")],
            transcript=stub_transcript,
            style=default_style,
            target_duration=target,
        )
        assert plan.total_selected_duration <= target + 1.0  # small tolerance

    def test_plan_has_intervals(self, stub_transcript, default_style):
        plan = create_edit_plan(
            footage_files=[Path("stub.mp4")],
            transcript=stub_transcript,
            style=default_style,
            target_duration=60.0,
        )
        assert len(plan.intervals) > 0

    def test_empty_transcript_fallback(self, default_style):
        empty = TranscriptData(
            source_file="stub.mp4",
            language="en",
            duration=0.0,
            segments=[],
            full_text="",
        )
        plan = create_edit_plan(
            footage_files=[Path("stub.mp4")],
            transcript=empty,
            style=default_style,
            target_duration=30.0,
        )
        assert isinstance(plan, EditPlan)
        # Fallback plan should still cover target duration
        assert plan.total_selected_duration > 0


# ---------------------------------------------------------------------------
# Stage 5: Subtitle generation
# ---------------------------------------------------------------------------

class TestSubtitleStyler:
    def test_generates_srt_string(self, stub_transcript, default_style):
        plan = create_edit_plan(
            footage_files=[Path("stub.mp4")],
            transcript=stub_transcript,
            style=default_style,
            target_duration=60.0,
        )
        srt = generate_subtitles(stub_transcript, default_style, plan)
        assert isinstance(srt, str)
        assert len(srt) > 0

    def test_srt_has_entry_numbers(self, stub_transcript, default_style):
        plan = create_edit_plan(
            footage_files=[Path("stub.mp4")],
            transcript=stub_transcript,
            style=default_style,
            target_duration=60.0,
        )
        srt = generate_subtitles(stub_transcript, default_style, plan)
        assert "1\n" in srt

    def test_srt_has_timestamps(self, stub_transcript, default_style):
        plan = create_edit_plan(
            footage_files=[Path("stub.mp4")],
            transcript=stub_transcript,
            style=default_style,
            target_duration=60.0,
        )
        srt = generate_subtitles(stub_transcript, default_style, plan)
        assert "-->" in srt

    def test_srt_saved_to_file(self, stub_transcript, default_style, tmp_output):
        tmp_output.mkdir()
        plan = create_edit_plan(
            footage_files=[Path("stub.mp4")],
            transcript=stub_transcript,
            style=default_style,
            target_duration=60.0,
        )
        srt = generate_subtitles(stub_transcript, default_style, plan)
        srt_path = tmp_output / "captions.srt"
        srt_path.write_text(srt)
        assert srt_path.exists()
        assert srt_path.stat().st_size > 0


# ---------------------------------------------------------------------------
# Full pipeline (without render — no real ffmpeg video needed)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# LLM pipeline stages (stub mode — no API key required)
# ---------------------------------------------------------------------------

class TestLLMStyleExtractor:
    def test_stub_returns_style_profile(self):
        from video_editing.llm_style_extractor import llm_extract_style
        profile, notes = llm_extract_style([], stub=True)
        assert isinstance(profile, StyleProfile)
        assert isinstance(notes, str) and len(notes) > 0

    def test_stub_style_profile_valid(self):
        from video_editing.llm_style_extractor import llm_extract_style
        profile, _ = llm_extract_style([], stub=True)
        assert profile.avg_clip_duration > 0
        assert profile.cut_frequency_per_min > 0

    def test_no_examples_uses_default(self):
        from video_editing.llm_style_extractor import llm_extract_style
        profile, _ = llm_extract_style([], stub=False)  # no examples = no API call
        assert isinstance(profile, StyleProfile)


class TestLLMVideoScanner:
    def test_stub_returns_shot_list(self):
        from video_editing.llm_video_scanner import llm_scan_footage
        shots = llm_scan_footage([Path("stub.mp4")], stub=True)
        assert isinstance(shots, list)
        assert len(shots) > 0

    def test_stub_shot_fields(self):
        from video_editing.llm_video_scanner import llm_scan_footage
        shots = llm_scan_footage([Path("stub.mp4")], stub=True)
        for shot in shots:
            assert "timestamp" in shot
            assert "interest_score" in shot
            assert "include" in shot
            assert "source_file" in shot

    def test_stub_has_included_shots(self):
        from video_editing.llm_video_scanner import llm_scan_footage
        shots = llm_scan_footage([Path("stub.mp4")], stub=True)
        assert any(s["include"] for s in shots)


class TestLLMEditPlanner:
    def test_stub_returns_edit_plan(self, default_style, tmp_output):
        from video_editing.llm_video_scanner import llm_scan_footage
        from video_editing.llm_edit_planner import llm_plan_edit
        shots = llm_scan_footage([Path("stub.mp4")], stub=True)
        plan = llm_plan_edit(default_style, "stub style", shots, [Path("stub.mp4")],
                             target_duration=30.0, stub=True)
        assert isinstance(plan, EditPlan)
        assert plan.total_selected_duration > 0

    def test_stub_plan_has_intervals(self, default_style):
        from video_editing.llm_video_scanner import llm_scan_footage
        from video_editing.llm_edit_planner import llm_plan_edit
        shots = llm_scan_footage([Path("stub.mp4")], stub=True)
        plan = llm_plan_edit(default_style, "stub style", shots, [Path("stub.mp4")],
                             target_duration=30.0, stub=True)
        assert len(plan.intervals) > 0

    def test_text_overlays_in_plan(self, default_style):
        from video_editing.llm_video_scanner import llm_scan_footage
        from video_editing.llm_edit_planner import llm_plan_edit
        shots = llm_scan_footage([Path("stub.mp4")], stub=True)
        plan = llm_plan_edit(default_style, "stub style", shots, [Path("stub.mp4")],
                             target_duration=30.0, stub=True)
        # At least some intervals should have text overlays
        overlays = [iv.text_overlay for iv in plan.intervals if iv.text_overlay]
        assert len(overlays) > 0

    def test_edit_plan_to_srt(self, default_style):
        from video_editing.llm_video_scanner import llm_scan_footage
        from video_editing.llm_edit_planner import llm_plan_edit, edit_plan_to_srt
        shots = llm_scan_footage([Path("stub.mp4")], stub=True)
        plan = llm_plan_edit(default_style, "stub style", shots, [Path("stub.mp4")],
                             target_duration=30.0, stub=True)
        srt = edit_plan_to_srt(plan)
        assert isinstance(srt, str)
        if any(iv.text_overlay for iv in plan.intervals):
            assert "-->" in srt


class TestLLMConfig:
    def test_model_config_importable(self):
        from shared.llm_config import DEFAULT_MODEL, VISION_MODEL, SCANNER_MODEL, PLANNER_MODEL
        assert isinstance(DEFAULT_MODEL, str) and len(DEFAULT_MODEL) > 0
        assert VISION_MODEL == DEFAULT_MODEL
        assert SCANNER_MODEL == DEFAULT_MODEL
        assert PLANNER_MODEL == DEFAULT_MODEL

    def test_edit_interval_has_text_overlay_fields(self):
        from shared.schemas.video_contracts import EditInterval
        iv = EditInterval(source_file="x.mp4", start=0.0, end=5.0)
        assert iv.text_overlay is None
        assert iv.text_start_offset == 0.5
        assert iv.text_duration == 2.0

    def test_edit_interval_with_overlay(self):
        from shared.schemas.video_contracts import EditInterval
        iv = EditInterval(
            source_file="x.mp4", start=0.0, end=5.0,
            text_overlay="morning routine", text_start_offset=0.3, text_duration=1.5
        )
        assert iv.text_overlay == "morning routine"


# ---------------------------------------------------------------------------
# Schema round-trips
# ---------------------------------------------------------------------------

class TestPipelineSchemas:
    """Verify that all schema objects round-trip through JSON correctly."""

    def test_transcript_roundtrip(self, stub_transcript, tmp_output):
        tmp_output.mkdir()
        path = tmp_output / "transcript.json"
        save_json(stub_transcript, path)
        loaded = TranscriptData(**load_json(path))
        assert loaded.full_text == stub_transcript.full_text
        assert len(loaded.segments) == len(stub_transcript.segments)

    def test_style_profile_roundtrip(self, tmp_output):
        tmp_output.mkdir()
        path = tmp_output / "style_profile.json"
        save_json(DEFAULT_STYLE, path)
        loaded = StyleProfile(**load_json(path))
        assert loaded.avg_clip_duration == DEFAULT_STYLE.avg_clip_duration

    def test_edit_plan_roundtrip(self, stub_transcript, default_style, tmp_output):
        tmp_output.mkdir()
        plan = create_edit_plan(
            footage_files=[Path("stub.mp4")],
            transcript=stub_transcript,
            style=default_style,
            target_duration=30.0,
        )
        path = tmp_output / "edit_plan.json"
        save_json(plan, path)
        loaded = EditPlan(**load_json(path))
        assert loaded.target_duration == plan.target_duration
        assert len(loaded.intervals) == len(plan.intervals)
