"""Run by render.py inside Manim's own Python: measure a video or picture and make a contact sheet.
Arguments: <file> <sheet.png> <cue,cue...>. Prints JSON."""
import json, sys
from pathlib import Path

import av
import numpy as np
from PIL import Image, ImageDraw

BACK = (70, 90, 110)                                                    # behind transparent pictures


def main():
    file, sheet, cues = Path(sys.argv[1]), Path(sys.argv[2]), [float(c) for c in sys.argv[3].split(",") if c]
    if file.suffix == ".png":
        frames, total, fps = [Image.open(file).convert("RGBA")], 1, None
        wanted = {0: "still"}
    else:
        with av.open(str(file)) as video:
            stream = video.streams.video[0]
            fps, total = float(stream.average_rate), sum(1 for _ in video.decode(stream))
        spread = [0, total // 4, total // 2, 3 * total // 4, total - 1] if not cues else [0, *(round(c * fps) for c in cues), total - 1]
        wanted = {n: f"{n / fps:.2f}s" for n in sorted({min(max(n, 0), total - 1) for n in spread})}
        frames = []
    touching, previous, still, longest, ends = [], None, 0, 0, 0

    def look(number, picture):
        nonlocal previous, still, longest, ends
        a = np.asarray(picture)
        solid = lambda part: part[..., :3].astype("f4") * (part[..., 3:].astype("f4") / 255 if part.shape[-1] == 4 else 1)
        # Something drawn right on the edge is usually cut off by it.
        edge = np.concatenate([solid(part).reshape(-1, 3) for part in (a[:2], a[-2:], a[:, :2], a[:, -2:])])
        if (np.abs(edge - np.median(edge, axis=0)).max(axis=1) > 40).sum() > 4:
            touching.append(number)
        small = solid(a[::4, ::4])
        still = still + 1 if previous is not None and np.abs(small - previous).max() < 12 else 0
        if still > longest:
            longest, ends = still, number
        previous = small
        if number in wanted:
            keep.append((wanted[number], picture.copy()))

    keep = []
    if frames:
        look(0, frames[0])
        size = frames[0].size
    else:
        with av.open(str(file)) as video:
            for number, frame in enumerate(video.decode(video=0)):
                look(number, frame.to_image() if "a" not in frame.format.name else Image.fromarray(frame.to_ndarray(format="rgba")))
                if number == 0:
                    size = (frame.width, frame.height)
    keep = [(label, p.convert("RGBA")) for label, p in keep]
    height = 640 if size[1] > size[0] else 360
    width = round(size[0] * height / size[1])
    columns = min(len(keep), 6 if size[1] > size[0] else 3)
    rows = -(-len(keep) // columns)
    page = Image.new("RGB", (columns * (width + 8), rows * (height + 28)), (128, 128, 128))
    draw = ImageDraw.Draw(page)
    for i, (label, picture) in enumerate(keep):
        x, y = i % columns * (width + 8), i // columns * (height + 28)
        behind = Image.new("RGBA", picture.size, BACK + (255,))
        behind.alpha_composite(picture)
        page.paste(behind.convert("RGB").resize((width, height), Image.LANCZOS), (x, y + 24))
        draw.text((x + 4, y + 4), label, fill="white", font_size=16)
    page.save(sheet)
    at = lambda n: round(n / fps, 2) if fps else 0
    print(json.dumps({"size": size, "fps": fps, "frames": total, "seconds": total / fps if fps else 0,
                      "edge": [at(touching[0]), at(touching[-1])] if touching else None,
                      "still": [at(ends - longest), at(ends)] if fps else None,
                      "blank": bool(np.ptp(np.asarray(keep[len(keep) // 2 if len(keep) > 2 else -1][1]).astype("i2"), axis=(0, 1)).max() < 12)}))


main()
