"""Stage 3: Extract lightweight style features from example videos.

V1 uses heuristics (duration, clip count) rather than model-based analysis.
Style dimensions approximated:
- avg_clip_duration
- cut_frequency_per_min
- subtitle_density_per_min
- subtitle_position
- font_name / font_size_ratio
- intro_hook_duration
- silence_trim tendency
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.video_contracts import StyleProfile
from shared.utils.ffmpeg import get_video_duration
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# Used when no examples are provided or analysis fails
DEFAULT_STYLE = StyleProfile(
    avg_clip_duration=5.0,
    avg_subtitle_words=8.0,
    subtitle_density_per_min=20.0,
    subtitle_position="lower_third",
    font_name="Arial",
    font_size_ratio=0.04,
    cut_frequency_per_min=8.0,
    intro_hook_duration=3.0,
    silence_trim=True,
)


def extract_style_profile(example_files: list[Path]) -> StyleProfile:
    """Compute a StyleProfile from example videos using heuristics.

    When no examples are provided, returns DEFAULT_STYLE.
    """
    if not example_files:
        logger.warning("No example videos — using default style profile")
        return DEFAULT_STYLE

    logger.info(f"Extracting style from {len(example_files)} example(s)...")

    durations: list[float] = []
    for f in example_files:
        try:
            d = get_video_duration(f)
            if d > 0:
                durations.append(d)
        except Exception as e:
            logger.warning(f"Skipping {f.name}: {e}")

    if not durations:
        logger.warning("Could not read any example durations — using default style")
        return DEFAULT_STYLE

    total_dur = sum(durations)
    n = len(durations)
    avg_dur = total_dur / n

    # --- Cut frequency heuristic ---
    # Short-form content (< 60s) cuts every ~5s → ~12/min
    # Medium (60–180s) cuts every ~7s → ~8.5/min
    # Longer clips cut less
    if avg_dur < 60:
        cut_freq = 60.0 / 5.0
    elif avg_dur < 180:
        cut_freq = 60.0 / 7.0
    else:
        cut_freq = 60.0 / 9.0

    # --- Subtitle density heuristic ---
    # Dense commentary (> 4 words/sec) → ~20 subtitles/min
    # Sparse → ~10/min. Use total duration as proxy.
    subtitle_density = min(30.0, max(10.0, 20.0 * (60.0 / max(total_dur, 60.0))))

    # --- Intro hook: first 10% of avg duration, capped at 5s ---
    intro_hook = round(min(5.0, avg_dur * 0.10), 1)

    # --- Avg clip duration: shorter clips = snappier style ---
    avg_clip = round(max(3.0, avg_dur / max(n * 2, 1)), 1)

    profile = StyleProfile(
        avg_clip_duration=avg_clip,
        avg_subtitle_words=8.0,
        subtitle_density_per_min=round(subtitle_density, 1),
        subtitle_position="lower_third",
        font_name="Arial",
        font_size_ratio=0.04,
        cut_frequency_per_min=round(cut_freq, 1),
        intro_hook_duration=intro_hook,
        silence_trim=True,
    )

    logger.info(
        f"Style → avg_clip={profile.avg_clip_duration}s  "
        f"cuts={profile.cut_frequency_per_min}/min  "
        f"subtitles={profile.subtitle_density_per_min}/min"
    )
    return profile
