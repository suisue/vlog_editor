"""Skill: Platform Trend Fetching

Fetch current trending topics, hashtags, and content themes from social platforms.

V1 approach:
- Use web search to find current trending hashtags/topics for a platform
- Parse results into a structured TrendSnapshot
- Cache for a configurable TTL (default: 6 hours) to avoid redundant fetches

Future: direct platform API integration (TikTok Creative Center API, etc.)
"""

import hashlib
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import anthropic

from shared.llm_config import ANALYTICS_MODEL
from shared.utils.logging import get_logger

logger = get_logger(__name__)

_CACHE_TTL_SECONDS = 6 * 3600  # 6 hours
_CACHE_DIR = Path.home() / ".vlog_editor" / "trend_cache"


@dataclass
class TrendItem:
    topic: str
    category: str  # "hashtag" | "topic" | "sound" | "challenge"
    popularity: str  # "rising" | "peak" | "steady"
    description: str = ""


@dataclass
class TrendSnapshot:
    platform: str
    fetched_at: float = 0.0
    trends: list[TrendItem] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "platform": self.platform,
            "fetched_at": self.fetched_at,
            "trends": [
                {"topic": t.topic, "category": t.category,
                 "popularity": t.popularity, "description": t.description}
                for t in self.trends
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TrendSnapshot":
        return cls(
            platform=data["platform"],
            fetched_at=data.get("fetched_at", 0.0),
            trends=[
                TrendItem(**t) for t in data.get("trends", [])
            ],
        )

    def trend_summary(self) -> str:
        """Format trends as text for LLM context."""
        if not self.trends:
            return f"No trend data available for {self.platform}."
        lines = [f"Current trending on {self.platform}:"]
        for t in self.trends[:20]:
            lines.append(f"  - {t.topic} ({t.category}, {t.popularity}): {t.description}")
        return "\n".join(lines)


def fetch_trends(platform: str, stub: bool = False) -> TrendSnapshot:
    """Fetch current platform trends. Uses cache if fresh enough.

    Args:
        platform: youtube_shorts, tiktok, instagram_reels, or rednote
        stub: return hardcoded trends for testing
    """
    if stub:
        return _stub_trends(platform)

    # Check cache
    cached = _load_cache(platform)
    if cached:
        age_hours = (time.time() - cached.fetched_at) / 3600
        logger.info(f"Using cached trends for {platform} ({age_hours:.1f}h old)")
        return cached

    # Fetch fresh trends via LLM with web search tool
    snapshot = _fetch_via_llm(platform)
    _save_cache(snapshot)
    return snapshot


def _fetch_via_llm(platform: str) -> TrendSnapshot:
    """Use Claude with web search to find current platform trends."""
    logger.info(f"Fetching current trends for {platform} via {ANALYTICS_MODEL}...")

    platform_names = {
        "youtube_shorts": "YouTube Shorts",
        "tiktok": "TikTok",
        "instagram_reels": "Instagram Reels",
        "rednote": "Xiaohongshu (RedNote / 小红书)",
    }
    display_name = platform_names.get(platform, platform)

    prompt = f"""\
Search for the current trending topics, hashtags, and content themes on {display_name} right now.

Focus on:
1. Top trending hashtags (especially for lifestyle/vlog content)
2. Popular content themes and topics this week
3. Any viral challenges or formats
4. Rising topics that are gaining momentum

Return a JSON array of trend items. Each item should have:
- "topic": the hashtag or topic name
- "category": one of "hashtag", "topic", "sound", "challenge"
- "popularity": one of "rising", "peak", "steady"
- "description": brief description of why it's trending

Return 15-25 items. Return ONLY the JSON array — no markdown, no explanation.
"""

    client = anthropic.Anthropic()

    try:
        with client.messages.stream(
            model=ANALYTICS_MODEL,
            max_tokens=4096,
            tools=[
                {"type": "web_search_20250305", "name": "web_search"},
            ],
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            response = stream.get_final_message()

        raw_text = next((b.text for b in response.content if b.type == "text"), "[]")
        return _parse_trends(raw_text, platform)

    except Exception as e:
        logger.warning(f"Trend fetch failed ({e}), using fallback trends")
        return _stub_trends(platform)


def _parse_trends(text: str, platform: str) -> TrendSnapshot:
    """Parse LLM response into TrendSnapshot."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[1:end]).strip()

    try:
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError("Expected JSON array")

        trends = []
        for item in data:
            trends.append(TrendItem(
                topic=str(item.get("topic", "")),
                category=str(item.get("category", "topic")),
                popularity=str(item.get("popularity", "steady")),
                description=str(item.get("description", "")),
            ))

        snapshot = TrendSnapshot(
            platform=platform,
            fetched_at=time.time(),
            trends=trends,
        )
        logger.info(f"Fetched {len(trends)} trends for {platform}")
        return snapshot

    except (json.JSONDecodeError, ValueError) as e:
        logger.warning(f"Could not parse trends ({e})")
        return _stub_trends(platform)


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------

def _cache_path(platform: str) -> Path:
    return _CACHE_DIR / f"{platform}.json"


def _load_cache(platform: str) -> TrendSnapshot | None:
    path = _cache_path(platform)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        snapshot = TrendSnapshot.from_dict(data)
        if time.time() - snapshot.fetched_at < _CACHE_TTL_SECONDS:
            return snapshot
    except Exception:
        pass
    return None


def _save_cache(snapshot: TrendSnapshot) -> None:
    _CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = _cache_path(snapshot.platform)
    path.write_text(json.dumps(snapshot.to_dict(), indent=2))


# ---------------------------------------------------------------------------
# Stub
# ---------------------------------------------------------------------------

def _stub_trends(platform: str) -> TrendSnapshot:
    """Hardcoded trends for testing without API."""
    logger.info(f"Using stub trends for {platform}")

    trends = [
        TrendItem("#morningroutine", "hashtag", "peak", "Morning routine content consistently trending"),
        TrendItem("#dayinmylife", "hashtag", "peak", "Day-in-my-life vlogs dominate short-form"),
        TrendItem("#workvlog", "hashtag", "rising", "Work and office content gaining traction"),
        TrendItem("#productive", "hashtag", "steady", "Productivity content remains popular"),
        TrendItem("#aesthetic", "hashtag", "peak", "Aesthetic lifestyle content trending"),
        TrendItem("quiet luxury", "topic", "rising", "Minimalist lifestyle content trending"),
        TrendItem("5am club", "topic", "peak", "Early morning routine challenge"),
        TrendItem("#grwm", "hashtag", "peak", "Get ready with me format"),
        TrendItem("#wfh", "hashtag", "steady", "Work from home content"),
        TrendItem("#cityvlog", "hashtag", "rising", "Urban lifestyle vlogging"),
        TrendItem("#coffeetime", "hashtag", "steady", "Coffee culture content"),
        TrendItem("clean girl aesthetic", "topic", "steady", "Minimalist beauty/lifestyle"),
        TrendItem("#weekinmylife", "hashtag", "rising", "Weekly recap vlogs gaining"),
        TrendItem("#officevlog", "hashtag", "rising", "Office day content trending"),
        TrendItem("#silentreview", "topic", "rising", "No-talk review/vlog format"),
    ]

    return TrendSnapshot(
        platform=platform,
        fetched_at=time.time(),
        trends=trends,
    )
