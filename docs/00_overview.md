# Vlog Editor Prototype V1 Overview

## Goal
Build a first prototype with two independent parts:

1. **Video Editing**
   - Input: example short videos + raw footage
   - Output: a short video that imitates the example style as closely as possible in subtitle style, font, pacing, flow, and editing rhythm

2. **Online Analytics**
   - Input: transcript, optional platform metadata, optional topic keywords
   - Output: suggested titles and hashtags for release

## Product Principle
In V1, these two parts must remain **independent tasks** with separate folders, separate logic, and separate interfaces.

## Why this split matters
This makes it easier to:
- build faster
- test each subsystem independently
- swap models/tools later
- prepare for future semi-parallel orchestration near publish time

## V1 Scope
### Included
- Style-reference-based short video generation pipeline
- Subtitle generation and style templating
- Basic title suggestion
- Basic hashtag suggestion
- Separate module boundaries for future orchestration

### Not included
- Real-time collaboration
- Full production-grade rendering farm
- Social platform publishing
- Fully automated publish-time orchestration
- Joint optimization between editing and analytics during render

## Recommended Stack
- Python 3.11+
- FFmpeg for cutting/rendering
- OpenAI Whisper or faster-whisper for transcription
- MoviePy or direct FFmpeg graph usage for assembly
- OpenCV for lightweight shot analysis
- Pydantic for schemas
- FastAPI optional for later service exposure

## Success Criteria
- Can process 1 example style pack and 1 raw footage set
- Can output one short-form edited video
- Can output 5-10 title suggestions and 15-30 hashtag suggestions
- Can run video editing and analytics independently from CLI
