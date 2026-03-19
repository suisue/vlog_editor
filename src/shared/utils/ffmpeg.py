"""FFmpeg/ffprobe utilities shared across subsystems.

These wrap the same ffprobe logic that exists in src/vlog_editor/utils.py
so that video_editing/ can use them without importing from the legacy package.
"""

import json
import shutil
import subprocess
from pathlib import Path

VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v", ".flv"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp", ".heic"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".aac", ".flac", ".ogg", ".m4a"}


def check_ffmpeg() -> bool:
    """Return True if ffmpeg and ffprobe are both on PATH."""
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def is_video_file(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTENSIONS


def is_image_file(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_EXTENSIONS


def ffprobe_metadata(path: Path) -> dict:
    """Run ffprobe and return parsed JSON metadata."""
    cmd = [
        "ffprobe", "-v", "quiet",
        "-print_format", "json",
        "-show_format", "-show_streams",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {result.stderr}")
    return json.loads(result.stdout)


def get_video_duration(path: Path) -> float:
    """Return the duration in seconds of a video file."""
    meta = ffprobe_metadata(path)
    video_stream = next(
        (s for s in meta.get("streams", []) if s.get("codec_type") == "video"),
        None,
    )
    if video_stream:
        raw = video_stream.get("duration") or meta.get("format", {}).get("duration", 0)
        return float(raw)
    return float(meta.get("format", {}).get("duration", 0))


def collect_video_files(directory: Path) -> list[Path]:
    """Return sorted list of video files in a directory."""
    if not directory.is_dir():
        return []
    return sorted(f for f in directory.iterdir() if f.is_file() and is_video_file(f))


def extract_keyframes(
    video_path: Path,
    out_dir: Path,
    interval_secs: float = 3.0,
    max_frames: int = 20,
    width: int = 640,
) -> list[tuple[float, Path]]:
    """Extract JPEG keyframes from a video at regular intervals.

    Returns a list of (timestamp_seconds, jpeg_path) tuples.
    Resizes frames to `width` pixels wide (maintains aspect ratio) to keep
    base64 payloads small when sending to vision models.
    """
    out_dir.mkdir(parents=True, exist_ok=True)

    duration = get_video_duration(video_path)
    if duration <= 0:
        return []

    # Adjust interval so we never exceed max_frames
    actual_interval = max(interval_secs, duration / max_frames)

    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vf", f"fps=1/{actual_interval:.3f},scale={width}:-2",
        "-frames:v", str(max_frames),
        "-q:v", "3",                        # JPEG quality (2=best, 31=worst)
        str(out_dir / "frame_%04d.jpg"),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Keyframe extraction failed: {result.stderr[:300]}")

    frames: list[tuple[float, Path]] = []
    for i, jpg in enumerate(sorted(out_dir.glob("frame_*.jpg"))):
        timestamp = round(i * actual_interval, 2)
        frames.append((timestamp, jpg))

    return frames


def extract_audio(video_path: Path, audio_path: Path) -> None:
    """Extract audio track from video to a 16kHz WAV file (for Whisper)."""
    cmd = [
        "ffmpeg", "-y",
        "-i", str(video_path),
        "-vn", "-acodec", "pcm_s16le", "-ar", "16000", "-ac", "1",
        str(audio_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Audio extraction failed: {result.stderr}")
