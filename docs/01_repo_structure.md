# Repo Structure

## Required layout

```text
project_root/
  CLAUDE.md
  README.md
  pyproject.toml
  .env.example
  docs/
    00_overview.md
    01_repo_structure.md
    02_video_editing_task.md
    03_online_analytics_task.md
    04_future_orchestration_note.md
  shared/
    schemas/
      video_contracts.py
      analytics_contracts.py
    utils/
      io.py
      logging.py
      ffmpeg.py
  video_editing/
    README.md
    config/
      default.yaml
    inputs/
      examples/
      raw_footage/
    outputs/
    src/
      ingest.py
      transcribe.py
      style_extractor.py
      beat_planner.py
      subtitle_styler.py
      editor.py
      render.py
      cli.py
    tests/
  online_analytics/
    README.md
    config/
      default.yaml
    inputs/
    outputs/
    src/
      transcript_loader.py
      keyword_extractor.py
      title_generator.py
      hashtag_generator.py
      ranker.py
      cli.py
    tests/
```

## Folder rules
- `video_editing/` and `online_analytics/` must not import each other's internal modules.
- Shared data contracts belong in `shared/schemas/`.
- Shared generic utilities belong in `shared/utils/`.
- Every subsystem must be runnable on its own.

## Data contracts
Use file-based contracts for V1.

### Video Editing output contract
Suggested JSON artifacts:
- `edit_metadata.json`
- `transcript.json`
- `captions.srt`
- `rendered_video.mp4`

### Online Analytics output contract
Suggested JSON artifacts:
- `title_suggestions.json`
- `hashtag_suggestions.json`
- `analytics_summary.json`

## CLI requirement
Each subsystem should expose a CLI entrypoint.

Examples:
```bash
python -m video_editing.src.cli --examples ./video_editing/inputs/examples --raw ./video_editing/inputs/raw_footage --out ./video_editing/outputs
python -m online_analytics.src.cli --transcript ./video_editing/outputs/transcript.json --out ./online_analytics/outputs
```
