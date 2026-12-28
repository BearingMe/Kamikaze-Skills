# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Check that FFmpeg is installed and can do what this skill needs, and print its path."""
import argparse, subprocess, sys
from common import find, utf8

NEEDS = {"-filters": ("subtitles", "drawtext", "loudnorm", "ebur128", "alimiter", "xfade", "freezedetect", "sidechaincompress"),
         "-encoders": ("libx264", "aac")}


def main():
    utf8()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", help="folder where tools are installed. Without it, only PATH is searched")
    args = parser.parse_args()
    for name in ("ffmpeg", "ffprobe"):
        path = find(name, args.dir)
        if not path:
            sys.exit(f"MISSING: no {name}" + (f" in {args.dir}/ffmpeg/bin or" if args.dir else "") + " on PATH\nFix: run setup.py")
        try:
            version = subprocess.run([path, "-version"], capture_output=True, text=True, timeout=60, check=True).stdout.split()[2]
        except (OSError, subprocess.SubprocessError) as error:
            sys.exit(f"BROKEN: {path} does not run: {error}\nFix: run setup.py")
        print(f"{name:8} {version}  {path}")
    ffmpeg, missing = find("ffmpeg", args.dir), []
    for kind, names in NEEDS.items():
        listed = {word for line in subprocess.run([ffmpeg, "-hide_banner", kind], capture_output=True, text=True, errors="replace").stdout.splitlines() for word in line.split()[1:2]}
        missing += [name for name in names if name not in listed]
    if missing:
        sys.exit(f"INCOMPLETE: this build has no {', '.join(missing)}\nFix: run setup.py, it names a complete build")
    print("OK")


if __name__ == "__main__":
    main()
