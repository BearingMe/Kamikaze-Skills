# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Create a Remotion project with exact versions and one empty composition, "Main".

  new_project.py <folder> --size 1080x1920 --fps 30 --length 42.5

Downloads about 280 MB of packages and a 300 MB browser into the folder, from npm's cache when it can.
"""
import argparse, re, shutil, sys
from pathlib import Path

import common


def main():
    common.plain_output()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="new or empty folder")
    parser.add_argument("--size", required=True, help="WIDTHxHEIGHT")
    parser.add_argument("--fps", required=True, type=float)
    parser.add_argument("--length", required=True, type=float, help="seconds")
    args = parser.parse_args()
    size = re.fullmatch(r"(\d+)x(\d+)", args.size)
    if not size or int(size[1]) % 2 or int(size[2]) % 2:
        sys.exit("ERROR: --size takes two even numbers: 1080x1920")
    if args.folder.exists() and any(args.folder.iterdir()):
        sys.exit(f"ERROR: {args.folder} is not empty. Give a new folder, or work in the project already there")
    if args.fps <= 0 or args.length <= 0:
        sys.exit("ERROR: --fps and --length must be more than 0")

    starter = Path(__file__).parent / "starter"
    shutil.copytree(starter, args.folder, dirs_exist_ok=True)
    (args.folder / "public").mkdir()
    root = args.folder / "src/Root.tsx"
    text = root.read_text(encoding="utf-8")
    for name, value in (("WIDTH", size[1]), ("HEIGHT", size[2]), ("FPS", f"{args.fps:g}"), ("FRAMES", str(max(1, round(args.length * args.fps))))):
        text = text.replace(f"__{name}__", value)
    root.write_text(text, encoding="utf-8", newline="\n")

    done = common.npm("ci", "--no-fund", "--no-audit", project=args.folder)
    if done.returncode:
        sys.exit("ERROR: npm ci failed:\n" + (done.stdout + done.stderr)[-1200:])
    code, output = common.remotion("browser", "ensure", project=args.folder, timeout=600)
    if code:
        sys.exit("ERROR: the browser could not be downloaded:\n" + output[-800:])
    print(f"OK  {args.folder}: Remotion {common.project_version(args.folder)}, {size[1]}x{size[2]}, {args.fps:g} fps, "
          f"{round(args.length * args.fps)} frames\n    write src/Video.tsx, put media in public/, add packages with: npx remotion add @remotion/<name>")


if __name__ == "__main__":
    main()
