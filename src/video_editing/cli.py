"""CLI entry point for the video editing subsystem.

Usage:
    # LLM pipeline (default when ANTHROPIC_API_KEY is set)
    python -m src.video_editing.cli --raw ./inputs/raw_footage

    # LLM pipeline with stub responses (no API key needed, for testing)
    python -m src.video_editing.cli --raw ./inputs/raw_footage --stub-llm

    # Heuristic pipeline (speech-based, no LLM)
    python -m src.video_editing.cli --raw ./inputs/raw_footage --no-llm --stub-transcribe

    # Use a specific style subfolder
    python -m src.video_editing.cli --raw ./inputs/raw_footage --examples ~/test_clips --style office
"""

import os
import sys
from pathlib import Path

import typer
from rich.console import Console

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from .editor import run_pipeline

app = typer.Typer(
    name="video-editing",
    help="Video editing pipeline — ingest, style, plan, subtitle, render.",
    no_args_is_help=True,
)
console = Console()


@app.command()
def run(
    raw: Path = typer.Option(
        Path("inputs/raw_footage"),
        "--raw", "-r",
        help="Directory containing raw footage files",
    ),
    examples: Path = typer.Option(
        Path("inputs/examples"),
        "--examples", "-e",
        help="Directory containing example style videos (optional)",
    ),
    out: Path = typer.Option(
        Path("outputs"),
        "--out", "-o",
        help="Output directory for all artifacts",
    ),
    duration: float = typer.Option(
        60.0, "--duration", "-d",
        help="Target output video duration in seconds",
    ),
    # LLM options
    no_llm: bool = typer.Option(
        False, "--no-llm",
        help="Use heuristic pipeline instead of LLM (requires audio in footage)",
    ),
    stub_llm: bool = typer.Option(
        False, "--stub-llm",
        help="LLM pipeline with fake responses — for testing without an API key",
    ),
    # Style selection
    style: str = typer.Option(
        None, "--style", "-s",
        help="Style subfolder name under examples dir (e.g. 'office', 'wfh'). If omitted, uses all examples.",
    ),
    # Heuristic-mode option
    stub_transcribe: bool = typer.Option(
        False, "--stub-transcribe",
        help="Heuristic mode: use stub transcription (no Whisper model needed)",
    ),
):
    """Run the complete video editing pipeline."""
    # Resolve effective examples directory based on --style flag
    effective_examples = examples
    if style:
        effective_examples = examples / style
        if not effective_examples.exists():
            console.print(f"[red]Error: style folder not found: {effective_examples}[/red]")
            raise typer.Exit(1)

    console.print("[bold blue]═══ Video Editing Pipeline V1 ═══[/bold blue]")
    console.print(f"  Raw footage : {raw}")
    console.print(f"  Examples    : {effective_examples}")
    if style:
        console.print(f"  Style       : {style}")
    console.print(f"  Output dir  : {out}")
    console.print(f"  Target dur  : {duration}s")

    # Determine mode for display
    use_llm = not no_llm
    if stub_llm:
        console.print("  Mode        : [yellow]LLM (stub responses)[/yellow]")
    elif use_llm:
        has_key = bool(os.environ.get("ANTHROPIC_API_KEY"))
        if not has_key:
            console.print(
                "  [yellow]Warning: ANTHROPIC_API_KEY not set. "
                "Use --stub-llm for testing or --no-llm for heuristic mode.[/yellow]"
            )
        console.print(f"  Mode        : LLM ({_model_summary()})")
    else:
        console.print("  Mode        : heuristic (no LLM)")

    if not raw.exists():
        console.print(f"[red]Error: raw footage directory not found: {raw}[/red]")
        raise typer.Exit(1)

    try:
        metadata = run_pipeline(
            examples_dir=effective_examples,
            raw_dir=raw,
            output_dir=out,
            target_duration=duration,
            use_llm=use_llm if not stub_llm else True,
            stub_llm=stub_llm,
            stub_transcribe=stub_transcribe,
        )
    except Exception as e:
        console.print(f"[red]Pipeline failed: {e}[/red]")
        raise typer.Exit(1)

    console.print("\n[bold green]✓ Pipeline complete![/bold green]")
    console.print(f"  Video      : {metadata.output_path}")
    console.print(f"  Transcript : {metadata.transcript_path}")
    console.print(f"  Captions   : {metadata.captions_path}")
    console.print(f"  Duration   : {metadata.render_duration:.1f}s")
    console.print(f"  Render time: {metadata.render_time_seconds}s")


def _model_summary() -> str:
    try:
        from shared.llm_config import VISION_MODEL, SCANNER_MODEL, PLANNER_MODEL
        if VISION_MODEL == SCANNER_MODEL == PLANNER_MODEL:
            return VISION_MODEL
        return f"vision={VISION_MODEL}, scanner={SCANNER_MODEL}, planner={PLANNER_MODEL}"
    except ImportError:
        return "unknown"


if __name__ == "__main__":
    app()
