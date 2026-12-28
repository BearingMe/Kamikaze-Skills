# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Burn captions into a video. Sizes are in pixels of the video. The sound is copied.

  captions_burn.py joined.mp4 captions.srt --at 3.5 --out sample.png       one frame, to show before the full render
  captions_burn.py joined.mp4 captions.srt --out captioned.mp4
  captions_burn.py joined.mp4 captions.srt --font "Arial Black" --size 90 --margin 500 --color FFE000 --out captioned.mp4

An .ass file brings its own style, so the style options are refused with it.
"""
import argparse, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path
from common import FF, utf8

STYLE = {"font": "Arial", "size": None, "margin": None, "color": "FFFFFF", "outline": None, "outline_color": "000000", "position": "bottom", "bold": False}


def colour(text):
    if not re.fullmatch(r"#?[0-9a-fA-F]{6}", text):
        raise argparse.ArgumentTypeError("a colour is RRGGBB, such as FFE000")
    return text.lstrip("#").upper()


def ass_colour(rgb):
    return f"&H00{rgb[4:]}{rgb[2:4]}{rgb[:2]}"                          # ASS writes blue first


def seconds(clock):
    hours, minutes, rest = clock.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(rest)


def main():
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("captions", type=Path, help=".srt or .ass, in UTF-8")
    parser.add_argument("--out", required=True)
    parser.add_argument("--dir", help="folder where tools are installed")
    parser.add_argument("--at", type=float, metavar="SECONDS", help="write only this frame, as a picture")
    parser.add_argument("--font", help="default Arial")
    parser.add_argument("--fonts-dir", type=Path, help="folder with font files that are not installed")
    parser.add_argument("--size", type=float, help="height of a line (default 5%% of the video's longer side)")
    parser.add_argument("--margin", type=float, help="distance from the edge (default 15%% of the height)")
    parser.add_argument("--color", type=colour, help="default FFFFFF")
    parser.add_argument("--outline", type=float, help="thickness (default 7%% of the size)")
    parser.add_argument("--outline-color", type=colour, help="default 000000")
    parser.add_argument("--position", choices=("bottom", "middle", "top"))
    parser.add_argument("--bold", action="store_true", default=None)
    parser.add_argument("--crf", type=int, default=17, help="lower is better and bigger (default 17, for finals)")
    parser.add_argument("--preset", default="slow", help="veryfast for drafts")
    args = parser.parse_args()
    ff = FF(args.dir)
    if os.path.abspath(args.video) == os.path.abspath(args.out):
        sys.exit("ERROR: --out must be another file")
    if (args.at is not None) != (Path(args.out).suffix.lower() in (".png", ".jpg", ".jpeg")):
        sys.exit("ERROR: use --at with a .png or .jpg output, and neither for the whole video")
    _, video, audio = ff.probe(args.video)
    if not video or not video["seconds"]:
        sys.exit(f"ERROR: no picture in {args.video}")
    if args.at is not None and not 0 <= args.at < video["seconds"]:
        sys.exit(f"ERROR: --at must be inside the video, 0 to {video['seconds']:.2f}")
    kind = args.captions.suffix.lower()
    if kind not in (".srt", ".ass"):
        sys.exit("ERROR: captions must be .srt or .ass")
    given = [name for name in STYLE if getattr(args, name) is not None]
    if kind == ".ass" and given:
        sys.exit(f"ERROR: an .ass file has its own style. Change it there, not with --{given[0].replace('_', '-')}")
    try:
        source = args.captions.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        sys.exit(f"ERROR: {args.captions} is not UTF-8. Save it as UTF-8, or accents come out wrong")
    except OSError as error:
        sys.exit(f"ERROR: {error}")

    if "-->" not in source and "Dialogue:" not in source:
        sys.exit(f"ERROR: no captions in {args.captions}")
    width, height = video["shown"]
    # Everything happens in a folder of its own, with plain names: a path inside an FFmpeg filter breaks on ":" and "'".
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        room = Path(temporary)
        (room / ("c" + kind)).write_text(source, encoding="utf-8", newline="\n")
        if kind == ".srt":
            ff.run("-i", room / "c.srt", room / "c.ass")
            s = {name: getattr(args, name) if getattr(args, name) is not None else default for name, default in STYLE.items()}
            size = s["size"] or round(max(width, height) * .05)
            margin = s["margin"] if s["margin"] is not None else round(height * .15)
            outline = s["outline"] if s["outline"] is not None else round(size * .07, 1)
            place = {"bottom": 2, "middle": 5, "top": 8}[s["position"]]
            side = round(width * .06)
            style = (f"Style: Default,{s['font']},{size:g},{ass_colour(s['color'])},{ass_colour(s['color'])},{ass_colour(s['outline_color'])},&H00000000,"
                     f"{-1 if s['bold'] else 0},0,0,0,100,100,0,0,1,{outline:g},0,{place},{side},{side},{round(margin)},1")
            text = (room / "c.ass").read_text(encoding="utf-8-sig")
            text = re.sub(r"(?m)^PlayResX:.*$", f"PlayResX: {width}", text)
            text = re.sub(r"(?m)^PlayResY:.*$", f"PlayResY: {height}", text)
            text = re.sub(r"(?m)^Style: Default,.*$", lambda _: style, text)
            (room / "c.ass").write_text(text, encoding="utf-8", newline="\n")
            print(f"style: {s['font']}, size {size:g}, margin {margin:g}, outline {outline:g}, on {width}x{height}")
        events = []
        for line in (room / "c.ass").read_text(encoding="utf-8").splitlines():
            if line.startswith("Dialogue:") and not re.search(r"\\p[1-9]", line):       # \p1 is a drawing, not text
                parts = line.split(",", 9)
                events.append((seconds(parts[1]), seconds(parts[2]), re.sub(r"\{.*?\}", "", parts[9]).replace("\\N", " ")))
        if not events:
            sys.exit(f"ERROR: no captions found in {args.captions}")
        longest = max(events, key=lambda event: len(event[2]))
        print(f"{len(events)} captions, from {min(e[0] for e in events):.2f} to {max(e[1] for e in events):.2f} s. Longest at {(longest[0] + longest[1]) / 2:.2f}: {longest[2]}")
        if late := [event for event in events if event[1] > video["seconds"] + .1]:
            print(f"LOOK  {len(late)} captions go on after the end of the video ({video['seconds']:.2f} s): are these the right times?")
        if kind == ".srt":
            events.sort()
            if both := [b[0] for a, b in zip(events, events[1:]) if b[0] < a[1] - .02]:
                print("LOOK  two captions at once at " + ", ".join(f"{t:.2f}" for t in both[:8]))
        burn = "ass=c.ass"
        if args.fonts_dir:
            (room / "fonts").mkdir()
            for font in args.fonts_dir.iterdir():
                if font.suffix.lower() in (".ttf", ".otf", ".ttc"):
                    shutil.copy(font, room / "fonts")
            burn += ":fontsdir=fonts"
        source, out = os.path.abspath(args.video), os.path.abspath(args.out)
        if args.at is not None:
            # The clock restarts after a seek, so it is set back for the captions.
            options = ["-ss", f"{args.at:.3f}", "-i", source, "-vf", f"setpts=PTS+{args.at:.3f}/TB,{burn}", "-frames:v", "1", "-update", "1", "-q:v", "2", out]
        else:
            options = ["-i", source, "-map", "0:v:0", "-map", "0:a?", "-vf", f"{burn},format=yuv420p", "-c:v", "libx264", "-preset", args.preset,
                       "-crf", str(args.crf), "-c:a", "copy", "-movflags", "+faststart", out]
        done = subprocess.run([ff.ffmpeg, "-hide_banner", "-nostdin", "-nostats", "-loglevel", "verbose", "-y", *options], cwd=room,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode or not os.path.isfile(out):
            sys.exit("ERROR: ffmpeg failed: " + "\n".join(done.stderr.strip().splitlines()[-6:]))
    # libass says which font it really used: "fontselect: (Wanted, 400, 0) -> File-Name, 0, File-Name"
    plain = lambda name: re.sub(r"[^\w]|mt$", "", name.lower())
    for wanted, used in sorted(set(re.findall(r"fontselect: \(([^,]+), [^)]*\) -> ([^,\n]+)", done.stderr))):
        if not plain(Path(used).stem).startswith(plain(wanted)):
            print(f"LOOK  font '{wanted}' was drawn with '{used.strip()}'. If that is another font, install it or use --fonts-dir")
    if args.at is None:
        _, after, sound = ff.probe(out)
        if abs(after["seconds"] - video["seconds"]) > .05 or bool(sound) != bool(audio):
            sys.exit("ERROR: the result does not have the length or the sound of the original")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
