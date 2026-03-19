"""Stage 2: Transcribe raw footage with faster-whisper (or stub for testing).

External model note:
- Real transcription uses faster-whisper: pip install faster-whisper
- The model (~150MB for 'base') is downloaded on first use from HuggingFace.
- For testing without a GPU or model, pass stub=True to transcribe_footage().
"""

import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.video_contracts import TranscriptData, TranscriptSegment, TranscriptWord
from shared.utils.ffmpeg import extract_audio
from shared.utils.logging import get_logger

logger = get_logger(__name__)


def transcribe_footage(footage_files: list[Path], stub: bool = False) -> TranscriptData:
    """Transcribe raw footage to text with word-level timestamps.

    Args:
        footage_files: list of video files to transcribe
        stub: if True, return a deterministic fake transcript (no model needed)
    """
    if stub:
        return _stub_transcript(footage_files)
    return _whisper_transcribe(footage_files)


def transcript_to_srt(transcript: TranscriptData) -> str:
    """Convert a TranscriptData object to SRT subtitle format string."""
    lines = []
    for seg in transcript.segments:
        lines.append(str(seg.id + 1))
        lines.append(f"{_srt_time(seg.start)} --> {_srt_time(seg.end)}")
        lines.append(seg.text)
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _stub_transcript(footage_files: list[Path]) -> TranscriptData:
    """Deterministic fake transcript for smoke tests."""
    logger.info("Using stub transcription (no Whisper model required)")
    source = str(footage_files[0]) if footage_files else "stub.mp4"

    raw_segments = [
        (0, "Hey everyone, welcome back to my channel.", 0.0, 3.5),
        (1, "Today I'm going to show you my morning routine.", 3.8, 7.2),
        (2, "It has completely changed my life and productivity.", 7.5, 11.0),
        (3, "Let me know in the comments if you want more tips.", 11.5, 15.0),
    ]

    segments = [
        TranscriptSegment(id=idx, text=text, start=start, end=end)
        for idx, text, start, end in raw_segments
    ]
    full_text = " ".join(s.text for s in segments)

    return TranscriptData(
        source_file=source,
        language="en",
        duration=15.0,
        segments=segments,
        full_text=full_text,
    )


def _whisper_transcribe(footage_files: list[Path]) -> TranscriptData:
    """Transcribe using faster-whisper. Requires: pip install faster-whisper"""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise ImportError(
            "faster-whisper is required for transcription.\n"
            "  Install: pip install faster-whisper\n"
            "  Or use --stub-transcribe for testing without a model."
        )

    logger.info("Loading Whisper model (base, cpu)...")
    model = WhisperModel("base", device="cpu", compute_type="int8")

    all_segments: list[TranscriptSegment] = []
    total_duration = 0.0
    seg_id = 0
    primary_source = str(footage_files[0]) if footage_files else ""

    with tempfile.TemporaryDirectory() as tmpdir:
        for footage_file in footage_files:
            audio_path = Path(tmpdir) / f"{footage_file.stem}.wav"
            logger.info(f"Extracting audio from {footage_file.name}...")
            extract_audio(footage_file, audio_path)

            logger.info(f"Transcribing {footage_file.name}...")
            segments_iter, info = model.transcribe(
                str(audio_path),
                word_timestamps=True,
                language="en",
            )
            total_duration = max(total_duration, info.duration)

            for seg in segments_iter:
                words = []
                if seg.words:
                    words = [
                        TranscriptWord(
                            word=w.word.strip(),
                            start=w.start,
                            end=w.end,
                            confidence=w.probability,
                        )
                        for w in seg.words
                    ]
                all_segments.append(
                    TranscriptSegment(
                        id=seg_id,
                        text=seg.text.strip(),
                        start=seg.start,
                        end=seg.end,
                        words=words,
                    )
                )
                seg_id += 1

    full_text = " ".join(s.text for s in all_segments)
    return TranscriptData(
        source_file=primary_source,
        language="en",
        duration=total_duration,
        segments=all_segments,
        full_text=full_text,
    )


def _srt_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
