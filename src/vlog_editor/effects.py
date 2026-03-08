"""Video effects: orientation strategies, transitions, and color grading."""

import numpy as np
from moviepy import (
    CompositeVideoClip,
    ImageClip,
    VideoClip,
    concatenate_videoclips,
    vfx,
)

from .models import ColorConfig, OrientationStrategy, TransitionConfig, TransitionType, VerticalAnchor


# --- Orientation strategies ---


def fit_to_frame(
    clip: VideoClip,
    strategy: OrientationStrategy,
    target_w: int,
    target_h: int,
    vertical_anchor: VerticalAnchor = VerticalAnchor.TOP,
) -> VideoClip:
    """Fit a clip to the target frame size using the given strategy."""
    match strategy:
        case OrientationStrategy.CROP_CENTER:
            return _crop(clip, target_w, target_h, vertical_anchor)
        case OrientationStrategy.PAD_BLUR:
            return _pad_blur(clip, target_w, target_h, vertical_anchor)
        case OrientationStrategy.PAD_BLACK:
            return _pad_black(clip, target_w, target_h, vertical_anchor)
        case OrientationStrategy.ZOOM_CROP:
            return _zoom_crop(clip, target_w, target_h, vertical_anchor)


def _crop(clip: VideoClip, tw: int, th: int, anchor: VerticalAnchor) -> VideoClip:
    """Resize to cover the target frame, then crop with vertical anchor bias."""
    cw, ch = clip.size
    target_ratio = tw / th
    clip_ratio = cw / ch

    if clip_ratio > target_ratio:
        clip = clip.resized(height=th)
    else:
        clip = clip.resized(width=tw)

    new_w, new_h = clip.size
    # Horizontal: always center
    x1 = (new_w - tw) / 2
    # Vertical: anchor top, center, or bottom
    match anchor:
        case VerticalAnchor.TOP:
            y1 = 0
        case VerticalAnchor.BOTTOM:
            y1 = new_h - th
        case _:
            y1 = (new_h - th) / 2

    return clip.cropped(x1=x1, y1=y1, width=tw, height=th)


def _pad_blur(clip: VideoClip, tw: int, th: int, anchor: VerticalAnchor) -> VideoClip:
    """Blurred scaled background with sharp foreground — the TikTok/RedNote look."""
    # Background: scale clip to cover the frame, then blur
    bg = _crop(clip, tw, th, VerticalAnchor.CENTER)

    def blur_frame(get_frame, t):
        from PIL import Image, ImageFilter

        frame = get_frame(t)
        img = Image.fromarray(frame)
        img = img.filter(ImageFilter.GaussianBlur(radius=30))
        return np.array(img)

    bg = bg.transform(blur_frame)
    bg = bg.with_effects([vfx.MultiplyColor(0.5)])

    # Foreground: fit within frame, preserving aspect ratio
    cw, ch = clip.size
    target_ratio = tw / th
    clip_ratio = cw / ch

    if clip_ratio > target_ratio:
        fg = clip.resized(width=tw)
    else:
        fg = clip.resized(height=th)

    # Position foreground based on vertical anchor
    fg_w, fg_h = fg.size
    x = (tw - fg_w) // 2
    match anchor:
        case VerticalAnchor.TOP:
            y = 0
        case VerticalAnchor.BOTTOM:
            y = th - fg_h
        case _:
            y = (th - fg_h) // 2

    return CompositeVideoClip(
        [bg, fg.with_position((x, y))],
        size=(tw, th),
    )


def _pad_black(clip: VideoClip, tw: int, th: int, anchor: VerticalAnchor) -> VideoClip:
    """Resize to fit within frame, pad with black."""
    cw, ch = clip.size
    target_ratio = tw / th
    clip_ratio = cw / ch

    if clip_ratio > target_ratio:
        fg = clip.resized(width=tw)
    else:
        fg = clip.resized(height=th)

    fg_w, fg_h = fg.size
    x = (tw - fg_w) // 2
    match anchor:
        case VerticalAnchor.TOP:
            y = 0
        case VerticalAnchor.BOTTOM:
            y = th - fg_h
        case _:
            y = (th - fg_h) // 2

    bg = ImageClip(np.zeros((th, tw, 3), dtype=np.uint8)).with_duration(clip.duration)
    return CompositeVideoClip(
        [bg, fg.with_position((x, y))],
        size=(tw, th),
    )


def _zoom_crop(clip: VideoClip, tw: int, th: int, anchor: VerticalAnchor) -> VideoClip:
    """Slow Ken Burns zoom from 1.0x to 1.2x, cropped to frame. Good for photos."""
    base = _crop(clip, tw, th, anchor)

    def zoom_effect(get_frame, t):
        progress = t / max(base.duration, 0.1)
        scale = 1.0 + 0.2 * progress  # 1.0x → 1.2x
        frame = get_frame(t)
        from PIL import Image

        img = Image.fromarray(frame)
        new_size = (int(tw * scale), int(th * scale))
        img = img.resize(new_size, Image.LANCZOS)
        # Center crop back to target
        left = (img.width - tw) // 2
        top = (img.height - th) // 2
        img = img.crop((left, top, left + tw, top + th))
        return np.array(img)

    return base.transform(zoom_effect)


# --- Transitions ---


def apply_transition(
    clips: list[VideoClip],
    transition: TransitionConfig,
) -> VideoClip:
    """Join a list of clips with the specified transition."""
    if len(clips) == 0:
        raise ValueError("No clips to join")
    if len(clips) == 1:
        return clips[0]

    match transition.type:
        case TransitionType.CUT:
            return concatenate_videoclips(clips, method="compose")
        case TransitionType.CROSSFADE:
            return _crossfade_all(clips, transition.duration)
        case TransitionType.FADE_BLACK:
            return _fade_black_all(clips, transition.duration)
        case TransitionType.SLIDE_LEFT:
            # For v1, fall back to crossfade
            return _crossfade_all(clips, transition.duration)


def _crossfade_all(clips: list[VideoClip], duration: float) -> VideoClip:
    """Apply crossfade between consecutive clips."""
    result = clips[0]
    for clip in clips[1:]:
        result = concatenate_videoclips(
            [result, clip],
            padding=-duration,
            method="compose",
        )
    return result


def _fade_black_all(clips: list[VideoClip], duration: float) -> VideoClip:
    """Fade to black between clips."""
    faded = []
    for clip in clips:
        clip = clip.with_effects([
            vfx.FadeIn(duration),
            vfx.FadeOut(duration),
        ])
        faded.append(clip)
    return concatenate_videoclips(faded, method="compose")


# --- Color grading ---


def apply_color_grade(clip: VideoClip, color: ColorConfig) -> VideoClip:
    """Apply brightness, contrast, and saturation adjustments."""
    if color.brightness == 1.0 and color.contrast == 1.0 and color.saturation == 1.0:
        return clip  # No-op

    def grade_frame(get_frame, t):
        frame = get_frame(t).astype(np.float32)

        # Brightness
        if color.brightness != 1.0:
            frame = frame * color.brightness

        # Contrast (adjust around midpoint 128)
        if color.contrast != 1.0:
            frame = (frame - 128) * color.contrast + 128

        # Saturation
        if color.saturation != 1.0:
            gray = np.dot(frame[..., :3], [0.299, 0.587, 0.114])[..., np.newaxis]
            frame = gray + (frame - gray) * color.saturation

        return np.clip(frame, 0, 255).astype(np.uint8)

    return clip.transform(grade_frame)
