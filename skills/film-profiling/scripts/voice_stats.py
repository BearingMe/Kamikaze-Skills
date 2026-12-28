# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy"]
# ///
"""Pace, pauses and pitch of narration takes, side by side.

  uv run voice_stats.py approved.wav new.wav
  uv run voice_stats.py take.wav --words 48      (the words spoken, for words per second)

Reads 16-bit WAV. Convert anything else first: ffmpeg -i in.mp4 -ac 1 -c:a pcm_s16le out.wav
"""
import argparse, os, sys, wave
import numpy as np


def load(path):
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("not 16-bit PCM; convert it with ffmpeg -c:a pcm_s16le")
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(float)
        return x.reshape(-1, w.getnchannels()).mean(1), w.getframerate()


def silences(x, sr):
    """(start, length) in seconds of every quiet stretch of 80 ms or more"""
    h = sr // 100
    e = np.array([np.sqrt((x[i:i + h] ** 2).mean()) for i in range(0, len(x) - h, h)])
    out, start = [], None
    for i, q in enumerate(list(e < .06 * np.percentile(e, 95)) + [False]):
        if q and start is None:
            start = i
        elif not q and start is not None:
            if i - start >= 8:
                out.append((start / 100, (i - start) / 100))
            start = None
    return out


def pitch(x, sr):
    """median Hz, and the spread in semitones between the low and the high 10%"""
    n, h = sr // 25, sr // 50
    loud, f = .15 * np.percentile(np.abs(x), 99), []
    for i in range(0, len(x) - n, h):
        s = x[i:i + n] - x[i:i + n].mean()
        if np.sqrt((s * s).mean()) < loud:
            continue
        a = np.fft.irfft(np.abs(np.fft.rfft(s * np.hanning(n), 4 * n)) ** 2)[:n]
        lo, hi = sr // 340, sr // 70
        k = lo + int(np.argmax(a[lo:hi]))
        if a[k] > .5 * a[0]:
            f.append(sr / k)
    if len(f) < 10:
        return None
    st = 12 * np.log2(np.array(f) / np.median(f))
    return np.median(f), np.percentile(st, 90) - np.percentile(st, 10)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("wav", nargs="+")
    p.add_argument("--words", type=int, nargs="+", help="words spoken, one number per file, in order")
    a = p.parse_args()
    if a.words and len(a.words) != len(a.wav):
        p.error("--words needs one number per file")
    print(f"{'file':32} {'secs':>6} {'w/s':>5} {'silence':>8} {'pauses':>7} {'median':>7} {'longest':>8} {'pitch':>7} {'spread':>7}")
    bad = 0
    for i, path in enumerate(a.wav):
        try:
            x, sr = load(path)
            t = len(x) / sr
            if t < 1 or np.abs(x).max() < 100:
                raise ValueError("too short or silent")
        except (OSError, EOFError, ValueError, wave.Error) as err:
            print(f"error: {path}: {err}", file=sys.stderr)
            bad = 1
            continue
        s = silences(x, sr)
        inner = [d for b, d in s if b > .05 and b + d < t - .05]
        f = pitch(x, sr)
        name = os.path.join(os.path.basename(os.path.dirname(path)), os.path.basename(path))[-32:]
        print(f"{name:32} {t:6.1f} {f'{a.words[i] / t:.2f}' if a.words else '-':>5} {100 * sum(d for _, d in s) / t:7.0f}% {len(inner):7} "
              f"{np.median(inner) if inner else 0:6.2f}s {max(inner or [0]):7.2f}s "
              f"{f'{f[0]:.0f}Hz' if f else '-':>7} {f'{f[1]:.1f}st' if f else '-':>7}")
    return bad


if __name__ == "__main__":
    sys.exit(main())
