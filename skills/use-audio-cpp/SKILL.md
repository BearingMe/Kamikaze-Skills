---
name: next-use-audio-cpp
description: Use when a local audio model has to be installed, downloaded or run through audio.cpp (audiocpp_cli) - text to speech, transcription, voice cleanup, emotion reading - or made smaller (quantized, q4_k, GGUF), or when audiocpp_cli is missing, crashes, hangs, or runs on the processor instead of the graphics card.
---

# Use audio.cpp

audio.cpp is one local program that runs many audio models. This skill installs it, downloads models, makes smaller versions of them and runs jobs. What to say to a model, and how to judge its output, belongs to that model's own skill.

You need `uv` and the **tools folder**: where this workspace keeps installed tools. If the workspace does not name one, ask. It is `<tools>` below. Script paths are relative to this skill's folder.

## Before you start

```bash
uv run scripts/doctor.py --dir <tools>
```

It prints the program, the `--backend` to use and the models already there. Add `--family <name>` to check that a model family is supported.

If it says `MISSING`:

1. Run `uv run scripts/setup.py --dir <tools>`. It downloads nothing and prints the plan: build, size, license.
2. Show the plan to the user and wait for a yes. If it mentions an NVIDIA card, offer both choices.
3. Run it again with the same options and `--yes`, then run `doctor.py` again.

Don't pick a build from the Releases page by hand: some crash on some processors.

## Get a model

The program comes with a model manager:

```bash
MANAGER="<tools>/audio.cpp/bin/tools/model_manager_v2.py"
MODELS="<tools>/audio.cpp/models"
uv run --no-project python "$MANAGER" list                                  # package id, family, format, precision
uv run --no-project python "$MANAGER" sizes <package-id> --models-root "$MODELS"
uv run --no-project python "$MANAGER" install <package-id> --models-root "$MODELS"
```

The model's own skill names the package. Without one, find the family in the [supported models](https://github.com/0xShug0/audio.cpp/blob/v0.9.9/README.md#supported-models), with its languages and its page. In the output of `sizes`, `state` must be `ok`: the command exits normally even when a package can't be installed.

Before `install`, tell the user the size and the model's license, and wait for a yes. Licenses are per model, and several forbid commercial use: look up the family in [model_licenses.md](https://github.com/0xShug0/audio.cpp/blob/v0.9.9/docs/model_licenses.md).

Always pass `--models-root`, or the model lands in the current folder. Then run `doctor.py` to get its path.

## Make a smaller version

When a model is too big or too slow and no smaller package exists, make one from its largest version, usually `bf16`:

```bash
"<tools>/audio.cpp/bin/audiocpp_gguf" --input <model-bf16.gguf> --output <model-q4_k.gguf> --type q4_k --family <family>
```

It runs on the processor and needs free disk space for both files. Types, from larger to smaller: `q8_0`, `q6_k`, `q5_k`, `q4_k`. Support differs per model, and a model can load and still sound worse or lose words: compare it with the larger one on a real task before relying on it. Verified: `higgs_audio_tts`, `bf16` to `q4_k`, 8.5 GB to 3.3 GB in about a minute.

## Run a job

```bash
uv run scripts/run.py --dir <tools> --timeout 300 -- \
  --task asr --family <family> --backend <backend> \
  --model <model.gguf> --audio in.wav --text-out out.txt
```

Everything after `--` goes to `audiocpp_cli`. Use `run.py` for every job. It waits while another job uses the graphics card, stops a job that hangs, and fails if an output file was not written.

- It waits up to 600 s for another job, on top of `--timeout`. Change that with `--wait`, and give your own command limit room for both.
- Raise `--timeout` for long audio or large models. The first run of a model is slower.
- For many lines or files, use one batch job, not many jobs: the model loads once.
- Options, tasks and batch jobs: [references/options.md](references/options.md).

## Check the result

`OK` means that the job ended and its files exist, not that they are good. Read the text or check the audio as the model's skill says.

## When it goes wrong

| You see | Do |
|---|---|
| Exit code 132 or `0xC000001D`, no message | The build needs a newer processor. Run `setup.py --replace`: it installs one that does not |
| `backend requested but it is not registered` | This build lacks that backend. Use the one `doctor.py` prints |
| Works, but very slowly | It runs on the processor, or another program is using the graphics card. Check `--backend`, and add `--log` to see where the model was loaded |
| `run.py` stopped the job | Run it once more. If it stops again, shorten the input, change the seed, or raise `--timeout` |
| `audiocpp_model_manager` not found | The packages don't include it. Use `model_manager_v2.py` as above |

Outside the tools folder, audio.cpp keeps a few MB in the system's temporary folder (`audiocpp-gguf`), and `run.py` keeps an empty lock file there.

## License

audio.cpp is Apache-2.0. Each model keeps its own license.
