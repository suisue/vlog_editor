"""Utility functions: ffprobe metadata, file detection, ffmpeg checks."""

import json
import shutil
import subprocess
from pathlib import Path

from .models import ClipInfo, Orientation

VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".flv"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp", ".heic"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a"}


def check_ffmpeg() -> bool:
    """Return True if ffmpeg and ffprobe are available on PATH."""
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def is_media_file(path: Path) -> bool:
    """Check if a file is a supported video or image."""
    return path.suffix.lower() in VIDEO_EXTENSIONS | IMAGE_EXTENSIONS


def is_video_file(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTENSIONS


def is_image_file(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTENSIONS


def is_audio_file(path: Path) -> bool:
    return path.suffix.lower() in AUDIO_EXTENSIONS


def ffprobe_metadata(path: Path) -> dict:
    """Run ffprobe and return parsed JSON metadata for a file."""
    cmd = [
        "ffprobe",
        "-v", "quiet",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {result.stderr}")
    return json.loads(result.stdout)


def get_clip_info(path: Path) -> ClipInfo:
    """Probe a media file and return structured ClipInfo."""
    path = path.resolve()

    if is_image_file(path):
        # Use ffprobe even for images to get dimensions
        meta = ffprobe_metadata(path)
        stream = next(
            (s for s in meta.get("streams", []) if s.get("codec_type") == "video"),
            None,
        )
        if stream is None:
            raise ValueError(f"Cannot read image dimensions: {path}")
        w, h = int(stream["width"]), int(stream["height"])
        return ClipInfo(
            path=path,
            is_video=False,
            width=w,
            height=h,
            duration=None,
            has_audio=False,
            orientation=_detect_orientation(w, h),
        )

    # Video file
    meta = ffprobe_metadata(path)
    video_stream = next(
        (s for s in meta.get("streams", []) if s.get("codec_type") == "video"),
        None,
    )
    if video_stream is None:
        raise ValueError(f"No video stream found in {path}")

    audio_stream = next(
        (s for s in meta.get("streams", []) if s.get("codec_type") == "audio"),
        None,
    )

    w = int(video_stream["width"])
    h = int(video_stream["height"])

    # Duration: try stream first, fall back to format
    duration = float(
        video_stream.get("duration")
        or meta.get("format", {}).get("duration", 0)
    )

    return ClipInfo(
        path=path,
        is_video=True,
        width=w,
        height=h,
        duration=duration,
        has_audio=audio_stream is not None,
        orientation=_detect_orientation(w, h),
    )


def collect_media_files(paths: list[Path]) -> list[Path]:
    """Given a list of files and/or directories, return all media files sorted by name."""
    files: list[Path] = []
    for p in paths:
        p = p.resolve()
        if p.is_dir():
            files.extend(
                sorted(f for f in p.iterdir() if f.is_file() and is_media_file(f))
            )
        elif p.is_file() and is_media_file(p):
            files.append(p)
    return files


def format_duration(seconds: float) -> str:
    """Format seconds as MM:SS."""
    m, s = divmod(int(seconds), 60)
    return f"{m:02d}:{s:02d}"


def _detect_orientation(width: int, height: int) -> Orientation:
    if width > height:
        return Orientation.LANDSCAPE
    elif height > width:
        return Orientation.PORTRAIT
    return Orientation.SQUARE
