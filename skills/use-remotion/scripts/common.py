"""Shared by the scripts of this skill."""
import json, os, shutil, subprocess, sys
from pathlib import Path

STARTER = json.loads((Path(__file__).parent / "starter" / "package.json").read_text(encoding="utf-8"))["dependencies"]["remotion"]


def plain_output():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")


def guides(tools):
    return tools.resolve() / "remotion" / "guides"


def project_version(project):
    """The installed version, or the one asked for in package.json."""
    for file, read in ((project / "node_modules/remotion/package.json", lambda d: d["version"]),
                       (project / "package.json", lambda d: d["dependencies"]["remotion"].lstrip("^~"))):
        try:
            return read(json.loads(file.read_text(encoding="utf-8")))
        except (OSError, KeyError, ValueError):
            pass
    return None


def npm(*args, project, timeout=600):
    program = shutil.which("npm")
    if not program:
        sys.exit("ERROR: Node.js is missing. Ask the user to install the LTS version from https://nodejs.org")
    return subprocess.run([program, *args], cwd=project, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def remotion(*args, project, timeout=None):
    """Run the project's own Remotion. Returns (exit code, output)."""
    project = project.resolve()
    program = project / "node_modules/@remotion/cli/remotion-cli.js"
    if not program.is_file():
        sys.exit(f"ERROR: Remotion is not installed in {project}. Run npm ci there" if (project / "package.json").is_file()
                 else f"ERROR: {project} is not a Remotion project")
    try:
        done = subprocess.run([shutil.which("node") or "node", str(program), *map(str, args)], cwd=project, timeout=timeout, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                              env={**os.environ, "NO_COLOR": "1"})
    except subprocess.TimeoutExpired as late:
        return 124, f"stopped after {late.timeout} s"
    return done.returncode, done.stdout
