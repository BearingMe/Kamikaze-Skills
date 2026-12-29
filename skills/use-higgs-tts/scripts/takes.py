# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Check the lines, then record every line once per seed, always with the same voice.

  takes.py --lines lines.txt --check
  takes.py --dir <tools> --model <higgs.gguf> --backend <backend> --lines lines.txt --voice voice.wav --out takes --seeds 7 21 42
  takes.py ... --lines one-line.txt --out voices --seeds 10 20 30 40     no --voice: every seed invents another voice

  takes.py ... --lead-in "This was some time ago."                       says this first in every take. cut_lead_in.py takes it away

lines.txt has one block per line. The voice needs its exact transcript beside it: voice.wav and voice.txt.
Writes <out>/<seed>/line_N.wav, and recipe.json with everything needed to record it again.
Leave gaps between seeds: a take that runs on is recorded again with the next seed number.
Options for the model go after --, for example: -- --temperature 0.7
"""
import argparse, json, re, subprocess, sys, wave
from pathlib import Path

START = {"emotion": "affection amusement anger arousal awe bitterness confusion contemplation contentment determination disgust "
                    "elation enthusiasm fear helplessness longing pride relief sadness shame surprise",
         "style": "singing shouting whispering",
         "prosody": "speed_very_slow speed_slow speed_fast speed_very_fast pitch_low pitch_high expressive_high expressive_low"}
INLINE = {"prosody": "pause long_pause", "sfx": "cough laughter crying screaming burping humming sigh sniff sneeze"}
START = {f"{kind}:{name}" for kind, names in START.items() for name in names.split()}
INLINE = {f"{kind}:{name}" for kind, names in INLINE.items() for name in names.split()}
TAG = re.compile(r"<\|([^<>|]*)\|>")


def check(text):
    """(errors, warnings) of one line. Errors break a recording, warnings often spoil it."""
    errors, warnings, before = [], [], ""
    spoken = TAG.sub(" ", text)
    for tag in TAG.finditer(text):
        name, before, after = tag[1], TAG.sub("", text[:tag.start()]).rstrip(), text[tag.end():]
        if name not in START | INLINE:
            errors.append(f"tag {tag[0]} does not exist")
        elif name in START and before and before[-1] not in ".?!…:;\"”":
            warnings.append(f"{tag[0]} belongs at the start of a sentence")
        elif name.startswith("sfx:") and not re.match(r"\w", after):
            warnings.append(f"{tag[0]} needs its written sound right after it, with no space")
    if re.search(r"[<>|]", spoken):
        errors.append("broken tag: the form is <|category:name|>")
    if not re.search(r"\w", spoken):
        errors.append("no words: the model would invent some")
    if found := re.findall(r"\S*\d\S*", spoken):
        warnings.append(f"write numbers as they are said: {' '.join(found)}")
    if found := sorted(set(re.findall(r"[%$€£&@#°+=/*_~^]", spoken))):
        warnings.append(f"write symbols as they are said: {' '.join(found)}")
    if re.search(r"[\[\]()]", spoken):
        warnings.append("brackets: square ones are read aloud, and asides in round ones fall flat. Use commas")
    if len({tag for tag in TAG.findall(text) if tag.startswith("emotion:")}) > 1:
        warnings.append("more than one emotion: the voice may change halfway")
    if len(spoken) > 400:
        warnings.append(f"{len(spoken)} characters: long lines lose words. Split it")
    return errors, warnings


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lines", required=True, type=Path)
    parser.add_argument("--check", action="store_true", help="only check the lines")
    parser.add_argument("--dir", type=Path, help="folder where tools are installed")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--backend")
    parser.add_argument("--voice", type=Path, help="WAV of the voice, with its transcript in a .txt beside it")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--seeds", type=int, nargs="+", default=[7, 21, 42])
    parser.add_argument("--lead-in", help="a short sentence in the language of the lines, said before each one, so that no line loses its first sound")
    split = sys.argv.index("--") if "--" in sys.argv else len(sys.argv)
    args, extra = parser.parse_args(sys.argv[1:split]), sys.argv[split + 1:]

    lines = [line.strip() for line in args.lines.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if not lines:
        sys.exit(f"ERROR: {args.lines} is empty")
    if args.lead_in:
        args.lead_in = args.lead_in.strip()
        if TAG.search(args.lead_in) or args.lead_in[-1:] not in tuple(".!?。！？"):
            sys.exit("ERROR: --lead-in is one plain sentence with its full stop, without tags")
        lines = [f"{args.lead_in} {line}" for line in lines]              # no pause tag between them: with one voice it brought endless silence in 5 of 6 takes
    broken = False
    for number, line in enumerate(lines, 1):
        errors, warnings = check(line)
        broken |= bool(errors)
        for kind, notes in (("ERROR", errors), ("warning", warnings)):
            for note in notes:
                print(f"line {number}  {kind}: {note}")
    if broken:
        sys.exit("ERROR: fix the lines above. Nothing was recorded.")
    print(f"{len(lines)} lines checked")
    if args.check:
        return

    if missing := [name for name in ("dir", "model", "backend", "out") if not getattr(args, name)]:
        parser.error("missing --" + ", --".join(missing))
    if not args.model.is_file():
        sys.exit(f"ERROR: no model at {args.model}")
    runner = next(Path(__file__).resolve().parents[2].glob("*use-audio-cpp/scripts/run.py"), None)
    if not runner:
        sys.exit("ERROR: this script needs the use-audio-cpp skill in the same skills folder")
    voice, said = [], ""
    if args.voice:
        try:
            wave.open(str(args.voice)).close()
        except (OSError, EOFError, wave.Error) as error:
            sys.exit(f"ERROR: {args.voice} is not a plain WAV ({error}). Convert it: ffmpeg -i <file> -ac 1 -c:a pcm_s16le voice.wav")
        transcript = args.voice.with_suffix(".txt")
        if not transcript.is_file():
            sys.exit(f"ERROR: write exactly what the voice says in {transcript}")
        said = " ".join(transcript.read_text(encoding="utf-8-sig").split())
        voice = ["--voice-ref", str(args.voice), "--reference-text", said]
    elif len(lines) > 1:
        sys.exit("ERROR: without --voice every line would get another voice. Find a voice first, with one line.")

    # About 12 characters a second, 25 tokens a second. The cap leaves room for slow voices and stops a runaway take early.
    cap = max(400, int(max(len(TAG.sub("", line)) + 12 * len(TAG.findall(line)) for line in lines) / 12 * 25 * 2.5))
    options = ["--request-option", "retry_on_token_limit=true", *extra]
    if "--max-tokens" not in extra:
        options += ["--max-tokens", str(cap)]
    job = ["--task", "clon" if voice else "tts", "--family", "higgs_audio_tts", "--model", str(args.model), "--backend", args.backend,
           *voice, *options]

    def record(seed, *what, count=1):
        done = subprocess.run([sys.executable, str(runner), "--dir", str(args.dir), "--timeout", str(60 + 90 * count), "--",
                               *job, "--seed", str(seed), *what], capture_output=True, text=True, encoding="utf-8", errors="replace")
        reasons = [line for line in (done.stdout + done.stderr).splitlines() if "failed" in line or "ERROR" in line]
        return done.returncode == 0, " ".join(reasons)[:300]

    if any(seed + 1 in args.seeds for seed in args.seeds):
        print("warning: seeds next to each other can give the same take. Leave gaps: 10 20 30")
    if args.lead_in:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "lines-with-lead-in.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    failed = []
    for seed in args.seeds:
        folder = args.out / str(seed)
        if any(folder.glob("line_*.wav")):
            sys.exit(f"ERROR: {folder} already has takes. Use another --out or seed.")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "recipe.json").write_text(json.dumps({"model": args.model.name, "seed": seed, "voice": str(args.voice or ""), "voice_text": said,
            "options": options, "lead_in": args.lead_in, "lines": lines}, ensure_ascii=False, indent=1), encoding="utf-8")
        text = folder / "lines.txt"
        text.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        good, reason = record(seed, "--batch-text-file", str(text), "--out-dir", str(folder), count=len(lines))
        if not good:
            # One bad line loses the whole batch, so record them one by one and keep the good ones.
            for number, line in enumerate(lines, 1):
                path = folder / f"line_{number}.wav"
                if not path.is_file():
                    good, reason = record(seed, "--text", line, "--out", str(path))
                    if not good:
                        path.unlink(missing_ok=True)
                        failed.append(f"seed {seed} line {number}: {reason}")
        text.unlink()
        have = sum((folder / f"line_{number}.wav").is_file() for number in range(1, len(lines) + 1))
        print(f"seed {seed}: {have} of {len(lines)} lines in {folder}", flush=True)
    for item in failed:
        print(f"FAILED {item}")
    if args.lead_in:
        print(f"Now transcribe the takes against {args.out / 'lines-with-lead-in.txt'}, run cut_lead_in.py, and measure.py on what it wrote.")
    else:
        print("Now run measure.py, and compare what each take says with its line.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
