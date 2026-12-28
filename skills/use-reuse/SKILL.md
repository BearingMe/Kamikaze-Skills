---
name: next-use-reuse
description: Use when a voice recording is noisy and must be cleaned without changing the speaker - fan, wind, hiss, hum, traffic, room echo, clipping, phone or low-quality microphone sound - with NVIDIA RE-USE through audio.cpp, in any language. Not for cutting, pauses, equalizing, loudness, breaths, or separating a voice from music.
---

# Use RE-USE

RE-USE removes noise from a recorded voice and gives back the same recording: same length, sample rate and channels. It only cleans. Cutting, equalizing and loudness are other steps, and they come after it.

You need the **use-audio-cpp** skill (it may be named `next-use-audio-cpp`), which installs and runs the model. `<tools>` is the workspace's tools folder. Script paths are relative to this skill's folder.

## Before you start

Run `doctor.py` from the audio.cpp skill with `--family reuse`. It prints the `--backend`. If `reuse-nemotronlabs-f32.gguf` is not among the models:

1. Run `uv run scripts/get_model.py --dir <tools>`. It downloads nothing and prints the size and the license. Add `--laughter` for the version made to keep laughter.
2. Show that to the user and wait for a yes.
3. Run it again with `--yes`.

**Don't install the `reuse_*` packages of audio.cpp's model manager.** They hold the older RE-USE, `reuse-f32.gguf`, which forbids commercial use. Don't make a smaller version either: its documentation warns that on Vulkan only `f32` gives correct sound.

## Clean

```bash
uv run scripts/clean.py --dir <tools> --backend <backend> --out clean recording.wav another.wav
```

- It takes WAV, 8 to 48 kHz. Convert the rest: `ffmpeg -i in.m4a -vn -c:a pcm_s24le in.wav`.
- Give it the raw recording. Never overwrite that file: the user may want another version later.
- On a graphics card, a mono 48 kHz recording takes about a third of its own length, and stereo twice that. On the processor it takes about 30 times its length.

The model has no strength setting. It decides alone what is noise. To use the laughter version, add `--model <path>/reuse-laughter-f32.gguf`.

## Check the result

The script prints how far the quiet moments are below the voice, before and after. A bigger number is cleaner:

```text
OK    clean/recording.wav  30.0s  quiet moments, below the voice: 26 dB > 61 dB
```

It can't see noise under the words, or a word that was damaged. So:

1. Transcribe the recording and the clean file with a speech-to-text skill, and compare the words. Spelling differences are normal. For each other difference, transcribe that part again: on fast or quiet speech the transcriber also errs on the original.
2. Give the user both files and ask them to listen, above all to **laughter, sighs and quiet asides**. The standard version is reported to remove laughter together with the noise. If it did, clean the raw recording again with the laughter version.

**The noisier the recording, the more it needs this check.** With noise only 8 dB below the voice, the clean file measured perfect, but the transcriber then heard "room" where the speaker said "moon". If nobody can transcribe it, tell the user that the words were not checked.

## How it compares

One noisy Portuguese recording of 87 s, cleaned by four models. Its author listened without knowing which was which:

| Model | Noise below the voice (raw: 14 dB) | Author |
|---|---|---|
| **RE-USE** | 60 dB | the cleanest |
| Sidon | 43 dB | a "cooler" voice, with some noise. It rebuilds the voice, and blurred two quiet lines |
| Voice Isolator | 68 dB | very close to MossFormer2 |
| MossFormer2 SE | 61 dB | very close to Voice Isolator |

No model lost a sentence. This is one voice and one kind of noise.

## License

[OpenMDW 1.1](https://huggingface.co/nvidia/NVIDIA-NemotronLabs-RE-USE/blob/main/LICENSE): free to use, also in videos that earn money. Keep the license file beside the model if you share it. This is a summary. The license decides.
