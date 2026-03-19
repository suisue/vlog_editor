"""Pydantic contracts for online analytics pipeline outputs."""

from pydantic import BaseModel


class TitleSuggestion(BaseModel):
    text: str
    score: float
    reason: str
    template: str


class TitleSuggestions(BaseModel):
    platform: str
    titles: list[TitleSuggestion]


class HashtagSuggestion(BaseModel):
    tag: str
    score: float
    bucket: str  # "broad" | "niche" | "audience" | "intent"


class HashtagSuggestions(BaseModel):
    platform: str
    hashtags: list[HashtagSuggestion]


class AnalyticsSummary(BaseModel):
    platform: str
    keywords: list[str]
    themes: list[str]
    top_title: str
    top_hashtags: list[str]
    title_count: int
    hashtag_count: int
