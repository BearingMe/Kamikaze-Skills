# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "praat-parselmouth"]
# ///
"""How a narration is delivered: level, liveliness, speed and sentence endings, side by side.

  uv run voice_delivery.py real_video.wav approved.wav new.wav
  uv run voice_delivery.py new.wav --sentences          (one line per sentence, to find where it goes wrong)

Speed and endings need word times: a JSON file with the same name beside the audio (new.json), a list of words with
"word" and either "start"/"end" in seconds or "start_sample"/"end_sample" at the audio's own sample rate. Keep the
punctuation in the words: sentences are cut at . ? ! Without the file, those columns show "-".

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
"""
import argparse, json, os, re, sys, unicodedata
import numpy as np
import parselmouth

LOW, HIGH = 65, 350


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
    if raw and "start" in raw[0]:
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


def study(path):
    sound = parselmouth.Sound(path)
    if sound.n_channels > 1:
        sound = sound.convert_to_mono()
    t, st, median = pitch_track(sound)
    step = np.abs(np.diff(st))
    r = dict(pitch=median, lift=np.nanpercentile(st, 95), drop=np.nanpercentile(st, 5), move=np.nanmean(step[step < 2]) * 100)
    words, rows = read_words(path, sound.sampling_frequency), []
    if words:
        if words[-1][2] > sound.duration + 1:
            raise ValueError("word times run past the audio: they were made at another sample rate or for another file")
        gaps = [b[1] - a[2] for a, b in zip(words, words[1:])]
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


def main():
    for s in (sys.stdout, sys.stderr):
        s.reconfigure(encoding="utf8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("wav", nargs="+")
    p.add_argument("--sentences", action="store_true", help="also list every sentence")
    a = p.parse_args()
    cols = [("pitch", "{:.0f}Hz"), ("lift", "{:+.1f}"), ("drop", "{:+.1f}"), ("move", "{:.0f}/s"), ("speed", "{:.1f}"), ("silence", "{:.0f}%"), ("ending", "{:+.1f}"), ("closed", "{:.0f}%")]
    print(f"{'file':32}" + "".join(f"{'syl/s' if c == 'speed' else c:>9}" for c, _ in cols))
    bad, lists = 0, []
    for path in a.wav:
        try:
            r, rows = study(path)
        except (OSError, ValueError, KeyError, parselmouth.PraatError) as e:
            print(f"error: {path}: {str(e).splitlines()[0]}", file=sys.stderr)
            bad = 1
            continue
        name = os.path.join(os.path.basename(os.path.dirname(path)), os.path.basename(path))[-31:]
        print(f"{name:32}" + "".join(f"{f.format(r[c]) if c in r and not np.isnan(r[c]) else '-':>9}" for c, f in cols))
        lists.append((name, rows))
    for name, rows in lists if a.sentences else []:
        print(f"\n{name}\n{'second':>7}{'syl/s':>7}{'lift':>7}{'ending':>8}  sentence")
        for x in rows:
            print(f"{x['at']:7.1f}" + "".join("-".rjust(w) if np.isnan(x[k]) else format(x[k], f) for k, f, w in (("speed", "7.1f", 7), ("lift", "+7.1f", 7), ("end", "+8.1f", 8))) + f"  {x['text'][:70]}")
        if not rows:
            print("  no word times")
    return bad


if __name__ == "__main__":
    sys.exit(main())
