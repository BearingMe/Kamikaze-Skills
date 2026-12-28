---
name: next-film-development
description: Use when a video has an approved spec and needs its script - narration, dialogue, words on screen, or the action and sounds of a film without words - or when a script has to be revised, shortened, checked, or has {{ notes }} in it.
---

# Film development

The second stage of a film: from the spec to the script. The script says what is heard, what is read and what happens, in order. How it looks is the next stage's work. It serves any kind of video: `decisions.md` says which track leads, and that track is written first and exactly.

## Needs

- **`spec.md`, approved.** If there is none, use the film-brainstorming skill. If it still waits for approval, ask.
- **`decisions.md`.** Read it whole. Don't ask what it answers.
- **What the workspace gives for this film:** guides, samples of how the narrator talks, earlier scripts. Samples show rhythm and attitude. Never reuse a line from them, unless the narrator is telling this same story.

The user's own edits come first, then the spec, then `decisions.md` and the guides, then this skill.

**A fact in the spec is old, or its sources disagree?** Leave it out of the script and tell the user, with both sources. **A fact that you add** is checked first: find a source, or try it. It goes in the script's notes.

## Decisions

| Decision | Settles |
|---|---|
| Opening | a fixed way these films begin, or free |
| Manner | how the narrator talks, or how the words on screen are written: distance, slang, swearing, how much they react. Real samples say it best |
| Shape | a fixed number or order of parts, or free |
| Ending | a sign-off, a request to the viewer, or nothing |
| Pace | words a minute, or how fast things happen. How much silence, how much music |

Skip what this film cannot have. If one that matters has no answer, ask for all of them at once, each with your suggestion first, and show the chain from step 1 in the same message. If nothing is missing, or the user wants no questions, go on and mark your choices `chosen`.

**Where each answer goes:**

| What | Where |
|---|---|
| How it is made, and the next film could use the same answer. Samples of how the narrator talks too | `decisions.md`, stage `development`. A rule for all their videos: also tell the user that it must go where their other films will find it |
| True only for this film, and the user said it: a new fact, a changed example | `spec.md`, marked `(user, <date>)`. Correct the old line, don't leave both. Tell the user. The spec stays approved |
| Your own choice for this script alone | its `## Notes`, or nowhere |

An answer that changes replaces the old one. Nothing else changes the spec.

## Work

**1. Chain.** Before any final line, write one line per part: what happens. **Each part must follow from the one before with "so" or "but".** If only "and then" fits, it is a list: reorder, cut, or look for the cause in the spec's sources. Use as many parts as the story has turns. The question that keeps people watching opens in the first seconds, and something stays open until the end.

**2. Model.** Only when the chain is still a list: find one well-known film with the same kind of story and the same lead track. Read its transcript with the YouTube skill, or an account of its story if nobody speaks. Take how one event causes the next, never a sentence.

**3. The lead track,** exact and final:

| Lead | Do |
|---|---|
| A voice | write what is said. A real person will read it? Write what their mouth can say, and ask for a few lines of how they talk |
| A recording | the words are already chosen. Transcribe it, split it where the story turns, and change nothing |
| A song | get the file and note the times where it changes. Put the turns there. No file yet? Use the published length and public synced lyrics (lrclib.net) for the times of the verses, and say they are estimates |
| Sounds | place each sound that the story depends on, with its time |
| The picture | write the action as causes and effects. Each part changes something the viewer can see. Play it in your head against a clock: too much at once is the usual fault |

**4. The other tracks,** only where the story fails without them. A `PICTURE` line says what must be seen, not how it is framed, drawn or animated. Something the story turns on is in, such as the wool that a stalk catches on. The colour of the wool is not. A `TEXT` line is anything the viewer must read, also a command typed in a terminal. Words that someone else has yet to write: say whose they are and the most that fits, and don't invent them.

**5. Measure.**

```bash
uv run scripts/measure.py script.md --limit 1:10 --wpm 165
```

It gives the length of each part, and warns about times that don't meet, voice that doesn't fit and words on screen that go by too fast. `--limit` is the longest the film may be: aim for the length in `decisions.md`. Too long? Cut words, never plan to talk faster. The path is relative to this skill's folder. You need `uv`.

165 words a minute is a middle guess. It changes with the language and the narrator: with a recording of them, count words and divide by minutes. If the film only fits at a fast pace (`slowest_wpm_that_fits`), say so when you hand over. For children, older people, or words read out loud to someone, add `--reading 9`.

**6. Check** with a fresh agent, if you can start one. First save a copy without the chain and the notes, in a temporary folder: `measure.py script.md --parts parts.md`. Give the agent `eval/check-script.md`, the path of that copy, the paths of the script, spec and decisions, and the narrator's samples if there are any. Nothing about how you wrote it. Fix what failed, and check again once with another fresh agent. Stop there, and tell the user what you changed after the last check. If you cannot start an agent, answer the same points yourself and say that the check was not independent.

**7. Hand over.** Give the path, the length, the chain in a few lines, your choices, where the script leaves the spec, and every point that still fails. Then stop. **A clean check does not mean it is good:** ask the user to read it aloud. For a film without voice, read the `PICTURE` lines against a clock.

## Words

- Write new sentences. The spec is material, not text to trim.
- One idea per sentence. Say what someone did, not what something "represents".
- Let people in the story speak, in words the spec has.
- A joke or a feeling comes from what happens. Don't announce it or explain it.
- Write numbers in the voice as they are said.
- Nothing after the last turn.
- Cut what gives machine text away: "it's not X, it's Y", groups of three, small rhetorical questions, slogans, tidy conclusions. For English read [english.md](references/english.md), for Portuguese [portuguese.md](references/portuguese.md).

A decision, a sample or the user's own text wins over this list.

## Leaves

`script.md`, beside the spec. Keep the labels as they are: `measure.py` and the next stages read them.

```markdown
# Script: <short name>
**Status:** waiting for approval | approved by <who>, <date>

## Chain
1. <what happens>
2. So <...>
3. But <...>

## 01 <name>
VOICE: <exact words>
PICTURE: <what must be seen for the words to work>

## 02 <name>
VOICE (Ana): <who speaks, when there is more than one>
TEXT: <exact words on screen, shown while the voice above says them>
PAUSE: 2.5 <seconds without voice, and why>

## Notes
- <what the next stage must know and would not guess>
```

When the voice does not lead, give every part its time, and every text as long as it stays:

```markdown
## 01 The plate (0:00-0:08)
SOUND 0:00-0:39: a clock ticking, once a second
SOUND 0:05: first stroke of the bell
TEXT 0:01-0:05: <exact words on screen>
PICTURE 0:00-0:05: <what happens>
PICTURE 0:05-0:08: <what happens next>
```

A line with no label belongs to the label above it. Leave out labels the film doesn't use. A sound that comes back gets its own line each time.

`measure.py script.md --voice speech.txt` saves only the spoken words, one paragraph per part.

## Revisions

- Change only what was asked. The words around it stay as they are.
- `{{ ... }}` in the script is a note from the user. Read the whole file first, resolve each note and remove it.
- A line the user wrote stays, even if the check dislikes it. Say what you see, once, and name the line in the script's notes so that nobody edits it later.
- Measure again. Too long now? Keep what was asked, and offer a cut somewhere else.
- Do step 6 with one agent, once, and tell it which parts are new.
- Set the status back to `waiting for approval`, and say which later files the change makes old.
- Never change the spec to match the script. If the story needs something the spec does not have, ask. If the user wants no questions, stay as close as you can and say it first when you hand over.
