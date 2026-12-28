# Find a voice

The result is `voice.wav`, about 10 seconds of one person, and `voice.txt`, exactly what is said. Every line is cloned from it, so its tone, energy and pace become the tone of the whole narration.

First ask the user, if it is not known: the language, who is speaking (age, gender, personality), the feeling, and whether they have a recording they may use.

## The user has a recording

1. Confirm that the speaker is the user, or that the speaker gave explicit consent. Without it, stop and offer to invent a voice.
2. Cut a clean part of 8 to 12 seconds: one speaker, no music, whole sentences, in the mood of the narration. Make it a WAV: `ffmpeg -ss <start> -t 10 -i <file> -ac 1 -c:a pcm_s16le voice.wav`.
3. Write exactly what is said in `voice.txt`, as heard, without tags.

## Invent one

Without a voice clip, each seed invents another person.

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
