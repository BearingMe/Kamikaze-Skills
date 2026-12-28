# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""X posts -> their data, their text, and clean pictures drawn from a local template.

  uv run post.py get     LINK --out DIR --name NAME [--media] [--text-only] [look]
  uv run post.py thread  LINK --out DIR --name NAME [--media] [--text-only] [look]     every post of the author's thread
  uv run post.py replies LINK [--limit 20]                                             the replies X shows first, as JSON
  uv run post.py draw    DIR/NAME.json --out DIR --name NAME [look]                    again from saved data, offline

look: --size 1080x1920 --theme dark|light --bg "#000"|transparent --fill 0.85 --max-height 0.8 --lang en --zoom 1 --cut --counts
get saves NAME.json, NAME.txt and NAME.png. thread adds -1, -2... to the name. The summary is JSON. Errors exit with code 1.
"""

import argparse
import base64
import html
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.fxtwitter.com/2/"  # public posts as JSON, no login
EMBED = "https://publish.x.com/oembed?omit_script=1&dnt=1&url=https://x.com/i/status/"  # X's own, text only


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
        return r.read(), r.headers.get_content_type()


def data_uri(url, notes):
    """Pictures are stored inside the JSON, so a post can be drawn again after it is deleted."""
    try:
        raw, kind = get(url)
        return f"data:{kind};base64,{base64.b64encode(raw).decode()}"
    except OSError as ex:
        notes.append(f"picture missing ({ex}): {url}")


def simplify(t, notes):
    items = (t.get("media") or {}).get("all") or []
    media = []
    for m in items:
        mp4 = [f for f in m.get("formats") or [] if f.get("container") == "mp4"]
        media.append({"type": m["type"], "url": max(mp4, key=lambda f: f.get("bitrate") or 0)["url"] if mp4 else m["url"],
                      "still": m.get("thumbnail_url") or m["url"]})
    text = t.get("text") or ""
    if items or t.get("quote"):
        text = re.sub(r"\s*https?://t\.co/\w+$", "", text)  # X's own link to the attachment, never shown
    if t.get("quote"):  # nor its link to the quoted post
        text = re.sub(rf"\s*https?://(?:x|twitter)\.com/\w+/status/{t['quote']['id']}\S*$", "", text)
    if t.get("replying_to"):  # nor the names a reply starts with
        text = re.sub(r"^(?:@\w+\s+)+(?=\S)", "", text)
    a, poll, note = t["author"], t.get("poll"), t.get("community_note")
    badge = a.get("verification") or {}
    return {"id": t["id"], "url": t["url"], "author": a["name"], "handle": "@" + a["screen_name"], "timestamp": t["created_timestamp"],
            "date": t["created_at"], "text": text, "media": media, "badge": badge.get("type") or "individual" if badge.get("verified") else None,
            "poll": {"choices": [[c["label"], c["percentage"]] for c in poll["choices"]], "votes": poll["total_votes"],
                     "ended": poll.get("time_left_en") == "Final results"} if poll else None,
            "community_note": note["text"] if note else None,
            "counts": {k: t.get(k) for k in ("replies", "reposts", "likes", "views")},
            "avatar": data_uri(a["avatar_url"].replace("_200x200.", "_400x400."), notes) if a.get("avatar_url") else None,
            "pictures": [[p, m["type"]] for m, p in ((m, data_uri(m["still"], notes)) for m in media) if p]}


def post_id(link):
    m = re.search(r"/status(?:es)?/(\d+)", link) or re.fullmatch(r"(\d+)", link.strip())
    if not m:
        die(f"not a link to one X post: {link}")
    return m[1]


def ask(kind, number):
    """Data from the service, or None when it is down"""
    try:
        return json.loads(get(f"{API}{kind}/{number}")[0])
    except urllib.error.HTTPError as ex:
        if ex.code in (401, 404):
            die(f"post {number} not found: deleted, private or a wrong link")
    except (OSError, ValueError):
        pass


def embed(number):
    """X's own embed: text, name, handle and day"""
    try:
        e = json.loads(get(EMBED + number)[0])
    except urllib.error.HTTPError as ex:
        die(f"post {number} not found: deleted, private or a wrong link" if ex.code in (403, 404) else f"X answered HTTP {ex.code}. Try again later")
    except (OSError, ValueError) as ex:
        die(f"no answer from the data service, nor from X: {ex}")
    body = re.search(r"<p[^>]*>(.*?)</p>", e["html"], re.S)[1]
    text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", body)))
    handle = e["author_url"].rstrip("/").rsplit("/", 1)[-1]
    return {"id": number, "url": f"https://x.com/{handle}/status/{number}", "author": e["author_name"], "handle": "@" + handle, "timestamp": None,
            "date": re.findall(r">([^<]+)</a>", e["html"])[-1], "text": text, "media": [], "badge": None, "poll": None, "community_note": None,
            "counts": {}, "avatar": None, "pictures": [], "replying_to": None, "quote": None}


def full(t):
    """One post of the service, with its quote, and what the caller must know"""
    notes = []
    post, reply = simplify(t, notes), t.get("replying_to")
    post["replying_to"] = reply.get("screen_name") if isinstance(reply, dict) else reply
    if post["replying_to"] and post["replying_to"].lower() == post["handle"][1:].lower():
        post["replying_to"] = None  # the next post of a thread: X shows no "Replying to" there
    post["quote"] = simplify(t["quote"], notes) if t.get("quote") else None
    if post["community_note"]:
        notes.append("this post has a community note, which is drawn. Read it: the post may be false")
    if post["poll"] and not post["poll"]["ended"]:
        notes.append("this poll is still open: its numbers will change")
    if len(post["pictures"]) > 4:
        notes.append("more than 4 pictures: only the first 4 are drawn")
    return post, notes


def fetch(link):
    number = post_id(link)
    data = ask("status", number)
    if data and data.get("status"):
        post, notes = full(data["status"])
    else:
        post, notes = embed(number), ["the data service is down, so this came from X's embed: no photo of the author, pictures, badge, poll, "
                                      "note, quote or hour. Links are shortened. Try again later before using it"]
    said = re.search(r"/(\w+)/status", link)
    if said and said[1] != "i" and said[1].lower() != post["handle"][1:].lower():
        notes.append(f"the link says @{said[1]} but the post belongs to {post['handle']}")
    return post, notes


def browsers():
    pf = [os.environ.get(v, "") for v in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    paths = [os.environ.get("BROWSER_PATH")]
    paths += [f"{d}/{b}" for b in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe") for d in pf if d]
    paths += [f"/Applications/{n}.app/Contents/MacOS/{n}" for n in ("Google Chrome", "Microsoft Edge", "Chromium")]
    paths += [shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    return [p for p in paths if p and Path(p).is_file()]


def draw(post, opt, png):
    page = (Path(__file__).parent / "template.html").read_text(encoding="utf-8")
    data = json.dumps({"post": post, "opt": opt}, ensure_ascii=False).replace("</", "<\\/")
    png.unlink(missing_ok=True)
    tried = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src = Path(tmp) / "post.html"
        src.write_text(page.replace("/*DATA*/", data), encoding="utf-8")
        for i, exe in enumerate(browsers()):
            cmd = [exe, "--headless=new", "--no-first-run", "--hide-scrollbars", f"--user-data-dir={tmp}/profile{i}",
                   f"--window-size={opt['w']},{opt['h']}", "--force-device-scale-factor=1",
                   "--default-background-color=00000000", f"--screenshot={png.resolve()}", src.as_uri()]
            try:
                subprocess.run(cmd, timeout=30, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                pass
            if png.is_file():
                got = struct.unpack(">II", png.read_bytes()[16:24])
                if got == (opt["w"], opt["h"]):
                    return
                tried.append(f"{exe}: drew {got}")
            else:
                tried.append(f"{exe}: no picture")
    die("no working browser. Install Edge or Chrome, or set BROWSER_PATH. " + "; ".join(tried))


def size(s):
    m = re.fullmatch(r"(\d{3,4})x(\d{3,4})", s)
    if not m:
        raise argparse.ArgumentTypeError("use WIDTHxHEIGHT, e.g. 1080x1920")
    return int(m[1]), int(m[2])


def save(post, notes, a, name):
    """Write one post's files and return its summary"""
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    files = {k: out / f"{name}.{k}" for k in ("json", "txt", "png")}
    files["json"].write_text(json.dumps(post, ensure_ascii=False, indent=1), encoding="utf-8")
    files["txt"].write_text(f"{post['author']} ({post['handle']})\n{post['date']}\n{post['url']}\n\n{post['text']}\n", encoding="utf-8")
    saved = [files["json"], files["txt"]]
    if not a.text_only:
        if len(post["text"]) > 500 and not a.cut:
            notes.append("long text: it may be too small to read. Use --cut to show only its start, as X does, with --zoom for larger text, or quote the key line in the video")
        draw(post, {"w": a.size[0], "h": a.size[1], "theme": a.theme, "bg": a.bg, "fill": a.fill, "max_height": a.max_height,
                    "lang": a.lang, "zoom": a.zoom, "cut": a.cut, "counts": a.counts}, files["png"])
        saved.append(files["png"])
    if a.media:
        for n, m in enumerate(post["media"], 1):
            file = out / f"{name}-media{n}{'.jpg' if m['type'] == 'photo' else '.mp4'}"
            try:
                file.write_bytes(get(m["url"])[0])
                saved.append(file)
            except OSError as ex:
                notes.append(f"media {n} not downloaded: {ex}")
    return {"saved": [str(f) for f in saved], "author": post["author"], "credit": post["handle"], "date": post["date"], "url": post["url"],
            "text": post["text"], "media": [m["type"] for m in post["media"]], "counts": post["counts"], "notes": notes}


def show(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_get(a):
    show(save(*fetch(a.post), a, a.name))


def cmd_draw(a):
    try:
        post = json.loads(Path(a.post).read_text(encoding="utf-8"))
        post["pictures"], post["counts"]
    except (OSError, ValueError, KeyError, TypeError) as ex:
        die(f"{a.post} is not a post saved by this script: {ex}")
    show(save(post, [], a, a.name))


def cmd_thread(a):
    number = post_id(a.post)
    data = ask("thread", number) or die("the data service is down, and X gives no threads without login. Try again later")
    posts = data.get("thread") or [data["status"]]
    show({"posts": len(posts), "thread": [save(*full(t), a, f"{a.name}-{n}") for n, t in enumerate(posts, 1)]})


def cmd_replies(a):
    number = post_id(a.post)
    data = ask("conversation", number) or die("the data service is down, and X gives no replies without login. Try again later")
    show({"post": data["status"]["text"], "replies": [
        {"author": r["author"]["name"], "handle": "@" + r["author"]["screen_name"], "text": r["text"], "likes": r.get("likes"),
         "answers": "@" + r["replying_to"]["screen_name"] if r.get("replying_to") else None, "by_the_author": r["author"]["id"] == data["status"]["author"]["id"],
         "media": [m["type"] for m in (r.get("media") or {}).get("all") or []], "url": r["url"]} for r in (data.get("replies") or [])[:a.limit]]})


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(required=True)
    for name, fn, what in (("get", cmd_get, "post link or id"), ("thread", cmd_thread, "link of any post of the thread"),
                           ("draw", cmd_draw, "a .json saved by this script"), ("replies", cmd_replies, "post link or id")):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        s.add_argument("post", help=what)
        if name == "replies":
            s.add_argument("--limit", type=int, default=20)
            continue
        s.add_argument("--out", required=True, help="destination folder")
        s.add_argument("--name", required=True, help="file name without extension")
        s.add_argument("--size", type=size, default=(1080, 1920))
        s.add_argument("--theme", choices=["dark", "light"], default="dark")
        s.add_argument("--bg", default="#000", help='backdrop colour, or "transparent" to lay the card over video')
        s.add_argument("--fill", type=float, default=0.85, help="share of the width")
        s.add_argument("--max-height", type=float, default=0.8, help="share of the height")
        s.add_argument("--lang", default="en", help="language of the date and labels: en or pt")
        s.add_argument("--zoom", type=float, default=1, help="larger text on a card of the same width, e.g. 1.3")
        s.add_argument("--cut", action="store_true", help='show only the first 280 characters, then "Show more"')
        s.add_argument("--counts", action="store_true", help="show replies, reposts and likes, as they are now")
        if name == "draw":
            s.set_defaults(media=False, text_only=False)
        else:
            s.add_argument("--media", action="store_true", help="also download the images and videos")
            s.add_argument("--text-only", action="store_true", help="no picture")
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
