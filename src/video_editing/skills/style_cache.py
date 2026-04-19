"""Skill: Style Profile Caching

Cache extracted style profiles per examples folder so we don't re-analyze
the same example videos with Claude vision on every run.

Cache key: hash of (sorted filenames + file sizes + modification times).
If any example file is added, removed, or modified, the cache invalidates.

Cache location: .style_cache/ inside the examples directory.
"""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.schemas.video_contracts import StyleProfile
from shared.utils.logging import get_logger

logger = get_logger(__name__)

_CACHE_DIR_NAME = ".style_cache"
_PROFILE_FILE = "style_profile.json"
_NOTES_FILE = "style_notes.txt"
_HASH_FILE = "cache_key.txt"


def get_cached_style(examples_dir: Path) -> tuple[StyleProfile, str] | None:
    """Return cached (StyleProfile, style_notes) if cache is valid, else None."""
    cache_dir = examples_dir / _CACHE_DIR_NAME
    if not cache_dir.is_dir():
        return None

    hash_file = cache_dir / _HASH_FILE
    profile_file = cache_dir / _PROFILE_FILE
    notes_file = cache_dir / _NOTES_FILE

    if not (hash_file.exists() and profile_file.exists() and notes_file.exists()):
        return None

    # Check if cache key matches current state
    current_key = _compute_cache_key(examples_dir)
    cached_key = hash_file.read_text().strip()

    if current_key != cached_key:
        logger.info("Style cache invalidated (examples changed)")
        return None

    try:
        data = json.loads(profile_file.read_text())
        profile = StyleProfile(**data)
        notes = notes_file.read_text()
        logger.info(f"Loaded cached style profile from {cache_dir}")
        return profile, notes
    except Exception as e:
        logger.warning(f"Could not load cached style ({e}), will re-extract")
        return None


def save_style_cache(
    examples_dir: Path,
    profile: StyleProfile,
    style_notes: str,
) -> None:
    """Save extracted style profile to cache."""
    cache_dir = examples_dir / _CACHE_DIR_NAME
    cache_dir.mkdir(exist_ok=True)

    cache_key = _compute_cache_key(examples_dir)

    (cache_dir / _HASH_FILE).write_text(cache_key)
    (cache_dir / _PROFILE_FILE).write_text(
        json.dumps(profile.model_dump(), indent=2)
    )
    (cache_dir / _NOTES_FILE).write_text(style_notes)

    logger.info(f"Cached style profile → {cache_dir}")


def _compute_cache_key(examples_dir: Path) -> str:
    """Compute a hash of the examples directory contents.

    Includes: sorted filenames, file sizes, modification times.
    This means adding, removing, or re-recording any example invalidates the cache.
    """
    from shared.utils.ffmpeg import VIDEO_EXTENSIONS

    entries: list[str] = []
    for f in sorted(examples_dir.iterdir()):
        if f.is_file() and f.suffix.lower() in VIDEO_EXTENSIONS:
            stat = f.stat()
            entries.append(f"{f.name}|{stat.st_size}|{int(stat.st_mtime)}")

    content = "\n".join(entries)
    return hashlib.sha256(content.encode()).hexdigest()[:16]
