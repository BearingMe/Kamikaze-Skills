# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Measure finished files and list what is wrong with them.

  video_check.py final.mp4 --size 1080x1920 --fps 30 --lufs -14 --peak -1.5

FAIL  a target is missed, or the file is broken. The exit code is 1
LOOK  black, frozen or silent parts. They may be intended: compare them with the plan
"""
import argparse, re, sys
from common import FF, loudness, size, utf8


def spans(text, kind):
    """[(start, end or None)] that blackdetect, freezedetect or silencedetect printed"""
    starts = [float(x) for x in re.findall(kind + r"_start: ?(-?[\d.]+)", text)]
    ends = [float(x) for x in re.findall(kind + r"_end: ?([\d.]+)", text)]
    return [(max(0, start), ends[i] if i < len(ends) else None) for i, start in enumerate(starts)]


def main():
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+")
    parser.add_argument("--dir", help="folder where tools are installed")
    parser.add_argument("--size", type=size, help="expected, as 1080x1920")
    parser.add_argument("--fps", type=float)
    parser.add_argument("--seconds", type=float, help="expected duration, within 0.1")
    parser.add_argument("--lufs", type=float, help="expected loudness, within 0.5")
    parser.add_argument("--peak", type=float, help="highest true peak allowed, in dB")
    parser.add_argument("--black", type=float, default=.1, help="list black parts this long (default 0.1 s)")
    parser.add_argument("--frozen", type=float, default=1, help="list still pictures this long (default 1 s)")
    parser.add_argument("--silence", type=float, default=.7, help="list silences this long (default 0.7 s)")
    args = parser.parse_args()
    ff, failed = FF(args.dir), False

    for file in args.files:
        container, video, audio = ff.probe(file)
        fail, look, facts = [], [], []
        if video:
            facts.append(f"{video['shown'][0]}x{video['shown'][1]}, {video['fps']:g} fps, {video['codec_name']} {video['pix_fmt']}, {video['seconds']:.2f} s")
            if args.size and video["shown"] != args.size:
                fail.append(f"size is {video['shown'][0]}x{video['shown'][1]}")
            if args.fps and abs(video["fps"] - args.fps) > .01:
                fail.append(f"frame rate is {video['fps']:g}")
            if video["codec_name"] == "h264" and video["pix_fmt"] not in ("yuv420p", "yuvj420p"):
                fail.append(f"pixel format {video['pix_fmt']}: many players refuse it. Encode with -pix_fmt yuv420p")
            wide, high = map(int, video.get("sample_aspect_ratio", "1:1").split(":"))
            if wide and high and abs(wide / high - 1) > .005:
                fail.append(f"pixels are not square ({video['sample_aspect_ratio']}): the picture is shown stretched. Add setsar=1")
        elif args.size or args.fps:
            fail.append("no picture")
        if audio:
            facts.append(f"{audio['codec_name']} {audio['sample_rate']} Hz, {audio['channels']} channel(s), {audio['seconds']:.2f} s")
        else:
            (fail if args.lufs is not None else look).append("no sound track")
        length = max(stream["seconds"] for stream in (video, audio) if stream) if video or audio else 0
        if not length:
            fail.append("no duration: the file is empty or was cut short")
        if video and audio and abs(video["seconds"] - audio["seconds"]) > .06:
            fail.append(f"the sound is {abs(video['seconds'] - audio['seconds']):.2f} s {'shorter' if audio['seconds'] < video['seconds'] else 'longer'} than the picture")
        if args.seconds and abs(length - args.seconds) > .1:
            fail.append(f"duration is {length:.2f} s")
        if length:
            text = ff.report("-i", file,
                             *(["-vf", f"blackdetect=d={args.black}:pix_th=0.06,freezedetect=n=-60dB:d={args.frozen}"] if video else ["-vn"]),
                             *(["-af", f"silencedetect=n=-45dB:d={args.silence},ebur128=peak=true"] if audio else ["-an"]))
            if broken := re.findall(r"(?i)^.*(?:error while decoding|corrupt|invalid data|invalid nal|concealing).*$", text, re.M):
                fail.append(f"{len(broken)} decoding errors, first: {broken[0].strip()[:120]}")
            if audio:
                level, peak = loudness(text)
                facts.append(f"{level:.1f} LUFS, true peak {peak:.1f} dB")
                if level <= -69:
                    fail.append("the sound is silent")
                elif args.lufs is not None and abs(level - args.lufs) > .5:
                    fail.append(f"loudness is {level:.1f} LUFS, not {args.lufs:g}")
                if args.peak is not None and peak > args.peak + .05:
                    fail.append(f"true peak is {peak:.1f} dB, over {args.peak:g}")
            for kind, word in (("black", "black"), ("freeze", "frozen"), ("silence", "silent")):
                look += [f"{word} from {start:.2f} to {f'{end:.2f}' if end is not None else 'the end'}" for start, end in spans(text, kind)]
        print(f"{file}\n  " + "\n  ".join([*facts, *("FAIL  " + x for x in fail), *("LOOK  " + x for x in look)] + ([] if fail or look else ["OK"])))
        failed |= bool(fail)
    sys.exit(failed)


if __name__ == "__main__":
    main()
