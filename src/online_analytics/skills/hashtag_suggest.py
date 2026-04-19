"""Skill: LLM-Powered Hashtag Suggestion with Trend Matching

Generate hashtag suggestions using Claude, informed by:
- Video content analysis
- Current platform trends
- Platform-specific hashtag strategy

Replaces the old static hashtag generator.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import anthropic

from shared.llm_config import ANALYTICS_MODEL
from shared.schemas.analytics_contracts import HashtagSuggestion
from shared.utils.logging import get_logger
from .content_analyze import ContentAnalysis
from .trend_fetch import TrendSnapshot

logger = get_logger(__name__)


def suggest_hashtags(
    content: ContentAnalysis,
    trends: TrendSnapshot,
    platform: str = "youtube_shorts",
    count: int = 25,
    stub: bool = False,
) -> list[HashtagSuggestion]:
    """Generate hashtag suggestions using Claude with content + trend context."""
    if stub:
        return _stub_hashtags(content, platform)

    return _generate_via_llm(content, trends, platform, count)


def _generate_via_llm(
    content: ContentAnalysis,
    trends: TrendSnapshot,
    platform: str,
    count: int,
) -> list[HashtagSuggestion]:
    logger.info(f"Generating {count} hashtag suggestions with {ANALYTICS_MODEL}...")

    prompt = f"""\
You are a social media strategist specializing in hashtag optimization.
Generate {count} hashtags for a short-form video.

== VIDEO CONTENT ==
{content.context_for_llm()}

== CURRENT TRENDS ==
{trends.trend_summary()}

== PLATFORM ==
{platform}

== HASHTAG STRATEGY ==
Generate hashtags across these buckets for maximum reach:

1. "broad" (5-7 tags): High-volume platform hashtags and category tags that maximize discovery.
   Include platform-specific tags (e.g. #shorts, #fyp, #reels).
2. "niche" (8-12 tags): Specific to the video's content and topics.
   These attract the right audience who will actually engage.
3. "trending" (3-5 tags): Currently trending hashtags that naturally relate to this content.
   Only include if genuinely relevant — forced trending tags hurt performance.
4. "audience" (2-3 tags): Tags that the target audience follows.

For each hashtag:
- "tag": the hashtag (must start with #)
- "score": 0.0-1.0 relevance score
- "bucket": one of "broad", "niche", "trending", "audience"

Return a JSON array sorted by score descending. Return ONLY the JSON array."""

    client = anthropic.Anthropic()

    try:
        response = client.messages.create(
            model=ANALYTICS_MODEL,
            max_tokens=2048,
            messages=[{"role": "user", "content": prompt}],
        )

        raw_text = next((b.text for b in response.content if b.type == "text"), "[]")
        return _parse_hashtags(raw_text)

    except Exception as e:
        logger.warning(f"Hashtag generation failed ({e}), using stub")
        return _stub_hashtags(content, platform)


def _parse_hashtags(text: str) -> list[HashtagSuggestion]:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[1:end]).strip()

    try:
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError("Expected JSON array")

        hashtags = []
        seen: set[str] = set()
        for item in data:
            tag = str(item.get("tag", "")).strip().lower()
            if not tag.startswith("#"):
                tag = "#" + tag
            if tag in seen or len(tag) < 2:
                continue
            seen.add(tag)
            hashtags.append(HashtagSuggestion(
                tag=tag,
                score=min(1.0, max(0.0, float(item.get("score", 0.5)))),
                bucket=str(item.get("bucket", "niche")),
            ))

        hashtags.sort(key=lambda h: h.score, reverse=True)
        logger.info(f"Generated {len(hashtags)} hashtag suggestions")
        return hashtags

    except (json.JSONDecodeError, ValueError) as e:
        logger.warning(f"Could not parse hashtag suggestions ({e})")
        return []


def _stub_hashtags(content: ContentAnalysis, platform: str) -> list[HashtagSuggestion]:
    logger.info("Using stub hashtag suggestions")

    platform_tags = {
        "youtube_shorts": ["#shorts", "#youtubeshorts"],
        "tiktok": ["#fyp", "#tiktok"],
        "instagram_reels": ["#reels", "#instareels"],
        "rednote": ["#小红书", "#日常"],
    }

    tags: list[HashtagSuggestion] = []

    # Broad
    for tag in platform_tags.get(platform, ["#shorts"]):
        tags.append(HashtagSuggestion(tag=tag, score=0.92, bucket="broad"))
    tags.append(HashtagSuggestion(tag="#viral", score=0.88, bucket="broad"))
    tags.append(HashtagSuggestion(tag="#vlog", score=0.85, bucket="broad"))

    # Niche from content topics
    for i, topic in enumerate(content.topics[:6]):
        tag = "#" + topic.replace(" ", "").lower()
        tags.append(HashtagSuggestion(tag=tag, score=round(0.80 - i * 0.03, 2), bucket="niche"))

    # Trending
    tags.append(HashtagSuggestion(tag="#dayinmylife", score=0.82, bucket="trending"))
    tags.append(HashtagSuggestion(tag="#aesthetic", score=0.78, bucket="trending"))

    # Audience
    tags.append(HashtagSuggestion(tag="#contentcreator", score=0.65, bucket="audience"))
    tags.append(HashtagSuggestion(tag="#vlogger", score=0.60, bucket="audience"))

    return tags
