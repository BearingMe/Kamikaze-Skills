# /// script
# requires-python = ">=3.12"
# dependencies = ["requests", "pillow"]
# ///
"""Find and download photos from Pixabay, Openverse, Wikimedia Commons and Bing Images, and keep track of their rights.

  photo.py search   "coffee cup" ["server room" ...] --sheet sheet.jpg [--shape wide|tall|square] [--limit 8] [--site ...] [--commercial]
  photo.py download PHOTO[,BACKUP,...] [PHOTO ...] --out DIR [--name NAME ...] [--width 1920]
  photo.py preview  FILE --page LINK --out DIR [--days 30]      a watermarked preview the user downloaded by hand
  photo.py report   DIR                                         rights and credits of every photo in a folder

PHOTO is an id from a search, such as commons:56608969, or the link of its page on one of the first three sites.
Keys come from the environment: PIXABAY_API_KEY, and OPENVERSE_CLIENT_ID with OPENVERSE_CLIENT_SECRET.
FETCH_CONTACT, a web address or email sent to Commons, raises its limit from 10 to 200 requests a minute.
JSON goes to stdout, problems to stderr (exit 1). --limit is per search.
"""
import argparse, hashlib, html, io, json, os, re, sys, tempfile, time, uuid
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import unquote, urlparse

import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

CACHE = Path(tempfile.gettempdir()) / "fetch-stock-photo"
DAY = 24 * 3600
FREE, NC, UNKNOWN = "free to publish", "non-commercial only", "unknown, read its page"
PREVIEW, NOT_CLEARED = "preview, never publish", "not cleared, private drafts only"
PREVIEW_DAYS = {"gettyimages.com": 30, "stock.adobe.com": 90}
# Sites that sell photos and show watermarked previews. 30 days unless their license is known to give more.
AGENCIES = re.compile(r"(?:^|\.)(gettyimages|istockphoto|shutterstock|stock\.adobe|dreamstime|alamy|depositphotos|123rf|bigstockphoto|agefotostock|"
                      r"vecteezy|canstockphoto|stocksy|superstock|picfair|eyeem|masterfile|featurepics|pond5|envato|freepik|magnific)\.")
patience = 60                                                           # longest wait for a busy site, in seconds
web = requests.Session()
for kind in ("https://", "http://"):
    web.mount(kind, requests.adapters.HTTPAdapter(pool_connections=32, pool_maxsize=32))
web.headers["User-Agent"] = "Mozilla/5.0 (compatible; fetch-stock-photo/2.0)"


class Problem(Exception):
    pass


def warn(message):
    print(f"warning: {message}", file=sys.stderr)


def get(url, method="GET", tries=(1, 3, None), **options):
    """One request. Tries again when the site is busy. Never prints the address, which may hold a key."""
    host, last = urlparse(url).netloc, ""
    resting = CACHE / "resting" / re.sub(r"[^\w.-]", "_", host)
    try:
        if patience < 60 and time.time() < float(resting.read_text()):   # it told an earlier run to wait
            raise Problem(f"{host} asked for a pause")
    except (OSError, ValueError):
        pass
    for pause in tries:
        try:
            answer = web.request(method, url, timeout=(5, 25 if patience == 60 else 6), stream=True, **options)
            with answer:
                if answer.ok:
                    parts, size, started = [], 0, time.time()
                    for part in answer.iter_content(1 << 16):
                        parts.append(part)
                        size += len(part)
                        if size > 60_000_000 or time.time() - started > 40:
                            raise Problem(f"{host} sends a file that is too big or too slow")
                    answer._content = b"".join(parts)
                    return answer
            last, rest = f"answered {answer.status_code}", answer.headers.get("Retry-After", "")
            if answer.status_code in (404, 410):
                raise Problem(f"{host} no longer has it")
            if answer.status_code in (400, 401, 403):
                break
            if answer.status_code == 429:
                rest = int(rest) if rest.isdigit() else 0
                if "openverse" in host or rest and "wikimedia" in host:
                    save(resting, str(time.time() + (rest or 3600)).encode())
                if not rest or rest > patience:
                    last = "says the limit of requests is reached"
                    break
                pause = pause and rest + 1
                if pause:
                    warn(f"{host} is busy with too many requests. Waiting {pause} s")
        except requests.RequestException as error:
            last = f"could not be reached ({type(error).__name__})"
        if pause:
            time.sleep(pause)
    raise Problem(f"{host} {last}")


def cached(key, make):
    """The saved answer if it is less than a day old. Pixabay's rules ask for this, and Openverse counts searches."""
    path = CACHE / (hashlib.sha256(json.dumps(key).encode()).hexdigest()[:24] + ".json")
    try:
        if time.time() - path.stat().st_mtime < DAY:
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    value = make()
    save(path, json.dumps(value).encode())
    return value


def save(path, data):
    """Whole or not at all: a stopped run never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{uuid.uuid4().hex[:8]}.part")
    part.write_bytes(data)
    for pause in (.1, .5, 1, None):                                     # Windows refuses while another program reads the file
        try:
            return part.replace(path)
        except PermissionError:
            if pause is None:
                part.unlink(missing_ok=True)
                raise Problem(f"{path} is open in another program")
            time.sleep(pause)


def text(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value or "")).split())


# ---------- the sites. Each has a search and a lookup by id ----------

def pixabay_ask(**query):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        raise Problem("Pixabay needs PIXABAY_API_KEY. The user gets it free at https://pixabay.com/api/docs/")
    answer = cached(["pixabay", query], lambda: get("https://pixabay.com/api/", params={"key": key, "safesearch": "true", **query}).json())
    items = []
    for hit in answer["hits"]:
        # fullHDURL and imageURL exist only for approved accounts.
        url = hit.get("imageURL") or hit.get("fullHDURL") or hit["largeImageURL"]
        limit = 10 ** 5 if hit.get("imageURL") else 1920 if hit.get("fullHDURL") else 1280
        scale = min(1, limit / max(hit["imageWidth"], hit["imageHeight"]))
        items.append({"id": f"pixabay:{hit['id']}", "title": hit.get("tags", ""), "width": int(hit["imageWidth"] * scale), "height": int(hit["imageHeight"] * scale),
                      "page": hit["pageURL"], "author": hit.get("user", ""), "license": "Pixabay Content License",
                      "license_url": "https://pixabay.com/service/license-summary/", "rights": FREE, "credit_required": False, "url": url, "small": hit["webformatURL"]})
    return items


def pixabay_search(words, shape, commercial):
    turn = {"wide": "horizontal", "tall": "vertical"}.get(shape, "all")
    return pixabay_ask(q=words[:100], image_type="photo", orientation=turn, per_page=50)


def openverse_headers():
    name, secret = os.environ.get("OPENVERSE_CLIENT_ID"), os.environ.get("OPENVERSE_CLIENT_SECRET")
    if not (name and secret):
        return {}
    token = get("https://api.openverse.org/v1/auth_tokens/token/", "POST",
                data={"client_id": name, "client_secret": secret, "grant_type": "client_credentials"}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def openverse_ask(path, **query):
    def ask():
        answer = get(f"https://api.openverse.org/v1/images/{path}", params=query, headers=openverse_headers())
        left = answer.headers.get("x-ratelimit-available-anon_search")
        if left and int(left) <= 3:
            warn(f"Openverse allows {left} more searches today without a registration")
        return answer.json()
    answer, items = cached(["openverse", path, query], ask), []
    for hit in answer.get("results", [answer]):
        code = hit["license"]
        title = {"cc0": "CC0", "pdm": "Public domain"}.get(code, f"CC {code.upper()}") + f" {hit.get('license_version') or ''}"
        items.append({"id": f"openverse:{hit['id']}", "title": hit.get("title") or "", "width": hit.get("width") or 0, "height": hit.get("height") or 0,
                      "page": hit["foreign_landing_url"], "author": hit.get("creator") or "", "license": title.strip(), "license_url": hit.get("license_url") or "",
                      "rights": NC if "nc" in code.split("-") else FREE, "credit_required": code not in ("cc0", "pdm"), "url": hit["url"], "small": hit["thumbnail"]})
    return items


def openverse_search(words, shape, commercial):
    # Never "nd": cropping or animating a photo changes it. Commons is searched directly.
    allowed = "by,by-sa,cc0,pdm" if commercial else "by,by-sa,by-nc,by-nc-sa,cc0,pdm"
    query = {"q": words[:200], "license": allowed, "excluded_source": "wikimedia", "page_size": 20}
    return openverse_ask("", **query, **({"aspect_ratio": shape} if shape else {}))


def commons_ask(**query):
    def ask():
        for pause in (2, 4, 8, 0) if patience == 60 else (1, 0):
            contact = os.environ.get("FETCH_CONTACT")
            named = {"User-Agent": f"fetch-stock-photo/1.0 ({contact})"} if contact else {}
            answer = get("https://commons.wikimedia.org/w/api.php", headers=named, params={
                "action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 500, **query}).json()
            if "error" not in answer:
                return answer
            time.sleep(pause)                                           # its search is often overloaded for a moment
        raise Problem(f"Commons search failed, this is not an empty result: {answer['error'].get('info', '')[:200]}")
    items = []
    for page in sorted(cached(["commons", query], ask).get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        if "imageinfo" not in page:
            continue
        info = page["imageinfo"][0]
        meta = {key: text(str(value["value"])) for key, value in info.get("extmetadata", {}).items()}
        licence = meta.get("LicenseShortName", "")
        items.append({"id": f"commons:{page['pageid']}", "title": re.sub(r"\.\w+$", "", page["title"].removeprefix("File:")), "width": info["width"], "height": info["height"],
                      "page": info["descriptionurl"], "author": (meta.get("Attribution") or meta.get("Artist", ""))[:200], "license": licence or "none given",
                      "license_url": meta.get("LicenseUrl", ""), "rights": FREE if licence else UNKNOWN,
                      "credit_required": not re.match(r"(?i)cc0|public domain|pd\b|no restrictions", licence),
                      "careful": meta.get("Restrictions", ""), "url": info["url"], "small": info.get("thumburl") or info["url"]})
    return items


def commons_search(words, shape, commercial):
    return commons_ask(generator="search", gsrnamespace=6, gsrsearch=f"{words} filemime:image/jpeg", gsrlimit=50)


# Made by AI, drawn, cards with text, frames of a video, or spam pages.
JUNK = re.compile(r"(?i)\bai[- ](?:image|generated|photo|art)|generative|midjourney|craiyon|stockcake|/vector|vecteur|vektor|clip-?art|illustrat|cartoon|vectorstock|\bquotes?\b|verses|sayings|lyrics|wallpaper|\bdrawings?\b|/videos?/|"
                  r"storage\.googleapis\.com|\.s3\.|amazonaws")


def bing_search(words, shape, commercial):
    """Reads the public results page. It has no licenses, so nothing found here is cleared."""
    filters = "+filterui:imagesize-large+filterui:photo-photo" + (f"+filterui:aspect-{shape}" if shape else "")

    def ask():
        page = get("https://www.bing.com/images/search", params={"q": words, "qft": filters, "form": "IRFLTR", "adlt": "strict", "mkt": "en-US", "setlang": "en", "cc": "US"}).text
        found = []
        for cell in page.split('class="iusc"')[1:]:
            data = re.search(r' m="([^"]+)"', cell)
            tall, wide = re.search(r"exph=(\d+)", cell), re.search(r"expw=(\d+)", cell)
            if data:
                found.append(json.loads(html.unescape(data[1])) | {"size": [int(wide[1]), int(tall[1])] if wide and tall else [0, 0]})
        if not found and ("iusc" in page or "b_searchbox" not in page and "sb_form" not in page):
            raise Problem("the Bing page has a new layout, so the script needs a fix")
        return found
    items, seen = [], set()
    for hit in cached(["bing", words, filters], ask):
        if not all(hit.get(part) for part in ("purl", "murl", "turl")):   # Bing fills some pages with half-empty results
            continue
        host = urlparse(hit["purl"]).netloc.removeprefix("www.")
        if hit.get("md5") in seen or JUNK.search(f"{hit['purl']} {hit['murl']} {hit.get('t')}"):
            continue
        seen.add(hit.get("md5"))
        agency = AGENCIES.search(host)
        items.append({"id": f"bing:{hashlib.sha256(hit['murl'].encode()).hexdigest()[:12]}", "title": text(hit.get("t")), "width": hit["size"][0], "height": hit["size"][1], "page": hit["purl"], "author": "",
                      "license": f"{host} preview" if agency else f"unknown, found on {host}", "rights": PREVIEW if agency else NOT_CLEARED,
                      "days": PREVIEW_DAYS.get(host, 30) if agency else 0, "credit_required": False, "url": hit["murl"], "small": hit["turl"]})
    return items


def bing_one(key):
    raise Problem("Bing results are kept for a day. Search again")


SITES = {"pixabay": (pixabay_search, lambda key: pixabay_ask(id=key)), "openverse": (openverse_search, lambda key: openverse_ask(f"{key}/")),
         "commons": (commons_search, lambda key: commons_ask(pageids=key)), "bing": (bing_search, bing_one)}


def find(photo):
    """One photo, from an id or a link."""
    site, _, key = photo.partition(":")
    link, found = urlparse(photo), None
    if site in SITES and re.fullmatch(r"[\w-]+", key):
        seen = CACHE / "seen" / f"{site}-{key}.json"
        if seen.is_file() and time.time() - seen.stat().st_mtime < DAY:
            return json.loads(seen.read_text(encoding="utf-8"))
        found = SITES[site][1](key)
    elif link.netloc.endswith("commons.wikimedia.org") and "File:" in unquote(link.path):
        found = commons_ask(titles="File:" + unquote(link.path).split("File:")[1])
    elif link.netloc.endswith("pixabay.com") and (number := re.search(r"(\d+)/?$", link.path)):
        found = pixabay_ask(id=number[1])
    elif link.netloc.endswith("openverse.org") and (number := re.search(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", link.path)):
        found = openverse_ask(f"{number[0]}/")
    else:
        raise Problem(f"can't read {photo}. Give an id from a search, or the link of a page on Pixabay, Openverse or Commons")
    if not found:
        raise Problem(f"nothing at {photo}")
    return found[0]


# ---------- commands ----------

def alive(item):
    """Does the file itself answer? Many sites refuse, and it is better to know before choosing."""
    if not item["id"].startswith("bing:"):
        return True
    try:
        with web.get(item["url"], timeout=(2, 2.5), stream=True) as answer:
            return answer.ok and not answer.headers.get("Content-Type", "").startswith("text") and int(answer.headers.get("Content-Length") or 0) < 30_000_000
    except (requests.RequestException, ValueError):
        return False


def thumbnail(item):
    path = CACHE / "small" / (hashlib.sha256(item["small"].encode()).hexdigest()[:24] + ".jpg")
    try:
        if not path.is_file():
            shot = Image.open(io.BytesIO(get(item["small"], tries=(.5, None)).content)).convert("RGB")
            shot.thumbnail((640, 440))
            data = io.BytesIO()
            shot.save(data, "JPEG", quality=85)
            save(path, data.getvalue())
        return Image.open(path).convert("RGB")
    except Exception:
        return None


def look(item):
    """The picture as a tiny pattern, to find copies of it."""
    tiny = list(item["shot"].convert("L").resize((8, 8)).tobytes())
    return [value > sum(tiny) / 64 for value in tiny]


def merge(found, words):
    """The sites take turns. Commons and Openverse match loosely, so their results without the words in the title come last."""
    roots = [word.lower()[:4] for word in words.split() if len(word) > 2]
    lines, rest = [], []
    for site in ("pixabay", "bing", "commons", "openverse"):
        line = []
        for item in found.get(site, []):
            hits = sum(root in item["title"].lower() for root in roots)
            loose = site in ("commons", "openverse") and hits * 2 < len(roots)
            (rest if loose else line).append(item)
        lines.append(line)
    return [line[place] for place in range(50) for line in lines if place < len(line)] + rest


def search(args):
    global patience
    started = time.time()
    searches = args.words
    if len(searches) > 1 and not any(" " in words for words in searches):
        searches = [" ".join(searches)]                                 # the quotes were forgotten
        warn(f"took it as one search: \"{searches[0]}\". Put each search in quotes")
    sites = args.site or [s for s in SITES if not (s == "pixabay" and not os.environ.get("PIXABAY_API_KEY") or s == "bing" and args.commercial)]
    if args.commercial and "bing" in sites:
        raise Problem("Bing Images does not know licenses, so it can't be used with --commercial")
    if len(sites) > 1:
        patience = 5                                                    # the other sites answer meanwhile

    def fits(item):
        wide, tall = item["width"], item["height"]
        if not (wide and tall):
            return False
        # Previews are small.
        if max(wide, tall) < (min(args.min, 600) if item["id"].startswith("bing:") else args.min):
            return False
        ratio = wide / tall
        return {"wide": ratio > 1.15, "tall": ratio < .87, "square": .87 <= ratio <= 1.15}.get(args.shape, True) and item["rights"] != UNKNOWN

    problems = {}

    def one(words, site):
        try:
            return [i for i in SITES[site][0](words, args.shape, args.commercial) if fits(i)]
        except Problem as problem:
            problems[site] = str(problem)
        except Exception as error:
            problems[site] = f"its answer has a new format, so the script needs a fix ({type(error).__name__})"
        return []

    pool = ThreadPoolExecutor(32)
    jobs = {(words, site): pool.submit(one, words, site) for words in searches for site in sites}
    wait(jobs.values(), timeout=6 if len(sites) > 1 else None)
    for words in searches:                                              # a slow site is left behind only if another one answered
        if not any(jobs[words, site].done() and jobs[words, site].result() for site in sites):
            wait([jobs[words, site] for site in sites])
    late = sorted({site for (_, site), job in jobs.items() if not job.done()})

    def settle(words):
        """The first results that have a thumbnail, a file that answers, and no copy before them."""
        found = {site: jobs[words, site].result() for site in sites if jobs[words, site].done()}
        line, chosen, patterns = merge(found, words), [], []

        def take(checks):
            for item, answers, shot in checks:
                if len(chosen) == args.limit or not answers.result() or not (picture := shot.result()):
                    continue
                item["shot"] = picture
                pattern = look(item)
                if any(sum(a != b for a, b in zip(pattern, other)) <= 6 for other in patterns):
                    continue
                patterns.append(pattern)
                chosen.append(item)

        while line and len(chosen) < args.limit:
            batch, line = line[:args.limit + 6], line[args.limit + 6:]
            checks = [(item, pool.submit(alive, item), pool.submit(thumbnail, item)) for item in batch]
            slow = wait([job for check in checks for job in check[1:]], timeout=1.2).not_done
            take([check for check in checks if not slow & set(check[1:])])
            take([check for check in checks if slow & set(check[1:])])    # waits for the slow ones only when short of photos
        return chosen[:args.limit]

    with ThreadPoolExecutor(8) as helpers:
        chosen = list(helpers.map(settle, searches))
    for site, problem in problems.items():
        warn(f"{site}: {problem}")
    if late:
        warn(f"too slow, left out: {', '.join(late)}")
    if not any(chosen) and len(problems) == len(sites):
        raise Problem("no site could be read")

    number, lines = 0, []
    for words, items in zip(searches, chosen):
        lines.append({"search": words, "photos": []})
        for item in items:
            number += 1
            item["number"] = number
            keep = {key: value for key, value in item.items() if key != "shot"}
            save(CACHE / "seen" / f"{item['id'].replace(':', '-')}.json", json.dumps(keep).encode())
            shown = {k: str(item[k])[:90] for k in ("id", "title", "author", "license", "rights", "careful") if item.get(k)}
            lines[-1]["photos"].append({"number": number, **shown, "size": f"{item['width']}x{item['height']}"})
    sheets = draw(searches, chosen, args.sheet) if args.sheet and any(chosen) else []
    print(json.dumps({"sheets": sheets, "searches": lines}, ensure_ascii=False).replace('{"search"', '\n{"search"').replace('{"number"', '\n {"number"'))
    for words, items in zip(searches, chosen):
        if len(items) < args.limit:
            warn(f"only {len(items)} photos for \"{words}\"")
    print(f"{number} photos in {time.time() - started:.1f} s", file=sys.stderr, flush=True)
    sys.stdout.flush()
    os._exit(0)                                                         # don't wait for the sites left behind


def draw(searches, chosen, path):
    """Three searches on each sheet, so that the pictures stay large enough to judge."""
    cell, columns, font, title = (330, 262), 4, ImageFont.load_default(15), ImageFont.load_default(20)
    groups = [(words, items) for words, items in zip(searches, chosen) if items]
    paths = []
    for start in range(0, len(groups), 3):
        part = groups[start:start + 3]
        rows = [-(-len(items) // columns) for _, items in part]
        sheet = Image.new("RGB", (columns * cell[0], sum(rows) * cell[1] + 30 * len(part)), "white")
        pen, top = ImageDraw.Draw(sheet), 0
        for (words, items), tall in zip(part, rows):
            pen.rectangle((0, top, sheet.width, top + 28), "#dddddd")
            pen.text((6, top + 3), words.encode("latin-1", "replace").decode("latin-1"), "black", font=title)
            top += 30
            for place, item in enumerate(items):
                x, y = place % columns * cell[0] + 5, top + place // columns * cell[1] + 5
                shot = item["shot"].copy()
                shot.thumbnail((cell[0] - 10, 220))
                sheet.paste(shot, (x, y))
                note = {NC: "NC", PREVIEW: "PREVIEW", NOT_CLEARED: "not cleared"}.get(item["rights"], "FREE")
                pen.text((x, y + 226), f"{item['number']}. {item['width']}x{item['height']} {note}", "black", font=font)
            top += tall * cell[1]
        name = path if len(groups) <= 3 else path.with_name(f"{path.stem}-{start // 3 + 1}{path.suffix}")
        name.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(name, quality=88)
        paths.append(str(name))
    return paths


def credit(item):
    if item["rights"] in (PREVIEW, NOT_CLEARED):
        return ""
    line = ", ".join(filter(None, [f"\"{item['title'][:80]}\"", f"by {item['author']}" if item["author"] else "", item["license"], item["page"]]))
    return line if item["credit_required"] else f"(optional) {line}"


def record(path, item):
    keep = ("id", "title", "page", "author", "license", "license_url", "rights", "expires", "credit_required", "careful")
    entry = {"file": path.name, "date": date.today().isoformat(), **{k: item[k] for k in keep if item.get(k) not in (None, "")}}
    entry.setdefault("title", ""), entry.setdefault("author", "")
    entry["credit"] = credit(entry)
    save(path.with_name(f"{path.stem}.source.json"), json.dumps(entry, ensure_ascii=False, indent=1).encode())
    return entry


def free_place(folder, name, key):
    """Refuse to write over another photo."""
    if re.search(r'[<>:"/\\|?*]', name):
        raise Problem(f"{name} can't be a file name")
    note = folder / f"{name}.source.json"
    if note.is_file() and json.loads(note.read_text(encoding="utf-8")).get("id") == key:
        return
    if note.is_file() or any(p.stem == name for p in folder.glob("*") if p.suffix != ".json"):
        raise Problem(f"{folder / name} already exists and is another photo. Use another --name")


def links(item, width):
    """The addresses of one photo, best first."""
    if not (item["id"].startswith("commons:") and "/500px-" in item["small"]):
        return [item["url"]]
    # Commons refuses originals after a few, but not its smaller copies, which exist only in these widths.
    steps = [w for w in (960, 1280, 1920, 3840) if w < item["width"]]
    enough = [w for w in steps if w >= width][:1]
    copies = [item["small"].replace("/500px-", f"/{w}px-") for w in enough + steps[::-1]]
    near = enough or steps and steps[-1] >= .7 * min(width, item["width"])
    return copies + [item["url"]] if near else [item["url"], *copies, item["small"]]


def picture(data):
    """The whole picture, upright, in a format every video tool reads: (bytes, extension, size)."""
    try:
        shot = Image.open(io.BytesIO(data))
        shot.load()                                                     # reads it all: a cut or fake file fails here
    except Exception:
        raise Problem("the site did not send a whole picture")
    kind = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}.get(shot.format)
    if kind and shot.mode in ("RGB", "RGBA", "L", "P") and shot.getexif().get(0x0112, 1) == 1 and not getattr(shot, "is_animated", False):
        return data, kind, shot.size
    shot, copy = ImageOps.exif_transpose(shot), io.BytesIO()
    if "A" in shot.mode or "transparency" in shot.info:
        shot.convert("RGBA").save(copy, "PNG")
        return copy.getvalue(), ".png", shot.size
    shot.convert("RGB").save(copy, "JPEG", quality=95)
    return copy.getvalue(), ".jpg", shot.size


def download(args):
    names = args.name or []
    if len(names) > 1 and len(names) != len(args.photos):
        raise Problem(f"{len(names)} names for {len(args.photos)} photos. Give one name, or one for each")

    def one(place):
        number, choices = place
        errors = []
        for photo in choices.split(",") if "://" not in choices else [choices]:
            try:
                item = find(photo.strip())
                name = (names[number] if len(names) > 1 else f"{names[0]}-{number + 1}" if len(args.photos) > 1 else names[0]) if names else item["id"].replace(":", "-")
                free_place(args.out, name, item["id"])
                for link in (ways := links(item, args.width)):
                    try:
                        data, kind, size = picture(get(link, tries=(1, None)).content)
                        break
                    except Problem:
                        if link == ways[-1]:
                            raise
                path = args.out / f"{name}{kind}"
                save(path, data)
                if item.get("days"):
                    item["expires"] = (date.today() + timedelta(days=item["days"])).isoformat()
                note = record(path, item)
                if size[0] < .7 * (wanted := min(item["width"], args.width if photo.startswith("commons:") or "://" in photo else item["width"])):
                    warn(f"{path.name} is {size[0]} pixels wide, not {wanted}: the site did not give the larger file")
                return {"file": str(path), "size": f"{size[0]}x{size[1]}", **{k: note[k] for k in ("id", "license", "rights", "expires", "credit") if note.get(k)},
                        **({"instead of": "; ".join(errors)} if errors else {})}
            except Problem as problem:
                errors.append(f"{photo}: {problem}")
            except Exception as error:
                errors.append(f"{photo}: {type(error).__name__}: {error}")
        return {"photo": choices, "error": "; ".join(errors)}
    with ThreadPoolExecutor(8) as pool:
        done = list(pool.map(one, enumerate(args.photos)))
    print(json.dumps(done, ensure_ascii=False, indent=1))
    if failed := [d for d in done if "error" in d]:
        raise Problem(f"{len(failed)} of {len(done)} photos failed. Any others are saved")


def preview(args):
    host = urlparse(args.page).netloc.removeprefix("www.")
    days = args.days or PREVIEW_DAYS.get(host)
    if not host or not days:
        raise Problem("how long may this preview be used? Read the site's license and give the link of its page with --page and the days with --days")
    if not args.file.is_file():
        raise Problem(f"no file at {args.file}")
    try:
        Image.open(args.file).load()
    except OSError:
        raise Problem(f"{args.file} is not a picture")
    # Counted from the download: the file's own date, unless that is newer than today.
    got = min(date.fromtimestamp(args.file.stat().st_mtime), date.today())
    name = args.name or args.file.stem
    free_place(args.out, name, args.page)
    path = args.out / f"{name}{args.file.suffix.lower()}"
    save(path, args.file.read_bytes())
    print(json.dumps(record(path, {"id": args.page, "page": args.page, "license": f"{host} preview, watermarked", "rights": PREVIEW,
                                   "expires": (got + timedelta(days=days)).isoformat(), "credit_required": False}), ensure_ascii=False, indent=1))


def report(args):
    if not args.folder.is_dir():
        raise Problem(f"no folder at {args.folder}")
    entries, lost, today = [], [], date.today().isoformat()
    for note in sorted(args.folder.rglob("*.source.json")):
        entry = json.loads(note.read_text(encoding="utf-8"))
        if "rights" in entry and "file" in entry and (note.parent / entry["file"]).is_file():
            entries.append(entry | {"file": str((note.parent / entry["file"]).relative_to(args.folder))})
    known = {(args.folder / e["file"]).resolve() for e in entries}
    lost = [str(p.relative_to(args.folder)) for p in sorted(args.folder.rglob("*")) if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and p.resolve() not in known]
    expired = [e["file"] for e in entries if e.get("expires", "9") < today]
    print(json.dumps({
        "photos": len(entries),
        "expired, remove now": expired,
        "replace or buy before publishing": [f"{e['file']} ({'until ' + e['expires'] if e.get('expires') else 'not cleared'}): {e['page']}" for e in entries if e["rights"] in (PREVIEW, NOT_CLEARED)],
        "replace before earning money": [e["file"] for e in entries if e["rights"] == NC],
        "share-alike, may bind edited versions": [e["file"] for e in entries if re.search(r"(?i)\bsa\b|share", e["license"])],
        "people or brands, as marked by the site. The others were not checked": [f"{e['file']}: {e['careful']}" for e in entries if e.get("careful")],
        "no record of rights": lost,
        "credits": [e["credit"] for e in entries if e.get("credit_required")],
    }, ensure_ascii=False, indent=1))
    if expired:
        raise Problem(f"{len(expired)} previews expired")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("search")
    p.add_argument("words", nargs="+", help="each search in quotes")
    p.add_argument("--site", nargs="+", choices=SITES, help="default: all that have their key")
    p.add_argument("--shape", choices=["wide", "tall", "square"])
    p.add_argument("--commercial", action="store_true", help="leave out photos that forbid commercial use")
    p.add_argument("--min", type=int, default=1000, help="smallest accepted longer side, in pixels (default 1000)")
    p.add_argument("--limit", type=int, default=8, help="photos for each search (default 8)")
    p.add_argument("--sheet", type=Path, help="also draw the results here, numbered. More than 3 searches make NAME-1, NAME-2...")
    p.set_defaults(run=search)
    p = commands.add_parser("download")
    p.add_argument("photos", nargs="+", help="an id or link. After commas, others to use if it fails: bing:12,commons:34")
    p.add_argument("--out", type=Path, required=True, help="folder")
    p.add_argument("--name", nargs="+", help="one for each photo, or a single one for NAME-1, NAME-2...")
    p.add_argument("--width", type=int, default=1920, help="width wanted from Commons, given as 1280, 1920 or 3840 (default 1920)")
    p.set_defaults(run=download)
    p = commands.add_parser("preview")
    p.add_argument("file", type=Path)
    p.add_argument("--page", required=True, help="link of the photo's page")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--name")
    p.add_argument("--days", type=int, help="days it may be used. Known: Getty 30, Adobe Stock 90")
    p.set_defaults(run=preview)
    p = commands.add_parser("report")
    p.add_argument("folder", type=Path)
    p.set_defaults(run=report)
    args = parser.parse_args()
    try:
        args.run(args)
    except Problem as problem:
        sys.exit(f"error: {problem}")


if __name__ == "__main__":
    main()
