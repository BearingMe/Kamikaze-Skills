# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Check Node.js, the official guides and, with --project, that the project and the guides use the same Remotion."""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path

import common


def main():
    common.plain_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    parser.add_argument("--project", type=Path, help="folder with the package.json of the video")
    args = parser.parse_args()
    problems = []

    node = shutil.which("node")
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip() if node else ""
    major, minor = map(int, re.match(r"v(\d+)\.(\d+)", version).groups()) if version else (0, 0)
    if not (major >= 24 or (major, minor) >= (22, 13) and major == 22 or (major, minor) >= (20, 19) and major == 20):
        problems.append(f"MISSING: Node.js 20.19, 22.13, 24 or later (found: {version or 'none'}). Ask the user to install the LTS from https://nodejs.org")
    else:
        print(f"node     {version}")

    wanted = common.STARTER
    if args.project:
        wanted = common.project_version(args.project)
        if not wanted:
            sys.exit(f"MISSING: {args.project} is not a Remotion project. Run new_project.py")
        installed = {}
        for scope in (args.project / "node_modules").glob("@remotion/*/package.json"):
            data = json.loads(scope.read_text(encoding="utf-8"))
            if re.fullmatch(r"4\.\d+\.\d+|5\.\d+\.\d+", data.get("version", "")):
                installed[data["name"]] = data["version"]
        if not installed:
            problems.append(f"MISSING: the packages of {args.project}. Run npm ci there")
        elif odd := {name: v for name, v in installed.items() if v != wanted}:
            listed = json.loads((args.project / "package.json").read_text(encoding="utf-8")).get("dependencies", {})
            odd = {name: v for name, v in odd.items() if name in listed} or odd
            problems.append(f"MIXED: remotion is {wanted}, but {', '.join(f'{n} is {v}' for n, v in list(odd.items())[:4])}. "
                            f"All must match: npm install --save-exact {' '.join(f'{n}@{wanted}' for n in odd)}")
        else:
            print(f"project  Remotion {wanted}")

    guide = common.guides(args.dir) / wanted
    if (guide / "SKILL.md").is_file():
        print(f"guides   {guide}")
    else:
        problems.append(f"MISSING: the official guides for Remotion {wanted}. Run setup.py" + (f" --project {args.project}" if args.project else ""))
    print("\n".join(problems) if problems else "OK")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
