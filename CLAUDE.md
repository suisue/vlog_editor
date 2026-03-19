# CLAUDE.md

## Role
You are building the first prototype of a short-form vlog editor product with two independent subsystems:
- `video_editing/`
- `online_analytics/`

Your job is to implement V1 cleanly, with strong folder boundaries and clear contracts.

## Product Goal
Build a basic version of:
1. **Video Editing**: given example style videos and raw footage, generate a short video in a similar style
2. **Online Analytics**: generate title suggestions and hashtag suggestions for the resulting video

## Critical Constraints
- These two tasks must be implemented as **independent modules in separate folders**.
- They must not be tightly coupled.
- Future semi-parallel orchestration is important, but **must not be implemented in V1**.
- The code should be structured so orchestration becomes easy later.

## Source Docs
Read and follow these files in order:
1. `docs/00_overview.md`
2. `docs/01_repo_structure.md`
3. `docs/02_video_editing_task.md`
4. `docs/03_online_analytics_task.md`
5. `docs/04_future_orchestration_note.md`

## What to Build in V1

### A. Video Editing
Implement a pipeline that:
- loads example videos
- loads raw footage
- transcribes the raw footage
- extracts lightweight style features from examples
- creates a simple edit plan
- generates styled subtitles
- renders a final short video

Output artifacts should include:
- rendered video
- transcript JSON
- subtitle file
- style profile
- edit plan
- edit metadata

### B. Online Analytics
Implement a pipeline that:
- loads transcript or transcript JSON
- extracts keywords/themes
- generates title suggestions
- generates hashtag suggestions
- ranks outputs with simple heuristics
- saves structured JSON outputs

Output artifacts should include:
- `title_suggestions.json`
- `hashtag_suggestions.json`
- `analytics_summary.json`

## Implementation Rules
- Use Python 3.11+
- Prefer simple, readable architecture over premature optimization
- Keep functions modular and testable
- Add CLI entrypoints for both subsystems
- Use shared schemas for file contracts
- Keep configuration externalized where reasonable
- Include smoke tests
- Write README files for each subsystem

## Independence Rules
- `video_editing/` cannot import internal logic from `online_analytics/`
- `online_analytics/` cannot import internal logic from `video_editing/`
- Cross-subsystem communication must happen via saved artifacts or shared schemas only

## Suggested Stack
- FFmpeg
- Whisper or faster-whisper
- OpenCV
- Pydantic
- MoviePy optional
- pytest

## Execution Order
1. Create repo structure
2. Create shared schemas and utilities
3. Build `video_editing/` end-to-end first with a smoke test
4. Build `online_analytics/` end-to-end second with a smoke test
5. Document how analytics can consume transcript artifacts from video editing without direct code coupling
6. Do not implement future orchestration

## Deliverables
Create:
- folder structure
- Python modules
- configs
- tests
- README files
- example command usage

## Definition of Done
V1 is done when:
- both subsystems run independently
- both have documented CLI usage
- video editing produces a rendered output and transcript artifacts
- analytics produces title and hashtag suggestions from transcript input
- architecture clearly preserves future orchestration flexibility

## Coding Behavior
When implementing:
- make pragmatic assumptions and document them
- avoid blocking on perfect model quality
- use heuristics where needed for V1
- prioritize a working prototype with clean interfaces
