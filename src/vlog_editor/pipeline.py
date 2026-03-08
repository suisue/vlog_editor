"""Core render pipeline: ingest → prepare → compose → mix audio → render."""

import time
from pathlib import Path

from moviepy import (
    AudioFileClip,
    CompositeAudioClip,
    CompositeVideoClip,
    ImageClip,
    TextClip,
    VideoFileClip,
    afx,
    concatenate_audioclips,
    vfx,
)
from rich.console import Console

from .effects import apply_color_grade, apply_transition, fit_to_frame
from .models import (
    ClipInfo,
    Orientation,
    RenderResult,
    Template,
)
from .utils import collect_media_files, format_duration, get_clip_info

console = Console()


# --- Stage 1: Ingest ---


def ingest(input_paths: list[Path], template: Template) -> list[ClipInfo]:
    """Scan input files and return filtered ClipInfo list."""
    files = collect_media_files(input_paths)
    if not files:
        raise FileNotFoundError("No supported media files found in the given paths.")

    clips: list[ClipInfo] = []
    for f in files:
        try:
            info = get_clip_info(f)
        except Exception as e:
            console.print(f"  [yellow]Skipping {f.name}: {e}[/yellow]")
            continue

        # Filter by min duration (videos only)
        if info.is_video and info.duration is not None:
            if info.duration < template.pacing.min_clip_duration:
                console.print(
                    f"  [dim]Skipping {f.name} (too short: {info.duration:.1f}s)[/dim]"
                )
                continue

        clips.append(info)

    if not clips:
        raise ValueError("No usable clips after filtering.")

    # Summary
    videos = [c for c in clips if c.is_video]
    photos = [c for c in clips if not c.is_video]
    total_dur = sum(c.duration for c in videos if c.duration)
    console.print(
        f"  Found [bold]{len(clips)}[/bold] clips "
        f"({len(videos)} video, {len(photos)} photo). "
        f"Total raw duration: {format_duration(total_dur)}"
    )
    return clips


# --- Stage 2: Prepare ---


def prepare_clip(info: ClipInfo, template: Template):
    """Load a single clip and transform it to match the output format."""
    tw = template.output.width
    th = template.output.height

    # Load
    if info.is_video:
        clip = VideoFileClip(str(info.path))
        # Trim to max duration
        if template.pacing.max_clip_duration and clip.duration:
            target = template.pacing.target_clip_duration or template.pacing.max_clip_duration
            if clip.duration > target:
                clip = clip.subclipped(0, target)
    else:
        clip = ImageClip(str(info.path)).with_duration(
            template.input_handling.photo_duration
        )

    # Pick orientation strategy
    if not info.is_video:
        strategy = template.input_handling.photo_strategy
    elif info.orientation == Orientation.LANDSCAPE:
        strategy = template.input_handling.landscape_strategy
    else:
        strategy = template.input_handling.portrait_strategy

    # Fit to output frame
    clip = fit_to_frame(clip, strategy, tw, th, template.input_handling.vertical_anchor)

    # Color grading
    clip = apply_color_grade(clip, template.color)

    return clip


# --- Stage 3: Compose ---


def compose(clips: list, template: Template, title: str | None = None):
    """Assemble clips with transitions and text overlays."""
    tw = template.output.width
    th = template.output.height

    # Apply transitions
    composed = apply_transition(clips, template.transitions)

    # Title card overlay on first few seconds
    if title and template.text.title.enabled:
        t_cfg = template.text.title
        try:
            title_clip = (
                TextClip(
                    text=title,
                    font=t_cfg.font,
                    font_size=t_cfg.font_size,
                    color=t_cfg.color,
                    stroke_color=t_cfg.stroke_color,
                    stroke_width=t_cfg.stroke_width,
                )
                .with_duration(t_cfg.duration)
                .with_position("center")
                .with_effects([
                    vfx.FadeIn(t_cfg.fade_in),
                    vfx.FadeOut(t_cfg.fade_out),
                ])
            )
            composed = CompositeVideoClip(
                [composed, title_clip], size=(tw, th)
            )
        except Exception as e:
            console.print(f"  [yellow]Skipping title overlay: {e}[/yellow]")

    # Outro overlay on last few seconds
    if template.text.outro.enabled and template.text.outro.text:
        o_cfg = template.text.outro
        try:
            outro_clip = (
                TextClip(
                    text=o_cfg.text,
                    font=o_cfg.font,
                    font_size=o_cfg.font_size,
                    color=o_cfg.color,
                )
                .with_duration(o_cfg.duration)
                .with_position("center")
                .with_start(max(0, composed.duration - o_cfg.duration))
                .with_effects([
                    vfx.FadeIn(o_cfg.fade_in),
                    vfx.FadeOut(o_cfg.fade_out),
                ])
            )
            composed = CompositeVideoClip(
                [composed, outro_clip], size=(tw, th)
            )
        except Exception as e:
            console.print(f"  [yellow]Skipping outro overlay: {e}[/yellow]")

    return composed


# --- Stage 4: Mix Audio ---


def mix_audio(video, music_path: Path | None, template: Template):
    """Mix background music with original clip audio."""
    if not music_path or not template.music.enabled:
        return video

    music = AudioFileClip(str(music_path))

    # Loop music if shorter than video
    if music.duration < video.duration:
        loops_needed = int(video.duration / music.duration) + 1
        music = concatenate_audioclips([music] * loops_needed)

    # Trim to video length
    music = music.subclipped(0, video.duration)

    # Apply fades and volume
    music = music.with_effects([
        afx.AudioFadeIn(template.music.fade_in),
        afx.AudioFadeOut(template.music.fade_out),
    ])
    music = music.with_volume_scaled(template.music.volume)

    # Mix with original audio
    if video.audio:
        mixed = CompositeAudioClip([video.audio, music])
    else:
        mixed = music

    return video.with_audio(mixed)


# --- Stage 5: Render ---


def render_vlog(
    input_paths: list[Path],
    template: Template,
    output_path: Path,
    title: str | None = None,
    music_path: Path | None = None,
    preview: bool = False,
) -> RenderResult:
    """Full pipeline: ingest → prepare → compose → mix audio → render."""
    start_time = time.time()

    # Adjust for preview mode
    if preview:
        template = template.model_copy(deep=True)
        template.output.width //= 2
        template.output.height //= 2
        template.output.bitrate = "2M"

    # Stage 1
    console.print("[bold]Stage 1:[/bold] Ingesting clips...")
    clips_info = ingest(input_paths, template)

    # Stage 2
    console.print("[bold]Stage 2:[/bold] Preparing clips...")
    prepared = []
    for i, info in enumerate(clips_info):
        console.print(f"  [{i + 1}/{len(clips_info)}] {info.path.name}")
        prepared.append(prepare_clip(info, template))

    # Stage 3
    console.print("[bold]Stage 3:[/bold] Composing timeline...")
    composed = compose(prepared, template, title=title)

    # Stage 4
    console.print("[bold]Stage 4:[/bold] Mixing audio...")
    final = mix_audio(composed, music_path, template)

    # Stage 5
    console.print(f"[bold]Stage 5:[/bold] Rendering to {output_path}...")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    final.write_videofile(
        str(output_path),
        codec=template.output.codec,
        bitrate=template.output.bitrate,
        fps=template.output.fps,
        audio_codec="aac",
        logger="bar",
    )

    # Cleanup
    final.close()
    for clip in prepared:
        clip.close()

    elapsed = time.time() - start_time
    file_size = output_path.stat().st_size / (1024 * 1024)

    result = RenderResult(
        output_path=output_path,
        duration=composed.duration,
        file_size_mb=round(file_size, 1),
        clip_count=len(clips_info),
        template_name=template.name,
        render_time_seconds=round(elapsed, 1),
    )

    console.print()
    console.print(f"[bold green]Done![/bold green] {output_path}")
    console.print(
        f"  Duration: {format_duration(result.duration)} | "
        f"Size: {result.file_size_mb} MB | "
        f"Clips: {result.clip_count} | "
        f"Render time: {result.render_time_seconds}s"
    )
    return result
