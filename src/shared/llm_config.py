"""
Central LLM model configuration for the vlog editor.

── QUICK SWITCH ──────────────────────────────────────────────────────────────
Change DEFAULT_MODEL to swap ALL stages to a different model at once:

    DEFAULT_MODEL = "claude-opus-4-5"   ← previous default
    DEFAULT_MODEL = "claude-opus-4-6"   ← current (highest capability)
    DEFAULT_MODEL = "claude-sonnet-4-6" ← faster, lower cost
    DEFAULT_MODEL = "claude-haiku-4-5"  ← fastest, cheapest (weaker vision)

── PER-STAGE OVERRIDES ───────────────────────────────────────────────────────
Override individual stage models below to mix models across stages.
For example: use Opus for planning (expensive reasoning) but Haiku for
scanning (simple JSON extraction from many frames, lower cost).
"""

# ── Master switch ──────────────────────────────────────────────────────────
# Change this one line to update all stages simultaneously.
DEFAULT_MODEL = "claude-opus-4-6"

# ── Per-stage model IDs ────────────────────────────────────────────────────
# Set to DEFAULT_MODEL to follow the master switch.
# Override to a specific model string when you want a stage to differ.

# Analyzes keyframes from example videos → style profile + style notes
VISION_MODEL: str = DEFAULT_MODEL

# Analyzes keyframes from raw footage → shot list with interest scores
SCANNER_MODEL: str = DEFAULT_MODEL

# Reasons over style notes + shot list → structured EditPlan with text overlays
PLANNER_MODEL: str = DEFAULT_MODEL

# Reserved for future online_analytics LLM integration
ANALYTICS_MODEL: str = DEFAULT_MODEL
