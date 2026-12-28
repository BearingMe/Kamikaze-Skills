# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy"]
# ///
"""Join voice takes into one narration, change only its pauses, and keep the time of every word.

  audio_join_voice.py takes/line_1.wav takes/line_2.wav --out voice.wav

Beside each take there must be a JSON with its words: [{"word", "start", "end"}], in seconds.
Writes voice.wav, and voice.json with the new times. Prints every pause it found, named <take>:<word before it>.

  --max-pause 0.3             a longer pause inside a take is cut to this
  --sentence 0.5 --comma 0.3  the same, after . ? ! : and after , ;
  --set 2:7=0.6 2:12=0.1      an exact pause after a word, longer or shorter. 2:end= is the pause after the take
"""
import argparse, json, subprocess, sys, wave
from pathlib import Path
import numpy as np
from common import FF, utf8

FADE = .003


def main():
    utf8()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("takes", nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--dir", help="folder where tools are installed")
    parser.add_argument("--gap", type=float, default=.45, help="pause between takes (default 0.45)")
    parser.add_argument("--max-pause", type=float, help="without it, pauses inside a take stay as they are")
    parser.add_argument("--sentence", type=float)
    parser.add_argument("--comma", type=float)
    parser.add_argument("--set", nargs="+", default=[], metavar="TAKE:WORD=SECONDS")
    parser.add_argument("--speed", type=float, default=1, help="of the whole narration, the pitch stays")
    parser.add_argument("--even", action="store_true", help="give every take the same level")
    args = parser.parse_args()
    if not .5 <= args.speed <= 2:
        sys.exit("ERROR: --speed goes from 0.5 to 2")
    exact = {}
    for item in args.set:
        try:
            place, value = item.split("=")
            take, word = place.split(":")
            exact[int(take), word if word == "end" else int(word)] = float(value)
        except ValueError:
            sys.exit(f"ERROR: --set takes <take>:<word>=<seconds>, such as 2:7=0.6, not {item}")
    ff, takes = FF(args.dir), []
    rate = max(int(ff.probe(take)[2]["sample_rate"]) for take in args.takes)
    for take in args.takes:
        source = take.with_suffix(".json")
        if not source.is_file():
            sys.exit(f"ERROR: no {source}. Make it with a speech-to-text skill that gives word times")
        words = json.loads(source.read_text(encoding="utf-8"))
        if not words or not all({"word", "start", "end"} <= set(word) for word in words):
            sys.exit(f"ERROR: {source} must be a list of words with start and end, in seconds")
        raw = subprocess.run([ff.ffmpeg, "-v", "error", "-nostdin", "-i", str(take), "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"], capture_output=True)
        if raw.returncode:
            sys.exit(f"ERROR: cannot read {take}: {raw.stderr.decode(errors='replace')[-300:]}")
        takes.append((take, words, np.frombuffer(raw.stdout, "<f4").copy()))

    step = rate // 200                                                  # 5 ms
    pieces, result, now, unknown, levels = [], [], 0.0, set(exact), []
    for number, (take, words, sound) in enumerate(takes, 1):
        frames = np.sqrt((sound[:len(sound) // step * step].reshape(-1, step) ** 2).mean(axis=1))
        top = np.percentile(frames, 95)
        quiet = frames < top * 10 ** (-36 / 20)
        if quiet.all() or not top:
            sys.exit(f"ERROR: {take} is silent")
        level = 20 * np.log10(np.sqrt((frames[frames > top * .1] ** 2).mean()))
        levels.append(level)
        if args.even:
            sound = sound * 10 ** ((levels[0] - level) / 20)
        edges = np.flatnonzero(np.diff(np.concatenate([[0], quiet.astype(int), [0]])))
        silences = [(a * step / rate, b * step / rate) for a, b in zip(edges[::2], edges[1::2])]
        loud = np.flatnonzero(~quiet)
        # The ends of a take: a little room is kept, because consonants start and fade softly.
        begin, finish = max(0, loud[0] * step / rate - .03), min(len(sound) / rate, (loud[-1] + 1) * step / rate + .08)
        cuts, notes = [], []                                            # cuts: (from, to, silence to put there)
        for i, (word, after) in enumerate(zip(words, words[1:]), 1):
            a, b = (word["start"] + word["end"]) / 2, (after["start"] + after["end"]) / 2
            inside = [(max(s, a), min(e, b)) for s, e in silences if min(e, b) - max(s, a) >= .04]
            s, e = max(inside, key=lambda item: item[1] - item[0], default=(0, 0))
            had, end = e - s, word["word"].rstrip("\"'”’)»")[-1:]
            limit = args.sentence if end in ".?!:…" and args.sentence is not None else args.comma if end in ",;" and args.comma is not None else args.max_pause
            want = exact.get((number, i), had if limit is None else min(had, limit))
            unknown.discard((number, i))
            if (number, i) in exact and had < .04:
                sys.exit(f"ERROR: --set {number}:{i}: there is no silence after '{word['word']}', the words run together")
            if had >= .15 or (number, i) in exact:
                notes.append(f"{number}:{i} {word['word']} {had:.2f}" + (f">{want:.2f}" if abs(want - had) > .01 else ""))
            if abs(want - had) > .01:
                kept = min(want, had)                                   # what stays is split between the end of one word and the start of the next
                cuts.append((s + kept * .55, e - kept * .45, max(0, want - had)))
        moves, cursor, shift = [], begin, now - begin
        for s, e, extra in [*cuts, (finish, None, 0)]:
            piece = sound[round(cursor * rate):round(s * rate)].copy()
            fade = min(len(piece) // 2, int(FADE * rate))
            if fade:
                piece[:fade] *= np.linspace(0, 1, fade)
                piece[-fade:] *= np.linspace(1, 0, fade)
            pieces += [piece, np.zeros(round(extra * rate), "f4")]
            moves.append((s, shift))
            if e is not None:
                shift += extra - (e - s)
                cursor = e
        for word in words:
            move = lambda t: next((d for s, d in moves if t <= s), moves[-1][1])
            start, end = word["start"] + move((word["start"] + word["end"]) / 2), word["end"] + move((word["start"] + word["end"]) / 2)
            result.append({**word, "start": max(now, start), "end": end, "take": number})
        length = sum(map(len, pieces)) / rate - now
        head, tail = loud[0] * step / rate - begin, finish - (loud[-1] + 1) * step / rate
        print(f"{number}  {take}  heard from {(now + head) / args.speed:.2f} to {(now + length - tail) / args.speed:.2f}, level {level:.1f} dB\n   pauses: " + (", ".join(notes) or "none"))
        now += length
        if number < len(takes) or (number, "end") in exact:
            # Measured from sound to sound, so the room kept at the ends counts.
            gap = exact.get((number, "end"), args.gap)
            pieces.append(np.zeros(round(max(0, gap - (.11 if number < len(takes) else .08)) * rate), "f4"))
            now += len(pieces[-1]) / rate
        unknown.discard((number, "end"))
    if unknown:
        sys.exit("ERROR: --set names a place that does not exist: " + ", ".join(f"{a}:{b}" for a, b in unknown))
    if not args.even and max(levels) - min(levels) > 3:
        print(f"LOOK  the takes differ by {max(levels) - min(levels):.1f} dB in level. If that is not intended, add --even")
    for before, after in zip(result, result[1:]):
        before["end"] = max(before["start"], min(before["end"], after["start"]))
    for word in result:
        word["start"], word["end"] = round(word["start"] / args.speed, 3), round(word["end"] / args.speed, 3)

    joined = np.concatenate(pieces)
    if (high := np.abs(joined).max()) > .99:
        joined *= .99 / high
    plain = args.out if args.speed == 1 else args.out.with_name(args.out.stem + "-normal-speed.wav")
    with wave.open(str(plain), "wb") as file:
        file.setparams((1, 2, rate, 0, "NONE", ""))
        file.writeframes((joined * 32767).astype("<i2").tobytes())
    if args.speed != 1:
        ff.run("-i", plain, "-af", f"atempo={args.speed}", "-c:a", "pcm_s16le", args.out)
        plain.unlink()
    args.out.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{args.out}: {ff.probe(args.out)[2]['seconds']:.2f} s, {len(result)} words")


if __name__ == "__main__":
    main()
