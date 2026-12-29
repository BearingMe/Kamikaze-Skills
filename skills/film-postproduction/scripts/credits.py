# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Who must be named, from the list of assets: only what the film really uses, with the time it first appears.

  uv run credits.py --assets assets.md --times times.json --sound sound.md
  uv run credits.py --assets assets.md --times times.json --text description.txt --limit 5000

Prints the credits, ready to be put in the description in the language of the film, and then what needs a person to look:
assets without a source, stand-ins, and rights that are not an open licence. With --text it checks a finished description:
its length, and who is missing in it. A short address of the same page is fine, if the author stands beside it.

assets.md needs the columns Asset, File, Source, Author and rights, State. Two sources in one cell are parted by <br>,
in the same order as their authors. A source may name another asset: "made from a03" takes the credits of a03.
"""
import argparse, json, re, sys
from pathlib import Path

LINK = re.compile(r"https?://\S+")
OPEN = re.compile(r"\bCC0\b|\bCC[ -]BY\b|public domain|dom[ií]nio p[uú]blico|dominio p[uú]blico|domaine public|gemeinfrei|creative commons|\bOFL\b|open font|\bMIT\b", re.I)
LIMITED = re.compile(r"\bNC\b|\bND\b|non-?commercial|no ?deriv", re.I)


def stop(message):
    sys.exit(f"error: {message}")


def text_of(path):
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        stop(f"cannot read {path}: {error}")


def table(path, needed):
    lines = [[c.strip() for c in line.strip().strip("|").split("|")] for line in text_of(path).splitlines() if line.strip().startswith("|")]
    for i, head in enumerate(lines):
        if set(needed) <= set(head):
            return [dict(zip(head, row + [""] * len(head))) for row in lines[i + 2:] if len(row) >= 2]
    stop(f"{path} has no table with the columns {', '.join(needed)}")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--assets", required=True); parser.add_argument("--times", required=True)
    parser.add_argument("--sound", help="sound.md, for the sounds that were really used")
    parser.add_argument("--text", help="a finished description, to check"); parser.add_argument("--limit", type=int, help="the most characters that its place takes")
    a = parser.parse_args()
    rows = {r["Asset"]: r for r in table(a.assets, ["Asset", "File", "Source", "Author and rights", "State"])}
    shots = json.loads(text_of(a.times))["shots"]
    first, look, closed = {}, [], {}
    for shot in shots:
        for asset in shot.get("assets", []) + shot.get("sounds", []):
            name = asset if isinstance(asset, str) else str(asset.get("asset", ""))
            if name in rows:
                first.setdefault(name, shot["start"])
            else:
                look.append(f"{name}, in shot {shot['shot']}, is not in {a.assets}")
    if a.sound:
        by_file = {Path(r["File"]).name: k for k, r in rows.items() if r["File"]}
        used = [r["Sound"] for r in table(a.sound, ["Sound", "From"])]
        names = [u if u in rows else by_file.get(Path(u).name, "") for u in used]
        look += [f"the sound {u} is not in {a.assets}" for u, n in zip(used, names) if not n]
        first = {k: v for k, v in first.items() if k in names or not re.search(r"sound", rows[k].get("How", ""), re.I)}      # planned, and then left out
        for n in names:
            if n:
                first.setdefault(n, None)

    def credits(name, seen=()):
        """[(author and rights, address)] of one asset, through the assets it was made from"""
        row = rows[name]; sources, authors = re.split(r"\s*<br>\s*", row["Source"]), re.split(r"\s*<br>\s*", row["Author and rights"])
        found = []
        for i, source in enumerate(sources):
            who = authors[i] if len(authors) == len(sources) else authors[0] if len(authors) == 1 else "; ".join(authors)
            links = [link.rstrip(",.;") for link in LINK.findall(source)]; each = re.split(r"\s*;\s*", who)
            found += zip(each, links) if len(each) == len(links) else [(who, link) for link in links]
            for other in re.findall(r"\b[a-z]\d{2,}\b", LINK.sub("", source)):
                if other in rows and other != name and other not in seen:
                    found += credits(other, (*seen, name))
        return found

    out, order = {}, sorted(first, key=lambda k: (first[k] is None, first[k] or 0))
    for name in order:
        row, found = rows[name], credits(name); state = row["State"]
        for who, link in found:
            out.setdefault((who, link), []).append((name, first[name]))
        if not row["Source"]:
            look.append(f"{name} has no source")
        if re.search(r"stand-in|missing", state, re.I):
            look.append(f"{name} is in the film and its state is: {state}")
        rights = " ".join([row["Author and rights"]] + [who for who, _ in found])
        if found and (LIMITED.search(rights) or not OPEN.search(rights)):
            closed.setdefault(row["Author and rights"][:140], []).append(name)
    if a.text and closed:                                                                          # the whole list is printed without --text
        look.append("no open licence, or one with limits: " + ", ".join(n for names in closed.values() for n in names))
    else:
        look += [f"no open licence, or one with limits: {', '.join(names)}: {rights}" for rights, names in closed.items()]
    clock = lambda s: f"{int(s) // 60}:{int(s) % 60:02}"
    lines = [f"{', '.join(dict.fromkeys(clock(t) for _, t in uses if t is not None)) or 'sound'} {who}. {link}".replace("..", ".") for (who, link), uses in out.items()]
    if not a.text:
        print("\n".join(lines) + f"\n\n{len(chr(10).join(lines))} characters")
        if any(re.search(r"\bBY-SA\b", who) for who, _ in out):
            look.append("CC BY-SA: what is made from these pictures stays under the same licence. Say so in the description")
        nothing = [n for n in order if not credits(n)]
        print("\nNo address to name, made for the film or without a link: " + ", ".join(nothing) if nothing else "")
    else:
        text = text_of(a.text); links = set(LINK.findall(text)) | {link.rstrip(",.;)") for link in LINK.findall(text)}
        name = lambda who: re.split(r",|;| / |\s\(|\. ", re.sub(r'["“”]', "", who))[0].strip().casefold()
        flat = re.sub(r'["“”]', "", text).casefold(); times_named = lambda who: flat.count(name(who))
        needed = {}
        for who, link in out:
            needed.setdefault(name(who), []).append(link)
        gone = [f"{link}  ({who})" for who, link in out if link not in links and not times_named(who)]
        gone += [f"{who}: {len(some)} works, named {flat.count(who)} times" for who, some in needed.items() if who in flat and flat.count(who) < len(some) and any(l not in links for l in some)]
        print(f"{len(text)} characters" + (f" of {a.limit}" if a.limit else ""))
        if a.limit and len(text) > a.limit:
            look.append(f"the text is {len(text) - a.limit} characters too long")
        look = [f"not named: {g}" for g in gone] + look
        kinds = sorted({k.upper().replace("-", " ", 1) for who, _ in out for k in re.findall(r"\bCC[ -]BY(?:-[A-Z]{2})*(?: \d\.\d)?", who, re.I)})
        if kinds and "creativecommons.org" not in text:
            look.insert(0, f"{', '.join(kinds)}: give the address of each licence too, such as https://creativecommons.org/licenses/by/4.0/")
    print("\nLOOK\n" + "\n".join(f"- {x}" for x in dict.fromkeys(look)) if look else "\nnothing to look at")


if __name__ == "__main__":
    main()
