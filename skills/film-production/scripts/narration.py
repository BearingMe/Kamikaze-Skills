# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "soundfile"]
# ///
"""The voice track of a narrated film: the chosen takes of the narrator and the recordings of real people, each on its time, all equally loud.
No word is cut, and the files of the takes stay as they are.

  uv run narration.py --plan plan.txt --out lead.wav --tail 12
  uv run narration.py --plan plan.txt --out lead.wav --keep-times old/lead.json --length 199.1

plan.txt has one recording on each line, in the order of the film:

  voice/p01.wav 0                          the narrator. The number is the silence before it, in seconds. Without a number: --between
  voice/p02.wav 1.6 after sell. 1.4        "after" a word that ends a sentence of this take: exactly this silence there. When two sentences
                                           end with it, use the number of the sentence: after 3 1.4
  clip voice/interview.wav 1               a real person. Only the level changes, and sudden loud words get softer
  # a note

Paths are relative to the folder of the plan. Write them with /, and put quotes around a name with spaces.
Beside each recording it needs its words, p01.json: [{"word", "start", "end"}]. Sentences end where they have a full stop.

Writes lead.wav, and lead.json with the words of the whole track and the number of the take that each one comes from.

  --between 0.6      silence before a recording without a number
  --sentence 1.1     how long the pauses between the sentences of a take are, in the middle. All get longer or shorter together,
                     so a long one stays a long one. Without it they stay as they were spoken
  --inside 0.3       a longer pause inside a sentence is cut to this. Without it they stay as they were spoken
  --shortest 0.45    no pause between two sentences of a take gets shorter than this. With a small --sentence: 0.6 of it
  --longest 1.5      or longer than this. More sounds as if they had stopped
  --fade-words 0     the last words of the film that go away softly
  --tail 3           seconds after the last word, for the last picture and the credits
  --length           the length of the whole track instead of --tail
  --script           a text file with only the spoken words, in the order of the film. lead.json gets its spelling and its full stops,
                     such as 1854 for "eighteen fifty-four". It prints what it changed: a word that was said wrong hides there
  --keep-times       an older lead.json: each sentence starts when it started there, so the pictures stay where they are
  --room             a script that takes <voice.wav> --out <voice.wav> and puts the narrator in a room. It never gets the clips
"""
import argparse, difflib, json, re, shlex, shutil, statistics, subprocess, sys, tempfile
from pathlib import Path

import numpy as np, soundfile as sf

R, STEP = 48000, 480                                      # samples a second; 10 ms, the unit of every measurement
HUSH = 9                                                  # dB less hiss between the words of a take
AWAY = 5, 8, 17                                           # --fade-words: dB softer at the first of them, when the last one starts, and half a second after it ended
STOP = re.compile(r"[.?!…。？！]+[\"'”’»)\]]*$")


def fail(message):
    sys.exit(f"error: {message}")


def plain(word):
    return "".join(re.findall(r"\w", word.casefold()))


def db(x):
    return 20 * np.log10(np.sqrt((x ** 2).mean(-1)) + 1e-7)


def no_rumble(x):
    """without what lies under any voice, below 60 Hz. Some takes have a hum there that is louder than their hiss, and it hides the pauses"""
    f = np.fft.rfftfreq(len(x), 1 / R)
    return np.fft.irfft(np.fft.rfft(x) / np.sqrt(1 + (60 / np.maximum(f, 1)) ** 16), len(x))


def run(*command):
    done = subprocess.run([str(c) for c in command], capture_output=True)
    if done.returncode:
        fail(f"{Path(str(command[0])).name}: {done.stderr.decode(errors='replace').strip()[-400:]}")
    return done


def loudness(path, ffmpeg):
    said = run(ffmpeg, "-hide_banner", "-nostdin", "-i", path, "-af", "ebur128", "-f", "null", "-").stderr.decode(errors="replace")
    return float(said.rsplit("I:", 1)[1].split("LUFS")[0])


def read_plan(path):
    """[file, is it a real person?, silence before it or None, {the word that ends a sentence: silence after it}]"""
    found = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        try:
            t = shlex.split(line, comments=True)
            if not t:
                continue
            real = t[0] == "clip"; t = t[real:]; name, rest, before, after = path.parent / t[0], t[1:], None, {}
            if rest and rest[0] != "after":
                before = float(rest.pop(0))
            while rest:
                if rest[0] != "after":
                    raise ValueError
                after[plain(rest[1])] = float(rest[2]); rest = rest[3:]
        except (ValueError, IndexError):
            fail(f'cannot read this line of the plan: "{line}". The form is:  voice/p02.wav 1.6 after sell. 1.4')
        for need in (name, name.with_suffix(".json")):
            if not need.is_file():
                fail(f"no {need}" + ("" if need == name else ". Make it with a speech-to-text skill that gives the time of each word"))
        found.append((name, real, before, after))
    return found or fail(f"{path} is empty")


def load(path):
    words = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    return words if isinstance(words, list) else words["words"]


def respell(takes, text):
    """gives the words of all takes the spelling of the script. Numbers can be another count of words: they share the time"""
    heard, want, changed = [(t, w) for t, words in enumerate(takes) for w in words], text.split(), []
    out = [[] for _ in takes]
    for op, a, b, c, d in difflib.SequenceMatcher(None, [plain(w["word"]) for _, w in heard], [plain(w) for w in want], False).get_opcodes():
        old, new, spans = heard[a:b], want[c:d], {t for t, _ in heard[a:b]}
        if op != "equal":
            changed.append(f"{' '.join(w['word'] for _, w in old) or '-'} > {' '.join(new) or '-'}")
        if len(old) == len(new):
            for (t, w), word in zip(old, new): out[t].append({**w, "word": word})
        elif len(spans) == 1 and new:
            t, begin, end = old[0][0], old[0][1]["start"], old[-1][1]["end"]; share = np.cumsum([0] + [len(w) for w in new]) / sum(map(len, new)) * (end - begin) + begin
            out[t] += [{"word": w, "start": round(float(i), 3), "end": round(float(j), 3), "sure": False} for w, i, j in zip(new, share, share[1:])]
        else:
            print(f"LOOK  the script and the takes differ, so this stays as it was heard: {changed[-1]}")
            for t, w in old: out[t].append(w)
    if changed:
        print("spelled as the script, heard > written. Is one of them a word that was said wrong?  " + "   ".join(changed))
    return out


def measure(path, clean, words):
    """in steps of 10 ms: level, level without its jumps, where the words are, how loud the voice is, where it is heard, and where a soft sound is heard"""
    n = len(clean) // STEP; e = db(clean[:n * STEP].reshape(-1, STEP)); soft = np.convolve(np.pad(e, 1, "edge"), np.ones(3) / 3, "valid")
    spoken = np.zeros(n, bool)                                                                     # a short word in a long take must not make its hiss look like a voice
    for w in words:
        spoken[max(0, int(w["start"] * 100)):int(w["end"] * 100) + 1] = True
    if not words or not spoken.any() or e[spoken].max() < -60:
        fail(f"{path}: nothing is heard where {path.with_suffix('.json').name} has its words. Do they belong together?")
    voice = np.percentile(e[spoken & (e > e[spoken].max() - 25)], 85)                              # only the loud part: a word with a wrong, late end is mostly silence
    floor = np.percentile(e[e > -75], 5) + 10 if (e > -75).any() else -75
    return e, soft, spoken, voice, soft > voice - 17, soft > max(voice - 28, floor)


def shorten(x, words, faint, inside):
    """cuts the middle out of every silence inside a sentence that is longer than this"""
    away = []
    for w, v in zip(words, words[1:]):
        a, b = int((w["start"] + w["end"]) * 50), int((v["start"] + v["end"]) * 50); best, run = (0, 0), None
        for t in range(a, min(b, len(faint))) if not STOP.search(w["word"]) else ():
            run = None if faint[t] else t if run is None else run
            if run is not None: best = max(best, (t + 1 - run, run))
        if best[0] > inside * 100 + 2:
            away.append(((best[1] + inside * 50) / 100, (best[1] + best[0] - inside * 50) / 100))
    late = lambda t: t - sum(min(t, j) - i for i, j in away if t > i); f = int(.01 * R); up = np.linspace(0, 1, f)
    words = [{**w, "start": round(late(w["start"]), 3), "end": round(late(w["end"]), 3)} for w in words]
    for i, j in reversed(away):
        i, j = int(i * R), int(j * R); x = np.concatenate([x[:i - f], x[i - f:i] * up[::-1] + x[j - f:j] * up, x[j:]])
    return x, words


def pieces(path, real, words, after, inside, level, ffmpeg):
    """one recording at the common level, cut in the quietest place between two sentences:
    [(sound, its words, seconds before its first sound, seconds until its last sound ends)],
    {number of a sentence, from 0: silence after it}, the level, and does it begin without silence?"""
    x = np.frombuffer(run(ffmpeg, "-v", "error", "-nostdin", "-i", path, "-ac", "1", "-ar", R, "-f", "f32le", "-").stdout, "<f4").astype("f8")
    clean = no_rumble(x); x = x if real else clean
    e, soft, spoken, voice, said, faint = measure(path, clean, words)
    if inside is not None and not real:
        clean, words = shorten(clean, words, faint, inside); x = clean; e, soft, spoken, voice, said, faint = measure(path, clean, words)
    n = len(e)
    first, last = max(0, int(words[0]["start"] * 100) - 30), min(n, int(words[-1]["end"] * 100) + 50); heard = first + np.flatnonzero(said[first:last])
    if not len(heard):
        fail(f"{path}: no voice is heard between its first and its last word")
    over = heard[-1] + 1
    while (more := np.flatnonzero(faint[over:over + 12])).size:                                    # the soft end of the last word: the "t" of "next" comes after a short silence
        over += int(more[-1]) + 1
    over /= 100
    if words[-1]["end"] > over + .6:
        print(f"LOOK  {path.name}: \"{words[-1]['word']}\" ends at {words[-1]['end']:.2f} s in its .json, but the voice ends at {over:.2f}. The sound was followed")
    words[0]["start"] = max(words[0]["start"], heard[0] / 100 - .02); words[-1]["end"] = max(words[-1]["start"] + .05, min(words[-1]["end"], over))
    abrupt = not real and any((e[k:k + 2] > voice - 30).all() for k in range(5))
    mine = db(clean[:n * STEP].reshape(-1, STEP)[spoken & (e > voice - 20)].ravel()); level = mine if level is None else level; x = x * 10 ** ((level - mine) / 20)
    if real:
        begin, finish = 0, len(x) / R
    else:                                                                                          # less hiss: opens 40 ms before a sound, closes softly 200 ms after it
        near = np.convolve(e > np.percentile(e[e > -75], 3) + 12, np.ones(25), "full")[4:4 + n] > 0
        gain = np.convolve(np.pad(np.where(near, 0., -HUSH), 4, "edge"), np.ones(9) / 9, "valid"); x = x * 10 ** (np.interp(np.arange(len(x)) / STEP, np.arange(n) + .5, gain) / 20)
        begin, finish = max(0, heard[0] / 100 - .25), min(len(x) / R, over + .3)
    cuts, edges, starts, ends = [0], [begin], [heard[0] / 100], []
    for i, (w, v) in enumerate(zip(words, words[1:]), 1):
        if real or not STOP.search(w["word"]):
            continue
        a, b = int((w["start"] + w["end"]) * 50), max(int((w["start"] + w["end"]) * 50) + 1, int((v["start"] + v["end"]) * 50)); m = a + int(soft[a:b].argmin()); s = u = m
        while s > a and not said[s - 1]: s -= 1
        while u < b and not said[u]: u += 1
        if u - s < 12:
            print(f"LOOK  {path.name}: only {(u - s) * 10} ms between \"{w['word']}\" and \"{v['word']}\": they stay together"); continue
        cuts.append(i); edges.append(m / 100 + .005); ends.append(s / 100); starts.append(u / 100); w["end"] = s / 100; v["start"] = max(v["start"], u / 100 - .02)
    ends.append(over); edges.append(finish); cuts.append(len(words)); out = []
    for i in range(len(cuts) - 1):
        y = x[round(edges[i] * R):round(edges[i + 1] * R)].copy()
        f, g = (max(.005, min(.4, t - .1)) if real else .03 for t in (starts[i] - edges[i], edges[i + 1] - ends[i]))   # the hiss of a clip comes and goes slowly, before and after its words
        f, g = (min(len(y) // 2, int(t * R)) for t in (f, g)); y[:f] *= np.linspace(0, 1, f); y[len(y) - g:] *= np.linspace(1, 0, g)
        out.append((y, [{**w, "start": w["start"] - edges[i], "end": w["end"] - edges[i]} for w in words[cuts[i]:cuts[i + 1]]], starts[i] - edges[i], ends[i] - edges[i]))
    ending = [plain(said[-1]["word"]) for _, said, _, _ in out[:-1]]; pauses = {}
    for word, pause in after.items():
        if ending.count(word) == 1:
            pauses[ending.index(word)] = pause
        elif word not in ending and word.isdigit() and 0 < int(word) <= len(ending):
            pauses[int(word) - 1] = pause
        else:
            fail(f'the plan has "after {word}" for {path.name}, but ' + (f"{ending.count(word)} of its sentences end with it. Use the number of the sentence: {' or '.join(f'after {k} {pause:g}' for k, e in enumerate(ending, 1) if e == word)}" if word in ending else "no sentence of it ends with that word, before the last one. They end with: " + (", ".join(ending) or "nothing: there is only one sentence")))
    if not real and len(words) > 25 and len(out) == 1:
        print(f"LOOK  {path.name} has {len(words)} words and only one sentence. Do its words have the full stops of the script?")
    return out, pauses, level, abrupt


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    q = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    q.add_argument("--plan", required=True, type=Path); q.add_argument("--out", required=True, type=Path); q.add_argument("--ffmpeg", default="ffmpeg")
    for name, usual in (("between", .6), ("sentence", None), ("inside", None), ("shortest", None), ("longest", 1.5), ("tail", 3), ("length", None)):
        q.add_argument(f"--{name}", type=float, default=usual)
    q.add_argument("--fade-words", type=int, default=0); q.add_argument("--keep-times", type=Path); q.add_argument("--room", type=Path); q.add_argument("--script", type=Path)
    a = q.parse_args(); ffmpeg = shutil.which(a.ffmpeg) or fail("FFmpeg not found. Install it, or give its path with --ffmpeg")
    for need in (a.plan, a.keep_times, a.room, a.script):
        if need and not need.is_file():
            fail(f"no {need}")
    if a.shortest is None:
        a.shortest = min(.45, .6 * a.sentence) if a.sentence else .45
    if a.inside is not None and a.inside < .05:
        fail("--inside must be at least 0.05 seconds")
    if a.sentence is not None and not a.shortest <= a.sentence <= a.longest:
        fail(f"--sentence {a.sentence:g} must lie between --shortest {a.shortest:g} and --longest {a.longest:g}")
    if a.out.suffix.lower() != ".wav":
        fail("--out must be a .wav file")
    plan = read_plan(a.plan); takes, level, abrupt = [], None, []
    texts = [load(path) for path, *_ in plan]
    if a.script:
        texts = respell(texts, a.script.read_text(encoding="utf-8-sig"))
    exact = []
    for (path, real, before, after), said in zip(plan, texts):
        parts, pauses, level, bare = pieces(path, real, said, after, a.inside, level, ffmpeg); takes.append(parts); exact.append(pauses); abrupt += [path.name] * bare
    if abrupt:
        print(f"LOOK  no silence before the first word of {', '.join(abrupt)}: its first sound may be missing. A transcript does not show that, it repairs the word. Listen to it, or record it again with a sentence before it that is cut away")
    spoken = [len(one[0]) / R - one[3] + two[2] for pauses, parts in zip(exact, takes) for k, (one, two) in enumerate(zip(parts, parts[1:])) if k not in pauses]
    stretch = a.sentence / statistics.median(spoken) if a.sentence and spoken else 1

    old, was = {}, None                                                                            # which sentence started when, in the older track
    if a.keep_times:
        was = json.loads(a.keep_times.read_text(encoding="utf-8")); now = [plain(w["word"]) for parts in takes for _, said, _, _ in parts for w in said]
        old = {b + k: was[c + k]["start"] for c, b, long in difflib.SequenceMatcher(None, [plain(w["word"]) for w in was], now, False).get_matching_blocks() for k in range(long)}

    track, words, clock, quiet, own = np.zeros(0), [], 0., 0., []
    for number, ((path, real, before, after), parts) in enumerate(zip(plan, takes), 1):
        for turn, (sound, said, head, last) in enumerate(parts):
            fixed = exact[number - 1].get(turn - 1); hers = quiet + head; note = ""
            if fixed is not None: pause = fixed
            elif turn: pause = min(a.longest, max(a.shortest, hers * stretch))
            else: pause = before if before is not None else a.between if words else 0
            start = clock + pause - head
            if a.keep_times:
                kept = old.get(len(words))
                if kept is None: note = "LOOK: not in the older track, so it follows the plan"
                else:
                    like = kept - said[0]["start"]; start = min(like, clock + a.longest - head) if turn and fixed is None else like
                    if start < like - .05: note = f"LOOK: {like - start:.2f} s earlier than before, or the pause would be longer than {a.longest} s"
            if words and start + head < clock + .05:                                               # silence may lie over silence, but never a word over a word
                if start + head < clock - .001: note = f"LOOK: {clock + .05 - start - head:.2f} s late, because the one before is still speaking"
                start = clock + .05 - head
            start = max(0, start); at = round(start * R); track = np.pad(track, (0, max(0, at + len(sound) - len(track)))); track[at:at + len(sound)] += sound
            gap = start + head - clock
            if turn and fixed is None: own.append((hers, gap))
            print(f"{path.stem[:16]:16} {start + head:7.2f} to {start + last:7.2f}   after {gap:4.2f} s   {' '.join(w['word'] for w in said)[:56]:56} {note}")
            words += [{**w, "start": round(max(0, w["start"] + start), 3), "end": round(w["end"] + start, 3), "take": number} for w in said]
            clock = start + last; quiet = len(sound) / R - last
    for w, v in zip(words, words[1:]):
        w["end"] = max(w["start"], min(w["end"], v["start"]))
    words[-1]["end"] = round(min(words[-1]["end"], clock), 3); whole = a.length if a.length is not None else clock + a.tail
    if whole < clock:
        fail(f"the last word ends at {clock:.2f} s: --length {whole:g} would cut it")
    size = round(whole * R); x = np.pad(track, (0, max(0, size - len(track))))[:size]

    mask = np.zeros(size); clips = {n for n, one in enumerate(plan, 1) if one[1]}                 # half of the silence on both sides of a clip belongs to it
    for n in clips:
        i = [k for k, w in enumerate(words) if w["take"] == n]; b, e = words[i[0]]["start"], words[i[-1]]["end"]
        b, e = (b + words[i[0] - 1]["end"]) / 2 if i[0] else 0, (e + words[i[-1] + 1]["start"]) / 2 if i[-1] + 1 < len(words) else whole; mask[int(b * R):int(e * R)] = 1
    mask = np.convolve(mask, np.ones(480) / 480, "same")
    with tempfile.TemporaryDirectory() as box:
        tell, room, talk, even = (Path(box) / f"{n}.wav" for n in ("tell", "room", "talk", "even")); y = x * (1 - mask); alone = len(clips) == len(plan)
        if not alone:
            sf.write(tell, y, R, subtype="FLOAT")
            if a.room:
                run("uv", "run", "-q", a.room, tell, "--out", room)
                if not room.is_file(): fail(f"{a.room} wrote nothing")
                y = sf.read(room)[0]; y = y if y.ndim == 1 else y.mean(1)
                if abs(len(y) - size) > R // 100: fail(f"{a.room} changed the length of the voice")
                y = np.pad(y, (0, max(0, size - len(y))))[:size]; sf.write(tell, y, R, subtype="FLOAT")
        if not a.room and not alone:
            print("LOOK  no --room: the silences are digital. They are heard as holes, unless another sound lies under them")
        if clips:
            target = None if alone else loudness(tell, ffmpeg); sf.write(talk, x * mask, R, subtype="FLOAT"); more = 0; top = .45 if alone else min(.95, max(.45, float(np.abs(y).max())))
            for _ in range(3 if target is not None else 1):
                run(ffmpeg, "-v", "error", "-nostdin", "-y", "-i", talk, "-af", f"acompressor=threshold=-20dB:ratio=3:attack=2:release=90:knee=6,volume={more}dB,alimiter=limit={top}:attack=2:release=60:level=0:latency=1", "-ar", R, "-c:a", "pcm_f32le", even)
                got = loudness(even, ffmpeg); more += (target - got) if target is not None else 0
            z = sf.read(even)[0]; y = y + np.pad(z, (0, max(0, size - len(z))))[:size]
            print(f"the narrator and the clips: {target:.1f} and {got:.1f} LUFS" if target is not None else f"{got:.1f} LUFS")
        if a.fade_words:                                                                           # after the room, which would make the soft words loud again
            if not 0 < a.fade_words < len(words): fail(f"--fade-words goes from 1 to {len(words) - 1}")
            f, o = words[-a.fade_words], words[-1]; times = [words[-a.fade_words - 1]["end"], f["start"] - .02, o["start"], o["end"] + .5, o["end"] + .8, o["end"] + 2]
            y = y * 10 ** (-np.interp(np.arange(size) / R, np.maximum.accumulate(times), [0, *AWAY, AWAY[2], 0]) / 20)
        y = y * min(1, .95 / max(np.abs(y).max(), 1e-9)); rest = y[round((words[-1]["end"] + .3) * R):]; rest = db(rest[:len(rest) // STEP * STEP].reshape(-1, STEP)) if len(rest) >= STEP else None; a.out.parent.mkdir(parents=True, exist_ok=True); sf.write(a.out, y, R, subtype="PCM_16")
    a.out.with_suffix(".json").write_text(json.dumps(words, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{a.out}: {size / R:.2f} s, the last word ends at {words[-1]['end']:.2f}, {len(words) / words[-1]['end'] * 60:.0f} words a minute")
    if rest is not None:
        print(f"after the last word the loudest moment is {rest.max():.0f} dB, and the voice is {level:.0f} dB" + (". LOOK: something is heard there" if rest.max() > level - 35 else ""))
    if own:
        print(f"pauses between sentences of one take, the middle one: {statistics.median(g for _, g in own):.2f} s, where the narrator had made {statistics.median(h for h, _ in own):.2f}")
    if was:
        print(f"the older track ended its last word at {was[-1]['end']:.2f}")
    print(f"Now check the words of the whole track, in a copy without the silence at the end, where a recogniser invents words:  ffmpeg -i {a.out.name} -t {words[-1]['end'] + .5:.1f} copy.wav")


if __name__ == "__main__":
    main()
