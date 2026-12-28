# Recipes

From the [filter documentation](https://ffmpeg.org/ffmpeg-filters.html) and tests with FFmpeg 9.0.1. Replace sizes and rates with the project's. Start each with `ffmpeg -v error -y`.

## Cut

```bash
-ss 5 -to 9 -i in.mp4 -c:v libx264 -crf 17 -c:a aac clip.mp4        # exact, because it is encoded again
-ss 2.5 -i in.mp4 -frames:v 1 -q:v 2 frame.jpg                      # one frame
-sseof -0.1 -i in.mp4 -frames:v 1 -update 1 last.jpg                # the last frame
```

## Build

```bash
# still picture + voice
-loop 1 -framerate 30 -i image.png -i voice.wav -vf "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p" -c:v libx264 -crf 17 -c:a aac -b:a 192k -ar 48000 -shortest out.mp4

# picture shown from 1 s to 4 s over a video, with fades
-i base.mp4 -loop 1 -i asset.png -filter_complex "[1:v]scale=960:-2,format=rgba,fade=t=in:st=1:d=0.4:alpha=1,fade=t=out:st=3.6:d=0.4:alpha=1[o];[0:v][o]overlay=(W-w)/2:(H-h)/2:enable='between(t,1,4)':shortest=1,format=yuv420p[v]" -map "[v]" -map 0:a? -c:v libx264 -crf 17 -c:a copy out.mp4

# crossfade of two blocks with the same size and rate. offset = length of the first - fade
-i a.mp4 -i b.mp4 -filter_complex "[0:v][1:v]xfade=transition=fade:duration=0.5:offset=3.7,format=yuv420p[v];[0:a][1:a]acrossfade=d=0.5[a]" -map "[v]" -map "[a]" -c:v libx264 -crf 17 -c:a aac out.mp4
```

## Horizontal to vertical

```bash
# crop the centre
-vf "crop=ih*9/16:ih,scale=1080:1920,setsar=1,format=yuv420p"
# whole picture over a blurred copy
-filter_complex "[0:v]split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=30:5[bg];[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v]" -map "[v]" -map 0:a?
```

## Sound

```bash
# for speech-to-text
-i in.mp4 -vn -ac 1 -c:a pcm_s16le speech.wav

# music that lowers itself under the voice, and an effect at 2 s
-i bed.wav -i voice.wav -i fx.wav -filter_complex "[1:a]aresample=48000,asplit=2[vo][key];[0:a]aresample=48000[bed];[bed][key]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[low];[2:a]aresample=48000,adelay=2000:all=1[fx];[low][vo][fx]amix=inputs=3:normalize=0:duration=first,alimiter=limit=0.95:level=0[a]" -map "[a]" mix.wav

# picture and sound 6% faster, same pitch. Burn captions in before this
-filter_complex "[0:v]setpts=PTS/1.06[v];[0:a]atempo=1.06[a]" -map "[v]" -map "[a]" -r 30
```

`duration=first` ends the mix with the first input, the music here. Without `normalize=0`, `amix` lowers everything. Set levels with `volume=`, and ask a person to listen.

## Awkward sources

| Source | Do |
|---|---|
| Odd width or height | `scale=trunc(iw/2)*2:trunc(ih/2)*2` |
| No sound | `-map 0:a?`, or add silence: `-f lavfi -i anullsrc=r=48000:cl=stereo ... -shortest` |
| 10-bit picture | `-pix_fmt yuv420p` |
| Thin black edge on a clip | crop it off, then scale back: `crop=1080:1908:0:12,scale=1080:1920,setsar=1` |
| Path with `[` or `]` in Git Bash | write `C:/...`, not `/c/...` |

## Encoding

| Use | Options |
|---|---|
| Final | `-c:v libx264 -preset slow -crf 17` |
| Draft | `-preset veryfast -crf 23` |
| Draft on an AMD card | `-c:v h264_amf -quality quality -rc cqp -qp_i 20 -qp_p 22` |
| Size limit | `-crf 26 -maxrate 3M -bufsize 6M`: about 22 MB for a vertical minute |
