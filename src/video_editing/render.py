"""Stage 6: Render the final edited video using FFmpeg.

Approach:
1. Cut each edit interval from raw footage to a temp clip
2. Concatenate temp clips
3. Burn-in subtitles from .srt file

Falls back to copying the first raw file if ffmpeg render fails.
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.video_contracts import EditPlan, StyleProfile
from shared.utils.ffmpeg import get_video_duration
from shared.utils.logging import get_logger

logger = get_logger(__name__)


def render_edited_video(
    raw_files: list[Path],
    edit_plan: EditPlan,
    srt_path: Path,
    output_path: Path,
    style_profile: StyleProfile,
) -> dict:
    """Render the edited video. Returns a dict with duration/size/path."""
    if not raw_files:
        raise FileNotFoundError("No raw footage files to render")

    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        return _ffmpeg_render(raw_files, edit_plan, srt_path, output_path, style_profile)
    except Exception as e:
        logger.warning(f"FFmpeg render failed ({e}), falling back to copy")
        return _copy_fallback(raw_files[0], output_path)


# ---------------------------------------------------------------------------
# Private
# ---------------------------------------------------------------------------

def _ffmpeg_render(
    raw_files: list[Path],
    edit_plan: EditPlan,
    srt_path: Path,
    output_path: Path,
    style_profile: StyleProfile,
) -> dict:
    if not edit_plan.intervals:
        logger.warning("No edit intervals — copying first raw file")
        return _copy_fallback(raw_files[0], output_path)

    font_size = max(16, int(style_profile.font_size_ratio * 1080))

    # Build a name→path lookup for source resolution
    raw_by_name = {f.name: f for f in raw_files}
    raw_by_path = {str(f): f for f in raw_files}

    # Cache real durations to clamp invalid timestamps
    _duration_cache: dict[str, float] = {}
    def _get_duration(src: Path) -> float:
        key = str(src)
        if key not in _duration_cache:
            try:
                _duration_cache[key] = get_video_duration(src)
            except Exception:
                _duration_cache[key] = 0.0
        return _duration_cache[key]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir_path = Path(tmpdir)
        temp_clips: list[Path] = []

        for i, interval in enumerate(edit_plan.intervals):
            src = _resolve_source(interval.source_file, raw_by_path, raw_by_name, raw_files)
            if src is None:
                logger.warning(f"Source not found for interval {i}: {interval.source_file}")
                continue

            # Clamp timestamps to actual video duration
            src_dur = _get_duration(src)
            start = max(0.0, min(interval.start, src_dur - 0.1))
            end = min(interval.end, src_dur)
            if end - start < 0.5:
                logger.warning(f"Interval {i} too short after clamping for {src.name} "
                               f"({interval.start}-{interval.end} vs {src_dur:.1f}s) — skipping")
                continue

            clip_path = tmpdir_path / f"clip_{i:03d}.mp4"
            duration = round(end - start, 3)

            # Speed adjustment
            speed = getattr(interval, "speed", 1.0) or 1.0
            speed = max(0.25, min(speed, 8.0))  # clamp to sane range

            # Build video filter chain
            vf_parts = [
                "scale=1080:1920:force_original_aspect_ratio=decrease",
                "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black",
                "setsar=1",
            ]
            af_parts = []

            if speed != 1.0:
                vf_parts.append(f"setpts=PTS/{speed}")
                # Audio speed: atempo only supports 0.5-2.0, chain for higher
                remaining = speed
                while remaining > 2.0:
                    af_parts.append("atempo=2.0")
                    remaining /= 2.0
                if remaining != 1.0:
                    af_parts.append(f"atempo={remaining:.4f}")

            # Transition: add fade in/out for crossfade or fade_black
            transition = getattr(interval, "transition", None)
            t_dur = getattr(interval, "transition_duration", 0.5) or 0.5
            if transition == "fade_black":
                vf_parts.append(f"fade=t=in:st=0:d={t_dur}")
                af_parts.insert(0, f"afade=t=in:st=0:d={t_dur}")
            elif transition == "crossfade" and temp_clips:
                # Crossfade: fade in this clip (the previous clip's fade-out
                # is handled by appending a fade-out to the prior clip)
                vf_parts.append(f"fade=t=in:st=0:d={t_dur}")
                af_parts.insert(0, f"afade=t=in:st=0:d={t_dur}")
                # Add fade-out to the previous clip
                _add_fade_out(temp_clips[-1], t_dur, tmpdir_path)

            vf = ",".join(vf_parts)
            cmd = [
                "ffmpeg", "-y",
                "-ss", str(start),
                "-i", str(src),
                "-t", str(duration),
                "-map", "0:v:0", "-map", "0:a:0?",
                "-vf", vf,
            ]
            if af_parts:
                cmd += ["-af", ",".join(af_parts)]
            cmd += [
                "-c:v", "libx264", "-c:a", "aac",
                "-avoid_negative_ts", "make_zero",
                str(clip_path),
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode == 0 and clip_path.stat().st_size > 1000:
                temp_clips.append(clip_path)
            else:
                logger.warning(f"Cut clip {i} failed or empty: {result.stderr[:300]}")

        if not temp_clips:
            logger.warning("No clips cut — falling back to copy")
            return _copy_fallback(raw_files[0], output_path)

        # Concatenate
        concat_path = _concat_clips(temp_clips, tmpdir_path)

        # Burn subtitles
        final_path = _burn_subtitles(concat_path, srt_path, output_path, font_size)

    # Copy to final output if burn didn't write directly there
    if final_path != output_path and final_path.exists():
        shutil.copy(str(final_path), str(output_path))

    file_size = output_path.stat().st_size / (1024 * 1024) if output_path.exists() else 0.0
    logger.info(f"Rendered: {output_path} ({file_size:.1f} MB, {edit_plan.total_selected_duration:.1f}s)")
    return {
        "duration": edit_plan.total_selected_duration,
        "file_size_mb": round(file_size, 1),
        "output_path": str(output_path),
    }


def _resolve_source(
    source_str: str,
    by_path: dict[str, Path],
    by_name: dict[str, Path],
    raw_files: list[Path],
) -> Path | None:
    """Try to resolve a source file path."""
    # Exact path match
    if source_str in by_path:
        return by_path[source_str]
    p = Path(source_str)
    if p.exists():
        return p
    # Name-based match
    if p.name in by_name:
        return by_name[p.name]
    # Fall back to first raw file
    if raw_files:
        return raw_files[0]
    return None


def _add_fade_out(clip_path: Path, fade_dur: float, tmpdir: Path) -> None:
    """Re-encode the last clip with a fade-out for crossfade transitions."""
    try:
        faded = clip_path.parent / f"{clip_path.stem}_faded.mp4"
        cmd = [
            "ffmpeg", "-y",
            "-i", str(clip_path),
            "-vf", f"fade=t=out:st=0:d={fade_dur}:alpha=0",
            "-af", f"afade=t=out:st=0:d={fade_dur}",
            "-c:v", "libx264", "-c:a", "aac",
            str(faded),
        ]
        # Get clip duration to set fade start correctly
        dur = get_video_duration(clip_path)
        fade_start = max(0, dur - fade_dur)
        cmd = [
            "ffmpeg", "-y",
            "-i", str(clip_path),
            "-vf", f"fade=t=out:st={fade_start}:d={fade_dur}",
            "-af", f"afade=t=out:st={fade_start}:d={fade_dur}",
            "-c:v", "libx264", "-c:a", "aac",
            str(faded),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0 and faded.stat().st_size > 1000:
            # Replace original clip with faded version
            faded.rename(clip_path)
        else:
            logger.warning(f"Fade-out failed: {result.stderr[:200]}")
    except Exception as e:
        logger.warning(f"Fade-out skipped: {e}")


def _concat_clips(clips: list[Path], tmpdir: Path) -> Path:
    if len(clips) == 1:
        return clips[0]

    list_file = tmpdir / "clips.txt"
    list_file.write_text("\n".join(f"file '{c}'" for c in clips))
    concat_path = tmpdir / "concat.mp4"

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(list_file),
        "-c", "copy",
        str(concat_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        logger.warning(f"Concat failed: {result.stderr[:300]} — using first clip")
        return clips[0]
    return concat_path


def _burn_subtitles(
    video_path: Path,
    srt_path: Path,
    output_path: Path,
    font_size: int,
) -> Path:
    if not srt_path.exists() or srt_path.stat().st_size == 0:
        shutil.copy(str(video_path), str(output_path))
        return output_path

    srt_entries = _parse_srt(srt_path)
    if not srt_entries:
        shutil.copy(str(video_path), str(output_path))
        return output_path

    try:
        from moviepy import VideoFileClip, VideoClip, CompositeVideoClip
        from PIL import Image, ImageDraw, ImageFont

        video = VideoFileClip(str(video_path))
        w, h = video.size  # e.g. 1080x1920

        # Load PingFang SC Medium — clean sans-serif matching InShot style
        _font_path = "/System/Library/Fonts/PingFang.ttc"
        _font_size = max(28, int(h * 0.020))  # ~38px at 1920h — compact like InShot
        try:
            font = ImageFont.truetype(_font_path, size=_font_size, index=1)
        except Exception:
            font = ImageFont.truetype("Arial", size=_font_size)

        # Load Apple Color Emoji for emoji rendering
        _emoji_font_path = "/System/Library/Fonts/Apple Color Emoji.ttc"
        _emoji_size = int(_font_size * 0.9)
        try:
            emoji_font = ImageFont.truetype(_emoji_font_path, size=_emoji_size)
        except Exception:
            emoji_font = None

        _emoji_re = re.compile(
            "([\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF"
            "\U0001F900-\U0001F9FF\U0001FA00-\U0001FA6F\U0001FA70-\U0001FAFF"
            "\U00002702-\U000027B0\U0000FE00-\U0000FE0F\U0000200D"
            "\U00002600-\U000026FF\U00002700-\U000027BF]+)", re.UNICODE)

        def _make_text_overlay(text: str, duration: float) -> VideoClip:
            """Render InShot-style text overlay: compact white text, centered, with emoji."""
            text = text.strip()
            if not text:
                return None

            # Split text and emoji parts for separate rendering
            lines = text.split("\n")

            # Pre-render the text image once
            tmp = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            draw = ImageDraw.Draw(tmp)
            cx = w // 2
            cy = int(h * 0.50)  # center of frame, matching InShot style

            # Calculate total block height for centering
            line_height = int(_font_size * 1.4)
            total_height = line_height * len(lines)
            start_y = cy - total_height // 2

            # Measure max text width for background pill
            max_text_w = 0
            for line in lines:
                line = line.strip()
                if not line:
                    continue
                try:
                    bbox = draw.textbbox((0, 0), line, font=font, anchor="mm")
                    tw = bbox[2] - bbox[0]
                    max_text_w = max(max_text_w, tw)
                except Exception:
                    max_text_w = max(max_text_w, len(line) * _font_size)

            # Draw semi-transparent dark pill behind text for readability
            pill_pad_x = int(_font_size * 0.8)
            pill_pad_y = int(_font_size * 0.4)
            pill_x1 = cx - max_text_w // 2 - pill_pad_x
            pill_y1 = start_y - line_height // 2 - pill_pad_y
            pill_x2 = cx + max_text_w // 2 + pill_pad_x
            pill_y2 = start_y + total_height - line_height // 2 + pill_pad_y
            pill_radius = int(_font_size * 0.4)
            draw.rounded_rectangle(
                [pill_x1, pill_y1, pill_x2, pill_y2],
                radius=pill_radius,
                fill=(0, 0, 0, 90),  # subtle dark background
            )

            for i, line in enumerate(lines):
                line_y = start_y + i * line_height
                line = line.strip()
                if not line:
                    continue

                # Check if line is pure emoji
                stripped = _emoji_re.sub("", line).strip()
                if not stripped and emoji_font:
                    # Pure emoji line — render with emoji font
                    try:
                        draw.text((cx, line_y), line, font=emoji_font,
                                  fill=(255, 255, 255, 255), anchor="mm", align="center")
                    except Exception:
                        draw.text((cx, line_y), line, font=font,
                                  fill=(255, 255, 255, 240), anchor="mm", align="center")
                else:
                    # White text — no shadow needed with pill background
                    draw.text((cx, line_y), line, font=font,
                              fill=(255, 255, 255, 245), anchor="mm", align="center")

            frame_array = __import__("numpy").array(tmp)

            return VideoClip(
                lambda t: frame_array,
                duration=duration,
            ).with_position((0, 0))

        text_clips = []
        for start, end, text in srt_entries:
            if start >= video.duration:
                continue
            end = min(end, video.duration)
            dur = end - start
            if dur < 0.1:
                continue
            overlay = _make_text_overlay(text, dur)
            if overlay is not None:
                text_clips.append(overlay.with_start(start))

        if text_clips:
            final = CompositeVideoClip([video] + text_clips)
        else:
            final = video

        final.write_videofile(
            str(output_path),
            codec="libx264",
            audio_codec="aac",
            logger=None,
        )
        video.close()
        final.close()
        logger.info(f"Burned {len(text_clips)} text overlays (InShot-style, PingFang SC)")
    except Exception as e:
        logger.warning(f"Text overlay burn failed ({e}) — copying without subtitles")
        shutil.copy(str(video_path), str(output_path))

    return output_path


def _parse_srt(srt_path: Path) -> list[tuple[float, float, str]]:
    """Parse SRT file into (start_seconds, end_seconds, text) tuples."""
    entries = []
    text = srt_path.read_text(encoding="utf-8")
    blocks = text.strip().split("\n\n")
    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 3:
            continue
        # Line 2: "00:00:01,500 --> 00:00:03,000"
        times = lines[1].split(" --> ")
        if len(times) != 2:
            continue
        start = _srt_to_seconds(times[0].strip())
        end = _srt_to_seconds(times[1].strip())
        caption = "\n".join(lines[2:])
        if start is not None and end is not None:
            entries.append((start, end, caption))
    return entries


def _srt_to_seconds(ts: str) -> float | None:
    """Convert SRT timestamp '00:00:01,500' to seconds."""
    try:
        ts = ts.replace(",", ".")
        parts = ts.split(":")
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    except (ValueError, IndexError):
        return None


def _copy_fallback(source: Path, output_path: Path) -> dict:
    shutil.copy(str(source), str(output_path))
    file_size = output_path.stat().st_size / (1024 * 1024)
    logger.info(f"Fallback copy: {source.name} → {output_path}")
    return {"duration": 0.0, "file_size_mb": round(file_size, 1), "output_path": str(output_path)}
