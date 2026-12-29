# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "praat-parselmouth"]
# ///
"""Measure takes and point out the suspicious ones. It finds bad takes, it cannot tell which one is good.

  measure.py takes/7 takes/21 takes/42 --voice voice.wav --lines lines.txt        folders made by takes.py
  measure.py voices/*/line_1.wav                                                 any WAV files

  pitch     how high the voice sits, in Hz
  from ref  distance from the reference voice, in semitones. Without --voice, from the middle of all takes
  lift      how far the stressed words rise, in semitones. Low is flat
  speed     letters a second, pauses left out
  level     loudness of the speech in dB, against the middle of all takes
  silence   share of the take that is silent, and the longest pause inside it
  FIRST SOUND CUT?   less than 50 ms of silence before the first word, so its beginning may be missing. A transcript of the take alone does not
                     show it. Often nothing is missing, but only a take with --lead-in, or a person, can tell
"""
import argparse, re, sys
from pathlib import Path
import numpy as np
import parselmouth


def study(path):
    sound = parselmouth.Sound(str(path)).convert_to_mono()
    samples, rate = sound.values[0], sound.sampling_frequency
    low = np.fft.rfftfreq(len(samples), 1 / rate)                       # a hum below any voice hides the pauses
    samples = np.fft.irfft(np.fft.rfft(samples) / np.sqrt(1 + (60 / np.maximum(low, 1)) ** 16), len(samples))
    if sound.duration < .3 or np.abs(samples).max() < .01:
        raise ValueError("silent or almost empty")
    size = int(rate / 100)
    level = np.sqrt((samples[:len(samples) // size * size].reshape(-1, size) ** 2).mean(1))
    loud = np.flatnonzero(level > np.percentile(level, 95) * .03)
    gaps = np.diff(loud) / 100
    quiet = gaps[gaps >= .12].sum()
    track = sound.to_pitch_ac(time_step=.01, pitch_floor=65, pitch_ceiling=400, voicing_threshold=.6)
    hertz = track.selected_array["frequency"]
    hertz = hertz[hertz > 0]
    if len(hertz) < 8:
        raise ValueError("no clear voice")
    middle = np.median(hertz)
    hertz = hertz[(hertz > .55 * middle) & (hertz < 1.9 * middle)]      # octave mistakes
    middle = np.median(hertz)
    talk = (loud[-1] - loud[0] + 1) / 100 - quiet
    return dict(seconds=sound.duration, pitch=middle, level=20 * np.log10(np.sqrt((level[level > np.percentile(level, 95) * .1] ** 2).mean())), lift=12 * np.log2(np.percentile(hertz, 95) / middle), talk=talk,
                silence=100 * (1 - talk / (len(level) / 100)), pause=gaps.max() if len(gaps) and gaps.max() >= .12 else 0,
                tail=len(level) / 100 - loud[-1] / 100, abrupt=level[-3:].max() > np.percentile(level, 95) * .3, sudden=bool((np.minimum(level[:5], level[1:6]) > np.percentile(level, 95) * .0316).any()))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("takes", nargs="+", type=Path, help="WAV files, or folders of takes")
    parser.add_argument("--voice", type=Path, help="the reference voice")
    parser.add_argument("--lines", type=Path, help="the recorded lines, to measure speed in line_N.wav files")
    args = parser.parse_args()

    number = lambda path: int(m[1]) if (m := re.fullmatch(r"line_(\d+)", path.stem)) else 0
    files = [f for take in args.takes for f in (sorted(take.glob("*.wav"), key=number) if take.is_dir() else [take])]
    lines = [l for l in args.lines.read_text(encoding="utf-8-sig").splitlines() if l.strip()] if args.lines else []
    letters = [len(re.findall(r"\w", re.sub(r"<\|.*?\|>", "", line))) for line in lines]
    rows, bad = [], 0
    for path in sorted(files, key=number):
        try:
            row = study(path)
        except (ValueError, OSError, parselmouth.PraatError) as error:
            print(f"BAD {path}: {str(error).splitlines()[0]}")
            bad += 1
            continue
        n = number(path)
        row.update(name="/".join(path.parts[-2:]), speed=letters[n - 1] / row["talk"] if 0 < n <= len(letters) else np.nan)
        rows.append(row)
    if not rows:
        sys.exit("ERROR: nothing to measure")
    base = study(args.voice)["pitch"] if args.voice else np.median([row["pitch"] for row in rows])
    speeds = [row["speed"] for row in rows if not np.isnan(row["speed"])]
    usual = np.median(speeds) if speeds else np.nan
    usual_level = np.median([row["level"] for row in rows])

    print(f"{'take':24}{'seconds':>8}{'pitch':>7}{'from ref':>9}{'lift':>6}{'speed':>7}{'level':>7}{'silence':>9}{'longest':>9}")
    for row in rows:
        away, notes = 12 * np.log2(row["pitch"] / base), []
        if abs(away) > 6:
            notes.append("ANOTHER VOICE?")
        if row["speed"] > 1.35 * usual:
            notes.append("WORDS MISSING?")
        if row["speed"] < .65 * usual:
            notes.append("EXTRA WORDS OR NOISE?")
        if row["pause"] > 2:
            notes.append("LONG SILENCE")
        if row["tail"] > 3:
            notes.append(f"STOPS TALKING, THEN {row['tail']:.0f} s OF SILENCE")
        if row["sudden"]:
            notes.append("FIRST SOUND CUT?")
        if row["abrupt"]:
            notes.append("ENDS ABRUPTLY?")
        speed = "-" if np.isnan(row["speed"]) else f"{row['speed']:.1f}"
        print(f"{row['name'][-23:]:24}{row['seconds']:8.1f}{row['pitch']:7.0f}{away:+9.1f}{row['lift']:6.1f}{speed:>7}{row['level'] - usual_level:+7.1f}{row['silence']:8.0f}%{row['pause']:8.2f}s  {'  '.join(notes)}")
    print("No mark does not mean good: check the words, then a person must listen.")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
