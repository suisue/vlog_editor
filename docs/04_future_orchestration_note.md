# Future Orchestration Note

## Important future product behavior
In a later version, video editing and online analytics should work in a semi-parallel way.

Target idea:
- the editing pipeline starts first
- during the last 10-20 minutes before release, analytics starts using near-final transcript / cut metadata
- analytics returns title and hashtag suggestions right before publishing

## Architectural implication for V1
Even though orchestration is not implemented now, V1 should be designed so it becomes easy later.

## Design rules to support future orchestration
1. Keep video editing and analytics fully separated today
2. Use file-based contracts and stable schemas
3. Produce intermediate transcript artifacts early in the editing workflow
4. Avoid tight synchronous coupling between the two codebases
5. Keep CLI interfaces deterministic and scriptable

## Future orchestration candidate
Later, add a coordinator service such as:
- `orchestration/`
  - `pipeline_manager.py`
  - `event_bus.py`
  - `release_readiness.py`

Possible future behavior:
- video editing emits transcript-ready event
- analytics consumes transcript-ready event
- analytics emits recommendation-ready event
- publish flow consumes final recommendations

## What not to do in V1
- do not merge both subsystems into one folder
- do not let analytics depend directly on editor internals
- do not hard-code publish workflow timing assumptions into current business logic
