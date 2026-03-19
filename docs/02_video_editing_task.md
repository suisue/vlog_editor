# Video Editing Task

## Objective
Given example short-form videos and raw footage, generate a new short video that follows the example style.

## V1 Functional Requirements
1. Ingest one or more example videos
2. Ingest raw source footage
3. Extract transcript from raw footage
4. Extract style hints from examples
5. Create a basic cut plan
6. Generate subtitles in the learned template style
7. Render final short-form video

## Style dimensions to imitate
V1 should try to approximate:
- subtitle placement
- subtitle casing and punctuation style
- subtitle chunk size
- subtitle timing density
- font family choice placeholder
- font size ratio
- text emphasis rules
- cut frequency / pacing
- intro-hook rhythm
- silence trimming tendency

## Suggested implementation steps

### Step 1: Ingest assets
Implement:
- file discovery for example videos
- file discovery for raw footage
- duration and format checks
- normalize assets to a common frame rate and resolution if needed

### Step 2: Transcription
Implement:
- speech-to-text on raw footage
- word or segment timestamps
- JSON transcript output
- optional SRT output

### Step 3: Style extraction
Implement a lightweight extractor that computes approximate style metadata from examples:
- average clip duration
- average subtitle segment length
- subtitle density per minute
- average words per subtitle line
- whether subtitles are centered or lower-third
- approximate cadence of cuts
- intro hook duration

For V1, this can be heuristic rather than model-heavy.

### Step 4: Edit planning
Build a simple planner that:
- removes dead air
- prioritizes speech-heavy and high-energy regions
- keeps output short, e.g. 20-60 seconds configurable
- creates a sequence of selected intervals

### Step 5: Subtitle styling
Create a subtitle style template object:
- font_name
- font_size
- primary_position
- max_words_per_line
- max_lines
- highlight_keywords
- stroke / shadow
- timing offset

Important: use a configurable default if style extraction is uncertain.

### Step 6: Rendering
Render using FFmpeg or MoviePy:
- cuts applied
- subtitles burned in
- output mp4 generated
- metadata artifacts saved

## Suggested outputs
Inside `video_editing/outputs/`:
- `rendered_video.mp4`
- `transcript.json`
- `captions.srt`
- `style_profile.json`
- `edit_plan.json`
- `edit_metadata.json`

## Non-goals for V1
- frame-perfect style cloning
- complex motion graphics
- automatic B-roll selection
- speaker diarization-driven edits
- face tracking overlays

## Acceptance test
A simple smoke test should verify:
- pipeline runs end to end
- transcript is generated
- style profile is generated
- output video exists
- subtitles are visible in final output
