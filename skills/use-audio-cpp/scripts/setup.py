# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Install a pinned audio.cpp into <dir>/audio.cpp/bin. Without --yes it only prints the plan."""
import argparse, hashlib, platform, shutil, sys, tarfile, tempfile, time, urllib.request, zipfile
from pathlib import Path

VERSION = "0.9.9"
URL = f"https://github.com/0xShug0/audio.cpp/releases/download/v{VERSION}/audio-v{VERSION}-"

# (system, processor) -> backend -> [(file, bytes, sha256)]. The first backend is the default.
# "portable" builds run on any processor; the plain ones may need instructions yours lacks.
PACKAGES = {
    ("Windows", "x64"): {
        "vulkan": [("bin-windows-x64-vulkan-portable.zip", 59411087, "99e8a05111441e504b9c3df7a4f8c4a3d79abc3fd2c4ea14e50d09e11718295f")],
        "cuda": [("bin-windows-x64-cuda13.3.zip", 289479192, "fa125a53e4218e71927d7aaa2e879e0c619fa911a4f56adf2c680632992cd3f0"),
                 ("cudart-windows-x64-cuda13.3.zip", 575457454, "a93baa4b3807e32eac5aa7024fbaff2a7a4091d1b65cfac15b84e91382375c89")],
        "cuda12.4": [("bin-windows-x64-cuda12.4.zip", 479185945, "76410953f6097e766d4d2c7898839da9de444da4ce47e0853f9caeca9c512645"),
                     ("cudart-windows-x64-cuda12.4.zip", 607273675, "e395a4bbbb25222abc8af420d5cc29f8dedd0795a23ee3bd675c737572338dc4")],
        "cpu": [("bin-windows-x64-cpu-portable.zip", 42075187, "ff5bd6f59d5ab11b765f0b1253df74da63b4edf153845d68064ddfa2decc410f")],
    },
    ("Linux", "x64"): {
        "vulkan": [("bin-ubuntu-x64-vulkan-portable.tar.gz", 95517504, "6c01ed5f6a6a6add1d15978ed91f4e229f0f10bbaa7f4a7eb1dd98f7ad8a4564")],
        "cpu": [("bin-ubuntu-x64-cpu-portable.tar.gz", 81688095, "a5bd44b4b24f59fd2ad04f9ae9910c53ed6212cfda90ccdf045bad4fc2ad388f")],
    },
    ("Darwin", "arm64"): {
        "metal": [("bin-macos-arm64-metal.tar.gz", 46786811, "bf02f66333e74a22cf30423e9780e4a00f6de9c61ca3236073895c3ef4098e25")],
    },
    ("Darwin", "x64"): {
        "cpu": [("bin-macos-x64-cpu.tar.gz", 49718387, "41bcd24b96cfc76e8e7fbe3622cbae846008826d15da76f737f89adffda185fc")],
    },
}


def download(name, size, sha, folder):
    path, digest, done, shown = folder / name, hashlib.sha256(), 0, time.monotonic()
    request = urllib.request.Request(URL + name, headers={"User-Agent": "setup-script"})
    with urllib.request.urlopen(request, timeout=60) as source, open(path, "wb") as target:
        while chunk := source.read(1 << 20):
            target.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if time.monotonic() - shown > 10:
                shown = time.monotonic()
                print(f"  {done * 100 // size}% of {name}", flush=True)
    if digest.hexdigest() != sha:
        sys.exit(f"ERROR: {name} does not match its published checksum. Nothing was installed. Run again.")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--backend", help="vulkan, cuda, cuda12.4, metal or cpu. Default: the best general choice for this system")
    parser.add_argument("--yes", action="store_true", help="download and install, after the user agreed to the plan")
    parser.add_argument("--replace", action="store_true", help="replace the program already there. Models are kept")
    args = parser.parse_args()

    machine = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower())
    options = PACKAGES.get((platform.system(), machine))
    if not options:
        sys.exit(f"ERROR: no pinned package for {platform.system()} {platform.machine()}. "
                 "Build it from source: https://github.com/0xShug0/audio.cpp#readme")
    backend = args.backend or next(iter(options))
    if backend not in options:
        sys.exit(f"ERROR: no '{backend}' package for this system. Choose from: {', '.join(options)}")

    home = args.dir.resolve() / "audio.cpp"
    target, files = home / "bin", options[backend]
    print(f"audio.cpp {VERSION} for {platform.system()} {machine}, backend {backend}")
    for name, size, _ in files:
        print(f"  download {size / 1e6:.0f} MB  {URL}{name}")
    print(f"  into     {target}\n  license  Apache-2.0 (each model has its own license)")
    if shutil.which("nvidia-smi") and "cuda" in options and not backend.startswith("cuda"):
        size = sum(item[1] for item in options["cuda"]) / 1e6
        print(f"  note     NVIDIA card found. --backend cuda is audio.cpp's optimized path, a {size:.0f} MB download")
    if target.exists() and not args.replace:
        sys.exit(f"ERROR: {target} already exists. Run doctor.py. To install over it, add --replace.")
    if not args.yes:
        print("Nothing was downloaded. Show this plan to the user, then run again with --yes.")
        return

    for program in target.glob("audiocpp_*"):
        try:
            open(program, "r+b").close()  # the system refuses this while the program runs
        except OSError:
            sys.exit(f"ERROR: {program.name} is running or write-protected. Nothing was changed. Wait for the job to end, then run again.")
    home.mkdir(parents=True, exist_ok=True)
    # Unpacked beside the target and moved at the end, so an interrupted install never looks complete.
    with tempfile.TemporaryDirectory(dir=home, prefix="installing-", ignore_cleanup_errors=True) as temporary:
        new = Path(temporary) / "bin"
        for item in files:
            archive = download(*item, Path(temporary))
            if archive.suffix == ".zip":
                with zipfile.ZipFile(archive) as z:
                    z.extractall(new)
            else:
                with tarfile.open(archive) as t:
                    t.extractall(new, filter="data")
        if not any(new.glob("audiocpp_cli*")):
            sys.exit("ERROR: the package does not contain audiocpp_cli. Nothing was installed.")
        if target.exists():
            target.rename(Path(temporary) / "old")
        new.rename(target)
    print("Installed. Now run doctor.py.")


if __name__ == "__main__":
    try:
        main()
    except OSError as error:
        sys.exit(f"ERROR: {error}")
