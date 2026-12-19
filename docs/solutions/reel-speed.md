# Why reels take 16–20 seconds, and what didn't help

**Date**: 2026-12-18

## The problem
An Instagram reel takes about 16–20 s from arrival to chart. About 3 s goes to downloading and
about 16 s goes to the AI (Gemini 3.8 Flash through OpenRouter). The `timing:` log line in `app.py`
shows both for every live request.

## The solution / decision
Keep sending the whole video. Each idea below was measured on real reels with the real AI (5–6 runs
per idea on the Seaweed Pasta reel) and dropped:

| Tried | Result |
|---|---|
| 480p instead of 720p | Instagram often offers only one size with sound. YouTube is never downloaded (Gemini opens the link). No change. |
| Small video-only stream plus separate sound | Still 7.7 MB. Same time. |
| Still frames (every 2–3 s, 320–480 px) plus the AAC sound, via PyAV | AI time 11–13 s against 16.6 s, but cutting frames adds about 2 s. Gemini charges about 1,100 tokens per picture whatever its size, so 22,000–31,000 tokens against 6,500. Up to 3x the cost for about 3 s. |
| Gemini 3.5 Flash Lite | Faster, but dropped ingredients and invented a "1 cup pan juices" row. |
| Caption only, when it holds the whole recipe | 2–3x faster, with every amount exact. It lost what only the video shows: heat and pan cues, serving steps, and once a whole second dish. Frank chose completeness over speed. |

## Why it wasn't obvious
The wait isn't about file size or download: it's Google's processing of the video. Shrinking the
upload changes nothing. Single timings vary by ±5 s, so compare medians of several runs.

## Pointers
- `recipe/sources.py` `from_video_link`, `recipe/extract.py` `MODEL`
- `vercel logs --project instant-recipe --environment production --since 30m` and look for `timing:`
