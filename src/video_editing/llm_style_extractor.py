"""Stage 3 (LLM): Extract style profile from example videos using Claude vision.

Sends sampled keyframes to Claude and asks it to describe the editing style:
cut frequency, text overlay patterns, pacing, visual aesthetic.

Returns (StyleProfile, style_notes_str) — the natural language notes are passed
to the LLM planner so it can reason about the style in depth.

To swap the model: change VISION_MODEL in shared/llm_config.py.
"""

import base64
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import anthropic

from shared.llm_config import VISION_MODEL
from shared.schemas.video_contracts import StyleProfile
from shared.utils.ffmpeg import extract_keyframes
from shared.utils.logging import get_logger
from .style_extractor import DEFAULT_STYLE  # fallback

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

_PROMPT = """\
You are analyzing keyframes from a short-form vlog video to extract its editing style.
Each frame is labeled with its timestamp in the video.

Analyze the frames and return a JSON object with EXACTLY these fields:

{
  "avg_clip_duration": <float — estimated seconds per clip, e.g. 4.5>,
  "avg_subtitle_words": <float — avg words per subtitle/text line, e.g. 6.0>,
  "subtitle_density_per_min": <float — estimated text overlays per minute, e.g. 18.0>,
  "subtitle_position": <"center" or "lower_third">,
  "font_name": <string — font you can identify, or "Arial" if unclear>,
  "font_size_ratio": <float — estimated text height / frame height, e.g. 0.04>,
  "cut_frequency_per_min": <float — estimated cuts per minute, e.g. 12.0>,
  "intro_hook_duration": <float — estimated seconds for intro hook, e.g. 3.0>,
  "silence_trim": <true or false>,
  "style_notes": "<detailed natural language description: visual aesthetic, pacing energy, \
text style (position, timing, content type), shot variety, color grading, transitions>"
}

Focus especially on:
  - TEXT OVERLAYS: look carefully at every frame for any text/captions/labels burned into the video. \
Describe their position (center, lower-third, top), size (large, medium, small relative to frame), \
color, font style, how often they appear, what kind of content they contain (location, activity, mood, emoji). \
This is the most important style element to capture. \
For vlog-style content, distinguish between MINIMALIST timestamp labels (e.g. "morning coffee", \
"subway ride", "golden hour") vs random commentary/reactions. Only the timestamp-anchored labels matter.
  - Pacing energy and cut frequency
  - Shot variety (close-up vs wide vs b-roll mix)
  - Color grading / mood / visual aesthetic
  - Transitions between clips

Return ONLY the JSON object — no markdown, no explanation."""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def llm_extract_style(
    example_files: list[Path],
    stub: bool = False,
) -> tuple[StyleProfile, str]:
    """Analyze example videos with Claude vision.

    Returns:
        (StyleProfile, style_notes) — style_notes is the free-text description
        for the LLM planner to use when designing the edit.
    """
    if stub:
        return _stub_result()

    if not example_files:
        logger.warning("No example videos — using default style profile")
        return DEFAULT_STYLE, "Default style: snappy cuts every 5s, bold text lower-third, high energy."

    logger.info(f"Analyzing style from {len(example_files)} example video(s) with {VISION_MODEL}...")

    client = anthropic.Anthropic()

    with tempfile.TemporaryDirectory() as tmpdir:
        all_frames: list[tuple[float, Path, str]] = []  # (ts, path, video_name)

        for video in example_files:
            out_dir = Path(tmpdir) / video.stem
            try:
                frames = extract_keyframes(video, out_dir, interval_secs=3.0, max_frames=12)
                for ts, fp in frames:
                    all_frames.append((ts, fp, video.name))
            except Exception as e:
                logger.warning(f"Could not extract frames from {video.name}: {e}")

        if not all_frames:
            logger.warning("No frames extracted from examples — using default style")
            return DEFAULT_STYLE, "Default style."

        content = _build_content(all_frames, _PROMPT)

    with client.messages.stream(
        model=VISION_MODEL,
        max_tokens=2048,
        messages=[{"role": "user", "content": content}],
    ) as stream:
        response = stream.get_final_message()

    raw_text = next((b.text for b in response.content if b.type == "text"), "")
    return _parse_style_response(raw_text)


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _build_content(
    frames: list[tuple[float, Path, str]],
    prompt: str,
) -> list[dict]:
    """Build the multipart content list for the Claude API call."""
    content: list[dict] = []
    for ts, fp, video_name in frames:
        content.append({"type": "text", "text": f"[{video_name} — {ts:.1f}s]"})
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


def _parse_style_response(text: str) -> tuple[StyleProfile, str]:
    text = _strip_code_block(text)
    try:
        data = json.loads(text)
        style_notes = data.pop("style_notes", "")
        profile = StyleProfile(
            avg_clip_duration=float(data.get("avg_clip_duration", DEFAULT_STYLE.avg_clip_duration)),
            avg_subtitle_words=float(data.get("avg_subtitle_words", DEFAULT_STYLE.avg_subtitle_words)),
            subtitle_density_per_min=float(data.get("subtitle_density_per_min", DEFAULT_STYLE.subtitle_density_per_min)),
            subtitle_position=str(data.get("subtitle_position", DEFAULT_STYLE.subtitle_position)),
            font_name=str(data.get("font_name", DEFAULT_STYLE.font_name)),
            font_size_ratio=float(data.get("font_size_ratio", DEFAULT_STYLE.font_size_ratio)),
            cut_frequency_per_min=float(data.get("cut_frequency_per_min", DEFAULT_STYLE.cut_frequency_per_min)),
            intro_hook_duration=float(data.get("intro_hook_duration", DEFAULT_STYLE.intro_hook_duration)),
            silence_trim=bool(data.get("silence_trim", DEFAULT_STYLE.silence_trim)),
        )
        logger.info(f"LLM style: clips={profile.avg_clip_duration}s, cuts={profile.cut_frequency_per_min}/min")
        return profile, style_notes
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        logger.warning(f"Could not parse style response ({e}), using defaults")
        return DEFAULT_STYLE, text  # pass raw text as style notes fallback


def _strip_code_block(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[1:end])
    return text.strip()


def _stub_result() -> tuple[StyleProfile, str]:
    logger.info("Using stub LLM style extraction")
    notes = (
        "Fast-paced lifestyle vlog. Cuts every 4-5s on action. "
        "Bold white text in lower-third, appears in first 1s of each clip. "
        "High saturation, warm tones. Mix of close-ups and medium shots."
    )
    return DEFAULT_STYLE, notes
