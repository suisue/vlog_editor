"""Stage 2: Extract keywords and themes from transcript text.

V1 uses heuristic word-frequency analysis (no NLP library required).
Future: swap in spaCy noun-phrase extraction or an LLM call.
"""

import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from shared.schemas.video_contracts import TranscriptData
from shared.utils.logging import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Stop words — common words to exclude from keyword extraction
# ---------------------------------------------------------------------------
STOP_WORDS: set[str] = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "was", "are", "were", "be", "been",
    "being", "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "can", "this", "that", "these",
    "those", "i", "you", "he", "she", "we", "they", "it", "my", "your",
    "his", "her", "our", "their", "its", "me", "him", "us", "them",
    "what", "which", "who", "when", "where", "why", "how", "all", "any",
    "both", "each", "few", "more", "most", "other", "some", "such",
    "no", "not", "only", "own", "same", "so", "than", "too", "very",
    "just", "like", "get", "got", "let", "up", "out", "go", "going",
    "s", "t", "m", "re", "ve", "ll", "d", "okay", "ok",
}

# ---------------------------------------------------------------------------
# Theme detection: keyword → theme bucket
# ---------------------------------------------------------------------------
THEME_KEYWORDS: dict[str, list[str]] = {
    "lifestyle": ["life", "routine", "morning", "daily", "habit", "living", "home", "day", "night", "week"],
    "food": ["food", "eat", "cook", "recipe", "meal", "breakfast", "lunch", "dinner", "taste", "drink", "coffee"],
    "travel": ["travel", "trip", "visit", "explore", "city", "country", "place", "adventure", "journey", "flight"],
    "fitness": ["workout", "gym", "exercise", "run", "training", "health", "body", "fit", "yoga", "sport", "cardio"],
    "beauty": ["makeup", "skin", "hair", "beauty", "care", "product", "routine", "look", "style", "glow"],
    "tech": ["phone", "app", "tech", "device", "software", "code", "digital", "screen", "computer", "gadget"],
    "productivity": ["work", "productivity", "tips", "trick", "hack", "better", "improve", "focus", "time", "goal"],
    "vlog": ["vlog", "channel", "video", "watch", "subscribe", "comment", "like", "follow", "today", "show"],
}


def extract_keywords(transcript: TranscriptData, top_n: int = 20) -> list[str]:
    """Return the top_n most significant words from the transcript."""
    text = transcript.full_text or " ".join(s.text for s in transcript.segments)
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)

    words = [w for w in text.split() if w not in STOP_WORDS and len(w) > 2]
    freq = Counter(words)
    keywords = [word for word, _ in freq.most_common(top_n)]

    logger.info(f"Extracted {len(keywords)} keywords: {keywords[:5]}...")
    return keywords


def extract_themes(keywords: list[str]) -> list[str]:
    """Identify dominant content themes from extracted keywords."""
    scores: dict[str, int] = {}

    keyword_set = set(keywords)
    for theme, theme_kws in THEME_KEYWORDS.items():
        score = sum(1 for kw in theme_kws if kw in keyword_set)
        if score > 0:
            scores[theme] = score

    themes = sorted(scores, key=lambda t: scores[t], reverse=True)

    if not themes:
        themes = ["lifestyle"]  # safe default

    logger.info(f"Detected themes: {themes}")
    return themes
