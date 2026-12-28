# /// script
# requires-python = ">=3.12"
# dependencies = ["requests", "pillow", "yt-dlp"]
# ///
"""Find and download GIFs from GIPHY, Tenor, Wikimedia Commons and GifCities, by reading their web pages. No API key.

  gif.py search   WORDS [--site giphy tenor commons gifcities] [--stickers] [--limit 8] [--sheet sheet.jpg]
  gif.py info     GIF
  gif.py frames   GIF --out sheet.jpg [--count 12]
  gif.py download GIF --out DIR [--name NAME] [--format mp4|gif]

GIF is an id from a search, such as giphy:75ZaxapnyMp2w, or a link to the GIF's page.
JSON goes to stdout, problems to stderr (exit 1). --limit is per site.
Any command takes --cookies-from-browser BROWSER, only with the user's permission. Cookies are never used without it.
"""
import argparse, base64, hashlib, html, io, json, re, sys, tempfile, textwrap, threading, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import requests
from PIL import Image, ImageDraw, ImageFont, ImageSequence

NOT_CLEARED = "not cleared. The site allows personal, non-commercial use only, and the clip may belong to a film, show or person"
web = requests.Session()
web.headers["User-Agent"] = "Mozilla/5.0 (compatible; fetch-gif/1.0)"


class Problem(Exception):
    pass


patience = 65                                                           # seconds to wait when a site asks for it
CACHE = Path(tempfile.gettempdir()) / "fetch-gif"
wikimedia = threading.Semaphore(2)                                      # it limits those who ask for many files at once


def ask(url, **options):
    """One request. Short failures are tried again: they are common, and usually pass."""
    host = urlparse(url).netloc
    for pause in (1, 3, None):
        try:
            if host.endswith("wikimedia.org"):
                with wikimedia:
                    answer = web.get(url, timeout=(8, 25), **options)
            else:
                answer = web.get(url, timeout=(8, 25), **options)
        except requests.RequestException as error:
            if pause is None:
                raise Problem(f"could not reach {host}: {type(error).__name__}")
            time.sleep(pause)
            continue
        if answer.status_code == 429 and pause:                         # the site may say when to come back
            wait = answer.headers.get("Retry-After", "")
            pause = int(wait) + 1 if wait.isdigit() else pause
            if pause > patience:
                return answer
        elif answer.status_code < 500 or pause is None:
            return answer
        if pause is None:
            return answer
        time.sleep(pause)


def get(url, **options):
    answer = ask(url, **options)
    host = urlparse(url).netloc
    if answer.status_code in (404, 410):
        raise Problem(f"nothing at {url}: removed, private, or a wrong id")
    if answer.status_code == 429 and (wait := answer.headers.get("Retry-After", "")).isdigit():
        raise Problem(f"{host} limits how often it can be asked, and is free again in {wait} seconds")
    if answer.status_code in (401, 403, 429):
        raise Problem(f"{host} refused the request ({answer.status_code}). Use another site, wait some minutes, or see Cookies in the skill")
    if not answer.ok:
        raise Problem(f"{host} answered {answer.status_code}")
    return answer


def use_cookies(browser):
    """Only the cookies of the sites this script reads."""
    from yt_dlp.cookies import extract_cookies_from_browser
    try:
        jar = extract_cookies_from_browser(browser)
    except Exception as error:
        raise Problem(f"could not read the cookies of {browser}: {str(error).splitlines()[0] if str(error) else type(error).__name__}")
    count = 0
    for cookie in jar:
        if re.search(r"(^|\.)(giphy\.com|tenor\.com)$", cookie.domain):
            web.cookies.set_cookie(cookie)
            count += 1
    if not count:
        print(f"warning: {browser} has no GIPHY or Tenor cookies. Open the site there once", file=sys.stderr)


def remember(item, key=None):
    """Keep what a search found for a day, so that frames and download need no second visit."""
    try:
        CACHE.mkdir(exist_ok=True)
        (CACHE / (hashlib.sha1((key or item["id"]).encode()).hexdigest() + ".json")).write_text(json.dumps(item), encoding="utf-8")
    except OSError:
        pass
    return item


def recall(key, seconds=86400):
    file = CACHE / (hashlib.sha1(key.encode()).hexdigest() + ".json")
    try:
        return json.loads(file.read_text(encoding="utf-8")) if time.time() - file.stat().st_mtime < seconds else None
    except (OSError, ValueError):
        return None


def changed(site):
    return Problem(f"the {site} page has a new layout, so this script can't read it. Use another site and tell the user")


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value or "")).split())


def slug(words):
    """Words as the sites write them in an address: mind-blown."""
    return quote("-".join(re.sub(r"[\s/\\?#%&]+", " ", words).split()), safe="")


# ---------- GIPHY ----------

def giphy_read(page):
    """The GIFs described in a page's own data, in order."""
    parts = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', page, re.S)
    data = "".join(json.loads(f'"{part}"') for part in parts)
    if not data:
        raise changed("GIPHY")
    found = {}
    for start in re.finditer(r'\{"type":"(?:gif|sticker|text)","id":"', data):
        try:
            item = json.JSONDecoder().raw_decode(data, start.start())[0]
        except ValueError:
            continue
        if isinstance(item.get("images"), dict):
            found.setdefault(item["id"], item)
    return list(found.values()), data


def giphy_item(item):
    images, sticker = item["images"], item["type"] != "gif"
    files = {}
    for kind, key in (("gif", "url"), ("mp4", "mp4")):
        # "source" is the upload itself, at times larger than "original".
        options = [i for name in ("original", "original_mp4", "hd", "source") if (i := images.get(name) or {}).get(key)]
        if options:
            best = max(options, key=lambda i: int(i.get("width") or 0))
            files[kind] = {"url": best[key], "width": int(best.get("width") or 0), "height": int(best.get("height") or 0)}
    small = next((i["url"] for name in ("fixed_height_small", "fixed_height", "original") if (i := images.get(name) or {}).get("url")), None)
    user = item.get("user") or {}
    return {"id": f"giphy:{item['id']}", "title": item.get("title") or "", "about": item.get("alt_text") or "", "tags": item.get("tags") or [],
            "transparent": sticker, "page": item["url"], "author": user.get("display_name") or item.get("username") or "",
            "from": item.get("source_post_url") or item.get("source") or "", "license": NOT_CLEARED, "files": files, "small": small}


def giphy_search(words, stickers):
    while len(words) > 40 and " " in words:                             # GIPHY has no page for long searches
        words = words.rsplit(" ", 1)[0]
    found, data = giphy_read(get(f"https://giphy.com/search/{slug(words + ' stickers' * stickers)}").text)
    if not found and "initialGifs" not in data:
        raise changed("GIPHY")
    return [giphy_item(i) for i in found if (i["type"] != "gif") == stickers]


def giphy_one(key):
    for item in giphy_read(get(f"https://giphy.com/gifs/{key}").text)[0]:
        if item["id"] == key:
            return giphy_item(item)
    raise changed("GIPHY")


# ---------- Tenor ----------

def tenor_read(page):
    store = re.search(r'<script id="store-cache"[^>]*>(.*?)</script>', page, re.S)
    if not store:
        raise changed("Tenor")
    try:
        return json.loads(store[1])
    except ValueError:
        return json.loads(base64.b64decode(store[1]))


def tenor_item(item):
    media, sticker = item["media_formats"], "sticker" in (item.get("flags") or [])
    files = {}
    for kind, names in (("mp4", ["mp4"]), ("gif", ["gif_transparent", "gif"] if sticker else ["mediumgif", "gif"])):
        if best := next((media[n] for n in names if n in media), None):
            files[kind] = {"url": best["url"], "width": best["dims"][0], "height": best["dims"][1]}
    seconds = (media.get("mp4") or media.get("gif") or {}).get("duration")
    return {"id": f"tenor:{post if (post := str((item.get('legacy_info') or {}).get('post_id') or 0)) != '0' else item['id']}", "title": item.get("h1_title") or item.get("title") or "",
            "about": item.get("content_description") or "", "tags": item.get("tags") or [], "transparent": sticker, "seconds": seconds,
            "page": item["itemurl"], "author": (item.get("user") or {}).get("username") or "", "from": "", "license": NOT_CLEARED,
            "files": files, "small": next((media[n]["url"] for n in (["tinygif_transparent"] * sticker + ["tinygif", "gif"]) if n in media), None)}


def tenor_search(words, stickers):
    store = tenor_read(get(f"https://tenor.com/search/{slug(words)}-{'stickers' if stickers else 'gifs'}").text)
    try:
        return [tenor_item(i) for part in store["universal"]["search"].values() for i in part["results"]
                if stickers or "static" not in (i.get("flags") or [])]
    except (KeyError, TypeError, AttributeError):
        raise changed("Tenor")


def tenor_one(key):
    page = get(key if key.startswith("http") else f"https://tenor.com/view/gif-{key}").text
    try:
        return tenor_item(next(iter(tenor_read(page)["gifs"]["byId"].values()))["results"][0])
    except (KeyError, TypeError, StopIteration, IndexError):
        raise Problem(f"Tenor has no GIF at {key}")


# ---------- Wikimedia Commons ----------

def commons_ask(**query):
    for wait in ((3, 6, 12, 0) if patience > 10 else (1, 0)):
        answer = get("https://commons.wikimedia.org/w/api.php", params={
            "action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 250, **query}).json()
        if "busy" not in answer.get("error", {}).get("code", ""):
            break
        time.sleep(wait)                                                # its search is often overloaded for a moment
    if "error" in answer:
        raise Problem(f"Commons search failed, this is not an empty result. Try again in a minute with --site commons. It said: {answer['error'].get('info', '')}")
    items = []
    for page in sorted(answer.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        if "imageinfo" not in page:
            continue
        info = page["imageinfo"][0]
        meta = {key: text(str(value["value"])) for key, value in info.get("extmetadata", {}).items()}
        licence = " ".join(filter(None, [meta.get("LicenseShortName", "see the page"), meta.get("LicenseUrl")]))
        kind = info["mime"].split("/")[-1]
        items.append({"id": f"commons:{page['title']}", "title": page["title"].removeprefix("File:"), "about": meta.get("ImageDescription", "")[:300], "tags": [],
                      "transparent": None, "seconds": round(info.get("duration") or 0, 2), "page": info["descriptionurl"], "author": meta.get("Artist", "")[:200],
                      "from": "", "license": licence, "files": {kind: {"url": info["url"], "width": info["width"], "height": info["height"]}},
                      "small": info.get("thumburl") or info["url"],                  # Wikimedia refuses many full files, and allows this width
                      "megabytes": round(info["size"] / 1e6, 1)})
    return items


def commons_search(words, stickers):
    found = commons_ask(generator="search", gsrnamespace=6, gsrsearch=f"{words} filemime:image/gif", gsrlimit=50)
    return [i for i in found if i["seconds"]]                           # the others are still pictures


def commons_one(key):
    key = key if ":" in key else f"File:{key}"
    found = commons_ask(titles=key)
    if not found:
        raise Problem(f"Commons has no {key}")
    return found[0]


# ---------- GifCities ----------

def gifcities_item(key, page="", width=0, height=0):
    url = f"https://blob.gifcities.org/gifcities/{key}.gif"
    name = unquote(urlparse(page).path.rstrip("/").split("/")[-1])
    return {"id": f"gifcities:{key}", "title": name, "about": "", "tags": [], "transparent": None, "page": page or url, "author": "", "from": page,
            "license": "unknown. An old GeoCities page, kept by the Internet Archive", "files": {"gif": {"url": url, "width": width, "height": height}}, "small": url}


def gifcities_search(words, stickers):
    page = get("https://gifcities.org/search", params={"q": words, "offset": 0, "page_size": 200}).text
    if 'id="results"' not in page:
        raise changed("GifCities")
    found = re.findall(r'<a href="(https://web\.archive[^"]+)"[^>]*>\s*<img width="(\d+)" height="(\d+)" src="[^"]*/gifcities/(\w+)\.gif"', page)
    return [gifcities_item(key, html.unescape(link), int(w), int(h)) for link, w, h, key in found]


SITES = {"giphy": (giphy_search, giphy_one), "tenor": (tenor_search, tenor_one),
         "commons": (commons_search, commons_one), "gifcities": (gifcities_search, gifcities_item)}


def find(gif):
    """One GIF, from an id or a link."""
    if item := recall(gif):
        return item
    site, _, key = gif.partition(":")
    if site in SITES and key:
        return SITES[site][1](key)
    link = urlparse(gif if "://" in gif else f"https://{gif}")
    host, path = re.sub(r"^www\.", "", link.netloc.lower()), unquote(link.path)
    if host in ("gph.is", "bit.ly"):                                    # short links
        moved = urlparse(get(link.geturl()).url)
        if moved.netloc.endswith("giphy.com"):
            return find(moved.geturl())
    if host.endswith("giphy.com"):
        if (key := re.search(r"/media/(?:v1\.[^/]+/)?(\w+)", path) or re.search(r"^/(?:gifs|stickers|embed|clips)/(?:[^/]*-)?(\w+)(?:/|$)", path)
                or (host == "i.giphy.com" and re.search(r"^/(\w+)\.\w+$", path))):
            return giphy_one(key[1])
    if host == "tenor.com" and not re.search(r"/search/|/users/", path):
        return tenor_one(link.geturl())
    if host.endswith(".tenor.com") and (key := re.search(r"/([\w-]{11})AAA\w{2}/", path)):   # the file's name holds the id
        return tenor_one(str(int.from_bytes(base64.urlsafe_b64decode(key[1] + "="), "big")))
    if re.search(r"(^|\.)(wikimedia|wikipedia)\.org$", host):
        if name := re.search(r"/(?:[^/:]+):([^/]+\.\w+)$", path + unquote(link.fragment)):
            return commons_one("File:" + name[1])
        if name := re.search(r"^/wikipedia/commons/(?:thumb/)?\w/\w\w/([^/]+)", path):
            return commons_one("File:" + name[1])
    if host.endswith("gifcities.org") and (key := re.search(r"/(\w{32})(?:\.gif)?$", path)):
        return gifcities_item(key[1])
    raise Problem(f"can't read {gif or 'an empty link'}. Give an id from a search, or the link of one GIF on GIPHY, Tenor, Commons or GifCities")


# ---------- pictures ----------

def moments(url, count):
    """`count` frames spread over a GIF, as (seconds, picture), and its length."""
    picture, at, times = Image.open(io.BytesIO(get(url).content)), 0, []
    for frame in ImageSequence.Iterator(picture):
        times.append(at)
        at += (frame.info.get("duration") or 100) / 1000
    count = min(count, 60)
    chosen = sorted({round(i * (len(times) - 1) / max(1, count - 1)) for i in range(count)})
    frames = []
    for number, frame in enumerate(ImageSequence.Iterator(picture)):
        if number in chosen:
            frame = frame.convert("RGBA")
            frames.append((times[number], Image.alpha_composite(Image.new("RGBA", frame.size, "#bbbbbb"), frame).convert("RGB")))
    return frames, at


def picture_path(value):
    path = Path(value)
    return path if path.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else Path(f"{path}.jpg")


def positive(value):
    if not value.isdigit() or not int(value):
        raise argparse.ArgumentTypeError("give a number from 1 up")
    return int(value)


def draw(cells, columns, path, still=False):
    """cells: (caption, pictures). Each picture gets a 150x110 box."""
    plain = lambda s: unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()   # the built-in font has no accents
    font, size = ImageFont.load_default(13), (150, 110)
    wide = max(len(pictures) for _, pictures in cells) * size[0] + 10
    tall = size[1] + 42
    sheet = Image.new("RGB", (columns * wide, -(-len(cells) // columns) * tall), "white")
    pen = ImageDraw.Draw(sheet)
    for number, (caption, pictures) in enumerate(cells):
        x, y = number % columns * wide, number // columns * tall
        for place, picture in enumerate(pictures):
            scale = min((size[0] - 4) / picture.width, size[1] / picture.height)
            picture = picture.resize((max(1, int(picture.width * scale)), max(1, int(picture.height * scale))))
            sheet.paste(picture, (x + place * size[0] + 4, y + 4))
        for row, line in enumerate(textwrap.wrap(plain(caption) + (" (no preview, the site refused it)" if still and not pictures else " (still picture)" if still and len(pictures) == 1 and "MB)" not in caption else ""), wide // 7)[:2]):
            pen.text((x + 4, y + size[1] + 7 + row * 15), line, "black", font=font)
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(path, quality=88)


# ---------- commands ----------

def shown(item):
    return {key: value for key, value in item.items() if key != "small" and value not in ("", [], None)}


def search(args):
    words, results, problems = " ".join(args.words), [], []
    if not slug(words):
        raise Problem("give at least one word to search for")
    sites = args.site or (["giphy", "tenor"] if args.stickers else ["giphy", "tenor", "commons"])
    if args.stickers and not set(sites) <= {"giphy", "tenor"}:
        raise Problem("only GIPHY and Tenor have stickers")

    global patience
    patience = 65 if len(sites) == 1 else 4                             # don't hold back the sites that answered

    def one(site):
        try:
            key = f"search {site} {args.stickers} {words.lower()}"
            found = recall(key, 3600)
            if found is None:
                found = SITES[site][0](words, args.stickers)
                remember(found, key)
            return found[:args.limit]
        except Problem as problem:
            problems.append(str(problem))
            return []
    with ThreadPoolExecutor(12) as pool:
        for found in pool.map(one, sites):
            results += found
        for number, item in enumerate(results, 1):
            remember(item)
            item["number"] = number
        if args.sheet and results:
            def pictures(item):
                try:
                    return [p for _, p in moments(item["small"], 3)[0]]
                except (Problem, OSError, ValueError):
                    return []
            cells = [(f"{i['number']}. " + (f"({i['megabytes']:.0f} MB) " if i.get("megabytes", 0) >= 3 else "") + f"{i['id'].split(':')[0]}: {i['title'] or i['about']}", p) for i, p in zip(results, pool.map(pictures, results))]
            draw(cells, 3, args.sheet, still=True)
    for problem in problems:
        print(f"warning: {problem}", file=sys.stderr)
    if not results and problems:
        raise Problem("no site could be read")
    keep = ("number", "id", "title", "about", "seconds", "megabytes", "transparent", "author", "license")
    print(json.dumps([{k: i[k] for k in keep if i.get(k) not in ("", None, False)} | {"license": i["license"].split(". ")[0]} |
                      {"size": next((f"{f['width']}x{f['height']}" for f in i["files"].values()), "")} for i in results], ensure_ascii=False, indent=1))


def frames(args):
    item = find(args.gif)
    pictures, seconds = moments(item["small"], args.count)
    if len(pictures) == 1 and item["id"].startswith("commons:"):        # the small version of a big file does not move
        pictures, seconds = moments(item["files"]["gif"]["url"], args.count)
    draw([(f"{at:.2f} s", [picture]) for at, picture in pictures], 6, args.out)
    print(json.dumps({"sheet": str(args.out), "seconds": round(seconds, 2)}))


def download(args):
    item = find(args.gif)
    files = item["files"]
    if not files.keys() & {"gif", "mp4"}:
        raise Problem(f"{item['id']} is not a GIF: it is {', '.join(files) or 'empty'}")
    # An MP4 has more colours, but no transparency.
    kind = args.format or ("gif" if item["transparent"] or "mp4" not in files else "mp4")
    if kind not in files:
        raise Problem(f"{item['id']} has only: {', '.join(files)}")
    note = {}
    try:
        data = get(files[kind]["url"]).content
    except Problem:
        # Wikimedia refuses full files for a while after many requests, but still gives its standard smaller sizes.
        data = None
        for width in (960, 500, 250):
            if "/250px-" in (item["small"] or "") and width < files[kind]["width"]:
                try:
                    data = get(item["small"].replace("/250px-", f"/{width}px-")).content
                    height = round(files[kind]["height"] * width / files[kind]["width"])
                    note = {"note": f"smaller copy: the site refused the full {files[kind]['width']}x{files[kind]['height']} file for now"}
                    files[kind] = {**files[kind], "width": width, "height": height}
                    break
                except Problem:
                    continue
        if data is None:
            raise
    if not (data[:4] == b"GIF8" if kind == "gif" else data[4:8] == b"ftyp" if kind == "mp4" else data):
        raise Problem(f"the site did not send a real {kind} file")
    name = re.sub(r"\.(gif|mp4)$", "", re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", args.name or ""), flags=re.I).strip(" .-") or re.sub(r"[^\w-]+", "-", re.sub(r"\.\w+$", "", item["id"].replace("File:", ""))).strip("-")
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"{name}.{kind}"
    path.write_bytes(data)
    if kind == "gif":                                                   # look, because the sites don't always say
        picture = Image.open(io.BytesIO(data))
        middle = getattr(picture, "n_frames", 1) // 2
        picture.seek(middle)
        files[kind]["width"], files[kind]["height"] = picture.size
        item["transparent"] = picture.convert("RGBA").getchannel("A").getextrema()[0] == 0
    else:                                                                # MP4 sizes are even, and the sites give the size before that
        files[kind]["width"], files[kind]["height"] = files[kind]["width"] // 2 * 2, files[kind]["height"] // 2 * 2
        item["transparent"] = False
    record = {"file": path.name, **{k: item.get(k, "") for k in ("id", "title", "page", "author", "from", "license")}, "transparent": item["transparent"], **note}
    (args.out / f"{name}.source.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({**record, "file": str(path), "width": files[kind]["width"], "height": files[kind]["height"]},
                     ensure_ascii=False, indent=1))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("search")
    p.add_argument("words", nargs="+")
    p.add_argument("--site", nargs="+", choices=SITES, help="default: giphy tenor commons")
    p.add_argument("--stickers", action="store_true", help="only GIFs with a transparent background")
    p.add_argument("--limit", type=positive, default=8, help="results of each site (default 8, at most about 25 to 50)")
    p.add_argument("--sheet", type=picture_path, help="also draw the results here: first, middle and last frame of each")
    p.set_defaults(run=search)
    p = commands.add_parser("info")
    p.add_argument("gif")
    p.set_defaults(run=lambda args: print(json.dumps(shown(find(args.gif)), ensure_ascii=False, indent=1)))
    p = commands.add_parser("frames")
    p.add_argument("gif")
    p.add_argument("--out", type=picture_path, required=True)
    p.add_argument("--count", type=positive, default=12, help="at most 60")
    p.set_defaults(run=frames)
    p = commands.add_parser("download")
    p.add_argument("gif")
    p.add_argument("--out", type=Path, required=True, help="folder")
    p.add_argument("--name")
    p.add_argument("--format", choices=["mp4", "gif"], help="default: mp4, or gif when it is transparent or there is no mp4")
    p.set_defaults(run=download)
    for p in commands.choices.values():
        p.add_argument("--cookies-from-browser", metavar="BROWSER", help="firefox, chrome, edge, brave... Ask the user first")
    args = parser.parse_args()
    try:
        if args.cookies_from_browser:
            use_cookies(args.cookies_from_browser)
        args.run(args)
    except Problem as problem:
        sys.exit(f"error: {problem}")
    except OSError as error:                                            # a folder, a file name, a broken picture
        sys.exit(f"error: {error}")


if __name__ == "__main__":
    main()
