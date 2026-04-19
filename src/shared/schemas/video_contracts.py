"""Pydantic contracts for video editing pipeline artifacts.

These are the shared file-based contracts consumed by both video_editing/
and (read-only) online_analytics/.
"""

from pydantic import BaseModel


class TranscriptWord(BaseModel):
    word: str
    start: float
    end: float
    confidence: float = 1.0


class TranscriptSegment(BaseModel):
    id: int
    text: str
    start: float
    end: float
    words: list[TranscriptWord] = []


class TranscriptData(BaseModel):
    source_file: str
    language: str = "en"
    duration: float
    segments: list[TranscriptSegment]
    full_text: str = ""


class StyleProfile(BaseModel):
    avg_clip_duration: float = 5.0
    avg_subtitle_words: float = 8.0
    subtitle_density_per_min: float = 20.0
    subtitle_position: str = "lower_third"  # "center" | "lower_third"
    font_name: str = "Arial"
    font_size_ratio: float = 0.04  # relative to frame height
    cut_frequency_per_min: float = 8.0
    intro_hook_duration: float = 3.0
    silence_trim: bool = True


class EditInterval(BaseModel):
    source_file: str
    start: float
    end: float
    reason: str = ""
    # Text overlay — populated by the LLM planner, ignored by heuristic planner
    text_overlay: str | None = None          # text to display over this clip
    text_start_offset: float = 0.5           # seconds after clip start to show text
    text_duration: float = 2.0               # how long the text stays visible
    # Transition to apply BEFORE this clip (e.g. "crossfade", "fade_black", null)
    transition: str | None = None
    transition_duration: float = 0.5         # seconds for the transition
    # Speed multiplier: 1.0 = normal, 2.0 = 2x fast, 0.5 = slow-mo
    speed: float = 1.0


class EditPlan(BaseModel):
    target_duration: float
    intervals: list[EditInterval]
    total_selected_duration: float


class EditMetadata(BaseModel):
    source_files: list[str]
    example_files: list[str]
    output_path: str
    transcript_path: str
    captions_path: str
    style_profile_path: str
    edit_plan_path: str
    render_duration: float
    render_time_seconds: float
