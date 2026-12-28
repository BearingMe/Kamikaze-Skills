# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Download NVIDIA's commercially licensed RE-USE for audio.cpp. Without --yes it only prints the plan."""
import argparse, hashlib, sys, tempfile, urllib.request
from pathlib import Path

REPO = "https://huggingface.co/audio-cpp/RE-USE-GGUF"
REVISION = "2619b5cc7dcbc0235915104a293d7b94b3b8a1fc"
STANDARD = ("reuse-nemotronlabs-f32.gguf", "81f47a42fe9e67e123b9a2c16803193d4d28438432ef4a0a063692615f0913f3")
LAUGHTER = ("reuse-laughter-f32.gguf", "7dce23081592a5a90bf64d913fd68a4a584c6234855a37b80d5ef25b3757d9fe")


def fetch(name):
    request = urllib.request.Request(f"{REPO}/resolve/{REVISION}/{name}", headers={"User-Agent": "setup-script"})
    with urllib.request.urlopen(request, timeout=60) as source:
        return source.read()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--laughter", action="store_true", help="the version made to keep laughter")
    parser.add_argument("--yes", action="store_true", help="download, after the user agreed to the plan")
    args = parser.parse_args()

    name, sha = LAUGHTER if args.laughter else STANDARD
    target = args.dir.resolve() / "audio.cpp" / "models" / "RE-USE-GGUF" / name
    if target.is_file():
        if hashlib.sha256(target.read_bytes()).hexdigest() != sha:
            sys.exit(f"ERROR: {target} is damaged or another version. Move it away and run again.")
        print(f"Already there, and intact: {target}")
        return
    print(f"NVIDIA NemotronLabs RE-USE{', laughter version' if args.laughter else ''}\n  download 39 MB  {REPO}\n"
          f"  into     {target}\n  license  OpenMDW 1.1, commercial use allowed")
    if not args.yes:
        print("Nothing was downloaded. Show this plan to the user, then run again with --yes.")
        return
    model, license_text = fetch(name), fetch("LICENSE")
    if hashlib.sha256(model).hexdigest() != sha:
        sys.exit("ERROR: the download does not match its known checksum. Nothing was installed. Run again.")
    target.parent.mkdir(parents=True, exist_ok=True)
    (target.parent / "LICENSE-NemotronLabs-RE-USE").write_bytes(license_text)
    # Written beside the target and moved at the end, so an interrupted run never looks complete.
    with tempfile.TemporaryDirectory(dir=target.parent, prefix="downloading-") as temporary:
        (Path(temporary) / name).write_bytes(model)
        (Path(temporary) / name).replace(target)
    print("Installed.")


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        sys.exit(f"ERROR: {error}")
