---
name: next-film-preproduction
description: Use when a video has an approved script and nothing to show yet - to plan its shots, storyboard or animatic, make a cheap draft with a test voice, choose the look, list what must be found, made or filmed, collect images, clips and sounds with their sources and rights, or prepare a shooting list - or when a shot or an asset has to be added or replaced later.
---

# Film preproduction

The third stage of a film: from the script to everything that production needs. It answers two questions, and stops after each one. The first is cheap, the second is not:

1. **Does the film work?** A draft with drawn cards in place of the pictures.
2. **Do we have what it needs?** Every picture, clip and sound, found or planned, with its source.

It serves any kind of video. How it looks comes from `decisions.md` and the user, never from this skill.

## Needs

- **`script.md`, approved.** If there is none, use the film-development skill. If it still waits for approval, ask.
- **`spec.md` and `decisions.md`.** Read both whole. Don't ask what they answer.
- **What the workspace gives for this film:** a guide to the look, clips to reuse, an approved voice, scripts that already draw this style.
- `uv` and FFmpeg.

**First, do what the notes of the script ask to check again.** If a fact fell, tell the user before you make anything. Is a file that `decisions.md` names not there? Ask for it.

## Decisions

| Decision | Settles |
|---|---|
| Look | what the pictures are: footage, photos, drawings, animation, a recorded screen, scenes the user films. Colours and letters. A video or picture the user likes says it best |
| Size | such as 1080x1920, 30 fps, and where the words on screen and the captions sit |
| Rhythm | the longest that one picture may stay |
| Sources | where pictures and sounds may come from, which rights are enough, how many seconds of somebody else's clip, each time or in all, and where credit goes |
| Voice | who speaks: the user, another person, or which generated voice |
| Sound | music, effects, or neither, and who brings them |
| Hands | what the user films, records or draws, with what, and until when |

Skip what this film cannot have. When one that matters has no answer, ask, with your suggestion first:

- **Before the draft,** only what the draft cannot do without, such as the size or the voice. A generated voice that nobody chose is chosen by ear: send two or three samples of ten seconds of the script, and say how long the film would be with each.
- **With the draft,** the rest. The user then has something to look at.

If the user wants no questions, go on and mark your choices `chosen`.

An answer that the next film could use goes in `decisions.md`, stage `preproduction`. What is true only for this film, such as who films and when, goes in the notes of `shots.md`.

## Part 1: the draft

**1. The lead track, cheap.** The film-development skill's `measure.py --voice` writes only the spoken words, for the speech skills.

| Lead | Do |
|---|---|
| A generated voice | one take at the lowest quality, with silence where the script has a `PAUSE`. Check its words, join the lines, shorten pauses that drag, compare the length with the limit, and save the time of each word |
| A person who has not recorded yet | ask for a rough reading on their phone: it gives their real pace. Until it comes, the draft shows the words. A generated voice stands in only if they agreed, and never imitates them |
| A recording | clean it only if it needs it, never cut a word, and save the time of each word |
| A song | the user's file. No file yet? Make the draft with the times of the script, and tell the user to play the song next to it |
| Sounds or the picture | nothing. The draft puts a tone at each `SOUND` |

**2. The shots,** in `shots.md`: one row for each cut. In a long take, one for each thing that happens. The format is under [Leaves](#leaves).

- Start a shot on **words**, not on a time, when there is a voice. The final voice will have another length, and the words keep their place.
- Read each picture beside the words it covers. The wrong person under a name is the easiest mistake to miss.
- Every `PICTURE` line of the script has its shot. The words on screen stay in the script: don't repeat them here. A `TEXT` lasts as long as the `VOICE` line above it. For less, split that line in two: the words don't change, so the script stays approved.
- A picture that returns keeps its id. One recording that serves many shots is one asset, and its seconds are filled in when it exists.
- **Can it be made?** Look for what would stop each picture: light and season, holidays, people who must agree, a prop nobody has, more work than the days left. Look up what you can, such as the hour of sunrise. Try what you can, such as the commands of a recorded screen. Tell the user with the draft, with a way around it.

**3. The assets,** in `assets.md`: one row for each id. `How` is `have` (the user gives it), `find`, `make` (drawn, animated or rendered) or `film` (also a screen or a sound to record). Two are fine, such as `film, make` for a headline captured and then designed. Made from another asset? Say which in `Source`. Something that others depend on, such as a prop or a project to record, comes first, even if it is never seen. What the user must do by hand, such as putting an address online, is a row too.

**4. The draft.** The path is relative to this skill's folder.

```bash
uv run scripts/draft.py --script script.md --shots shots.md --assets assets.md --out draft \
  --audio narration.wav --words narration.json --longest 4
```

`--words` is a list of `{"word", "start", "end"}`, as the speech-to-text skill writes it. Without a recording, leave out both and give the narrator's pace with `--wpm`. `--tones` puts a tone at each `SOUND` over a recording too.

It makes `draft.mp4`, sheets with every shot over its words, and `times.json`, and warns about what does not fit. Look at the sheets, then fix the list, not the video.

**Is the story in the action, without words?** Then a card with text proves nothing. Draw each shot, even with sticks and circles, or make it move with simple shapes, and look for what a viewer would miss: too small, hidden by a hand, too fast. Give the drawings as files, with `stand-in` in `State`.

**Stop.** Give the path of the draft and its length, and say what it is for: the order, the rhythm and the jokes, not the beauty. In the same message:

- what has to be found, made and filmed, and what you doubt. Name each meme, clip or song you have in mind beside its line, so they can swap it before you search
- what takes the user days to get, such as photos, a file or somebody's yes
- one test scene, if they already have a day to film

If the user wants no questions, judge the draft yourself, say so, and go on.

**Changes.** What they chose by name, such as a meme, gets `chosen by the user` in `State`. How it is shown changes only `shots.md`. The words, what happens and the times belong to the script, and go through the revisions of the film-development skill. If the user said exactly what to change, change that line of the script and leave it approved.

## Part 2: the assets

When the draft is approved, read [prompts/get-assets.md](prompts/get-assets.md) and follow it. It covers what to get and from where, a sample in the final look, the draft with the real files, a check by a fresh agent, and a second stop.

If the user already has a day to film, plan it now with [prompts/shooting-list.md](prompts/shooting-list.md), even before the draft is approved.

## Leaves

`shots.md`, `assets.md`, `assets/`, `make/` and, if there is one, the approved voice clip with its words, beside the script. Keep the names of the columns: `draft.py` and the next stages read them. The `draft` folder can be deleted at any time.

```markdown
# Shots: <short name>
**Status:** waiting for approval | approved by <who>, <date>
**Size:** 1080x1920, 30 fps
**Words:** low | top | middle | bottom
**Captions:** none | low | top | middle | bottom

## 01 <name of the part in the script>
| Shot | From | Asset | Picture |
|---|---|---|---|
| 1 | start | a01 | <what is seen, and what moves> |
| 2 | "words of the voice" | a02 @ 12.5 | <...> |

## Notes
- <what production must know and would not guess>
```

- **Words** are the `TEXT` lines, **Captions** what the voice says. Give them different places.
- **From:** `start` of the part, `"words"` when they are said, `end` of the words, `0:12.5` in the film, or `+2` seconds after the shot above.
- **Asset:** `a02 @ 12.5` starts the clip at that second. `a02 + a05` puts a05 over a02. `a02 fit` shows it whole, without cutting its edges. `a02 sound` plays the clip's own sound, and `a02 + m01 sound after 1.5` plays a sound file, here 1.5 seconds into the shot. `a02 text` already has the words of the script in it, so the draft doesn't write them again. `a02 ok` is much longer or shorter than the others on purpose. `-` is black. The draft puts a05 in the middle: where it really goes is said in `Picture`.

```markdown
# Assets: <short name>
**Status:** waiting for approval | approved by <who>, <date>

| Asset | Must show | How | File | Source | Author and rights | State |
|---|---|---|---|---|---|---|
| a01 | <what makes it the right one> | find | assets/a01.mp4 | <page> | <...> | ready, raw, weak: <why>, stand-in, missing, chosen by the user, approved |
| m01 | <music or effect> | find sound | assets/m01.wav | <page> | <...> | ready |
```

Something without a shot has `sound` or `unseen` in `How`.

## Later changes

A new picture means a new row in both files, whoever asks for it, even in the middle of production. Change the row, run the draft again, and show only what changed.
