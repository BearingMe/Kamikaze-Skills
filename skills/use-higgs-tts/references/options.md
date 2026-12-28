# Options

Source: [higgs_audio_tts.md](https://github.com/0xShug0/audio.cpp/blob/v0.9.9/docs/models/higgs_audio_tts.md) of audio.cpp 0.9.9. Give them to `takes.py` after `--`.

| Option | Default | Use |
|---|---|---|
| `--temperature` | 0.8 | 0.6 to 0.7 is steadier, with fewer mood swings. Higher varies more |
| `--top-k`, `--top-p` | 30, 0.8 | leave them: a wider choice ends takes early more often |
| `--max-tokens` | set by `takes.py` | 25 tokens are one second of sound. `takes.py` sets a limit from the longest line, so that a runaway take stops early |
| `--request-option allow_incomplete_generation=true` | off | keeps a take that reached the limit. It may be cut or noisy |
| `--request-option filter_nan_logits=true` | off | for errors about NaN or infinity |
| `--session-option higgs_audio_tts.reference_prefill_mode=exact` | `auto` | for repetition or long silences in cloned batches. `full` is stronger and slower |

- **Same everything, same take.** The same model, text, voice, seed and options give the same file. Change one and it is a new take.
- **Leave gaps between seeds** (10, 20, 30). `takes.py` lets a take that reaches the limit try once more, and that second try uses the next seed: if seed 2 runs on, it gives the same file as seed 3.
- **Output** is a 24 kHz WAV.
- **Languages:** the model finds the language in the text. Boson lists 85 as polished, among them English, Portuguese, Spanish, French, German, Chinese and Arabic, and 17 as less polished, among them Icelandic, Irish, Latin, Somali and Welsh.
- **The voice** can be stereo and of any common sample rate, but it must be a WAV.
