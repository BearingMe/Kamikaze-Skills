---
name: use-crisper-whisper
description: Use when a recording must become text, or needs the time of each word, with CrisperWhisper or Whisper through audio.cpp - transcripts, captions and subtitles (SRT), timing a known script to a narration, checking that generated speech says every word of its script - or when a transcript comes out empty, in the wrong language, or with wrong times.
---

# Use CrisperWhisper

CrisperWhisper writes down what a recording says and when each word is said. The scripts here run it, compare what was heard with a script, and make captions. They also run plain Whisper, which has a free license.

You need the **use-audio-cpp** skill, which installs and runs the models. `<tools>` is the workspace's tools folder. Script paths are relative to this skill's folder.

## Before you start

**1. Choose the model by license.** CrisperWhisper's license is non-commercial, and it covers the transcripts and word times too, not only the model. A video financed by ads counts as commercial. If you don't know whether the result will earn money, ask the user.

| Model | Package | Size | Commercial use | Word starts, as heard |
|---|---|---|---|---|
| Whisper large v3 turbo | `whisper_large_v3_turbo_q8_0` | 0.9 GB | yes, MIT | 0.03 s off, up to 0.3 |
| CrisperWhisper 2.0 large | `crisperwhisper_2_large_q4_k` | 1 GB | no, unless the user bought a license | 0.01 s off |

The errors are typical ones, measured after pauses on 9 Portuguese narration lines. Both heard the words equally well there. Only CrisperWhisper keeps hesitations ("uh") and marks events such as `[laughter]`.

**2. Find or get it.** Run `doctor.py` from the audio.cpp skill with `--family crisperwhisper`. Both models belong to that family. It prints the `--backend` and the models already there. If the one you need is missing, get its package as that skill explains.

## Listen

```bash
uv run scripts/listen.py --dir <tools> --model <model.gguf> --backend <backend> --language pt \
  --script script.txt narration.wav
```

- `--language` is what is spoken, as a short code: `pt`, not `pt-BR`. It is never detected, and a wrong one gives nonsense.
- Leave out `--script` when there is none.
- **To check takes**, give folders of `line_1.wav`, `line_2.wav`... and a script with one block per line: `--script lines.txt takes/7 takes/21`. Tags such as `<|emotion:awe|>` are ignored. Give all the folders at once: the model loads only once.
- It takes WAV only. Convert the rest: `ffmpeg -i in.mp4 -vn -c:a pcm_s16le out.wav`.

Beside each recording it writes `name.txt`, what was heard, and `name.json`, the words with `start` and `end` in seconds. With a script, the JSON has the script's own spelling, and `"sure": false` marks an estimated time: words heard differently, and numbers in digits. Around pauses, times are moved to where the sound starts and stops, so on music or noise they are less exact. Inside a sentence they are as the model heard them.

| Result | Means |
|---|---|
| `OK` | every word was heard |
| `CHECK` | some words were heard differently. Read them: `pra > para` or `3h15 > três e quinze` is only spelling, `casa > causa` may be a mistake in the voice |
| `BAD` | words of the script are missing, or others were added |
| `HEARD` | there was no script to compare with |
| `NO SPEECH` | nothing was heard. Check the file's level before blaming the model |

`OK` is about words only. It says nothing about pronunciation, tone, or how the voice sounds, because the model repairs what it hears. The word that opens a recording is repaired most: a voice that said "penAI" was `OK` as "OpenAI". Only a person can judge those.

## Make captions

Use the JSON of a recording that is `OK`, or `CHECK` with only spelling differences:

```bash
uv run scripts/captions.py narration.json                                # subtitles, up to 42 characters
uv run scripts/captions.py narration.json --max-words 3 --max-chars 20   # short, for vertical video
uv run scripts/captions.py narration.json --write "S R I=SRI" "I had to go=ANA: I had to go"
```

A pause of 0.3 s starts a new caption (`--gap`). It writes an SRT and lists the words with estimated times. Look at those in the video. `--write` changes what is read without touching the times: letters said one by one, numbers, the name of who speaks. `--add "7.1-9.6=[A phone rings]"` puts in what is heard and is not in the words. Repeat both when the captions are made again. Fonts, colours and position are not this skill's concern.

If the recording is cut or changes speed afterwards, listen to the final audio again. Old times don't move with it.

## When it goes wrong

| You see | Do |
|---|---|
| `BAD`, but the words are there | Listen again to that recording alone, or with the other model if its license allows. If it is still missing, ask a person to listen |
| Words, laughter or breaths where nobody speaks | The model invents them over long silences, such as the end of a film. Look at the level there, and cut the silence off before you listen |
| Different words on a second run | Normal for unclear speech. Treat those words as doubtful |
| A cut by word times clips a word, or leaves a gap | Cut on the silence in the audio, not on word times |

## License

- **Whisper large v3 turbo**: [MIT](https://huggingface.co/openai/whisper-large-v3-turbo). Free to use, also in videos that earn money.
- **CrisperWhisper 2.0**: [nyra health Non-Commercial Research License](https://huggingface.co/nyralabs/CrisperWhisper2.0_large/blob/main/LICENSE.md). Not for anything that earns money, ads included, without a commercial license from nyra health. That covers the captions made with it. Published output must be marked as made by a model.

This is a summary. The licenses decide.
