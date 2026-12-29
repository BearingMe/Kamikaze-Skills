# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "praat-parselmouth"]
# ///
"""How a narration is delivered: level, liveliness, speed and sentence endings, side by side.

  uv run voice_delivery.py real_1.mp4 real_2.mp4 real_3.mp4 --save targets.json --as pt       (the last lines give the usual range)
  uv run voice_delivery.py approved.wav new.wav --against targets.json --as pt                (what is outside of that range)
  uv run voice_delivery.py new.wav --sentences                                                (one line per sentence, to find where it goes wrong)
  uv run voice_delivery.py film.mp4 --skip 12.5-18,40-44.2 --out narrator.wav                 (cuts out other people first, in seconds)

It takes audio and video. Each language has its own range: --as gives it a name.

Speed and endings need word times: a JSON file with the same name beside the audio (new.json), a list of words with
"word" and either "start"/"end" in seconds or "start_sample"/"end_sample" at the audio's own sample rate. Keep the
punctuation in the words: sentences are cut at . ? ! Without the file, those columns show "-". --out writes the words
that are left beside the new sound, with their new times.

Columns
  pitch     median, in Hz: how high the voice sits
  lift      how far the highest 5% rises above the median, in semitones: the stress on the words that matter
  drop      the same for the lowest 5%
  move      how fast the pitch travels, in semitones per second: calm is low, excited is high
  syl/s     syllables per second while speaking, pauses left out (groups of vowels, so Latin alphabet only; sentences
            with digits are skipped)
  silence   share of the time between the first and the last word that is a gap of 0.2 s or more
  ending    pitch at the end of a sentence against the median, middle sentence
  closed    share of sentences that end 5 semitones or more below the median, as if each were the last

A second table has the pauses as the sound shows them, without the words. Music, clips and noise under the voice hide them.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile, unicodedata
import numpy as np
import parselmouth

LOW, HIGH = 65, 350
ABOUT = ("The usual numbers of the videos named here. Compare a new film with --against this file, "
         "in pictures.py and voice_delivery.py of the film-profiling skill: their --help explains each number. Where decisions.md says something else, it wins.")


def pitch_track(sound):
    """times and semitones from the median, only where the voice is loud, so quiet music under it does not count"""
    p = sound.to_pitch_ac(time_step=.01, pitch_floor=LOW, pitch_ceiling=HIGH, voicing_threshold=.6)
    f, t = p.selected_array["frequency"], p.xs()
    i = sound.to_intensity(minimum_pitch=75, time_step=.01)
    db = np.interp(t, i.xs(), i.values[0])
    ok = (f > 0) & (db > np.percentile(db, 95) - 15)
    if ok.sum() < 50:
        raise ValueError("no clear voice found")
    m = np.median(f[ok])
    ok &= (f > .55 * m) & (f < 1.9 * m)                       # octave mistakes of the tracker
    m = np.median(f[ok])
    st = np.full(len(f), np.nan)
    st[ok] = 12 * np.log2(f[ok] / m)
    return t, st, m


def syllables(word):
    plain = "".join(c for c in unicodedata.normalize("NFD", word.lower()) if not unicodedata.combining(c))
    return max(1, len(re.findall(r"[aeiouy]+", plain)))


def read_words(path, rate):
    f = os.path.splitext(path)[0] + ".json"
    if not os.path.exists(f):
        return None
    with open(f, encoding="utf8") as h:
        raw = json.load(h)
    if isinstance(raw, dict):
        raw = raw.get("words")
    if not raw or not isinstance(raw, list) or not isinstance(raw[0], dict) or "word" not in raw[0]:
        print(f"LOOK: {os.path.basename(f)} holds no word times, so there is no speed and no ending", file=sys.stderr)
        return None
    if "start" in raw[0]:
        return [(w["word"].strip(), float(w["start"]), float(w["end"])) for w in raw]
    return [(w["word"].strip(), w["start_sample"] / rate, w["end_sample"] / rate) for w in raw]


def sentences(words):
    out, cur = [], []
    for w in words:
        cur.append(w)
        if re.search(r"[.?!…][\"'”’)]*$", w[0]):
            out.append(cur)
            cur = []
    return out + ([cur] if cur else [])


def load(path, folder):
    """the sound at its own sample rate, because times in samples depend on it"""
    if path.lower().endswith(".wav"):
        try:
            return parselmouth.Sound(path)
        except parselmouth.PraatError:
            pass
    ffmpeg = os.path.join(folder, "ffmpeg") if folder else shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("FFmpeg is needed to read this file. Give the folder that holds it with --ffmpeg")
    if not os.path.exists(path):
        raise ValueError("no such file")
    with tempfile.TemporaryDirectory() as box:
        wav = os.path.join(box, "a.wav")
        done = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-y", "-i", path, "-vn", "-ac", "1", "-c:a", "pcm_s16le", wav], capture_output=True, text=True, errors="replace")
        if done.returncode or not os.path.exists(wav):
            raise ValueError((done.stderr.strip().splitlines() or ["no sound in it"])[0])
        return parselmouth.Sound(wav)


def cut_out(path, skip, out, folder):
    """writes the sound without the given spans, and its words with the times that they have then"""
    try:
        spans = sorted(tuple(float(x) for x in s.split("-")) for s in skip.split(","))
    except ValueError:
        raise ValueError("--skip wants seconds, such as 12.5-18,40-44.2")
    if any(len(s) != 2 or s[0] >= s[1] for s in spans):
        raise ValueError("--skip wants the start before the end, such as 12.5-18,40-44.2")
    sound = load(path, folder)
    rate = sound.sampling_frequency
    keep = np.ones(sound.n_samples, bool)
    for a, b in spans:
        keep[int(a * rate):int(b * rate)] = False
    if keep.all() or not keep.any():
        raise ValueError("--skip leaves everything or nothing of the sound")
    parselmouth.Sound(sound.values[:, keep], rate).save(out, "WAV")
    words = read_words(path, rate)
    if words:
        gone = lambda t: sum(max(0, min(t, b) - a) for a, b in spans)
        left = [dict(word=w, start=round(s - gone(s), 3), end=round(e - gone(e), 3)) for w, s, e in words if not any(a <= (s + e) / 2 < b for a, b in spans)]
        with open(os.path.splitext(out)[0] + ".json", "w", encoding="utf8") as h:
            json.dump(left, h, ensure_ascii=False, indent=0)


def pauses(sound):
    """lengths of the silences of 0.12 s or more between the first and the last sound"""
    x, size = sound.values[0], int(sound.sampling_frequency / 100)
    level = np.sqrt((x[:len(x) // size * size].reshape(-1, size) ** 2).mean(1))
    gaps = np.diff(np.flatnonzero(level > np.percentile(level, 95) * .06)) / 100
    return gaps[gaps >= .12]


def study(path, folder=None):
    sound = load(path, folder)
    if sound.n_channels > 1:
        sound = sound.convert_to_mono()
    t, st, median = pitch_track(sound)
    step = np.abs(np.diff(st))
    r = dict(pitch=median, lift=np.nanpercentile(st, 95), drop=np.nanpercentile(st, 5), move=np.nanmean(step[step < 2]) * 100, secs=sound.duration)
    gaps = pauses(sound)
    if len(gaps):                                              # none at all: music or noise hides them
        r["count"], r["pause"], r["longest"] = 60 * len(gaps) / sound.duration, np.median(gaps), max(gaps)
    words, rows = read_words(path, sound.sampling_frequency), []
    if words:
        if words[-1][2] > sound.duration + 1:
            raise ValueError("word times run past the audio: they were made at another sample rate or for another file")
        gaps = [b[1] - a[2] for a, b in zip(words, words[1:])]
        r["wpm"] = 60 * len(words) / (words[-1][2] - words[0][1])
        r["silence"] = 100 * sum(g for g in gaps if g >= .2) / (words[-1][2] - words[0][1])
        for s in sentences(words):
            a, b = s[0][1], s[-1][2]
            talk = b - a - sum(max(0, y[1] - x[2]) for x, y in zip(s, s[1:]))
            inside, last = st[(t >= a) & (t <= b)], st[(t >= s[-1][1]) & (t <= b)]
            inside, last = inside[~np.isnan(inside)], last[~np.isnan(last)]
            digits = any(c.isdigit() for w in s for c in w[0])        # 1982 is one word here but many syllables
            rows.append(dict(at=a, speed=sum(syllables(w[0]) for w in s) / talk if talk > 0 and not digits else np.nan,
                             lift=np.percentile(inside, 95) if len(inside) > 9 else np.nan,
                             end=np.mean(last[-3:]) if len(last) > 3 else np.nan, text=" ".join(w[0] for w in s), n=len(s)))
        ends = np.array([x["end"] for x in rows if not np.isnan(x["end"])])
        long = [x["speed"] for x in rows if x["n"] > 2 and not np.isnan(x["speed"])]
        r["speed"] = np.median(long) if long else np.nan
        if len(ends):
            r["ending"], r["closed"] = np.median(ends), 100 * np.mean(ends <= -5)
    return r, rows


def span(target, form):
    low, high = form.format(target["low"]), form.format(target["high"])
    return low if low == high else f"{low} to {high}"


def outside(value, target, form, few):
    """a range from one or two recordings has no width, so it gets some: 15% of its middle"""
    room = .15 * abs(target["middle"]) if few else 0
    return not target["low"] - room <= value <= target["high"] + room and form.format(value) not in (form.format(target["low"]), form.format(target["high"]))


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("wav", nargs="+")
    p.add_argument("--sentences", action="store_true", help="also list every sentence")
    p.add_argument("--skip", help="spans of one recording to leave out, such as 12.5-18,40-44.2: clips, other voices. Needs --out")
    p.add_argument("--out", help="the WAV without them")
    p.add_argument("--save", help="write the usual range to this JSON")
    p.add_argument("--without", default="", help="columns that --save leaves out, such as silence,ending,closed,pauses when music plays under the voice")
    p.add_argument("--against", help="compare with a range saved before")
    p.add_argument("--as", dest="name", default="voice", help="name of the range, such as the language")
    p.add_argument("--ffmpeg", help="folder that holds ffmpeg, if it is not on PATH")
    a = p.parse_args()
    if a.skip or a.out:
        if not (a.skip and a.out) or len(a.wav) != 1 or os.path.exists(a.out):
            sys.exit("ERROR: --skip and --out go together, with one recording and a new file")
        try:
            cut_out(a.wav[0], a.skip, a.out, a.ffmpeg)
        except (OSError, ValueError, KeyError, parselmouth.PraatError) as e:
            sys.exit(f"ERROR: {a.wav[0]}: {str(e).splitlines()[0]}")
        a.wav = [a.out]
    target = {}
    if a.against:
        try:
            with open(a.against, encoding="utf8") as h:
                target = json.load(h).get("voice", {})
        except (OSError, ValueError) as e:
            sys.exit(f"ERROR: {a.against}: {e}")
        if a.name not in target:
            sys.exit(f"ERROR: {a.against} has no range called '{a.name}'. It has: {', '.join(target) or 'none'}")
        target = target[a.name]
    names = {"syl/s": ["speed"], "pauses": ["count", "pause", "longest"], "wds/min": ["wpm"]}
    known = ("pitch", "lift", "drop", "move", "syl/s", "silence", "ending", "closed", "pauses", "wds/min")
    asked = [c for c in a.without.split(",") if c]
    if wrong := [c for c in asked if c not in known]:
        sys.exit(f"ERROR: --without knows no {', '.join(wrong)}. It knows: {', '.join(known)}")
    leave = [k for c in asked for k in names.get(c, [c])]
    cols = [("pitch", "{:.0f}Hz"), ("lift", "{:+.1f}"), ("drop", "{:+.1f}"), ("move", "{:.0f}/s"), ("speed", "{:.1f}"), ("silence", "{:.0f}%"), ("ending", "{:+.1f}"), ("closed", "{:.0f}%")]
    print(f"{'file':32}" + "".join(f"{'syl/s' if c == 'speed' else c:>9}" for c, _ in cols))
    more = [("secs", "{:.0f}"), ("wpm", "{:.0f}"), ("count", "{:.0f}"), ("pause", "{:.2f}s"), ("longest", "{:.2f}s")]
    show = lambda r, cs: "".join(f"{f.format(r[c]) if c in r and not np.isnan(r[c]) else '-':>9}" for c, f in cs)
    bad, lists, all_rows = 0, [], []
    for path in a.wav:
        try:
            r, rows = study(path, a.ffmpeg)
        except (OSError, ValueError, KeyError, parselmouth.PraatError) as e:
            print(f"error: {path}: {str(e).splitlines()[0]}", file=sys.stderr)
            bad = 1
            continue
        name = os.path.join(os.path.basename(os.path.dirname(path)), os.path.basename(path))[-31:]
        print(f"{name:32}" + show(r, cols))
        lists.append((name, rows))
        all_rows.append((name, r))
    usual = {}
    for c, _ in cols + more[1:]:
        v = [r[c] for _, r in all_rows if c in r and not np.isnan(r[c])]
        if v:
            usual[c] = dict(low=float(min(v)), middle=float(np.median(v)), high=float(max(v)))
    parts = ("low", "middle", "high") if len(all_rows) > 1 else ()
    for k in parts:
        print(f"{k:32}" + show({c: x[k] for c, x in usual.items()}, cols))
    print(f"\n{'pauses in the sound':32}" + "".join(f"{h:>9}" for h in ("secs", "wds/min", "per min", "middle", "longest")))
    for name, r in all_rows:
        print(f"{name:32}" + show(r, more))
    for k in parts:
        print(f"{k:32}" + show({c: x[k] for c, x in usual.items()}, more))
    if a.save and all_rows:
        if len(all_rows) < 3:
            print("LOOK: fewer than three recordings give no range. --against will allow 15% on each side")
        old = {}
        if os.path.exists(a.save):
            with open(a.save, encoding="utf8") as h:
                old = json.load(h)
        old = {"about": ABOUT, **old}
        old.setdefault("voice", {})[a.name] = dict(files=[n for n, _ in all_rows], **{c: x for c, x in usual.items() if c not in leave})
        with open(a.save, "w", encoding="utf8") as h:
            json.dump(old, h, indent=1, ensure_ascii=False)
        print(f"saved {a.save}")
    heads = {"speed": "syl/s", "count": "pauses per min", "wpm": "words/min"}
    for name, r in all_rows if target else []:
        out = [f"{heads.get(c, c)} {f.format(r[c])} ({span(target[c], f)})" for c, f in cols + more[1:]
               if c in target and c in r and not np.isnan(r[c]) and outside(r[c], target[c], f, len(target["files"]) < 3)]
        print(f"{name}: " + ("outside of the usual range: " + ", ".join(out) if out else "everything inside the usual range"))
    for name, rows in lists if a.sentences else []:
        print(f"\n{name}\n{'second':>7}{'syl/s':>7}{'lift':>7}{'ending':>8}  sentence")
        for x in rows:
            print(f"{x['at']:7.1f}" + "".join("-".rjust(w) if np.isnan(x[k]) else format(x[k], f) for k, f, w in (("speed", "7.1f", 7), ("lift", "+7.1f", 7), ("end", "+8.1f", 8))) + f"  {x['text'][:70]}")
        if not rows:
            print("  no word times")
    return bad


if __name__ == "__main__":
    sys.exit(main())
