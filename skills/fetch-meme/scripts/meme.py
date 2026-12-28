# /// script
# requires-python = ">=3.12"
# dependencies = ["requests", "beautifulsoup4", "pillow"]
# ///
"""Check what memes mean, with Know Your Meme and #MUSEUdeMEMES (Brazil), and find clips of them.

  uv run meme.py check "NAME" ["NAME" ...] [--full]    what each meme is and how people use it
  uv run meme.py ideas "WORDS" ["WORDS" ...]           names of memes that contain those words
  uv run meme.py clips "NAME" --out sheet.jpg          videos and GIFs of one meme, with a picture of all of them

clips uses the scripts of the YouTube and GIF skills, looked for beside this skill. JSON goes to stdout, problems to stderr (exit 1).
Both sites publish a list of their pages. It is kept for a week in the temporary folder and searched there.
"""
import argparse, hashlib, io, json, math, re, subprocess, sys, tempfile, time, unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote_plus, unquote, urlparse

import requests
from bs4 import BeautifulSoup
from PIL import Image, ImageDraw, ImageFont

LISTS = {"knowyourmeme": "https://knowyourmeme.com/memes/confirmed/sitemap.xml",
         "museudememes": "https://museudememes.com.br/wp-sitemap-posts-bunch_collection-1.xml"}
CACHE = Path(tempfile.gettempdir()) / "fetch-meme"
WEEK = 7 * 24 * 3600
SMALL = set("a an and at but by for from i in is it its me my of on or that the this to was with you "
            "o os as um uma uns de do da dos das e em no na nos nas com por pra para que se ao meme memes gif clip video".split())
web = requests.Session()
web.headers["User-Agent"] = "fetch-meme/1.0"


class Problem(Exception):
    pass


class Missing(Problem):
    pass


def fetch(url):
    """A page, from the temporary copy when it is less than a week old."""
    copy = CACHE / (hashlib.sha1(url.encode()).hexdigest() + ".txt")
    if copy.exists() and time.time() - copy.stat().st_mtime < WEEK:
        return copy.read_text(encoding="utf-8")
    host = urlparse(url).netloc
    for pause in (2, 5, None):
        try:
            answer = web.get(url, timeout=(10, 90))
        except requests.RequestException as error:
            why = type(error).__name__
        else:
            if answer.ok:
                answer.encoding = "utf-8"
                CACHE.mkdir(parents=True, exist_ok=True)
                new = copy.with_suffix(f".{time.time_ns()}")
                new.write_text(answer.text, encoding="utf-8")
                new.replace(copy)
                return answer.text
            why = f"answered {answer.status_code}"
            if answer.status_code < 500 and answer.status_code != 429:
                break
        if pause:
            time.sleep(pause)
    if why == "answered 404":
        raise Missing(f"{host}: no such page")
    raise Problem(f"{host}: {why}. Try again in some minutes")


def words(text):
    """Plain words: no accents, no small words, and one form for singular and plural."""
    text = unicodedata.normalize("NFKD", text.lower().replace("'", "").replace("’", ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    found = re.findall(r"[a-z0-9]+", text)
    kept = [w for w in found if w not in SMALL] or found
    return [re.sub(r"(?<=sh|ch|ss)es$|(?<=[^s])s$", "", w) if len(w) > 3 else w for w in kept]


def load():
    """Every meme page of both sites: site, title, link and words."""
    memes, problems = [], []

    def one(site):
        try:
            return site, re.findall(r"<loc>\s*(\S+?)\s*</loc>", fetch(LISTS[site])), None
        except Problem as problem:
            return site, [], str(problem)

    with ThreadPoolExecutor(2) as pool:
        for site, links, problem in pool.map(one, LISTS):
            if problem or not links:
                problems.append(problem or f"{site}: the list is empty. The site may have changed")
            for link in links:
                slug = unquote(link.rstrip("/").rsplit("/", 1)[-1])
                memes.append({"site": site, "title": slug.replace("-", " "), "url": link, "words": set(words(slug.replace("-", " ")))})
    if not memes:
        raise Problem("; ".join(problems))
    return memes, problems


def rank(name, memes, weight):
    """Memes that share words with the name, best first. Rare words count more than common ones."""
    asked = set(words(name))
    joined = "".join(words(name))
    total = sum(weight(w) for w in asked)
    out = []
    for meme in memes:
        shared = asked & meme["words"]
        if shared:
            part = sum(weight(w) for w in shared)
            score = 0.75 * part / total + 0.25 * part / sum(weight(w) for w in meme["words"])
        elif len(joined) > 7 and joined == meme["title"].replace(" ", ""):      # titles written as one word
            score = 1
        else:
            continue
        out.append((score, meme))
    return sorted(out, key=lambda pair: -pair[0])


def tidy(text, limit):
    text = re.sub(r"\s*\[\d+\]", "", re.sub(r"\s+", " ", text)).strip()
    text = re.sub(r"\s+([.,;:!?])", r"\1", text)
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "..."


def section(page, *names):
    """The paragraphs after a heading, up to the next one."""
    for head in sorted(page.find_all(["h1", "h2"]), key=lambda h: not h.get("id")):     # the page's own sections have an id
        if any(name in head.get_text().lower() for name in names):
            parts = []
            for item in head.find_all_next(["h1", "h2", "p", "li"]):
                if item.name in ("h1", "h2"):
                    break
                parts.append(item.get_text(" "))
            if "".join(parts).strip():
                return " ".join(parts)


def read(meme, limit):
    """What the page says: the real title, the meaning and how it is used."""
    out = {"title": meme["title"], "url": meme["url"]}
    kind = re.search(r"/memes/(people|events|sites|cultures|subcultures)/", meme["url"])
    if kind:
        out["page_about"] = {"people": "a person or group", "events": "an event", "sites": "a site"}.get(kind[1], "a show, game or community")
    if "/sensitive/" in meme["url"]:
        out["sensitive"] = True
    try:
        page = BeautifulSoup(fetch(meme["url"]), "html.parser")
    except Problem as problem:
        return out | {"problem": str(problem)}
    title = page.find("meta", property="og:title")
    if title and title.get("content"):
        out["title"] = re.sub(r"\s*\|\s*Know Your Meme$", "", title["content"])
    if meme["site"] == "knowyourmeme":
        about, use = section(page, "about", "overview"), None
        origin = section(page, "origin", "background", "history")
    else:                                                                       # tells the story first, the use further down
        body = page.select_one(".blog-details__main .text, div.text") or page
        about = " ".join(p.get_text(" ") for p in body.find_all("p")[:3])
        use, origin = section(page, "gramática", "sintaxe"), None
    if not about:
        return out | {"problem": "the page has no text about the meme"}
    out["about"] = tidy(about, limit)
    if use:
        out["use"] = tidy(use, limit)
    if origin and limit > 1000:
        out["origin"] = tidy(origin, limit)
    return out


def guess(name):
    """A page missing from the list: Know Your Meme leaves out the ones it has not confirmed yet."""
    plain = unicodedata.normalize("NFKD", name.lower().replace("'", "").replace("’", ""))
    slug = "-".join(re.findall(r"[a-z0-9]+", "".join(c for c in plain if not unicodedata.combining(c))))
    for folder in ("", "people/", "subcultures/"):
        url = f"https://knowyourmeme.com/memes/{folder}{slug}"
        try:
            fetch(url)
            return {"site": "knowyourmeme", "title": name, "url": url, "words": set(words(name))}
        except Problem:
            continue


def check(names, full):
    memes, problems = load()
    count = Counter(w for meme in memes for w in meme["words"])
    weight = lambda w: math.log(len(memes) / (1 + count[w])) + 1
    limit = 3000 if full else 600

    def one(name):
        ranked = [pair for pair in rank(name, memes, weight) if pair[0] >= 0.3]
        whole = lambda meme: set(words(name)) <= meme["words"] or "".join(words(name)) == meme["title"].replace(" ", "")
        best = []
        for site in LISTS:                                                      # up to two pages of each site are read
            mine = [pair for pair in ranked if pair[1]["site"] == site and pair[0] >= 0.45 and (whole(pair[1]) or "/sensitive/" not in pair[1]["url"])]
            best += [pair for pair in mine[:2] if pair[0] >= mine[0][0] - 0.15]
        best.sort(key=lambda pair: -pair[0])
        if not any(whole(meme) for _, meme in best):
            extra = guess(name)
            best = [(1, extra)] * bool(extra) + best
        best.sort(key=lambda pair: not whole(pair[1]))                          # pages with every word of the name first
        answer = {"name": name, "match": "none" if not best else "strong" if whole(best[0][1]) else "weak"}
        if best:
            answer["pages"] = [read(meme, limit) for _, meme in best[:3]]
        seen = {meme["url"] for _, meme in best[:3]}
        others = [meme["title"] for _, meme in ranked if meme["url"] not in seen and "/sensitive/" not in meme["url"]][:5]
        if others:
            answer["similar"] = others
        return answer

    with ThreadPoolExecutor(4) as pool:
        return {"memes": list(pool.map(one, names))} | ({"problems": problems} if problems else {})


def ideas(queries, limit):
    memes, problems = load()
    count = Counter(w for meme in memes for w in meme["words"])
    weight = lambda w: math.log(len(memes) / (1 + count[w])) + 1

    def one(query):
        asked, out = set(words(query)), {"words": query}
        for site in LISTS:
            out[site] = [m["title"] for _, m in rank(query, [m for m in memes if m["site"] == site], weight) if asked <= m["words"]][:limit]
        try:                                                                    # titles written by users, blank pictures to caption
            page = BeautifulSoup(fetch(f"https://imgflip.com/memesearch?q={quote_plus(query)}"), "html.parser")
            titles = [a.get_text(" ", strip=True) for a in page.select("h3.mt-title a")]
            out["imgflip"] = list(dict.fromkeys(t for t in titles if t))[:limit]
        except Problem as problem:
            problems.append(str(problem))
        return out

    with ThreadPoolExecutor(3) as pool:
        return {"ideas": list(pool.map(one, queries))} | ({"problems": problems} if problems else {})


def sibling(name, script, given):
    """Another skill's script: the path given, or the folder beside this skill."""
    found = [Path(given)] if given else sorted(Path(__file__).resolve().parents[2].glob(f"*{name}/scripts/{script}"), reverse=True)
    if not found or not found[0].is_file():
        raise Problem(f"{script} not found. Install the {name} skill beside this one, or give its path")
    return found[0]


def call(script, *args):
    done = subprocess.run(["uv", "run", str(script), *map(str, args)], capture_output=True, text=True, encoding="utf-8", timeout=180)
    if done.returncode:
        raise Problem((done.stderr.strip().splitlines() or ["failed"])[-1])
    return json.loads(done.stdout)


def is_green(picture):
    """True when most of the outer edge is one strong green: a cutout background."""
    small = picture.convert("RGB").resize((32, 18))
    edge = [small.getpixel((x, y)) for x in range(32) for y in range(18) if y in (2, 3, 14, 15) or x in (8, 23)]
    return sum(g > 90 and g > 1.5 * r and g > 1.4 * b for r, g, b in edge) > 0.55 * len(edge)


def clips(name, out, limit, longest, youtube, gifs):
    youtube, gifs = sibling("fetch-youtube-content", "yt.py", youtube), sibling("fetch-gif", "gif.py", gifs)
    problems, folder = [], Path(tempfile.mkdtemp(prefix="fetch-meme-"))

    def attempt(work, *args):
        try:
            return work(*args)
        except (Problem, OSError, ValueError, subprocess.TimeoutExpired) as problem:
            problems.append(str(problem).removeprefix("error: "))

    def look(video):
        """The three stills YouTube takes along each video, side by side, without its black bars."""
        stills = []
        try:                                                                    # YouTube makes this cover only from 720p up
            video["hd"] = web.head(f"https://i.ytimg.com/vi/{video['id']}/maxresdefault.jpg", timeout=20).ok
        except requests.RequestException:
            pass
        for n in (1, 2, 3):
            try:
                answer = web.get(f"https://i.ytimg.com/vi/{video['id']}/hq{n}.jpg", timeout=20)
                if answer.ok:
                    stills.append(Image.open(io.BytesIO(answer.content)).convert("RGB").crop((0, 45, 480, 315)).resize((213, 120)))
            except (requests.RequestException, OSError):
                pass
        return stills

    with ThreadPoolExecutor(4) as pool:
        asked = [pool.submit(attempt, call, youtube, "search", f"{name} {more}", "--type", "both", "--limit", 15) for more in ("green screen", "meme")]
        gif_sheet = folder / "gifs.jpg"
        gif_job = pool.submit(attempt, call, gifs, "search", *name.split(), "--site", "giphy", "tenor", "--limit", 6, "--sheet", gif_sheet)
        rows = [[v for v in (job.result() or {}).get("videos", []) if 0 < (v.get("duration") or 0) <= longest] for job in asked]
        videos, seen = [], set()
        for pair in range(15):                                                  # one of each search in turn
            for row in rows:
                if pair < len(row) and row[pair]["id"] not in seen and len(videos) < limit:
                    seen.add(row[pair]["id"])
                    videos.append(row[pair])
        looks = list(pool.map(look, videos))
        found = gif_job.result() or []
    if not videos and not found:
        raise Problem("; ".join(problems) or f"no clip found for {name}. Try another name")

    font, cell, plain = ImageFont.load_default(14), (670, 150), lambda t: unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    gif_picture = Image.open(gif_sheet).convert("RGB") if gif_sheet.exists() else None
    top = 26 + -(-len(videos) // 2) * cell[1]
    sheet = Image.new("RGB", (max(cell[0] * 2, gif_picture.width if gif_picture else 0), top + (26 + gif_picture.height if gif_picture else 0)), "white")
    pen = ImageDraw.Draw(sheet)
    pen.text((6, 5), plain(f"VIDEOS: {name}"), "black", font=font)
    for number, (video, stills) in enumerate(zip(videos, looks)):
        x, y = number % 2 * cell[0], 26 + number // 2 * cell[1]
        video["green_screen"] = (False, "part of it", True, True)[sum(map(is_green, stills))]
        for place, still in enumerate(stills):
            sheet.paste(still, (x + 6 + place * 217, y))
        pen.text((x + 6, y + 123), plain(f"video {number + 1}. {video['duration']} s{', HD' if video.get('hd') else ''}, {video['title']}")[:88] + ("" if stills else " (no preview)"), "black", font=font)
    if gif_picture:
        pen.text((6, top + 5), "GIFS", "black", font=font)
        sheet.paste(gif_picture, (0, top + 26))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)
    keep = ("title", "url", "channel", "duration", "views", "hd", "green_screen")
    return {"sheet": str(out), "videos": [{"number": n} | {k: v[k] for k in keep if v.get(k) is not None} for n, v in enumerate(videos, 1)],
            "gifs": [{k: g[k] for k in ("number", "id", "title", "seconds", "size", "transparent") if k in g} for g in found]} | ({"problems": problems} if problems else {})


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    c = commands.add_parser("check", help="what each meme is and how people use it")
    c.add_argument("names", nargs="+")
    c.add_argument("--full", action="store_true", help="longer texts, with the origin")
    c = commands.add_parser("ideas", help="names of memes that contain those words")
    c.add_argument("words", nargs="+")
    c.add_argument("--limit", type=int, default=15)
    c = commands.add_parser("clips", help="videos and GIFs of one meme, with a picture of all of them")
    c.add_argument("name")
    c.add_argument("--out", type=Path, required=True, help="the picture, .jpg or .png")
    c.add_argument("--limit", type=int, default=10, help="how many videos")
    c.add_argument("--max-seconds", type=int, default=60, help="leave out longer videos")
    c.add_argument("--youtube", help="path of yt.py, if it is not beside this skill")
    c.add_argument("--gif", help="path of gif.py, if it is not beside this skill")
    a = parser.parse_args()
    if a.command == "clips":
        if a.out.suffix.lower() not in (".jpg", ".jpeg", ".png"):
            raise Problem("--out must end in .jpg or .png")
        if not words(a.name):
            raise Problem("the name is empty")
        return print(json.dumps(clips(a.name, a.out, a.limit, a.max_seconds, a.youtube, a.gif), ensure_ascii=False, indent=1))
    asked = a.names if a.command == "check" else a.words
    if not all(words(x) for x in asked):
        raise Problem("a name is empty. Put each one in quotes")
    print(json.dumps(check(asked, a.full) if a.command == "check" else ideas(asked, a.limit), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    try:
        main()
    except Problem as problem:
        sys.exit(f"error: {problem}")
