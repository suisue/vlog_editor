"""Skill: Ranking & Final Assembly

Score and rank title + hashtag suggestions, ensuring diversity.
Produces the final output artifacts.

Improvements over old ranker:
- Title dedup by similarity (prevents near-identical titles)
- Hashtag bucket diversity with configurable ratios
- Trend-aligned items get a boost
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from shared.schemas.analytics_contracts import (
    AnalyticsSummary,
    HashtagSuggestion,
    TitleSuggestion,
)
from shared.utils.logging import get_logger
from .content_analyze import ContentAnalysis

logger = get_logger(__name__)

# Target bucket distribution for hashtag selection
_BUCKET_TARGETS = {"broad": 5, "niche": 10, "trending": 5, "audience": 3}


def rank_titles(
    suggestions: list[TitleSuggestion],
    top_n: int = 8,
) -> list[TitleSuggestion]:
    """Rank titles by score, removing near-duplicates."""
    if not suggestions:
        return []

    # Sort by score
    ranked = sorted(suggestions, key=lambda x: x.score, reverse=True)

    # Deduplicate: skip titles that are >60% similar to an already-selected one
    selected: list[TitleSuggestion] = []
    for title in ranked:
        if len(selected) >= top_n:
            break
        if not _is_too_similar(title.text, [s.text for s in selected]):
            selected.append(title)

    logger.info(f"Ranked {len(selected)} titles (from {len(suggestions)} candidates)")
    return selected


def rank_hashtags(
    suggestions: list[HashtagSuggestion],
    top_n: int = 25,
) -> list[HashtagSuggestion]:
    """Rank hashtags with bucket diversity."""
    if not suggestions:
        return []

    # Group by bucket
    buckets: dict[str, list[HashtagSuggestion]] = {}
    for tag in suggestions:
        buckets.setdefault(tag.bucket, []).append(tag)

    # Sort within each bucket by score
    for bucket_list in buckets.values():
        bucket_list.sort(key=lambda x: x.score, reverse=True)

    # Fill according to target distribution
    result: list[HashtagSuggestion] = []
    seen: set[str] = set()

    for bucket_name, target_count in _BUCKET_TARGETS.items():
        bucket_list = buckets.get(bucket_name, [])
        added = 0
        for tag in bucket_list:
            if added >= target_count or len(result) >= top_n:
                break
            if tag.tag not in seen:
                seen.add(tag.tag)
                result.append(tag)
                added += 1

    # Fill remaining slots with highest-scored unused tags
    remaining = top_n - len(result)
    if remaining > 0:
        all_unused = [
            t for bucket_list in buckets.values()
            for t in bucket_list
            if t.tag not in seen
        ]
        all_unused.sort(key=lambda x: x.score, reverse=True)
        for tag in all_unused[:remaining]:
            seen.add(tag.tag)
            result.append(tag)

    logger.info(f"Ranked {len(result)} hashtags (from {len(suggestions)} candidates)")
    return result


def build_summary(
    platform: str,
    content: ContentAnalysis,
    titles: list[TitleSuggestion],
    hashtags: list[HashtagSuggestion],
) -> AnalyticsSummary:
    """Build final analytics summary."""
    return AnalyticsSummary(
        platform=platform,
        keywords=content.topics[:10],
        themes=content.themes,
        top_title=titles[0].text if titles else "",
        top_hashtags=[h.tag for h in hashtags[:5]],
        title_count=len(titles),
        hashtag_count=len(hashtags),
    )


def _is_too_similar(text: str, existing: list[str], threshold: float = 0.6) -> bool:
    """Check if text is too similar to any existing text (simple word overlap)."""
    words = set(text.lower().split())
    for ex in existing:
        ex_words = set(ex.lower().split())
        if not words or not ex_words:
            continue
        overlap = len(words & ex_words)
        similarity = overlap / max(len(words), len(ex_words))
        if similarity > threshold:
            return True
    return False
