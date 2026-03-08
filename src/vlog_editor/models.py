"""Pydantic models for templates, clip metadata, and render configuration."""

from enum import Enum
from pathlib import Path

from pydantic import BaseModel, Field


class OrientationStrategy(str, Enum):
    CROP_CENTER = "crop_center"
    PAD_BLUR = "pad_blur"
    PAD_BLACK = "pad_black"
    ZOOM_CROP = "zoom_crop"


class TransitionType(str, Enum):
    CROSSFADE = "crossfade"
    FADE_BLACK = "fade_black"
    CUT = "cut"
    SLIDE_LEFT = "slide_left"


class Orientation(str, Enum):
    LANDSCAPE = "landscape"
    PORTRAIT = "portrait"
    SQUARE = "square"


# --- Template config sections ---


class OutputConfig(BaseModel):
    width: int = 1080
    height: int = 1920
    fps: int = 30
    codec: str = "libx264"
    bitrate: str = "8M"


class VerticalAnchor(str, Enum):
    TOP = "top"
    CENTER = "center"
    BOTTOM = "bottom"


class InputHandling(BaseModel):
    landscape_strategy: OrientationStrategy = OrientationStrategy.PAD_BLUR
    portrait_strategy: OrientationStrategy = OrientationStrategy.CROP_CENTER
    photo_strategy: OrientationStrategy = OrientationStrategy.ZOOM_CROP
    photo_duration: float = 3.0
    vertical_anchor: VerticalAnchor = VerticalAnchor.TOP  # where to anchor when cropping height


class PacingConfig(BaseModel):
    max_clip_duration: float | None = 8.0
    min_clip_duration: float = 1.0
    target_clip_duration: float | None = None


class TransitionConfig(BaseModel):
    type: TransitionType = TransitionType.CROSSFADE
    duration: float = 0.5


class TextOverlayConfig(BaseModel):
    enabled: bool = True
    text: str | None = None
    position: str | list[int] = "center"
    font: str = "Arial"
    font_size: int = 48
    color: str = "white"
    stroke_color: str | None = None
    stroke_width: int = 0
    duration: float = 3.0
    fade_in: float = 0.5
    fade_out: float = 0.5


class TextConfig(BaseModel):
    title: TextOverlayConfig = TextOverlayConfig(font_size=72, font="Arial-Bold")
    outro: TextOverlayConfig = TextOverlayConfig(
        text="Thanks for watching!", duration=2.0
    )


class MusicConfig(BaseModel):
    enabled: bool = True
    track: Path | None = None
    volume: float = Field(default=0.15, ge=0.0, le=1.0)
    fade_in: float = 1.0
    fade_out: float = 2.0


class ColorConfig(BaseModel):
    brightness: float = 1.0
    contrast: float = 1.0
    saturation: float = 1.0


# --- Top-level models ---


class Template(BaseModel):
    name: str
    description: str = ""
    version: int = 1
    output: OutputConfig = OutputConfig()
    input_handling: InputHandling = InputHandling()
    pacing: PacingConfig = PacingConfig()
    transitions: TransitionConfig = TransitionConfig()
    text: TextConfig = TextConfig()
    music: MusicConfig = MusicConfig()
    color: ColorConfig = ColorConfig()


class ClipInfo(BaseModel):
    path: Path
    is_video: bool
    width: int
    height: int
    duration: float | None = None  # None for images
    has_audio: bool = False
    orientation: Orientation

    @property
    def aspect_ratio(self) -> float:
        return self.width / self.height if self.height else 0


class RenderResult(BaseModel):
    output_path: Path
    duration: float
    file_size_mb: float
    clip_count: int
    template_name: str
    render_time_seconds: float
