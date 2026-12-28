# AGENTS.md

Guidelines for agents working in **Kamikaze-Skills**.

## Purpose

This repository holds standalone, reusable, project-agnostic agent skills published for use with `npx skills` (`vercel-labs/skills`).

Its content is **actively synced with the Kamikaze filmmaking project**. [`manifest.json`](manifest.json) tracks each skill's origin name and content-only SHA-256 hash so changes can be compared across both repositories. Project-specific workflows, profiles, voice recordings, and generated media do **not** belong in this repo.

## Repository Layout

```text
Kamikaze-Skills/
├── AGENTS.md
├── manifest.json          # Origin tracking and content-only SHA-256 hashes
└── skills/                # Standard `npx skills` container directory
    ├── fetch-*/           # Internet content skills (5)
    ├── film-*/            # Filmmaking pipeline skills (6)
    └── use-*/             # Local tool skills (9)
```

Current skill groups (20 total):
- **`use-*` (9):** `use-audio-cpp`, `use-crisper-whisper`, `use-d3`, `use-ffmpeg`, `use-higgs-tts`, `use-jev-audio`, `use-manim`, `use-remotion`, `use-reuse`
- **`fetch-*` (5):** `fetch-gif`, `fetch-meme`, `fetch-stock-photo`, `fetch-x-content`, `fetch-youtube-content`
- **`film-*` (6):** `film-brainstorming`, `film-development`, `film-preproduction`, `film-production`, `film-postproduction`, `film-profiling`

## Rules

1. **Follow `npx skills` structure.**
   - Every skill lives at `skills/<name>/SKILL.md`, with optional `scripts/`, `references/`, and `assets/` subfolders.
   - `SKILL.md` must start with YAML frontmatter containing `name` and `description`.
   - When preparing a skill for publishing, its frontmatter `name:` must match its folder name under `skills/` (note: right after the initial copy, `next-` was stripped from folder names while contents were left untouched, so some `SKILL.md` files still have `next-` until edited).
2. **Keep skills project-agnostic.**
   - Do not hardcode `.agents/skills/...`, local repo paths, personal usernames, or project-specific filenames.
   - Resolve helper files relative to the skill directory and accept workspace/tool paths as explicit inputs.
3. **Document dependencies and platform status.**
   - Clearly call out sibling skill dependencies (e.g., `use-higgs-tts`, `use-crisper-whisper`, `use-jev-audio`, and `use-reuse` depend on `use-audio-cpp`).
   - State which platforms/hardware have actually been tested vs. untested.
4. **Keep the repo clean.**
   - Never commit `__pycache__/`, `*.pyc`, `*.pyo`, API keys, tokens, voice recordings, or generated media.
   - Check [`manifest.json`](manifest.json) before syncing changes with Kamikaze so local edits and upstream updates are not overwritten silently.
   - Do not edit or overwrite skills inside the Kamikaze repo from here unless explicitly requested.
5. **Respect Git boundaries.**
   - Use **Conventional Commits only** (e.g., `feat:`, `fix:`, `docs:`, `chore:`, `refactor:`).
   - Do not commit, push, or tag unless explicitly requested.

## Manifest (`manifest.json`)

[`manifest.json`](manifest.json) tracks each skill synced from Kamikaze so drift and updates can be checked accurately:
- `originalName` — folder name in Kamikaze (immutable)
- `currentName` — folder name under `skills/` in this repo
- `originalHash` — content-only SHA-256 from the imported Kamikaze version (immutable)
- `currentHash` — content-only SHA-256 of the current folder under `skills/`

Hash algorithm (folder name excluded; `__pycache__`, `*.pyc`, `*.pyo` excluded):
```text
sha256 over sorted relative posix file paths (UTF-8) + NUL + byte length (ASCII) + NUL + raw file bytes + LF
```

When you modify a skill under `skills/`, update only that skill's `currentHash` (and `currentName` if renamed) in `manifest.json`. Never change `originalName` or `originalHash`.

## Verification

Before finishing changes to skills:

1. **Check `npx skills` discovery (no install, no telemetry):**
   - PowerShell:
     ```powershell
     $env:DISABLE_TELEMETRY = "1"; $env:DO_NOT_TRACK = "1"; npx --yes skills add . --list
     ```
   - Bash:
     ```bash
     DISABLE_TELEMETRY=1 DO_NOT_TRACK=1 npx --yes skills add . --list
     ```
2. **Check for cache files:** ensure no `__pycache__/`, `*.pyc`, or `*.pyo` exist under `skills/`.
3. **Verify script syntax:** run `python -m py_compile` on any edited Python scripts.
4. **Verify `manifest.json`:** confirm `currentHash` matches the recomputed content hash for any modified skill.
