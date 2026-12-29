---
name: film-production
description: Use when a video has its script, shots and assets approved and the real thing has to be made - the final voice, the cut of a person's recording, the finished pictures of each part at full size - or when one part, one shot or one line of a film has to be remade or fixed after somebody watched it.
---

# Film production

The fourth stage of a film: from the approved plan to finished parts. Every part is a piece of one timeline, cut to the exact frame, so the next stage joins them without moving anything. It answers three questions, and stops after each one, because each is dearer than the one before:

1. **Is this the track that the film follows?** The final voice, recording or song. Every picture takes its time from it.
2. **Is this how it looks?** One part, the hardest, finished.
3. **Is it all right?** The rest.

It serves any kind of video. How it looks and sounds comes from `decisions.md` and the user, never from this skill.

## Needs

- **`script.md`, `shots.md` and `assets.md`, approved,** with the files in `assets/`. If one waits for approval, ask. If the user approved it in words, write who and when at its top. A `missing` asset that is only `make` is made here, in the approved look. If it must be found or filmed, or it is a `stand-in`, its part waits, and the others go on.
- **`spec.md` and `decisions.md`.** Read both whole. Don't ask what they answer.
- **What the workspace gives for this film:** a guide to the look, scripts that already draw this style, the sample that was approved in `make/`.
- `uv`, FFmpeg, and the skills of the tools that speak and draw.

## Decisions

| Decision | Settles |
|---|---|
| Tools | what draws the pictures, and what speaks |
| Movement | how a picture enters, moves and leaves. How words appear on screen |
| Delivery | what the final voice must keep or avoid: mood, speed, pauses |
| Reviews | who watches, and how much at a time: one part and then all, or part by part |

The sample approved in preproduction already answers most of them. Before the voice is made, ask only what changes the voice. The rest goes with the first stop, with your suggestion first. If the user wants no questions, go on and mark your choices `chosen`. An answer that the next film could use goes in `decisions.md`, stage `production`.

## Part 1: the lead track

**Make no finished picture before this track is approved,** also when they say "go on with what you can". Its times decide the length of every shot. First check again what a note in the script asks for, such as a price or a date: later it costs a new recording.

| Lead | Do |
|---|---|
| A generated voice | the best model, the approved voice, three takes of each line, in whole paragraphs: sentences recorded one by one sound like a machine. Keep the take with the right words, then the one nearest to its neighbours in mood and pitch. Record again only the lines that failed. Then see below |
| A person's recording | see below: keep the last whole reading of every sentence, and cut out the rest |
| A song | the final file. No cuts, unless the script has them |
| Sounds or the picture | the times of the script. There is no track to make: go to the times |

**Pauses** come from the script and the decisions. Without them, start with 0.3 s inside a sentence, 0.45 s after it and 0.6 s between parts. A calm film needs more.

**A generated voice.** Write `plan.txt`: every take in the order of the film, with the silences of the script, and the clips of real people where they speak. Then:

```bash
uv run scripts/narration.py --plan plan.txt --script speech.txt --out lead.wav --tail 12 --room <room script of the speech skill>
```

```text
voice/p01.wav 0
voice/p02.wav 1.6 after sell. 1.4
clip voice/interview.wav 1
```

A number is the silence before that recording. `after sell. 1.4` is the silence after the sentence that ends with "sell." The narrator's other pauses stay as they were spoken, unless you say otherwise: `--sentence 1.1` makes the middle pause between sentences 1.1 s and changes the others in proportion, which was right in a slow documentary, and `--inside 0.3` shortens the longer ones inside a sentence. The script makes narrator and clips equally loud, removes hiss, and cuts no word.

Beside each take it needs its words with their times. `speech.txt` is the text of the script, from the `measure.py --voice` of the film-development skill: it gives the words their spelling and the full stops where sentences end. Read what it prints about them, because a word that was said wrong hides there, and read every `LOOK`. Without `--room` the silences are digital, and are heard as holes unless another sound lies under them. `--help` has the rest, such as last words that go away softly.

**A person's recording.** Write down its words without a script, so that you get what was really said. Then:

```bash
uv run scripts/recording.py find voice.wav --words voice.json --script script.md --out cut.md
uv run scripts/recording.py cut voice.wav --list cut.md --out lead.wav
```

The paths are relative to this skill's folder. `find` looks for every reading of every sentence and writes what should stay. Read all of its `look`: other words, a sentence that nobody said, a long pause that `cut` would make short. If it left out a whole reading, name it at the stop: which of two good ones stays is for a person. Correct the table, then `cut`. It keeps the breaths and fills each silence with the sound of the room, because digital silence is heard as a hole. Clean noise only if it disturbs.

- **They said something else than the script.** Their words stay. If the meaning is the same, correct the script to what they said, tell them, and leave it approved. If a fact changed, ask.
- **A sentence is missing.** Ask for it, and leave a silence as long as it would take. The parts that it does not touch can go on.

**Check every line of a voice,** and look at the numbers, not only at the marks. The speech skills of the workspace have scripts for it:

- **Words:** transcribe a copy of the final track, not only the takes, and compare it with the script. A copy, because the transcript is written beside the file and would replace `lead.json`. Over a long silence, such as after the last word, a recogniser invents words and breaths: end the copy half a second after that word (`narration.py` prints the command), and trust the level it prints for the rest. **The first word of a take is not proved by any transcript:** a recogniser repairs it. "penAI" was written down as "OpenAI", and "One" and "For" without their first sound looked right even in the joined track. If `narration.py` finds no silence before it, listen to it or record that take again with a sentence before it, which is cut away. The speech skill may have a way to do it. Most marks are only spellings, such as 1969 or a name. A real one can hide among the small ones: read them all, and look at how long the word lasts.
- **Mood, pitch and level:** no line may sound like another person beside its neighbours. A narrator and the clip of an interview must be equally loud: measure the LUFS of each piece, and soften sudden loud words in the clip. `narration.py` does both.

**Too long for the limit?** Shorten pauses first. Then say what could go. Never speed up a voice or drop a sentence without asking.

**Leave it as `lead.wav`,** one file as long as the whole film, with nothing but the quiet of the room where nobody speaks and under the credits, and its words in `lead.json`: `[{"word", "start", "end"}]`. They are spelled as in the script, also where the voice was given another spelling to say them right: `--script` does it.

**Then the times.** Run the draft again with this track, with the `draft.py` of the film-preproduction skill, into a new folder. Copy its `times.json` beside the script. Look at its warnings and its sheets: a shot may now be too short to understand, or longer than its clip. Fix that in `shots.md`. Scripts in `make/` that still read the voice or the times of the draft must read these, and a second typed by hand in them is now wrong.

Write `parts.md` now, with what each part waits for. In `assets.md`, the file of something that is drawn inside a part is that part, and its state is `ready`.

**Stop.** Give the paths of `lead.wav` and of the new draft, where they hear it over the pictures. Give its length against the limit, what you checked, and what you replaced. Say that you cannot judge how it sounds: they must listen. Name the two or three places where they should.

## Part 2: one part

Take the hardest part: the most movement, or something that the sample did not show. An easy one proves nothing.

**What belongs in a part:** the pictures, their movement, the `TEXT` of the script, and the labels that name a source. **What does not:** captions, music, effects, the voice, and fades from one part to the next. The next stage adds those on top, and cannot take them off.

- **One program draws every shot of the film,** from `times.json` and `lead.json`. Give it a way to make one part, and a way to show single frames, so that you can look before you render. Keep it in `make/`. Write now what all the shots share, and only the shots of this part. A tool that renders shot by shot is fine too: save each shot under its number, such as `01.2.mp4`, and join them with `parts.py cut`.
- **Everything that happens inside a shot follows a word,** or a part of the shot's length. Never a second typed by hand: when a line is recorded again, it would be wrong. Let the program also print when each thing happens: the next stage puts sounds there.
- **An approved picture or sample settles the look, not the clock.** If something in it must follow a word, draw it again from its original files, the same but for the time.
- **A clip:** find its good seconds before you use it, without a cut or a smeared face, and write them in the program. One with 25 frames a second repeats some in a film with 30: play it 1.2 times faster, unless somebody is seen speaking.
- **What you may change alone:** the framing, the size, another second of the same clip, a colour that your own work spoiled. Say it at the stop. Another picture, other words, or something left out: ask first.
- **Frames:** a shot starts at the frame `round(start × fps)`, counted from the start of the film. Don't add up lengths: the rounding grows.
- **Look at the first, the middle and the last frame of every shot at full size** before you render. The last frame is where a movement cuts off a head or uncovers an edge. A movement that goes too far and comes back does it at its farthest point: look at that one too.
- **Somebody is seen speaking?** Then the picture comes from the same second of the recording as the sound. Don't work it out by hand: `lips.py` finds it, also when pauses were cut, and later compares the finished part.
- **Labels and small words** are read on a phone. Make them as large as the picture allows.
- Pictures show what they claim. Another machine, place or year than the one in the script says so, in letters as easy to read as the claim.

```bash
uv run scripts/parts.py check --times times.json --parts parts --size 1920x1080 --fps 30 --words lead.json --sheets sheets 05
uv run scripts/parts.py strip --times times.json --parts parts --sheets sheets 05.3
uv run scripts/lips.py --lead lead.wav --source assets/interview.mp4 --times times.json --parts parts 05.1 05.4
uv run scripts/parts.py watch --times times.json --parts parts --lead lead.wav --out watch.mp4 05
```

`check` finds a wrong size or length, a single wrong frame, black, and a cut that comes early or late. It draws every shot beside its words. **Look at the sheets:** the script knows nothing about the right picture. `jumps.jpg` shows every sudden change inside a shot. Most are words that appear, or something that scrolls. A head that jumps is a cut that the clip already had: start it later, or end it sooner.

**A shot where things happen step by step** can be right in three frames and wrong between them: a step twice, an answer that never comes, two marks on top of each other. Look at five frames of each second, with `parts.py strip`. `watch` puts the track under the parts.

**Stop.** Give the path of `watch.mp4`, and say that captions, music and effects come later. If the user wants no questions, judge it yourself and go on.

## Part 3: the rest

When the one part is approved, make all the others with the same program, as many at a time as the computer takes. Leave the approved part alone.

1. Run `check` on all the parts, and `lips.py` where somebody speaks. Look at every sheet, at `seams.jpg` and at `jumps.jpg`.
2. If the film gets captions in the picture, lay them over the parts once, in a copy, and look at one frame of each. A signature under a caption is cheap to move now.
3. Give the sheets to a fresh agent with [eval/check-parts.md](eval/check-parts.md). Fix what is serious, and the small faults that need no new picture. Look again yourself at what you changed. List the rest at the stop.
4. Make `watch.mp4` with all the parts.

**Stop.** Give its path, the faults that you fixed, those that you left, and what nobody has judged yet.

## Corrections

Change what was named, and nothing else. Then `check` that part again, with the ones beside it, and make `watch.mp4` again. Stop, unless they already said that it is approved with these changes. What they answered goes in `decisions.md`, an approval in `parts.md`.

| They say | Do |
|---|---|
| a picture is wrong, ugly or hard to read | change that shot, make its part again |
| another picture there | change its row in `assets.md` and in `shots.md` first |
| a line sounds wrong | record that line, put it in the plan, and join the track with `--keep-times <the old lead.json>` and `--length <the old length>`: every sentence starts when it did. Make the times again, and only the parts with a cut inside the new line |
| the voice is wrong, but the rhythm is right | short samples of the same passage first, and they choose by ear. Then join them with `--keep-times <the old lead.json>`: every sentence starts where it did, a faster speaker gives more silence, and the shots keep their length |
| other words, or another order | the script is the user's: revise it with the film-development skill, then as above |

## Leaves

`lead.wav`, `lead.json`, `times.json`, `parts/01.mp4`..., `make/` and `parts.md`, beside the script, with `plan.txt` and the chosen takes, or `cut.md` if a recording was cut. `watch.mp4`, `sheets` and the drafts can be deleted.

```markdown
# Parts: <short name>
**Status:** waiting for approval | approved by <who>, <date>
**Size:** 1920x1080, 30 fps
**Lead track:** lead.wav, 199.1 s

| Part | File | State |
|---|---|---|
| 01 | parts/01.mp4 | waiting for <what>, made, approved, or fix: <the defect> |

## Make again
- <the command for one part, and the one for the lead track>

## For the next stage
- <where silence must stay, sounds that must fall on a picture, what a caption would cover>
```
