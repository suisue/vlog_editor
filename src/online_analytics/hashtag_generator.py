"""Stage 4: Generate hashtag suggestions organized by bucket.

Buckets:
- broad    — platform tags + wide-audience category tags
- niche    — keyword-derived specific tags
- intent   — action/purpose tags (#howto, #tutorial, ...)
- audience — creator community tags (#vlogger, ...)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.analytics_contracts import HashtagSuggestion
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Tag libraries
# ---------------------------------------------------------------------------

PLATFORM_TAGS: dict[str, list[str]] = {
    "youtube_shorts": ["#shorts", "#youtubeshorts", "#viral", "#trending"],
    "tiktok":         ["#tiktok", "#fyp", "#foryoupage", "#viral", "#trending"],
    "instagram_reels":["#reels", "#instareels", "#instagram", "#explore", "#viral"],
    "rednote":        ["#小红书", "#分享", "#生活", "#日常", "#好物推荐"],
}

BROAD_TAGS: dict[str, list[str]] = {
    "lifestyle":    ["#lifestyle", "#vlog", "#dailyvlog", "#lifestyleblogger", "#livingmybestlife"],
    "food":         ["#food", "#foodie", "#cooking", "#foodblogger", "#homecooking"],
    "travel":       ["#travel", "#travelvlog", "#wanderlust", "#travelblogger", "#explore"],
    "fitness":      ["#fitness", "#workout", "#gym", "#healthylifestyle", "#fitnessmotivation"],
    "beauty":       ["#beauty", "#skincare", "#makeup", "#beautytips", "#selfcare"],
    "tech":         ["#tech", "#technology", "#gadgets", "#techreview", "#digitallife"],
    "productivity": ["#productivity", "#tips", "#lifehacks", "#motivation", "#selfimprovement"],
    "vlog":         ["#vlog", "#dailyvlog", "#vlogger", "#dayinmylife", "#contentcreator"],
}

INTENT_TAGS = [
    "#howto", "#tutorial", "#guide", "#tips", "#diy",
    "#review", "#honest", "#real", "#challenge",
]

AUDIENCE_TAGS = [
    "#creator", "#contentcreator", "#vlogger", "#blogger",
    "#community", "#subscribe",
]


def generate_hashtags(
    keywords: list[str],
    themes: list[str],
    platform: str = "youtube_shorts",
) -> list[HashtagSuggestion]:
    """Generate and score hashtag suggestions across all buckets."""
    suggestions: list[HashtagSuggestion] = []
    seen: set[str] = set()

    def add(tag: str, bucket: str, score: float) -> None:
        normalized = tag.lower().strip()
        if not normalized.startswith("#"):
            normalized = "#" + normalized
        if normalized not in seen:
            seen.add(normalized)
            suggestions.append(
                HashtagSuggestion(tag=normalized, score=round(score, 2), bucket=bucket)
            )

    # 1. Platform tags — highest relevance
    for tag in PLATFORM_TAGS.get(platform, PLATFORM_TAGS["youtube_shorts"]):
        add(tag, "broad", 0.92)

    # 2. Broad category tags from top 2 detected themes
    for theme in themes[:2]:
        for tag in BROAD_TAGS.get(theme, []):
            add(tag, "broad", 0.82)

    # 3. Niche tags from keywords (score decays with rank)
    for rank, kw in enumerate(keywords[:15]):
        if len(kw) > 3:
            add(f"#{kw}", "niche", max(0.40, 0.70 - rank * 0.02))

    # 4. Intent tags
    for tag in INTENT_TAGS:
        add(tag, "intent", 0.60)

    # 5. Audience tags
    for tag in AUDIENCE_TAGS:
        add(tag, "audience", 0.50)

    logger.info(f"Generated {len(suggestions)} hashtag suggestions")
    return suggestions
