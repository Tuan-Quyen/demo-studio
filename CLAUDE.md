# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

> **This is an agent-team configuration project, not a product.** The deliverable is a Claude Code plugin that defines a team of agents (prompts, skills, commands, templates and helper scripts) which *other* projects install to produce demo videos. There is no app to build or ship here. Work in this repo means changing how the team behaves: an agent's role and rules, a pipeline, a gate, a handoff, a skill, a template or a helper script.
>
> - `example/` is a **test fixture** (a fictional app plus a sample `.demo/` run), not a product to develop. Change it only to support testing the team.
> - Don't run the demo pipelines (`/demo-studio:*`) against this repo or create a `.demo/` workspace here unless you're asked to test the team on `example/`.
> - Judge a change by its effect on agent behaviour: clear ownership, no overlapping roles, consistent contracts between agents, gates kept.

A Claude Code plugin marketplace (`demo-record-teams`, `.claude-plugin/marketplace.json`) shipping one plugin, `plugins/demo-studio/`: 19 agents that turn a product into a privacy-safe demo video (web, desktop, Android, iOS; voice-over, captions and music as the user chooses) and key art (hero, pipeline, roster and social images). Most of the "code" is Markdown prompts; the executable code is eight stdlib-only Python CLIs in `plugins/demo-studio/scripts/` and the Remotion render engine in `plugins/demo-studio/remotion/` (Node/React, the default renderer for every pipeline). `README.md` is the user-facing spec — keep it in sync when behaviour changes.

```
plugins/demo-studio/
├── commands/   /demo-studio:<name> entry points (thin: "Act as demo-director, run pipeline X")
├── agents/     one file per role; demo-director orchestrates, the rest do one job
├── skills/     shared reference loaded by agents (run-kits = roster, pipelines, briefs, handoffs)
├── templates/  copied into the user's .demo/<slug>/ workspace
├── scripts/    config.py  project.py  setup_tools.py  vo.py  mobile_driver.py  flow_run.py  art_assets.py  style_picker.py  (+ tests/, requirements/)
└── remotion/   render engine: render.mjs (CLI) + src/ (composition); copied to .demo/remotion/ by setup_tools
example/        static demo app + a full .demo/ run, used as a reference fixture
```

## Commands

Run from `plugins/demo-studio/`:

```
python -m unittest discover -s scripts/tests            # all tests (stdlib unittest, no deps)
python -m unittest scripts.tests.test_config -v         # one module
python -m unittest discover -s scripts/tests -k test_name   # one test by name pattern
node --test remotion/tests/*.mjs                        # Remotion art tests (use the glob: Node 24 treats a directory argument as one module)
```

No build or lint step. Try the plugin locally with `/plugin marketplace add <repo path>` then `/plugin install demo-studio@demo-record-teams`. Serve the example app with `python -m http.server 5173` inside `example/`.

## Architecture

**Orchestration model.** Only `demo-director` runs pipelines, and only as the *main session* (subagents cannot spawn agents): each `commands/*.md` says "Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run pipeline X". Specialists return a handoff to the director; they never call each other. User gates: G1 (brief + `demo.yaml`), G2 (the recorded draft), G3 (finals + QA, before packaging), and GA (art set, standalone `/demo-studio:art` only, before the director places files in the repo); plus the RECORD confirmation before anything runs on the app, text confirmation and art approval. Choices are asked stage by stage (`config.py pending`), never all at intake. Resume state lives in `.demo/STATE.md` (director-owned).

**Pipeline order** (the recording comes first; `run-kits` §2 is the single source):

```
content ─G1─▶ app-map ─▶ storyboard ─▶ RECORD ─▶ scenes ─▶ capture ─▶ (blur) ─G2─▶ captions(text, localize)
  ─▶ voice ─▶ timeline ─▶ effects([art]) ─▶ music ─▶ (motion ∥ captions ∥ mix) ─▶ render ─▶ QA ─G3─▶ package
```

`[art]` = art-designer → privacy (audit) → demo-qa (art mode), run to PASS before the art approval. Standalone `/demo-studio:art`: `[art]` → GA → director places the files (see `run-kits`).

**Three state files, three ownership rules** — the core invariant agents rely on:

| File | Owner | Enforced by |
|---|---|---|
| `.demo/<slug>/demo.yaml` | user (director records decisions; others read-only) | `config.py` (`SCHEMA`, strict parser, `pending` = what each stage asks, `diff` vs `.demo.applied.json` snapshot) |
| `.demo/<slug>/project.json` | one agent per key | `project.py set --as <agent>` (file lock, wrong writer → exit 4, `--expect-version`) |
| `.demo/STATE.md` | demo-director | convention |

Only two kinds of video file exist: raw clips (`sNN.raw.*`) and finals. Blur, motion, captions and mix are *instructions* in `project.json`, applied in one render pass — never intermediate videos.

**Re-run logic.** `project.py` `OWNERS` and `DOWNSTREAM` define key ownership and the dependency graph (`project.py deps <key>`); `config.py diff` maps `demo.yaml` field changes to the owners to re-run. `/fix` routes a symptom to one owner, then re-runs only dependents.

**Toolkit.** Nothing is pre-installed. Agents run `setup_tools.py --check <feature>`; if missing they return `needs-input` with `--plan` output, the director asks the user, and only `toolsmith` runs `--install` (into `.demo/.venv`, recorded in `.demo/toolkit.json`). Toolkit code always runs via the interpreter from `setup_tools.py --python`, never a hard-coded path. Feature → pip deps live in `scripts/requirements/<feature>.txt`.

**Render engine.** Remotion is the default renderer for every pipeline (feature `remotion`); ffmpeg filters (`motion-basic`) are the fallback when the user declines it or Node ≥18 is missing (then `cinematic` drops to `basic`; `config.py diff` re-runs motion when the engine flips). The plugin ships only source (`remotion/`, exact versions pinned in its `package.json`); `setup_tools.py --install remotion` copies it into `.demo/remotion/` (hash in `.sync.json`, re-synced after a plugin change) and installs `node_modules` + headless Chrome there, then smoke-tests a render on every OS (a hanging Chrome is replaced by a copy in the per-user cache: macOS `~/Library/Caches`, Windows `%LOCALAPPDATA%`, Linux `~/.cache`; recorded in `toolkit.json` and in `<workspace>/remotion/.browser.json`, which `render.mjs` reads; `DEMO_STUDIO_BROWSER` overrides). Keep `setup_tools.py` OS-neutral: paths via `pathlib`, `current_os()` (`DEMO_STUDIO_OS` forces it in tests), `.exe` names on Windows. Agents run `node .demo/remotion/render.mjs` and never edit that copy. To try it on the fixture, install into a scratch project, then `node <scratch>/.demo/remotion/render.mjs --project example/.demo/ai-video-trends-v2/project.json --still 61300 --out x.png`.

## Things to keep consistent when editing

- Agent/command Markdown references scripts as `python ${CLAUDE_PLUGIN_ROOT}/scripts/...`; keep that form.
- Changing a `demo.yaml` field means updating together: `config.py` `SCHEMA`, `templates/demo.yaml` (every field commented with allowed values + default), the README `demo.yaml` section, and any agent that reads it.
- Key art: `art-designer` owns `art/` and `#art`; `privacy` audits it (`#privacy`, never edits); `demo-qa` art mode writes `qa-art.md`; only the director copies art into the repo, after gate GA. Visual rules live only in `skills/key-art`. Changing `project.json` keys/owners/deps means updating `project.py` `OWNERS`/`DOWNSTREAM`, the README ownership table, the `media-specs` skill schemas, and the owning agent.
- The agent roster, pipelines, `/fix` routing and handoff format are defined in `skills/run-kits/SKILL.md`; the README tables mirror it.
- `remotion/`: never commit `node_modules`; pin exact versions; keep `render.mjs` flags and exit codes (0 ok, 1 render failed, 2 usage/bad data) in sync with `motion-fx`, `render-engineer` and the README. `--art` (raster mode: SVG/PNG layers to one PNG; `FILE.png@X,Y,W,H` places an approved character asset) is the only mode that needs no `project.json`; keep it in sync with `key-art` `svg-craft.md` and `media-specs` `#art`. A new effect type means updating `src/`, the `motion-fx` recipes and the `media-specs` `#motion` schema together. Verify any blur change on a rendered frame: CSS `backdrop-filter` and plain `blur()` both leak in headless Chrome (see the comment in `src/DemoVideo.tsx`).
- A new or changed user choice: nullable in `SCHEMA` when it must be asked (`DECISIONS`), listed in `pending_fields`, never a silent default.
- `remotion/src/timemap.mjs` and `project.py` `_shots`/`_frame_times` (timeline `segments` → frames; `check-timeline` exit 0/1, `map-time`) change together. Step band: `remotion/src/{band.mjs,StepBand.tsx}`, `--layout step_band` + `--band-accent/--band-from/--band-to` (needs burn-in); `spotlight` is a motion effect.
- Scripts must stay stdlib-only (`vo.py`, `mobile_driver.py`, `flow_run.py`, `art_assets.py` and `style_picker.py` target Python 3.9+, the rest 3.10+). Exit codes are part of the agent contract (e.g. `vo.py`: 0 ok, 1 check failed, 2 usage; `project.py`: 4 wrong writer; `mobile_driver.py`: 0 ok, 1 step, 2 usage, 3 environment; `flow_run.py`: 0 ok, 2 bad flow/usage/missing approval (`error_class: approval`), 10 step, 20 environment; `art_assets.py`: 0 ok, 1 split failed, 2 usage/bad PNG; `style_picker.py`: 0 ok, 2 usage/bad combo/catalogue mismatch). The style picker page (`skills/key-art/assets/style-picker.html`) copies recipe hexes from `styles.md` `## Core recipes`: change both together (`test_style_picker.py` enforces it). Character sheets: the director relays art-designer's sheet prompt in the chat (no file) and the user runs it in their own image tool; agents never drive it (`key-art` `characters.md`).
- Privacy rule: hiding is opt-in (`privacy.blur` / `privacy.real_data`; default nothing, demos use test data). What is hidden is blurred, never replaced with fake data.
- Pipelines never commit or push.
