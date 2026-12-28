# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Install a pinned FFmpeg into <dir>/ffmpeg/bin. Without --yes it only prints the plan. Windows only: elsewhere it names the package."""
import argparse, hashlib, platform, sys, tempfile, time, urllib.request, zipfile
from pathlib import Path

VERSION = "9.1"
NAME = f"ffmpeg-{VERSION}-full_build-shared"
URL = f"https://github.com/GyanD/codexffmpeg/releases/download/{VERSION}/{NAME}.zip"
BYTES, SHA = 104990867, "d010a19b78d5eae62dca8d4c7f195acd56dae8ed6fb85f72821edd9437da2898"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--yes", action="store_true", help="download and install, after the user agreed to the plan")
    args = parser.parse_args()

    if platform.system() != "Windows":
        # Homebrew's plain "ffmpeg" has no libass and no freetype, so no captions and no text.
        command = "brew install ffmpeg-full" if platform.system() == "Darwin" else "sudo apt install ffmpeg   (or your system's package)"
        sys.exit(f"Not installed by this script. Ask the user, then run:\n  {command}\nand run doctor.py. If it is not found, add its bin folder to PATH.")
    home = args.dir.resolve() / "ffmpeg"
    target = home / "bin"
    print(f"FFmpeg {VERSION}, full build by gyan.dev\n  download {BYTES / 1e6:.0f} MB  {URL}\n  into     {target}\n  license  GPL v3. It does not affect the videos made with it")
    if target.exists():
        sys.exit(f"ERROR: {target} already exists. Run doctor.py. To install again, move that folder away first.")
    if not args.yes:
        print("Nothing was downloaded. Show this plan to the user, then run again with --yes.")
        return
    home.mkdir(parents=True, exist_ok=True)
    # Unpacked beside the target and moved at the end, so an interrupted install never looks complete.
    with tempfile.TemporaryDirectory(dir=home, prefix="installing-", ignore_cleanup_errors=True) as temporary:
        archive, digest, done, shown = Path(temporary) / "ffmpeg.zip", hashlib.sha256(), 0, time.monotonic()
        with urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "setup-script"}), timeout=60) as source, open(archive, "wb") as file:
            while chunk := source.read(1 << 20):
                file.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if time.monotonic() - shown > 10:
                    shown = time.monotonic()
                    print(f"  {done * 100 // BYTES}%", flush=True)
        if digest.hexdigest() != SHA:
            sys.exit("ERROR: the download does not match its published checksum. Nothing was installed. Run again.")
        with zipfile.ZipFile(archive) as z:
            z.extractall(temporary, [name for name in z.namelist() if name.startswith((f"{NAME}/bin/", f"{NAME}/LICENSE"))])
        (Path(temporary) / NAME / "bin").rename(target)
    print("Installed. Now run doctor.py.")


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        sys.exit(f"ERROR: {error}")
