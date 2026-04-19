"""Skill: LLM-Powered Title Suggestion

Generate creative, platform-optimized title suggestions using Claude.
Replaces the old template-based title generator.

Input: ContentAnalysis + TrendSnapshot + platform
Output: list[TitleSuggestion] ranked by relevance and trend alignment
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import anthropic

from shared.llm_config import ANALYTICS_MODEL
from shared.schemas.analytics_contracts import TitleSuggestion
from shared.utils.logging import get_logger
from .content_analyze import ContentAnalysis
from .trend_fetch import TrendSnapshot

logger = get_logger(__name__)


def suggest_titles(
    content: ContentAnalysis,
    trends: TrendSnapshot,
    platform: str = "youtube_shorts",
    count: int = 10,
    stub: bool = False,
) -> list[TitleSuggestion]:
    """Generate title suggestions using Claude with content + trend context."""
    if stub:
        return _stub_titles(content, platform)

    return _generate_via_llm(content, trends, platform, count)


def _generate_via_llm(
    content: ContentAnalysis,
    trends: TrendSnapshot,
    platform: str,
    count: int,
) -> list[TitleSuggestion]:
    logger.info(f"Generating {count} title suggestions with {ANALYTICS_MODEL}...")

    platform_guidance = {
        "youtube_shorts": "YouTube Shorts titles should be curiosity-driven, 5-10 words, use hooks like 'POV:', 'How I...', or surprising statements.",
        "tiktok": "TikTok titles should be ultra-short (3-7 words), casual tone, use trending formats like 'POV:', 'wait for it', or relatable statements.",
        "instagram_reels": "Instagram Reels titles should be aesthetic and aspirational, 4-8 words, use clean formatting.",
        "rednote": "Xiaohongshu titles should be in a mix of Chinese and English if relevant, use emoji sparingly, 5-15 characters, focus on practical value or aesthetic appeal.",
    }

    prompt = f"""\
You are a social media strategist. Generate {count} title suggestions for a short-form video.

== VIDEO CONTENT ==
{content.context_for_llm()}

== CURRENT TRENDS ==
{trends.trend_summary()}

== PLATFORM ==
{platform}
{platform_guidance.get(platform, '')}

== TASK ==
Generate {count} title options that:
1. Accurately describe the video content
2. Are optimized for {platform} discovery and engagement
3. Leverage current trending topics where naturally relevant (don't force it)
4. Range from safe/proven formats to creative/unique angles

For each title, include:
- "text": the title text
- "score": 0.0-1.0 confidence score (how likely to perform well)
- "reason": why this title works (mention trend alignment if applicable)
- "template": the format used (e.g. "curiosity_hook", "pov", "relatable", "aesthetic", "question", "statement", "listicle", "trend_aligned")

Return a JSON array sorted by score descending. Return ONLY the JSON array."""

    client = anthropic.Anthropic()

    try:
        response = client.messages.create(
            model=ANALYTICS_MODEL,
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}],
        )

        raw_text = next((b.text for b in response.content if b.type == "text"), "[]")
        return _parse_titles(raw_text)

    except Exception as e:
        logger.warning(f"Title generation failed ({e}), using stub")
        return _stub_titles(content, platform)


def _parse_titles(text: str) -> list[TitleSuggestion]:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[1:end]).strip()

    try:
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError("Expected JSON array")

        titles = []
        for item in data:
            titles.append(TitleSuggestion(
                text=str(item.get("text", "")),
                score=min(1.0, max(0.0, float(item.get("score", 0.5)))),
                reason=str(item.get("reason", "")),
                template=str(item.get("template", "llm_generated")),
            ))

        titles.sort(key=lambda t: t.score, reverse=True)
        logger.info(f"Generated {len(titles)} title suggestions")
        return titles

    except (json.JSONDecodeError, ValueError) as e:
        logger.warning(f"Could not parse title suggestions ({e})")
        return []


def _stub_titles(content: ContentAnalysis, platform: str) -> list[TitleSuggestion]:
    logger.info("Using stub title suggestions")
    topic = content.topics[0] if content.topics else "my day"
    return [
        TitleSuggestion(text=f"a calm day of {topic}", score=0.85, reason="aesthetic + relatable", template="aesthetic"),
        TitleSuggestion(text=f"POV: your {topic} looks like this", score=0.82, reason="POV format trending", template="pov"),
        TitleSuggestion(text=f"how I actually spend my day | {topic}", score=0.80, reason="honest/authentic angle", template="relatable"),
        TitleSuggestion(text=f"{topic} that just hits different", score=0.78, reason="casual viral format", template="statement"),
        TitleSuggestion(text=f"why I changed my {topic}", score=0.75, reason="curiosity hook", template="curiosity_hook"),
    ]
