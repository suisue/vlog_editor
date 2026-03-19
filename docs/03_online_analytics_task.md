# Online Analytics Task

## Objective
Generate publish-ready title and hashtag suggestions from the content of the edited video.

## V1 Inputs
Primary input should be independent from the editing codebase.
Allowed inputs:
- transcript JSON
- optional plain text transcript
- optional topic seed words
- optional platform name, e.g. TikTok, Instagram Reels, YouTube Shorts, Red Note

## V1 Outputs
- title suggestions
- hashtag suggestions
- ranked summary artifact

## Functional Requirements
1. Load transcript or text
2. Extract keywords and themes
3. Generate candidate titles
4. Generate candidate hashtags
5. Rank candidates with simple heuristics
6. Save structured outputs

## Suggested implementation steps

### Step 1: Transcript loading
Implement a loader that accepts:
- transcript JSON from video editing output
- plain txt fallback
- direct string input option later

### Step 2: Keyword extraction
Extract:
- nouns / noun phrases
- repeated themes
- high-signal action words
- emotional hooks
- problem / solution framing terms

This can be heuristic, NLP-based, or LLM-assisted.

### Step 3: Title generation
Generate 5-10 titles using templates such as:
- curiosity hook
- problem-solution
- direct benefit
- surprising insight
- short punchy title

Examples of title styles:
- "I tried X so you don’t have to"
- "The mistake that ruined my Y"
- "How I made X easier in 10 minutes"

### Step 4: Hashtag generation
Generate 15-30 hashtags grouped by type:
- broad category tags
- niche topic tags
- audience tags
- intent tags
- trend-compatible tags if available later

For V1, do not claim real-time trend detection unless trend APIs are actually integrated.

### Step 5: Ranking
Rank titles by heuristics such as:
- clarity
- novelty
- keyword match
- brevity
- hook strength

Rank hashtags by:
- topic relevance
- specificity balance
- diversity
- readability

## Output schema suggestion
### `title_suggestions.json`
```json
{
  "platform": "youtube_shorts",
  "titles": [
    {"text": "...", "score": 0.84, "reason": "clear hook"}
  ]
}
```

### `hashtag_suggestions.json`
```json
{
  "platform": "youtube_shorts",
  "hashtags": [
    {"tag": "#...", "score": 0.79, "bucket": "niche"}
  ]
}
```

## Non-goals for V1
- true real-time social trend mining
- platform API integrations
- auto-posting
- A/B testing in production

## Acceptance test
A smoke test should verify:
- transcript loads
- titles are generated
- hashtags are generated
- ranked JSON outputs are saved
