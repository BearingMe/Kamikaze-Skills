# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "soundfile", "scipy"]
# ///
"""The sound of a film: the lead track, with the sounds of a list put on its words and shots.

  uv run mix.py --sound sound.md --times times.json --lead lead.wav --words lead.json --assets assets.md --out sound.wav

sound.md has a table with these columns, in any language around it:

  | Sound | From | Until | Level | How |
  |---|---|---|---|---|
  | m06 | start | 05.6 +0.1 | -24 | loop, fade 1.2 0.2 |
  | m03 | 05.3 "types the O" end | | -6 | |
  | m09 | start | end | -26, alone -16 | loop, fade 0 3 |

Sound   an id of assets.md, or a file. A video gives its sound
From    start, end, a shot, "words", or a shot and "words" said from there on. Then  end  for the end of that shot or of those words,
        and  +0.5  or  -0.2  seconds
Until   the same. Empty: the sound plays to its own end
Level   how loud beside the voice, in dB. 0 is as loud as the voice, -24 is a soft bed under it. "alone" is the level while nobody speaks
How     loop,  @ 12.5  to begin at that second of the file,  fade 0.5 1  for seconds in and out,  on hit  to put the loudest moment of
        the sound on From, not its first moment: a stamp, a click or a drum takes a little time to strike

Without a lead track, 0 is an ordinary speaking level. Prints JSON: where each sound fell and strikes ("hit"), how many dB louder or softer than the voice it is at
that moment ("beside_the_voice"), warnings, and the silences. Set the final loudness after this.
"""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path

import numpy as np, soundfile
from scipy.ndimage import uniform_filter1d
from scipy.signal import resample_poly

R = 48000
WHEN = re.compile(r'^(start|end)?\s*(\d+\.\d+)?\s*(?:["“](.+?)["”])?\s*(end)?\s*([+-]\s*\d+(?:\.\d+)?)?$')


def stop(message):
    sys.exit(f"error: {message}")


def text_of(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        stop(f"cannot read {path}: {error}")


def table(text, needed, name):
    """the rows of the first table that has the needed columns"""
    lines = [[c.strip() for c in line.strip().strip("|").split("|")] for line in text.splitlines() if line.strip().startswith("|")]
    for i, head in enumerate(lines):
        if set(needed) <= set(head):
            return [dict(zip(head, row + [""] * len(head))) for row in lines[i + 2:] if len(row) >= 2 and row != head]
    stop(f"{name} has no table with the columns {', '.join(needed)}")


def plain(word):
    return "".join(c for c in word.casefold() if c.isalnum())


def load(path, begin, ffmpeg):
    if not Path(path).is_file():
        stop(f"no file {path}")
    done = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-ss", str(begin), "-i", str(path), "-vn", "-ac", "2", "-ar", str(R), "-f", "f32le", "-"], capture_output=True)
    if done.returncode or not done.stdout:
        stop(f"no sound can be read from {path}, from second {begin}: {done.stderr.decode(errors='replace')[-200:]}")
    return np.frombuffer(done.stdout, "f4").reshape(-1, 2).copy()


def loudness(sound, share=.9):
    """in dB: how loud the louder moments are, in windows of 0.4 s. A short sound is one window"""
    power = (sound ** 2).mean(1); n = min(len(power), int(.4 * R))
    windows = [power[i:i + n].mean() for i in range(0, max(1, len(power) - n + 1), max(1, n // 2))]
    loud = [w for w in windows if w > max(windows) * 1e-3]
    return 10 * np.log10(np.quantile(loud, share) + 1e-12) if max(windows) > 1e-10 else -120.


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sound", required=True); parser.add_argument("--times", required=True); parser.add_argument("--out", required=True)
    parser.add_argument("--lead"); parser.add_argument("--words", help="JSON with the words of the lead track"); parser.add_argument("--assets", help="assets.md, to find files by id")
    parser.add_argument("--ffmpeg", default="ffmpeg")
    a = parser.parse_args()
    a.ffmpeg = shutil.which(a.ffmpeg) or stop("FFmpeg not found. Install it, or give its path with --ffmpeg")
    times = json.loads(text_of(a.times)); words = json.loads(text_of(a.words)) if a.words else []
    shots = {s["shot"]: s for s in times["shots"]}; total = round(max(s["end"] for s in times["shots"]) * R)
    files = {r["Asset"]: r["File"] for r in table(text_of(a.assets), ["Asset", "File"], a.assets)} if a.assets else {}
    out, warnings, report = np.zeros((total, 2), "f4"), [], []

    def when(text, row):
        found = WHEN.match(text.strip())
        if not found or not text.strip():
            stop(f'cannot read "{text}" in the row of {row}. Examples: start, 05.6 +0.1, "the words" end, 05.3 "the words"')
        edge, shot, said, last, shift = found.groups()
        if shot and shot not in shots:
            stop(f"no shot {shot} in {a.times}, in the row of {row}")
        at = 0. if edge == "start" else total / R if edge == "end" else shots[shot]["end" if last and not said else "start"] if shot else 0.
        if said:
            want, got = [plain(w) for w in said.split() if plain(w)], [plain(w["word"]) for w in words]
            hits = [i for i in range(len(got)) if got[i:i + len(want)] == want and words[i]["start"] >= at - .1]
            if not hits:
                stop(f'nobody says "{said}"{" from " + shot + " on" if shot else ""}, in the row of {row}' + ("" if words else ". Give the words with --words"))
            if len(hits) > 1 and not shot:
                warnings.append(f'"{said}" is said {len(hits)} times: {row} took the first, at {words[hits[0]]["start"]:.1f} s. Put the shot before it to choose')
            at = words[hits[0] + len(want) - 1]["end"] if last else words[hits[0]]["start"]
        return max(0., at + float((shift or "0").replace(" ", "")))

    base, lead = -23., np.zeros((0, 2), "f4")
    if a.lead:
        lead = load(a.lead, 0, a.ffmpeg); out[:min(total, len(lead))] += lead[:total]
        base = loudness(lead, .75)
        if abs(len(lead) - total) > .1 * R:
            warnings.append(f"the lead track has {len(lead) / R:.1f} s and the film {total / R:.1f} s")
    talk = np.zeros(total // 480 + 1, "f4")                                                       # 1 while somebody speaks, in steps of 10 ms
    for w in words:
        talk[int(w["start"] * 100):int(w["end"] * 100) + 1] = 1
    for i in range(1, len(words)):                                                                 # a breath between two words is not silence
        if words[i]["start"] - words[i - 1]["end"] < .5:
            talk[int(words[i - 1]["end"] * 100):int(words[i]["start"] * 100) + 1] = 1

    for r in table(text_of(a.sound), ["Sound", "From", "Level"], a.sound):
        name, how = r["Sound"], r.get("How", "")
        path = files.get(name) or (name if Path(name).suffix else stop(f"{name} is neither a file nor an asset with a file"))
        path = path if Path(path).is_file() or not a.assets else Path(a.assets).parent / path
        level = re.match(r"^([+-]?\d+(?:\.\d+)?)(?:\s*,\s*alone\s*([+-]?\d+(?:\.\d+)?))?$", r["Level"].replace("−", "-").replace(" dB", "")) or stop(f'cannot read the level "{r["Level"]}" of {name}. Examples: -24, or: -26, alone -16')
        begin = float((re.search(r"@\s*(\d+(?:\.\d+)?)", how) or [0, 0])[1]); fades = re.search(r"fade\s+(\d+(?:\.\d+)?)\s+(\d+(?:\.\d+)?)", how)
        rise, fall = (float(fades[1]), float(fades[2])) if fades else (.005, .03)
        start = when(r["From"], name); until = when(r["Until"], name) if r.get("Until") else None
        if until is not None and until <= start:
            stop(f"{name} would end at {until:.2f} s, before it starts at {start:.2f} s")
        x = load(path, begin, a.ffmpeg); own = len(x) / R
        k = R // 200; steps = np.sqrt((x[:len(x) // k * k].reshape(-1, k * 2) ** 2).mean(1)); hit = float(np.argmax(steps >= steps.max() * .7)) / 200 if len(steps) else 0.
        if "on hit" in how:
            if "loop" in how or hit > 1:
                stop(f"{name}: on hit is for a short sound that strikes once. This one is loudest after {hit:.1f} s: begin nearer to it with @")
            early = max(0., hit - start); start = max(0., start - hit)                             # at the very start of the film, what comes before the strike is cut
            x = x[round(early * R):]; own = len(x) / R; hit -= early
        long = (until if until is not None else min(start + own, total / R)) - start
        n = round(long * R)
        if n <= 0:
            stop(f"{name} would start at {start:.2f} s, after the film")
        gain = base + float(level[1]) - loudness(x[:n])
        if "loop" in how and len(x) < n:                                                           # joined with a short crossfade, or a click is heard at each turn
            k = min(int(.05 * R), len(x) // 4); ramp = np.linspace(0, 1, k, dtype="f4")[:, None]; turn = x[:-k].copy(); turn[:k] = turn[:k] * ramp + x[-k:] * (1 - ramp)
            x = np.concatenate([x[:-k]] + [turn] * (n // len(turn) + 1))
        elif len(x) < n - .05 * R:
            warnings.append(f"{name} ends after {own:.1f} s, {long - own:.1f} s before its row says. Add loop, or change Until")
        x = x[:n]; n = len(x); p, q = min(n, int(rise * R)), min(n, int(fall * R))
        volume = np.full(n, 10 ** (gain / 20), "f4")
        if level[2]:                                                                               # softer under the voice, with slow changes
            i = np.arange(n) // 480 + int(start * 100); speaks = uniform_filter1d(talk, 45)[np.minimum(i, len(talk) - 1)]
            volume *= 10 ** ((float(level[2]) - float(level[1])) * (1 - speaks) / 20)
        volume[:p] *= np.linspace(0, 1, p); volume[n - q:] *= np.linspace(1, 0, q)
        at = round(start * R); x = x[:total - at] * volume[:total - at, None]; out[at:at + len(x)] += x
        beside = None
        if hit < 1 and "loop" not in how:                                                          # a strike can be as loud as the word it falls on, though the whole sound is softer
            c = int(hit * R); rms = lambda y: 10 * np.log10((y ** 2).mean() + 1e-12) if len(y) else -120.
            word = next((w["word"] for w in words if w["start"] - .05 <= start + hit <= w["end"] + .05), None)
            beside = rms(x[max(0, c - R // 50):c + R // 25]) - rms(lead[max(0, at + c - R // 10):at + c + R // 10])
            beside = round(float(beside)) if word else None
            if word and beside > 0 and float(level[1]) <= -6:
                warnings.append(f'{name} strikes at {start + hit:.2f} s, {beside} dB louder than the voice, on "{word}": can that word be heard? Lower it, or move it')
        report.append({"sound": name, "from": round(start, 2), **({"hit": round(start + hit, 2)} if hit < 1 and "loop" not in how else {}), **({"beside_the_voice": beside} if beside is not None else {}), "until": round(start + len(x) / R, 2), "gain": round(float(gain), 1)})
        over = [w["word"] for w in words if w["end"] > start + .05 and w["start"] < start + len(x) / R - .05]
        if over and float(level[1]) > -10:
            warnings.append(f"{name} is loud ({level[1]}) while these words are said: {' '.join(over[:8])}{'...' if len(over) > 8 else ''}")

    quiet, i, step = [], 0, R // 20
    still = [float(np.abs(out[k:k + step]).max()) < .0006 for k in range(0, total, step)]
    while i < len(still):
        j = i
        while j < len(still) and still[j]:
            j += 1
        if (j - i) * .05 >= 1:
            quiet.append(f"{i * .05:.1f} to {j * .05:.1f}")
        i = max(j, i + 1)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True); soundfile.write(a.out, out, R, subtype="FLOAT")
    print(json.dumps({"file": a.out, "seconds": round(total / R, 2), "sounds": report, "silent": quiet, "warnings": warnings}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
