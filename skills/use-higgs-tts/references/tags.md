# Tags

Source: Boson's [PROMPTING.md](https://huggingface.co/bosonai/higgs-tts-3-4b/blob/main/PROMPTING.md) for Higgs TTS 3, read in December 2026. "Seen" are results from real narrations, mostly in Brazilian Portuguese with a few voices: expect other voices to differ.

These 43 are all there is. Any other tag spoils the take or is read aloud.

## At the start of a sentence

| Tag | Values |
|---|---|
| `<\|emotion:...\|>` | `affection` `amusement` `anger` `arousal` (desire) `awe` `bitterness` `confusion` `contemplation` `contentment` `determination` `disgust` `elation` `enthusiasm` `fear` `helplessness` `longing` `pride` `relief` `sadness` `shame` `surprise` |
| `<\|style:...\|>` | `singing` `shouting` `whispering` |
| `<\|prosody:...\|>` | `speed_very_slow` (0.65x) `speed_slow` (0.85x) `speed_fast` (1.2x) `speed_very_fast` (1.4x) `pitch_low` (3 semitones down) `pitch_high` (2.5 up) `expressive_high` `expressive_low` |

They color the sentence that follows, and can be stacked: `<|emotion:pride|><|prosody:expressive_high|>`.

## At the exact spot

| Tag | Values |
|---|---|
| `<\|prosody:...\|>` | `pause` (0.4 to 0.7 s) `long_pause` (0.7 to 1.5 s) |
| `<\|sfx:...\|>` | `cough` Ahem, `laughter` Haha, `crying` Sob, `screaming` Aaah, `burping` Burp, `humming` Hmm, `sigh` Ahh, `sniff` Sff, `sneeze` Achoo |

A sound effect needs its written sound right after it, with no space: `<|sfx:laughter|>Haha, I was not ready.`

## Seen

| Tag | Result |
|---|---|
| `awe`, `longing`, `contemplation` | calm and melancholic. Good for memories and wonder |
| `determination` + `expressive_high` | firm and alive. Good for a turn and for an ending |
| `pride` + `expressive_high` | lifts a line and keeps the same person. Good for a reveal |
| `affection` + `expressive_high` | warm |
| `amusement`, `enthusiasm` | light and quick. They worked in comic narration, one per block |
| `elation` | the most joy, and the most risk: with a low voice, most takes became another person. It worked with a naturally high one |
| `confusion` + `expressive_high` | made a flat question sound like one |
| `speed_fast` | changed the voice in one narration. To shorten a take, cut words first |
| `pitch_low` | a reliable way to calm a voice when making its clip |
| `!` | adds energy, and sometimes jumps in pitch |
| a tag on every sentence | lost whole paragraphs, or a different person in each block |
