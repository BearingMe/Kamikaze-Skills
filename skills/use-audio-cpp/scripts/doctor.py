# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Check that audio.cpp in <dir>/audio.cpp works, and print its paths, backend and models."""
import argparse, json, subprocess, sys
from pathlib import Path

VERSION = "0.9.9"


def ask(cli, *options):
    try:
        done = subprocess.run([cli, *options], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        sys.exit(f"BROKEN: {cli} does not run: {error}\nFix: setup.py --replace")
    if done.returncode:
        sys.exit(f"BROKEN: {cli} {' '.join(options)} exited with {done.returncode}\n{done.stderr[-800:]}\nFix: setup.py --replace")
    return done.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--family", help="also check that this model family is supported, e.g. crisperwhisper")
    args = parser.parse_args()

    home = args.dir.resolve() / "audio.cpp"
    cli = next((home / "bin" / name for name in ("audiocpp_cli.exe", "audiocpp_cli") if (home / "bin" / name).is_file()), None)
    if not cli:
        sys.exit(f"MISSING: no audio.cpp in {home / 'bin'}\nFix: run setup.py with the same --dir")

    version = ask(cli, "--version").split("\n")[0].replace("audio.cpp", "").strip()
    print(f"program  {cli}\nversion  {version}" + ("" if version == VERSION else f"  (this skill was tested with {VERSION})"))

    devices = json.loads(ask(cli, "--list-devices", "--json"))["devices"]
    for device in devices:
        memory = device["memory"] or {}
        size = "".join(f", {memory[key] / 1e9:.1f} GB {word}" for key, word in (("total_bytes", "total"), ("free_bytes", "free")) if memory.get(key))
        print(f"device   {device['backend']}:{device['index']} {device['description'].strip()}{size}")
    gpu = next((device for device in devices if device["type"] != "cpu" and device["backend"]), None)
    print(f"use      --backend {gpu['backend'] if gpu else 'cpu'}" + ("" if gpu else "  (no graphics card found: large models will be slow)"))

    models = home / "models"
    found = sorted(models.rglob("*.gguf")) if models.is_dir() else []
    print(f"models   {models}" + ("" if found else "  (none yet)"))
    for model in found:
        print(f"         {model.relative_to(models).as_posix()}  {model.stat().st_size / 1e9:.1f} GB")

    if args.family:
        families = json.loads(ask(cli, "--list-loaders", "--json"))["loaders"]
        if args.family not in families:
            sys.exit(f"UNSUPPORTED: this build has no family '{args.family}'. List them: \"{cli}\" --list-loaders")
        print(f"family   {args.family}: {', '.join(families[args.family]['tasks'])}")
    print("OK: the program runs. Only a real run proves that a model works.")


if __name__ == "__main__":
    main()
