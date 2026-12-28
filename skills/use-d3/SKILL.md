---
name: use-d3
description: Use when a task needs fast local structured decisions, classifications, yes/no checks, ratings, or image/frame triage with the d3 decision model through Ollama (/v1/systemone) - ranking assets, checking rendered frames or keyframes, classifying text lines, or batch-scoring options. Not for prose generation, native video streams, audio analysis, or bounding boxes.
---

# Use d3

`d3` is a family of local multimodal **decision models** run through Ollama (`d3:2b`, `d3:4b`, `d3:9b`, `d3:27b`). Instead of generating text, it reads text/state and optional still images and returns calibrated probabilities for typed questions via `/v1/systemone`.

**It gives hints, never verdicts.** Use its probabilities to rank candidates or flag items for human review—never silently discard work on a score alone.

Script paths are relative to this skill's folder. `scripts/decide.py` uses only the Python standard library.

## Before you start

1. Check Ollama and the model:

```bash
ollama --version
ollama list
ollama pull d3:4b   # default balanced size; use d3:2b for lower memory/faster calls
```

2. Ollama must be running (default: `http://localhost:11434`). Override with `--host` or `OLLAMA_HOST`.

## Run

Pass a JSON questions file (or inline JSON) plus optional text state and images:

```bash
python scripts/decide.py --model d3:4b --state "Opening hook: 'Why is this game 250 GB?'" --questions questions.json
python scripts/decide.py --model d3:4b --state "Rendered vertical frame." --images frame.jpg --questions qa.json
python scripts/decide.py --model d3:4b --state "Four keyframes sampled from a 10s clip." --images f1.jpg f2.jpg f3.jpg f4.jpg --questions clip_qa.json
python scripts/decide.py --model d3:4b --request request.json
```

Useful flags:
- `--timeout 120` — HTTP timeout in seconds (cold loads take longer than warm calls).
- `--compact` — print one-line summary per question instead of full JSON.
- `--output result.json` — save the full JSON response to a file.

## Question schema (`/v1/systemone`)

Only **three** question types are valid:

| Type | Required fields | Output |
|---|---|---|
| `choice` | `instructions`, `criteria` (object of `label: description`) | `choice`, `probabilities` (per label), `confidence` |
| `noul` | `instructions` (yes/no proposition) | `noul` (probability 0.0–1.0 that the answer is yes) |
| `score` | `instructions`, `criteria` (array of 2–10 ordered level strings) | `score` (expected value on **0-based** index), `legend`, `probabilities`, `confidence` |

Example `questions.json`:

```json
{
  "visual_type": {
    "type": "choice",
    "instructions": "Best visual type for this narration line",
    "criteria": {
      "meme": "Humorous reaction meme or GIF",
      "photo": "Generic still photo",
      "footage": "Actual screen recording or video footage",
      "diagram": "Animated chart or comparison graphic"
    }
  },
  "has_hook": {
    "type": "noul",
    "instructions": "Is this line a strong opening hook?"
  },
  "clarity": {
    "type": "score",
    "instructions": "Rate clarity from 1 (weak) to 5 (strong).",
    "criteria": ["1", "2", "3", "4", "5"]
  }
}
```

## Video inputs (workaround)

Ollama does **not** accept raw video files (`.mp4`, `.mov`, `.webm`). Extract evenly spaced keyframes with FFmpeg and pass them with `--images`:

```bash
ffmpeg -y -v error -i clip.mp4 -vf "fps=0.5,scale=540:-2" -q:v 3 keyframe_%02d.jpg
python scripts/decide.py --model d3:4b --state "Sequential keyframes sampled at 0.5 fps." --images keyframe_*.jpg --questions clip_qa.json
```

Keep images resized (e.g., `540px` wide) to keep latency and token count low.

## Common mistakes

| Mistake / Error | Cause | Fix |
|---|---|---|
| `400: "type" must be one of: choice, score, noul` | Used `"bool"` or `"yesno"` | Use `"type": "noul"` |
| `400: score criteria must be an array of 2–10 levels` | Used `"levels"` instead of `"criteria"` | Use `"criteria": ["1","2","3","4","5"]` |
| `413: text and schema must not exceed 64 KiB` | Embedded base64 images inside `state` | Put base64 images in the top-level `"images"` array (handled automatically by `scripts/decide.py`) |
| Misreading `score` as 1-based | `legend` maps `"0"` → first label | For `["1","2","3","4","5"]`, a returned `score` of `3.2` means `~4.2/5` (index `0`–`4`) |
| Slow or hanging first call | Model cold load or huge images | Wait on first load, downscale images, or switch to `d3:2b` |

## Limits

- **No prose output** (`output_tokens` is always `0`).
- **No direct video or audio streams** — use keyframes for video and dedicated audio models for speech/emotion.
- **No bounding boxes or timestamps** (`bbox` / `temporal_grounding`). If you need exact spatial coordinates or event timestamps in video, use a grounding-capable decision model instead.
- Check the model's license and terms on [ollama.com/library/d3](https://ollama.com/library/d3) before commercial use.
