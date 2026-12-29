---
name: film-profiling
description: Use when new videos should be made like existing ones - "profile this channel", "make videos like X", "I want this style", "save this film as a profile", a preset or guide for a series - or when a video made from a profile was watched, praised or rejected and the profile must learn from it.
---

# Film profiling

A profile is what all the films of one line have in common, written so that somebody who never saw them can make the next one. The other film skills leave their decisions to somebody else: the profile is where the answers are.

**A profile is a draft until a film on a new theme, made from it alone, is approved.** Watching videos gives rules that look right. Only making a film shows which ones are missing.

## Where to start

| You have | Read |
|---|---|
| videos of a channel, a creator or a series | [prompts/study-videos.md](prompts/study-videos.md) |
| a finished film that the user likes | [prompts/from-a-film.md](prompts/from-a-film.md) |
| a review of a film that was made with a profile | [prompts/learn-from-a-review.md](prompts/learn-from-a-review.md) |
| only wishes | Make one film with the film skills first. Then the second row |

## Needs

- `uv` and FFmpeg. The paths of scripts here are relative to this skill's folder.
- **The folder of the profile.** Does the workspace say how its profiles are laid out? Then its files hold what `guide.md` and `sources.md` hold below, and `decisions.md` and `targets.json` are added at the top. If nobody named a folder, ask.
- **What only the user knows.** Ask it all at once, with your suggestion first, and look up the rest yourself:
  - the language of the new films. It can be another one than in the videos
  - what they love in these videos, and what must never be copied
  - which videos count, if the channel makes more than one kind
  - who speaks in the new films, and what the user can film, record or draw
  - their own themes, and the name of the line

They want no questions, or "do it on your own"? Then choose, mark it `chosen`, and put it under **Open** in the guide.

## What a profile holds

| File | Holds |
|---|---|
| `decisions.md` | one answer for every decision that the film skills ask for |
| `guide.md` | what does not fit in a table: the story, the manner, the look, the sound |
| `sources.md` | the videos: address, date, views, what each one taught, what was left out and why |
| `targets.json` | the usual numbers, to compare each new film with |
| `voice/`, `scripts/`, `assets/` | files that work, not descriptions: an approved voice with its recipe, code that draws the look, clips and fonts with their rights. Each folder has a `README.md` |
| `references/` | sheets and transcripts of the two or three videos nearest to the new films. A look is seen, not read. Only to study: nothing of it goes into a film |
| `example/` | the script, the shots and the sound of an approved film, if there is one |

**`decisions.md`.** `form.py` writes it with every row that the film skills of this workspace ask for:

```bash
uv run scripts/form.py new <profile>/decisions.md --name "<name>"
uv run scripts/form.py check <profile>/decisions.md
```

Two answers in one row, such as a length from the user and a limit from you, become two rows: `Length, target` and `Length, limit`. A row that no skill asks for, such as `Music`, may stay. What a licence forbids is a decision too.

The `From` of each row begins with a mark. In the guide, a paragraph or a list has one, and a line that differs has its own:

| Mark | Means |
|---|---|
| `measured` | counted or seen in the videos. Your own reading, such as "people know this thing", gets `by eye` behind it. Say in how many of those where you looked: `measured, 6 of 7`. A video of which you saw the two ends says nothing about its middle |
| `guess` | you believe it and nothing proves it |
| `user` | they said it about the line. Said about one film: `user, for <film>` |
| `chosen` | you decided it for them |
| `on trial` | changed after a review, and not seen again yet |
| `approved` | the user watched it and said yes, with the date |
| `each film` | asked again for every film |

**`guide.md`** has these parts. Leave one out only if these films have nothing of it, and say so in one line.

```markdown
# Guide: <name>
**Status:** draft | proved by <film>, <date>

## Why people watch
<who or what the viewer follows, and what they wait for, in one line. Then the maker's promise, such as "only hand tools", and the promise of the new line>

## Which stories fit
<the test that a theme must pass, three themes that pass it, one that does not and why>

## How a film goes
<the parts in order, with their usual times. For each: what happens, and what makes the next part necessary>

## How it talks
<rules, each with a real line, word for word. No voice? Then the words on screen, or how it does without>

## Pictures
<what they show, framing, colours and letters as values, what is never shown>

## Movement and cuts
<what moves and how fast. Each kind of change, and where it happens>

## Words on screen and captions
## Sound
<voice, music, effects, silence: which, where, how loud>

## Never
<what these films never do. What belongs to the channel, and what the new films have in its place>

## Open
<questions for the user, each with the answer that counts until they give one. What only they can film, record or draw, and how>
```

**Write a rule so that a stranger can do it:** the value and the place. "A white flash of 0.3 s on the first frame of each new part" is a rule. "Uses flashes" gives a flash on every cut. A number is a range. What these films never do is a rule too: no music, no face, no greeting. **Before you write "always" or "never", look for one exception** in every video.

## Work

**1. Draft.** Follow the prompt from the table above.

**2. Check.** Run `form.py check`, and every command that the profile gives, exactly as it is written there. Then a fresh agent, if you can start one, with [eval/check-profile.md](eval/check-profile.md). It gets the profile, a theme, and one video that you never used, with its numbers, sheets and words in a folder of its own: make them without looking. It gets nothing about how you worked. A profile from the user's own film has no such video: then only its part 1. Each thing it had to guess is a missing rule. Fix those, and say what stays open. If you cannot start an agent, do it yourself and say that it was not independent.

**Stop.** Give the path and a short summary: why people watch, the five rules that matter most, what is a guess, and what you could not judge. You cannot hear: name the seconds of one video where the user should listen. Say "draft", say which three rules are most likely to be wrong, and ask what is. Does the line have a narrator and no voice yet? That comes next.

**3. Remake one.** The same story as one typical video, not the biggest hit, in new sentences and with your own pictures. It proves the look and the sound, because the original is there to compare with. It is a test, not for publishing. Does the user have to film it? Then one part of it is enough.

**4. Make one.** A theme that the line never had. It proves the story and the voice.

Both go through the film skills, from film-brainstorming on, with their stops. The film's `decisions.md` starts as a copy of the profile's, with the profile under `From`. In step 3 the video itself answers the questions of the spec.

Before the user watches either one, compare it with the real videos and list the differences yourself:

```bash
uv run scripts/pictures.py measure film.mp4 --against <profile>/targets.json
uv run scripts/voice_delivery.py narrator.wav --against <profile>/targets.json --as <language>
```

The voice must be the narrator alone. Other people in it change every number: `voice_delivery.py lead.wav --skip 12.5-18,40-44 --out narrator.wav` cuts them out.

Inside the numbers means that it belongs to the line, not that it is good: the weak videos are inside too.

After each review, follow [prompts/learn-from-a-review.md](prompts/learn-from-a-review.md). Is the user in a hurry? Ask less, but keep both films.

## When it goes wrong

| They say, or you see | Usual cause |
|---|---|
| "It is all correct, and boring" or "disconnected" | the guide has the order of the parts, not what makes the next one necessary |
| An effect is far too strong, or too weak | its value was a guess. Measure it in the real videos. After that, the user's taste wins over the channel |
| "It doesn't feel like them", and the pictures are right | movement and sound are missing from the guide: stills where they had footage, silence where they had effects |
| The same trick on every cut | the rule says how often, not where |
| The approved voice cannot be made again | it was described, not saved. The recipe is the clip, engine, model, seed, options and the text as it was given |
| A voice is right in one language and drags in another | targets are for one language only |
| What the best videos have in common does not help | the views were too few or the videos of another age. `pick.py` warns about it |

## Rights

A style can be learned. A voice, a face, a name, a logo, a character, sentences, footage and music belong to somebody. Measuring a voice is fine. Cloning it needs that person's consent. The new films never pretend to be the channel. Transcripts and clips from others stay on this computer.
