"""Stage 3b (LLM): Scan raw footage and identify the best shots using Claude vision.

Sends sampled keyframes to Claude and gets back a structured shot list:
each shot has a timestamp, description, interest score, and include recommendation.

This replaces the need for speech-based segmentation — works for visual-only content
(no talking, music-only output).

To swap the model: change SCANNER_MODEL in shared/llm_config.py.
"""

import base64
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import anthropic

from shared.llm_config import SCANNER_MODEL
from shared.utils.ffmpeg import extract_keyframes, get_video_duration
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# A shot entry returned by the scanner
ShotEntry = dict  # {timestamp, end_timestamp, description, interest_score, shot_type, include, reason}

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

_PROMPT = """\
You are analyzing keyframes from raw video footage to identify the best shots for \
a short-form vlog edit. Each frame is labeled with its timestamp.

This is VISUAL-ONLY content — no speech or narration will be used. \
The final video will have background music only. Select based purely on visual quality.

For each notable moment, return a JSON array of shot objects:

[
  {
    "timestamp": <float — start time in seconds>,
    "end_timestamp": <float — estimated end time in seconds>,
    "description": "<brief description of what's visually happening>",
    "interest_score": <integer 1-10 — visual interest and energy>,
    "shot_type": "<close-up | medium | wide | b-roll | transition>",
    "include": <true or false>,
    "reason": "<why include or exclude>"
  }
]

Scoring guide:
  9-10 — stunning, dynamic, great composition, strong visual hook
  7-8  — good shot, clear subject, interesting motion or texture
  5-6  — usable but ordinary
  3-4  — static, unflattering, or repetitive
  1-2  — blurry, badly exposed, or unusable

Prioritize: visual dynamism, good framing, interesting actions/reactions/textures.
Avoid: blurry frames, harsh exposure, static empty shots.
Include shots scoring 6+ unless the total runtime would exceed 3x the target.

Return ONLY the JSON array — no markdown, no explanation."""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def llm_scan_footage(
    footage_files: list[Path],
    stub: bool = False,
) -> list[ShotEntry]:
    """Analyze raw footage with Claude vision and return a ranked shot list.

    Each entry: {timestamp, end_timestamp, description, interest_score,
                 shot_type, include, reason, source_file}
    """
    if stub:
        return _stub_shot_list(footage_files)

    if not footage_files:
        raise ValueError("No footage files to scan")

    logger.info(f"Scanning {len(footage_files)} footage file(s) with {SCANNER_MODEL}...")

    client = anthropic.Anthropic()
    all_shots: list[ShotEntry] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        for video in footage_files:
            out_dir = Path(tmpdir) / video.stem
            try:
                vid_duration = get_video_duration(video)
                frames = extract_keyframes(video, out_dir, interval_secs=2.5, max_frames=24)
            except Exception as e:
                logger.warning(f"Could not extract frames from {video.name}: {e}")
                continue

            if not frames:
                continue

            duration_note = (
                f"\n\nIMPORTANT: This video ({video.name}) is {vid_duration:.1f} seconds long. "
                f"All timestamps MUST be between 0.0 and {vid_duration:.1f}. "
                f"Do NOT return timestamps beyond the video duration."
            )
            content = _build_content(frames, _PROMPT + duration_note)

            with client.messages.stream(
                model=SCANNER_MODEL,
                max_tokens=2048,
                messages=[{"role": "user", "content": content}],
            ) as stream:
                response = stream.get_final_message()

            raw_text = next((b.text for b in response.content if b.type == "text"), "[]")
            shots = _parse_shot_list(raw_text, source_file=str(video))
            all_shots.extend(shots)
            logger.info(f"  {video.name}: {len(shots)} shots identified")

    included = sum(1 for s in all_shots if s.get("include"))
    logger.info(f"Shot scan complete: {len(all_shots)} shots, {included} recommended for inclusion")
    return all_shots


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _build_content(frames: list[tuple[float, Path]], prompt: str) -> list[dict]:
    content: list[dict] = []
    for ts, fp in frames:
        content.append({"type": "text", "text": f"[{ts:.1f}s]"})
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/jpeg",
                "data": base64.standard_b64encode(fp.read_bytes()).decode(),
            },
        })
    content.append({"type": "text", "text": prompt})
    return content


def _parse_shot_list(text: str, source_file: str) -> list[ShotEntry]:
    text = _strip_code_block(text)
    try:
        shots = json.loads(text)
        if not isinstance(shots, list):
            raise ValueError("Expected a JSON array")
        for shot in shots:
            shot["source_file"] = source_file
        return shots
    except (json.JSONDecodeError, ValueError) as e:
        logger.warning(f"Could not parse shot list ({e})")
        return []


def _strip_code_block(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[1:end])
    return text.strip()


def _stub_shot_list(footage_files: list[Path]) -> list[ShotEntry]:
    """Return a deterministic fake shot list for testing."""
    logger.info("Using stub LLM video scanner")
    source = str(footage_files[0]) if footage_files else "stub.mp4"

    return [
        {"timestamp": 0.0,  "end_timestamp": 4.0,  "description": "Opening wide shot — establishing scene",     "interest_score": 8, "shot_type": "wide",     "include": True,  "reason": "Strong opening shot",      "source_file": source},
        {"timestamp": 4.0,  "end_timestamp": 8.5,  "description": "Close-up detail — texture and motion",       "interest_score": 9, "shot_type": "close-up", "include": True,  "reason": "High visual interest",     "source_file": source},
        {"timestamp": 8.5,  "end_timestamp": 12.0, "description": "Medium shot — main subject in action",       "interest_score": 8, "shot_type": "medium",   "include": True,  "reason": "Good energy and framing",  "source_file": source},
        {"timestamp": 12.0, "end_timestamp": 15.0, "description": "Static background — nothing happening",      "interest_score": 3, "shot_type": "wide",     "include": False, "reason": "Too static, low interest", "source_file": source},
        {"timestamp": 15.0, "end_timestamp": 20.0, "description": "B-roll — environment detail shot",           "interest_score": 7, "shot_type": "b-roll",   "include": True,  "reason": "Good b-roll texture",      "source_file": source},
        {"timestamp": 20.0, "end_timestamp": 25.0, "description": "Close-up reaction / payoff moment",          "interest_score": 9, "shot_type": "close-up", "include": True,  "reason": "Emotional peak moment",    "source_file": source},
        {"timestamp": 25.0, "end_timestamp": 30.0, "description": "Wide shot transition — movement",            "interest_score": 6, "shot_type": "wide",     "include": True,  "reason": "Good transition shot",     "source_file": source},
        {"timestamp": 30.0, "end_timestamp": 35.0, "description": "Detail b-roll — ambient atmosphere",         "interest_score": 7, "shot_type": "b-roll",   "include": True,  "reason": "Adds visual variety",      "source_file": source},
    ]
