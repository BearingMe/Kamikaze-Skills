---
name: next-use-remotion
description: Use when a video, title, transition, animated caption, chart, map or overlay is made with Remotion or React - starting a project, writing or fixing compositions, timing them to a narration, rendering, transparent output, opening Remotion Studio, upgrading Remotion, or its license - or when a Remotion render fails, has wrong colours, flickers, or comes out at the wrong length. Finds Remotion's official guides for the version in use.
---

# Use Remotion

Remotion turns React components into video. Its makers publish good guides for agents, and they change every few days. This skill keeps the copy that matches each project's version, says which one to open, and adds what they don't cover: project setup, rendering without an editor, and checks.

You need `uv`, Node.js, Git and the **tools folder**, where this workspace keeps installed tools. If the workspace does not name one, ask. It is `<tools>` below, and `<project>` is the folder of the video's `package.json`. Script paths are relative to this skill's folder.

Size, frame rate, colours, fonts and safe areas come from the user or the workspace. If one is missing, ask. If nobody can answer, choose, and say what you chose.

## Before you start

```bash
uv run scripts/doctor.py --dir <tools> --project <project>      # leave out --project when there is none yet
```

If the guides are `MISSING`, run `uv run scripts/setup.py --dir <tools> --project <project>`. It prints a plan. Show it to the user, wait for a yes, and run it again with `--yes`. Each new project also downloads about 580 MB, so ask for both at once. When `doctor.py` says `OK`, it prints the `<guides>` folder.

**New video:**

```bash
uv run scripts/new_project.py <project> --size 1080x1920 --fps 30 --length 42.5
```

It has one empty composition, `Main`, in `src/Video.tsx`. Media goes in `public/`. Add packages with `npx remotion add @remotion/<name>`, inside the project, so that versions match.

## Read the official guides

Read `<guides>/remotion-markup/REFERENCE.md` before writing any component. Then only what the task needs:

| Task | In `<guides>` |
|---|---|
| Layout and text sizes for video | `remotion-create/video-layout.md` |
| Several scenes, transitions | `remotion-markup/multi-scene-video.md`, `transitions.md` |
| Clips: trim, speed, volume | `remotion-markup/embedding-videos.md`, `video-editing.md` |
| Motion blur, effects, colour | `remotion-markup/motion-blur.md`, `effects.md`, `color-correction.md` |
| Fonts, fitting text | `remotion-markup/google-fonts.md`, `local-fonts.md`, `measuring-text.md` |
| Images, GIFs, Lottie, 3D | `remotion-markup/images.md`, `gifs.md`, `lottie.md`, `3d.md` |
| Highlights on text, sound bars | `remotion-markup/text-highlights.md`, `audio-visualization.md` |
| Maps | `remotion-maps/REFERENCE.md` |
| Ready-made components | `remotion-elements/REFERENCE.md` |
| Data-driven videos | `remotion-markup/parameters.md`, `calculate-metadata.md` |
| Editable timeline for other editors | `remotion-render/opentimeline.md` |
| An option or component not covered | `remotion-docs/REFERENCE.md`: searches the documentation |
| Anything else | `SKILL.md`, their own index |

**Where they disagree with this skill, this skill wins:**

- **Studio is optional.** Don't open it, and don't wait for it. See "Edit by hand" below.
- **Render when you need to see.** The guides say to render only when asked. That is for people with the Studio open.
- **Skip what only serves the Studio**, unless the user edits there: `Interactive.*`, inline-only `interpolate()`, `remotion-interactivity`. Ordinary components, constants and helpers are fine.
- **Transcription, and cutting or mixing files**, belong to the workspace's own speech-to-text and FFmpeg skills, if it has them.
- Don't run `remotion skills add` or `create-video`: they add competing skills, or a Git repository inside this one.

## Time it to the narration

New projects have `src/narration.ts`. It reads a list of `{word, start, end}` in seconds, as a speech-to-text skill writes. Copy that JSON into `src/`.

```tsx
import list from './words.json';
import {cue, groupWords, toFrame, useCaption} from './narration';

const reveal = toFrame(cue(list, 'na mesma hora'), fps);       // fails if it is never said
const groups = groupWords(list, 3);                            // outside the component
const caption = useCaption(groups);                            // {words, active} or null
```

`cue(list, 'relógio', 'end', 2)` is the end of the second "relógio". Inside a `<Sequence>`, frames restart at 0: subtract its start from the cue, and give `useCaption` an `offset`.

Everything must depend only on the frame. Use `random('seed')` from `remotion`, never `Math.random()`, dates, timers or CSS animations.

## Render

```bash
uv run scripts/render.py <project> --still --at 0.5,2,4.2 --out look.png                # layout
uv run scripts/render.py <project> --draft --out draft.mp4 --at 0.5,2,4.2               # half size, with sound
uv run scripts/render.py <project> --out video.mp4 --length 42.5 --at 0.5,2,4.2         # final, and its check
uv run scripts/render.py <project> --transparent --out title.mov                        # or .webm for browsers
```

Work with stills until the layout is right. For movement, look at consecutive moments, such as `--at 2.0,2.03,2.07,2.1`. Render full size once, at the end, in the background if it is long. `--id` picks another composition, and `--props` passes data.

## Check the result

The script checks types, size and length, and says `LOOK` when something needs attention. It cannot judge the picture:

1. **Open every sheet.** Choose moments at each cue, just before and after each cut, where an effect starts or ends, and at the last frame. Look for overlaps, text too close to the edge or too small, something missing, a flash.
2. Say that nobody has watched it move or heard it, unless someone has.

The sound track can be a few hundredths longer than the picture. That is how AAC works, not an error.

## Edit by hand

When the user wants to change things themselves, run `npx remotion studio` in the project, in the background, and give them the address. If they want to move and trim elements there, read `<guides>/remotion-interactivity/REFERENCE.md` and follow it from then on. They may change files while you work: read a file again before editing it.

## Update

- **The guides** follow the project. After any change of version, `doctor.py` asks for the matching ones. An old video keeps the old guides.
- **Remotion** is upgraded only when the user asks. Read `<guides>/remotion-upgrade/REFERENCE.md`, then render the same moments before and after, and compare.

## When it goes wrong

| You see | Do |
|---|---|
| Colours differ in another program | An older project renders without colour labels. Use `render.py`, or `--color-space=bt709` |
| Sound ends halfway | `--every-nth-frame` shortens it. Use `--draft` |
| Everything inside `HtmlInCanvasMotionBlur` is gone, with no error | The background covers it. Put it in its own `<AbsoluteFill>` |
| Motion blur shows separate copies at the start of a move | Put the blur outside the `<Sequence>`, around it, and use more `samples` |
| A video under motion blur is shifted or cut off, then jumps into place | `HtmlInCanvasMotionBlur` misplaces a `<Video>` positioned by padding or layout. Give it `position: 'absolute'` and place it with `transform: 'translate(...)'` |
| Motion blur makes the render several times slower | Use it only during the fast move: `moving ? <HtmlInCanvasMotionBlur ...>{card}</HtmlInCanvasMotionBlur> : card`. Then compare the last frame with it and the first without |

## License

Remotion is free, also for commercial videos, for individuals, for organizations of up to 3 people and for most non-profits. **Larger organizations must buy a license.** If the user may belong to one, tell them before starting. Version 5 changes the terms, so mention it before upgrading to it. [Terms](https://www.remotion.dev/docs/license)

Remotion's guides come without a license file. Keep them in the tools folder, never in something you publish.
