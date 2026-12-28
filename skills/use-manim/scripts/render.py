# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Render Manim scenes, several at once, and check each file.

  render.py --dir <tools> shots.py --size 1080x1920 --fps 30 --out renders Intro --still          last frame only, seconds
  render.py --dir <tools> shots.py --size 1080x1920 --fps 30 --out renders Intro Area --draft     half size, 15 fps
  render.py --dir <tools> shots.py --size 1080x1920 --fps 30 --out renders Intro --length 6 --cues 1.5,3
  render.py --dir <tools> shots.py --size 1080x1920 --fps 30 --out renders Label --transparent    .mov with alpha

The short side of the frame is always 8 Manim units, whatever the shape. Writes <Scene>.mp4, .mov or .png, and
<Scene>-sheet.png with frames of the start, each cue (or quarters) and the end. Drafts get "-draft" in the name.
"""
import argparse, ast, json, os, re, shutil, signal, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import places


def stop(process):
    """Manim starts children of its own: end them all."""
    if places.WINDOWS:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        os.killpg(process.pid, signal.SIGKILL)


def explain(output, log, script, tools):
    """What is wrong: LaTeX's own words when there are any, else the end of Manim's output, with the line of the script."""
    text = []
    for found in re.finditer(r"^! (?!Emergency|==>).*(?:\n.*){0,4}", log, re.M):
        text += [line for line in found[0].splitlines() if line.strip()][:3]
    if not text:
        lines = output.splitlines()
        last = max((i for i, line in enumerate(lines) if re.match(r"\w*(?:Error|Exception|Interrupt)\b", line)), default=max(0, len(lines) - 8))
        text = [*[f"{script}, line {number}" for number in re.findall(re.escape(script) + r":(\d+)", output)[-1:]], *lines[last:last + 8]]
    if missing := re.search(r"File [`']([\w-]+\.(?:sty|cls))' not found", log):
        text.append(f"A LaTeX package is missing. Try: setup.py --dir {tools} --add-latex {missing[1]}")
    return "\n      ".join(text)


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("script", type=Path)
    parser.add_argument("scenes", nargs="+")
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--size", required=True, help="WIDTHxHEIGHT in pixels, e.g. 1080x1920")
    parser.add_argument("--fps", required=True, type=float)
    parser.add_argument("--out", required=True, type=Path, help="folder for the finished files")
    parser.add_argument("--draft", action="store_true", help="half size, 15 fps")
    parser.add_argument("--still", action="store_true", help="only a picture of the last frame")
    parser.add_argument("--transparent", action="store_true")
    parser.add_argument("--length", type=float, help="seconds the scene must last. An error if it does not")
    parser.add_argument("--cues", default="", help="seconds to show on the sheet: 1.5,3")
    parser.add_argument("--jobs", type=int, default=4, help="scenes rendered at the same time (default 4)")
    parser.add_argument("--timeout", type=float, default=900, help="seconds each scene may take (default 900)")
    args = parser.parse_args()

    python = places.python(args.dir)
    if not python.is_file():
        sys.exit(f"ERROR: no Manim in {args.dir}. Run setup.py.")
    size = re.fullmatch(r"(\d+)x(\d+)", args.size)
    if not size:
        sys.exit("ERROR: --size looks like 1080x1920")
    width, height = int(size[1]), int(size[2])
    try:
        tree = ast.parse(args.script.read_text(encoding="utf-8-sig"))
    except (OSError, SyntaxError) as error:
        sys.exit(f"ERROR: {args.script}: {error}")
    classes = [node.name for node in tree.body if isinstance(node, ast.ClassDef)]
    if unknown := [name for name in args.scenes if name not in classes]:
        sys.exit(f"ERROR: no scene {', '.join(unknown)} in {args.script}. It has: {', '.join(classes) or 'none'}")

    unit = 8 / min(width, height)
    frame = width * unit, height * unit
    fps = args.fps
    if args.draft:
        width, height, fps = width // 4 * 2, height // 4 * 2, 15        # video needs even sizes
    kind = "-draft" if args.draft else ""
    out = args.out.resolve()
    work = out / ".work"

    def render(name):
        """(ok, report)"""
        media = work / name                                             # scenes sharing one folder break each other's LaTeX files
        media.mkdir(parents=True, exist_ok=True)
        settings = media / "manim.cfg"
        settings.write_text(f"[CLI]\npixel_width = {width}\npixel_height = {height}\nframe_width = {frame[0]:.6f}\nframe_height = {frame[1]:.6f}\n"
                            f"frame_rate = {fps:g}\nprogress_bar = none\nverbosity = WARNING\n", encoding="utf-8")
        for old in (*media.glob("videos/*/*/*.m*"), *media.glob("images/*/*.png")):
            old.unlink()
        command = [python, "-m", "manim", "render", "--config_file", settings, "--media_dir", media, "--disable_caching",
                   *(["-s"] if args.still else []), *(["-t"] if args.transparent else []),
                   *(["--format", "mov"] if args.transparent and not args.still else []), args.script.resolve(), name]
        began = time.monotonic()
        # From the script's folder, so its own files and imports are found. No keyboard, so Manim can never wait for one.
        process = subprocess.Popen([str(part) for part in command], cwd=args.script.resolve().parent, env={**places.environment(args.dir), "COLUMNS": "400"},
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
                                   text=True, encoding="utf-8", errors="replace")
        try:
            output, _ = process.communicate(timeout=args.timeout)
        except subprocess.TimeoutExpired:
            stop(process)
            process.communicate()
            return False, f"stopped after {args.timeout:.0f} s. Render a --still or a --draft to find what is slow"
        if process.returncode:
            logs = sorted(media.glob("Tex/*.log"), key=lambda path: path.stat().st_mtime)
            log = logs[-1].read_text(encoding="utf-8", errors="replace").replace("\r", "") if logs and "latex error" in output.lower() else ""
            return False, explain(output, log, args.script.name, args.dir)
        made = [*media.glob("images/*/*.png")] if args.still else [*media.glob("videos/*/*/*.m*")]
        if not made:
            return False, "Manim made no " + ("picture" if args.still else "video. A scene needs at least one play or wait")
        target = out / f"{name}{kind}{made[0].suffix}"
        if args.transparent:
            fixed = places.call([python, Path(__file__).with_name("fix_alpha.py"), made[0], target], args.dir)
            if fixed.returncode:
                return False, f"the transparent colours could not be corrected:\n{fixed.stdout[-600:]}"
        else:
            shutil.copyfile(made[0], target)
        sheet = out / f"{name}{kind}-sheet.png"
        look = places.call([python, Path(__file__).with_name("inspect_render.py"), target, sheet, args.cues], args.dir)
        if look.returncode:
            return False, f"{target} was made but could not be read:\n{look.stdout[-600:]}"
        found = json.loads(look.stdout.strip().splitlines()[-1])
        notes, ok = [], True
        if args.still:
            notes.append(f"{found['size'][0]}x{found['size'][1]}")
        else:
            notes.append(f"{found['size'][0]}x{found['size'][1]}, {found['fps']:g} fps, {found['seconds']:.3f} s")
            if args.length and abs(found["seconds"] - args.length) > 1.01 / fps:
                ok = False
                notes.append(f"WRONG LENGTH: must be {args.length:g} s")
        if not args.still and found["still"][1] - found["still"][0] >= 1:
            notes.append(f"nothing moves from {found['still'][0]} to {found['still'][1]} s, the longest pause")
        if found["edge"]:
            notes.append("LOOK: something touches the edge of the picture" + ("" if args.still else f", {found['edge'][0]} to {found['edge'][1]} s"))
        if found["blank"]:
            notes.append("LOOK: the middle of the scene is empty")
        notes += [f"LOOK: the font {name.strip()} is not installed, another was used" for name in dict.fromkeys(re.findall(r"Font (.+?) not in \[", output))]
        return ok, "\n      ".join([*notes, f"{target}  ({time.monotonic() - began:.0f} s)", str(sheet)])

    failed = 0
    with ThreadPoolExecutor(max(1, args.jobs)) as pool:
        for name, (ok, report) in zip(args.scenes, pool.map(render, args.scenes)):
            failed += not ok
            print(f"{'OK' if ok else 'ERROR':6}{name}: {report}", flush=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
