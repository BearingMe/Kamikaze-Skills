---
name: use-higgs-tts
description: Use when a text must become speech with Higgs Audio v3 TTS - narration, voiceover, an invented narrator, voice cloning from a clip, emotion, pauses and sound effect tags, in 100+ languages - or when a Higgs take is flat, loses words, runs on, sounds like another person, or fails.
---

# Use Higgs TTS

Higgs Audio v3 TTS acts a text, it does not only read it. Good narration comes from three things: one approved voice clip, one clear intention per line, and choosing among several takes. A single take is a lottery.

**You cannot hear.** Measurements reject bad takes. Only a person can approve a voice or a take, so always end by asking them to listen.

You need the **use-audio-cpp** skill, which installs and runs the model, and a speech-to-text skill to check the words. `<tools>` is the workspace's tools folder. Script paths are relative to this skill's folder.

## Before you start

Run `doctor.py` from the audio.cpp skill with `--family higgs_audio_tts`. It prints the `--backend` and the models already there. If there is no Higgs model, get one with that skill:

| Model | Size | Use |
|---|---|---|
| `q4_k` | 3.3 GB | drafts, trying voices, and finals when the user likes it. Several times faster |
| `bf16`, package `higgs_audio_tts_4b_bf16` | 8.5 GB | finals |
| `q8_0`, package `higgs_audio_tts_4b_q8_0` | between the two | when only one model fits |

There is no `q4_k` package: make it from `bf16`, as the audio.cpp skill explains. Another model gives another take, even with the same seed, so approve the voice and the takes on the model you deliver with.

## Make a narration

**1. Get the voice.** Use the approved clip the workspace or the user gives you. If there is none, follow [prompts/find-a-voice.md](prompts/find-a-voice.md). The voice is a WAV of about 10 seconds with its exact words in a `.txt` of the same name.

**2. Write the lines.** Follow [prompts/write-lines.md](prompts/write-lines.md) to turn the script into `lines.txt`, one block per line. Then:

```bash
uv run scripts/takes.py --lines lines.txt --check
```

Fix every error. Fix each warning or be able to say why it stays. For a narration that will be published, give a fresh subagent [eval/lines.md](eval/lines.md) with the script and the lines, before recording.

**3. Record.** Every line, once per seed, with the same voice:

```bash
uv run scripts/takes.py --dir <tools> --model <higgs.gguf> --backend <backend> \
  --lines lines.txt --voice voice.wav --out takes --seeds 7 21 42 --lead-in "This was some time ago."
```

`--lead-in` is a short sentence in the language of the lines. It is said before each line and cut away later. Without it a take often begins at full voice and loses its first sound: "OpenAI" became "penAI". Choose words that don't begin any line.

**4. Reject the bad takes.** First transcribe them all, with the time of each word, against `takes/lines-with-lead-in.txt`, which `takes.py` wrote. A speech-to-text skill does it. Compare what was said, not the spelling: a transcript may write "2020" for "twenty twenty". Never skip this: a take can drop a whole sentence and still sound finished. Then:

```bash
uv run scripts/cut_lead_in.py takes/7 takes/21 takes/42 --out cut
uv run scripts/measure.py cut/7 cut/21 cut/42 --voice voice.wav --lines lines.txt
```

`cut_lead_in.py` leaves the takes as they are, and moves the times of the words too. `measure.py` marks takes that may be another person, have words missing or added, hold a long silence, stop talking halfway, or lost their first sound. It compares pitch, not identity: two people with the same pitch look alike to it.

**5. Choose.** A line 3 semitones or more from the voice, for no reason in the story, is drifting: record it again with a calmer tag, such as `contemplation`. Start from the seed with the most good lines, so the delivery stays even, and replace only its bad lines with the same line from another seed. Among good takes, prefer a pitch near its neighbours and more `lift`, unless the line should be quiet. Even out the loudness when the takes are joined: `level` shows the difference in dB.

**6. Retake only what needs it.** Put those lines in a new file and record new seeds, or two or three wordings of the tag. After three rounds without a good take, change the words of the line, with the user's approval.

**7. Hand over.** Give the paths, what you rejected and why, and what to listen for: does it sound like one person, does each question sound like one, does the ending land. After approval, keep the voice clip, `lines.txt`, the chosen seed of each line and `recipe.json`. An approved voice described from memory cannot be made again.

## When it goes wrong

| You see | Do |
|---|---|
| Words, or a whole sentence, missing | Try another seed. If every seed does it, split the line. Lists counted aloud ("one, two, three") often end a take early |
| `FIRST SOUND CUT?`, or a name without its beginning | The take has no silence before its first word. Often nothing is missing, but nothing here can prove it: a transcript repairs the first word. Record it with `--lead-in` |
| `max_tokens` reached, or the take stops talking and goes on in silence | Is there a `long_pause` in the line? Take it out, and make that pause when the takes are joined: with one invented voice, on `q4_k`, it failed in 5 of 6 takes, and without it the lines were right. Another voice, on `bf16`, had no trouble with it. If there is none, try another seed: a line with `...` in the middle failed with some seeds, with and without a tag. On a short line, look for a tag that does not exist. Don't raise the limit first |
| Another person speaks | Remove or change the emotion tag. `elation` and the `speed_*` tags are frequent causes |
| Each block sounds like a different person | Too many tags. Use one emotion per line at most, or none and let the voice clip carry the tone |
| A question falls flat | Change its emotion tag and keep the words: `confusion` with `expressive_high` worked where `enthusiasm` did not |
| "It sounds like a machine" | Three causes, often together. The voice was invented: clone a real one that was released for it, see [find-a-voice](prompts/find-a-voice.md). Every sentence was recorded alone: record whole paragraphs in one take, and change only the pauses. The voice is dry, with digital silence around it: `scripts/room.py` puts it in a small quiet room |
| Everything is calm but dull | The voice clip is flat. Make a livelier one: the takes copy it |
| Everything reads as sad in an emotion reader | Not a fault by itself: a calm, low voice often does. Ask the person |
| A name or an acronym is mispronounced | First hear or transcribe it as it is written: "OpenAI" was right in every take, and "Open A I" was read as two sentences. If it is wrong, respell it in `lines.txt` only: "Switch Two". Captions keep the real spelling |
| Repetition in cloned batches | Add `-- --session-option higgs_audio_tts.reference_prefill_mode=exact` to `takes.py`. If it stays, `full` |

More: [references/tags.md](references/tags.md) (all 43 tags and how they behaved) and [references/options.md](references/options.md) (temperature, seeds, limits).

## License and consent

- **Videos, podcasts and posts are free to publish and monetize** on channels the user owns or controls, if they credit Boson AI's Higgs Audio in the audio or prominently in the description, not buried in the credits. Give the user this line: *This audio was created with Boson AI's Higgs Audio — https://www.boson.ai/higgs-audio*
- An app, an API or a product that includes Higgs needs a commercial license from Boson.
- **Clone a real person only with their explicit, verifiable consent.** Ask before you use any recording of a person as the voice. An invented voice needs none.
- Say that the voice is synthetic where the law requires it or people would be misled.

This is a summary. The [license](https://huggingface.co/bosonai/higgs-tts-3-4b/blob/main/LICENSE) decides.
