"""Stage 4: Create an edit plan from transcript and style profile.

Strategy:
- Walk transcript segments in order
- Trim silence gaps > 0.5s between segments
- Group speech into clips targeting style.avg_clip_duration
- Stop when accumulated duration reaches target_duration
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.video_contracts import EditInterval, EditPlan, StyleProfile, TranscriptData
from shared.utils.logging import get_logger

logger = get_logger(__name__)

SILENCE_GAP_THRESHOLD = 0.5   # seconds — gaps larger than this are trimmed
MIN_CLIP_DURATION = 0.5        # seconds — shorter clips are discarded


def create_edit_plan(
    footage_files: list[Path],
    transcript: TranscriptData,
    style: StyleProfile,
    target_duration: float = 60.0,
) -> EditPlan:
    """Return an EditPlan that selects intervals from footage files."""
    logger.info(f"Creating edit plan (target={target_duration}s)...")

    if not transcript.segments:
        return _fallback_plan(footage_files, target_duration)

    source = str(footage_files[0]) if footage_files else transcript.source_file
    max_clip = style.avg_clip_duration

    intervals: list[EditInterval] = []
    accumulated = 0.0

    current_start = transcript.segments[0].start
    current_end = transcript.segments[0].end

    for seg in transcript.segments[1:]:
        if accumulated >= target_duration:
            break

        gap = seg.start - current_end
        clip_duration = current_end - current_start

        # Flush current clip if: long silence gap OR clip has reached target length
        if gap > SILENCE_GAP_THRESHOLD or clip_duration >= max_clip:
            if clip_duration >= MIN_CLIP_DURATION:
                intervals.append(
                    EditInterval(
                        source_file=source,
                        start=current_start,
                        end=current_end,
                        reason="speech_segment",
                    )
                )
                accumulated += clip_duration
            current_start = seg.start

        current_end = seg.end

        if accumulated >= target_duration:
            break

    # Flush final segment
    remaining = current_end - current_start
    if remaining >= MIN_CLIP_DURATION and accumulated < target_duration:
        take = min(remaining, target_duration - accumulated)
        intervals.append(
            EditInterval(
                source_file=source,
                start=current_start,
                end=current_start + take,
                reason="speech_segment",
            )
        )
        accumulated += take

    total = round(sum(iv.end - iv.start for iv in intervals), 2)
    logger.info(f"Edit plan: {len(intervals)} intervals, {total}s selected")

    return EditPlan(
        target_duration=target_duration,
        intervals=intervals,
        total_selected_duration=total,
    )


def _fallback_plan(footage_files: list[Path], target_duration: float) -> EditPlan:
    """Fallback: select the first target_duration seconds of the first footage file."""
    logger.warning("No transcript segments — using fallback edit plan")
    if not footage_files:
        return EditPlan(target_duration=target_duration, intervals=[], total_selected_duration=0.0)

    interval = EditInterval(
        source_file=str(footage_files[0]),
        start=0.0,
        end=target_duration,
        reason="fallback_no_transcript",
    )
    return EditPlan(
        target_duration=target_duration,
        intervals=[interval],
        total_selected_duration=target_duration,
    )
