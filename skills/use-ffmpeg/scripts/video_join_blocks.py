# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Join blocks of video with hard cuts, whatever their size, frame rate or sound. The picture is encoded once.

  video_join_blocks.py block_1.mp4 block_2.mp4 --size 1080x1920 --fps 30 --out joined.mp4
  video_join_blocks.py ... --gap 0.5                                              black and silent between blocks
  video_join_blocks.py ... --filter "subtitles=captions.srt:force_style='...'"    burned in during the same encode

Picture and sound of every block get exactly the same length, so nothing drifts. If a block still speaks after its picture ended,
its last frame is held. Prints where each block starts, and its loudness.
"""
import argparse, math, re, sys
from common import FF, loudness, size, utf8


def main():
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("blocks", nargs="+")
    parser.add_argument("--out", required=True)
    parser.add_argument("--size", required=True, type=size)
    parser.add_argument("--fps", required=True, type=float)
    parser.add_argument("--dir", help="folder where tools are installed")
    parser.add_argument("--fit", choices=("pad", "crop"), default="pad", help="a block of another shape gets black bars, or loses its sides")
    parser.add_argument("--gap", type=float, default=0, help="seconds between blocks")
    parser.add_argument("--filter", help="FFmpeg video filters for the joined picture")
    parser.add_argument("--audio", help="use this sound for the whole video, not the sound of the blocks")
    parser.add_argument("--even", action="store_true", help="bring every block to the loudness of the first one that has sound")
    parser.add_argument("--cut-sound", action="store_true", help="end each block with its picture, even if it is still speaking")
    parser.add_argument("--crf", type=int, default=17, help="lower is better and bigger (default 17, for finals)")
    parser.add_argument("--preset", default="slow", help="veryfast for drafts")
    args = parser.parse_args()
    ff, (width, height) = FF(args.dir), args.size
    fit = ("increase", f"crop={width}:{height}") if args.fit == "crop" else ("decrease", f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2")
    inputs, chains, labels, now, levels = [], [], "", 0.0, []
    gap = round(args.gap * args.fps)
    for i, block in enumerate(args.blocks):
        _, video, audio = ff.probe(block)
        if not video or not video["seconds"]:
            sys.exit(f"ERROR: {block} has no picture, or was cut short")
        frames, notes = max(1, round(video["seconds"] * args.fps)), []
        inputs += ["-i", block]
        extra = audio["seconds"] - frames / args.fps if audio and not args.audio else 0
        if extra > .05:
            tail = re.search(r"max_volume: (\S+) dB", ff.report("-ss", f"{frames / args.fps:.3f}", "-i", block, "-vn", "-af", "volumedetect"))
            if tail and float(tail[1]) < -45:
                notes.append(f"{extra:.2f} s of silence after the picture was cut")
            elif args.cut_sound:
                notes.append(f"LOOK  {extra:.2f} s of sound after the picture was cut")
            else:
                notes.append(f"LOOK  its sound goes on {extra:.2f} s after the picture: the last frame is held")
                frames = math.ceil(audio["seconds"] * args.fps)
        length = frames / args.fps
        chains.append(f"[{i}:v:0]setpts=PTS-STARTPTS,scale={width}:{height}:force_original_aspect_ratio={fit[0]}:force_divisible_by=2,{fit[1]},setsar=1,"
                      f"fps={args.fps:g},format=yuv420p,tpad=stop_mode=clone:stop_duration={max(1, extra + 1):.2f},trim=end_frame={frames},setpts=N/{args.fps:g}/TB[v{i}]")
        if args.audio:
            pass
        elif audio:
            level = loudness(ff.report("-i", block, "-vn", "-af", "aformat=channel_layouts=stereo,ebur128=peak=true"))[0]
            gain = 0
            if level > -69:
                levels.append(level)
                gain = levels[0] - level if args.even else 0
                notes.append(f"{level:.1f} LUFS" + (f", gain {gain:+.1f} dB" if gain else ""))
            chains.append(f"[{i}:a:0]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={gain:.3f}dB,apad,atrim=0:{length:.6f},asetpts=N/SR/TB[a{i}]")
        else:
            chains.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{length:.6f}[a{i}]")
            notes.append("no sound, filled with silence")
        if video["shown"][0] * height != video["shown"][1] * width:
            notes.append(f"{video['shown'][0]}x{video['shown'][1]}: {'cropped' if args.fit == 'crop' else 'black bars added'}")
        print(f"{now:8.3f}  {block}" + "".join(f"\n          {note}" for note in notes))
        labels += f"[v{i}]" + ("" if args.audio else f"[a{i}]")
        now += length
        if gap and i + 1 < len(args.blocks):
            chains.append(f"color=c=black:s={width}x{height}:r={args.fps:g},format=yuv420p,setsar=1,trim=end_frame={gap}[gv{i}]")
            labels += f"[gv{i}]"
            if not args.audio:
                chains.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{gap / args.fps:.6f}[ga{i}]")
                labels += f"[ga{i}]"
            now += gap / args.fps
    parts = len(args.blocks) + (len(args.blocks) - 1 if gap else 0)
    chains.append(f"{labels}concat=n={parts}:v=1:a={0 if args.audio else 1}[v]" + ("" if args.audio else "[a]"))
    chains.append(f"[v]{args.filter + ',' if args.filter else ''}format=yuv420p[out]")
    if args.audio:
        _, _, audio = ff.probe(args.audio)
        if not audio:
            sys.exit(f"ERROR: {args.audio} has no sound")
        if abs(audio["seconds"] - now) > .05:
            print(f"          the sound is {audio['seconds']:.2f} s and the picture {now:.2f} s: it was {'cut' if audio['seconds'] > now else 'filled with silence'}")
        inputs += ["-i", args.audio]
        chains.append(f"[{len(args.blocks)}:a:0]aresample=48000,aformat=channel_layouts=stereo,apad,atrim=0:{now:.6f}[a]")
    ff.run(*inputs, "-filter_complex", ";".join(chains), "-map", "[out]", "-map", "[a]", "-c:v", "libx264", "-preset", args.preset, "-crf", args.crf,
           "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", args.out)
    _, video, audio = ff.probe(args.out)
    print(f"{now:8.3f}  end. {args.out}: picture {video['seconds']:.3f} s, sound {audio['seconds']:.3f} s")
    if levels and max(levels) - min(levels) > 3 and not args.even:
        print(f"LOOK  the blocks differ by {max(levels) - min(levels):.1f} LU in loudness. If that is not intended, add --even")
    if abs(video["seconds"] - now) > .05 or abs(audio["seconds"] - now) > .05:
        sys.exit("ERROR: the result does not have the expected length")


if __name__ == "__main__":
    main()
