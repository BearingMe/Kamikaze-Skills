# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "soundfile"]
# ///
"""Take the lead-in away from takes that were recorded with takes.py --lead-in. The cut is in the silence after it, and the words move with it.

  cut_lead_in.py takes/21 takes/42 --out cut          writes cut/21/line_1.wav and line_1.json, and the rest. The takes stay as they are

Beside each take it needs its words, line_1.json: [{"word", "start", "end"}], from a speech-to-text skill that was given takes/lines-with-lead-in.txt.
"""
import argparse, json, re, sys
from pathlib import Path

import numpy as np, soundfile as sf

KEEP = .3                                                 # seconds of silence that stay before the first word


def plain(word):
    return "".join(re.findall(r"\w", word.casefold()))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    q = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    q.add_argument("folders", nargs="+", type=Path); q.add_argument("--out", required=True, type=Path); a = q.parse_args(); left = 0
    for folder in a.folders:
        recipe = folder / "recipe.json"
        said = json.loads(recipe.read_text(encoding="utf-8")).get("lead_in") if recipe.is_file() else None
        if not said:
            sys.exit(f"ERROR: {folder} was not recorded with takes.py --lead-in: {'its recipe.json has none' if recipe.is_file() else 'it has no recipe.json'}")
        lead = [w for w in map(plain, said.split()) if w]
        for path in sorted(folder.glob("line_*.wav"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0)):
            words = path.with_suffix(".json")
            if not words.is_file():
                sys.exit(f"ERROR: no {words}. Transcribe the takes first, with the time of each word")
            w = json.loads(words.read_text(encoding="utf-8")); near = [i for i, v in enumerate(w[:len(lead) + 3]) if plain(v["word"]) == lead[-1]]
            if not near or near[-1] + 1 >= len(w):
                print(f"LOOK  {path}: \"{lead[-1]}\" was not heard at its start, so nothing was cut: {' '.join(v['word'] for v in w[:len(lead) + 3])}"); left += 1; continue
            i = min(near, key=lambda k: abs(k - len(lead) + 1)); x, rate = sf.read(path); x = x if x.ndim == 1 else x.mean(1); step = rate // 100
            low = np.fft.rfftfreq(len(x), 1 / rate); z = np.fft.irfft(np.fft.rfft(x) / np.sqrt(1 + (60 / np.maximum(low, 1)) ** 16), len(x))     # a hum below any voice hides the silence
            level = 20 * np.log10(np.sqrt((z[:len(z) // step * step].reshape(-1, step) ** 2).mean(1)) + 1e-7); quiet = level < max(np.percentile(level, 5) + 9, np.percentile(level, 90) - 34)
            a0, b0 = int((w[i]["start"] + w[i]["end"]) * 50), int((w[i + 1]["start"] + w[i + 1]["end"]) * 50) + 1; best, run = (0, a0), None
            for t in range(a0, min(b0, len(quiet))):                                               # the longest silence between the two words
                run = (run if run is not None else t) if quiet[t] else None
                if run is not None and t - run + 1 > best[0]: best = (t - run + 1, run)
            if best[0] < 6:
                print(f"LOOK  {path}: no silence between \"{w[i]['word']}\" and \"{w[i + 1]['word']}\", so nothing was cut. Record it with another seed"); left += 1; continue
            end = (best[0] + best[1]) / 100; cut = max(best[1] / 100, end - KEEP); y = x[int(cut * rate):].copy(); f = int(.015 * rate); y[:f] *= np.linspace(0, 1, f)
            target = a.out / folder.name / path.name; target.parent.mkdir(parents=True, exist_ok=True); sf.write(target, y, rate, subtype="PCM_16")
            target.with_suffix(".json").write_text(json.dumps([{**v, "start": round(max(0, v["start"] - cut), 3), "end": round(v["end"] - cut, 3)} for v in w[i + 1:]], ensure_ascii=False), encoding="utf-8")
            print(f"{target}: {len(y) / rate:.1f} s, begins with \"{' '.join(v['word'] for v in w[i + 1:i + 5])}\" after {end - cut:.2f} s of silence")
    sys.exit(1 if left else 0)


if __name__ == "__main__":
    main()
