# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "scipy"]
# ///
"""A person who is seen speaking: which second of the recording belongs under each piece of the lead track.

  uv run lips.py --lead lead.wav --source interview.mp4 --times times.json 05.1 06.2           where to take the picture from
  uv run lips.py --lead lead.wav --source interview.mp4 --times times.json 05.1 06.2 --parts parts    is the finished picture right?

--source is the file with picture and sound that the voice was cut from. The sound is compared, not the words, so the lead track
must come from this recording: another take of the same sentence is not found. A cut in the voice inside a shot gives two pieces.

Prints JSON for each shot: from and until in the film, and "take", the second of the source where that piece begins. With --parts,
"late" is how many seconds the finished picture comes after the sound. Exit 1 if one is off by more than --most seconds.
A shot of several people or with much camera movement may say that it cannot tell. Then look at the lips.
"""
import argparse, json, shutil, subprocess, sys
from pathlib import Path

import numpy as np
from scipy.signal import oaconvolve

R, WIN, STEP = 8000, .7, .1


def stop(message):
    sys.exit(f"error: {message}")


def sound(path, ffmpeg):
    if not Path(path).is_file():
        stop(f"no file {path}")
    done = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1", "-ar", str(R), "-af", "highpass=f=120", "-f", "f32le", "-"], capture_output=True)
    if done.returncode or not done.stdout:
        stop(f"no sound in {path}")
    return np.frombuffer(done.stdout, "f4").copy()


def find(piece, source):
    """where a short piece is in the source, and how alike they are, from 0 to 1"""
    if len(source) < len(piece):
        return 0, 0.
    power = np.cumsum(np.concatenate([[0.], source.astype("f8") ** 2])); power = np.sqrt(np.maximum(power[len(piece):] - power[:-len(piece)], 1e-9))
    alike = np.abs(oaconvolve(source, piece[::-1], "valid")) / (power * np.linalg.norm(piece) + 1e-9)
    k = int(alike.argmax())
    return k, float(alike[k])


def pieces(lead, source, a, b):
    """[first sample in the film, last, where it is in the source] of one shot"""
    n, spots = int(WIN * R), []
    loud = np.sqrt(np.mean(lead[a:b] ** 2)) if b > a else 0
    for t in range(a, max(a + 1, b - n + 1), int(STEP * R)):
        w = lead[t:t + n]
        if len(w) < n // 2 or np.sqrt(np.mean(w ** 2)) < max(loud * .3, 1e-4):
            continue
        near = None
        if spots:                                                                                  # most often it only goes on
            lo = max(0, t + spots[-1][1] - 400); k, alike = find(w, source[lo:lo + n + 800]); near = (lo + k, alike)
        at, alike = near if near and near[1] > .9 else find(w, source)
        if alike > .7:
            spots.append((t, at - t))
    groups = []
    for t, shift in spots:
        if groups and abs(groups[-1][2] - shift) < .015 * R:
            groups[-1][1] = t + n
        else:
            groups.append([t, t + n, shift])
    groups = [g for i, g in enumerate(groups) if g[1] - g[0] > n or len(groups) == 1]                # one window alone is chance
    if not groups:
        return []
    groups[0][0], groups[-1][1] = a, b
    for x, y in zip(groups, groups[1:]):                                                           # the exact place of the cut: where the first stops being right
        lo, hi = max(x[0], min(x[1], y[0]) - n), min(y[1], max(x[1], y[0]) + n)
        miss = []
        for shift in (x[2], y[2]):
            i = np.clip(np.arange(lo, hi) + shift, 0, len(source) - 1); s, l = source[i], lead[lo:hi]
            miss.append((l - s * (np.dot(l, s) / (np.dot(s, s) + 1e-9))) ** 2)
        x[1] = y[0] = lo + int(np.argmin(np.concatenate([[0], np.cumsum(miss[0])]) + np.concatenate([np.cumsum(miss[1][::-1])[::-1], [0]])))
    return groups


def movement(path, start, seconds, fps, ffmpeg):
    """how much each frame differs from the one before, in the whole picture and in its left, middle and right"""
    w, h = 96, 54
    done = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-ss", f"{max(0, start - .5 / fps):.4f}", "-i", str(path), "-t", f"{seconds:.4f}", "-an", "-vf",
                           f"fps={fps},scale={w}:{h}:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True)
    f = np.frombuffer(done.stdout, "u1").reshape(-1, h, w).astype("f4")
    if len(f) < 12:
        return None
    d = np.abs(np.diff(f, axis=0))
    return [d[:, :, x:y].mean((1, 2)) for x, y in ((0, w), (0, w // 2), (w // 4, 3 * w // 4), (w // 2, w))]


def level(x):
    x = np.log(x + .05); return (x - x.mean()) / (x.std() + 1e-6)


def late(film, film_at, source, source_at, seconds, fps, ffmpeg):
    """seconds that the picture comes after the sound, or None"""
    reach = 1.5
    ours = movement(film, film_at, seconds, fps, ffmpeg); theirs = movement(source, source_at - reach, seconds + 2 * reach, fps, ffmpeg)
    if not ours or not theirs:
        return None
    zero, n = round(min(reach, source_at) * fps), min(map(len, ours))
    lags = min(map(len, theirs)) - n + 1
    if lags < 10:
        return None
    # the film may show only a piece of the source: each region of ours is compared with each of theirs, and they vote
    votes = np.array([[[float(np.mean(level(mine[:n]) * level(other[k:k + n]))) for k in range(lags)] for other in theirs] for mine in ours])
    score = np.sort(votes.max(1), axis=0)[-2:].mean(0)
    k = int(score.argmax()); rest = max(s for i, s in enumerate(score) if abs(i - k) > 3)
    return round((zero - k) / fps, 3) if score[k] > .6 and score[k] - rest > .06 else None


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("shots", nargs="+", help="the shots where somebody is seen speaking, such as 05.1")
    parser.add_argument("--lead", required=True); parser.add_argument("--source", required=True); parser.add_argument("--times", required=True)
    parser.add_argument("--parts", help="folder with the finished parts, 01.mp4 and so on"); parser.add_argument("--fps", type=float, default=30)
    parser.add_argument("--most", type=float, default=.05, help="how far off a picture may be, in seconds (default 0.05)"); parser.add_argument("--ffmpeg", default="ffmpeg")
    a = parser.parse_args()
    ffmpeg = shutil.which(a.ffmpeg) or stop("FFmpeg not found. Install it, or give its path with --ffmpeg")
    try:
        times = json.loads(Path(a.times).read_text(encoding="utf-8-sig")); shots = {s["shot"]: s for s in times["shots"]}; parts = {str(p["part"]).zfill(2): p for p in times["parts"]}
    except (OSError, ValueError, KeyError) as error:
        stop(f"cannot use {a.times}: {error}")
    if unknown := [s for s in a.shots if s not in shots]:
        stop(f"no shot {', '.join(unknown)} in {a.times}")
    lead, source, out, wrong = sound(a.lead, ffmpeg), sound(a.source, ffmpeg), [], False
    for name in a.shots:
        first, last = round(shots[name]["start"] * a.fps) / a.fps, round(shots[name]["end"] * a.fps) / a.fps
        found, rows = pieces(lead, source, int(first * R), min(len(lead), int(last * R))), []
        for x, y, shift in found:
            row = {"from": round(x / R, 3), "until": round(y / R, 3), "take": round((x + shift) / R, 3)}
            if a.parts:
                part = name.split(".")[0]; file = Path(a.parts) / f"{part}.mp4"
                if not file.is_file():
                    stop(f"no file {file}")
                begin = round(parts[part]["start"] * a.fps) / a.fps
                row["late"] = late(file, x / R - begin, a.source, (x + shift) / R, (y - x) / R, a.fps, ffmpeg) if y - x > .8 * R else None
                if row["late"] is None:
                    row["late"] = "cannot tell: look at the lips"
                elif abs(row["late"]) > a.most:
                    wrong = True
            rows.append(row)
        out.append({"shot": name, "pieces": rows} if rows else {"shot": name, "pieces": [], "note": "its sound is not in this source"})
    print(json.dumps(out, ensure_ascii=False, indent=1))
    sys.exit(wrong)


if __name__ == "__main__":
    main()
