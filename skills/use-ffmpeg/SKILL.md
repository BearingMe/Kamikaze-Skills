---
name: next-use-ffmpeg
description: Use when a video or audio file must be checked, looked at, cut, joined, resized, mixed, levelled, captioned, compressed or converted with FFmpeg - contact sheets, joining blocks or voice takes, pauses, loudness (LUFS), burned-in captions, vertical reframing, share copies, thumbnails - or when a render has black or frozen parts, drift, silence, wrong colours or won't play, or when ffmpeg is missing.
---

# Use FFmpeg

FFmpeg does the mechanical work between a script and a finished video. The scripts here cover the jobs that go wrong quietly. For the rest, use `ffmpeg` directly, starting from the recipes.

You need `uv`. `<tools>` is the workspace's tools folder. Script paths are relative to this skill's folder. Size, frame rate, loudness and caption style come from the project. If one is missing, ask.

## Before you start

Run `uv run scripts/doctor.py --dir <tools>`. It accepts an FFmpeg in `<tools>` or on PATH. If FFmpeg is only in `<tools>`, pass `--dir <tools>` to every script and call it by the path `doctor.py` prints.

If it says `MISSING` or `INCOMPLETE`, run `uv run scripts/setup.py --dir <tools>`. It prints a plan and downloads nothing. Show it to the user, wait for a yes, add `--yes`, and run `doctor.py` again.

## The scripts

Each one explains its options with `--help`. `LOOK` in their output means: compare this with the plan, it may be intended.

| Job | Script |
|---|---|
| Join voice takes, set the pauses, keep word times | `audio_join_voice.py takes/line_1.wav takes/line_2.wav --max-pause 0.3 --out voice.wav` |
| Join blocks of video with hard cuts | `video_join_blocks.py b1.mp4 b2.mp4 --size 1080x1920 --fps 30 --out joined.mp4` |
| Burn captions, or preview one frame | `captions_burn.py joined.mp4 captions.srt --out captioned.mp4` |
| Set the final loudness | `audio_loudness.py joined.mp4 --lufs -14 --peak -1.5 --out final.mp4` |
| Measure a file and list its defects | `video_check.py final.mp4 --size 1080x1920 --fps 30 --lufs -14 --peak -1.5` |
| See the frames | `video_sheet.py final.mp4 --out sheet.png` |

- **`audio_join_voice.py`** needs a JSON with word times beside each take, which a speech-to-text skill makes. It only touches silence. It prints every pause as `<take>:<word>`, so change one with `--set 2:7=0.6`. One limit for all pauses sounds stiff: give sentences more room than commas with `--sentence` and `--comma`.
- **`video_join_blocks.py`** accepts blocks of any size, frame rate or sound. It holds the last frame of a block that is still speaking. `--even` levels the blocks, `--gap` separates them, and `--audio` replaces their sound.
- **`captions_burn.py`** takes an SRT and a style in pixels (`--font`, `--size`, `--margin`, `--color`, `--position`), or an ASS with its own style. With `--at 3.5` and a `.png` output it draws one frame. It says when a font was replaced by another.
- **`video_sheet.py`** also takes `--at` with chosen times, and `--around` with cut times, to see each frame at a seam.

## Finish a video

1. **Join** the blocks. If captions come next, use `--crf 12 --preset veryfast`: the file is large, but the second encode loses nothing visible.
2. **Caption**: preview the longest caption with `--at` and show it to the user before the full render. For coloured or animated words, read [references/captions.md](references/captions.md).
3. **Look** at a sheet of the whole video and `--around` every cut it printed. If a caption seems to say something other than its block, tell the user.
4. **Level** the sound, last. Any later cut or mix undoes it.
5. **Check** the final file, not the one before it.
6. **Share copy**, if asked:

```bash
ffmpeg -v error -y -i final.mp4 -vf "scale='if(gt(iw,ih),-2,720)':'if(gt(iw,ih),720,-2)'" -c:v libx264 -crf 24 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart share.mp4
```

Then report the measured numbers, what failed, and what you could not judge. You can't hear the mix or see it move, so ask the user to.

## Your own commands

Recipes for cuts, stills, overlays, reframing, mixing, speed and awkward sources: [references/recipes.md](references/recipes.md).

- Start with `ffmpeg -v error -y` and never write to the input file.
- **Exit code 0 proves nothing.** A cut past the end of the source, or a lossless join of different files, "succeeds" with a broken file. Run `video_check.py` on the result.
- End video filters with `format=yuv420p`, or some players refuse the file.
- Each encode loses quality. Copy the stream that didn't change: `-c:v copy` or `-c:a copy`.

## When it goes wrong

| You see | Do |
|---|---|
| `original_size` error, or `subtitles` can't open the file | The colon of a Windows path splits the filter. Use `captions_burn.py` |
| The sound ends early, or drifts more with each block | The blocks were joined with `-c copy`. Use `video_join_blocks.py` |
| A clip starts early or with a frozen frame | It was cut with `-c copy`. Encode it again |
| `loudnorm` misses the target | It switched to its dynamic mode. Use `audio_loudness.py`, which applies one gain |
| The same sound measures 3 LU apart | One file is mono and the other stereo. The scripts here compare both as stereo |
| Pauses vanished from a voice | `silenceremove` with `stop_periods=-1` deletes them all. Use `audio_join_voice.py` |
| A transparent WebM shows a black box | Put `-c:v libvpx-vp9` before its `-i` |
| No captions, or no text | The build has no libass or freetype. `doctor.py` says `INCOMPLETE` |

## License

FFmpeg with x264 is GPL. That covers the program, not the videos made with it.
