---
name: next-use-manim
description: Use when a video needs a programmatic animation with Manim Community - formulas, graphs, geometry, counters, simulations, diagrams, 3D shapes, or a transparent overlay, vertical or horizontal - or when a Manim render is letterboxed, cut off at the edge, late against the narration, grey while it fades, slow, hangs, or fails with a LaTeX error, or when Manim is missing.
---

# Use Manim

Manim Community turns a Python `Scene` into a video. Write one scene per shot, time it to the narration, look at stills while you build, and render full size last.

You need `uv` and the **tools folder**, where this workspace keeps installed tools. If the workspace does not name one, ask. It is `<tools>` below. Script paths are relative to this skill's folder.

Size, frame rate, colours, fonts and safe areas come from the user or the workspace. If one is missing, ask. If nobody can answer, choose, and say what you chose.

## Before you start

```bash
uv run scripts/doctor.py --dir <tools>
```

If it says `MISSING`, run `uv run scripts/setup.py --dir <tools>`. It downloads nothing and prints the plan. Show it to the user, wait for a yes, run it again with `--yes` (about 2 minutes), then run `doctor.py` again. It brings its own Python and LaTeX and changes nothing else on the computer.

## Write the scenes

**The frame.** The short side is always 8 units, and the centre is (0, 0). Vertical 9:16 is 8 wide and 14.2 high: x from -4 to 4, y from -7.1 to 7.1. Keep text within 7.2 units: `if m.width > 7.2: m.scale_to_fit_width(7.2)`. Don't set sizes in the script or in a `manim.cfg`: `render.py` does it, and a size in the script would win over drafts.

**The time.** Take the cues from the word times of the narration, and reach each cue instead of adding up guessed waits:

```python
from manim import *

def until(scene, t):
    """Hold until second t of the shot. Fails if the shot is already past it."""
    left, frame = t - scene.time, 1 / config.frame_rate
    if left < -frame:
        raise ValueError(f"{-left:.2f}s late for cue {t}")
    if left > frame / 2:
        scene.wait(left)

class SquareArea(Scene):
    def construct(self):
        n = ValueTracker(0)
        count = always_redraw(lambda: Integer(int(n.get_value()), color=YELLOW, font_size=96).move_to(UP * 3))
        label = MathTex(r"\text{area} = {{s}}^2", font_size=72).set_color_by_tex("s", BLUE)
        self.add(count)
        self.play(n.animate.set_value(144), run_time=2)
        until(self, 2.4)                       # the voice says "side squared"
        self.play(Write(label), run_time=0.8)
        until(self, 5.0)                       # exact length of the shot
```

Seed random numbers. Keep the voice out of Manim: render silent shots and mix the sound later.

| Need | Use |
|---|---|
| Formula, or prose in the LaTeX font | `MathTex(r"...")`, `Tex("...")`. Accents work |
| Plain text | `Text("...", font="...")`, without LaTeX |
| Running number | `ValueTracker` with `always_redraw(lambda: Integer(...))` |
| One formula becomes another | `TransformMatchingTex(a, b)`, with matching `{{ }}` parts |
| Point at something | `Indicate`, `Circumscribe`, `SurroundingRectangle`, or dim the rest with `.animate.set_opacity(0.3)` |
| Zoom | `MovingCameraScene`: `self.camera.frame.animate.scale(0.5).move_to(m)`. Labels outside the frame disappear |
| 3D | `ThreeDScene`, `set_camera_orientation`, `begin_ambient_camera_rotation`. Fixed text: `self.add_fixed_in_frame_mobjects(t)`. Dots: flat `Dot`s with `self.add_fixed_orientation_mobjects(*dots)`, about 6 times faster than `Dot3D` |

Don't name a scene like a Manim class you use, such as `Cube`. Code for ManimGL (`from manimlib import *`) does not work here.

## Render

```bash
uv run scripts/render.py --dir <tools> shots.py --size 1080x1920 --fps 30 --out renders Intro Area --still
uv run scripts/render.py --dir <tools> shots.py --size 1080x1920 --fps 30 --out renders Intro Area --draft
uv run scripts/render.py --dir <tools> shots.py --size 1080x1920 --fps 30 --out renders Intro --length 6 --cues 1.5,3
uv run scripts/render.py --dir <tools> shots.py --size 1080x1920 --fps 30 --out renders Label --transparent
```

1. `--still`: the last frame only, to settle the layout.
2. `--draft`: half size at 15 fps, to settle the movement. Its length can be a frame or so off.
3. Full size, one call per scene, with its `--length` and `--cues`. A cue shows the instant something begins, so add a moment after it too: `--cues 1.5,2.2`.

Name several scenes to render them at once, four at a time. Separate calls can also run together, for different scenes, with about four renders in all. `--transparent` gives a `.mov` that FFmpeg and editors read. A web browser, and tools that draw with one, need it converted to VP9 WebM.

## Check the result

`render.py` measures the size, frame rate and length, and says `LOOK` when something touches the edge, the middle is empty, or a font is missing. It cannot judge the picture, so for every scene:

1. **Open its `-sheet.png`**: the start, each cue and the end. Look for overlaps, text too small for a phone, a 3D shape seen edge-on, labels lost in a zoom.
2. **Check the maths on screen.** Counters, plots and simulations must come from computed values, never typed in to look right.

## When it goes wrong

| You see | Do |
|---|---|
| `Undefined control sequence` such as `\sq` | Colouring `"r"` with `tex_to_color_map` also split `\sqrt`. Mark the part: `MathTex(r"\sqrt{x} \le {{r}}").set_color_by_tex("r", YELLOW)` |
| `File ... .sty not found` | Run the `--add-latex` command it prints |
| `late for cue` | Shorten the animations before that cue, not the cue |
| 3D takes minutes | The cost follows the surface `resolution`: a `Sphere` at `(24, 24)` took 35 s for 30 frames, at `(12, 12)` 5 s. Use flat dots, not `Dot3D` |
| A simulation takes minutes | `always_redraw` or `become` copies everything on every frame. Move the existing objects in an updater instead, then check the sheet for things drawn twice |

## License

Manim is MIT and the LaTeX packages are free software. The videos are yours, also to sell.
