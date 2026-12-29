# What the numbers of a voice mean

Source: `scripts/voice_delivery.py` of this skill, and the reviews of films made with it, December 2026. The pitch comes from [Praat](https://www.fon.hum.uva.nl/praat/) through parselmouth. `--help` explains each column.

| They say | Look at | Try |
|---|---|---|
| too upbeat, too excited | `pitch` and `move` above the target | a calmer, lower voice clip |
| flat, robotic, reading | `lift` below the target | a more conversational voice clip |
| slow, dragging | `syl/s` below, `silence` above | shorter pauses, a faster clip, then up to 10% more speed at the same pitch |
| choppy, every line sounds like the last one | `silence` above. Short sentences in a row in `--sentences` | join sentences with commas in the script |
| stiff | pauses all of the same length | long after a sentence, short after a comma, very short inside a phrase |
| the mood jumps | the pitch of neighbours in `--sentences` | one emotion for each block, or none |
| "something is off" | everything, against an approved take, then against a real video | the column that is furthest away |
| foreign accent, a wrong word | nothing here measures it | ask the user. A native voice |

- **Compare inside one language.** Each one has its own speed: a target from English dragged in Portuguese.
- **How high a voice sits is the speaker's own.** Match `lift`, `move`, `syl/s` and `silence` with the real videos. Move `pitch` only when the user finds the voice too high or too low.
- **Calm is not flat.** A low `move` with a low `lift` is dull, unless the approved voice is like that: one narrator with a lift of 2 was loved for it.
- **`ending` and `closed` describe, they don't judge.** An approved take can close every sentence. They matter when a question ends low.
- **Music and clips under a voice** hide the pauses and can move the pitch. Numbers from a finished video are a hint. Numbers from the voice alone are a target.
- **Compare whole narrations,** never only the opening: lost words and mood jumps were in the middle.
- Settings are not results. Measure the finished file: effects set to half were only 3 dB softer after the last step had raised them again.

The numbers find the difference. Only the user's ear approves a voice.
