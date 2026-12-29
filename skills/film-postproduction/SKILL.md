---
name: film-postproduction
description: Use when the parts of a video are approved and have to become one finished film - joining, sound effects, music, silence, captions or subtitles, loudness, title, description, credits, cover and a copy to share - or when the sound, the captions or the text around a finished film has to change.
---

# Film postproduction

The last stage of a film: from approved parts to files that somebody can watch and share. It adds what lies on top of the pictures and the voice, and what goes around the film. It changes no picture and no word. It answers two questions, and stops after each one:

1. **Does it sound right, and can the captions be read?** One stretch of the film, finished.
2. **Is this the film?** All of it, with everything that goes along.

It serves any kind of video. What it sounds like and how captions look comes from `decisions.md` and the user, never from this skill.

## Needs

- **`parts.md`, approved,** with `parts/`, `times.json`, and `lead.wav` and `lead.json` if the film follows a track. If a part is missing, stop and say which.
- **`script.md`, `shots.md`, `assets.md`, `spec.md` and `decisions.md`.** Read them whole. Don't ask what they answer. `parts.md` says what the last stage left for you.
- **What the workspace gives for this film:** a style of captions, a loudness, the way its descriptions are written.
- `uv`, FFmpeg, and the film-production skill of this workspace.

## Decisions

| Decision | Settles |
|---|---|
| Sound | music or none, effects or none, how far under the voice, and where there must be silence |
| Captions | burned into the picture, a file beside it, or none. Words at a time, letters, colour, place |
| Place | where it will be shown: the loudness, and the limits of the title, the text and the size of the file |
| Goes along | a description, a cover, a copy to share. In which language |

Before you begin, ask only what changes the sound or the captions, if the decisions and the approved sample don't say it. The place and what goes along can wait for the first stop. Give your suggestion first. If the user wants no questions, go on and mark your choices `chosen`. What the user approved, also in a sample, wins over a rule of this skill and over a choice marked `chosen`. An answer that the next film could use goes in `decisions.md`, stage `postproduction`.

## Part 1: the sound

Write `sound.md`: one row for each sound, tied to a shot or to a word, never to a second. When a line is recorded again, everything falls in its place.

```markdown
| Sound | From | Until | Level | How |
|---|---|---|---|---|
| m06 | start | 05.6 +0.3 | -26, alone -18 | loop, fade 1.2 0.2 |
| m03 | 05.2 "types" | | -11 | |
| assets/clip.mp4 | 04.6 | 04.6 end | -20 | @ 9, fade 0.3 0.3 |
```

```bash
uv run scripts/mix.py --sound sound.md --times times.json --lead lead.wav --words lead.json --assets assets.md --out sound.wav
```

The paths are relative to this skill's folder. `--help` explains every column. Level is in dB beside the voice, whatever the level of the file. It prints where each sound fell, when it strikes and how loud it is beside the voice then, the silences and the warnings. Compare them with the plan. Look first at the strikes near 0 dB on a word that matters, such as the end of a joke.

- **A sound that strikes,** such as a stamp or a click, is late if its file starts on the word. Write `on hit` in `How`: then the strike falls there. A whoosh, or a sound of something still falling, starts on the word.
- **The lead track stays on top.** Start a bed or music at -20 or lower while somebody speaks, and an effect at -12. When a clip speaks alone, 0.
- **Music must not touch the effects.** Take a piece with soft attacks and little above 2 kHz. If something in the film sounds all the time on one note, such as a hum, tune the music to that note, or both sound wrong. Stop it where the story goes silent, and let a swell of it end there. Then mix once without it, and compare each effect in both.
- **Fewer is better.** A sound is there because something on the screen makes it, or because the story turns. A real recording sounds better than a synthetic one.
- **Silence is a sound too.** It only works if something was heard before it. Leave it where the script asks for it. Something on the screen must cause it, such as a machine that stops. Anywhere else a sudden silence sounds like a mistake: let the bed fade over several seconds, and never while a word is still ending.
- **You can't hear it.** Write the finished mix down with a speech-to-text skill: a word that is lost there is covered by a sound. A sentence that nobody wrote, where only a hum or music plays, is usually invented by the model: measure the lead track there. The rest needs a person.

## Part 2: the captions

An approved sample may already have its own captions, for example with one word at a time in colour, and a script that draws them. Then that look and that script are the captions in the picture, and the subtitle file goes beside the film.

- **The words are those of the script, written as people read them:** "SRI", not "S R I". The times are those of `lead.json`. The captions script of the speech-to-text skill makes the file from it, and changes the spelling without touching the times.
- **Who speaks,** if it is not always the same person, stands before the words.
- **What is heard and is not in `lead.json`** needs its own caption: a voice inside a clip, and a sound or a silence that tells something, such as `[A phone rings]`.
- **In the picture, each one starts and ends with its shot,** on the same frame, unless the sentence goes on over the cut. Break it where the voice breathes, and not after a small word such as "the" or "of", unless one word alone would be left.
- **Keep them off** faces, names, labels and any `TEXT`. `parts.md` says where they would cover something. If the screen already says the same words, leave the caption out there.
- Look at **one frame** before you burn anything: the longest caption, over the brightest picture.

## Part 3: one stretch

Write the commands of the whole film in `make/finish.sh`, so that a correction is one command. The loudness of a film can only be set on all of it, so make all of it, and cut the stretch out:

1. The mix, then the captions.
2. **Join** the parts in order, with the mix as the only sound. Parts from one program and with the same settings can be joined without encoding again. Count the frames: they must be the last `end` of `times.json` × fps.
3. **Burn** the captions, if there are any, in the same encode as the join.
4. **Loudness, once, and last.** Measure the file itself afterwards, not the numbers you asked for. If peaks had to be held back by more than 5 or 6 dB, one word or one sound is far louder than the rest. Find it, lower it where it comes from, and do it again.

Cut out 15 to 30 seconds with the most sounds, a silence or the longest pause, and the longest caption. Look at a frame of every caption in it, and at the frame where each sound strikes.

**Stop.** Give the path of the stretch. Ask them to listen, on a phone too: is it right, or is a sound too loud, too soft, or too much? With it, ask where the film will be shown and what goes along, and say now what has no open licence, before they plan to publish it. If the user wants no questions, go on.

## Part 4: the film

Change what they said, run `make/finish.sh` again, and look at the finished file, not at what it was made from: the first, the middle and the last frame of every shot, with the captions. Compare every black or silent moment with the plan.

**This is the first time that picture and sound are together.** Where somebody is seen speaking, check the lips with the `lips.py` of the film-production skill, and look at the frame of every effect. An approved part that is wrong goes back to that stage: say what is wrong with it, and don't repair it here in silence.

## Part 5: what goes along

- **Title and description** in the language and the manner of the film. The first line says what it is, because the rest is folded away. No claim that the film does not make.
- **Don't give it away.** What the film keeps for later is not in the title, the first lines, the cover or the name of the file. The spec says what that is.
- **Credits,** from the script, not from memory:

```bash
uv run scripts/credits.py --assets assets.md --times times.json --sound sound.md
uv run scripts/credits.py --assets assets.md --times times.json --sound sound.md --text final/description.txt --limit 5000
```

The first lists who must be named and what has no open licence. The second checks your text: its length, and who is missing. YouTube takes 100 characters in a title and 5,000 in a description, and no `<` or `>`. A short address of the same page saves room. Look up the limits of other places. Add the tools that ask for a credit, such as a voice model, and what a viewer could take for real and is not.
- **The cover:** it says what the film is, also when it is as small as a thumb and nobody reads the title. A film that denies a headline cannot have only the headline on it. Take a frame, or make one from the pictures and the words of the film. No captions on it. A frame saved as JPEG without this changes its colours: `-vf "scale=in_color_matrix=bt709:out_color_matrix=bt601:out_range=pc" -frames:v 1 -q:v 2`.
- **A copy to share,** small enough to send. Put the subtitle file inside it too, unless the captions are already in the picture: they would show twice.

Give the film to a fresh agent with [eval/check-film.md](eval/check-film.md), and fix what is serious.

**Stop.** Give the paths, the length, the loudness, the checks that failed or were not made, and what nobody has judged. Say what has no open licence. Never publish or upload.

## Corrections

| They say | Do |
|---|---|
| a sound is wrong, loud or missing | change its row in `sound.md`, run `make/finish.sh` |
| a caption is wrong | change how it is written, never the script to fit it |
| a picture or the voice is wrong | that part goes back to the film-production skill. Then `make/finish.sh` |

Before you replace a film that they have already watched, keep it under another name, so that both can be compared.

## Leaves

`sound.md`, `make/finish.sh` and `final/`: the film, its copy to share, the subtitles, `title.txt`, `description.txt` and the cover. `sound.wav` can be deleted.
