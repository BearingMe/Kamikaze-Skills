# audio.cpp options

Source: [usage.md](https://github.com/0xShug0/audio.cpp/blob/v0.9.9/docs/usage.md) and `audiocpp_cli --help`, version 0.9.9. An extract: run `--help` for the rest.

## Every job

| Option | Meaning |
|---|---|
| `--task` | `tts`, `clon` (voice cloning), `asr` (transcribe), `align` (known text to audio), `s2s` (speech to speech, such as cleanup), `cls` (classify), `sep`, `vad`, `diar`, `gen`, `vc` |
| `--family` | the model family. Always give it: without it, every family is tried |
| `--model` | the model file |
| `--backend` | `vulkan`, `cuda`, `metal`, `cpu`. The default is `cpu`, even with a graphics card |
| `--device <n>` | which card, if there are several |
| `--threads <n>` | processor threads, default 4 |
| `--seed <n>` | fixes the random choices. `-1` picks a new one |
| `--metrics` | prints time taken and speed |
| `--log` | prints progress and details |
| `--request-option key=value` | an option only that model has |

## Inputs and outputs

| Option | Meaning |
|---|---|
| `--audio <wav>` | input audio |
| `--text <text>` | input text |
| `--language <code>` | the language, for models that use it. Some take `--request-option language=<code>` instead: see the model's page |
| `--voice-ref <wav>`, `--reference-text <text>` | the voice to clone and what it says |
| `--out <wav>`, `--out-dir <folder>` | output audio, one file or many |
| `--out-format` | `pcm16` (default), `pcm24`, `float32` |
| `--text-out <txt>` | the transcript |
| `--words-out <json>` | the time of each word |

## Batch jobs

One job, one model load. Audio goes to `--out-dir`. Text and word times go to one file per item, named after your output: `--text-out out.txt` writes `out_<item>.txt`. Count the files at the end: `run.py` only checks that there is at least one.

One bad item can stop the whole batch. If it fails, run its items one by one to find which.

| Option | One request per |
|---|---|
| `--batch-text-file <txt>` | line that is not empty |
| `--batch-text-dir <folder>` | `.txt`, `.md` or `.json` file |
| `--batch-audio-dir <folder>` | `.wav` file |
| `--request-sequence <json>` | entry of a list, each with its own options: `id`, `text`, `voice_ref`, `reference_text`, `seed` |
