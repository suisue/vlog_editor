"""Stage 1: Ingest example videos and raw footage."""

import sys
from pathlib import Path

# Allow imports from project root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.utils.ffmpeg import collect_video_files, get_video_duration
from shared.utils.logging import get_logger

logger = get_logger(__name__)


def load_example_videos(examples_dir: Path) -> list[Path]:
    """Discover example style videos in the examples directory."""
    files = collect_video_files(examples_dir)
    if not files:
        logger.warning(f"No video files found in examples: {examples_dir}")
    else:
        logger.info(f"Found {len(files)} example video(s)")
    return files


def load_raw_footage(raw_dir: Path) -> list[Path]:
    """Discover raw footage files. Raises if none found."""
    files = collect_video_files(raw_dir)
    if not files:
        raise FileNotFoundError(f"No video files found in raw footage: {raw_dir}")
    logger.info(f"Found {len(files)} raw footage file(s)")
    return files


def get_footage_durations(footage_files: list[Path]) -> dict[str, float]:
    """Return {file_path_str: duration_seconds} for each footage file."""
    durations: dict[str, float] = {}
    for f in footage_files:
        try:
            durations[str(f)] = get_video_duration(f)
        except Exception as e:
            logger.warning(f"Could not read duration for {f.name}: {e}")
            durations[str(f)] = 0.0
    return durations
