# Kamikaze Skills

> **Why "Kamikaze"?** It started as a throwaway pipeline for short, disposable video prototypes — spin one up fast, test the idea, burn it down, move on. It worked well enough that the tools outlived the prototypes.

A collection of 20 reusable agent skills for filmmaking, fetching internet media, and running local audio/video/decision tools — packaged for [`npx skills`](https://github.com/vercel-labs/skills).

---

## Examples

5-second looping highlights generated with the Kamikaze pipeline:

<table>
  <tr>
    <td align="center" width="33%"><img src="assets/readme/3b1b-ten-points.webp" alt="3Blue1Brown-style puzzle" width="100%"></td>
    <td align="center" width="33%"><img src="assets/readme/switch2-english.webp" alt="Social / meme edit" width="100%"></td>
    <td align="center" width="33%"><img src="assets/readme/ponteiro-email-800km.webp" alt="Illustrated explainer" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><b>3Blue1Brown-style puzzle</b><br><sub>Manim</sub></td>
    <td align="center"><b>Social / meme edit</b><br><sub>X post card + captions</sub></td>
    <td align="center"><b>Illustrated explainer</b><br><sub>Animated diagram + mascot</sub></td>
  </tr>
</table>

<p align="center">
  <img src="assets/readme/planeta-roxo.webp" alt="Motion-graphics launch video (Remotion)" width="100%"><br>
  <b>Motion-graphics launch video</b> — <i>Conheça Perséfone.</i> (Remotion)
</p>

---

## Install

List available skills without installing:

```bash
npx skills add BearingMe/Kamikaze-Skills --list
```

Install everything:

```bash
npx skills add BearingMe/Kamikaze-Skills
```

Install specific skills:

```bash
npx skills add BearingMe/Kamikaze-Skills --skill use-ffmpeg --skill use-remotion
```

> **Sibling dependency:** `use-higgs-tts`, `use-crisper-whisper`, `use-jev-audio`, and `use-reuse` all rely on `use-audio-cpp`. Install it alongside any of them:
>
> ```bash
> npx skills add BearingMe/Kamikaze-Skills --skill use-audio-cpp --skill use-higgs-tts
> ```

> **Active sync note:** Folder names under `skills/` have already dropped the `next-` prefix, while several `SKILL.md` frontmatter `name:` fields still carry `next-` during the active sync with the Kamikaze project. Run `--list` to see the exact names the CLI currently matches.

---

## Remotion Caveats (`use-remotion`)

`use-remotion` **already includes management for the official Remotion agent skills/guides** — it fetches and pins the version-matched official guides into your workspace `<tools>` folder via `scripts/setup.py`, and its `SKILL.md` indexes which guide to load for each task.

Keep in mind:

- **Do not run `remotion skills add` or `create-video`** alongside `use-remotion`. They install competing skills (or a nested Git repository inside your project) that conflict with it.
- **Intentional overrides:** Where `use-remotion` disagrees with the official guides, `use-remotion` takes precedence:
  - Remotion Studio is optional (do not open or block on it unless editing by hand).
  - Render stills/drafts when you need to verify output, not only when explicitly asked.
  - Skip Studio-only patterns (`Interactive.*`, inline-only `interpolate()`, `remotion-interactivity`) unless hand-editing in Studio.
  - Transcription, cutting, and mixing stay with the sibling Whisper and FFmpeg skills.
- **Licensing:** Remotion is free (including commercial use) for individuals, organizations up to 3 people, and most non-profits; larger organizations require a license. Check [Remotion's license terms](https://www.remotion.dev/docs/license) before upgrading.
- **Guides stay local:** The official Remotion guides ship without a license file, so keep them inside your `<tools>` folder and do not republish them.

---

## Included Skills

### Local Tools (`use-*`)

| Skill | What it does |
|---|---|
| [`use-audio-cpp`](skills/use-audio-cpp/SKILL.md) | Install, download, quantize, and run local audio models via `audio.cpp` (`audiocpp_cli`) |
| [`use-crisper-whisper`](skills/use-crisper-whisper/SKILL.md) | Speech-to-text, verbatim transcripts, word-level timestamps, and SRT captions (needs `use-audio-cpp`) |
| [`use-d3`](skills/use-d3/SKILL.md) | Fast local structured decisions, classifications, ratings, and frame triage via Ollama (`d3`) |
| [`use-ffmpeg`](skills/use-ffmpeg/SKILL.md) | Inspect, cut, join, mix, level (LUFS), caption, reframe, and verify video/audio with FFmpeg |
| [`use-higgs-tts`](skills/use-higgs-tts/SKILL.md) | Text-to-speech, voice cloning, and expressive tags with Higgs Audio v3 TTS (needs `use-audio-cpp`) |
| [`use-jev-audio`](skills/use-jev-audio/SKILL.md) | Emotion analysis for narration and speaker profiling via Qwen-Audio-Jev / d1-Omni (needs `use-audio-cpp`) |
| [`use-manim`](skills/use-manim/SKILL.md) | Programmatic math, geometry, chart, simulation, and transparent overlay animations with Manim Community |
| [`use-remotion`](skills/use-remotion/SKILL.md) | React/Remotion compositions, narration timing, rendering, and version-matched official guides |
| [`use-reuse`](skills/use-reuse/SKILL.md) | Voice denoising and cleanup with NVIDIA RE-USE through `audio.cpp` (needs `use-audio-cpp`) |

### Internet Content (`fetch-*`)

| Skill | What it does |
|---|---|
| [`fetch-gif`](skills/fetch-gif/SKILL.md) | Search and download GIFs/stickers from Giphy, Tenor, GifCities, and Wikimedia Commons without API keys |
| [`fetch-meme`](skills/fetch-meme/SKILL.md) | Find, verify, and contextualize memes and reaction clips (including Brazilian memes) |
| [`fetch-stock-photo`](skills/fetch-stock-photo/SKILL.md) | Find still photos from Pixabay, Openverse, Commons, and draft previews, with credits/rights tracking |
| [`fetch-x-content`](skills/fetch-x-content/SKILL.md) | Fetch public X/Twitter posts, threads, replies, and media, and render clean post cards |
| [`fetch-youtube-content`](skills/fetch-youtube-content/SKILL.md) | Search YouTube, list channels/playlists/shorts, and pull stats, comments, transcripts, or clips |

### Filmmaking Pipeline (`film-*`)

| Skill | What it does |
|---|---|
| [`film-brainstorming`](skills/film-brainstorming/SKILL.md) | Turn a rough video idea into an approved spec before writing a script |
| [`film-development`](skills/film-development/SKILL.md) | Write, revise, and check the script from an approved spec |
| [`film-preproduction`](skills/film-preproduction/SKILL.md) | Plan shots, build a cheap draft/animatic, and collect verified assets with rights |
| [`film-production`](skills/film-production/SKILL.md) | Generate final voice, cut recordings, and render full-size approved segments |
| [`film-postproduction`](skills/film-postproduction/SKILL.md) | Join blocks, mix audio/SFX/music, add captions, normalize loudness, and prepare metadata |
| [`film-profiling`](skills/film-profiling/SKILL.md) | Build and refine channel, creator, or style profiles from real examples and feedback |

---

## Sync & Manifest

This repository is actively synced with the **Kamikaze** filmmaking project. [`manifest.json`](manifest.json) tracks each skill's `originalName`, `currentName`, and content-only SHA-256 hashes (`originalHash` vs. `currentHash`, excluding folder names and Python cache files) so changes can be compared across both repositories.

See [`AGENTS.md`](AGENTS.md) for repository conventions and verification steps.

---

## Licenses & Third-Party Models

The skills in this repository are licensed under the [MIT License](LICENSE.md). See [NOTICE.md](NOTICE.md) for third-party tool, model, and content terms — each wrapped tool and model retains its own license, and models like CrisperWhisper 2.0 and Qwen-Audio-Jev carry non-commercial restrictions. Check the `License` section inside the corresponding `SKILL.md` before commercial use.
