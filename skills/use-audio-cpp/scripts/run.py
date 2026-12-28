# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Run one audio.cpp job safely: one at a time, with a time limit, and check that it wrote its files.

usage: run.py --dir <tools folder> [--timeout 300] [--wait 600] -- <audiocpp_cli options>
"""
import argparse, os, subprocess, sys, tempfile, time
from pathlib import Path

OUTPUTS = ("--out", "--text-out", "--words-out", "--segments-out", "--turns-out", "--vad-chunks-out",
           "--batch-manifest-out", "--voice-state-out")


def lock(file):
    """True if this process now holds the lock. The system frees it if the process dies."""
    try:
        if os.name == "nt":
            import msvcrt
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def busy():
    """True if an audio.cpp job that was not started by this script is running."""
    command = ["tasklist", "/FI", "IMAGENAME eq audiocpp_cli.exe", "/NH"] if os.name == "nt" else ["pgrep", "-lx", "audiocpp_cli"]
    try:
        return "audiocpp_cli" in subprocess.run(command, capture_output=True, text=True, errors="replace").stdout
    except OSError:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--timeout", type=float, default=300, help="seconds the job may run (default 300)")
    parser.add_argument("--wait", type=float, default=600, help="seconds to wait for another job to end (default 600)")
    if {"-h", "--help"} & set(sys.argv[1:2]):
        parser.parse_args(["--help"])
    if "--" not in sys.argv:
        parser.error("put -- before the audiocpp_cli options")
    split = sys.argv.index("--")
    args, job = parser.parse_args(sys.argv[1:split]), sys.argv[split + 1:]

    folder = args.dir.resolve() / "audio.cpp" / "bin"
    cli = next((folder / name for name in ("audiocpp_cli.exe", "audiocpp_cli") if (folder / name).is_file()), None)
    if not cli:
        sys.exit(f"ERROR: no audio.cpp in {folder}. Run doctor.py.")
    for needed in ("--family", "--backend"):
        if needed not in job:
            sys.exit(f"ERROR: add {needed}. " + ("doctor.py prints the one to use; without it the job runs on the processor."
                                                  if needed == "--backend" else "Without it, audio.cpp tries every model family."))

    with open(Path(tempfile.gettempdir()) / "audiocpp-job.lock", "a+") as file:
        limit, told, mine = time.monotonic() + args.wait, False, False
        # Take the lock once: Windows refuses a second lock even to the process that holds it.
        while not (mine := mine or lock(file)) or busy():
            if time.monotonic() > limit:
                sys.exit(f"ERROR: another audio.cpp job was still running after {args.wait:.0f} s. Nothing was started.")
            if not told:
                told = print(f"waiting up to {args.wait:.0f} s for another audio.cpp job to end", flush=True) or True
            time.sleep(2)

        started = time.time()
        try:
            # stderr joins stdout: audio.cpp writes normal messages there, and some shells take that for a failure.
            code = subprocess.run([cli, *job], stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT, timeout=args.timeout).returncode
        except subprocess.TimeoutExpired:
            print(f"ERROR: stopped after {args.timeout:.0f} s. Its output files may be incomplete.")
            sys.exit(124)
    if code:
        print(f"ERROR: audio.cpp exited with {code}. Its own message is above.")
        sys.exit(1)

    def fresh(path):
        # Two seconds of margin: some disks store times in steps.
        return path.is_file() and path.stat().st_size > 0 and path.stat().st_mtime >= started - 2

    batch, missing = any(option.startswith("--batch-") or option == "--request-sequence" for option in job), []
    for option, value in zip(job, job[1:]):
        path = Path(value)
        if option in OUTPUTS:
            # A batch writes one file per item: out.txt becomes out_<item>.txt.
            written = fresh(path) or batch and any(f.stem.startswith(path.stem + "_") and f.suffix == path.suffix and fresh(f)
                                                   for f in path.resolve().parent.iterdir())
        elif option == "--out-dir":
            written = path.is_dir() and any(fresh(f) for f in path.iterdir())
        else:
            continue
        if not written:
            missing.append(value)
    if missing:
        sys.exit(f"ERROR: audio.cpp reported success but did not write: {', '.join(missing)}")
    print(f"OK in {time.time() - started:.1f} s")


if __name__ == "__main__":
    main()
