# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "soundfile"]
# ///
"""A generated voice as if somebody recorded it in a small quiet room: a little warmth, softer loud words, a short room, and the sound of that room
instead of digital silence. The words and their times stay.

  uv run room.py narration.wav --out narration-room.wav
  uv run room.py narration.wav --out narration-room.wav --wet 0.05 --room -72        less of it

Give it the narrator alone: a clip of a real interview has its own room. Compare both files by ear, or let the user do it: a script cannot hear.
"""
import argparse, shutil, subprocess, sys, tempfile
from pathlib import Path

import numpy as np, soundfile as sf

R = 48000


def loudness(path, ffmpeg):
    said = subprocess.run([ffmpeg, "-hide_banner", "-nostdin", "-i", str(path), "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    try:
        return float(said.rsplit("I:", 1)[1].split("LUFS")[0])
    except (IndexError, ValueError):
        sys.exit(f"error: cannot measure {path}. Is it a sound file, and not silent?")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("voice"); p.add_argument("--out", required=True); p.add_argument("--ffmpeg", default="ffmpeg")
    p.add_argument("--wet", type=float, default=.09, help="how much of the room, 0 to 0.3 (default 0.09)")
    p.add_argument("--room", type=float, default=-66, help="level of the sound of the room, in dB (default -66)")
    p.add_argument("--lufs", type=float, help="loudness of the result. Default: as loud as it was")
    a = p.parse_args(); ffmpeg = shutil.which(a.ffmpeg) or sys.exit("error: FFmpeg not found. Install it, or give its path with --ffmpeg")
    if not Path(a.voice).is_file():
        sys.exit(f"error: no file {a.voice}")
    if not 0 <= a.wet <= .3:
        sys.exit("error: --wet goes from 0 to 0.3")
    level = loudness(a.voice, ffmpeg) if a.lufs is None else a.lufs; rng = np.random.default_rng(7)
    with tempfile.TemporaryDirectory() as box:
        warm, mixed = Path(box) / "warm.wav", Path(box) / "mixed.wav"
        done = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-y", "-i", a.voice, "-af", f"aresample={R},highpass=f=65,bass=g=2:f=170:w=0.6,equalizer=f=3200:t=q:w=1.2:g=-1.5,"
                               "deesser=i=0.25:f=0.55,acompressor=threshold=-24dB:ratio=2:attack=15:release=180:knee=6", "-ac", "1", "-c:a", "pcm_f32le", str(warm)], capture_output=True, text=True)
        if done.returncode:
            sys.exit(f"error: cannot read {a.voice}: {done.stderr.strip()[-300:]}")
        x = sf.read(warm)[0]; n = int(R * .32); t = np.arange(n) / R; fr = np.fft.rfftfreq(n, 1 / R)
        tail = np.fft.irfft(np.fft.rfft(rng.standard_normal(n) * 10 ** (-60 * t / .26 / 20)) / (1 + (fr / 3500) ** 2) * (fr > 150), n)     # gone after a quarter of a second
        tail[:int(.006 * R)] = 0; tail /= np.sqrt((tail ** 2).sum())
        for ms, g in ((7.1, .5), (11.3, -.38), (17.9, .3), (23.7, -.2)):                           # the nearest walls
            tail[int(ms / 1000 * R)] += g
        size = len(x) + n; y = (np.pad(x, (0, n)) + a.wet * np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(tail, size), size))[:len(x)]
        fr = np.fft.rfftfreq(size, 1 / R); air = np.fft.irfft(np.fft.rfft(rng.standard_normal(size)) / np.sqrt(1 + (fr / 220) ** 2) * (fr > 35), size)[:len(x)]
        air *= 10 ** (a.room / 20) / np.sqrt((air ** 2).mean()); sf.write(mixed, y, R, subtype="FLOAT")
        y = y * 10 ** ((level - loudness(mixed, ffmpeg)) / 20) + air
    high = float(np.abs(y).max()); y *= min(1, .89 / high); Path(a.out).parent.mkdir(parents=True, exist_ok=True); sf.write(a.out, y, R, subtype="PCM_24")
    print(f"{a.out}: {len(y) / R:.2f} s, {level:.1f} LUFS, peak {20 * np.log10(min(high, .89)):.1f} dB" + (", made softer because it was too loud for the file" if high > .89 else ""))


if __name__ == "__main__":
    main()
