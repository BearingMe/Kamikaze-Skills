# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy"]
# ///
"""Write down what recordings say, with the time of each word, and compare it with the script if there is one.

  listen.py --dir <tools> --model <whisper.gguf> --backend <backend> --language pt recording.wav
  listen.py ... --language pt --script script.txt narration.wav          one recording, the whole script
  listen.py ... --language pt --script lines.txt takes/7 takes/21        folders of line_N.wav, one line of the script each

Writes beside each recording:
  name.txt    what was heard
  name.json   [{"word", "start", "end", "sure"}], in seconds. With --script these are the script's own words, and
              "sure" is false where the word was not heard as written, or has digits, so its time is an estimate
"""
import argparse, difflib, json, os, re, shutil, subprocess, sys, tempfile, unicodedata
from pathlib import Path

import numpy as np


FRAME = .02                                                             # seconds


def read_wav(path):
    """(sample rate, seconds, loudness of each frame) of any WAV, also float ones"""
    with open(path, "rb") as file:
        if file.read(4) != b"RIFF" or file.seek(8) != 8 or file.read(4) != b"WAVE":
            raise ValueError("not a WAV file. Convert it: ffmpeg -i <file> -vn -c:a pcm_s16le <name>.wav")
        rate = None
        while len(head := file.read(8)) == 8:
            size = int.from_bytes(head[4:], "little")
            if head[:4] == b"fmt ":
                body = file.read(size + size % 2)
                kind, channels, rate, bits = (int.from_bytes(body[a:b], "little") for a, b in ((0, 2), (2, 4), (4, 8), (14, 16)))
                if kind == 0xFFFE:                                      # "extensible": the real kind comes later
                    kind = int.from_bytes(body[24:26], "little")
            elif head[:4] == b"data" and rate:
                data, width = file.read(size), bits // 8
                data = data[:len(data) // (width * channels) * width * channels]
                if kind == 3 and width in (4, 8):
                    sound = np.frombuffer(data, f"<f{width}").astype("f4")
                elif kind == 1 and width in (2, 4):
                    sound = np.frombuffer(data, f"<i{width}").astype("f4") / 2 ** (bits - 1)
                elif kind == 1 and width == 3:                          # the top two bytes are enough
                    sound = np.frombuffer(data, "u1").reshape(-1, 3)[:, 1:].copy().view("<i2").ravel().astype("f4") / 2 ** 15
                else:
                    raise ValueError("unusual WAV format. Convert it: ffmpeg -i <file> -c:a pcm_s16le <name>.wav")
                sound = sound.reshape(-1, channels).mean(axis=1)
                step = int(rate * FRAME)
                frames = sound[:len(sound) // step * step].reshape(-1, step)
                return rate, len(sound) / rate, np.sqrt((frames ** 2).mean(axis=1))
            else:
                file.seek(size + size % 2, 1)
    raise ValueError("broken WAV file")


def fix_times(words, loudness):
    """Whisper is often a little off around a pause. Move those starts and ends to where the sound starts and stops."""
    if not len(loudness) or not loudness.max():
        return
    loud = loudness > np.percentile(loudness, 95) * 10 ** (-32 / 20)
    pause = round(.16 / FRAME)
    for before, word in zip([None, *words], words):
        start, end = int(word["start"] / FRAME), min(len(loud), int(word["end"] / FRAME))
        floor = int(before["start"] / FRAME) + 1 if before else 0
        while start < end - 1 and not loud[start]:                      # starts in the pause
            start += 1
        onset = start
        while onset > floor and loud[max(floor, onset - 3):onset].any():
            onset -= 1
        while onset < start and not loud[onset]:
            onset += 1
        quiet = onset - pause >= floor and not loud[onset - pause:onset].any()
        if (quiet or not before) and start < end - 1 and start - onset <= .4 / FRAME:
            word["start"] = round(onset * FRAME, 3)
            if before:
                before["end"] = min(before["end"], word["start"])
    for word, after in zip(words, [*words[1:], None]):
        limit = min(len(loud), int(after["start"] / FRAME)) if after else len(loud)
        first, end = int(word["start"] / FRAME), int(word["end"] / FRAME)
        while end < limit and loud[end:min(end + pause, limit)].any():
            end += 1
        while end - 1 > first and end <= len(loud) and not loud[end - 1]:
            end -= 1
        if end - 1 > first:
            word["end"] = round(min(end * FRAME, after["start"] if after else end * FRAME), 3)


def plain(word):
    return "".join(c for c in unicodedata.normalize("NFKC", word).lower() if c.isalnum())


def match(script, heard):
    """The script's words with times taken from the heard ones, and the differences."""
    a, b = [plain(w) for w in script], [plain(w["word"]) for w in heard]
    words, missing, extra, differs = [None] * len(a), [], [], []
    for kind, a1, a2, b1, b2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        said, wrote = " ".join(w["word"] for w in heard[b1:b2]), " ".join(script[a1:a2])
        if kind == "equal":
            for i, j in zip(range(a1, a2), range(b1, b2)):
                words[i] = (heard[j]["start"], heard[j]["end"], True)
        elif kind == "insert":
            extra.append(said)
        elif kind == "delete":
            missing.append(wrote)
        else:
            x, y = "".join(a[a1:a2]), "".join(b[b1:b2])
            same = x == y                                               # only split in another way: "late-night", "late night"
            if not same:
                # "1.299" against its spoken words shares no letters, and is fine
                number = re.search(r"\d", x + y) and min(a2 - a1, b2 - b1) <= 4 and max(a2 - a1, b2 - b1) <= 15
                alike = difflib.SequenceMatcher(None, x, y, autojunk=False).ratio() >= .5
                if max(a2 - a1, b2 - b1) >= 3 and not number and not alike:
                    missing.append(f"{wrote} (heard: {said})")
                else:
                    differs.append(f"{wrote} > {said}")
            start, end, total, done = heard[b1]["start"], heard[b2 - 1]["end"], max(1, len(x)), 0
            for i in range(a1, a2):
                words[i] = (start + (end - start) * done / total, start + (end - start) * (done + len(a[i])) / total, same)
                done += len(a[i])
    # Words nobody heard share the gap between their neighbours.
    i = 0
    while i < len(words):
        if words[i]:
            i += 1
            continue
        j = next((k for k in range(i, len(words)) if words[k]), len(words))
        before = words[i - 1][1] if i else (words[j][0] if j < len(words) else 0)
        after = words[j][0] if j < len(words) else before
        step = max(0, after - before) / (j - i)
        for k in range(i, j):
            words[k] = (before + step * (k - i), before + step * (k - i + 1), False)
        i = j
    timed = [{"word": w, "start": round(s, 3), "end": round(e, 3), "sure": sure} for w, (s, e, sure) in zip(script, words)]
    return timed, missing, extra, differs


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("recordings", nargs="+", type=Path, help="WAV files, or folders of them")
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--backend", required=True)
    parser.add_argument("--language", required=True, help="two letters: en, pt, es, de, fr, ja")
    parser.add_argument("--script", type=Path, help="text that should be heard")
    parser.add_argument("--clean", action="store_true", help="leave out hesitations and write numbers as digits (CrisperWhisper only)")
    args = parser.parse_args()

    if not re.fullmatch(r"[a-z]{2,3}", args.language):
        sys.exit(f"ERROR: --language takes the short code: pt, not {args.language}")
    if not args.model.is_file():
        sys.exit(f"ERROR: no model at {args.model}")
    runner = next(Path(__file__).resolve().parents[2].glob("*use-audio-cpp/scripts/run.py"), None)
    if not runner:
        sys.exit("ERROR: this script needs the use-audio-cpp skill in the same skills folder")

    order = lambda path: [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", path.name)]
    files = [f for item in args.recordings for f in (sorted(item.glob("*.wav"), key=order) if item.is_dir() else [item])]
    if not files:
        sys.exit("ERROR: no WAV files there")
    info = {}
    for file in files:
        try:
            info[file] = read_wav(file)
        except (OSError, ValueError) as error:
            sys.exit(f"ERROR: {file}: {error}")

    scripts = {}
    if args.script:
        lines = [re.sub(r"<\|.*?\|>", " ", line).split() for line in args.script.read_text(encoding="utf-8-sig").splitlines()]
        lines = [line for line in lines if any(plain(word) for word in line)]
        for file in files:
            number = re.fullmatch(r"line_(\d+)", file.stem)
            if number and 0 < int(number[1]) <= len(lines):
                words = lines[int(number[1]) - 1]
            elif not number and len(files) == 1:
                words = [word for line in lines for word in line]
            else:
                sys.exit(f"ERROR: which line of the script is {file}? Name the files line_1.wav, line_2.wav, or give one file")
            joined = []
            for word in words:                                          # a lone dash or quote belongs to the word before it
                if plain(word) or not joined:
                    joined.append(word)
                else:
                    joined[-1] += " " + word
            scripts[file] = joined

    counts = dict.fromkeys(("OK", "CHECK", "BAD", "HEARD", "NO SPEECH"), 0)
    # Every file goes in one job under its own name, so the model loads once.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        room = Path(temporary)
        (room / "in").mkdir()
        for number, file in enumerate(files):
            shutil.copyfile(file, room / "in" / f"{number:05}.wav")
        seconds = sum(length for _, length, _ in info.values())
        done = subprocess.run([sys.executable, str(runner), "--dir", str(args.dir), "--timeout", str(int(90 + 6 * seconds)), "--",
                               "--task", "asr", "--family", "crisperwhisper", "--model", str(args.model), "--backend", args.backend,
                               "--request-option", f"language={args.language}",
                               "--request-option", f"transcription_mode={'intended' if args.clean else 'verbatim'}",
                               "--batch-audio-dir", str(room / "in"), "--text-out", str(room / "t.txt"), "--words-out", str(room / "w.json")],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        # Silent files write no words, so the runner may complain about missing files after a good run.
        if done.returncode and "did not write" not in done.stdout + done.stderr:
            sys.exit("ERROR: " + "\n".join((done.stdout + done.stderr).strip().splitlines()[-4:]))

        for number, file in enumerate(files):
            text, words = room / f"t_{number:05}.txt", room / f"w_{number:05}.json"
            said = text.read_text(encoding="utf-8").strip() if text.is_file() else ""
            raw = json.loads(words.read_text(encoding="utf-8")) if words.is_file() else []
            rate, length, loudness = info[file]
            heard = [{"word": w["word"].strip(), "start": round(w["start_sample"] / rate, 3), "end": round(w["end_sample"] / rate, 3), "sure": True}
                     for w in raw if plain(w["word"]) and not re.fullmatch(r"\[.*\]", w["word"].strip())]
            if not len(loudness) or loudness.max() < .001:              # -60 dB: Whisper invents words on silence
                said, heard = "", []
            fix_times(heard, loudness)
            file.with_suffix(".txt").write_text(said + "\n", encoding="utf-8", newline="\n")
            name, notes = "/".join(file.parts[-2:]), []
            if not heard:
                file.with_suffix(".json").unlink(missing_ok=True)
                verdict = "NO SPEECH"
            elif file in scripts:
                heard, missing, extra, differs = match(scripts[file], heard)
                verdict = "BAD" if missing or extra else "CHECK" if differs else "OK"
                notes = [f"{kind}: {'; '.join(items)}" for kind, items in (("not heard", missing), ("added", extra), ("heard as", differs)) if items]
            else:
                verdict, notes = "HEARD", [said]
            if heard:
                for word in heard:
                    word["sure"] = word["sure"] and not re.search(r"\d", word["word"])
                file.with_suffix(".json").write_text(json.dumps(heard, ensure_ascii=False, indent=0), encoding="utf-8")
            counts[verdict] += 1
            print(f"{verdict:10}{name}  {length:.1f}s  " + "\n          ".join(notes))
    print(", ".join(f"{count} {verdict}" for verdict, count in counts.items() if count))


if __name__ == "__main__":
    main()
