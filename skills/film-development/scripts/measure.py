# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Measure a film script: length of each part, reading speed of the words on screen, and gaps in the times.

  uv run measure.py script.md [--wpm 165] [--reading 15] [--limit 60] [--voice speech.txt] [--parts parts.md]

--limit is the longest the film may be, in seconds or as 1:30. --voice saves only the spoken words, one paragraph per part.
--parts saves the parts without the chain and the notes, for a reader who must not know the story yet.
JSON goes to stdout. Problems with the file go to stderr (exit 1). A film over its limit is not an error: read "warnings".
"""
import argparse, json, re, sys
from pathlib import Path

TIME = r"(\d+:\d\d(?:\.\d+)?)"
PART = re.compile(rf"^##\s+(\d+)\s*[.:-]?\s*(.*?)\s*(?:\({TIME}\s*[-–]\s*{TIME}\))?\s*$")
LINE = re.compile(rf"^(?:[-*]\s+)?\**(VOICE|TEXT|SOUND|PICTURE|PAUSE)\**\s*(?:\(([^)]*)\))?\s*(?:{TIME}(?:\s*[-–]\s*{TIME})?)?\s*:\**\s*(.*)$")


def seconds(text):
    if ":" in text:
        minutes, rest = text.split(":")
        return int(minutes) * 60 + float(rest)
    return float(text)


def limit(text):
    try:
        return seconds(text)
    except ValueError:
        raise argparse.ArgumentTypeError("give seconds or minutes:seconds, such as 90 or 1:30")


def read(path):
    """The parts, each with its labelled lines, and their text as it stands in the file."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        sys.exit(f"error: cannot read {path}: {error}")
    parts, part, line, kept = [], None, None, []
    for number, row in enumerate(text.splitlines(), 1):
        head = PART.match(row)
        if head:
            part, line = {"part": head[1], "name": head[2], "from": head[3], "to": head[4], "lines": []}, None
            parts.append(part)
        elif row.startswith("#"):
            part = line = None
        if part is not None:
            kept.append(row)
        if part is not None and not head:
            found = LINE.match(row.strip())
            if found:
                line = {"kind": found[1], "who": found[2], "from": found[3], "to": found[4], "text": found[5], "row": number}
                part["lines"].append(line)
            elif row.strip() and line:                                          # the same line goes on
                line["text"] += " " + row.strip()
            elif row.strip():
                sys.exit(f"error: line {number} has no label. Start it with VOICE:, TEXT:, SOUND:, PICTURE: or PAUSE:")
            else:
                line = None
    if not parts:
        sys.exit('error: no parts found. A part starts with a heading such as "## 01 The bicycle" or "## 01 The bicycle (0:00-0:12)"')
    return parts, "\n".join(kept).strip() + "\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("script")
    parser.add_argument("--wpm", type=float, default=165, help="spoken words a minute, short pauses included. Slow 140, middle 165, fast 190. It changes with the language and the narrator")
    parser.add_argument("--reading", type=float, default=15, help="characters a second on screen: 15 suits most adults, 8 to 10 children, older people or words read out loud to someone")
    parser.add_argument("--limit", type=limit)
    parser.add_argument("--voice", help="save the spoken words here")
    parser.add_argument("--parts", help="save the parts here, without the chain and the notes")
    a = parser.parse_args()
    if a.wpm <= 0 or a.reading <= 0:
        parser.error("--wpm and --reading must be above 0")

    parts, kept = read(a.script)
    out, warnings, speech, clock, words_total, silence = [], [], [], 0.0, 0, 0.0
    for part in parts:
        label = f"part {part['part']}"
        for l in part["lines"]:
            if "{{" in l["text"]:
                warnings.append(f"line {l['row']}: still has a {{{{ note }}}}. It is not counted")
                l["text"] = re.sub(r"\s*\{\{.*?(\}\}|$)", "", l["text"])
        spoken = " ".join(l["text"] for l in part["lines"] if l["kind"] == "VOICE")
        speech.append(spoken)
        words = re.findall(r"[^\W_]+(?:[-'’.,][^\W_]+)*", spoken)
        words_total += len(words)
        longer = dict.fromkeys(w for w in words if re.search(r"\d\D?\d", w) or re.fullmatch(r"[A-Z]{2,5}", w))
        if longer:
            warnings.append(f"{label}: may take longer to say than this counts: {', '.join(longer)}")
        pause = 0.0
        for l in part["lines"]:
            if l["kind"] == "PAUSE":
                amount = re.match(r"\s*(\d+(?:\.\d+)?)", l["text"])
                if not amount:
                    sys.exit(f"error: line {l['row']}: PAUSE needs seconds, such as PAUSE: 2.5")
                pause += float(amount[1])
        silence += pause
        said = len(words) * 60 / a.wpm + pause
        row = {"part": part["part"], "name": part["name"]} | ({"words": len(words), "voice_seconds": round(said, 1)} if words else {})
        length = said
        if part["to"]:
            start, end = seconds(part["from"]), seconds(part["to"])
            length = end - start
            row["times"] = f"{part['from']}-{part['to']}"
            if length <= 0:
                warnings.append(f"{label}: ends before it starts")
            if abs(start - clock) > 0.05:
                warnings.append(f"{label}: starts at {start:g} s, but the part before ends at {clock:g} s")
            if said > length + 0.05:
                warnings.append(f"{label}: about {said:.1f} s of voice in {length:g} s")
            clock = end
        else:
            clock += said
        row["seconds"] = round(length, 1)
        for l in part["lines"]:
            last = l["from"] if l["kind"] == "SOUND" else l["to"] or l["from"]               # a sound may go on into the next parts
            if l["from"] and part["to"] and not (start - 0.05 <= seconds(l["from"]) <= seconds(last) <= end + 0.05):
                warnings.append(f"line {l['row']}: its time is outside {label}")
            if l["kind"] == "TEXT" and l["to"]:
                shown = seconds(l["to"]) - seconds(l["from"])
                speed = len(l["text"]) / shown if shown > 0 else 999
                if speed > a.reading:
                    warnings.append(f"line {l['row']}: {len(l['text'])} characters in {shown:g} s. Needs about {len(l['text']) / a.reading:.1f} s to read")
        texts = sorted((l for l in part["lines"] if l["kind"] == "TEXT" and l["to"]), key=lambda l: seconds(l["from"]))
        for before, after in zip(texts, texts[1:]):
            if seconds(after["from"]) < seconds(before["to"]) - 0.05:
                warnings.append(f"line {after['row']}: starts while the words of line {before['row']} are still on screen")
        out.append(row)
    if any(p["to"] for p in parts) and not all(p["to"] for p in parts):
        warnings.append("some parts have times and others do not")
    if a.limit and clock > a.limit:
        extra = f", about {(clock - a.limit) * a.wpm / 60:.0f} words" if words_total and not parts[-1]["to"] else ""
        warnings.append(f"{clock - a.limit:.1f} s over the limit{extra}")
    pace = {"wpm": a.wpm} if words_total else {}
    if a.limit and words_total and not any(p["to"] for p in parts) and a.limit > silence:
        pace["slowest_wpm_that_fits"] = round(words_total * 60 / (a.limit - silence) + 0.5)
    if a.parts:
        Path(a.parts).parent.mkdir(parents=True, exist_ok=True)
        Path(a.parts).write_text(kept, encoding="utf-8")
    if a.voice:
        if not words_total:
            sys.exit("error: this script has no VOICE lines")
        Path(a.voice).parent.mkdir(parents=True, exist_ok=True)
        Path(a.voice).write_text("\n\n".join(s for s in speech if s) + "\n", encoding="utf-8")
    saved = {key: value for key, value in (("voice", a.voice), ("parts_only", a.parts)) if value}
    print(json.dumps({"seconds": round(clock, 1), "words": words_total} | pace | {"warnings": warnings, "parts": out} | saved, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
