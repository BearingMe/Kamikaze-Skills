# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "soundfile"]
# ///
"""Remove noise from voice recordings with RE-USE, and measure what changed.

  clean.py --dir <tools> --backend <backend> --out <folder> recording.wav [more.wav ...]

Writes <folder>/<name>.wav with the same length, sample rate and channels, in 24 bits. Nothing is cut, equalized or levelled.
"""
import argparse, subprocess, sys
from pathlib import Path

import numpy as np
import soundfile as sf


def levels(sound, rate):
    """(voice, noise) in dB: the loud moments, and the quietest tenth"""
    step = int(rate * .05)
    mono = sound.mean(axis=1)
    power = (mono[:len(mono) // step * step].reshape(-1, step) ** 2).mean(axis=1)
    return 10 * np.log10(np.percentile(power, 90) + 1e-12), 10 * np.log10(np.percentile(power, 10) + 1e-12)


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recordings", nargs="+", type=Path)
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--backend", required=True)
    parser.add_argument("--out", required=True, type=Path, help="folder for the clean files")
    parser.add_argument("--model", type=Path, help="default: the standard one get_model.py installs")
    args = parser.parse_args()

    model = args.model or args.dir / "audio.cpp/models/RE-USE-GGUF/reuse-nemotronlabs-f32.gguf"
    if not model.is_file():
        sys.exit(f"ERROR: no model at {model}. Run get_model.py")
    runner = next(Path(__file__).resolve().parents[2].glob("*use-audio-cpp/scripts/run.py"), None)
    if not runner:
        sys.exit("ERROR: this script needs the use-audio-cpp skill in the same skills folder")

    jobs, targets = [], set()
    for source in args.recordings:                                      # check everything before the first job
        target = args.out / f"{source.stem}.wav"
        try:
            info = sf.info(source)
        except (sf.LibsndfileError, OSError):
            info = None
        if not source.is_file():
            sys.exit(f"ERROR: no file {source}")
        if not info or info.format not in ("WAV", "WAVEX"):
            sys.exit(f"ERROR: {source} is not a WAV. Convert it: ffmpeg -i <file> -vn -c:a pcm_s24le <name>.wav")
        if not 8000 <= info.samplerate <= 48000:
            sys.exit(f"ERROR: {source} has {info.samplerate} Hz; the model takes 8000 to 48000. Convert it: ffmpeg -i <file> -ar 48000 <name>.wav")
        if target.resolve() == source.resolve():
            sys.exit(f"ERROR: that would overwrite {source}. Choose another --out folder")
        if target in targets:
            sys.exit(f"ERROR: two recordings are named {source.stem}. Clean them into different folders")
        targets.add(target)
        jobs.append((source, target, info))
    args.out.mkdir(parents=True, exist_ok=True)

    failed = False
    for source, target, info in jobs:
        limit = 120 + info.duration * info.channels * (30 if args.backend == "cpu" else 2)
        done = subprocess.run([sys.executable, str(runner), "--dir", str(args.dir), "--timeout", str(int(limit)), "--",
                               "--task", "s2s", "--family", "reuse", "--model", str(model), "--backend", args.backend,
                               "--audio", str(source), "--out", str(target), "--out-format", "pcm24",
                               # The whole file at once fails on some graphics cards.
                               "--request-option", "audio_chunk_duration_sec=10", "--request-option", "audio_chunk_overlap_sec=1"],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode:
            sys.exit(f"ERROR: {source}: " + "\n".join((done.stdout + done.stderr).strip().splitlines()[-4:]))
        (before, rate), (after, new_rate) = sf.read(source, always_2d=True), sf.read(target, always_2d=True)
        (voice, noise), (new_voice, new_noise) = levels(before, rate), levels(after, new_rate)
        notes = []
        if new_rate != rate or after.shape != before.shape:
            notes.append(f"the shape changed from {before.shape} at {rate} Hz to {after.shape} at {new_rate} Hz")
        if voice < -70:
            notes.append("the recording has almost no sound")
        elif voice - new_voice > 6:
            notes.append(f"the voice got {voice - new_voice:.0f} dB quieter: it may have been taken for noise")
        if np.abs(after).max() >= .999 > np.abs(before).max():
            notes.append("the result reaches the limit and may distort")
        failed |= bool(notes)
        print(f"{'CHECK' if notes else 'OK':6}{target}  {info.duration:.1f}s  quiet moments, below the voice: "
              f"{voice - noise:.0f} dB > {new_voice - new_noise:.0f} dB" + "".join(f"\n      {note}" for note in notes))
    print("Measured, not heard. Compare the words before and after, then ask a person to listen.")
    sys.exit(2 if failed else 0)


if __name__ == "__main__":
    main()
