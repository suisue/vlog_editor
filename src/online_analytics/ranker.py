"""Stage 5: Rank and finalize title and hashtag suggestions.

Ranking heuristics:
- Titles: sort by score desc, deduplicate by template
- Hashtags: interleave buckets for diversity, then trim to top_n
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.analytics_contracts import (
    AnalyticsSummary,
    HashtagSuggestion,
    TitleSuggestion,
)
from shared.utils.logging import get_logger

logger = get_logger(__name__)

_BUCKET_ORDER = {"broad": 0, "niche": 1, "intent": 2, "audience": 3}


def rank_titles(suggestions: list[TitleSuggestion], top_n: int = 8) -> list[TitleSuggestion]:
    """Return top_n titles sorted by score descending."""
    ranked = sorted(suggestions, key=lambda x: x.score, reverse=True)
    return ranked[:top_n]


def rank_hashtags(
    suggestions: list[HashtagSuggestion],
    top_n: int = 25,
) -> list[HashtagSuggestion]:
    """Return top_n hashtags with bucket diversity via round-robin interleaving."""
    buckets: dict[str, list[HashtagSuggestion]] = {}
    for tag in suggestions:
        buckets.setdefault(tag.bucket, []).append(tag)

    result: list[HashtagSuggestion] = []
    while len(result) < top_n:
        added_any = False
        for bucket in ("broad", "niche", "intent", "audience"):
            if bucket in buckets and buckets[bucket]:
                result.append(buckets[bucket].pop(0))
                added_any = True
                if len(result) >= top_n:
                    break
        if not added_any:
            break

    return result[:top_n]


def build_summary(
    platform: str,
    keywords: list[str],
    themes: list[str],
    titles: list[TitleSuggestion],
    hashtags: list[HashtagSuggestion],
) -> AnalyticsSummary:
    """Produce a concise analytics summary artifact."""
    return AnalyticsSummary(
        platform=platform,
        keywords=keywords[:10],
        themes=themes,
        top_title=titles[0].text if titles else "",
        top_hashtags=[h.tag for h in hashtags[:5]],
        title_count=len(titles),
        hashtag_count=len(hashtags),
    )
