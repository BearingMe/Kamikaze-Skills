# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow"]
# ///
"""Put frames of a video on one picture, each with its time, so they can be looked at.

  video_sheet.py final.mp4 --out sheet.png                          24 frames over the whole video
  video_sheet.py final.mp4 --out sheet.png --at 0 4.6 12.95         chosen moments
  video_sheet.py final.mp4 --out sheet.png --around 4.6 6.6         every frame near a cut, one row for each
"""
import argparse, io, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw, ImageFont
from common import FF, utf8


def main():
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("--out", required=True)
    parser.add_argument("--dir", help="folder where tools are installed")
    parser.add_argument("--count", type=int, default=24)
    parser.add_argument("--at", type=float, nargs="+", metavar="SECONDS")
    parser.add_argument("--around", type=float, nargs="+", metavar="SECONDS")
    parser.add_argument("--width", type=int, help="of each frame, in pixels")
    args = parser.parse_args()
    ff = FF(args.dir)
    _, video, _ = ff.probe(args.video)
    if not video or not video["seconds"] or not video["fps"]:
        sys.exit("ERROR: no picture in that file")
    fps, last = video["fps"], round(video["seconds"] * video["fps"]) - 1
    tall = video["shown"][1] > video["shown"][0]
    columns = 8 if tall else 4
    if args.around:
        columns = 8
        frames = [round(t * fps) + k for t in args.around for k in range(-4, 4)]
    elif args.at:
        frames = [round(t * fps) for t in args.at]
    else:
        frames = [round(last * i / max(1, args.count - 1)) for i in range(args.count)]
    if len(frames) > 80:
        sys.exit("ERROR: too many frames to see on one picture. Ask for 80 or fewer")
    frames = [min(max(0, frame), last) for frame in frames]
    width = args.width or (240 if tall or args.around else 480)

    def grab(frame):
        # Half a frame early, so rounding never lands on the next one.
        done = subprocess.run([ff.ffmpeg, "-v", "error", "-nostdin", "-ss", f"{max(0, (frame - .5) / fps):.5f}", "-i", args.video, "-frames:v", "1",
                               "-vf", f"scale={width}:-2", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True)
        return Image.open(io.BytesIO(done.stdout)).convert("RGB") if done.stdout else None

    with ThreadPoolExecutor(4) as pool:
        pictures = list(pool.map(grab, frames))
    if not any(pictures):
        sys.exit("ERROR: no frame could be read")
    height = next(p for p in pictures if p).height
    columns = min(columns, len(frames))
    sheet = Image.new("RGB", (columns * (width + 6), -(-len(frames) // columns) * (height + 6)), "#404040")
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(max(14, width // 14))
    for i, (frame, picture) in enumerate(zip(frames, pictures)):
        x, y = i % columns * (width + 6), i // columns * (height + 6)
        if picture:
            sheet.paste(picture, (x, y))
        label = f"{frame / fps:.2f}" + ("" if picture else " unreadable")
        draw.rectangle(draw.textbbox((x + 4, y + 4), label, font), fill="black")
        draw.text((x + 4, y + 4), label, "yellow", font)
    sheet.save(args.out)
    print(f"{len(frames)} frames in {args.out}, {sheet.width}x{sheet.height}")


if __name__ == "__main__":
    main()
