# Vlog Editor

CLI tool that assembles raw footage into vlogs using style templates.

Feed in clips (phone videos, camera footage, photos, screen recordings), pick a template, get a polished vertical video back.

## Setup

```
python3.13 -m venv venv
source venv/bin/activate
pip install -e .
```

Requires `ffmpeg`:
```
brew install ffmpeg
```

## Usage

```bash
# List templates
vlog-editor templates

# Inspect your clips
vlog-editor inspect ./clips/

# Render a vlog
vlog-editor render ./clips/ -t rednote_vlog --title "Tokyo Day 1" -o vlog.mp4

# Quick preview (half resolution)
vlog-editor render ./clips/ -t rednote_vlog --preview

# Dry run (show what would happen)
vlog-editor render ./clips/ --dry-run

# With background music
vlog-editor render ./clips/ --music bgm.mp3 -o vlog.mp4
```

## Templates

| Template | Resolution | Style |
|----------|-----------|-------|
| `rednote_vlog` | 1080x1440 (3:4) | Aesthetic RedNote/Xiaohongshu style — warm colors, crossfades |
| `instagram_reels` | 1080x1920 (9:16) | Fast-paced short-form — quick cuts, punchy contrast. Works for Reels, Shorts, TikTok |

Custom templates: create a `.yaml` file in `templates/` or pass a path with `-t /path/to/template.yaml`.
