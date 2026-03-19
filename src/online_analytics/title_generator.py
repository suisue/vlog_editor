"""Stage 3: Generate title suggestions using template patterns.

V1 uses 8 template styles covering the major short-form video title hooks.
Future: replace or augment with an LLM call for more creative variation.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.analytics_contracts import TitleSuggestion
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Title templates — each produces one suggestion
# ---------------------------------------------------------------------------
TEMPLATES = [
    {
        "template": "curiosity_hook",
        "pattern": "I tried {topic} for 30 days and this happened",
        "reason": "curiosity hook with time pressure",
    },
    {
        "template": "problem_solution",
        "pattern": "The {topic} mistake everyone makes (and how to fix it)",
        "reason": "problem-solution framing",
    },
    {
        "template": "direct_benefit",
        "pattern": "How I improved my {topic} in just one week",
        "reason": "direct benefit promise",
    },
    {
        "template": "surprising_insight",
        "pattern": "Why your {topic} routine is holding you back",
        "reason": "surprising insight with you-framing",
    },
    {
        "template": "short_punchy",
        "pattern": "My honest {topic} experience",
        "reason": "short punchy statement",
    },
    {
        "template": "listicle",
        "pattern": "5 {topic} tips that actually work",
        "reason": "numbered list for clarity",
    },
    {
        "template": "transformation",
        "pattern": "{topic} changed my life — here's what I learned",
        "reason": "transformation narrative",
    },
    {
        "template": "relatable_pov",
        "pattern": "POV: you finally get your {topic} together",
        "reason": "relatable POV format popular on short-form platforms",
    },
]

# Emotional words that boost short-form engagement
_EMOTIONAL = {"love", "hate", "amazing", "honest", "real", "secret", "changed", "broke", "obsessed"}


def generate_titles(
    keywords: list[str],
    themes: list[str],
    platform: str = "youtube_shorts",
    seed_words: list[str] | None = None,
) -> list[TitleSuggestion]:
    """Generate title suggestions from keywords, themes, and optional seeds."""
    primary = _pick_topic(keywords, themes, seed_words, idx=0)
    secondary = _pick_topic(keywords, themes, seed_words, idx=1, exclude=primary)

    suggestions: list[TitleSuggestion] = []

    for i, tmpl in enumerate(TEMPLATES):
        topic = primary if i % 2 == 0 else secondary
        text = tmpl["pattern"].format(topic=topic)
        score = _score(text, keywords, platform)
        suggestions.append(
            TitleSuggestion(
                text=text,
                score=round(score, 2),
                reason=tmpl["reason"],
                template=tmpl["template"],
            )
        )

    suggestions.sort(key=lambda x: x.score, reverse=True)
    logger.info(f"Generated {len(suggestions)} title suggestions")
    return suggestions


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _pick_topic(
    keywords: list[str],
    themes: list[str],
    seed_words: list[str] | None,
    idx: int,
    exclude: str = "",
) -> str:
    candidates: list[str] = []
    if seed_words:
        candidates.extend(seed_words)
    candidates.extend(keywords[:10])
    candidates.extend(themes)

    for c in candidates[idx:]:
        if c.lower() != exclude.lower():
            return c.lower()
    return "life"


def _score(text: str, keywords: list[str], platform: str) -> float:
    words = text.lower().split()
    score = 0.5

    # Keyword overlap
    kw_hits = sum(1 for kw in keywords[:10] if kw in words)
    score += min(0.2, kw_hits * 0.05)

    # Length: 6–12 words is ideal for short-form
    n = len(words)
    if 6 <= n <= 12:
        score += 0.10
    elif n < 5:
        score -= 0.05
    elif n > 15:
        score -= 0.10

    # Short-form platform: reward punchy + emotional titles
    if platform in ("tiktok", "instagram_reels", "youtube_shorts", "rednote"):
        if n <= 8:
            score += 0.05
        if any(w in _EMOTIONAL for w in words):
            score += 0.05

    return min(1.0, max(0.0, score))
