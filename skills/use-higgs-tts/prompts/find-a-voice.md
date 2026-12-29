# Find a voice

The result is `voice.wav`, about 10 seconds of one person, and `voice.txt`, exactly what is said. Every line is cloned from it, so its tone, energy and pace become the tone of the whole narration.

First ask the user, if it is not known: the language, who is speaking (age, gender, personality), the feeling, and whether they have a recording they may use.

## The user has a recording

1. Confirm that the speaker is the user, or that the speaker gave explicit consent. Without it, stop and offer to invent a voice.
2. Cut a clean part of 8 to 12 seconds: one speaker, no music, whole sentences, in the mood of the narration. Make it a WAV: `ffmpeg -ss <start> -t 10 -i <file> -ac 1 -c:a pcm_s16le voice.wav`.
3. Write exactly what is said in `voice.txt`, as heard, without tags.

## Take a real one that was released for it

The most natural narrator is cloned from a real person who recorded for this purpose. An invented voice can pass every measurement and still sound like a machine to a listener.

1. Look for recordings made or donated for speech synthesis, with a written licence. [kyutai/tts-voices](https://huggingface.co/kyutai/tts-voices) collects several sets: its README says who recorded each, why, and the licence. Some are CC0 or CC BY. Expresso and EARS are for non-commercial use only: if the film may earn money, leave them out. A voice taken from a video, a film or an audiobook is not released for this, whatever the site says.
2. Choose by **how** they speak, not only by who: a calm reading, somebody who guides a meditation, a story told to a child. The file names say it. Take four or five.
3. Trim each to 8 to 12 seconds of whole sentences and write its exact words. A little noise in the clip comes back in every take.
4. Record the same 30 seconds of the real script with each, its first and its last lines, on the model you will deliver with. Give them to the user with a letter each, and say which one you would hear first and why. They choose by ear.
5. Keep the name, the licence and the address of the recording for the credits.

## Invent one

Without a voice clip, each seed invents another person. Good for characters, short films, or when no real voice fits.

1. Write one line of about 10 seconds, in the language of the narration and in its mood. Make it conversational: a neutral text gives a flat voice. Use at most one emotion tag, plus `pitch_low` or `pitch_high` if the user asked for a low or high voice.
2. Record it with 6 to 8 seeds, on the model you will deliver with:

   ```bash
   uv run scripts/takes.py --dir <tools> --model <higgs.gguf> --backend <backend> --lines voice-line.txt --out voices --seeds 10 20 30 40 50 60 70 80
   uv run scripts/measure.py voices/*/line_1.wav --lines voice-line.txt
   ```

   Ignore `ANOTHER VOICE?` here: they are all different people.
3. Drop the ones with wrong words, long silences or the wrong pitch. As a rough guide, adult men sit near 85 to 155 Hz and women near 165 to 255 Hz. Lively voices sit higher. Among the rest, prefer some `lift`.
4. Ask the user to listen to the best three and choose. If nobody can listen now, choose one, say that you did, and mark it as not approved.
5. Copy the winner to `voice.wav` and its words, without tags, to `voice.txt`.

Keep the file. The same seed with another text gives another person, so the voice cannot be described and made again.

## Change the mood of a voice

When the voice is right and its mood is not, let it make its own new clip: record one conversational line in the wanted mood, with tags, using the current clip as `--voice`. The best take becomes the new `voice.wav`. Then write the narration with few tags or none.

A clip can speak another language than the narration, but its calm or its energy may not carry over. For a long work, make one clip per language.
