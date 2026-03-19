"""CLI entry point for the online analytics subsystem.

Usage:
    python -m src.online_analytics.cli --transcript ./outputs/transcript.json
    python -m src.online_analytics.cli --transcript ./transcript.json --platform tiktok --seed-words morning,routine
"""

import sys
from pathlib import Path

import typer
from rich.console import Console

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.analytics_contracts import HashtagSuggestions, TitleSuggestions
from shared.utils.io import save_json
from shared.utils.logging import get_logger

from .hashtag_generator import generate_hashtags
from .keyword_extractor import extract_keywords, extract_themes
from .ranker import build_summary, rank_hashtags, rank_titles
from .title_generator import generate_titles
from .transcript_loader import load_transcript

app = typer.Typer(
    name="online-analytics",
    help="Online analytics pipeline — keywords, titles, hashtags from transcript.",
    no_args_is_help=True,
)
console = Console()
logger = get_logger(__name__)

VALID_PLATFORMS = ("youtube_shorts", "tiktok", "instagram_reels", "rednote")


@app.command()
def run(
    transcript: Path = typer.Option(
        ...,
        "--transcript", "-t",
        help="Path to transcript.json (video_editing output) or .txt file",
    ),
    out: Path = typer.Option(
        Path("outputs/analytics"),
        "--out", "-o",
        help="Output directory for analytics JSON artifacts",
    ),
    platform: str = typer.Option(
        "youtube_shorts",
        "--platform", "-p",
        help=f"Target platform: {' | '.join(VALID_PLATFORMS)}",
    ),
    seed_words: str = typer.Option(
        "",
        "--seed-words",
        help="Comma-separated topic seed words to bias title generation",
    ),
    top_titles: int = typer.Option(8, "--top-titles", help="Number of title suggestions to return"),
    top_hashtags: int = typer.Option(25, "--top-hashtags", help="Number of hashtag suggestions to return"),
):
    """Run the online analytics pipeline and save JSON outputs."""
    console.print("[bold blue]═══ Online Analytics Pipeline V1 ═══[/bold blue]")
    console.print(f"  Transcript : {transcript}")
    console.print(f"  Platform   : {platform}")
    console.print(f"  Output     : {out}")

    if platform not in VALID_PLATFORMS:
        console.print(f"[yellow]Warning: unknown platform '{platform}'. Using youtube_shorts.[/yellow]")
        platform = "youtube_shorts"

    seeds = [w.strip() for w in seed_words.split(",") if w.strip()] if seed_words else None

    try:
        # 1. Load transcript
        transcript_data = load_transcript(transcript)

        # 2. Extract keywords + themes
        keywords = extract_keywords(transcript_data)
        themes = extract_themes(keywords)
        console.print(f"  Keywords   : {keywords[:5]}...")
        console.print(f"  Themes     : {themes}")

        # 3. Generate suggestions
        raw_titles = generate_titles(keywords, themes, platform, seeds)
        raw_hashtags = generate_hashtags(keywords, themes, platform)

        # 4. Rank
        ranked_titles = rank_titles(raw_titles, top_n=top_titles)
        ranked_hashtags = rank_hashtags(raw_hashtags, top_n=top_hashtags)

        # 5. Save outputs
        out.mkdir(parents=True, exist_ok=True)

        title_output = TitleSuggestions(platform=platform, titles=ranked_titles)
        hashtag_output = HashtagSuggestions(platform=platform, hashtags=ranked_hashtags)
        summary = build_summary(platform, keywords, themes, ranked_titles, ranked_hashtags)

        save_json(title_output, out / "title_suggestions.json")
        save_json(hashtag_output, out / "hashtag_suggestions.json")
        save_json(summary, out / "analytics_summary.json")

    except Exception as e:
        console.print(f"[red]Analytics failed: {e}[/red]")
        raise typer.Exit(1)

    console.print("\n[bold green]✓ Analytics complete![/bold green]")
    console.print(f"  Titles    ({len(ranked_titles)}): {out / 'title_suggestions.json'}")
    console.print(f"  Hashtags  ({len(ranked_hashtags)}): {out / 'hashtag_suggestions.json'}")
    console.print(f"  Summary              : {out / 'analytics_summary.json'}")
    console.print(f"\n  Top title  : [bold]{ranked_titles[0].text if ranked_titles else 'N/A'}[/bold]")
    console.print(f"  Top tags   : {' '.join(h.tag for h in ranked_hashtags[:5])}")


if __name__ == "__main__":
    app()
