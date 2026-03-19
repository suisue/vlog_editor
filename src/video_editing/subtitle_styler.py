"""Stage 5: Generate styled subtitles from transcript and edit plan.

Applies style profile settings:
- max_words_per_line derived from avg_subtitle_words
- Filter segments to selected edit intervals only
- Output: SRT-format string ready to write to .srt file
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.video_contracts import EditPlan, StyleProfile, TranscriptData
from shared.utils.logging import get_logger

logger = get_logger(__name__)


def generate_subtitles(
    transcript: TranscriptData,
    style: StyleProfile,
    edit_plan: EditPlan,
) -> str:
    """Return SRT-formatted subtitle string for the selected edit intervals."""
    logger.info("Generating subtitles...")

    selected = [(iv.start, iv.end) for iv in edit_plan.intervals]
    max_words = max(1, int(style.avg_subtitle_words))

    entries: list[str] = []
    entry_id = 1

    for seg in transcript.segments:
        if selected and not _overlaps_any(seg.start, seg.end, selected):
            continue

        chunks = _split_words(seg.text, max_words)
        chunk_dur = (seg.end - seg.start) / len(chunks)

        for i, chunk in enumerate(chunks):
            t_start = seg.start + i * chunk_dur
            t_end = seg.start + (i + 1) * chunk_dur
            entries.append(_srt_entry(entry_id, t_start, t_end, chunk))
            entry_id += 1

    if not entries:
        # Fallback: subtitle all segments when edit plan produced no intervals
        for seg in transcript.segments:
            chunks = _split_words(seg.text, max_words)
            chunk_dur = (seg.end - seg.start) / len(chunks)
            for i, chunk in enumerate(chunks):
                t_start = seg.start + i * chunk_dur
                t_end = seg.start + (i + 1) * chunk_dur
                entries.append(_srt_entry(entry_id, t_start, t_end, chunk))
                entry_id += 1

    logger.info(f"Generated {len(entries)} subtitle entries")
    return "\n".join(entries)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _overlaps_any(start: float, end: float, intervals: list[tuple[float, float]]) -> bool:
    return any(start < iv_end and end > iv_start for iv_start, iv_end in intervals)


def _split_words(text: str, max_words: int) -> list[str]:
    words = text.split()
    if len(words) <= max_words:
        return [text]
    return [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]


def _srt_entry(entry_id: int, start: float, end: float, text: str) -> str:
    return f"{entry_id}\n{_srt_time(start)} --> {_srt_time(end)}\n{text}\n"


def _srt_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
