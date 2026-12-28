---
name: "film-profiling"
description: "Use when building or correcting the profile of a channel, creator or video style so new videos can be made like it: 'profile this channel', 'make videos like X', or when a video made from a profile got a review and the profile must learn from it."
---

# Film profiling

A profile is a set of rules that lets someone who never saw the channel make a new video in its style. **Reading the channel only gives a first draft. The profile is proven by making videos with it and correcting it after each review.**

| Step | Make | What it proves | Stop for the user |
|---|---|---|---|
| 1. Analyze | draft profile | nothing yet | show the rules, ask what is wrong |
| 2. Copy one | the same story as one real video, in your own words | the look: pictures, cuts, captions, sound | review |
| 3. Create one | a new theme, no original to lean on | the script and the voice | review |

After each review, do [Learn from the review](#learn-from-the-review). If the user is in a hurry, ask fewer questions, but keep both videos. Say "draft profile" until the video from step 3 is approved.

## 1. Analyze
Ask first, in one go: the language, which videos count (shorts, long ones, a series), what must **not** be copied, and where the profile is saved (unless the workspace already says). Look up the rest yourself.

- **Pick:** the most watched and the least watched, at least 3 of each. What only the good ones do is the useful part. Compare videos of similar age, since old ones had longer to collect views. A small channel: use all of them. No view counts: ask the user which are good.
- **Script:** transcripts. Opening, order of parts, where jokes sit, how it ends, words per video. Leave inserted clips' lines out of the narrator's samples.
- **Story:** write one line on *why the viewer keeps watching* (who it follows, what each event causes). A list of habits without this yields scripts that are a list of facts.
- **Pictures:** look at frames, at least 4 per second on one whole video, then confirm on two more. Scene detection alone misses crossfades, flashes, and characters laid over footage. Note for each shot: what it shows, the word it lands on, moving or still.
- **Cuts and effects:** write *where* each kind happens, not only how often. "A flash at each new part" and "a flash on every cut" are different videos.
- **Captions:** words at a time, font, size, colour, position, when they disappear.
- **Sound:** loudness (ffmpeg `ebur128`), and where a clip speaks instead of the narrator. List the effects you suspect and ask the user to listen.
- **Voice:** `scripts/voice_stats.py` (in this skill's folder) on the audio. Music and clips under the voice hide pauses, so treat a mixed track as a hint. Then measure the delivery with `scripts/voice_delivery.py` on at least 5 videos, and save the range as the target (see [Delivery](#delivery)). "Calm and warm" cannot be checked; numbers can.
- **Mood:** if a tool that labels emotion in audio is available, run it on the same videos. Save the usual mood, the ones the narrator visits, and how much it changes from phrase to phrase. Leave out inserted clips. Compare the new voice with it: a voice stuck in one mood when the narrator varies is a difference to show the user.

Mark each rule **measured**, **guess**, **on trial** (changed after a review, not reviewed again yet) or **approved**. Only the user's review makes a rule approved.

## 2. Copy one
Choose a typical video, not the biggest hit. Keep its facts and order, write new sentences, and find your own pictures and clips. Never clone a real person's voice without that person's permission: use a preset or a voice the user has the rights to.

Before building the video, read its first lines with two or three voices and let the user pick. Save the winner's recipe.

Compare the result with the original, side by side. List every difference before the user has to.

## 3. Create one
Pick a new theme and write it from the profile alone. Before writing, find one real story with a person in it, and study one well-known video for its structure, not its lines. Each gap you had to fill by guessing is a missing rule: note it.

## Learn from the review
1. **Lock what was approved.** Its rules and values stay the same in the next version, even if you see an improvement. Only its timing follows a new voice or script.
2. **Find the cause of what failed by comparing** the rejected version with an approved one: settings first, then measurements. No approved one, or a script on another theme? Compare with the real videos. If a low score comes without a reason and the comparison shows none, ask one question.
3. **Change only that part.** Keep the older version.
4. **Send it for review again.** Until then the new rule is marked "on trial".
5. **Write it into the profile now,** as the rule and its value, not as the story of what happened. Replace the wrong rule instead of adding a second one.

"Use the voice from before" means its exact recipe: engine, model, voice reference, seed, sampling settings and tags. Regenerate one old line first; if it does not match the old file, the recipe is incomplete.

## What a profile must hold
Values and working files carry over to the next video; descriptions do not.

| Part | Save |
|---|---|
| Voice | full recipe, tags as used, words that needed respelling, target pace and pauses, delivery targets for each language, one approved audio file |
| Script | story rule, order of parts, length in words, real samples, limits |
| Pictures | layouts, shot length, what moves, where each kind of cut happens |
| Sound | each effect, where it is allowed, how loud |
| Captions | exact style values |
| Assets | reusable clips, with an index: what each shows and when to use it |
| Code | the render scripts of an approved video, with their tests |

## Narration
```bash
uv run scripts/voice_stats.py approved.wav new.wav            # pace, pauses and pitch side by side
uv run scripts/voice_stats.py take.wav --words 48             # adds words per second
```

- One emotion per block. A new tag on every sentence makes the voice jump.
- Make several takes of each block and choose; one take is a lottery. Check the words by transcribing.
- Speed: a finished take may be sped up by up to 10%, pitch unchanged (`atempo=1.08`), when its `syl/s` is below the target. Rescale the word times with it. If it is still too long after that, cut words.
- Dead air: shorten silences by meaning, short between phrases and longer before a punchline. The same pause everywhere sounds like reading.
- Aim for the approved voice's numbers, with little pitch change between blocks.

## Delivery
How the voice says it, not only how long it takes. Measuring a real person's delivery is fine. Giving their audio to a voice tool is cloning.

```bash
uv run scripts/voice_delivery.py real_1.wav real_2.wav approved.wav new.wav
uv run scripts/voice_delivery.py new.wav --sentences          # where it goes wrong
```

Speed and endings need the word times from a transcription, saved as `new.json` beside `new.wav`. `--help` gives the format and what each column means.

| The user says | Look at | Try |
|---|---|---|
| too upbeat, too excited | `pitch` and `move` above the target | a calmer, lower reference clip |
| flat, robotic, reading | `lift` below the target | a more conversational reference clip |
| slow, dragging | `syl/s` below, `silence` above | shorter pauses, a faster reference clip, then up to 10% more speed |
| choppy, every line sounds like the last | `silence` above; short sentences in a row in `--sentences` | join sentences with commas in the script |
| "something is off" | all of it, against an approved take, then a real video | the column that is furthest away |
| foreign accent, wrong word | nothing here measures it | ask the user; a native voice |

- **Compare inside one language.** Speed changes from language to language, so each one needs its own targets.
- **Pitch height is the speaker's own.** Match `lift`, `move`, `syl/s` and `silence` to the real videos. Move `pitch` only if the user finds the voice too high or too low.
- **Calm is not flat.** Low `move` with low `lift` is dull. Choose the reference clip by both.
- `ending` and `closed` describe a voice, they do not judge it: an approved take can close every sentence. They matter when a question that expects yes or no ends low.
- To set the tone, record a neutral passage in the target language with the tone tags, measure several, and use the best as the reference for a script without tags.

The numbers find the difference. Only the user's ear approves it.

## Common mistakes
| Mistake | Instead |
|---|---|
| Calling the profile ready after the analysis | make both videos first |
| Copying a habit everywhere because it was seen | write where it happens |
| Turning one remark into an absolute rule | write what was said, and where it applies |
| "It sounds better now" | if you cannot hear or watch, say so and give the numbers |
| Fixing the approved parts too | change only what failed |
