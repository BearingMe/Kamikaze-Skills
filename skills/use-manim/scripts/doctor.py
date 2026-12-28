# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Check that Manim and its LaTeX work, by drawing one formula. Prints OK or what is missing."""
import argparse, sys, tempfile
from pathlib import Path

import places

SCENE = r"""from manim import *
class Test(Scene):
    def construct(self):
        self.add(VGroup(MathTex(r"\int e^{-x^2}\,dx=\sqrt{\pi}"), Tex("Coração"), Text("Text")).arrange(DOWN))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, type=Path, help="folder where tools are installed")
    args = parser.parse_args()
    python = places.python(args.dir)
    if not python.is_file() or not places.latex_bin(args.dir):
        sys.exit(f"MISSING: {'LaTeX' if python.is_file() else 'Manim'} in {python.parents[2]}. Run setup.py.")
    version = places.call([python, "-m", "manim", "--version"], args.dir)
    if version.returncode:
        sys.exit("BROKEN: Manim does not start. Run setup.py again.\n" + version.stdout[-800:])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        (Path(temporary) / "test.py").write_text(SCENE, encoding="utf-8")
        done = places.call([python, "-m", "manim", "render", "-s", "--media_dir", "media", "test.py", "Test"], args.dir, cwd=temporary, timeout=300)
        if done.returncode or not list(Path(temporary).glob("media/images/test/*.png")):
            sys.exit("BROKEN: a formula could not be drawn. Run setup.py again.\n" + done.stdout[-1500:])
    print(f"OK  {version.stdout.strip()}\n    python  {python}\n    latex   {places.latex_bin(args.dir)}\n    a formula, accents and plain text were drawn")


if __name__ == "__main__":
    main()
