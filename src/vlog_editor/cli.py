"""CLI entry point for vlog-editor."""

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from .pipeline import render_vlog
from .template_engine import TemplateEngine
from .utils import check_ffmpeg, collect_media_files, format_duration, get_clip_info

app = typer.Typer(
    name="vlog-editor",
    help="Template-based vlog editor for vertical video.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def render(
    input_files: list[Path] = typer.Argument(..., help="Video/photo files or directories"),
    template: str = typer.Option("rednote_vlog", "-t", "--template", help="Template name or YAML path"),
    output: Path = typer.Option("./output.mp4", "-o", "--output", help="Output file path"),
    title: Optional[str] = typer.Option(None, help="Title card text"),
    music: Optional[Path] = typer.Option(None, help="Background music file"),
    no_music: bool = typer.Option(False, help="Disable background music"),
    preview: bool = typer.Option(False, help="Low-res preview render for speed"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show plan without rendering"),
):
    """Assemble clips into a vlog using a template."""
    if not check_ffmpeg():
        console.print("[red]Error: ffmpeg not found. Install it with: brew install ffmpeg[/red]")
        raise typer.Exit(1)

    engine = TemplateEngine()
    try:
        tmpl = engine.load(template)
    except FileNotFoundError as e:
        console.print(f"[red]Error: {e}[/red]")
        raise typer.Exit(1)

    if no_music:
        tmpl.music.enabled = False

    console.print(f"[bold]Template:[/bold] {tmpl.name}")
    console.print(f"[bold]Output:[/bold] {tmpl.output.width}x{tmpl.output.height} @ {tmpl.output.fps}fps")

    if dry_run:
        _dry_run(input_files, tmpl)
        return

    music_path = music if music else (tmpl.music.track if tmpl.music.enabled else None)

    render_vlog(
        input_paths=input_files,
        template=tmpl,
        output_path=output,
        title=title,
        music_path=music_path,
        preview=preview,
    )


@app.command()
def templates(
    detail: bool = typer.Option(False, help="Show full template configuration"),
):
    """List available templates."""
    engine = TemplateEngine()
    tmpls = engine.list_templates()

    if not tmpls:
        console.print("[yellow]No templates found.[/yellow]")
        return

    if detail:
        for t in tmpls:
            console.print(f"\n[bold]{t.name}[/bold] — {t.description}")
            console.print(f"  Output: {t.output.width}x{t.output.height} @ {t.output.fps}fps")
            console.print(f"  Transitions: {t.transitions.type.value} ({t.transitions.duration}s)")
            console.print(f"  Pacing: max {t.pacing.max_clip_duration}s per clip")
            console.print(f"  Landscape: {t.input_handling.landscape_strategy.value}")
            console.print(f"  Color: brightness={t.color.brightness} contrast={t.color.contrast} saturation={t.color.saturation}")
    else:
        table = Table(show_header=True)
        table.add_column("Name", style="bold")
        table.add_column("Description")
        table.add_column("Resolution")
        for t in tmpls:
            table.add_row(t.name, t.description, f"{t.output.width}x{t.output.height}")
        console.print(table)


@app.command()
def inspect(
    input_files: list[Path] = typer.Argument(..., help="Files or directories to analyze"),
):
    """Analyze input files and show their properties."""
    if not check_ffmpeg():
        console.print("[red]Error: ffmpeg not found. Install it with: brew install ffmpeg[/red]")
        raise typer.Exit(1)

    files = collect_media_files(input_files)
    if not files:
        console.print("[yellow]No supported media files found.[/yellow]")
        return

    table = Table(show_header=True)
    table.add_column("File")
    table.add_column("Resolution")
    table.add_column("Orientation")
    table.add_column("Duration")
    table.add_column("Audio")

    total_duration = 0.0
    video_count = 0
    photo_count = 0

    for f in files:
        try:
            info = get_clip_info(f)
        except Exception as e:
            table.add_row(f.name, f"[red]Error: {e}[/red]", "", "", "")
            continue

        if info.is_video:
            video_count += 1
            dur_str = format_duration(info.duration) if info.duration else "--"
            if info.duration:
                total_duration += info.duration
        else:
            photo_count += 1
            dur_str = "--"

        table.add_row(
            f.name,
            f"{info.width}x{info.height}",
            info.orientation.value,
            dur_str,
            "yes" if info.has_audio else "no",
        )

    console.print(table)
    console.print(
        f"\nSummary: {video_count} video, {photo_count} photo | "
        f"Total duration: {format_duration(total_duration)}"
    )


def _dry_run(input_paths: list[Path], template):
    """Show what would happen without actually rendering."""
    files = collect_media_files(input_paths)
    if not files:
        console.print("[yellow]No supported media files found.[/yellow]")
        return

    console.print(f"\n[bold]Dry run — {len(files)} files would be processed:[/bold]")
    total_output_dur = 0.0
    for f in files:
        try:
            info = get_clip_info(f)
        except Exception:
            console.print(f"  [yellow]{f.name} — could not read[/yellow]")
            continue

        if info.is_video and info.duration:
            max_dur = template.pacing.max_clip_duration or info.duration
            used_dur = min(info.duration, max_dur)
            total_output_dur += used_dur
            console.print(
                f"  {info.path.name}  {info.width}x{info.height} "
                f"{info.orientation.value}  {format_duration(info.duration)} "
                f"→ use {format_duration(used_dur)}"
            )
        else:
            total_output_dur += template.input_handling.photo_duration
            console.print(
                f"  {info.path.name}  {info.width}x{info.height} "
                f"{info.orientation.value}  photo → {template.input_handling.photo_duration}s"
            )

    # Account for transitions
    n_transitions = max(0, len(files) - 1)
    transition_time = n_transitions * template.transitions.duration
    est_duration = total_output_dur - transition_time

    console.print(f"\n  Estimated output duration: ~{format_duration(est_duration)}")
    console.print(f"  Transitions: {n_transitions} x {template.transitions.type.value} ({template.transitions.duration}s)")
