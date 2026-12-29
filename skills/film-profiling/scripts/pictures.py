# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy", "pillow"]
# ///
"""How videos are cut, how much they move and how loud they are, side by side. And sheets to see every shot.

  uv run pictures.py measure real_1.mp4 real_2.mp4 real_3.mp4 --save targets.json      the last lines give the usual range
  uv run pictures.py measure new.mp4 --against targets.json                            what is outside of that range
  uv run pictures.py shots real_1.mp4 --out sheets --one                               one picture for each shot: a whole video on a sheet or two
  uv run pictures.py shots real_1.mp4 --out sheets --words real_1.json                 every shot: first, middle and last frame, and its words
  uv run pictures.py dense real_1.mp4 --out sheets --start 0 --end 20 --rate 4         every moment, to see how things move and change

Columns of measure
  shots     how many. A new one begins at a hard cut, a dissolve or a whip: a burst of movement that ends on another picture
  first     seconds until the first change of picture
  middle    seconds of the middle shot: half of them are shorter. short and long: 1 in 10 is shorter, 1 in 10 is longer
  soft      share of the changes that are dissolves and whips, not hard cuts
  flash     flashes of white or of light, for each minute. Fire and lamps that flicker count too
  still     share of the time in which nothing on the screen moves
  move      how much the picture changes in a tenth of a second, inside the shots. 1 is calm, 5 is a lot
  light     how bright the picture is, from 0 to 100, and colour, how strong the colours are
  LUFS      loudness. range: how far quiet and loud parts are from each other, in LU

A wipe, a slow zoom through something or a cut between two pictures that look alike can be missed. A camera that never stops has few shots and a high "move".
The sheets show it: look before you believe a number.
--words is a list of {"word", "start", "end"}, as a speech-to-text skill writes it, or of {"start", "text"}, as a transcript of YouTube.
"""
import argparse, json, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

WIDE = 64                                                             # frames are compared at this width: detail and noise only disturb
COLUMNS = dict(secs="{:.0f}", shots="{:.0f}", first="{:.1f}", middle="{:.1f}", short="{:.1f}", long="{:.1f}", soft="{:.0f}%", flash="{:.1f}", still="{:.0f}%",
               move="{:.1f}", light="{:.0f}", colour="{:.0f}", LUFS="{:.1f}", range="{:.1f}")
TARGETS = [c for c in COLUMNS if c != "shots"]
ABOUT = ("The usual numbers of the videos named here. Compare a new film with --against this file, "
         "in pictures.py and voice_delivery.py of the film-profiling skill: their --help explains each number. Where decisions.md says something else, it wins.")


def stop(message):
    sys.exit(f"ERROR: {message}")


class Video:
    def __init__(self, path, folder):
        self.path, self.name = str(path), Path(path).name
        self.ffmpeg, self.ffprobe = (str(Path(folder) / t) if folder else shutil.which(t) for t in ("ffmpeg", "ffprobe"))
        if not self.ffmpeg or not self.ffprobe:
            stop("FFmpeg not found. Give the folder that holds it with --ffmpeg")
        done = subprocess.run([self.ffprobe, "-v", "error", "-show_entries", "stream=codec_type,width,height,avg_frame_rate:stream_side_data=rotation:format=duration", "-of", "json", self.path],
                              capture_output=True, text=True)
        data = json.loads(done.stdout or "{}")
        picture = next((s for s in data.get("streams", []) if s["codec_type"] == "video"), None)
        if not picture:
            raise ValueError("no picture in it, or not a video")
        self.sound = any(s["codec_type"] == "audio" for s in data["streams"])
        self.seconds = float(data["format"]["duration"])
        up, down = map(int, picture["avg_frame_rate"].split("/"))
        self.fps = up / down if down else 30
        self.wide, self.high = picture["width"], picture["height"]
        if any(abs(int(x.get("rotation", 0))) == 90 for x in picture.get("side_data_list", [])):
            self.wide, self.high = self.high, self.wide

    def frames(self, start=0, end=None):
        """all frames, tiny, in colour"""
        high = max(2, round(WIDE * self.high / self.wide))
        size = WIDE * high * 3
        cut = [*(["-ss", str(start)] if start else []), *(["-t", str(end - start)] if end else [])]
        pipe = subprocess.Popen([self.ffmpeg, "-v", "error", "-nostdin", *cut, "-i", self.path, "-an", "-sn", "-vf", f"scale={WIDE}:{high}:flags=area,format=rgb24",
                                 "-fps_mode", "passthrough", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=size * 64)
        parts = []
        while block := pipe.stdout.read(size * 256):
            parts.append(np.frombuffer(block, np.uint8))
        flat = np.concatenate(parts) if parts else np.zeros(0, np.uint8)
        if len(flat) < size * 3:
            raise ValueError("no frames could be read")
        return flat[:len(flat) // size * size].reshape(-1, high, WIDE, 3)

    def loudness(self):
        if not self.sound:
            return np.nan, np.nan
        text = subprocess.run([self.ffmpeg, "-hide_banner", "-nostats", "-nostdin", "-i", self.path, "-vn", "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
        text = text[text.rfind("Summary:"):]
        level, spread = re.search(r"I:\s+(-?[\d.]+|-inf) LUFS", text), re.search(r"LRA:\s+([\d.]+) LU", text)
        return float(level[1]) if level and level[1] != "-inf" else np.nan, float(spread[1]) if spread else np.nan


def unlike(a, b):
    """0 when two frames show the same thing, 1 when nothing is where it was. Light alone does not count"""
    a, b = (x.reshape(len(x), -1).astype(np.float32) for x in (a, b))
    a, b = a - a.mean(1, keepdims=True), b - b.mean(1, keepdims=True)
    size = np.sqrt((a * a).mean(1) * (b * b).mean(1))
    return np.where(size < 2, 0, 1 - (a * b).mean(1) / np.maximum(size, 1e-3)).clip(0, 1)


def apart(a, b):
    return np.abs(a.astype(np.int16) - b).reshape(len(a), -1).mean(1) / 2.55


def area(a, b):
    """share of the screen that became something else"""
    return (np.abs(a.astype(np.int16) - b).max(3) > 7).reshape(len(a), -1).mean(1)


def changes(f, fps):
    """[(frame, kind)] for hard cuts and dissolves, and the frames of the flashes"""
    n, light = len(f), f.reshape(len(f), -1).mean(1) / 2.55
    step = np.r_[0, apart(f[1:], f[:-1])]
    other = np.r_[0, unlike(f[1:], f[:-1])]
    wide = np.r_[0, area(f[1:], f[:-1])]
    near = max(2, round(.2 * fps))

    flashes, i = [], near
    while i < n - near:                                               # much lighter than a moment before and a moment after
        if light[i] - light[i - near:i].min() > 22 and light[i] - light[i + 1:i + 1 + 2 * near].min() > 22 and light[i] >= light[i - 1:i + 2].max():
            flashes.append(i)
            i += near
        i += 1

    cuts = []
    for i in range(1, n):
        around = np.r_[step[max(1, i - near):i], step[i + 1:i + 1 + near]]
        usual = np.median(around) if len(around) else 0
        top = around.max(initial=0)
        another = step[i] > max(1.2, 3.5 * usual) and step[i] >= top and wide[i] > .15 and (other[i] > .25 or step[i] > 12)
        jump = step[i] > 4 * usual + .8 and step[i] > 1.8 * top and wide[i] > .05          # the camera stays, somebody is suddenly elsewhere
        if another or jump:
            a, b = f[max(0, i - 2)][None], f[min(n - 1, i + 2)][None]  # one odd frame is not a cut: the picture must stay another one
            if unlike(a, b)[0] > .2 or apart(a, b)[0] > (.6 * step[i] if jump else 10):
                cuts.append(i)
    cuts = [c for k, c in enumerate(cuts) if not k or c - cuts[k - 1] > 2]

    soft = []
    for seconds in (.3, .6, 1.2):                                     # in a dissolve the middle frame is the mean of the first and the last
        half = max(2, round(seconds * fps / 2))
        if n <= 2 * half + 2:
            continue
        a, m, b = f[:-2 * half], f[half:-half], f[2 * half:]
        far = apart(a, b)
        blend = np.abs((a.astype(np.int16) + b) // 2 - m).reshape(len(a), -1).mean(1) / 2.55
        fit = np.where((far > 4) & (unlike(a, b) > .35) & (area(a, b) > .35), blend / np.maximum(far, .1), 1)
        for i in np.argsort(fit):
            if fit[i] > .16:
                break
            middle = i + half
            if all(abs(middle - s) > .8 * fps for s in soft) and not any(i - 1 <= c <= i + 2 * half + 1 for c in cuts) and not any(abs(middle - x) < fps * .4 for x in flashes):
                soft.append(int(middle))
    whips, i, far = [], 1, round(1.5 * fps)                           # a burst of movement, a few frames long, that ends on another picture
    while i < n:
        if step[i] > 9:
            usual = np.median(step[max(1, i - far):i + far])
            a = b = i
            while a > 1 and step[a - 1] > max(5, 2 * usual):
                a -= 1
            while b < n - 1 and step[b + 1] > max(5, 2 * usual):
                b += 1
            if step[i] > 2.5 * usual and 3 <= b - a + 1 <= .7 * fps and b < n - 3 and unlike(f[a - 1][None], f[b + 1][None])[0] > .4 \
                    and not any(a - near <= c <= b + near for c in cuts + flashes) and not any(abs(i - x) < .8 * fps for x in soft + whips):
                whips.append((a + b) // 2)
            i = b + 1
        i += 1
    return sorted([(c, "cut") for c in cuts] + [(s, "dissolve") for s in soft] + [(w, "whip") for w in whips]), flashes, step


def study(video, start=0, end=None):
    f = video.frames(start, end)
    fps = len(f) / ((end or video.seconds) - start)
    found, flashes, step = changes(f, fps)
    edges = [0, *(at for at, _ in found), len(f)]
    lengths = np.diff(edges) / fps
    tenth = max(1, round(fps / 10))
    walk = apart(f[tenth:], f[:-tenth])
    inside = np.ones(len(walk), bool)
    for at, kind in found:
        reach = tenth if kind == "cut" else round(.6 * fps)
        inside[max(0, at - reach - (0 if kind == "cut" else tenth)):at + (1 if kind == "cut" else reach)] = False
    for at in flashes:
        inside[max(0, at - round(.3 * fps)):at + round(.4 * fps)] = False
    walk = walk[inside] if inside.sum() > 5 else walk
    half = max(1, round(fps / 2))
    long_step = apart(f[half:], f[:-half])
    r = dict(secs=len(f) / fps, shots=len(lengths), first=lengths[0], middle=np.median(lengths), short=np.percentile(lengths, 10), long=np.percentile(lengths, 90),
             soft=100 * sum(k != "cut" for _, k in found) / max(1, len(found)), flash=len(flashes) / (len(f) / fps / 60), still=100 * np.mean(long_step < .25), move=walk.mean(),
             light=f.mean() / 2.55, colour=(f.max(3).astype(np.int16) - f.min(3)).mean() / 2.55)
    return r, found, flashes, fps


def ranges(rows):
    return {c: dict(low=float(np.min(v)), middle=float(np.median(v)), high=float(np.max(v))) for c in TARGETS if len(v := [r[c] for r in rows if not np.isnan(r[c])])}


def span(target, form):
    low, high = form.format(target["low"]), form.format(target["high"])
    return low if low == high else f"{low} to {high}"


def outside(value, target, form, few):
    """a range from one or two videos has no width, so it gets some: 15% of its middle"""
    room = .15 * abs(target["middle"]) if few else 0
    return not target["low"] - room <= value <= target["high"] + room and form.format(value) not in (form.format(target["low"]), form.format(target["high"]))


def line(name, row):
    return f"{name[-26:]:27}" + "".join(f"{'-' if np.isnan(row.get(c, np.nan)) else f.format(row[c]):>8}" for c, f in COLUMNS.items())


def measure(a):
    leave = [c for c in a.without.split(",") if c]
    if wrong := [c for c in leave if c not in TARGETS]:
        stop(f"--without knows no {', '.join(wrong)}. It knows: {', '.join(TARGETS)}")

    def one(path):
        try:
            video = Video(path, a.ffmpeg)
            r, *_ = study(video)
            r["LUFS"], r["range"] = video.loudness()
            return video, r
        except (ValueError, OSError) as error:
            return Path(path).name, str(error)

    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(one, a.videos))
    print(f"{'video':27}" + "".join(f"{c:>8}" for c in COLUMNS))
    good = [(v, r) for v, r in results if isinstance(r, dict)]
    for v, r in results:
        print(line(v.name, r) + f"   {v.wide}x{v.high}, {v.fps:.4g} fps" if isinstance(r, dict) else f"BAD {v}: {r}")
    if not good:
        stop("nothing could be measured")
    if len(good) > 1:
        usual = ranges([r for _, r in good])
        for k in ("low", "middle", "high"):
            print(line(k, {c: x[k] for c, x in usual.items()}))
    if a.save:
        if len(good) < 3:
            print("LOOK: fewer than three videos give no range. --against will allow 15% on each side")
        old = json.loads(a.save.read_text(encoding="utf-8")) if a.save.exists() else {}
        old = {"about": ABOUT, **old}
        old["pictures"] = dict(videos=[v.name for v, _ in good], **{c: x for c, x in ranges([r for _, r in good]).items() if c not in leave})
        a.save.write_text(json.dumps(old, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
        print(f"saved {a.save}")
    if a.against:
        target = json.loads(a.against.read_text(encoding="utf-8")).get("pictures") or stop(f"{a.against} has no pictures: make it with --save")
        for v, r in good:
            out = [f"{c} {COLUMNS[c].format(r[c])} ({span(t, COLUMNS[c])})" for c, t in target.items()
                   if isinstance(t, dict) and not np.isnan(r[c]) and outside(r[c], t, COLUMNS[c], len(target["videos"]) < 3)]
            print(f"{v.name}: " + ("outside of the usual range: " + ", ".join(out) if out else "everything inside the usual range"))
    sys.exit(len(good) < len(results))


def font(size):
    for name in ("arial.ttf", "DejaVuSans.ttf", "Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def grab(video, seconds, wide):
    for back in (0, .3, 1):                                           # the sound can be longer than the picture
        done = subprocess.run([video.ffmpeg, "-v", "error", "-nostdin", "-ss", f"{max(0, seconds - back):.4f}", "-i", video.path, "-frames:v", "1", "-vf", f"scale={wide}:-2", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        if done:
            break
    return Image.frombytes("RGB", (wide, len(done) // wide // 3), done) if done else None


def clock(seconds):
    tenths = round(seconds * 10)
    return f"{tenths // 600}:{tenths % 600 / 10:04.1f}"


def heard(words, start, end):
    if words and "word" in words[0]:
        return " ".join(w["word"].strip() for w in words if start <= (w["start"] + w["end"]) / 2 < end)
    return " / ".join(w["text"].strip().replace("\n", " ") for k, w in enumerate(words) if w["start"] < end and min(w["start"] + 6, words[k + 1]["start"] if k + 1 < len(words) else 1e9) > start)


def wrap(pen, text, letters, wide):
    rows, row = [], ""
    for word in text.split():
        if row and pen.textlength(f"{row} {word}", font=letters) > wide:
            rows.append(row)
            row = word
        else:
            row = f"{row} {word}".strip()
    return rows + [row] if row else rows


def one_each(a, video, rows):
    """a whole video at a glance: the middle picture of each shot, with the second and the length"""
    tall = video.high > video.wide
    across, down, wide = (16, 6, 112) if tall else (11, 14, 170)
    high, small = round(wide * video.high / video.wide) // 2 * 2, font(13)
    a.out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        frames = list(pool.map(lambda row: grab(video, (row[1] + row[2]) / 2, wide), rows))
    for page in range(0, len(rows), across * down):
        part = rows[page:page + across * down]
        sheet = Image.new("RGB", (across * (wide + 4), -(-len(part) // across) * (high + 20)), "#202020")
        pen = ImageDraw.Draw(sheet)
        for k, (_, start, stop_at, _) in enumerate(part):
            x, y = k % across * (wide + 4), k // across * (high + 20)
            if frames[page + k]:
                sheet.paste(frames[page + k], (x, y + 16))
            pen.text((x + 2, y), clock(start), font=small, fill="#ffd34d")
            pen.text((x + wide - 40, y), f"{stop_at - start:.1f} s", font=small, fill="#ff8f6b" if stop_at - start > 10 else "#9ad0ff")
        path = a.out / f"{Path(a.video).stem}-one-{clock(a.start).replace(':', 'm')}-{page // (across * down) + 1}.jpg"
        sheet.save(path, quality=86)
        print(path)


def shots(a):
    video = Video(a.video, a.ffmpeg)
    end = min(a.end or video.seconds, video.seconds)
    _, found, flashes, fps = study(video, a.start, end)
    words = json.loads(a.words.read_text(encoding="utf-8-sig")) if a.words else []
    words = words.get("words", words.get("cues", [])) if isinstance(words, dict) else words
    edges = [(0, "start"), *found, (round((end - a.start) * fps), "")]
    rows = [(i + 1, a.start + s / fps, a.start + e / fps, kind) for i, ((s, kind), (e, _)) in enumerate(zip(edges, edges[1:]))]
    count, starts = len(rows), rows[1:]
    if a.one:
        return one_each(a, video, rows)
    if count > 160:
        at = int(starts[158][1])
        stop(f"{count} shots are too many at once. Ask for parts: --end {at}, then --start {at}" + (" and so on" if count > 318 else ""))
    parts = [max(1, round((e - s) / 3.5)) for _, s, e, _ in rows]     # a long shot gets more than three frames
    if sum(parts) <= 160:
        rows = [(n, s + (e - s) * k / m, s + (e - s) * (k + 1) / m, kind if not k else "goes on") for (n, s, e, kind), m in zip(rows, parts) for k in range(m)]
    elif max(parts) > 2:
        print("LOOK: with this many shots, a long one has only three pictures. Ask for a shorter part to see more of it")
    tall = video.high > video.wide
    wide = 150 if tall else 256
    high, side, per_row, per_page = round(wide * video.high / video.wide) // 2 * 2, 210, 3 if tall else 2, 12 if tall else 14
    letters, small = font(17), font(15)
    a.out.mkdir(parents=True, exist_ok=True)

    def pictures(row):
        _, start, stop_at, _ = row
        edge = min(.08, (stop_at - start) / 4)
        return [grab(video, t, wide) for t in (start + edge, (start + stop_at) / 2, stop_at - edge - 1 / fps)]

    with ThreadPoolExecutor(6) as pool:
        frames = list(pool.map(pictures, rows))
    block = 3 * (wide + 4) + side + 14
    made = []
    for page in range(0, len(rows), per_page):
        part = rows[page:page + per_page]
        sheet = Image.new("RGB", (block * per_row, -(-len(part) // per_row) * (high + 12)), "#202020")
        pen = ImageDraw.Draw(sheet)
        for k, (number, start, stop_at, kind) in enumerate(part):
            x, y = k % per_row * block + 6, k // per_row * (high + 12) + 6
            for j, picture in enumerate(frames[page + k]):
                if picture:
                    sheet.paste(picture, (x + j * (wide + 4), y))
            x += 3 * (wide + 4) + 4
            light = sum(start <= a.start + q / fps < stop_at for q in flashes)
            pen.text((x, y), f"{number}  {clock(start)}", font=letters, fill="#ffd34d")
            pen.text((x, y + 21), f"{stop_at - start:.1f} s, {kind}" + (f", {light} flash" if light else ""), font=small, fill="#9ad0ff")
            for j, row in enumerate(wrap(pen, heard(words, start, stop_at), small, side - 10)[:(high - 44) // 18]):
                pen.text((x, y + 44 + 18 * j), row, font=small, fill="white")
        path = a.out / f"{Path(a.video).stem}-shots-{clock(a.start).replace(':', 'm')}-{page // per_page + 1}.jpg"
        sheet.save(path, quality=86)
        made.append(path)
    print(f"{count} shots, {len(flashes)} flashes" + (f" at {', '.join(clock(a.start + q / fps) for q in flashes)}" if flashes else ""))
    print("changes: " + ", ".join(f"{clock(s)} {k}" for _, s, _, k in starts))
    print("\n".join(str(p) for p in made))


def dense(a):
    video = Video(a.video, a.ffmpeg)
    end = min(a.end or video.seconds, video.seconds)
    times = np.arange(a.start, end - .02, 1 / a.rate)
    tall = video.high > video.wide
    across, per_page, wide = (12, 48, 150) if tall else (8, 64, 230)
    if len(times) > 6 * per_page:
        stop(f"{len(times)} pictures. Choose a part with --start and --end")
    a.out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        frames = list(pool.map(lambda t: grab(video, t, wide), times))
    high, small = max(p.height for p in frames if p), font(15)
    for page in range(0, len(times), per_page):
        part = frames[page:page + per_page]
        sheet = Image.new("RGB", (across * (wide + 4), -(-len(part) // across) * (high + 4)), "#202020")
        pen = ImageDraw.Draw(sheet)
        for k, picture in enumerate(part):
            x, y = k % across * (wide + 4), k // across * (high + 4)
            if picture:
                sheet.paste(picture, (x, y))
            pen.rectangle((x, y, x + 52, y + 18), fill="black")
            pen.text((x + 3, y), clock(times[page + k]) if a.rate <= 10 else f"{times[page + k]:.2f}", font=small, fill="#ffd34d")
        path = a.out / f"{Path(a.video).stem}-dense-{clock(a.start).replace(':', 'm')}-{page // per_page + 1}.jpg"
        sheet.save(path, quality=86)
        print(path)


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    jobs = parser.add_subparsers(dest="job", required=True)
    for name in ("measure", "shots", "dense"):
        job = jobs.add_parser(name)
        job.add_argument("--ffmpeg", help="folder that holds ffmpeg and ffprobe, if they are not on PATH")
        if name == "measure":
            job.add_argument("videos", nargs="+")
            job.add_argument("--save", type=Path, help="write the usual range to this JSON")
            job.add_argument("--without", default="", help="columns that --save leaves out, because they say nothing about these films: first,middle,short,long,soft")
            job.add_argument("--against", type=Path, help="compare with a range saved before")
            continue
        job.add_argument("video")
        job.add_argument("--out", type=Path, required=True, help="folder for the sheets")
        job.add_argument("--start", type=float, default=0)
        job.add_argument("--end", type=float)
        if name == "shots":
            job.add_argument("--words", type=Path, help="word times, to write what is said beside each shot")
            job.add_argument("--one", action="store_true", help="only the middle picture of each shot: a whole video on one or two sheets")
        else:
            job.add_argument("--rate", type=float, default=4, help="pictures for each second (default 4)")
    a = parser.parse_args()
    try:
        {"measure": measure, "shots": shots, "dense": dense}[a.job](a)
    except (ValueError, OSError) as error:
        stop(error)


if __name__ == "__main__":
    main()
