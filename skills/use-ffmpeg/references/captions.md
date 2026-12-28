# Coloured and animated captions

From the [ASS format](https://aegisub.org/docs/latest/ass_tags/), the [ass filter](https://ffmpeg.org/ffmpeg-filters.html#ass) and tests with FFmpeg 9.0.1. For plain captions, `captions_burn.py` with an SRT is enough. Style belongs to the project: the numbers here are examples.

Write an `.ass` file and give it to `captions_burn.py`. Set `PlayResX` and `PlayResY` to the size of the video, so every number is in pixels. Times have two decimals: `0:00:01.50`. Colours are `&HBBGGRR&`, blue first.

- Font size is the height of the line, not of the letters: letters are about 1.33 times smaller. Measure text at `size / 1.33`, or boxes come out too wide.
- Exact place: `{\an5\pos(540,885)}` centres the text on that point.
- Highlight one word: write one event per word, each with the whole caption, and change only the colour of the active word: `{\1c&H408CFF&}word{\1c&HFFFFFF&}`. Then nothing moves.
- Box behind a word: a second event on a lower layer, `{\an5\pos(x,y)\p1\bord14\1c&H2860E8&\3c&H2860E8&}m 0 0 l W 0 W H 0 H{\p0}`. The outline in the same colour rounds the corners.
- Pop in: `{\fscx76\fscy68\alpha&HFF&\t(40,75,\alpha&H00&)\t(40,190,0.45,\fscx100\fscy100)}`. Times are in ms from the start of the event.
- To see one moment of an animation, use `--at`.
- To copy a reference video, extract its frames at its own frame rate and note what each does: words per caption, case, shape, tilt, what appears first, how long it grows.
