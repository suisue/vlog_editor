"""Skill: Content Analysis

Extract topics, themes, and key moments from video content.
Replaces the old heuristic keyword_extractor with LLM-powered analysis.

Input sources (uses whichever is available, in order of richness):
1. EditPlan + style_notes (richest — knows what moments were selected + text overlays)
2. TranscriptData (speech content)
3. Plain text

Output: ContentAnalysis with topics, themes, mood, and key moments.
"""

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import anthropic

from shared.llm_config import ANALYTICS_MODEL
from shared.schemas.video_contracts import EditPlan, TranscriptData
from shared.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class ContentAnalysis:
    topics: list[str]  # e.g. ["morning routine", "work from home", "coffee"]
    themes: list[str]  # e.g. ["lifestyle", "productivity"]
    mood: str  # e.g. "calm and aesthetic", "energetic and fun"
    key_moments: list[str]  # e.g. ["making coffee", "walking to office", "sunset view"]
    target_audience: str  # e.g. "young professionals interested in lifestyle content"
    content_summary: str  # 1-2 sentence summary of the video

    def to_dict(self) -> dict:
        return {
            "topics": self.topics,
            "themes": self.themes,
            "mood": self.mood,
            "key_moments": self.key_moments,
            "target_audience": self.target_audience,
            "content_summary": self.content_summary,
        }

    def context_for_llm(self) -> str:
        """Format as text context for title/hashtag generation."""
        lines = [
            f"Video summary: {self.content_summary}",
            f"Topics: {', '.join(self.topics)}",
            f"Themes: {', '.join(self.themes)}",
            f"Mood: {self.mood}",
            f"Key moments: {', '.join(self.key_moments)}",
            f"Target audience: {self.target_audience}",
        ]
        return "\n".join(lines)


def analyze_content(
    edit_plan: EditPlan | None = None,
    transcript: TranscriptData | None = None,
    plain_text: str | None = None,
    stub: bool = False,
) -> ContentAnalysis:
    """Analyze video content and extract structured topics/themes.

    Uses the richest available input source.
    """
    if stub:
        return _stub_analysis()

    # Build context from available sources
    context = _build_context(edit_plan, transcript, plain_text)
    if not context.strip():
        logger.warning("No content to analyze — using stub")
        return _stub_analysis()

    return _analyze_via_llm(context)


def _build_context(
    edit_plan: EditPlan | None,
    transcript: TranscriptData | None,
    plain_text: str | None,
) -> str:
    """Build the richest possible context string."""
    parts: list[str] = []

    if edit_plan and edit_plan.intervals:
        parts.append("== Edit Plan ==")
        parts.append(f"Total duration: {edit_plan.total_selected_duration:.1f}s, {len(edit_plan.intervals)} clips")
        for i, iv in enumerate(edit_plan.intervals):
            line = f"Clip {i+1}: {iv.start:.1f}s-{iv.end:.1f}s"
            if iv.reason:
                line += f" — {iv.reason}"
            if iv.text_overlay:
                line += f" [text: \"{iv.text_overlay}\"]"
            parts.append(line)

    if transcript and transcript.full_text:
        parts.append("\n== Transcript ==")
        parts.append(transcript.full_text[:3000])

    if plain_text:
        parts.append("\n== Content Description ==")
        parts.append(plain_text[:3000])

    return "\n".join(parts)


def _analyze_via_llm(context: str) -> ContentAnalysis:
    """Use Claude to analyze content and extract structured topics."""
    logger.info(f"Analyzing content with {ANALYTICS_MODEL}...")

    prompt = f"""\
Analyze this short-form video content and extract structured information for social media optimization.

{context}

Return a JSON object with EXACTLY these fields:
{{
  "topics": ["<3-8 specific topics covered in the video>"],
  "themes": ["<2-4 broad content categories: lifestyle, productivity, food, travel, fitness, beauty, tech, vlog, etc.>"],
  "mood": "<overall mood/energy: e.g. calm and aesthetic, energetic and fun, cozy and relaxing>",
  "key_moments": ["<3-6 specific moments/activities shown>"],
  "target_audience": "<describe the ideal viewer in one sentence>",
  "content_summary": "<1-2 sentence summary of what this video shows>"
}}

Return ONLY the JSON object — no markdown, no explanation."""

    client = anthropic.Anthropic()

    try:
        response = client.messages.create(
            model=ANALYTICS_MODEL,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )

        raw_text = next((b.text for b in response.content if b.type == "text"), "{}")
        return _parse_analysis(raw_text)

    except Exception as e:
        logger.warning(f"Content analysis failed ({e}), using stub")
        return _stub_analysis()


def _parse_analysis(text: str) -> ContentAnalysis:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[1:end]).strip()

    try:
        data = json.loads(text)
        return ContentAnalysis(
            topics=data.get("topics", ["lifestyle"]),
            themes=data.get("themes", ["vlog"]),
            mood=data.get("mood", "casual"),
            key_moments=data.get("key_moments", []),
            target_audience=data.get("target_audience", "general audience"),
            content_summary=data.get("content_summary", "Short-form lifestyle video"),
        )
    except (json.JSONDecodeError, KeyError) as e:
        logger.warning(f"Could not parse content analysis ({e})")
        return _stub_analysis()


def _stub_analysis() -> ContentAnalysis:
    logger.info("Using stub content analysis")
    return ContentAnalysis(
        topics=["morning routine", "work from home", "coffee", "productivity"],
        themes=["lifestyle", "productivity"],
        mood="calm and aesthetic",
        key_moments=["making coffee", "setting up workspace", "afternoon walk", "sunset view"],
        target_audience="young professionals interested in lifestyle and productivity content",
        content_summary="A calm work-from-home day vlog showing morning routine, workspace setup, and daily activities.",
    )
