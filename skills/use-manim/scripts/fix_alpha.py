"""Run by render.py inside Manim's own Python: <file from Manim> <corrected file>.
Manim saves transparent pixels already darkened by their transparency, but FFmpeg and editors expect plain colours.
Without this, everything turns grey while it fades, and soft edges get a dark line."""
import sys

import av
import numpy as np
from PIL import Image


def plain(pixels):
    alpha = pixels[..., 3:].astype("f4")
    colour = np.where(alpha > 0, pixels[..., :3].astype("f4") * 255 / np.maximum(alpha, 1), 0)
    return np.concatenate([np.clip(colour + .5, 0, 255).astype("u1"), pixels[..., 3:]], axis=-1)


source, target = sys.argv[1:]
if source.endswith(".png"):
    Image.fromarray(plain(np.asarray(Image.open(source).convert("RGBA")))).save(target)
else:
    with av.open(source) as old, av.open(target, "w") as new:
        first = old.streams.video[0]
        stream = new.add_stream("qtrle", rate=first.average_rate)
        stream.width, stream.height, stream.pix_fmt = first.width, first.height, "argb"
        for frame in old.decode(first):
            fixed = av.VideoFrame.from_ndarray(plain(frame.to_ndarray(format="rgba")), format="rgba").reformat(format="argb")
            fixed.pts, fixed.time_base = frame.pts, frame.time_base
            new.mux(stream.encode(fixed))
        new.mux(stream.encode())
