"""CLI entry point for the online analytics subsystem.

Usage:
    # LLM-powered analytics with trend awareness (default)
    python -m src.online_analytics.cli --transcript ./outputs/transcript.json

    # With specific platform and edit plan for richer context
    python -m src.online_analytics.cli -t ./transcript.json -p tiktok --edit-plan ./edit_plan.json

    # Stub mode (no API key needed, for testing)
    python -m src.online_analytics.cli -t ./transcript.json --stub

    # Legacy heuristic mode (no LLM)
    python -m src.online_analytics.cli -t ./transcript.json --no-llm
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

from shared.schemas.analytics_contracts import HashtagSuggestions, TitleSuggestions
from shared.utils.io import load_json, save_json
from shared.utils.logging import get_logger

app = typer.Typer(
    name="online-analytics",
    help="Online analytics pipeline — trend-aware titles and hashtags.",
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
    edit_plan_path: Path = typer.Option(
        None,
        "--edit-plan",
        help="Path to edit_plan.json for richer content analysis (optional)",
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
    top_titles: int = typer.Option(8, "--top-titles", help="Number of title suggestions"),
    top_hashtags: int = typer.Option(25, "--top-hashtags", help="Number of hashtag suggestions"),
    # Mode flags
    no_llm: bool = typer.Option(
        False, "--no-llm",
        help="Use heuristic pipeline (no LLM, no trends)",
    ),
    stub: bool = typer.Option(
        False, "--stub",
        help="Use stub responses for testing without API key",
    ),
):
    """Run the online analytics pipeline and save JSON outputs."""
    console.print("[bold blue]═══ Online Analytics Pipeline ═══[/bold blue]")
    console.print(f"  Transcript : {transcript}")
    console.print(f"  Platform   : {platform}")
    console.print(f"  Output     : {out}")

    if platform not in VALID_PLATFORMS:
        console.print(f"[yellow]Warning: unknown platform '{platform}'. Using youtube_shorts.[/yellow]")
        platform = "youtube_shorts"

    use_llm = not no_llm
    if use_llm and not stub and not os.environ.get("ANTHROPIC_API_KEY"):
        console.print("[yellow]Warning: ANTHROPIC_API_KEY not set. Use --stub or --no-llm.[/yellow]")
        use_llm = False

    mode = "stub" if stub else ("LLM" if use_llm else "heuristic")
    console.print(f"  Mode       : {mode}")

    try:
        if use_llm or stub:
            _run_llm_pipeline(
                transcript, edit_plan_path, out, platform,
                top_titles, top_hashtags, stub,
            )
        else:
            _run_heuristic_pipeline(
                transcript, out, platform, top_titles, top_hashtags,
            )
    except Exception as e:
        console.print(f"[red]Analytics failed: {e}[/red]")
        raise typer.Exit(1)


def _run_llm_pipeline(
    transcript_path, edit_plan_path, out, platform,
    top_titles, top_hashtags, stub,
):
    """LLM-powered analytics with trend awareness."""
    from shared.schemas.video_contracts import EditPlan
    from .transcript_loader import load_transcript
    from .skills.trend_fetch import fetch_trends
    from .skills.content_analyze import analyze_content
    from .skills.title_suggest import suggest_titles
    from .skills.hashtag_suggest import suggest_hashtags
    from .skills.rank import rank_titles, rank_hashtags, build_summary

    # 1. Load inputs
    transcript_data = load_transcript(transcript_path)
    edit_plan = None
    if edit_plan_path and edit_plan_path.exists():
        try:
            edit_plan = EditPlan(**load_json(edit_plan_path))
            console.print(f"  Edit plan  : {edit_plan_path} ({len(edit_plan.intervals)} clips)")
        except Exception as e:
            logger.warning(f"Could not load edit plan ({e}), proceeding without it")

    # 2. Fetch platform trends
    console.print(f"\n  [dim]Fetching {platform} trends...[/dim]")
    trends = fetch_trends(platform, stub=stub)
    console.print(f"  Trends     : {len(trends.trends)} items")

    # 3. Analyze content
    console.print(f"  [dim]Analyzing content...[/dim]")
    content = analyze_content(
        edit_plan=edit_plan,
        transcript=transcript_data,
        stub=stub,
    )
    console.print(f"  Topics     : {content.topics[:5]}")
    console.print(f"  Themes     : {content.themes}")
    console.print(f"  Mood       : {content.mood}")

    # 4. Generate suggestions
    console.print(f"  [dim]Generating titles...[/dim]")
    raw_titles = suggest_titles(content, trends, platform, count=top_titles + 5, stub=stub)
    console.print(f"  [dim]Generating hashtags...[/dim]")
    raw_hashtags = suggest_hashtags(content, trends, platform, count=top_hashtags + 10, stub=stub)

    # 5. Rank
    ranked_titles = rank_titles(raw_titles, top_n=top_titles)
    ranked_hashtags = rank_hashtags(raw_hashtags, top_n=top_hashtags)

    # 6. Save outputs
    out.mkdir(parents=True, exist_ok=True)

    title_output = TitleSuggestions(platform=platform, titles=ranked_titles)
    hashtag_output = HashtagSuggestions(platform=platform, hashtags=ranked_hashtags)
    summary = build_summary(platform, content, ranked_titles, ranked_hashtags)

    save_json(title_output, out / "title_suggestions.json")
    save_json(hashtag_output, out / "hashtag_suggestions.json")
    save_json(summary, out / "analytics_summary.json")

    console.print("\n[bold green]✓ Analytics complete![/bold green]")
    console.print(f"  Titles    ({len(ranked_titles)}): {out / 'title_suggestions.json'}")
    console.print(f"  Hashtags  ({len(ranked_hashtags)}): {out / 'hashtag_suggestions.json'}")
    console.print(f"  Summary              : {out / 'analytics_summary.json'}")
    if ranked_titles:
        console.print(f"\n  Top title  : [bold]{ranked_titles[0].text}[/bold]")
    console.print(f"  Top tags   : {' '.join(h.tag for h in ranked_hashtags[:5])}")


def _run_heuristic_pipeline(transcript_path, out, platform, top_titles, top_hashtags):
    """Legacy heuristic pipeline (no LLM, no trends)."""
    from .transcript_loader import load_transcript
    from .keyword_extractor import extract_keywords, extract_themes
    from .title_generator import generate_titles
    from .hashtag_generator import generate_hashtags
    from .ranker import build_summary, rank_hashtags, rank_titles

    transcript_data = load_transcript(transcript_path)
    keywords = extract_keywords(transcript_data)
    themes = extract_themes(keywords)

    console.print(f"  Keywords   : {keywords[:5]}...")
    console.print(f"  Themes     : {themes}")

    raw_titles = generate_titles(keywords, themes, platform)
    raw_hashtags = generate_hashtags(keywords, themes, platform)

    ranked_titles = rank_titles(raw_titles, top_n=top_titles)
    ranked_hashtags = rank_hashtags(raw_hashtags, top_n=top_hashtags)

    out.mkdir(parents=True, exist_ok=True)

    title_output = TitleSuggestions(platform=platform, titles=ranked_titles)
    hashtag_output = HashtagSuggestions(platform=platform, hashtags=ranked_hashtags)
    summary = build_summary(platform, keywords, themes, ranked_titles, ranked_hashtags)

    save_json(title_output, out / "title_suggestions.json")
    save_json(hashtag_output, out / "hashtag_suggestions.json")
    save_json(summary, out / "analytics_summary.json")

    console.print("\n[bold green]✓ Analytics complete![/bold green]")
    console.print(f"  Titles    ({len(ranked_titles)}): {out / 'title_suggestions.json'}")
    console.print(f"  Hashtags  ({len(ranked_hashtags)}): {out / 'hashtag_suggestions.json'}")
    if ranked_titles:
        console.print(f"\n  Top title  : [bold]{ranked_titles[0].text}[/bold]")
    console.print(f"  Top tags   : {' '.join(h.tag for h in ranked_hashtags[:5])}")


if __name__ == "__main__":
    app()
