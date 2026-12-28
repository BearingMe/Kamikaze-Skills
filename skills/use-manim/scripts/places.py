"""Where setup.py puts things. Shared by the other scripts."""
import os, subprocess
from pathlib import Path

WINDOWS = os.name == "nt"


def python(tools):
    return Path(tools).resolve() / "manim" / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


def latex_bin(tools):
    """The folder with latex, dvisvgm and tlmgr, or None."""
    found = sorted((Path(tools).resolve() / "manim").glob("TinyTeX/bin/*/" + ("latex.exe" if WINDOWS else "latex")))
    return found[0].parent if found else None


def environment(tools):
    """This LaTeX goes first on PATH, for the started program only."""
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONWARNINGS": "ignore::SyntaxWarning"}
    if folder := latex_bin(tools):
        env["PATH"] = str(folder) + os.pathsep + env.get("PATH", "")
    return env


def call(command, tools, **options):
    """Run and capture. Nothing may wait for a keyboard."""
    return subprocess.run([str(part) for part in command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", errors="replace", env=environment(tools), **options)


def tlmgr(tools):
    return latex_bin(tools) / ("tlmgr.bat" if WINDOWS else "tlmgr")
