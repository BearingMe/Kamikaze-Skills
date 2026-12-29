# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Group the words of a listen.py JSON into captions, as an SRT file.

  captions.py narration.json                                   lines of up to 42 characters
  captions.py narration.json --max-words 3 --max-chars 20      short captions for vertical video
  captions.py narration.json --write "S R I=SRI" "I had to=ANA: I had to"      what is read is not always what is said:
                                                               letters, numbers, a login, the name of who speaks
  captions.py narration.json --add "7.1-9.6=[A phone rings]"   something heard that is not in the words: a caption of its own
"""
import argparse, json, re, sys
from pathlib import Path


# a line that is full should not end with one of these: it belongs to what comes next. English, Portuguese, Spanish, French, German, Italian
SMALL = set("""a an the of to in on at by for from with and or but as than that if is are was were his her its my your our their this
o os as um uma uns umas de do da dos das em no na nos nas num numa por pelo pela para pra pro com sem e ou mas que se seu sua meu minha ao aos à às é
el la los las un una unos unas del al en con y pero su sus mi es le les une des du au aux dans par pour avec et mais qui son sa ses est
der die das den dem ein eine einen und oder mit von zu im am auf für ist il lo gli uno di della alla nel per ma che è""".split())


def clock(seconds):
    ms = round(seconds * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def plain(word):
    return "".join(c for c in word.casefold() if c.isalnum())


def write(words, change):
    """put other words where some words are said, and share their time"""
    old, _, new = change.partition("="); want = [plain(w) for w in old.split() if plain(w)]
    if not want or not new.strip():
        sys.exit(f'error: cannot read --write "{change}". Example: --write "S R I=SRI"')
    out, i, found = [], 0, 0
    while i < len(words):
        said = words[i:i + len(want)]
        if [plain(w["word"]) for w in said] != want:
            out.append(words[i]); i += 1
            continue
        text = new.split(); end = re.search(r"[^\w]*$", said[-1]["word"])[0]; found += 1; i += len(want)
        if not re.search(r"[^\w]$", text[-1]):
            text[-1] += end
        at, step = said[0]["start"], (said[-1]["end"] - said[0]["start"]) / sum(map(len, text))
        for word in text:
            out.append({**said[0], "word": word, "start": round(at, 3), "end": round(at + step * len(word), 3)}); at += step * len(word)
    if not found:
        sys.exit(f'error: nobody says "{old.strip()}". Look for it in the JSON: punctuation and capitals do not matter')
    return out, found


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("words", type=Path)
    parser.add_argument("--out", type=Path, help="default: the same name with .srt")
    parser.add_argument("--max-chars", type=int, default=42)
    parser.add_argument("--max-words", type=int, default=99)
    parser.add_argument("--max-seconds", type=float, default=5)
    parser.add_argument("--gap", type=float, default=.3, help="a pause this long starts a new caption")
    parser.add_argument("--min-seconds", type=float, default=.5, help="keep a caption this long, if the next one leaves room")
    parser.add_argument("--hold", type=float, default=.3, help="keep a caption this long after its last word, if the next one leaves room")
    parser.add_argument("--small", metavar="WORDS", help='small words that a full line should not end with, for a language that has none here: "og i på en". "" turns this off')
    parser.add_argument("--add", nargs="+", default=[], metavar="FROM-UNTIL=TEXT", help="in seconds. It gives way to the words around it")
    parser.add_argument("--write", nargs="+", default=[], metavar="SAID=WRITTEN", help="changes every place where these words are said")
    args = parser.parse_args()

    words, captions = json.loads(args.words.read_text(encoding="utf-8")), []
    for change in args.write:
        words, found = write(words, change)
        print(f"{change}: {found} times" if found > 1 else change)
    small = SMALL if args.small is None else set(args.small.casefold().split())
    for word in words:
        last = captions[-1] if captions else None
        ended = last and (word["start"] - last[-1]["end"] >= args.gap or re.search(r"[.?!…][\"'”’)»]*$", last[-1]["word"]))
        if last and re.search(r"[$€£¥]$", last[-1]["word"]):              # never "R$" without its number
            last.append(word)
        elif not last or len(" ".join(w["word"] for w in [*last, word])) > args.max_chars or len(last) >= args.max_words \
                or word["end"] - last[0]["start"] > args.max_seconds or ended:
            carry = []
            while last and not ended and len(last) > 1 and len(carry) < min(3, args.max_words - 1) and last[-1]["word"].casefold() in small:
                carry.insert(0, last.pop())                                # "the" of the next line goes with it. With a comma after it, it stays
            if carry and len(" ".join(w["word"] for w in [*carry, word])) > args.max_chars:
                last += carry; carry = []
            captions.append([*carry, word])
        else:
            last.append(word)
    for extra in args.add:
        found = re.match(r"\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*=\s*(.+)", extra) or sys.exit(f'error: cannot read --add "{extra}". Example: --add "7.1-9.6=[A phone rings]"')
        start, end = float(found[1]), float(found[2])
        captions.append([{"word": found[3], "start": start, "end": end - args.hold}])
        near = [w["word"] for group in captions[:-1] for w in group if w["start"] < end and w["end"] > start]
        if near:
            print(f'LOOK  "{found[3]}" falls while this is said: {" ".join(near[:8])}')
    captions.sort(key=lambda group: group[0]["start"])
    text = []
    for number, group in enumerate(captions):
        start, end = group[0]["start"], group[-1]["end"]
        room = captions[number + 1][0]["start"] if number + 1 < len(captions) else end + args.min_seconds + args.hold
        end = min(max(end + args.hold, start + args.min_seconds), max(room, start + .05))
        text.append(f"{number + 1}\n{clock(start)} --> {clock(end)}\n{' '.join(w['word'] for w in group)}\n")
    out = args.out or args.words.with_suffix(".srt")
    out.write_text("\n".join(text), encoding="utf-8", newline="\n")
    print(f"{len(captions)} captions in {out}")
    if doubtful := [w for w in words if not w.get("sure", True)]:
        print(f"check the time of {len(doubtful)} words: " + ", ".join(f"{w['word']} ({w['start']:.1f}s)" for w in doubtful[:12]))


if __name__ == "__main__":
    main()
