# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "soundfile"]
# ///
"""Emotion of each phrase of a recording, with abrupt changes marked.

  moods.py --dir <tools> --model <model.gguf> --backend <backend> narration.wav other.wav
  moods.py ... --lines lines.txt takes/7 takes/21      a folder of line_1.wav, line_2.wav... is one narration, in order

If name.json lies beside name.wav, with [{"word", "start", "end"}] in seconds, the words of each phrase are shown.
"""
import argparse, json, re, subprocess, sys, tempfile
from pathlib import Path

import numpy as np
import soundfile

EMOTIONS = ["anger", "disgust", "fear", "joy", "neutral", "sadness"]
# For each family: request options, the change that counts as a jump
QUESTIONS = {
    "qwen_audio_jev": (["--text", "What emotion does the speaker express?", "--request-option", "decision_type=choice",
                        "--request-option", "criteria=" + json.dumps(EMOTIONS)], .75),
    "lfm_d1_omni": (["--request-option", "questions=" + json.dumps({"q": {
        "type": "choice", "instructions": "How does the voice sound?",
        "criteria": {"anger": "Angry voice", "disgust": "Disgusted voice", "fear": "Fearful voice", "joy": "Happy voice",
                     "neutral": "Neutral voice", "sadness": "Sad voice"}}})], .5),
}


def phrases(sound, rate, seconds):
    """Cut about every `seconds`, at the quietest point near each cut."""
    count = max(1, round(len(sound) / rate / seconds))
    window = rate // 50
    level = np.convolve(np.abs(sound), np.ones(window) / window, "same")
    cuts, reach = [0], int(len(sound) / count * .3)
    for number in range(1, count):
        middle = number * len(sound) // count
        cuts.append(middle - reach + int(np.argmin(level[middle - reach:middle + reach])))
    return list(zip(cuts, [*cuts[1:], len(sound)]))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recordings", nargs="+", type=Path, help="recordings, or folders of line_N.wav")
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--backend", required=True)
    parser.add_argument("--lines", type=Path, help="text of line_1.wav, line_2.wav..., one per line")
    parser.add_argument("--seconds", type=float, default=4, help="length of a phrase")
    parser.add_argument("--jump", type=float, help="change from the phrase before that is marked, 0 to 1. Default: 0.75 for Jev, 0.5 for d1")
    parser.add_argument("--json", type=Path, help="also write every number here")
    args = parser.parse_args()

    family = "qwen_audio_jev" if "jev" in args.model.name.lower() else "lfm_d1_omni" if "d1" in args.model.name.lower() else None
    if not family or not args.model.is_file():
        sys.exit(f"ERROR: {args.model} is not a Jev or d1-Omni model file")
    question, limit = QUESTIONS[family]
    limit = args.jump if args.jump is not None else limit
    runner = next(Path(__file__).resolve().parents[2].glob("*use-audio-cpp/scripts/run.py"), None)
    if not runner:
        sys.exit("ERROR: this script needs the use-audio-cpp skill in the same skills folder")
    lines = []
    if args.lines:
        lines = [" ".join(re.sub(r"<\|.*?\|>", " ", line).split()) for line in args.lines.read_text(encoding="utf-8-sig").splitlines()]
        lines = [line for line in lines if line]

    number_of = lambda path: int(re.fullmatch(r"line_(\d+)", path.stem)[1])
    narrations = []                                                     # (name, its files in order)
    for item in args.recordings:
        files = sorted((f for f in item.glob("line_*.wav") if re.fullmatch(r"line_\d+", f.stem)), key=number_of) if item.is_dir() else [item]
        if not files:
            sys.exit(f"ERROR: no line_1.wav, line_2.wav... in {item}. Give other files by name")
        narrations.append((item, files))

    rows, seconds = [], 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        room = Path(temporary)
        (room / "in").mkdir()
        for index, (item, files) in enumerate(narrations):
            clips = []
            for file in files:
                try:
                    sound, rate = soundfile.read(file, dtype="float32", always_2d=True)
                except (OSError, soundfile.LibsndfileError) as error:
                    sys.exit(f"ERROR: {file}: {error}. Convert it: ffmpeg -i <file> -vn -c:a pcm_s16le <name>.wav")
                sound, words = sound.mean(axis=1), []
                if file.with_suffix(".json").is_file():
                    found = json.loads(file.with_suffix(".json").read_text(encoding="utf-8"))
                    words = found if isinstance(found, list) and found and isinstance(found[0], dict) and {"word", "start", "end"} <= set(found[0]) else []
                for first, last in phrases(sound, rate, args.seconds):
                    clip, start, end = sound[first:last], first / rate, last / rate
                    said = " ".join(w["word"] for w in words if start <= (w["start"] + w["end"]) / 2 < end)
                    if not said and item.is_dir() and number_of(file) <= len(lines) and first == 0:
                        said = lines[number_of(file) - 1]
                    row = {"narration": index, "file": str(file), "start": round(start, 2), "end": round(end, 2), "text": said}
                    rows.append(row)
                    level = float(np.sqrt((clip ** 2).mean())) if len(clip) else 0
                    if level < .001 or len(clip) < .5 * rate:           # the model would name an emotion for silence too
                        continue
                    row["id"] = f"{len(rows):05}"
                    seconds += end - start
                    clips.append((row["id"], clip, rate))
            # One level for the whole narration: recordings can be compared, and a louder phrase stays louder.
            gain = .07 / np.sqrt(np.mean(np.concatenate([clip for _, clip, _ in clips]) ** 2)) if clips else 1
            for name, clip, rate in clips:
                soundfile.write(room / "in" / f"{name}.wav", np.clip(clip * gain, -1, 1), rate, subtype="PCM_16")
        if not any("id" in row for row in rows):
            sys.exit("ERROR: nothing but silence")
        answers = room / "answers.json"
        done = subprocess.run([sys.executable, str(runner), "--dir", str(args.dir), "--timeout", str(int(90 + 3 * seconds)), "--",
                               "--task", "cls", "--family", family, "--model", str(args.model), "--backend", args.backend, *question,
                               "--batch-audio-dir", str(room / "in"), "--batch-manifest-out", str(answers)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode or not answers.is_file():
            sys.exit("ERROR: " + "\n".join((done.stdout + done.stderr).strip().splitlines()[-4:]))
        heard = {r["id"]: next(iter(r["custom_schema_output"]["data"]["answers"].values()))["probabilities"]
                 for r in json.loads(answers.read_text(encoding="utf-8"))["requests"]}

    for index, (item, files) in enumerate(narrations):
        print(f"\n{item}")
        before, moods, changes = None, [], []
        for row in (r for r in rows if r["narration"] == index):
            place = f"{Path(row['file']).stem + ' ' if item.is_dir() else ''}{row['start']:.1f}-{row['end']:.1f}"
            mood = heard.get(row.pop("id", None))
            if not mood:
                print(f"  {place:<20}(silent or too short)")
                continue
            row["emotion"] = {name: round(mood[name], 3) for name in EMOTIONS}
            row["change"] = None if before is None else round(sum(abs(mood[name] - before[name]) for name in EMOTIONS) / 2, 3)
            row["jump"] = row["change"] is not None and row["change"] >= limit
            before = mood
            moods.append(mood)
            if row["change"] is not None:
                changes.append(row["change"])
            top = max(mood, key=mood.get)
            change = "" if row["change"] is None else f"{row['change']:.2f}"
            print(f"  {place:<20}{top:<8} {mood[top]:.2f}  {change:>4}  {'JUMP' if row['jump'] else '':<5} {row['text']}".rstrip())
        if moods:
            mean = sorted(((float(np.mean([m[name] for m in moods])), name) for name in EMOTIONS), reverse=True)
            print("  average: " + ", ".join(f"{name} {value:.2f}" for value, name in mean if value >= .05)
                  + (f". Typical change: {np.median(changes):.2f}. Jumps: {sum(c >= limit for c in changes)}" if changes else ""))
    if args.json:
        args.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
