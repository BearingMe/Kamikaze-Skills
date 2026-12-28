# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy"]
# ///
"""A person's recording, with its repeated sentences and long gaps, cut to the voice track of a film. The recording is never changed.

  uv run recording.py find voice.wav --words voice.json --script script.md --out cut.md      every reading of every sentence, and which to keep
  uv run recording.py cut  voice.wav --list cut.md --out lead.wav                           the track, from that list

--words  the words of the recording with their times, [{"word", "start", "end"}], made WITHOUT a script: what was really said
--script script.md with its VOICE and PAUSE lines, or a plain text with one line for each time that somebody speaks

find writes a table that you correct by hand: which piece stays, and the silence after it. For each sentence it takes the last whole
reading, and prefers sentences that were said in one go. It prints the readings that it left out, the sentences that nobody said, other
words than the script's, long pauses inside a piece, and sounds that are not words, such as a click. only_spelling is a quick look:
the same word written in another way.

  | Part | From | Until | After | Says |
  | 01 | 10.60 | 20.69 | 0.6 | ... |
  | 07 | missing | 6.6 | 0.6 | ... |       6.6 seconds of room, until it is recorded

cut  keeps the breaths, shortens a pause inside a piece to --longest, fills every silence with the sound of the room, and brings the
     pieces to one level, by --even dB at most. It prints where each piece fell. Listen to the track again for its words and times.
"""
import argparse, json, re, shutil, subprocess, sys, wave
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np

HOP = 50                                                                                           # looks at the sound 50 times a second
FADE, AFTER = .012, .12                                                                            # crossfade at each cut, and room kept after a word, which fades softly


def stop(message):
    sys.exit(f"error: {message}")


def text_of(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        stop(f"cannot read {path}: {error}")


def plain(word):
    return "".join(c for c in word.casefold() if c.isalnum())


def spoken(path):
    """[part, text, silence after it or None] for each time that somebody speaks"""
    text, out, part, kind = text_of(path), [], "01", None
    if not re.search(r"^[-*\s]*VOICE\b", text, re.M):
        return [[f"{n:02}", l.strip(), None] for n, l in enumerate((l for l in text.splitlines() if l.strip()), 1)]
    for line in text.splitlines():
        if line.startswith("#"):
            found = re.match(r"#+\s*(\d+)\b", line); part, kind = (found[1].zfill(2) if found else part), None
        elif found := re.match(r"^(?:[-*]\s+)?\**(VOICE|TEXT|SOUND|PICTURE|PAUSE)\b[^:]*:\**\s*(.*)$", line):
            kind, said = found[1], found[2]
            if kind == "VOICE":
                out.append([part, said, None])
            elif kind == "PAUSE" and out and out[-1][0] == part and (long := re.match(r"\d+(?:\.\d+)?", said)):
                out[-1][2] = float(long[0])
        elif kind == "VOICE" and line.strip():
            out[-1][1] += " " + line.strip()
    return out


class Sound:
    def __init__(self, path, ffmpeg):
        ffmpeg = shutil.which(ffmpeg) or stop("FFmpeg not found. Install it, or give its path with --ffmpeg")
        if not Path(path).is_file():
            stop(f"no file {path}")
        self.rate = 48000
        done = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1", "-ar", str(self.rate), "-f", "f32le", "-"], capture_output=True)
        if done.returncode or not done.stdout:
            stop(f"no sound can be read from {path}")
        self.x = np.frombuffer(done.stdout, "f4").copy(); self.long = len(self.x) / self.rate
        step = self.rate // HOP; n = len(self.x) // step
        high = []                                                                                  # above 300 Hz: a hum hides the breaths
        for i in range(0, len(self.x), 1 << 20):
            piece = self.x[max(0, i - 9600):i + (1 << 20) + 9600]; f = np.fft.rfft(piece); f[np.fft.rfftfreq(len(piece), 1 / self.rate) < 300] = 0
            high.append(np.fft.irfft(f, len(piece))[i - max(0, i - 9600):][:min(1 << 20, len(self.x) - i)])
        high = np.concatenate(high)[:n * step].reshape(-1, step)
        self.level = 20 * np.log10(np.sqrt((high ** 2).mean(1)) + 1e-7)
        self.voice = float(np.percentile(self.level, 90))
        calm = np.sort(self.level)[: max(5, n // 20)]; self.floor = float(np.median(calm))
        if self.voice - self.floor < 12:
            print(f"LOOK  the voice is only {self.voice - self.floor:.0f} dB over the noise of the room: clean it first, or look at every cut", file=sys.stderr)
        gap = self.voice - self.floor
        self.still = self.level < self.floor + min(6, gap * .2)                                    # the room alone
        self.speech = self.level > self.floor + min(18, gap * .45)

    def at(self, t):
        return max(0, min(len(self.x), round(t * self.rate)))

    def runs(self, marks, a, b):
        out, i, last = [], max(0, int(a * HOP)), min(len(marks), int(b * HOP))
        while i < last:
            j = i
            while j < last and marks[j]:
                j += 1
            if j > i:
                out.append((i / HOP, j / HOP))
            i = max(j, i + 1)
        return out


def readings(line, words):
    """every place where a sentence was said, or a piece of it: [first word, last word, share of the sentence, differences]"""
    want, got, taken, out = [plain(w) for w in line], [plain(w["word"]) for w in words], np.zeros(len(words), bool), []
    alike = lambda a, b: 2. if a == b else 1. if len(a) > 3 and len(b) > 3 and SequenceMatcher(None, a, b).ratio() > .6 else -1.
    grid = np.array([[alike(a, b) for b in got] for a in want]) if got else np.zeros((len(want), 0))
    for _ in range(8):
        score, way = np.zeros((len(want) + 1, len(got) + 1)), np.zeros((len(want) + 1, len(got) + 1), "i1")
        for i in range(1, len(want) + 1):
            for j in range(1, len(got) + 1):
                if taken[j - 1]:
                    continue
                options = (0, score[i - 1, j - 1] + grid[i - 1, j - 1], score[i - 1, j] - .7, score[i, j - 1] - .7)
                way[i, j] = int(np.argmax(options)); score[i, j] = options[way[i, j]]
        i, j = np.unravel_index(int(score.argmax()), score.shape); pairs, end = [], j
        while way[i, j]:
            if way[i, j] == 1:
                pairs.append((i - 1, j - 1)); i, j = i - 1, j - 1
            elif way[i, j] == 2:
                i -= 1
            else:
                j -= 1
        good = [(a, b) for a, b in pairs if grid[a, b] > 0]
        if len(good) < min(3, len(want)):
            break
        first, last = min(b for _, b in good), max(b for _, b in good)
        taken[first:last + 1] = True
        out.append({"first": first, "last": last, "share": len(good) / len(want), "whole": min(a for a, _ in good) <= len(want) // 8 and max(a for a, _ in good) >= len(want) - 1 - len(want) // 8})
    return out


def find(a):
    sound, words = Sound(a.recording, a.ffmpeg), json.loads(text_of(a.words))
    if not words or not all({"word", "start", "end"} <= set(w) for w in words):
        stop(f"{a.words} must be a list of words with word, start and end")
    words = [w for w in words if plain(w["word"]) and not w["word"].startswith("[")]
    lines = [(part, re.sub(r"<\|.*?\|>", " ", said).strip(), after) for part, said, after in spoken(a.script)]
    sentences = [(n, s.split()) for n, (_, said, _) in enumerate(lines) for s in re.split(r"(?<=[.?!…])\s+", said) if plain(s)]
    joined = []                                                                                    # "Um só." alone is found everywhere: short ones go with a neighbour of the same line
    for n, s in sentences:
        if joined and joined[-1][0] == n and (len(s) < 4 or len(joined[-1][1]) < 4):
            joined[-1] = (n, joined[-1][1] + s)
        else:
            joined.append((n, s))
    sentences, options = joined, []
    for n, s in sentences:
        options.append(readings(s, words) + [None])
    # the best way through: whole sentences, said in one go, in the order of the script, and the last time that they were said
    best = [{} for _ in sentences]
    worth = lambda k, r: 0. if r is None else len(sentences[k][1]) * (r["share"] - .25) + (2 if r["whole"] else -2) + 1.5 * words[r["first"]]["start"] / sound.long
    for k, some in enumerate(options):
        for i, r in enumerate(some):
            before = [(0., None)] if k == 0 else []
            for j, q in enumerate(options[k - 1] if k else []):
                step = best[k - 1][j][0]
                if r and q:
                    step += 2 if 0 < r["first"] - q["last"] < 3 else -4 if r["first"] <= q["last"] else 0
                before.append((step, j))
            top = max(before, key=lambda b: b[0]); best[k][i] = (top[0] + worth(k, r), top[1])
    i = max(best[-1], key=lambda i: best[-1][i][0]); chosen = []
    for k in range(len(sentences) - 1, -1, -1):
        chosen.append(options[k][i]); i = best[k][i][1]
    chosen.reverse()
    pace = np.median([(r["last"] - r["first"] + 1) / max(.3, words[r["last"]]["end"] - words[r["first"]]["start"]) for r in chosen if r] or [2.7])
    rows, look, spelling = [], [], []
    for k, ((n, s), r) in enumerate(zip(sentences, chosen)):
        if r is None:
            rows.append({"line": n, "missing": len(s) / pace, "says": " ".join(s)}); look.append(f'nobody says, in part {lines[n][0]}: "{" ".join(s)}"')
            continue
        end = rows[-1] if rows and "missing" not in rows[-1] and rows[-1]["line"] == n else None
        if end and r["first"] - end["last"] == 1:                                                  # it goes on from the sentence before
            end["last"] = r["last"]; end["says"] += " " + " ".join(s)
        else:
            rows.append({"line": n, "first": r["first"], "last": r["last"], "says": " ".join(s)})
        heard = [w["word"] for w in words[r["first"]:r["last"] + 1]]
        for tag, i1, i2, j1, j2 in SequenceMatcher(None, [plain(w) for w in s], [plain(w) for w in heard], autojunk=False).get_opcodes():
            wanted, got = "".join(map(plain, s[i1:i2])), "".join(map(plain, heard[j1:j2]))
            if tag != "equal" and wanted != got:                                                   # the same letters: only the spaces differ
                near = SequenceMatcher(None, wanted, got).ratio() > .62 and not re.search(r"\d", wanted + got)
                (spelling if near else look).append(f'part {lines[n][0]}, at {words[min(r["first"] + j1, len(words) - 1)]["start"]:.2f}: script "{" ".join(s[i1:i2])}", heard "{" ".join(heard[j1:j2])}"')
    kept = {w for r in rows if "missing" not in r for w in range(r["first"], r["last"] + 1)}
    left, i = [], 0
    while i < len(words):
        j = i
        while j < len(words) and j not in kept:
            j += 1
        if j > i:
            whole = sorted({lines[sentences[k][0]][0] for k, some in enumerate(options) for r in some if r and r["whole"] and i <= r["first"] and r["last"] < j})
            left.append(f"{words[i]['start']:.2f} to {words[j - 1]['end']:.2f}{f' (whole sentences of part {", ".join(whole)}: a choice for a person)' if whole else ''}: {' '.join(w['word'] for w in words[i:j])[:160]}")
        i = max(j, i + 1)
    stays = [(words[r["first"]]["start"], words[r["last"]]["end"]) for r in rows if "missing" not in r]
    for r in rows:
        for w, v in zip(words[r["first"]:r["last"]], words[r["first"] + 1:r["last"] + 1]) if "missing" not in r else ():
            if v["start"] - w["end"] > 1:
                look.append(f"part {lines[r['line']][0]}: a pause of {v['start'] - w['end']:.1f} s inside a piece, at {w['end']:.2f}. cut makes it short: to keep it, split the row there")
    for s, e in sound.runs(~sound.still, 0, sound.long):                                           # loud, and nobody speaks, in what stays
        if any(s < y + .2 and e > x - .8 for x, y in stays) and sound.level[int(s * HOP):max(int(s * HOP) + 1, int(e * HOP))].max() > sound.floor + 14 and not any(w["end"] > s - .1 and w["start"] < e + .1 for w in words):
            look.append(f"a sound that is not a word, at {s:.2f} to {e:.2f}")
    out = ["# Cut", "The pieces of the recording that stay, in seconds of the recording, and the silence after each.", "", "| Part | From | Until | After | Says |", "|---|---|---|---|---|"]
    for r, after in zip(rows, rows[1:] + [None]):
        says = r["says"].replace("|", "/"); quiet = a.sentence if after and after["line"] == r["line"] else lines[r["line"]][2] or a.between
        where = ("missing", f"{r['missing']:.1f}") if "missing" in r else (f"{words[r['first']]['start']:.2f}", f"{words[r['last']]['end']:.2f}")
        out.append(f"| {lines[r['line']][0]} | {where[0]} | {where[1]} | {quiet} | {says} |")
    Path(a.out).write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"list": str(a.out), "pieces": len(rows), "left_out": left, "look": look, "only_spelling": spelling, "words_a_minute_without_pauses": round(float(pace) * 60)}, ensure_ascii=False, indent=1))


def cut(a):
    sound, rows = Sound(a.recording, a.ffmpeg), []
    for line in text_of(a.list).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not line.strip().startswith("|") or len(cells) < 4 or cells[0] == "Part" or set(cells[0]) <= set("-: "):
            continue
        try:
            rows.append({"part": cells[0], "from": None if cells[1] == "missing" else float(cells[1]), "until": float(cells[2]), "after": float(cells[3]), "says": cells[4] if len(cells) > 4 else ""})
        except ValueError:
            stop(f'cannot read this row of {a.list}: {line}\nIt needs seconds, such as: | 3 | 12.40 | 18.95 | 0.6 | what is said |')
        r = rows[-1]
        if r["from"] is not None and not 0 <= r["from"] < r["until"] <= sound.long + .1:
            stop(f"part {r['part']}: from {r['from']} until {r['until']} is not inside the recording, which has {sound.long:.1f} s")
    if not rows:
        stop(f"{a.list} has no rows")
    quiet = sorted(((e - s, s, e) for s, e in sound.runs(sound.still, 0, sound.long) if e - s > .5), reverse=True)[:8]
    fade = sound.at(FADE); up = np.sin(np.linspace(0, np.pi / 2, fade, dtype="f4")); down = up[::-1]; used = 0

    def over(x, y):
        k = min(fade, len(x), len(y))
        return np.concatenate([x[:len(x) - k], x[len(x) - k:] * down[-k:] + y[:k] * up[:k], y[k:]]) if k else np.concatenate([x, y])

    if quiet:
        room = np.zeros(0, "f4")
        for _, s, e in quiet:
            room = over(room, sound.x[sound.at(s + .12):sound.at(e - .12)]) if len(room) else sound.x[sound.at(s + .12):sound.at(e - .12)]
        room = np.concatenate([room, room[::-1]])
    else:
        room = np.zeros(sound.rate, "f4"); print("LOOK  nowhere half a second of the room alone: the silences are digital silence, and may be heard as holes", file=sys.stderr)

    def rest(seconds):
        nonlocal used
        n = sound.at(0) + round(seconds * sound.rate); out = np.take(room, np.arange(used, used + n), mode="wrap"); used = (used + n + 1777) % len(room)
        return out

    def shorter(s, e):
        cuts = []
        for x, y in sound.runs(~sound.speech, s + .02, e - .02):
            extra = y - x - a.longest
            for m, n in sorted(sound.runs(sound.still, x, y), key=lambda r: r[0] - r[1]):
                free = n - m - .08
                if extra < .03 or free < .03:
                    break
                take = min(extra, free); mid = (m + n) / 2; cuts.append((mid - take / 2, mid + take / 2)); extra -= take
        return sorted(cuts)

    def loud(s, e):
        k = sound.rate // 100; x = sound.x[sound.at(s):sound.at(e)]; x = np.sqrt((x[:len(x) // k * k].reshape(-1, k) ** 2).mean(1))
        return 20 * np.log10(np.sqrt((x[x > np.percentile(x, 95) * .1] ** 2).mean()) + 1e-9)

    real = [r for r in rows if r["from"] is not None]
    if not real:
        stop("every row is missing: there is nothing to cut")
    for i, r in enumerate(real):                                                                   # from the breath before the first word, to where the last one has faded
        before = max([o["until"] for o in real if o["until"] <= r["from"] + .02] + [0])
        calm = [y for x, y in sound.runs(sound.still, max(before, r["from"] - .8), r["from"] + .05)]
        r["begin"] = max(0, min(calm[-1] if calm else r["from"] - .08, r["from"] - .04))
        r["end"] = min(sound.long, r["until"] + AFTER); r["loud"] = loud(r["from"], r["until"])
    middle = float(np.median([r["loud"] for r in real])); track, report = rest(a.start), []
    for i, r in enumerate(rows):
        now = len(track) / sound.rate
        if r["from"] is None:
            track = over(track, rest(r["until"])); report.append({"part": r["part"], "from": round(now, 2), "until": round(len(track) / sound.rate, 2), "missing": r["says"][:80]}); lead = 0
        else:
            gain = float(np.clip(middle - r["loud"], -a.even, a.even)); cuts = shorter(r["from"], r["until"]); edges = [r["begin"]] + [t for c in cuts for t in c] + [r["end"]]
            for s, e in zip(edges[::2], edges[1::2]):
                track = over(track, sound.x[sound.at(s):sound.at(e)] * 10 ** (gain / 20))
            report.append({"part": r["part"], "from": round(now - FADE + r["from"] - r["begin"], 2), "until": round(len(track) / sound.rate - (r["end"] - r["until"]), 2),
                           "shorter_by": round(sum(e - s for s, e in cuts), 2), "gain": round(gain, 1)})
            lead = r["end"] - r["until"]
        breath = rows[i + 1]["from"] - rows[i + 1]["begin"] if i + 1 < len(rows) and rows[i + 1]["from"] is not None else 0
        if (gap := r["after"] - lead - breath) > .03:
            track = over(track, rest(gap + 2 * FADE))
    high = float(np.abs(track).max())
    if high > .98:
        track = track * (.98 / high)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(a.out), "wb") as file:
        file.setparams((1, 2, sound.rate, 0, "NONE", "")); file.writeframes((np.clip(track, -1, 1) * 32767).astype("<i2").tobytes())
    print(json.dumps({"file": str(a.out), "seconds": round(len(track) / sound.rate, 2), "pieces": report}, ensure_ascii=False, indent=1))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    jobs = parser.add_subparsers(dest="job", required=True)
    one = jobs.add_parser("find"); two = jobs.add_parser("cut")
    for job in (one, two):
        job.add_argument("recording"); job.add_argument("--out", required=True); job.add_argument("--ffmpeg", default="ffmpeg")
    one.add_argument("--words", required=True); one.add_argument("--script", required=True)
    one.add_argument("--between", type=float, default=.6, help="silence between two VOICE lines without a PAUSE, in seconds"); one.add_argument("--sentence", type=float, default=.45, help="silence where two pieces of one VOICE line meet")
    two.add_argument("--list", required=True); two.add_argument("--longest", type=float, default=.4, help="a pause inside a piece is cut to this")
    two.add_argument("--even", type=float, default=2, help="most dB that a piece is raised or lowered"); two.add_argument("--start", type=float, default=.2, help="silence before the first word")
    a = parser.parse_args()
    {"find": find, "cut": cut}[a.job](a)


if __name__ == "__main__":
    main()
