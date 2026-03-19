"""Stage 4 (LLM): Generate a structured EditPlan using Claude.

Given:
  - Style profile + natural language style notes (from llm_style_extractor)
  - Shot list with interest scores (from llm_video_scanner)

Claude reasons about which shots to use, in what order, for how long,
and what text overlays to add — matching the reference style.

To swap the model: change PLANNER_MODEL in shared/llm_config.py.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import anthropic

from shared.llm_config import PLANNER_MODEL
from shared.schemas.video_contracts import EditInterval, EditPlan, StyleProfile
from shared.utils.logging import get_logger
from .llm_video_scanner import ShotEntry

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

_PROMPT_TEMPLATE = """\
You are an expert short-form video editor. Design a {target_duration}-second edit.

━━ STYLE REFERENCE ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{style_notes}

Style profile summary:
  • Avg clip duration: {avg_clip_duration}s
  • Cut frequency: {cut_frequency_per_min} cuts/min
  • Text overlay density: {subtitle_density_per_min}/min
  • Text position: {subtitle_position}

━━ SOURCE FILES (listed in chronological order) ━━━━━━━━━━━━━━━━━━━━━━━━━━━
{source_files_text}

━━ AVAILABLE SHOTS ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
{shot_list_text}

━━ TASK ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Design a compelling {target_duration}-second edit from the shots above.

CRITICAL RULES:

1. CHRONOLOGICAL ORDER: The source files are named with timestamps (e.g. DJI_20260218070552).
   The edit MUST follow the real-world chronological order of the footage.
   Do NOT rearrange clips out of time order. This is a vlog — it tells a story through the day.

2. USE ALL SOURCE FILES: You MUST include at least one clip from EVERY source file listed above.
   The user filmed these intentionally — skipping files means missing parts of their day.
   Spread the {target_duration}s budget across all files proportionally.

3. TEXT OVERLAYS — MINIMALIST, TIMESTAMP-ANCHORED: Add short text overlays to
   the MAJORITY of clips (at least 60-70% of intervals should have text_overlay).
   Text MUST be a minimalist label describing the specific moment/activity shown:
   "morning coffee", "subway ride", "golden hour", "rooftop view"
   Do NOT add random commentary, reactions, or emoji-heavy decorative text.
   Each overlay should feel like a timestamp marker — grounding the viewer in time and place.
   Match the text style described in the style reference above.

4. TIMESTAMPS: Each interval's start/end MUST be within that source file's duration.
   Use the EXACT source_file paths listed above — do NOT invent paths.

5. CLIP LENGTH: Each clip should be roughly {avg_clip_duration}s.
   Total interval durations must sum to approximately {target_duration}s.

6. NO AUDIO: Output will have background music only — no speech.

7. VARIETY: Vary shot types — don't use the same framing back-to-back.

Return a JSON object with EXACTLY this structure:

{{
  "intervals": [
    {{
      "source_file": "<exact path from source files list>",
      "start": <float — start time in the source video>,
      "end": <float — end time in the source video>,
      "reason": "<why this shot was chosen>",
      "text_overlay": <string or null — short stylish text to display, use on most clips>,
      "text_start_offset": <float — seconds after clip start to show text, e.g. 0.3>,
      "text_duration": <float — seconds the text stays visible, e.g. 1.5>
    }}
  ]
}}

Return ONLY the JSON object — no markdown, no explanation."""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def llm_plan_edit(
    style_profile: StyleProfile,
    style_notes: str,
    shot_list: list[ShotEntry],
    footage_files: list[Path],
    target_duration: float = 60.0,
    stub: bool = False,
) -> EditPlan:
    """Generate an EditPlan using Claude reasoning over style + shots."""
    if stub:
        return _stub_edit_plan(shot_list, footage_files, target_duration)

    if not shot_list:
        raise ValueError("Cannot plan edit — shot list is empty")

    prompt = _build_prompt(style_profile, style_notes, shot_list, footage_files, target_duration)

    logger.info(f"Generating edit plan with {PLANNER_MODEL} (target={target_duration}s)...")

    client = anthropic.Anthropic()

    # Adaptive thinking: opus-4-6 / sonnet-4-6 only
    # Older models (opus-4-5, etc.) need budget_tokens
    if PLANNER_MODEL.startswith(("claude-opus-4-6", "claude-sonnet-4-6")):
        thinking = {"type": "adaptive"}
    else:
        thinking = {"type": "enabled", "budget_tokens": 3072}

    with client.messages.stream(
        model=PLANNER_MODEL,
        max_tokens=16384,
        thinking=thinking,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        response = stream.get_final_message()

    raw_text = next((b.text for b in response.content if b.type == "text"), "")
    default_source = str(footage_files[0]) if footage_files else ""
    return _parse_edit_plan(raw_text, default_source, footage_files, target_duration)


def edit_plan_to_srt(edit_plan: EditPlan) -> str:
    """Convert text overlays in an EditPlan to SRT subtitle format.

    Timestamps are converted to absolute output-video time
    (i.e. relative to the start of the rendered video, not source footage).
    """
    entries: list[str] = []
    entry_id = 1
    output_time = 0.0

    for interval in edit_plan.intervals:
        clip_dur = interval.end - interval.start
        if interval.text_overlay:
            t_start = output_time + (interval.text_start_offset or 0.5)
            t_end = min(t_start + (interval.text_duration or 2.0), output_time + clip_dur - 0.1)
            if t_end > t_start:
                entries.append(
                    f"{entry_id}\n{_srt_time(t_start)} --> {_srt_time(t_end)}\n"
                    f"{interval.text_overlay}\n"
                )
                entry_id += 1
        output_time += clip_dur

    return "\n".join(entries)


# ---------------------------------------------------------------------------
# Private helpers
# ---------------------------------------------------------------------------

def _build_prompt(
    style: StyleProfile,
    style_notes: str,
    shots: list[ShotEntry],
    footage_files: list[Path],
    target_duration: float,
) -> str:
    # Build source files list with durations
    from shared.utils.ffmpeg import get_video_duration
    source_lines = []
    for f in footage_files:
        try:
            dur = get_video_duration(f)
        except Exception:
            dur = 0.0
        source_lines.append(f"  {str(f)}  (duration: {dur:.1f}s)")

    # Format shot list as readable text — include source file for each shot
    included = [s for s in shots if s.get("include", False)]
    if not included:
        included = sorted(shots, key=lambda s: s.get("interest_score", 0), reverse=True)[:10]

    shot_lines = []
    for s in included:
        src_name = Path(s.get("source_file", "")).name
        shot_lines.append(
            f"  [{s.get('timestamp', 0):.1f}s–{s.get('end_timestamp', 0):.1f}s] "
            f"from {src_name} | {s.get('shot_type', '?')} | score={s.get('interest_score', '?')} | "
            f"{s.get('description', '')}"
        )

    return _PROMPT_TEMPLATE.format(
        target_duration=target_duration,
        style_notes=style_notes or "No style reference — use clean, fast-paced editing.",
        avg_clip_duration=style.avg_clip_duration,
        cut_frequency_per_min=style.cut_frequency_per_min,
        subtitle_density_per_min=style.subtitle_density_per_min,
        subtitle_position=style.subtitle_position,
        source_files_text="\n".join(source_lines) if source_lines else "  No source files.",
        shot_list_text="\n".join(shot_lines) if shot_lines else "  No shots available.",
    )


def _parse_edit_plan(
    text: str,
    source_file: str,
    footage_files: list[Path],
    target_duration: float,
) -> EditPlan:
    text = _strip_code_block(text)
    try:
        data = json.loads(text)
        raw_intervals = data.get("intervals", [])
        intervals: list[EditInterval] = []
        for iv in raw_intervals:
            intervals.append(EditInterval(
                source_file=iv.get("source_file", source_file),
                start=float(iv.get("start", 0.0)),
                end=float(iv.get("end", 0.0)),
                reason=str(iv.get("reason", "")),
                text_overlay=iv.get("text_overlay") or None,
                text_start_offset=float(iv.get("text_start_offset", 0.5)),
                text_duration=float(iv.get("text_duration", 2.0)),
            ))
        total = round(sum(iv.end - iv.start for iv in intervals), 2)
        logger.info(f"Edit plan: {len(intervals)} clips, {total}s total")
        return EditPlan(
            target_duration=target_duration,
            intervals=intervals,
            total_selected_duration=total,
        )
    except (json.JSONDecodeError, KeyError, ValueError) as e:
        logger.warning(f"Could not parse edit plan ({e}) — falling back to stub plan")
        from .llm_video_scanner import _stub_shot_list
        stub_shots = _stub_shot_list(footage_files)
        return _stub_edit_plan(stub_shots, footage_files, target_duration)


def _stub_edit_plan(
    shot_list: list[ShotEntry],
    footage_files: list[Path],
    target_duration: float,
) -> EditPlan:
    """Build a simple edit plan from the shot list for testing."""
    logger.info("Using stub LLM edit planner")
    source = str(footage_files[0]) if footage_files else "stub.mp4"

    included = [s for s in shot_list if s.get("include", True)]
    if not included:
        included = shot_list

    intervals: list[EditInterval] = []
    accumulated = 0.0

    text_labels = ["morning routine", "on the move", "settling in", "wrapping up", None, None, None, None]

    for i, shot in enumerate(included):
        if accumulated >= target_duration:
            break
        start = float(shot.get("timestamp", 0.0))
        end = float(shot.get("end_timestamp", start + 5.0))
        clip_dur = min(end - start, target_duration - accumulated)
        if clip_dur < 0.5:
            continue
        label = text_labels[i % len(text_labels)]
        intervals.append(EditInterval(
            source_file=shot.get("source_file", source),
            start=start,
            end=start + clip_dur,
            reason=shot.get("reason", "selected by stub planner"),
            text_overlay=label,
            text_start_offset=0.5,
            text_duration=2.0,
        ))
        accumulated += clip_dur

    total = round(sum(iv.end - iv.start for iv in intervals), 2)
    return EditPlan(
        target_duration=target_duration,
        intervals=intervals,
        total_selected_duration=total,
    )


def _strip_code_block(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        end = len(lines) - 1 if lines[-1].strip() == "```" else len(lines)
        text = "\n".join(lines[1:end])
    return text.strip()


def _srt_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
