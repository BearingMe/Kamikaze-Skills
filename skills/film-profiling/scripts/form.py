# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""The decisions of a profile: every decision that the film skills leave to somebody else, as a table to fill in.

  uv run form.py new profile/decisions.md --name "Quiet Workshop"     writes the empty table
  uv run form.py check profile/decisions.md                           what has no answer, no mark, or is not in the skills

The list is read from the film skills beside this one (or in --skills), so it is always theirs.
"""
import argparse, re, sys
from pathlib import Path

MARKS = ("measured", "user", "approved", "on trial", "chosen", "guess", "each film")


def stop(message):
    sys.exit(f"ERROR: {message}")


def cells(line):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def wanted(folder):
    """[(stage, decision, what it settles)] in the order of the stages"""
    found = {}
    for path in sorted(folder.glob("*film-*/SKILL.md")):
        stage = path.parent.name.split("film-")[-1]
        section = re.search(r"^## Decisions\s*$(.*?)(?=^## |\Z)", path.read_text(encoding="utf-8"), re.M | re.S)
        if stage == "profiling" or not section:
            continue
        rows = []
        for line in section[1].splitlines():
            if line.strip().startswith("|"):
                rows.append(cells(line))
            elif rows:
                break                                                 # only the first table: the others explain something else
        found[stage] = [(stage, r[0].strip("*"), r[1]) for r in rows[2:] if len(r) > 1]
    order = ["brainstorming", "development", "preproduction", "production", "postproduction"]
    return [row for stage in sorted(found, key=lambda s: order.index(s) if s in order else 9) for row in found[stage]]


def new(a, rows):
    if a.file.exists():
        stop(f"{a.file} exists. Change it, or remove it first")
    a.file.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# Decisions: {a.name}", "**Status:** draft", "", "What every film of this line has in common. Each film copies the rows it needs into its own `decisions.md`, with this file under `From`.",
             "", "| Stage | Decision | Answer | From |", "|---|---|---|---|"]
    lines += [f"| {stage} | {decision} | <{settles.replace('|', chr(92) + '|')}> | |" for stage, decision, settles in rows]
    a.file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(rows)} decisions in {a.file}. Replace every <...>, and write one of these under From: {', '.join(MARKS)}")


def check(a, rows):
    if not a.file.exists():
        stop(f"no file {a.file}")
    have, wrong = {}, []
    for line in a.file.read_text(encoding="utf-8-sig").splitlines():
        c = cells(line) if line.strip().startswith("|") else []
        if len(c) < 4 or c[0] in ("Stage", "") or set(c[0]) <= set("-: "):
            continue
        name = f"{c[0]}, {c[1]}"
        have.setdefault((c[0].lower(), c[1].split(",")[0].strip().lower()), []).append(name)      # "Length, limit" answers "Length"
        if not c[2] or re.fullmatch(r"<.*>", c[2]):
            wrong.append(f"no answer: {name}")
        elif not c[3].lower().startswith(MARKS):
            wrong.append(f"no mark: {name} ('{c[3]}'). Begin with one of: {', '.join(MARKS)}")
    missing = [f"missing: {stage}, {decision} ({settles})" for stage, decision, settles in rows if (stage, decision.lower()) not in have]
    known = {(stage, decision.lower()) for stage, decision, _ in rows}
    extra = [names[0] for key, names in have.items() if key not in known]
    print("\n".join(missing + wrong) or f"OK: all {len(rows)} decisions have an answer and a mark")
    if extra:
        print("Not asked by any skill, so a stage may not look for it. Fine if it is a rule of this line: " + "; ".join(extra))
    sys.exit(bool(missing or wrong))


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("job", choices=["new", "check"])
    parser.add_argument("file", type=Path)
    parser.add_argument("--name", default="<name>")
    parser.add_argument("--skills", type=Path, default=Path(__file__).resolve().parents[2], help="folder that holds the film skills")
    a = parser.parse_args()
    rows = wanted(a.skills)
    if not rows:
        stop(f"no film skill with a Decisions table in {a.skills}. Give their folder with --skills")
    (new if a.job == "new" else check)(a, rows)


if __name__ == "__main__":
    main()
