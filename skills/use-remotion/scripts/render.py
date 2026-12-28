# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow"]
# ///
"""Render a composition and check the file.

  render.py <project> --still --at 0.5,2,4.2 --out look.png     only those moments, on one sheet
  render.py <project> --draft --out draft.mp4                   half size, with sound
  render.py <project> --out video.mp4 --at 0.5,2,4.2            full size, and a sheet taken from the file
  render.py <project> --transparent --out title.mov             ProRes 4444. A .webm name gives VP9 with transparency

Times are seconds from the start of the composition.
"""
import argparse, json, re, shutil, subprocess, sys, tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import common


def sheet(pictures, out):
    """One picture with all of them, each under its time."""
    first = Image.open(pictures[0][1])
    columns = min(len(pictures), 6 if first.height > first.width else 3)
    width = min(first.width, 1900 // columns)
    height = round(first.height * width / first.width)
    rows = -(-len(pictures) // columns)
    page, font = Image.new("RGB", (columns * (width + 8), rows * (height + 34)), "#666"), ImageFont.load_default(20)
    for number, (time, file) in enumerate(pictures):
        picture = Image.open(file).convert("RGBA").resize((width, height))
        x, y = number % columns * (width + 8), number // columns * (height + 34)
        ImageDraw.Draw(page).text((x + 6, y + 5), f"{time:g}s", fill="white", font=font)
        page.paste(picture, (x, y + 30), picture)
        if max(high - low for low, high in picture.convert("RGB").getextrema()) < 8:
            print(f"LOOK  the frame at {time:g}s is one flat colour")
    page.save(out)
    print(f"sheet {out}. Open it")


def brief(output):
    """The start of a long error, where the cause is, without the browser's call stack."""
    lines = [line for line in output.strip().splitlines() if not re.match(r"\s+at ", line)]
    return "\n".join(lines[:30])[:2500]


def main():
    common.plain_output()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path)
    parser.add_argument("--id", default="Main", help="composition")
    parser.add_argument("--out", required=True, type=Path)
    kind = parser.add_mutually_exclusive_group()
    kind.add_argument("--still", action="store_true")
    kind.add_argument("--draft", action="store_true")
    kind.add_argument("--transparent", action="store_true")
    parser.add_argument("--at", help="moments to look at, in seconds: 0.5,2,4.2")
    parser.add_argument("--length", type=float, help="seconds the video must have")
    parser.add_argument("--props", help="JSON, or a file with it")
    parser.add_argument("--crf", type=int, help="quality, lower is better. Default: 16, and 28 for drafts")
    args = parser.parse_args()
    project, out = args.project.resolve(), args.out.resolve()
    times = [float(t) for t in args.at.split(",")] if args.at else []
    if args.still and not times:
        sys.exit("ERROR: --still needs --at")
    if args.transparent and out.suffix not in (".mov", ".webm"):
        sys.exit("ERROR: --transparent needs a .mov or .webm name")
    extra = []
    if args.props:
        extra.append(f"--props={Path(args.props).resolve() if Path(args.props).is_file() else args.props}")
    out.parent.mkdir(parents=True, exist_ok=True)

    checker = project / "node_modules/typescript/bin/tsc"
    if checker.is_file():
        types = subprocess.run([shutil.which("node") or "node", str(checker), "--pretty", "false"], cwd=project, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if types.returncode:
            print("LOOK  type errors:\n" + "\n".join(types.stdout.strip().splitlines()[:8]))

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        room = Path(temporary)
        code, output = common.remotion("bundle", f"--out-dir={room / 'site'}", "--log=error", project=project)
        if code:
            sys.exit("ERROR: the code does not build:\n" + brief(output))
        code, output = common.remotion("compositions", str(room / "site"), *extra, project=project)
        found = {m[1]: m for m in re.finditer(r"^(\S+)\s+(\d+(?:\.\d+)?)\s+(\d+)x(\d+)\s+(\d+)\s", output, re.M)}
        if args.id not in found:
            sys.exit(f"ERROR: no composition {args.id}. There is: {', '.join(found) or 'none'}\n{output.strip()[-1500:] if not found else ''}")
        fps, width, height, frames = float(found[args.id][2]), *map(int, found[args.id].groups()[2:5])
        print(f"{args.id}: {width}x{height}, {fps:g} fps, {frames} frames, {frames / fps:.2f}s")
        if any(not 0 <= round(t * fps) < frames for t in times):
            sys.exit(f"ERROR: --at must be between 0 and {(frames - 1) / fps:.2f}")

        def render(target, *options):
            code, output = common.remotion("render", str(room / "site"), args.id, str(target), "--log=error", *extra, *options, project=project)
            if code:
                sys.exit("ERROR: the render failed:\n" + brief(output))
            if output.strip():
                print("LOOK  Remotion said: " + brief(output)[:600])

        if args.still:
            numbers = sorted({round(t * fps) for t in times})
            render(room / "frames", f"--frames={','.join(map(str, numbers))}", "--image-format=png")
            files = sorted((room / "frames").glob("*.png"), key=lambda f: int(re.search(r"(\d+)\.png$", f.name)[1]))
            return sheet([(round(n / fps, 3), f) for n, f in zip(numbers, files, strict=True)], out)

        if args.transparent and out.suffix == ".mov":
            options = ["--codec=prores", "--prores-profile=4444", "--image-format=png", "--pixel-format=yuva444p10le"]
        elif args.transparent:
            options = ["--codec=vp9", "--image-format=png", "--pixel-format=yuva420p"]
        else:
            options = [f"--crf={args.crf or (28 if args.draft else 16)}", *(["--scale=0.5"] if args.draft else [])]
        render(out, "--color-space=bt709", *options)

        code, output = common.remotion("ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(out), project=project)
        streams = json.loads(output[output.index("{"):])["streams"]
        video = next(s for s in streams if s["codec_type"] == "video")
        sound = next((s for s in streams if s["codec_type"] == "audio"), None)
        length = frames / fps
        scale = .5 if args.draft else 1
        print(f"file  {out}  {out.stat().st_size / 1e6:.1f} MB, {video['width']}x{video['height']}, {'sound' if sound else 'NO SOUND'}")
        if (video["width"], video["height"]) != (width * scale, height * scale):
            print("LOOK  the size is not the composition's")
        if args.length and abs(length - args.length) > 1 / fps:
            print(f"LOOK  {length:.2f}s long, not {args.length:g}s. Change durationInFrames to {round(args.length * fps)}")
        if times:
            pictures = []
            for number, time in enumerate(times):
                code, output = common.remotion("ffmpeg", "-v", "error", "-y", "-ss", f"{max(0, time - .25 / fps):.4f}", "-i", str(out),
                                               "-frames:v", "1", str(room / f"{number}.png"), project=project)
                if not (room / f"{number}.png").is_file():
                    sys.exit(f"ERROR: no frame at {time:g}s:\n{output[-400:]}")
                pictures.append((time, room / f"{number}.png"))
            sheet(pictures, out.with_name(out.stem + "-sheet.png"))


if __name__ == "__main__":
    main()
