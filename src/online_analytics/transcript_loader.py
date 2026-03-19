"""Stage 1: Load transcript from JSON or plain text.

Accepted inputs:
- transcript.json — output from video_editing pipeline (TranscriptData schema)
- .txt file — plain text, converted to a single-segment transcript
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.video_contracts import TranscriptData, TranscriptSegment
from shared.utils.io import load_json
from shared.utils.logging import get_logger

logger = get_logger(__name__)


def load_transcript(transcript_path: Path) -> TranscriptData:
    """Load a transcript from .json or .txt file."""
    if not transcript_path.exists():
        raise FileNotFoundError(f"Transcript not found: {transcript_path}")

    suffix = transcript_path.suffix.lower()
    if suffix == ".json":
        return _load_json(transcript_path)
    elif suffix in (".txt", ".md"):
        return _load_text(transcript_path)
    else:
        raise ValueError(
            f"Unsupported transcript format '{suffix}'. Expected .json or .txt"
        )


def get_full_text(transcript: TranscriptData) -> str:
    """Return the full concatenated text of a transcript."""
    if transcript.full_text:
        return transcript.full_text
    return " ".join(s.text for s in transcript.segments)


# ---------------------------------------------------------------------------
# Private
# ---------------------------------------------------------------------------

def _load_json(path: Path) -> TranscriptData:
    data = load_json(path)
    transcript = TranscriptData(**data)
    logger.info(
        f"Loaded JSON transcript: {len(transcript.segments)} segments, "
        f"{transcript.duration:.1f}s"
    )
    return transcript


def _load_text(path: Path) -> TranscriptData:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"Transcript file is empty: {path}")

    # Estimate duration at ~150 words per minute
    word_count = len(text.split())
    estimated_duration = word_count / 150.0 * 60.0

    segment = TranscriptSegment(
        id=0,
        text=text,
        start=0.0,
        end=estimated_duration,
        words=[],
    )
    logger.info(f"Loaded text transcript: {word_count} words, ~{estimated_duration:.0f}s")
    return TranscriptData(
        source_file=str(path),
        language="en",
        duration=estimated_duration,
        segments=[segment],
        full_text=text,
    )
