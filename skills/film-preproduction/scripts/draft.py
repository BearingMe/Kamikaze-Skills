# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow"]
# ///
"""Turn a script and its list of shots into a cheap draft of the film, before the real pictures exist.

  uv run draft.py --script script.md --shots shots.md --assets assets.md --out draft --audio narration.wav --words narration.json
  uv run draft.py --script script.md --shots shots.md --assets assets.md --out draft          no sound yet

An asset without a file is drawn as a card with its id and what it must show. An asset with a file is shown as it is, so run
it again when files arrive. Without --audio, each SOUND of the script is a short tone, except in a part whose shots play sound
files, and the words of a voice are on screen at --wpm. With --audio, add --tones to hear those tones over it.

Writes in --out:
  draft.mp4          the draft, half size, with the number of each shot above the picture
  sheet-1.png ...    the middle of every shot, over what is said or heard, [the text shown] and, in blue, the picture planned
  times.json         start and end of every shot and part, in seconds
Prints the length and the warnings as JSON. Problems with the files go to stderr (exit 1).
"""
import argparse, array, colorsys, difflib, hashlib, json, math, re, shutil, subprocess, sys, tempfile, unicodedata, wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

RATE = 24000
BANDS = {"top": (.17, .33), "middle": (.42, .58), "low": (.63, .79), "bottom": (.8, .97)}      # where words on screen and captions sit, as parts of the height
STILL = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
TIME = r"(\d+:\d\d(?:\.\d+)?)"
PART = re.compile(rf"^##\s+(\d+)\s*[.:-]?\s*(.*?)\s*(?:\({TIME}\s*[-–]\s*{TIME}\))?\s*$")
LINE = re.compile(rf"^(?:[-*]\s+)?\**(VOICE|TEXT|SOUND|PICTURE|PAUSE)\**\s*(?:\(([^)]*)\))?\s*(?:{TIME}(?:\s*[-–]\s*{TIME})?)?\s*:\**\s*(.*)$")


def stop(message):
    sys.exit(f"error: {message}")


def text_of(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        stop(f"cannot read {path}: {error}")


def seconds(text):
    if ":" in text:
        minutes, rest = text.split(":")
        return int(minutes) * 60 + float(rest)
    return float(text)


def plain(word):
    word = unicodedata.normalize("NFD", word.casefold())
    return "".join(c for c in word if c.isalnum())


def words_in(text):
    return [w for w in text.split() if plain(w)]


# ---------------------------------------------------------------- the three files

def read_script(path):
    parts, part, line = [], None, None
    for row in text_of(path).splitlines():
        head = PART.match(row)
        if head:
            part, line = {"part": int(head[1]), "name": head[2], "from": head[3] and seconds(head[3]), "to": head[4] and seconds(head[4]), "lines": []}, None
            parts.append(part)
        elif row.startswith("#"):
            part = line = None
        elif part and (found := LINE.match(row.strip())):
            line = {"kind": found[1], "from": found[3] and seconds(found[3]), "to": found[4] and seconds(found[4]), "text": found[5]}
            part["lines"].append(line)
        elif part and line and row.strip():
            line["text"] += " " + row.strip()
        else:
            line = None
    if not parts:
        stop(f'no parts in {path}. A part starts with a heading such as "## 01 The bicycle"')
    if any(p["to"] is not None for p in parts) and not all(p["to"] is not None for p in parts):
        stop("some parts of the script have times and others do not")
    return parts


def rows(block):
    """The rows of the first table in a piece of markdown, as dictionaries with lower-case keys."""
    head, out = None, []
    for row in block.splitlines():
        if not row.strip().startswith("|"):
            if head and out:
                break
            continue
        cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", row.strip().strip("|"))]
        if head is None:
            head = [c.casefold() for c in cells]
        elif not all(re.fullmatch(r":?-+:?", c) for c in cells):
            out.append(dict(zip(head, cells + [""] * len(head))))
    return out


def read_shots(path):
    text = text_of(path)
    size = re.search(r"\*\*Size:?\*\*:?\s*(\d+)\s*[x×]\s*(\d+)(?:\D+?(\d+(?:\.\d+)?)\s*fps)?", text)
    if not size:
        stop(f'{path} has no size. Add a line such as "**Size:** 1080x1920, 30 fps"')
    bands = {}
    for name, usual in (("Words", "low"), ("Captions", "none")):
        found = re.search(rf"\*\*{name}:?\*\*:?\s*(\w+)", text)
        bands[name] = found[1].casefold() if found else usual
        if bands[name] not in BANDS and (name, bands[name]) != ("Captions", "none"):
            stop(f'{path}: write "**{name}:**" as {", ".join(BANDS)}' + (" or none" if name == "Captions" else ""))
    shots = []
    for block in re.split(r"(?m)^(?=## )", text):
        head = PART.match(block.splitlines()[0]) if block.startswith("## ") else None
        if not head:
            continue
        for row in rows(block):
            if missing := {"shot", "from", "asset", "picture"} - set(row):
                stop(f"part {head[1]} of {path}: the table needs the columns Shot, From, Asset, Picture. Missing: {', '.join(sorted(missing))}")
            layers = []
            for piece in row["asset"].strip("` ").split("+"):
                if piece.strip(" -–—"):
                    found = re.fullmatch(r"\s*(\w+)\s*(?:@\s*([\d:.]+))?((?:\s+(?:fit|sound|ok|text))*)(?:\s+after\s+(\d+(?:\.\d+)?))?\s*", piece)
                    if not found:
                        stop(f'shot {int(head[1]):02d}.{row["shot"]}: cannot read the asset "{piece.strip()}". Write a03, a03 @ 12.5, a03 fit, a03 sound, a03 text, a03 ok, a02 + a05, or a02 + m01 sound after 1.5')
                    layers.append({"id": found[1], "at": seconds(found[2]) if found[2] else 0.0, "fit": "fit" in found[3], "sound": "sound" in found[3], "ok": "ok" in found[3], "text": "text" in found[3], "after": float(found[4] or 0)})
            shots.append({"part": int(head[1]), "shot": f"{int(head[1]):02d}.{row['shot']}", "from": row["from"], "layers": layers, "picture": re.sub(r"[`*]", "", row["picture"])})
    if not shots:
        stop(f'no shots in {path}. Each part needs a heading such as "## 01 The bicycle" and a table under it')
    return (int(size[1]), int(size[2])), float(size[3] or 30), bands["Words"], bands["Captions"], shots


def read_assets(path):
    assets = {}
    for row in rows(text_of(path)):
        if missing := {"asset", "must show", "how", "file"} - set(row):
            stop(f"{path}: the table needs the columns Asset, Must show, How, File. Missing: {', '.join(sorted(missing))}")
        name = row["asset"].strip("` ")
        file = re.sub(r"^\[[^\]]*\]\((.*)\)$", r"\1", row["file"]).strip("` -–—")
        assets[name] = {"show": re.sub(r"[`*]", "", row["must show"]), "how": row["how"], "file": (Path(path).parent / file).resolve() if file else None,
                        "stand_in": "stand-in" in row.get("state", "").casefold()}
    return assets


# ---------------------------------------------------------------- when everything happens

def time_words(parts, args, warnings):
    """Give every spoken word of the script a start and an end."""
    spoken = [(p, l, w) for p in parts for l in p["lines"] if l["kind"] == "VOICE" for w in words_in(l["text"])]
    for p in parts:
        for l in p["lines"]:
            l["words"] = []
    if args.words:
        try:
            heard = [w for w in json.loads(text_of(args.words)) if plain(w["word"])]
        except (ValueError, KeyError, TypeError):
            stop(f'{args.words} is not a list of words such as [{{"word": "hello", "start": 0.1, "end": 0.4}}]')
        times = [None] * len(spoken)
        match = difflib.SequenceMatcher(None, [plain(w) for _, _, w in spoken], [plain(w["word"]) for w in heard], autojunk=False)
        for a, b, n in match.get_matching_blocks():
            for k in range(n):
                times[a + k] = (heard[b + k]["start"], heard[b + k]["end"])
        lost = sum(t is None for t in times)
        if spoken and lost > len(spoken) / 3:
            stop(f"{lost} of {len(spoken)} words of the script are not in {args.words}. Is it the right recording?")
        if lost:
            warnings.append(f"{lost} words of the script were not heard as written. Their times are estimates")
        known = [i for i, t in enumerate(times) if t]
        for i, t in enumerate(times):                                           # spread the lost ones between their neighbours
            if t is None:
                before = max((k for k in known if k < i), default=None)
                after = min((k for k in known if k > i), default=None)
                left = times[before][1] if before is not None else 0.0
                right = times[after][0] if after is not None else left + .3 * (len(times) - (before if before is not None else -1) - 1)
                first = before + 1 if before is not None else 0
                gap = (right - left) / ((after if after is not None else len(times)) - first)
                times[i] = (left + (i - first) * gap, left + (i - first + 1) * gap)
        for (p, l, w), (start, end) in zip(spoken, times):
            l["words"].append((w, start, end))
    elif spoken:
        clock, each = 0.0, 60 / args.wpm
        for p in parts:
            clock = p["from"] if p["from"] is not None else clock
            for l in p["lines"]:
                if l["kind"] == "PAUSE" and (amount := re.match(r"\s*(\d+(?:\.\d+)?)", l["text"])):
                    clock += float(amount[1])
                for w in words_in(l["text"]) if l["kind"] == "VOICE" else []:
                    l["words"].append((w, clock, clock + each))
                    clock += each
        parts[-1]["silence"] = clock                                            # a pause may close the film


def time_parts(parts, length, warnings):
    """Start and end of each part, and of each TEXT and SOUND in it."""
    timed = parts[0]["to"] is not None
    if not timed:
        said = [[w for l in p["lines"] for w in l["words"]] for p in parts]
        if not all(said):
            stop(f"part {parts[said.index([])]['part']:02d} has no VOICE and no times. Give every part its times")
        cuts = [0.0] + [(a[-1][2] + b[0][1]) / 2 for a, b in zip(said, said[1:])]
        for p, start, end in zip(parts, cuts, cuts[1:] + [max(length or 0, said[-1][-1][2] + .3, parts[-1].get("silence", 0))]):
            p["from"], p["to"] = start, end
    for p in parts:
        above = (p["from"], p["to"])
        for l in p["lines"]:
            if l["words"]:
                above = (l["words"][0][1], l["words"][-1][2])
            if l["kind"] == "TEXT" and l["from"] is None:
                l["from"], l["to"], l["follows"] = *above, True
            elif l["kind"] == "TEXT" and l["to"] is None:
                l["to"] = p["to"]
            elif l["kind"] == "SOUND" and l["from"] is None:
                l["from"] = above[1] if any(k["words"] for k in p["lines"]) else p["from"]
    end = parts[-1]["to"]
    if length and abs(length - end) > .5:
        warnings.append(f"the sound lasts {length:.1f} s and the script {end:.1f} s")
    return end


def time_shots(shots, parts, end, fps, warnings):
    by_part = {p["part"]: p for p in parts}
    for number in sorted({s["part"] for s in shots} - set(by_part)):
        stop(f"shots.md has a part {number:02d} that the script does not have")
    for p in parts:
        if not any(s["part"] == p["part"] for s in shots):
            warnings.append(f"part {p['part']:02d} has no shots")
    last = None
    for shot in shots:
        part = by_part[shot["part"]]
        first = last is None or last["part"] != shot["part"]
        said = [w for l in part["lines"] for w in l["words"]]
        where, quoted = shot["from"], re.fullmatch(r"[\"'“”«‘’](.+)[\"'“”»‘’]", shot["from"])
        if where.casefold() == "start" or (first and not where):
            shot["start"] = part["from"]
        elif where.casefold() == "end":
            shot["start"] = said[-1][2] if said else part["from"]
        elif re.fullmatch(r"\+\s*\d+(\.\d+)?", where):
            shot["start"] = (part["from"] if first else last["start"]) + float(where[1:])
        elif re.fullmatch(r"\d+:\d\d(\.\d+)?", where):
            shot["start"] = seconds(where)
        elif quoted:
            wanted, heard = [plain(w) for w in words_in(quoted[1])], [plain(w[0]) for w in said]
            after = -1 if first else last["start"]
            spots = [i for i in range(len(heard) - len(wanted) + 1) if heard[i:i + len(wanted)] == wanted]
            later = [i for i in spots if said[i][1] > after + .01]
            if not later:
                stop(f'shot {shot["shot"]}: "{quoted[1]}" is ' + ("said before the shot above it starts" if spots else "not in the VOICE lines of its part"))
            shot["start"] = part["from"] if first and later[0] == 0 else said[later[0]][1]
        else:
            stop(f'shot {shot["shot"]}: cannot read From "{where}". Write start, end, "words of the voice", 0:12.5 or +2.5')
        if last and shot["start"] <= last["start"]:
            stop(f'shot {shot["shot"]} starts at {shot["start"]:.2f} s, not after {last["shot"]} at {last["start"]:.2f} s')
        last = shot
    if shots[0]["start"] > .05:
        warnings.append(f"nothing on screen until {shots[0]['start']:.1f} s")
        shots[0]["start"] = 0.0
    for shot, after in zip(shots, shots[1:] + [None]):
        shot["end"] = after["start"] if after else end
        if shot["end"] - shot["start"] < 1 / fps:
            stop(f'shot {shot["shot"]} starts after the film ends')


def sentences(words, few=7, most=14):
    """Short pieces of a voice line, to read along: (start, end, text)."""
    out, piece = [], []
    for word in words:
        piece.append(word)
        if word[0][-1] in ".?!…" or len(piece) >= most or len(piece) >= few and word[0][-1] in ",;:":
            out.append(piece)
            piece = []
    return [(p[0][1], p[-1][2], " ".join(w[0] for w in p)) for p in out + ([piece] if piece else [])]


# ---------------------------------------------------------------- pictures

def font(size):
    for name in ("arial.ttf", "Arial.ttf", "DejaVuSans.ttf", "NotoSans-Regular.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def wrap(text, face, width):
    out = []
    for row in text.split("\n"):
        line = ""
        for word in row.split() or [""]:
            if line and face.getlength(f"{line} {word}") > width:
                out.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
            while face.getlength(line) > width and len(line) > 1:               # one very long word, or a script without spaces
                cut = next(n for n in range(len(line) - 1, 0, -1) if n == 1 or face.getlength(line[:n]) <= width)
                out.append(line[:cut])
                line = line[cut:]
        out.append(line)
    return out


def write(draw, box, text, size, fill="white", middle=False, back=None):
    """Write inside a box, smaller if it does not fit. Returns the bottom of the text."""
    left, top, right, bottom = box
    while True:
        face = font(size)
        lines = wrap(text, face, right - left)
        height = len(lines) * size * 1.25
        if height <= bottom - top or size <= 9:
            break
        size -= 1
    y = top + (max(0, bottom - top - height) / 2 if middle else 0)
    for row in lines:
        x = left + ((right - left - face.getlength(row)) / 2 if middle else 0)
        if back and row:
            draw.rectangle((x - 6, y - 2, x + face.getlength(row) + 6, y + size * 1.2), fill=back)
        draw.text((x, y), row, fill, face)
        y += size * 1.25
    return y


def free(low, high, taken):
    """The widest part of a height that no band covers."""
    edges = [(low, low)] + sorted(band for band in taken if band[1] > low and band[0] < high) + [(high, high)]
    return max(((a[1], b[0]) for a, b in zip(edges, edges[1:])), key=lambda gap: gap[1] - gap[0])


def card(name, asset, picture, size, room):
    """The stand-in for something that does not exist yet, written in the free part of its height."""
    width, height = size
    hue = int(hashlib.md5(name.encode()).hexdigest()[:4], 16) / 65536
    image = Image.new("RGB", size, tuple(int(c * 255) for c in colorsys.hsv_to_rgb(hue, .55, .32)))
    draw, unit = ImageDraw.Draw(image), min(size)
    draw.rectangle((8, 8, width - 9, height - 9), outline="#ffffff60", width=2)
    top, tall = room[0] * height, (room[1] - room[0]) * height
    y = write(draw, (24, top + 6, width - 24, top + tall * .4), name + (f"  ({asset['how']})" if asset else ""), unit // 9, "#ffd84a")
    show = (asset or {}).get("show") or ""
    y = write(draw, (24, y + 6, width - 24, top + tall * .65), show, unit // 18)
    if picture != show:
        write(draw, (24, y + 8, width - 24, top + tall - 6), picture, unit // 20, "#c8c8c8")
    return image


def place(image, size, fit):
    image = ImageOps.exif_transpose(image).convert("RGBA")
    done = Image.new("RGBA", size, "#101010")
    image = ImageOps.contain(image, size) if fit else ImageOps.fit(image, size)
    done.alpha_composite(image, ((size[0] - image.width) // 2, (size[1] - image.height) // 2))
    return done


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--script", required=True)
    parser.add_argument("--shots", required=True)
    parser.add_argument("--assets", required=True)
    parser.add_argument("--out", required=True, help="folder for the draft")
    parser.add_argument("--audio", help="the voice, song or recording that leads the film")
    parser.add_argument("--tones", action="store_true", help="also put a tone at each SOUND over --audio")
    parser.add_argument("--words", help="its words with their times, as JSON. Needed when shots start on words")
    parser.add_argument("--wpm", type=float, help="words a minute, while there is no recording of the voice. Default: the pace of the draft already in --out, or 165")
    parser.add_argument("--longest", type=float, help="warn about a picture that stays longer than this, in seconds")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="path of ffmpeg, if it is not on PATH. ffprobe must be beside it")
    a = parser.parse_args()
    if not a.wpm:
        try:
            a.wpm = json.loads((Path(a.out) / "times.json").read_text(encoding="utf-8")).get("wpm") or 165
        except (OSError, ValueError):
            a.wpm = 165
    ffmpeg = shutil.which(a.ffmpeg) or stop("FFmpeg not found. Install it, or give its path with --ffmpeg")
    ffprobe = shutil.which(str(Path(ffmpeg).with_name("ffprobe"))) or shutil.which("ffprobe") or stop("ffprobe not found beside ffmpeg")

    def run(*options):
        done = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-y", *map(str, options)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode:
            stop("ffmpeg failed: " + done.stderr.strip()[-600:])

    def probe(path):
        done = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", str(path)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode:
            stop(f"cannot open {path}: {done.stderr.strip()[-300:]}")
        found = json.loads(done.stdout)
        picture = next((s for s in found["streams"] if s["codec_type"] == "video"), {})
        return {"length": float(found["format"].get("duration", 0)), "size": (picture.get("width"), picture.get("height")),
                "sound": any(s["codec_type"] == "audio" for s in found["streams"])}

    warnings, parts, (full, fps, words_at, captions_at, shots), assets = [], read_script(a.script), read_shots(a.shots), read_assets(a.assets)
    if a.audio and not a.words and parts[0]["to"] is None:
        stop("a script without times needs --words with --audio, to know when each part starts")
    length = probe(a.audio)["length"] if a.audio else None
    time_words(parts, a, warnings)
    end = time_parts(parts, length, warnings)
    time_shots(shots, parts, end, fps, warnings)

    # What is wrong with the list and its files
    used = {}
    for shot in shots:
        hold = shot["end"] - shot["start"]
        meant = any(l["ok"] for l in shot["layers"])
        if a.longest and hold > a.longest and not meant:
            warnings.append(f"{shot['shot']} stays {hold:.1f} s, longer than {a.longest:g}")
        if hold < .8 and not meant:
            warnings.append(f"{shot['shot']} stays only {hold:.2f} s")
        for layer in shot["layers"]:
            used.setdefault(layer["id"], []).append((shot, layer))
    for name in used.keys() - assets.keys():
        warnings.append(f"{name} is used in {used[name][0][0]['shot']} but is not in the list of assets")
    for name in [n for n in assets if n not in used and not re.search("sound|unseen", assets[n]["how"].casefold())]:
        warnings.append(f"{name} is in the list of assets but no shot uses it")
    ready, facts = {}, {}
    for name in used:
        file = assets.get(name, {}).get("file")
        if not file:
            continue
        if not file.is_file():
            warnings.append(f"{name}: there is no file {file}")
            continue
        ready[name], facts[name] = file, probe(file)
        facts[name]["still"] = file.suffix.casefold() in STILL
        width, height = facts[name]["size"]
        if not width:
            if not all(layer["sound"] for _, layer in used[name]):
                stop(f"{name}: {file.name} has no picture. To hear it from the start of a shot, write {name} sound")
            continue
        for shot, layer in used[name]:
            if shot["layers"][0] is layer:
                larger = (min if layer["fit"] else max)(full[0] / width, full[1] / height)
                if larger > 1.5 and shot is used[name][0][0]:
                    warnings.append(f"{name} is {width}x{height}: it would be enlarged {larger:.1f} times in {shot['shot']}")
            need = layer["at"] + shot["end"] - shot["start"]
            if not facts[name]["still"] and need > facts[name]["length"] + .1:
                warnings.append(f"{name} ends {need - facts[name]['length']:.1f} s before {shot['shot']} does. Its last frame stays")

    for shot in shots:                                                          # only pictures are drawn
        shot["ids"] = [l["id"] for l in shot["layers"]]
        shot["heard"] = [l for l in shot["layers"] if l["id"] in ready and not facts[l["id"]]["size"][0] or l["id"] not in ready and "sound" in assets.get(l["id"], {}).get("how", "").casefold()]
        shot["layers"] = [l for l in shot["layers"] if l not in shot["heard"]]

    scale = 540 / min(full)
    size = tuple(round(side * scale / 2) * 2 for side in full)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    texts = [(l["from"], l["to"], l["text"]) for p in parts for l in p["lines"] if l["kind"] == "TEXT"]
    played = set() if a.tones else {s["part"] for s in shots if any(l["id"] in ready for l in s["heard"])}
    sounds = [(l["from"], l["to"], l["text"]) for p in parts for l in p["lines"] if l["kind"] == "SOUND"]
    tones = [(l["from"], l["to"], l["text"]) for p in parts for l in p["lines"] if l["kind"] == "SOUND" and p["part"] not in played]
    for l in [l for p in parts for l in p["lines"] if l["kind"] == "TEXT" and l.get("follows") and l["to"] - l["from"] > max(6, len(l["text"]) / 5)]:
        warnings.append(f'"{l["text"][:40]}" stays {l["to"] - l["from"]:.1f} s, as long as the VOICE line above it. For less, split that line in two in the script')
    for start, stop_, text in texts:
        if len(text) / max(.1, stop_ - start) > 15:
            warnings.append(f'"{text[:40]}" is on screen for {stop_ - start:.1f} s and needs about {len(text) / 15:.1f} s to be read')
    voiced = [l["words"] for p in parts for l in p["lines"] if l["words"]]
    captions = [piece for words in voiced for piece in sentences(words, 3, 5)] if captions_at != "none" else []
    lines = [] if a.audio or captions else [piece for words in voiced for piece in sentences(words)]
    head, foot = 30, 70 if lines else 0                                          # bands for the label and the voice, so nothing is covered
    if captions and texts and captions_at == words_at:
        warnings.append(f"the captions and the words on screen are both {words_at}, one over the other")
    taken = ([BANDS[words_at]] if texts else []) + ([BANDS[captions_at]] if captions else [])
    toned = a.tones or not a.audio
    notes = [] if not toned else [(start, start + 1.2, text) for start, _, text in tones]

    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)

        # A new piece whenever anything on screen changes
        pieces = []
        for shot in shots:
            marks = {shot["start"], shot["end"]} | {t for group in (texts, captions, lines, notes) for one in group for t in one[:2] if shot["start"] < t < shot["end"]}
            frames = sorted({round(t * fps) for t in marks})
            pieces += [(shot, begin, stop_) for begin, stop_ in zip(frames, frames[1:])]

        def draw(job):
            number, (shot, begin, finish) = job
            now, layers = (begin + .5) / fps, shot["layers"]
            into = begin / fps - shot["start"]
            moving = [l for l in layers if l["id"] in ready and not facts[l["id"]]["still"]]
            whole = (size[0], size[1] + head + foot)
            top = Image.new("RGBA", whole, (0, 0, 0, 0))
            inset = (round(size[0] * .7), round(size[1] * .45))                  # from .275 to .725 of the height
            spot = ((size[0] - inset[0]) // 2, (size[1] - inset[1]) // 2)
            base = Image.new("RGBA", whole, "black")
            for i, layer in enumerate(layers):
                room = size if i == 0 else inset
                if layer in moving:
                    continue
                name = layer["id"]
                if name in ready:
                    with Image.open(ready[name]) as image:
                        picture = place(image, room, layer["fit"]) if i == 0 else ImageOps.contain(image.convert("RGBA"), room)
                else:
                    open_at = free(.16, .97, taken) if i == 0 else [(edge - .275) / .45 for edge in free(.29, .71, taken)]
                    picture = card(name, assets.get(name), shot["picture"], room, open_at).convert("RGBA")
                (base if i == 0 else top).alpha_composite(picture, (0, head) if i == 0 else ((size[0] - picture.width) // 2, head + (size[1] - picture.height) // 2))
            pen = ImageDraw.Draw(top)
            write(pen, (8, 5, size[0] - 8, head), f"{shot['shot']}   {begin / fps:.1f} s", 16, "#ffd84a")
            heard = "\n".join("sound: " + text for start, stop_, text in notes if start <= now < stop_)
            if heard:
                write(pen, (10, head + 6, size[0] - 10, head + size[1] * .16), heard, 15, "#9be7ff", back="#000000b0")
            shown = "\n".join(text for start, stop_, text in texts if start <= now < stop_)
            if shown and not any(l["text"] and l["id"] in ready for l in layers):       # else the picture already has the words in it
                write(pen, (20, head + size[1] * BANDS[words_at][0], size[0] - 20, head + size[1] * BANDS[words_at][1]), shown, min(size) // 14, "white", True, "#000000c0")
            for start, stop_, text in captions:
                if start <= now < stop_:
                    write(pen, (20, head + size[1] * BANDS[captions_at][0], size[0] - 20, head + size[1] * BANDS[captions_at][1]), text, min(size) // 15, "#ffffff", True, "#30303090")
            for start, stop_, text in lines:
                if start <= now < stop_:
                    write(pen, (12, head + size[1] + 4, size[0] - 12, whole[1] - 4), text, 18, "#e8e8e8", True)
            target, inputs = folder / f"{number:04d}.mp4", []
            if not moving:
                base.alpha_composite(top)
                base.convert("RGB").save(folder / f"{number:04d}.png", compress_level=1)
                inputs, graph = ["-loop", 1, "-framerate", fps, "-i", folder / f"{number:04d}.png"], f"[0:v]fps={fps},setsar=1,format=yuv420p[v]"
            else:
                base.convert("RGB").save(folder / f"{number:04d}b.png")
                top.save(folder / f"{number:04d}t.png")
                inputs = ["-loop", 1, "-framerate", fps, "-i", folder / f"{number:04d}b.png"]
                graph, under = "", "0:v"
                for k, layer in enumerate(moving, 1):
                    first, begin_at = layer is layers[0], layer["at"] + into
                    begin_at = min(begin_at, max(0, facts[layer["id"]]["length"] - .1))
                    inputs += ["-ss", f"{begin_at:.3f}", "-i", ready[layer["id"]]]
                    room = size if first else inset
                    how = "decrease" if layer["fit"] or not first else "increase"
                    crop = f",crop={room[0]}:{room[1]}" if how == "increase" else ""
                    graph += (f"[{k}:v]setpts=PTS-STARTPTS,fps={fps},scale={room[0]}:{room[1]}:force_original_aspect_ratio={how}:force_divisible_by=2{crop},setsar=1,"
                              f"tpad=stop_mode=clone:stop_duration=600[m{k}];[{under}][m{k}]overlay=(W-w)/2:{head}+({size[1]}-h)/2[u{k}];")
                    under = f"u{k}"
                inputs += ["-loop", 1, "-framerate", fps, "-i", folder / f"{number:04d}t.png"]
                graph += f"[{under}][{len(moving) + 1}:v]overlay=0:0,fps={fps},setsar=1,format=yuv420p[v]"
            run(*inputs, "-filter_complex", graph, "-map", "[v]", "-frames:v", finish - begin, "-an", "-c:v", "libx264", "-preset", "ultrafast", "-crf", 24, "-threads", 2, target)
            return target

        with ThreadPoolExecutor(4) as pool:
            made = list(pool.map(draw, enumerate(pieces)))
        (folder / "list.txt").write_text("".join(f"file '{m.name}'\n" for m in made), encoding="utf-8")

        # The sound: the real one, or tones where the sounds go
        tracks = [Path(a.audio)] if a.audio else []
        if toned:
            tracks.append(folder / "tones.wav")
            kinds, samples = {}, array.array("h", bytes(2 * int(end * RATE + 1)))
            for start, stop_, text in tones:
                kind = plain(re.sub(r"\d+", "", re.split(r"[,.;:(]", text)[0]))      # "stroke 1 of 12" and "stroke 2 of 12" sound alike
                pitch = 262 * 2 ** (kinds.setdefault(kind, len(kinds)) % 13 / 5)
                long, loud = (stop_ - start, 700) if stop_ else (.18, 9000)
                for i in range(int(min(long, end - start) * RATE)):
                    at = int(start * RATE) + i
                    fade = min(1, i / 120) * (1 if stop_ else math.exp(-i / RATE * 18))
                    if at < len(samples):
                        samples[at] = max(-32000, min(32000, samples[at] + int(loud * fade * math.sin(2 * math.pi * pitch * i / RATE))))
            with wave.open(str(tracks[-1]), "wb") as file:
                file.setnchannels(1), file.setsampwidth(2), file.setframerate(RATE)
                file.writeframes(samples.tobytes())
        own = [(s, l) for s in shots for l in s["layers"] + s["heard"] if l["sound"] and l["id"] in ready]
        for shot, layer in [(s, l) for s, l in own if not facts[l["id"]]["sound"]]:
            warnings.append(f"{layer['id']} should be heard in {shot['shot']}, but its file has no sound")
        own = [(s, l) for s, l in own if facts[l["id"]]["sound"]]
        inputs, graph, names = [], "", ""
        for k, track in enumerate(tracks):
            inputs += ["-i", track]
            graph += f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,apad=whole_dur={end:.3f}[a{k}];"
            names += f"[a{k}]"
        for k, (shot, layer) in enumerate(own, len(tracks)):
            alone = layer in shot["heard"]                                      # an effect or music goes on after the shot, a clip does not
            quiet = f",volume={0.15 if facts[layer['id']]['length'] > 10 else 0.4}" if alone and voiced else ""       # under the voice, music more than effects
            inputs += ["-ss", f"{layer['at']:.3f}", "-t", f"{max(.05, (end if alone else shot['end']) - shot['start'] - layer['after']):.3f}", "-i", ready[layer["id"]]]
            graph += f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo{quiet},adelay={int((shot['start'] + layer['after']) * 1000)}:all=1[a{k}];"
            names += f"[a{k}]"
        graph += f"{names}amix=inputs={len(own) + len(tracks)}:normalize=0:duration=first[a]"
        run(*inputs, "-filter_complex", graph, "-map", "[a]", "-t", f"{end:.3f}", folder / "sound.wav")
        run("-f", "concat", "-safe", 0, "-i", folder / "list.txt", "-i", folder / "sound.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
            "-t", f"{end:.3f}", "-movflags", "+faststart", out / "draft.mp4")

        # The sheets: picture and words side by side
        wide = size[0] > size[1]
        width, across, many = (400, 4, 16) if wide else (230, 7, 21)
        tall = round(width * size[1] / size[0])
        said = [w for p in parts for l in p["lines"] for w in l["words"]]

        def grab(shot):
            target = folder / f"s{shot['shot']}.png"
            run("-ss", f"{(shot['start'] + shot['end']) / 2:.3f}", "-i", out / "draft.mp4", "-frames:v", 1, "-vf", f"crop={size[0]}:{size[1]}:0:{head},scale={width}:{tall}", target)
            return target

        with ThreadPoolExecutor(4) as pool:
            grabbed = list(pool.map(grab, shots))
        for old in out.glob("sheet-*.png"):
            old.unlink()
        sheets, times = [], []
        for shot in shots:
            spoken = " ".join(w for w, start, stop_ in said if shot["start"] - .05 <= start < shot["end"] - .05)
            shown = [text for start, stop_, text in texts if start < shot["end"] - .02 and stop_ > shot["start"] + .02]
            times.append({"shot": shot["shot"], "start": round(shot["start"], 3), "end": round(shot["end"], 3), "assets": shot["ids"],
                          "ready": all(n in ready and not assets[n]["stand_in"] for n in shot["ids"]), "said": spoken, "text": shown, "picture": shot["picture"],
                          "sounds": [text for start, _, text in sounds if shot["start"] - .02 <= start < shot["end"] - .02]})
        for first in range(0, len(shots), many):
            group, under = list(zip(grabbed, times))[first:first + many], 170
            columns = min(across, len(group))
            sheet = Image.new("RGB", (columns * (width + 12) + 12, -(-len(group) // columns) * (tall + under + 12) + 12), "#202020")
            pen = ImageDraw.Draw(sheet)
            for i, (file, row) in enumerate(group):
                x, y = 12 + i % columns * (width + 12), 12 + i // columns * (tall + under + 12)
                with Image.open(file) as image:
                    sheet.paste(image, (x, y))
                line = write(pen, (x, y + tall + 4, x + width, y + tall + 24), f"{row['shot']}  {int(row['start'] // 60)}:{row['start'] % 60:04.1f}  {' + '.join(row['assets']) or 'black'}  {row['end'] - row['start']:.1f} s", 15, "#ffd84a")
                under_it = ([row["said"]] if row["said"] else ["sound: " + s for s in row["sounds"]]) + [f"[{t}]" for t in row["text"]]
                line = write(pen, (x, line + 2, x + width, y + tall + under - 42), "\n".join(under_it), 14) if under_it else line
                write(pen, (x, line + 2, x + width, y + tall + under), row["picture"], 13, "#8fc7ff")
            sheets.append(out / f"sheet-{first // many + 1}.png")
            sheet.save(sheets[-1])

    (out / "times.json").write_text(json.dumps({"seconds": round(end, 3), "estimated": not a.audio, "wpm": None if a.audio else a.wpm, "shots": times,
        "parts": [{"part": p["part"], "name": p["name"], "start": round(p["from"], 3), "end": round(p["to"], 3)} for p in parts]}, ensure_ascii=False, indent=1), encoding="utf-8")
    holds = [s["end"] - s["start"] for s in shots]
    print(json.dumps({"seconds": round(end, 1), "shots": len(shots), "longest_shot": round(max(holds), 1), "still_missing": " ".join(n for n in assets if assets[n]["stand_in"] or not (assets[n]["file"] and assets[n]["file"].is_file())),
                      "warnings": warnings, "files": [str(p) for p in (out / "draft.mp4", *sheets, out / "times.json")]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
