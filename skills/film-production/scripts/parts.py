# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow", "numpy"]
# ///
"""The finished parts of a film: cut them to the exact frame, check them, look closer at a shot, and join them with their sound to watch.

  uv run parts.py cut   --times times.json --pictures pictures --out parts --size 1920x1080 --fps 30 [01 02]
  uv run parts.py check --times times.json --parts parts --size 1920x1080 --fps 30 --words lead.json --sheets sheets [01 02]
  uv run parts.py strip --times times.json --parts parts --sheets sheets --every 0.2 05.3 [05.4]
  uv run parts.py watch --times times.json --parts parts --lead lead.wav --out watch.mp4 [01 02]

times.json has the start and end of every shot and part, in seconds, as the draft script writes it. Without numbers at the end,
all the parts are done. Every part begins at the frame nearest to its time, so no rounding adds up along the film.

cut     one file per shot in --pictures, named by the shot: 01.1.mp4, 01.2.png. A clip starts at its first frame. A short one
        holds its last frame, and says so. Use it when a tool renders shot by shot. A tool that renders a whole part does not need it.
check   size, frames a second, length, single wrong frames, black, and cuts that come early or late. Draws a sheet for each part
        with the first, middle and last frame of every shot beside its words, one with the seams between the parts, and one with
        the sudden changes inside a shot, before and after: something that appears, or a cut that a clip already had.
strip   a row of frames of one shot, five each second, larger. For a shot where things happen step by step.
watch   the parts one after the other over the lead track. Only for watching: the parts stay as they are.
Prints JSON. Exit 1 if check finds something wrong.
"""
import argparse, json, math, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

STILL = {".png", ".jpg", ".jpeg", ".webp"}
MOVING = {".mp4", ".mov", ".mkv", ".webm"}
W, H = 480, 270                                                                                    # one frame on a sheet, at most. A vertical one: 270x480


def stop(message):
    sys.exit(f"error: {message}")


def read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        stop(f"cannot read {path}: {error}")


class Tools:
    def __init__(self, ffmpeg):
        self.ffmpeg = shutil.which(ffmpeg) or stop("FFmpeg not found. Install it, or give its path with --ffmpeg")
        self.ffprobe = shutil.which(str(Path(self.ffmpeg).with_name("ffprobe"))) or shutil.which("ffprobe") or stop("ffprobe not found beside ffmpeg")

    def run(self, *options):
        done = subprocess.run([self.ffmpeg, "-v", "error", "-nostdin", "-y", *map(str, options)], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode:
            stop("ffmpeg failed: " + done.stderr.strip()[-500:])

    def probe(self, path):
        done = subprocess.run([self.ffprobe, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                               "stream=width,height,r_frame_rate,nb_read_packets,pix_fmt", "-of", "json", str(path)], capture_output=True, text=True)
        streams = json.loads(done.stdout or "{}").get("streams") or stop(f"{path} is not a video that can be read")
        s = streams[0]
        up, down = map(int, s["r_frame_rate"].split("/"))
        return s["width"], s["height"], up / down, int(s["nb_read_packets"]), s.get("pix_fmt", "")


def plan(a):
    """the parts asked for, each with its frames and its shots, counted from the start of the part"""
    times, wanted = read(a.times), [n.zfill(2) for n in a.numbers]
    try:
        parts = [dict(p, part=str(p["part"]).zfill(2), first=round(p["start"] * a.fps), last=round(p["end"] * a.fps)) for p in times["parts"]]
        shots = [dict(s, first=round(s["start"] * a.fps), last=round(s["end"] * a.fps)) for s in times["shots"]]
    except (KeyError, TypeError):
        stop(f'{a.times} needs "parts" with part, start and end, and "shots" with shot, start and end')
    unknown = [n for n in wanted if n not in [p["part"] for p in parts]]
    if unknown:
        stop(f"no part {', '.join(unknown)} in {a.times}. It has {', '.join(p['part'] for p in parts)}")
    for p in parts:
        p["shots"] = [s for s in shots if s["shot"].split(".")[0] == p["part"]]
        p["file"] = Path(getattr(a, "parts", None) or a.out) / f"{p['part']}.mp4"
    return [p for p in parts if not wanted or p["part"] in wanted]


def size_of(text):
    try:
        w, h = map(int, text.lower().split("x"))
        return w, h
    except ValueError:
        stop(f"--size is like 1920x1080, not {text}")


COLOUR = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]


def cut(a, tools):
    w, h = size_of(a.size)
    folder, notes, missing, jobs = Path(a.pictures), [], [], []
    for p in plan(a):
        for s in p["shots"]:
            found = [f for f in sorted(folder.glob(s["shot"] + ".*")) if f.suffix.lower() in STILL | MOVING]
            if len(found) == 1:
                jobs.append((p, s, found[0]))
            else:
                missing.append(s["shot"] if not found else f"{s['shot']} (more than one file)")
    if missing:
        stop(f"no single file in {folder} for: {', '.join(missing)}")
    Path(a.out).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as room:
        def one(job):
            p, s, source = job
            long, target = s["last"] - s["first"], Path(room) / f"{s['shot']}.mp4"
            still = source.suffix.lower() in STILL
            if not still:
                has = tools.probe(source)
                frames = math.floor(has[3] / has[2] * a.fps + .01)
                if frames < long:
                    notes.append(f"{s['shot']} is {(long - frames) / a.fps:.2f} s too short: its last frame stays")
                if (has[0], has[1]) != (w, h):
                    notes.append(f"{s['shot']} is {has[0]}x{has[1]}: scaled to {w}x{h}, with black where the shape differs")
            tools.run(*(["-loop", "1", "-framerate", a.fps] if still else []), "-i", source, "-an", "-frames:v", long, "-vf",
                      f"setpts=PTS-STARTPTS,fps={a.fps},scale={w}:{h}:force_original_aspect_ratio=decrease:out_color_matrix=bt709:out_range=tv,"
                      f"pad={w}:{h}:-1:-1,setsar=1,tpad=stop=-1:stop_mode=clone,format=yuv420p", *COLOUR, "-c:v", "libx264", "-crf", 12, "-preset", "veryfast", target)
            return target
        with ThreadPoolExecutor(3) as pool:
            made = dict(zip([j[1]["shot"] for j in jobs], pool.map(one, jobs)))
        for p in plan(a):
            text = Path(room) / f"{p['part']}.txt"
            text.write_text("".join(f"file '{made[s['shot']].as_posix()}'\n" for s in p["shots"]), encoding="utf-8")
            tools.run("-f", "concat", "-safe", 0, "-i", text, "-an", "-vf", f"setpts=round(N/{a.fps}/TB)", "-r", a.fps, *COLOUR, "-c:v", "libx264", "-crf", 16,
                      "-preset", "fast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", p["file"])
    print(json.dumps({"made": [str(p["file"]) for p in plan(a)], "notes": sorted(notes)}, ensure_ascii=False, indent=1))


def look(p, a, tools, words):
    """reads a part once: compares each frame with the one before it, and keeps the frames for the sheet"""
    wrong, notes = [], []
    if not p["file"].is_file():
        return {"part": p["part"], "wrong": [f"no file {p['file']}"], "notes": [], "frames": {}, "edges": None}
    w, h = size_of(a.size)
    wide, tall, fps, count, kind = tools.probe(p["file"])
    need = p["last"] - p["first"]
    if (wide, tall) != (w, h):
        wrong.append(f"{wide}x{tall}, not {w}x{h}")
    if abs(fps - a.fps) > .01:
        wrong.append(f"{fps:.2f} frames a second, not {a.fps}")
    if abs(count - need) > 1:
        wrong.append(f"{count} frames, not {need}: {(count - need) / a.fps:+.2f} s")
    elif count != need:
        notes.append(f"{count} frames, not {need}. One frame can be held or dropped where the parts are joined")
    if kind != "yuv420p":
        notes.append(f"its colours are {kind}: many players want yuv420p")
    scale = min(W / wide, H / tall) if wide >= tall else min(H / wide, W / tall)
    sw, sh = max(2, round(wide * scale)), max(2, round(tall * scale))
    keep = {}
    for s in p["shots"]:
        b, e = s["first"] - p["first"], min(s["last"] - p["first"], count) - 1
        for place, n in (("first", b), ("middle", (b + e) // 2), ("last", e)):
            keep.setdefault(n, []).append((s["shot"], place))
    pipe = subprocess.Popen([tools.ffmpeg, "-v", "error", "-nostdin", "-i", str(p["file"]), "-vf", f"scale={sw}:{sh}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    frames, small, light, n, edges = {}, [], [], 0, {}
    part, before, sudden = [0.], None, {}                                                          # which part of the picture changes in each frame
    while len(raw := pipe.stdout.read(sw * sh * 3)) == sw * sh * 3:
        image = np.frombuffer(raw, "u1").reshape(sh, sw, 3)
        grey = image[..., 1][::3, ::3].astype("i2")
        small.append(grey); light.append(float(image[..., 1].max()))
        if before is not None:
            part.append(float((np.abs(grey - small[-2]) > 18).mean()))
            if part[-1] > .01 and part[-1] > 4 * float(np.median(part[-5:-1])):                    # the frames after it decide later
                sudden[n] = (before, image.copy())
        before = image.copy()
        for name in keep.get(n, []):
            frames[name] = image.copy()
        if n == 0 or n == count - 1:
            edges["first" if n == 0 else "last"] = image.copy()
        n += 1
    pipe.wait()
    if not small:
        return {"part": p["part"], "wrong": wrong + ["no frame can be read"], "notes": notes, "frames": {}, "edges": None}
    change = np.array([0.] + [float(np.abs(small[i] - small[i - 1]).mean()) for i in range(1, len(small))])
    starts = {s["first"] - p["first"]: s["shot"] for s in p["shots"]}

    def shot_at(i):
        return next((s["shot"] for s in reversed(p["shots"]) if s["first"] - p["first"] <= i), p["shots"][0]["shot"])

    second = lambda i: f"{(p['first'] + i) / a.fps:.2f}"
    for i in range(1, len(small) - 1):                                                             # one frame that fits neither neighbour, when they fit each other
        if change[i] > 6 and change[i + 1] > 6 and float(np.abs(small[i + 1] - small[i - 1]).mean()) < min(change[i], change[i + 1]) * .35:
            if part[i] > .35:
                wrong.append(f"one wrong frame at {second(i)}, in {shot_at(i)}")
            else:                                                                                  # the top of a bounce looks the same
                notes.append(f"one frame at {second(i)}, in {shot_at(i)}, fits neither neighbour in a piece of the picture: the top of a bounce, or a mistake?")
    dark = np.array(light) < 30                                                                    # grain and compression move black a little
    planned = {s["shot"] for s in p["shots"] if s.get("asset", s.get("assets")) in ("-", [], "", None) and ("asset" in s or "assets" in s)}
    i, gaps = 0, {}
    while i < len(dark):
        j = i
        while j < len(dark) and dark[j]:
            j += 1
        if j > i:
            names = sorted({shot_at(k) for k in range(i, j)} - planned)
            if names:
                gaps.setdefault(", ".join(names), []).append(f"{second(i)} to {second(j)}")
        i = max(j, i + 1)
    for names, when in gaps.items():
        notes.append(f"black in {names}, from {', '.join(when[:3])}{f' and {len(when) - 3} more times' if len(when) > 3 else ''}. Is it meant?")
    for at, name in starts.items():                                                                # the cut must be on its frame, not beside it
        if 3 < at < len(change) - 3:
            near = change[at - 3:at + 4]; best = int(near.argmax()) - 3
            if best and near.max() > 6 and near.max() > change[at] * 3:
                wrong.append(f"the cut to {name} comes {abs(best)} frame{'s' if abs(best) > 1 else ''} {'early' if best < 0 else 'late'}")
    for s in p["shots"]:
        b, e = s["first"] - p["first"] + 2, min(s["last"] - p["first"], len(change))
        if s["shot"] not in planned and e - b > 1.5 * a.fps and change[b:e].max() < .12:
            notes.append(f"nothing moves in {s['shot']} for {(e - b) / a.fps:.1f} s")
    jumps = {}
    for i, pair in sudden.items():
        if i not in starts and part[i] > 4 * float(np.median(part[i + 1:i + 5] or [0])):
            jumps.setdefault(shot_at(i), []).append((part[i], second(i), pair))
    jumps = {name: sorted(sorted(found, key=lambda j: -j[0])[:2], key=lambda j: float(j[1])) for name, found in jumps.items()}
    said = {s["shot"]: " ".join(x["word"] for x in words if s["start"] - .02 <= x["start"] < s["end"] - .02) for s in p["shots"]}
    return {"part": p["part"], "wrong": wrong, "notes": notes, "frames": frames, "edges": edges, "said": said, "size": (sw, sh), "jumps": jumps}


def sheets(results, parts, folder):
    font = letters()
    folder.mkdir(parents=True, exist_ok=True)
    out = []

    def text(pen, x, y, words, width):
        line = ""
        for word in words.split():
            if pen.textlength(f"{line} {word}", font=font) > width and line:
                pen.text((x, y), line, "white", font); y += 22; line = word
            else:
                line = f"{line} {word}".strip()
        pen.text((x, y), line, "white", font)

    for p, r in zip(parts, results):
        if not r["frames"]:
            continue
        sw, sh = r["size"]; side = 330; row = sh + 10
        rows = p["shots"]; full = 8 if sw >= sh else 4
        for page in range(0, len(rows), full):
            some = rows[page:page + full]
            sheet = Image.new("RGB", (side + 3 * (sw + 8), row * len(some) + 4), (32, 32, 32)); pen = ImageDraw.Draw(sheet)
            for i, s in enumerate(some):
                y = i * row + 4
                pen.text((8, y), f"{s['shot']}   {s['start']:.1f} s   {s['end'] - s['start']:.1f} s long", (255, 214, 60), font)
                text(pen, 8, y + 26, r["said"][s["shot"]] or "(nobody speaks)", side - 20)
                for k, place in enumerate(("first", "middle", "last")):
                    if (s["shot"], place) in r["frames"]:
                        sheet.paste(Image.fromarray(r["frames"][s["shot"], place]), (side + k * (sw + 8), y))
            path = folder / f"part-{p['part']}{'' if len(rows) <= full else '-' + str(page // full + 1)}.jpg"
            sheet.save(path, quality=90); out.append(str(path))
    pairs = [(x, y, rx, ry) for (x, rx), (y, ry) in zip(list(zip(parts, results)), list(zip(parts, results))[1:]) if rx["edges"] and ry["edges"] and x["last"] == y["first"]]
    if pairs:
        sw, sh = pairs[0][2]["size"]
        sheet = Image.new("RGB", (2 * (sw + 8) + 150, len(pairs) * (sh + 10) + 4), (32, 32, 32)); pen = ImageDraw.Draw(sheet)
        for i, (x, y, rx, ry) in enumerate(pairs):
            pen.text((8, i * (sh + 10) + 8), f"{x['part']} | {y['part']}\n{y['start']:.1f} s", (255, 214, 60), font)
            sheet.paste(Image.fromarray(rx["edges"]["last"]), (150, i * (sh + 10) + 4)); sheet.paste(Image.fromarray(ry["edges"]["first"]), (150 + sw + 8, i * (sh + 10) + 4))
        sheet.save(folder / "seams.jpg", quality=90); out.append(str(folder / "seams.jpg"))
    found = [(name, when, pair, r["size"]) for r in results for name, some in r.get("jumps", {}).items() for _, when, pair in some]
    for old in folder.glob("jumps*.jpg"):
        old.unlink()
    for page in range(0, len(found), 24):                                                          # three pairs in a row, at half size
        some = found[page:page + 24]; sw, sh = some[0][3]; w, h = sw // 2, sh // 2; cell = (2 * w + 28, h + 34)
        sheet = Image.new("RGB", (3 * cell[0], cell[1] * ((len(some) + 2) // 3)), (32, 32, 32)); pen = ImageDraw.Draw(sheet)
        for i, (name, when, pair, _) in enumerate(some):
            x, y = i % 3 * cell[0] + 8, i // 3 * cell[1] + 6
            pen.text((x, y), f"{name}   {when} s", (255, 214, 60), font)
            for k in (0, 1):
                sheet.paste(Image.fromarray(pair[k]).resize((w, h)), (x + k * (w + 4), y + 24))
        path = folder / f"jumps{'' if len(found) <= 24 else '-' + str(page // 24 + 1)}.jpg"; sheet.save(path, quality=90); out.append(str(path))
    return out


def letters():
    return next((ImageFont.truetype(f, 17) for f in ("DejaVuSans.ttf", "arial.ttf", "Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf") if has_font(f)), None) or ImageFont.load_default(17)


def has_font(name):
    try:
        ImageFont.truetype(name, 17)
        return True
    except OSError:
        return False


def check(a, tools):
    words = read(a.words) if a.words else []
    if words and not all(isinstance(x, dict) and {"word", "start"} <= set(x) for x in words):
        stop(f"{a.words} must be a list of words with word, start and end")
    parts = plan(a)
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(lambda p: look(p, a, tools, words), parts))
    files = sheets(results, parts, Path(a.sheets))
    print(json.dumps({"parts": [{"part": r["part"], "wrong": r["wrong"], "notes": r["notes"]} for r in results], "sheets": files,
                      "not_judged": "whether each picture is the right one, reads well and moves well: look at the sheets, and ask a person to watch"}, ensure_ascii=False, indent=1))
    sys.exit(any(r["wrong"] for r in results))


def strip(a, tools):
    shots, a.numbers = a.numbers, []
    found = {s["shot"]: (p, s) for p in plan(a) for s in p["shots"]}
    if not shots or [n for n in shots if n not in found]:
        stop(f"name the shots, such as {next(iter(found))}. Not in {a.times}: {', '.join(n for n in shots if n not in found) or 'nothing was named'}")
    if a.every <= 0:
        stop("--every is in seconds, more than 0")
    Path(a.sheets).mkdir(parents=True, exist_ok=True); font, out = letters(), []
    for name in shots:
        p, s = found[name]
        if not p["file"].is_file():
            stop(f"no file {p['file']}")
        wide, tall = tools.probe(p["file"])[:2]
        w = 400 if wide >= tall else 230; h = round(w * tall / wide); columns = 1640 // (w + 6)
        first, last = s["first"] - p["first"], s["last"] - p["first"]; step = max(1, round(a.every * a.fps), math.ceil((last - first) / 60))
        done = subprocess.run([tools.ffmpeg, "-v", "error", "-nostdin", "-i", str(p["file"]), "-vf", f"trim=start_frame={first}:end_frame={last},select='not(mod(n,{step}))',scale={w}:{h}:flags=area",
                               "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
        n = len(done.stdout) // (w * h * 3)
        if not n:
            stop(f"no frames of {name} in {p['file']}")
        sheet = Image.new("RGB", (min(n, columns) * (w + 6), math.ceil(n / columns) * (h + 28)), (32, 32, 32)); pen = ImageDraw.Draw(sheet)
        for i in range(n):
            x, y = i % columns * (w + 6), i // columns * (h + 28)
            pen.text((x + 4, y + 3), f"{(s['first'] + i * step) / a.fps:.2f} s", (255, 214, 60), font)
            sheet.paste(Image.frombytes("RGB", (w, h), done.stdout[i * w * h * 3:(i + 1) * w * h * 3]), (x, y + 25))
        path = Path(a.sheets) / f"strip-{name}.jpg"; sheet.save(path, quality=90); out.append({"file": str(path), "frames": n, "every": round(step / a.fps, 3)})
    print(json.dumps({"strips": out}, indent=1))


def watch(a, tools):
    parts = plan(a)
    gone = [str(p["file"]) for p in parts if not p["file"].is_file()]
    if gone:
        stop("no file " + ", ".join(gone))
    inputs, graph = [], ""
    for i, p in enumerate(parts):
        inputs += ["-i", p["file"]]
        long = p["last"] - p["first"]
        graph += f"[{i}:v]setpts=PTS-STARTPTS,tpad=stop=2:stop_mode=clone,trim=end_frame={long},setpts=PTS-STARTPTS[v{i}];"
        if a.lead:
            graph += f"[{len(parts)}:a]atrim={p['first'] / a.fps:.5f}:{p['last'] / a.fps:.5f},asetpts=PTS-STARTPTS,apad=whole_dur={long / a.fps:.5f},atrim=end={long / a.fps:.5f}[a{i}];"
    both = "".join(f"[v{i}]" + (f"[a{i}]" if a.lead else "") for i in range(len(parts)))
    graph += f"{both}concat=n={len(parts)}:v=1:a={1 if a.lead else 0}[v]" + ("[a]" if a.lead else "")
    if a.lead:
        if not Path(a.lead).is_file():
            stop(f"no file {a.lead}")
        inputs += ["-i", a.lead]
        if len(parts) > 1:                                                                         # one input can be used once: split it
            graph = f"[{len(parts)}:a]asplit={len(parts)}" + "".join(f"[s{i}]" for i in range(len(parts))) + ";" + graph
            for i in range(len(parts)):
                graph = graph.replace(f"[{len(parts)}:a]atrim", f"[s{i}]atrim", 1)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    tools.run(*inputs, "-filter_complex", graph, "-map", "[v]", *(["-map", "[a]", "-c:a", "aac", "-b:a", "192k"] if a.lead else []), "-r", a.fps,
              "-c:v", "libx264", "-crf", 20, "-preset", "veryfast", "-pix_fmt", "yuv420p", *COLOUR, "-movflags", "+faststart", a.out)
    print(json.dumps({"file": str(a.out), "seconds": round(sum(p["last"] - p["first"] for p in parts) / a.fps, 2), "parts": [p["part"] for p in parts]}, indent=1))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    jobs = parser.add_subparsers(dest="job", required=True)
    for name in ("cut", "check", "strip", "watch"):
        job = jobs.add_parser(name)
        job.add_argument("numbers", nargs="*", help="which shots, such as 05.3" if name == "strip" else "which parts, such as 01 02. Default: all")
        job.add_argument("--times", required=True); job.add_argument("--fps", type=float, default=30); job.add_argument("--ffmpeg", default="ffmpeg")
        if name == "cut":
            job.add_argument("--pictures", required=True, help="folder with one file per shot"); job.add_argument("--out", default="parts")
        else:
            job.add_argument("--parts", default="parts")
        if name in ("cut", "check"):
            job.add_argument("--size", required=True)
        if name == "strip":
            job.add_argument("--sheets", required=True); job.add_argument("--every", type=float, default=.2, help="seconds between two frames")
        if name == "check":
            job.add_argument("--words", help="JSON with the words of the lead track and their times"); job.add_argument("--sheets", required=True)
        if name == "watch":
            job.add_argument("--lead", help="the whole lead track"); job.add_argument("--out", default="watch.mp4")
    a = parser.parse_args()
    a.fps = int(a.fps) if a.fps == int(a.fps) else a.fps
    {"cut": cut, "check": check, "strip": strip, "watch": watch}[a.job](a, Tools(a.ffmpeg))


if __name__ == "__main__":
    main()
