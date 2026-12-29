# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Choose the videos to study. Each one is compared with the videos published around it, because old videos had longer to collect views.

  uv run pick.py list.json --count 4            list.json is what the YouTube skill prints for a channel: newest first, with views

best      did much better than their neighbours
worst     did much worse
usual     did about the same. Keep the last one closed: it tests the profile later
A video younger than a week is left out when the list has dates, because its views still move.
"""
import argparse, json, sys
from datetime import date
from pathlib import Path
from statistics import median


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("list", type=Path)
    parser.add_argument("--count", type=int, default=4, help="videos in each group (default 4)")
    parser.add_argument("--around", type=int, default=6, help="neighbours on each side (default 6)")
    a = parser.parse_args()
    data = json.loads(a.list.read_text(encoding="utf-8-sig"))
    videos = data.get("videos", []) if isinstance(data, dict) else data
    known = [v for v in videos if v.get("views")]
    if len(known) < len(videos):
        print(f"LOOK: {len(videos) - len(known)} of {len(videos)} videos have no views and were left out. Lists of shorts have none: ask for them with --details")
    if len(known) < 3:
        sys.exit("ERROR: fewer than three videos with views. Study all of them, and ask the user which ones are good")
    if all(v.get("date") for v in known):
        known.sort(key=lambda v: v["date"], reverse=True)
    rows = []
    for i, v in enumerate(known):
        if v.get("date") and (date.today() - date.fromisoformat(v["date"])).days < 7:
            continue
        near = [w["views"] for w in known[max(0, i - a.around):i] + known[i + 1:i + 1 + a.around]]
        rows.append((v["views"] / max(1, median(near)), v))
    rows.sort(key=lambda r: -r[0])
    n = min(a.count, len(rows) // 3)
    if not n:
        sys.exit("ERROR: too few videos older than a week. Study all of them")
    best, worst, rest = rows[:n], rows[-n:][::-1], rows[n:-n]
    usual = sorted(sorted(rest, key=lambda r: abs(r[0] - 1))[:n], key=lambda r: r[1].get("date") or "", reverse=True)
    for name, group in (("best", best), ("worst", worst), ("usual", usual)):
        print(name)
        for times, v in group:
            print(f"  {times:5.1f}x  {v['id']}  {v['views']:>12,}  {v.get('date') or '-':10}  {v.get('duration') or '-':>5} s  {v['title'][:70]}")
    apart = median(r[0] for r in best) / max(.01, median(r[0] for r in worst))
    if apart < 3 or len(known) < 15 or median(v["views"] for v in known) < 1000:
        print(f"LOOK: weak difference ({apart:.1f} times between best and worst, {len(known)} videos, {median(v['views'] for v in known):,.0f} views in the middle). Don't read a rule of quality into it")


if __name__ == "__main__":
    main()
