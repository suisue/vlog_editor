"""Orchestrate the full video editing pipeline.

Two pipeline modes:

  LLM mode (default when ANTHROPIC_API_KEY is set):
    ingest → dedup → style_extract (cached) → video_scan → edit_plan → render
    No transcription needed. Works for visual-only, music-backed content.

  Heuristic mode (--no-llm flag, or no API key):
    ingest → dedup → transcribe → style_extract → beat_plan → subtitle → render
    Falls back to speech-based segmentation. Requires raw footage with audio.

Cross-system note:
  This module does NOT import from online_analytics/.
  Communication happens only via saved JSON artifacts in output_dir.
"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.video_contracts import EditMetadata, TranscriptData
from shared.utils.io import save_json
from shared.utils.logging import get_logger

from .ingest import load_example_videos, load_raw_footage
from .render import render_edited_video
from .skills.dedup import deduplicate_footage
from .skills.style_cache import get_cached_style, save_style_cache

logger = get_logger(__name__)


def run_pipeline(
    examples_dir: Path,
    raw_dir: Path,
    output_dir: Path,
    target_duration: float = 60.0,
    # LLM pipeline options
    use_llm: bool | None = None,   # None = auto-detect from ANTHROPIC_API_KEY
    stub_llm: bool = False,        # True = LLM pipeline with fake responses (testing)
    # Heuristic pipeline options (used when use_llm=False)
    stub_transcribe: bool = False,
) -> EditMetadata:
    """Run the complete video editing pipeline end-to-end.

    Args:
        use_llm: True=LLM pipeline, False=heuristic pipeline,
                 None=auto (LLM if ANTHROPIC_API_KEY is set, else heuristic)
        stub_llm: Use stub responses for LLM calls (for testing without API key)
        stub_transcribe: Use stub transcription in heuristic mode (for testing)
    """
    start = time.time()
    output_dir.mkdir(parents=True, exist_ok=True)

    # Auto-detect pipeline mode
    if use_llm is None:
        use_llm = bool(os.environ.get("ANTHROPIC_API_KEY")) or stub_llm

    logger.info(f"Pipeline mode: {'LLM' if use_llm else 'heuristic'}")

    # --- Stage 1: Ingest ---
    logger.info("=== Stage 1: Ingest ===")
    example_files = load_example_videos(examples_dir)
    raw_files = load_raw_footage(raw_dir)

    # --- Stage 1b: Dedup ---
    logger.info("=== Stage 1b: Footage Dedup ===")
    footage_clips = deduplicate_footage(raw_files)

    if use_llm:
        edit_plan, captions_path, transcript_path, style_path = _run_llm_pipeline(
            example_files, raw_files, output_dir, target_duration, stub_llm,
            examples_dir=examples_dir, footage_clips=footage_clips,
        )
    else:
        edit_plan, captions_path, transcript_path, style_path = _run_heuristic_pipeline(
            example_files, raw_files, output_dir, target_duration, stub_transcribe
        )

    # Save edit plan
    plan_path = output_dir / "edit_plan.json"
    save_json(edit_plan, plan_path)
    logger.info(f"Saved edit plan → {plan_path}")

    # --- Render ---
    logger.info("=== Stage: Render ===")
    video_output = output_dir / "rendered_video.mp4"
    render_result = render_edited_video(
        raw_files=raw_files,
        edit_plan=edit_plan,
        srt_path=captions_path,
        output_path=video_output,
        style_profile=_load_style_profile(style_path),
    )

    elapsed = time.time() - start
    metadata = EditMetadata(
        source_files=[str(f) for f in raw_files],
        example_files=[str(f) for f in example_files],
        output_path=str(video_output),
        transcript_path=str(transcript_path),
        captions_path=str(captions_path),
        style_profile_path=str(style_path),
        edit_plan_path=str(plan_path),
        render_duration=render_result.get("duration", 0.0),
        render_time_seconds=round(elapsed, 1),
    )

    # Clean up intermediate files — only keep the .mp4
    for artifact in [plan_path, captions_path, transcript_path, style_path]:
        try:
            artifact.unlink(missing_ok=True)
        except Exception:
            pass
    # Also remove shot_list.json if it exists
    (output_dir / "shot_list.json").unlink(missing_ok=True)

    logger.info(f"Pipeline complete in {elapsed:.1f}s")
    return metadata


# ---------------------------------------------------------------------------
# LLM pipeline
# ---------------------------------------------------------------------------

def _run_llm_pipeline(
    example_files, raw_files, output_dir, target_duration, stub,
    examples_dir=None, footage_clips=None,
):
    from .llm_style_extractor import llm_extract_style
    from .llm_video_scanner import llm_scan_footage
    from .llm_edit_planner import llm_plan_edit, edit_plan_to_srt
    from .skills.dedup import get_safe_intervals

    # --- Style extraction with caching ---
    logger.info("=== Stage 2 (LLM): Style Extraction ===")
    cached = None
    if examples_dir and not stub:
        cached = get_cached_style(examples_dir)

    if cached:
        style_profile, style_notes = cached
        logger.info("Using cached style profile (examples unchanged)")
    else:
        style_profile, style_notes = llm_extract_style(example_files, stub=stub)
        if examples_dir and not stub:
            save_style_cache(examples_dir, style_profile, style_notes)

    style_path = output_dir / "style_profile.json"
    save_json(style_profile, style_path)

    logger.info("=== Stage 3 (LLM): Video Scanning ===")
    shot_list = llm_scan_footage(raw_files, stub=stub)
    shot_path = output_dir / "shot_list.json"
    save_json(shot_list, shot_path)

    # Build skip-regions hint for the planner
    skip_hints: dict[str, list[tuple[float, float]]] = {}
    if footage_clips:
        for clip in footage_clips:
            if clip.skip_regions:
                skip_hints[str(clip.path)] = clip.skip_regions

    logger.info("=== Stage 4 (LLM): Edit Planning ===")
    edit_plan = llm_plan_edit(
        style_profile, style_notes, shot_list, raw_files, target_duration,
        stub=stub, skip_regions=skip_hints,
    )

    logger.info("=== Stage 5 (LLM): Generating Captions from Text Overlays ===")
    srt_content = edit_plan_to_srt(edit_plan)
    captions_path = output_dir / "captions.srt"
    captions_path.write_text(srt_content, encoding="utf-8")

    # Write empty transcript (not applicable in LLM/visual mode)
    empty_transcript = TranscriptData(
        source_file=str(raw_files[0]) if raw_files else "",
        language="en",
        duration=0.0,
        segments=[],
        full_text="",
    )
    transcript_path = output_dir / "transcript.json"
    save_json(empty_transcript, transcript_path)

    return edit_plan, captions_path, transcript_path, style_path


# ---------------------------------------------------------------------------
# Heuristic pipeline
# ---------------------------------------------------------------------------

def _run_heuristic_pipeline(example_files, raw_files, output_dir, target_duration, stub_transcribe):
    from .transcribe import transcribe_footage
    from .style_extractor import extract_style_profile
    from .beat_planner import create_edit_plan
    from .subtitle_styler import generate_subtitles

    logger.info("=== Stage 2 (heuristic): Transcribe ===")
    transcript = transcribe_footage(raw_files, stub=stub_transcribe)
    transcript_path = output_dir / "transcript.json"
    save_json(transcript, transcript_path)

    logger.info("=== Stage 3 (heuristic): Style Extraction ===")
    style_profile = extract_style_profile(example_files)
    style_path = output_dir / "style_profile.json"
    save_json(style_profile, style_path)

    logger.info("=== Stage 4 (heuristic): Edit Planning ===")
    edit_plan = create_edit_plan(raw_files, transcript, style_profile, target_duration)

    logger.info("=== Stage 5 (heuristic): Subtitle Generation ===")
    srt_content = generate_subtitles(transcript, style_profile, edit_plan)
    captions_path = output_dir / "captions.srt"
    captions_path.write_text(srt_content, encoding="utf-8")

    return edit_plan, captions_path, transcript_path, style_path


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_style_profile(style_path: Path):
    from shared.schemas.video_contracts import StyleProfile
    from shared.utils.io import load_json
    from .style_extractor import DEFAULT_STYLE
    try:
        return StyleProfile(**load_json(style_path))
    except Exception:
        return DEFAULT_STYLE
