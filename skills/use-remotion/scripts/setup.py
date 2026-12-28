# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Download Remotion's official guides for one Remotion version. Without --yes it only prints the plan.

  setup.py --dir <tools> --project <folder>      the version that project uses
  setup.py --dir <tools> --version 4.0.551
"""
import argparse, io, re, shutil, subprocess, sys, tarfile, tempfile
from pathlib import Path

import common

SOURCE = "https://github.com/remotion-dev/skills"
FOLDER = "skills/remotion-best-practices"                               # holds a copy of all the others


def git(*args, folder=None, binary=False):
    done = subprocess.run(["git", *(["-C", str(folder)] if folder else []), *args], capture_output=True)
    if done.returncode:
        sys.exit("ERROR: git failed: " + done.stderr.decode("utf-8", "replace").strip()[-400:])
    return done.stdout if binary else done.stdout.decode("utf-8", "replace")


def main():
    common.plain_output()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--project", type=Path, help="folder with the package.json of the video")
    parser.add_argument("--version", help=f"Remotion version. Default: the project's, or {common.STARTER}, the one new projects get")
    parser.add_argument("--yes", action="store_true", help="download, after the user agreed to the plan")
    args = parser.parse_args()

    wanted = args.version or (common.project_version(args.project) if args.project else common.STARTER)
    if not re.fullmatch(r"\d+\.\d+\.\d+", wanted or ""):
        sys.exit(f"ERROR: no exact Remotion version: {wanted}. Is it installed in the project? Pass --version")
    target = common.guides(args.dir) / wanted
    if (target / "SKILL.md").is_file():
        print(f"OK  already there: {target}")
        return
    if not shutil.which("git"):
        sys.exit("ERROR: git is needed to download the guides")
    if not args.yes:
        print(f"PLAN\n  the official guides for Remotion {wanted}, about 1 MB, from {SOURCE}\n  into {target}\n"
              "  Remotion publishes them without a license file: keep them out of anything you share\n"
              "Show this to the user. After a yes, run again with --yes")
        return

    key = lambda version: tuple(map(int, version.split(".")))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        clone = Path(temporary) / "skills"
        git("clone", "--quiet", "--no-checkout", SOURCE, str(clone))
        best = None                                                     # newest guides that are not newer than the project
        for commit in git("log", "--format=%H", "--", f"{FOLDER}/SKILL.md", folder=clone).split():
            found = re.search(r"^version: (\d+\.\d+\.\d+)\s*$", git("show", f"{commit}:{FOLDER}/SKILL.md", folder=clone), re.M)
            if not found:
                break                                                   # older ones carry no version
            best = commit, found[1]
            if key(found[1]) <= key(wanted):
                break
        if not best:
            sys.exit(f"ERROR: {SOURCE} changed its layout. Read the guides there and tell the user this skill needs an update")
        commit, version = best
        part = target.with_name(target.name + ".part")
        shutil.rmtree(part, ignore_errors=True)
        with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", f"{commit}:{FOLDER}", folder=clone, binary=True))) as pack:
            pack.extractall(part, filter="data")
        if not (part / "SKILL.md").is_file():
            sys.exit("ERROR: the download has no SKILL.md")
        (part / "SOURCE.txt").write_text(f"{SOURCE}\ncommit {commit}\nversion {version}\n", encoding="utf-8")
        part.rename(target)
    print(f"OK  {target}\n    guides of version {version}" + ("" if version == wanted else f", the closest to {wanted}"))


if __name__ == "__main__":
    main()
