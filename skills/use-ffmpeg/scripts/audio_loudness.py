# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Bring the sound of a file to a loudness, with one gain for the whole file. The picture is copied.

  audio_loudness.py joined.mp4 --lufs -14 --peak -1.5 --out final.mp4

Quiet and loud parts keep their distance. Only peaks over the limit are held back. Do it last, once.
"""
import argparse, os, sys, tempfile
from pathlib import Path
from common import FF, loudness, utf8


def main():
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file")
    parser.add_argument("--out", required=True)
    parser.add_argument("--lufs", required=True, type=float)
    parser.add_argument("--peak", type=float, default=-1.5, help="highest true peak, in dB (default -1.5)")
    parser.add_argument("--dir", help="folder where tools are installed")
    args = parser.parse_args()
    if os.path.abspath(args.file) == os.path.abspath(args.out):
        sys.exit("ERROR: --out must be another file")
    ff = FF(args.dir)
    _, video, audio = ff.probe(args.file)
    if not audio:
        sys.exit("ERROR: no sound in that file")
    stereo = "aformat=channel_layouts=stereo"
    before, peak = loudness(ff.report("-i", args.file, "-vn", "-af", f"{stereo},ebur128=peak=true"))
    if before <= -69:
        sys.exit("ERROR: the file is silent. Find out why before going on")
    codec = ["-c:a", "pcm_s16le"] if Path(args.out).suffix.lower() == ".wav" else ["-c:a", "aac", "-b:a", "256k"]
    gain, ceiling = args.lufs - before, args.peak - .3
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        trial = Path(temporary) / ("a.wav" if codec[1] == "pcm_s16le" else "a.m4a")
        for _ in range(6):
            # Limited at 192 kHz, so peaks between samples are held too. latency=1 keeps the sound in place.
            limiter = f"aresample=192000,alimiter=limit={10 ** (ceiling / 20):.5f}:level=0:attack=5:release=60:latency=1,aresample=48000"
            ff.run("-i", args.file, "-vn", "-af", f"{stereo},volume={gain:.3f}dB,{limiter}", "-ar", "48000", *codec, trial)
            after, high = loudness(ff.report("-i", trial, "-af", "ebur128=peak=true"))
            if abs(after - args.lufs) <= .1 and high <= args.peak:
                break
            gain += args.lufs - after if abs(after - args.lufs) > .1 else 0
            ceiling -= max(0, high - args.peak) + .05 if high > args.peak else 0
        if video:
            ff.run("-i", args.file, "-i", trial, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "-movflags", "+faststart", args.out)
        else:
            ff.run("-i", trial, "-c", "copy", args.out)
    held = max(0, peak + gain - args.peak)
    print(f"{before:.1f} LUFS, peak {peak:.1f} dB  ->  {after:.1f} LUFS, peak {high:.1f} dB, with {gain:+.1f} dB of gain. Peaks held back by up to {held:.1f} dB")
    if held > 6:
        print("LOOK  that is a lot, and may sound squashed. Ask a person to listen, or aim lower")
    if abs(after - args.lufs) > .5 or high > args.peak + .05:
        sys.exit("ERROR: the target was not reached. The sound has peaks far above its average: lower them first, or aim lower")


if __name__ == "__main__":
    main()
