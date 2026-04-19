"""Skill: Footage Deduplication

Detect and merge overlapping or duplicate clips from raw footage.
DJI cameras often record overlapping segments — this prevents the planner
from selecting the same real-world moment twice.

Approach:
1. Parse recording timestamps from DJI filenames (e.g. DJI_20260218070552)
2. Compare video durations to find temporal overlaps
3. For non-DJI files, use ffprobe creation_time metadata
4. Mark overlapping regions so the planner can skip them
"""

import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.utils.ffmpeg import ffprobe_metadata, get_video_duration
from shared.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class FootageClip:
    path: Path
    duration: float
    record_start: datetime | None = None  # wall-clock start time
    record_end: datetime | None = None
    overlap_group: int = 0  # clips with same group overlap
    skip_regions: list[tuple[float, float]] = field(default_factory=list)


# DJI filename pattern: DJI_YYYYMMDDHHmmss
_DJI_RE = re.compile(r"DJI_(\d{14})")
# Generic timestamp patterns in filenames
_TS_RE = re.compile(r"(\d{4})[-_]?(\d{2})[-_]?(\d{2})[-_]?(\d{2})[-_]?(\d{2})[-_]?(\d{2})")


def deduplicate_footage(footage_files: list[Path]) -> list[FootageClip]:
    """Analyze footage files and detect overlapping segments.

    Returns FootageClip objects with overlap_group and skip_regions populated.
    Clips in the same overlap_group share temporal overlap — the planner should
    prefer the one with longer usable duration and skip overlapping regions.
    """
    clips = [_analyze_clip(f) for f in footage_files]

    # Sort by recording start time (files without timestamps go at the end)
    clips_with_time = [c for c in clips if c.record_start]
    clips_without_time = [c for c in clips if not c.record_start]
    clips_with_time.sort(key=lambda c: c.record_start)

    ordered = clips_with_time + clips_without_time

    # Detect temporal overlaps between consecutive clips
    group_id = 0
    for i in range(len(ordered) - 1):
        a, b = ordered[i], ordered[i + 1]
        if a.record_start and a.record_end and b.record_start and b.record_end:
            overlap_secs = _compute_overlap(a, b)
            if overlap_secs > 1.0:
                # Mark both clips as overlapping
                if a.overlap_group == 0 and b.overlap_group == 0:
                    group_id += 1
                    a.overlap_group = group_id
                    b.overlap_group = group_id
                elif a.overlap_group != 0:
                    b.overlap_group = a.overlap_group
                else:
                    a.overlap_group = b.overlap_group

                # Calculate skip region in the later clip
                # The overlap is at the START of clip b
                b.skip_regions.append((0.0, min(overlap_secs, b.duration)))
                logger.info(
                    f"Overlap detected: {a.path.name} and {b.path.name} "
                    f"share {overlap_secs:.1f}s — will skip first {overlap_secs:.1f}s of {b.path.name}"
                )

    overlap_count = sum(1 for c in ordered if c.overlap_group > 0)
    if overlap_count:
        logger.info(f"Found {overlap_count} clips with temporal overlaps")
    else:
        logger.info("No overlapping footage detected")

    return ordered


def get_safe_intervals(clip: FootageClip) -> list[tuple[float, float]]:
    """Return usable (non-overlapping) time intervals for a clip."""
    if not clip.skip_regions:
        return [(0.0, clip.duration)]

    # Merge skip regions
    skips = sorted(clip.skip_regions)
    merged: list[tuple[float, float]] = []
    for start, end in skips:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    # Invert to get safe intervals
    safe: list[tuple[float, float]] = []
    cursor = 0.0
    for skip_start, skip_end in merged:
        if cursor < skip_start:
            safe.append((cursor, skip_start))
        cursor = skip_end
    if cursor < clip.duration:
        safe.append((cursor, clip.duration))

    return safe


def _analyze_clip(path: Path) -> FootageClip:
    """Extract timing metadata from a footage file."""
    try:
        duration = get_video_duration(path)
    except Exception:
        duration = 0.0

    record_start = _extract_timestamp(path)
    record_end = None
    if record_start and duration > 0:
        from datetime import timedelta
        record_end = record_start + timedelta(seconds=duration)

    return FootageClip(
        path=path,
        duration=duration,
        record_start=record_start,
        record_end=record_end,
    )


def _extract_timestamp(path: Path) -> datetime | None:
    """Try to extract recording start time from filename or metadata."""
    # Try DJI filename pattern first
    match = _DJI_RE.search(path.stem)
    if match:
        try:
            return datetime.strptime(match.group(1), "%Y%m%d%H%M%S")
        except ValueError:
            pass

    # Try generic timestamp in filename
    match = _TS_RE.search(path.stem)
    if match:
        try:
            return datetime(
                int(match.group(1)), int(match.group(2)), int(match.group(3)),
                int(match.group(4)), int(match.group(5)), int(match.group(6)),
            )
        except ValueError:
            pass

    # Fall back to ffprobe creation_time
    try:
        meta = ffprobe_metadata(path)
        ct = meta.get("format", {}).get("tags", {}).get("creation_time", "")
        if ct:
            # ISO format: 2026-02-18T07:05:52.000000Z
            return datetime.fromisoformat(ct.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        pass

    return None


def _compute_overlap(a: FootageClip, b: FootageClip) -> float:
    """Compute temporal overlap in seconds between two clips."""
    overlap_start = max(a.record_start, b.record_start)
    overlap_end = min(a.record_end, b.record_end)
    delta = (overlap_end - overlap_start).total_seconds()
    return max(0.0, delta)
