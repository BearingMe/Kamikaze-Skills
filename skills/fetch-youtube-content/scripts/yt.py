# /// script
# requires-python = ">=3.12"
# dependencies = ["yt-dlp[default]", "pillow"]
# ///
# yt-dlp has no pinned version on purpose: YouTube changes often, and old versions stop working.
"""YouTube toolbox on yt-dlp. JSON goes to stdout, problems to stderr (exit 1).

  uv run yt.py search     WORDS [--type long|short|both] [--length short|medium|long] [--since day|week|month|year]
                          [--reusable] [--limit N] [--details]
  uv run yt.py channel    URL [--type long|short|both] [--limit N] [--details]
  uv run yt.py playlist   URL [--limit N] [--details]
  uv run yt.py info       URL
  uv run yt.py comments   URL [--limit N] [--sort top|new] [--replies]
  uv run yt.py transcript URL [--lang CODE] [--timestamps] [--json] [--list] [--out FILE]
  uv run yt.py frames     URL --out FILE.jpg [--start T] [--end T] [--count N]
  uv run yt.py download   URL --out DIR [--name NAME] [--start T] [--end T] [--max-height N] [--audio]

Any command takes --cookies-from-browser BROWSER [BROWSER ...], tried in that order. Cookies are never used without it.
"""

import argparse
import base64
import html
import io
import json
import re
import shutil
import subprocess
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import yt_dlp
from PIL import Image, ImageDraw, ImageFont


# ---------- helpers ----------

def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def emit(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


class Quiet:
    """Swallow yt-dlp's own logging; errors surface once, through die()."""
    def debug(self, m): pass
    def info(self, m): pass
    def warning(self, m): pass
    def error(self, m): pass


BROWSERS = sorted(yt_dlp.cookies.SUPPORTED_BROWSERS)
cookies_from = None  # browser name once cookies are in use


def ydl_opts(**extra):
    opts = {"quiet": True, "no_warnings": True, "noprogress": True, "logger": Quiet(), **extra}
    if cookies_from:
        opts["cookiesfrombrowser"] = (cookies_from,)
    # yt-dlp only enables deno by default; signed-in requests need a JS runtime to solve challenges
    runtimes = {r: {} for r in ("deno", "node", "bun") if shutil.which(r)}
    if runtimes:
        opts["js_runtimes"] = runtimes
    if opts.get("skip_download"):
        opts["ignore_no_formats_error"] = True  # metadata needs no formats; cookies can hide them
    return opts


def first_line(ex):
    return re.sub(r"^ERROR: ", "", str(ex)).strip().splitlines()[0] if str(ex).strip() else type(ex).__name__


def is_429(ex):
    # whole number only: ffmpeg's exit code 4294967274 also contains "429"
    return bool(re.search(r"\b429\b", str(ex))) or "too many requests" in str(ex).lower()


VIDEO_ID = re.compile(r"[\w-]{11}")
HOSTS = re.compile(r"^(https?://)?([\w-]+\.)*(youtube\.com|youtu\.be|youtube-nocookie\.com)(/|$)", re.I)


def video_url(u):
    """Reduce any single-video link, or a bare id, to that one video (drops list=, t=, si=...)."""
    u = u.strip()
    if VIDEO_ID.fullmatch(u):
        return f"https://www.youtube.com/watch?v={u}"
    if not HOSTS.match(u):
        die(f"not a YouTube link or an 11-character video id: {u}")
    m = re.search(r"(?:[?&]v=|youtu\.be/|/(?:shorts|live|embed|v)/)([\w-]{11})(?![\w-])", u)
    if not m:
        die(f"no video in this link: {u}. For a playlist use 'playlist', for a channel use 'channel'")
    return f"https://www.youtube.com/watch?v={m.group(1)}"


def channel_url(u):
    u = u.strip()
    if HOSTS.match(u):
        u = u if u.lower().startswith("http") else f"https://{u}"
        if re.search(r"/(watch|shorts/|playlist)|youtu\.be/", u):
            die("this is a video or playlist link, not a channel. Run 'info' on a video to get its channel_url")
        return TABS.sub("", u.split("?")[0].rstrip("/"))
    if re.fullmatch(r"UC[\w-]{22}", u):
        return f"https://www.youtube.com/channel/{u}"
    if re.fullmatch(r"@?[^\s/:]+", u):
        return f"https://www.youtube.com/@{u.lstrip('@')}"
    die(f"not a YouTube channel: {u}")


def extract(ydl, url, download=False):
    """extract_info for one video; fails when YouTube returned an empty shell."""
    info = ydl.extract_info(url, download=download)
    if not info or not info.get("channel_id") and not info.get("uploader") and info.get("duration") is None:
        why = (info or {}).get("availability")
        die(f"video unavailable: {url} (removed, private, blocked here, or a wrong id{f'; {why}' if why else ''})")
    return info


def run(a):
    """Run the command. With browsers named by the user, try each one's cookies until one works."""
    global cookies_from
    failures = []
    for browser in a.cookies_from_browser or [None]:
        cookies_from = browser
        try:
            return a.fn(a)
        except Exception as ex:
            if not browser:
                if is_429(ex):
                    die("429: YouTube is limiting this computer. Ask the user whether cookies may be used, and from which browsers, "
                        "then add --cookies-from-browser with those. Or wait some minutes")
                die(first_line(ex))
            failures.append(f"{browser}: {'still 429' if is_429(ex) else first_line(ex)}")
            print(f"failed with {failures[-1]}", file=sys.stderr)
    die("no browser worked (" + "; ".join(failures) + ")")


def date(s):
    """20240321 -> 2024-03-21"""
    return f"{s[:4]}-{s[4:6]}-{s[6:]}" if s and len(s) == 8 else s


def video_summary(e, kind=None):
    vid = e.get("id")
    d = {
        "id": vid,
        "title": e.get("title"),
        "url": f"https://www.youtube.com/watch?v={vid}",
        "channel": e.get("channel") or e.get("uploader"),
        "duration": e.get("duration"),
        "views": e.get("view_count"),
        "date": date(e.get("upload_date")),
    }
    if kind:
        d["kind"] = kind
        if kind == "short":
            d["url"] = f"https://www.youtube.com/shorts/{vid}"
    return d


def details(url):
    with yt_dlp.YoutubeDL(ydl_opts(skip_download=True)) as ydl:
        return video_info(extract(ydl, url))


def video_info(i):
    return {
        "id": i.get("id"),
        "title": i.get("title"),
        "url": i.get("webpage_url"),
        "channel": i.get("channel"),
        "channel_url": i.get("channel_url"),
        "subscribers": i.get("channel_follower_count"),
        "date": date(i.get("upload_date")),
        "duration": i.get("duration"),
        "views": i.get("view_count"),
        "likes": i.get("like_count"),
        "comments": i.get("comment_count"),
        "license": i.get("license") or "Standard YouTube License",
        "language": i.get("language"),
        "categories": i.get("categories"),
        "tags": i.get("tags"),
        "description": i.get("description"),
        "chapters": [
            {"start": c.get("start_time"), "title": c.get("title")}
            for c in i.get("chapters") or []
        ] or None,
        "most_replayed": most_replayed(i.get("heatmap")),
        "captions": {
            "manual": sorted(k for k in (i.get("subtitles") or {}) if k != "live_chat"),
            # Every other automatic language is a translation of these. 'transcript --list' shows them all.
            "auto": sorted(k.removesuffix("-orig") for k in i.get("automatic_captions") or {} if k.endswith("-orig")),
        },
        "thumbnail": i.get("thumbnail"),
    }


def most_replayed(heatmap, count=3):
    """Start and end, in seconds, of the parts people replay more than what is around them. The opening always scores high,
    then falls, so it is no peak."""
    v = heatmap or []
    peaks = [v[n] for n in range(1, len(v) - 1) if v[n - 1]["value"] < v[n]["value"] >= v[n + 1]["value"]]
    top = sorted(peaks, key=lambda h: -h["value"])[:count]
    return [{"start": round(h["start_time"], 1), "end": round(h["end_time"], 1)} for h in top] or None


def flat_entries(url, limit):
    opts = ydl_opts(extract_flat="in_playlist", skip_download=True)
    if limit:
        opts["playlistend"] = limit
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    entries = [e for e in (info.get("entries") or []) if e]
    # a channel tab can nest one more level
    flat = []
    for e in entries:
        flat.extend(x for x in e["entries"] if x) if e.get("entries") else flat.append(e)
    return info, flat[:limit] if limit else flat


# ---------- commands ----------

TABS = re.compile(r"/(videos|shorts|streams|live|playlists|featured|about|community|releases)/?$")


def cmd_channel(a):
    base = channel_url(a.url)
    tabs = {"long": [("videos", "long")], "short": [("shorts", "short")],
            "both": [("videos", "long"), ("shorts", "short")]}[a.type]
    out, channel, missing = [], None, 0
    for tab, kind in tabs:
        try:
            info, entries = flat_entries(f"{base}/{tab}", a.limit)
        except yt_dlp.utils.DownloadError as ex:
            if "does not have a" in str(ex) or "404" in str(ex):
                missing += 1
                continue  # channel without that tab
            raise
        channel = channel or info.get("channel") or info.get("uploader")
        out += items(entries, a.details, kind)
    if missing == len(tabs):
        die(f"channel not found, or it has no {' or '.join(k for _, k in tabs)} videos: {base}")
    emit({"channel": channel, "count": len(out), "videos": out})


def item(e, full, kind=None):
    """One list entry. A private or removed video keeps its row, with the reason, instead of ending the list."""
    d = video_summary(e, kind)
    if full:
        try:
            d = details(d["url"]) | ({"kind": kind} if kind else {})
            d.pop("tags")
            if len(d["description"] or "") > 300:  # a list must stay readable: 'info' gives all of it
                d["description"] = d["description"][:300] + "..."
        except yt_dlp.utils.DownloadError as ex:
            if is_429(ex):
                raise
            d["error"] = first_line(ex)
        except SystemExit:
            d["error"] = "unavailable"
    return d


def items(entries, full, kind=None):
    with ThreadPoolExecutor(4 if full else 1) as pool:
        return list(pool.map(lambda e: item(e, full, kind), entries))


LENGTHS = {"short": 1, "medium": 3, "long": 2}                          # YouTube's own filter codes
SINCE = {"day": 2, "week": 3, "month": 4, "year": 5}


def cmd_search(a):
    if HOSTS.match(a.words):
        die("search takes words, not a link")
    found = []
    for kind, code in {"long": [("long", 1)], "short": [("short", 9)], "both": [("long", 1), ("short", 9)]}[a.type]:
        # The filters travel in the link as a small protobuf message
        fields = [8, SINCE[a.since]] if a.since else []
        fields += [0x10, code]
        fields += [0x18, LENGTHS[a.length]] if a.length else []
        fields += [0x30, 1] if a.reusable else []
        sp = base64.urlsafe_b64encode(bytes([0x12, len(fields), *fields])).decode()
        _, entries = flat_entries("https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": a.words, "sp": sp}), a.limit)
        found += items([e for e in entries if VIDEO_ID.fullmatch(e.get("id") or "")], a.details, kind)
    res = {"search": a.words, "count": len(found), "videos": found}
    if not found:
        res["note"] = "nothing found: use fewer or other words, in the language of the video, or fewer filters"
    emit(res)


def cmd_playlist(a):
    info, entries = flat_entries(a.url, a.limit)
    out = items(entries, a.details)
    emit({"playlist": info.get("title"), "channel": info.get("channel") or info.get("uploader"),
          "count": len(out), "videos": out})


def cmd_info(a):
    with yt_dlp.YoutubeDL(ydl_opts(skip_download=True)) as ydl:
        emit(video_info(extract(ydl, video_url(a.url))))


def cmd_comments(a):
    cap = str(a.limit) if a.limit else "all"
    r = "all" if a.replies else "0"
    opts = ydl_opts(skip_download=True, getcomments=True, extractor_args={
        "youtube": {"max_comments": [cap, cap, r, r], "comment_sort": [a.sort]}})
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = extract(ydl, video_url(a.url))
    out = []
    for c in info.get("comments") or []:
        ts = c.get("timestamp")
        out.append({
            "id": c.get("id"),
            "parent": None if c.get("parent") == "root" else c.get("parent"),
            "author": c.get("author"),
            "text": c.get("text"),
            "likes": c.get("like_count"),
            "date": datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d") if ts else None,
            "pinned": c.get("is_pinned") or None,
            "by_uploader": c.get("author_is_uploader") or None,
        })
    res = {"video": info.get("title"), "returned": len(out), "sort": a.sort, "comments": out}
    if not out:
        res["note"] = "no comments returned: they are probably disabled, or the video has none"
    emit(res)


def pick_track(info, lang=None):
    """Captions in the requested language; otherwise the video's own language (manual first, then auto)."""
    manual = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "live_chat"}
    auto = info.get("automatic_captions") or {}
    if lang:
        for source in (manual, auto):
            if lang in source:
                return lang, source[lang]
            for k in source:
                if k.split("-")[0] == lang.split("-")[0] and not k.endswith("-orig"):
                    return k, source[k]
        return None, None
    own = (info.get("language") or "").split("-")[0]
    origs = [k for k in auto if k.endswith("-orig")]
    if not own and origs:
        own = origs[0].split("-")[0]
    for source in (manual, auto):
        keys = sorted((k for k in source if own and k.split("-")[0] == own), key=lambda k: not k.endswith("-orig"))
        if keys:
            return keys[0], source[keys[0]]
    if origs:
        return origs[0], auto[origs[0]]
    if manual:
        k = next(iter(manual))
        return k, manual[k]
    return None, None


def parse_json3(raw):
    cues = []
    for e in json.loads(raw).get("events", []):
        text = "".join(s.get("utf8", "") for s in e.get("segs") or []).replace("\n", " ").strip()
        if text:
            cues.append((e.get("tStartMs", 0) / 1000, " ".join(text.split())))
    return cues


def parse_vtt(raw):
    lines = []
    for line in raw.splitlines():
        line = line.strip()
        if not line or "-->" in line or line.isdigit() or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        line = html.unescape(re.sub(r"<[^>]+>", "", line)).strip()
        if line and (not lines or line != lines[-1]):
            lines.append(line)
    return [(None, " ".join(lines))]


def stamp(sec):
    sec = int(sec)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def cmd_transcript(a):
    with yt_dlp.YoutubeDL(ydl_opts(skip_download=True)) as ydl:
        info = extract(ydl, video_url(a.url))
        manual = sorted(k for k in (info.get("subtitles") or {}) if k != "live_chat")
        auto = sorted(info.get("automatic_captions") or {})
        if a.list:
            return emit({"title": info.get("title"), "language": info.get("language"),
                         "manual": manual, "auto": sorted(k.removesuffix("-orig") for k in auto if k.endswith("-orig")),
                         "translated_to": " ".join(k for k in auto if not k.endswith("-orig"))})
        code, track = pick_track(info, a.lang)
        if not track:
            die(f"no captions{f' for {a.lang!r}' if a.lang else ''}; "
                f"run with --list (manual: {manual or 'none'}; auto: {len(auto)} languages)")
        by_ext = {f.get("ext"): f for f in track}
        ext = next((e for e in ("json3", "vtt") if e in by_ext), None)
        if not ext:
            die(f"caption formats not supported: {sorted(by_ext)}")
        raw = ydl.urlopen(by_ext[ext]["url"]).read().decode("utf-8")
    cues = parse_json3(raw) if ext == "json3" else parse_vtt(raw)
    if not cues:
        die("empty transcript")
    kind = "manual" if code in manual else "auto"
    if a.json:
        body = json.dumps({"title": info.get("title"), "language": code, "source": kind,
                           "cues": [{"start": t, "text": x} for t, x in cues]},
                          ensure_ascii=False, indent=2)
    elif a.timestamps:
        if ext != "json3":
            die("timestamps unavailable for this track")
        body = "\n".join(f"[{stamp(t)}] {x}" for t, x in cues)
    else:
        body = " ".join(x for _, x in cues)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(body + "\n", encoding="utf-8")
        emit({"saved": str(Path(a.out)), "language": code, "source": kind, "chars": len(body)})
    else:
        print(f"# {info.get('title')} ({code}, {kind} captions)", file=sys.stderr)
        print(body)


def to_seconds(t):
    try:
        parts = [float(p) for p in str(t).split(":")]
        if len(parts) > 3 or not all(0 <= p < float("inf") for p in parts):
            raise ValueError
    except ValueError:
        die(f"bad time {t!r}: use seconds (65) or m:ss (1:05) or h:mm:ss")
    return sum(p * 60 ** i for i, p in enumerate(reversed(parts)))


def cmd_frames(a):
    """A sheet of the small preview pictures YouTube keeps for its progress bar"""
    if a.count < 1:
        die("--count must be 1 or more")
    with yt_dlp.YoutubeDL(ydl_opts(skip_download=True)) as ydl:
        info = extract(ydl, video_url(a.url))
        boards = [f for f in info.get("formats") or [] if f.get("format_note") == "storyboard" and f.get("fps") and f.get("fragments")
                  and f["width"] * f["height"] > 4000]  # smaller ones show nothing
        if not boards:
            die("YouTube has no usable preview pictures for this video. Download a clip with --max-height 360 and look at that")
        board = max(boards, key=lambda f: (f["width"], f["fps"]))
        total, step = info.get("duration") or 0, 1 / board["fps"]
        start, end = to_seconds(a.start or 0), min(to_seconds(a.end) if a.end else total, total)
        if start >= end:
            die(f"nothing between {stamp(start)} and {stamp(end)}: the video has {stamp(total)}")
        first = int(start / step)
        numbers = [n for n in range(first, int(total / step) + 1) if n * step < end]
        numbers = numbers[::-(-len(numbers) // a.count)]
        rows, columns, width, height = board["rows"], board["columns"], board["width"], board["height"]
        pages, tiles = {}, []
        for n in numbers:
            page, place = divmod(n, rows * columns)
            if page >= len(board["fragments"]):
                break
            if page not in pages:
                pages[page] = Image.open(io.BytesIO(ydl.urlopen(board["fragments"][page]["url"]).read())).convert("RGB")
            x, y = place % columns * width, place // columns * height
            if x + width <= pages[page].width and y + height <= pages[page].height:
                tiles.append((n * step, pages[page].crop((x, y, x + width, y + height))))
    if not tiles:
        die("no preview pictures in this range")
    across = min(len(tiles), max(1, 1600 // width))
    sheet, font = Image.new("RGB", (across * width, -(-len(tiles) // across) * (height + 20))), ImageFont.load_default(14)
    for n, (when, tile) in enumerate(tiles):
        x, y = n % across * width, n // across * (height + 20)
        sheet.paste(tile, (x, y + 20))
        ImageDraw.Draw(sheet).text((x + 4, y + 2), stamp(round(when, 1)) + f".{round(when * 10) % 10}", fill="white", font=font)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    try:
        sheet.save(a.out)
    except ValueError:
        die("--out must end in .jpg or .png")
    emit({"saved": str(Path(a.out)), "title": info.get("title"), "frames": len(tiles),
          "seconds_between_frames": round(tiles[1][0] - tiles[0][0], 2) if len(tiles) > 1 else None,
          "smallest_possible": round(step, 2)})


def probe(path, ffmpeg):
    """What the saved file really holds"""
    tool = shutil.which("ffprobe", path=str(ffmpeg)) if ffmpeg else shutil.which("ffprobe")
    done = subprocess.run([tool, "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height",
                           "-of", "json", path], capture_output=True, text=True, encoding="utf-8")
    if done.returncode:
        die(f"the saved file is broken: {path}")
    data = json.loads(done.stdout)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), {})
    return {"duration": round(float(data["format"]["duration"]), 2), "width": video.get("width"), "height": video.get("height"),
            "codec": video.get("codec_name"), "sound": any(s["codec_type"] == "audio" for s in data["streams"])}


def cmd_download(a):
    url, out = video_url(a.url), Path(a.out)
    clip, name = bool(a.start or a.end), a.name or "%(id)s"
    if a.name and re.search(r'[\\/:*?"<>|]', a.name):
        die("--name is a file name without folder or extension")
    if not (shutil.which("ffmpeg", path=str(a.ffmpeg)) if a.ffmpeg else shutil.which("ffmpeg")):
        die("ffmpeg not found. Put it on PATH, or give its folder with --ffmpeg")
    if clip:
        s, e = to_seconds(a.start or 0), to_seconds(a.end) if a.end else float("inf")
        if e <= s:
            die(f"--end ({a.end}) must be after --start ({a.start or 0})")
        with yt_dlp.YoutubeDL(ydl_opts(skip_download=True)) as ydl:
            total = extract(ydl, url).get("duration")
        if total and s >= total:
            die(f"--start ({a.start}) is past the end of the video ({stamp(total)})")
        if not a.name:  # the range is part of the name, or a second clip would replace the first one
            name += f"_{s:g}-" + (f"{e:g}" if a.end else "end")
    out.mkdir(parents=True, exist_ok=True)
    if a.audio:
        fmt = "bestaudio/best"
    else:
        h = f"[height<={a.max_height}]"
        fmt = f"bv*{h}+ba/b{h}/bv*+ba/b"
    opts = ydl_opts(format=fmt, outtmpl=str(out).replace("%", "%%") + "/" + (name.replace("%", "%%") if a.name else name) + ".%(ext)s",
                    merge_output_format="mp4", format_sort=["res", "fps", "vcodec:h264", "acodec:aac"],  # h264 opens everywhere
                    noplaylist=True, overwrites=True, restrictfilenames=False,
                    windowsfilenames=True)
    if a.ffmpeg:
        opts["ffmpeg_location"] = str(a.ffmpeg)
    if a.audio:
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}]
    if clip:
        opts["download_ranges"] = yt_dlp.utils.download_range_func([], [[s, e]])
        opts["force_keyframes_at_cuts"] = True
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = extract(ydl, url, download=True)
    path = (info.get("requested_downloads") or [{}])[0].get("filepath")
    if not path or not Path(path).is_file() or not Path(path).stat().st_size:
        die("the download produced no file")
    emit({"saved": path, "title": info.get("title"), "channel": info.get("channel"), "url": info.get("webpage_url"),
          "license": info.get("license") or "Standard YouTube License", **probe(path, a.ffmpeg)})


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def add(name, fn, target=("url", None), **kw):
        s = sub.add_parser(name, **kw)
        s.add_argument(target[0], help=target[1])
        s.add_argument("--cookies-from-browser", nargs="+", choices=BROWSERS, metavar="BROWSER",
                       help="only with the user's permission: use the cookies of these browsers, tried in order. "
                            "One or more of: " + ", ".join(BROWSERS))
        s.set_defaults(fn=fn)
        return s

    s = add("search", cmd_search, target=("words", "what to look for, in quotes"), help="find videos by words")
    s.add_argument("--type", choices=["long", "short", "both"], default="long")
    s.add_argument("--length", choices=list(LENGTHS), help="under 4 minutes, 4 to 20, over 20")
    s.add_argument("--since", choices=list(SINCE), help="uploaded in the last day, week, month or year")
    s.add_argument("--reusable", action="store_true", help="only Creative Commons videos")
    s.add_argument("--limit", type=int, default=15, help="per type (default 15)")
    s.add_argument("--details", action="store_true", help="fetch full info per video (slow)")
    s = add("channel", cmd_channel, help="list a channel's videos")
    s.add_argument("--type", choices=["long", "short", "both"], default="both")
    s.add_argument("--limit", type=int, default=30, help="per tab, newest first (default 30; 0 = all)")
    s.add_argument("--details", action="store_true", help="fetch full info per video (slow)")
    s = add("playlist", cmd_playlist, help="list a playlist's videos")
    s.add_argument("--limit", type=int, default=50, help="default 50; 0 = all")
    s.add_argument("--details", action="store_true", help="fetch full info per video (slow)")
    add("info", cmd_info, help="title, date, likes, comments count, chapters, captions...")
    s = add("comments", cmd_comments, help="list comments")
    s.add_argument("--limit", type=int, default=50)
    s.add_argument("--sort", choices=["top", "new"], default="top")
    s.add_argument("--replies", action="store_true", help="include replies (count toward --limit)")
    s = add("transcript", cmd_transcript, help="captions as text, without downloading the video")
    s.add_argument("--lang", help="caption language code, e.g. en, pt, pt-BR")
    s.add_argument("--timestamps", action="store_true", help="one [m:ss] line per cue")
    s.add_argument("--json", action="store_true", help="cues with start seconds")
    s.add_argument("--list", action="store_true", help="show available caption languages")
    s.add_argument("--out", help="write to this file instead of stdout")
    s = add("frames", cmd_frames, help="a sheet of small frames with their times, without downloading the video")
    s.add_argument("--out", required=True, help="picture to write, .jpg or .png")
    s.add_argument("--start", help="seconds or [h:]m:s")
    s.add_argument("--end", help="seconds or [h:]m:s")
    s.add_argument("--count", type=int, default=40, help="at most this many frames, evenly spaced (default 40)")
    s = add("download", cmd_download, help="download the video (or audio)")
    s.add_argument("--out", required=True, help="destination folder")
    s.add_argument("--name", help="file name without extension (default: the video's id, plus the range of a clip)")
    s.add_argument("--ffmpeg", type=Path, help="folder that holds ffmpeg, if it is not on PATH")
    s.add_argument("--max-height", type=int, default=1080)
    s.add_argument("--audio", action="store_true", help="mp3 only")
    s.add_argument("--start", help="clip start, seconds or [h:]m:s")
    s.add_argument("--end", help="clip end, seconds or [h:]m:s")

    a = p.parse_args()
    if getattr(a, "limit", None) is not None and a.limit < 0:
        die("--limit must be 0 (all) or more")
    if a.cmd == "search" and a.limit == 0:
        die("a search has no end: give --limit")
    if hasattr(a, "limit") and a.limit == 0:
        a.limit = None
    run(a)


if __name__ == "__main__":
    main()
