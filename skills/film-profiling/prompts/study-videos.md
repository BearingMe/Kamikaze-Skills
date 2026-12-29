# Study videos

The result is the draft of the profile, from videos that somebody else made. Work in a temporary folder, and put only what the next films need into the profile.

## 1. Choose

```bash
uv run scripts/pick.py list.json --count 4
```

`list.json` is what the YouTube skill prints for the channel. Lists of shorts have no views: add `--details`, which reads every video, and a `--limit` that reaches back more than a month. `pick.py` compares each video with its neighbours in time and names the best, the worst and the usual ones. It does not know adverts, or another kind of video among them: replace those.

- **First the age.** Titles, lengths and covers of each year show whether the channel changed. Follow the newest age, unless an older one fits the user's themes better, and say which. Choose the videos from it, and one or two from another age to see what stayed.
- **Put one usual video aside** for the check, before you see anything of it. It must be of the same kind and age. Write its address in `sources.md`.
- A small channel: use all but one. No views, or a warning from `pick.py`: ask the user which are good, or learn the look only, and say so.

## 2. Read

Get the words of all of them, in the language they speak: say which, or you may get a translation. Get the top comments of the best, too, and what people replay, if the site tells. Transcripts show how a film goes. **Comments show why people stay:** what they quote, what they thank for, what they ask for.

- For each video, one line for each part: what happens, and whether it follows with "so", "but" or only "and then".
- The first sentence of each, side by side. The last one too.
- Count words, and words a minute. Mark the lines of inserted clips: they are not the narrator.
- Nobody speaks? Then the captions that the maker wrote are the script. None? Then the descriptions, the text on the screen and the order of the actions.

## 3. Measure

```bash
uv run scripts/pictures.py measure videos/*.mp4 --save <profile>/targets.json
uv run scripts/voice_delivery.py videos/*.mp4 --save <profile>/targets.json --as en
```

480p is enough, about 4 MB a minute: add it up before you download. For `--save`, take only the usual and the best ones of the age that you follow: the range is what a new film should hit. `--without` leaves out what says nothing here: the lengths of shots if the camera flies and never cuts, silence and endings if music plays under the voice.

`voice_delivery.py` gives speed and endings only with the word times beside each file, as `name.json`, which a speech-to-text skill writes. Do it for three to five videos. Clips with other voices go out first, with `--skip`. The columns are explained by `--help`, and what to do with them in [references/voice-numbers.md](../references/voice-numbers.md). If the workspace has a skill that reads emotion, map the narrator with it.

Nobody speaks? Leave the voice out.

**You cannot hear, but you can measure.** In FFmpeg's `showspectrumpic`, music is a ladder of level lines, and a place has none. A voice sits in the middle of a stereo sound: left minus right, `pan=mono|c0=0.5*c0-0.5*c1`, leaves most of the music and the effects, with their seconds and levels.

## 4. See

```bash
uv run scripts/pictures.py shots a.mp4 --out sheets --one               # one picture for each shot: the whole video on a sheet or two
uv run scripts/pictures.py shots a.mp4 --out sheets --words a.json      # every shot: first, middle, last frame, and what is said
uv run scripts/pictures.py dense a.mp4 --out sheets --start 0 --end 8   # four pictures a second
```

- **One picture each:** every video, whole. Here you see the parts, the kinds of shot and how many of each, the places that come back, and the shots of more than 10 s, in red. Count here, and look for exceptions here.
- **Shots:** two or three videos, to see what happens inside. For each kind of shot: what it shows, on which word it comes, what moves. Long films: the first two minutes, two in the middle, the last one.
- **Dense:** a video under a minute whole, with `--rate 5`, and two more like it. Of a longer one, the opening, one change of each kind, and the ending. Flashes, wipes, zooms and things that pop up fall between the frames of any other sheet.
- **One frame of each kind at full size,** to read colours, letters and distances as values. For words on the screen: the font, their height and place in % of the picture, how many at a time, and how long.
- Say **where** each habit happens. Seen in one video only? Then it belongs to that video, until a second one has it.

## 5. Compare

What do the best have that the worst have not? Look first at the theme and the first seconds, then at the story, and at the look last. One or two answers are plenty. If there is none, write that there is none.

## 6. Write

`sources.md` and `guide.md` first, as the skill says. Then `form.py new`, and `decisions.md` from the guide: the same rule in both has the same value and the same count. Then:

- **The model.** Put the sheets of the two or three videos nearest to the new films into `references/`: `--one` of each, one `dense`, and one frame of each kind of shot. The guide says what to look at.
- **What you could not hear:** effects, music, whether the voice is charming. Write what you suspect as `guess`, with the seconds where the user can listen.
- **What the user cannot do like them,** such as 3D animation or a jungle: say what takes its place, marked `chosen`. Has nobody made it yet? Say so, and what a small test must show to pass. Say also what only the user can do, such as filming their own hands, and what to ask them for.
- **A voice for the new films comes last,** when the user has seen the draft: it takes the longest, and only an ear can choose it. Until then the profile holds its numbers. The speech skill finds two or three that come near them and may be used. Until the user has picked one, it is `chosen`.
