---
name: next-use-jev-audio
description: Use when the emotion in a voice recording matters - finding abrupt mood jumps in a generated narration, comparing the mood of takes, or mapping which emotions a speaker uses for a voice or channel profile - with Qwen-Audio-Jev or d1-Omni through audio.cpp. Not for words, timing, pronunciation, or deciding whether a voice sounds good.
---

# Use Jev Audio

Jev listens to a voice and gives a probability to each of six emotions: anger, disgust, fear, joy, neutral and sadness. The script here runs it phrase by phrase and marks abrupt changes. It can also run d1-Omni, a weaker model that may be used commercially.

**It gives hints, never verdicts.** A mark is a place for a person to listen. No mark proves nothing.

You need the **use-audio-cpp** skill (it may be named `next-use-audio-cpp`), which installs and runs the models. `<tools>` is the workspace's tools folder. Script paths are relative to this skill's folder.

## Before you start

**1. Choose the model by license.** Jev is for non-commercial use only. Work for a video that earns money, ads included, is commercial. If you don't know, ask the user.

| Model | Package | Size | Commercial use | Right emotion | Real changes marked |
|---|---|---|---|---|---|
| Jev Tiny | `qwen_audio_jev_tiny_gguf_q8_0` | 1.3 GB | no | 84% | 73% |
| d1-Omni 2B | `lfm_d1_omni_2b_q8_0` | 2 GB | yes, below US$ 10 million of revenue a year | 60% | 54% |

Measured on 144 acted English clips, where chance is 17%. Both marked 7% of the pairs that had no change. Jev may have been trained on these clips, so expect less from it elsewhere.

d1 is weak enough that skipping this check is a fair choice for commercial work. Say so to the user when it is the only one allowed.

**2. Find or get it.** Run `doctor.py` from the audio.cpp skill, with `--family qwen_audio_jev` or `--family lfm_d1_omni`. It prints the `--backend` and the models already there. If yours is missing, get its package as that skill explains.

## Run

```bash
uv run scripts/moods.py --dir <tools> --model <model.gguf> --backend <backend> narration.wav
uv run scripts/moods.py --dir <tools> --model <model.gguf> --backend <backend> --lines lines.txt takes/7 takes/21
```

A folder of `line_1.wav`, `line_2.wav`... counts as one narration, in order, so a jump between two lines is marked too. `--lines` shows the text each line should have, not what was said. For a single file, the words appear if a `name.json` with word times lies beside it, as a speech-to-text skill can write.

Use the voice alone, before music and effects.

```text
  line_4 6.8-10.6     sadness  0.93  0.30
  line_5 0.0-5.6      joy      0.75  0.91  JUMP  Mas o céu, nunca parou de chamar.
  average: sadness 0.47, neutral 0.36. Typical change: 0.30. Jumps: 1
```

The columns are the time, the strongest emotion, its probability, and the change from the phrase before, from 0 to 1.

## Catch mood jumps

For each `JUMP`, first check with a speech-to-text skill that the recording says its text: a wrong or broken take also changes the mood. Then run again with `--seconds 3` and `--seconds 5`. A mark that disappears is weak. For the ones that stay, read the text:

- **The story turns at that point**, such as a joke or bad news: leave it.
- **Nothing in the text explains it:** give the user the file and the time to hear. If they agree, record another take, or calm the emotion tag.

Jumps come in pairs: going away from the mood, then back. The odd phrase is the one between them. A narration its author had approved still had 2 marks in 17 phrases, so never discard a take on a mark alone.

## Map a speaker

Run it on at least 3 recordings of the person. Keep the `average`, the `Typical change`, and where the strong emotions fall: opening, jokes, ending. Then run the same model on the voice made to match, and compare.

Compare numbers from one model only. Leave out other people's clips and parts with loud music.

## How to read it

- **`neutral` is its answer when in doubt.** On Portuguese generated speech, Jev heard calm, anger, joy and sadness, but never fear or disgust.
- **A voice cloned from a calm clip reads as neutral** even with emotion tags. Some of those lines were 6 to 12 semitones higher and got no mark. To find those, compare the pitch: `measure.py` of the Higgs skill does it for folders of `line_N.wav`.
- **`sadness` often means low, slow or melancholic.** Loud comedy often reads as `anger` or `disgust`.
- It can't tell deadpan from expressive, a real voice from a generated one, or good from bad. All of these were tested and failed.
- The label of one phrase is fragile: listing the emotions in another order changed 1 answer in 10. Trust patterns over many phrases.
- It names an emotion for music and noise too. Check that the file has speech.

## License

- **Jev**: [CC BY-NC-SA 4.0](https://huggingface.co/FunAudioLLM/Qwen-Audio-3.1-Jev-Tiny/blob/main/LICENSE), non-commercial.
- **d1-Omni**: [LFM Open License v1.0](https://huggingface.co/LiquidAI/d1-Omni-2B/blob/main/LICENSE). Free for commercial use below US$ 10 million of yearly revenue.

This is a summary. The licenses decide.
