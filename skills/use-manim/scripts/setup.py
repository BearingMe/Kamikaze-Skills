# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Install a pinned Manim Community, with its own Python and LaTeX, into <dir>/manim.

Without --yes it only prints the plan. After an interrupted install, run it again: finished parts are kept.

  setup.py --dir <tools>                         the plan
  setup.py --dir <tools> --yes                   install
  setup.py --dir <tools> --add-latex cancel      add a LaTeX package, or the package that has a file: tikz.sty
"""
import argparse, hashlib, platform, re, shutil, subprocess, sys, tarfile, tempfile, time, urllib.request
from pathlib import Path

import places

MANIM, PYTHON = "0.22.1", "3.13"
TINYTEX = "2026.12.04"
URL = f"https://github.com/rstudio/tinytex-releases/releases/download/v{TINYTEX}/TinyTeX-1-"
# LaTeX packages come from the archive of one day, so every install gets the same versions.
PACKAGES_FROM = "https://texlive.info/tlnet-archive/2026/12/20/tlnet"
PACKAGES = ("standalone preview doublestroke relsize fundus-calligra wasysym physics dvisvgm rsfs wasy cbfonts-fd babel-english "
            "setspace ragged2e jknapltx microtype everysel tipa calligra cancel").split()
LATEX = {
    ("Windows", "x64"): (f"windows-v{TINYTEX}.exe", 73775585, "2b2293bfbdf03557b5a680f32a6aaee7f35ec9653a776c4e215522b83155e8c0"),
    ("Linux", "x64"): (f"linux-x86_64-v{TINYTEX}.tar.xz", 54004140, "13d4d59352f1a16c93bc982ac5c6d23f4b6b8f3c9b3f6399d7a75f28c0ead03f"),
    ("Linux", "arm64"): (f"linux-arm64-v{TINYTEX}.tar.xz", 52873548, "ab5174fd70b58286c20861129026f9de0943fdc04705b6db9d18018e4e7e313a"),
    ("Darwin", "x64"): (f"darwin-v{TINYTEX}.tar.xz", 67276728, "e2e921e6f5af4a49ff326c7082f82657228dda3fe6294187ee0177b88824b268"),
    ("Darwin", "arm64"): (f"darwin-v{TINYTEX}.tar.xz", 67276728, "e2e921e6f5af4a49ff326c7082f82657228dda3fe6294187ee0177b88824b268"),
}
BUILD_TOOLS = {"Linux": "sudo apt install build-essential python3-dev libcairo2-dev libpango1.0-dev", "Darwin": "brew install cairo pkg-config"}


def download(url, size, sha, path):
    digest, done, shown = hashlib.sha256(), 0, time.monotonic()
    request = urllib.request.Request(url, headers={"User-Agent": "setup-script"})
    with urllib.request.urlopen(request, timeout=60) as source, open(path, "wb") as target:
        while chunk := source.read(1 << 20):
            target.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if time.monotonic() - shown > 10:
                shown = time.monotonic()
                print(f"  {done * 100 // size}%", flush=True)
    if digest.hexdigest() != sha:
        sys.exit(f"ERROR: {url} does not match its published checksum. Run again.")


def add_latex(tools, names):
    manager = places.tlmgr(tools)
    places.call([manager, "option", "repository", PACKAGES_FROM], tools)
    update = places.call([manager, "update", "--self"], tools)
    for i, name in enumerate(names):
        if "." in name:                                                 # a file: tikz.sty is in the package pgf
            found = places.call([manager, "search", "--global", "--file", "/" + name], tools).stdout
            owners = [line[:-1] for line in found.splitlines() if re.fullmatch(r"[\w.-]+:", line) and not line.startswith("tlmgr")]
            if not owners:
                sys.exit(f"ERROR: no LaTeX package has {name}")
            names[i] = name[:-4] if name[:-4] in owners else owners[0]
            print(f"{name} is in {names[i]}")
    done = places.call([manager, "install", *names], tools)
    if done.returncode or "not present in" in done.stdout:
        sys.exit("ERROR: the LaTeX packages were not installed:\n" + "\n".join((update.stdout + done.stdout).strip().splitlines()[-8:]))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--yes", action="store_true", help="download and install, after the user agreed to the plan")
    parser.add_argument("--add-latex", nargs="+", metavar="PACKAGE", help="add LaTeX packages to an installed Manim")
    args = parser.parse_args()

    tools, home = args.dir, args.dir.resolve() / "manim"
    if args.add_latex:
        if not places.latex_bin(tools):
            sys.exit(f"ERROR: no LaTeX in {home}. Install Manim first.")
        add_latex(tools, args.add_latex)
        print(f"Added {', '.join(args.add_latex)}.")
        return

    machine = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower())
    latex = LATEX.get((platform.system(), machine))
    if not latex:
        sys.exit(f"ERROR: no pinned LaTeX for {platform.system()} {platform.machine()}. "
                 "See https://docs.manim.community/en/stable/installation.html")
    if places.WINDOWS and not str(home).isascii():
        sys.exit(f"ERROR: LaTeX for Windows does not work in a folder with accents: {home}\n"
                 "Ask the user for a tools folder without them, such as C:\\tools. Scripts and videos can stay where they are.")
    uv = shutil.which("uv")
    if not uv:
        sys.exit("ERROR: uv is not on PATH")
    print(f"Manim Community {MANIM}, on Python {PYTHON}, with TinyTeX {TINYTEX} and {len(PACKAGES)} LaTeX packages")
    print(f"  into      {home}\n  download  about 250 MB, 650 MB on disk\n  license   Manim: MIT. TinyTeX: GPL-2.0, its packages have free licenses of their own")
    if platform.system() in BUILD_TOOLS:
        print(f"  needs     system libraries first, if missing: {BUILD_TOOLS[platform.system()]}")
    if not args.yes:
        print("Nothing was downloaded. Show this plan to the user, then run again with --yes.")
        return

    home.mkdir(parents=True, exist_ok=True)
    print("1/3 Manim", flush=True)
    python = places.python(tools)
    if not python.is_file():
        subprocess.run([uv, "venv", "--quiet", "--clear", "--python", PYTHON, str(home / ".venv")], check=True)
    done = subprocess.run([uv, "pip", "install", "--quiet", "--require-hashes", "--python", str(python),
                           "-r", str(Path(__file__).with_name("requirements.txt"))])
    if done.returncode:
        hint = BUILD_TOOLS.get(platform.system())
        sys.exit("ERROR: Manim was not installed." + (f" If the error is about cairo or pango, run: {hint}" if hint else ""))

    print("2/3 LaTeX", flush=True)
    if not places.latex_bin(tools):
        with tempfile.TemporaryDirectory(dir=home, prefix="installing-", ignore_cleanup_errors=True) as temporary:
            name, size, sha = latex
            archive, new = Path(temporary) / name, Path(temporary) / "new"
            download(URL + name, size, sha, archive)
            if archive.suffix == ".exe":                                # a 7-Zip archive that only unpacks itself
                subprocess.run([str(archive), "-y", f"-o{new}"], check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
            else:
                with tarfile.open(archive) as t:
                    t.extractall(new, filter="tar")
            found = next((p for p in (*new.glob("TinyTeX"), *new.glob(".TinyTeX")) if (p / "bin").is_dir()), None)
            if not found:
                sys.exit("ERROR: the LaTeX package has an unexpected layout. LaTeX was not installed.")
            found.rename(home / "TinyTeX")

    print("3/3 LaTeX packages, a few minutes", flush=True)
    add_latex(tools, PACKAGES)
    print("Installed. Now run doctor.py.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"ERROR: {error}")
