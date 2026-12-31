# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

> **This is an agent-team configuration project, not a product.** The deliverable is a Claude Code plugin: a team of agents (prompts, skills, commands, templates, helper scripts) that *other* projects install to produce demo videos. Work here means changing how the team behaves; there is no app to build or ship.
>
> - `example/` is a **test fixture** (a fictional app plus a sample `.demo/` run). Change it only to support testing the team.
> - Don't run the demo pipelines (`/demo-studio:*`) or create a `.demo/` workspace here unless you're asked to test the team on `example/`.
> - Judge a change by its effect on agent behaviour: clear ownership, no overlapping roles, consistent contracts between agents, gates kept.

- Plugin marketplace `demo-record-teams` (`.claude-plugin/marketplace.json`) with one plugin, `plugins/demo-studio/`: 19 agents that turn a product into a privacy-safe demo video (web, desktop, Android, iOS; voice-over, captions and music as the user chooses) and key art (hero, pipeline, roster, social).
- Most of the "code" is Markdown prompts. Executable: eight stdlib-only Python CLIs in `scripts/` and the Remotion render engine in `remotion/` (Node/React).
- `README.md` is the user-facing spec: keep it in sync when behaviour changes.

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
python -m unittest discover -s scripts/tests                # all tests (stdlib unittest, no deps)
python -m unittest scripts.tests.test_config -v             # one module
python -m unittest discover -s scripts/tests -k test_name   # one test by name pattern
node --test remotion/tests/*.mjs                            # Remotion art tests (use the glob: Node 24 treats a directory argument as one module)

/plugin marketplace add <repo path>                         # try the plugin locally
/plugin install demo-studio@demo-record-teams
python -m http.server 5173                                  # serve the example app, inside example/

# try the render engine on the fixture: install remotion into a scratch project first
node <scratch>/.demo/remotion/render.mjs --project example/.demo/ai-video-trends-v2/project.json --still 61300 --out x.png
```

No build or lint step.

## Architecture

**Orchestration model**
- Only `demo-director` runs pipelines, and only as the *main session* (subagents cannot spawn agents).
- Each `commands/*.md` says "Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run pipeline X".
- Commands are model-invocable (no `disable-model-invocation`), so the director can chain them; the user gates are the safeguard.
- Specialists return a handoff to the director; they never call each other.
- Choices are asked stage by stage (`config.py pending`), never all at intake.
- Resume state lives in `.demo/STATE.md` (director-owned).

| Gate | The user approves |
|---|---|
| G1 | the brief + `demo.yaml` |
| RECORD | everything that runs on the app, before it runs |
| G2 | the recorded draft |
| text, art | new or changed text; the art set in a video run |
| G3 | finals + QA, before packaging |
| GA | the art set, standalone `/demo-studio:art` only, before the director places files in the repo |

**Pipeline order** (the recording comes first; `run-kits` §2 is the single source):

```
content ─G1─▶ app-map ─▶ storyboard ─▶ RECORD ─▶ scenes ─▶ capture ─▶ (blur) ─G2─▶ captions(text, localize)
  ─▶ voice ─▶ timeline ─▶ effects([art]) ─▶ music ─▶ (motion ∥ captions ∥ mix) ─▶ render ─▶ QA ─G3─▶ package

[art] = art-designer ─▶ privacy (audit) ─▶ demo-qa (art mode), run to PASS before the art approval
/demo-studio:art: [art] ─GA─▶ director places the files
```

**Three state files, three ownership rules** (the core invariant agents rely on):

| File | Owner | Enforced by |
|---|---|---|
| `.demo/<slug>/demo.yaml` | user (director records decisions; others read-only) | `config.py` (`SCHEMA`, strict parser, `pending` = what each stage asks, `diff` vs `.demo.applied.json` snapshot) |
| `.demo/<slug>/project.json` | one agent per key | `project.py set --as <agent>` (file lock, wrong writer → exit 4, `--expect-version`) |
| `.demo/STATE.md` | demo-director | convention |

Only two kinds of video file exist: raw clips (`sNN.raw.*`) and finals. Blur, motion, captions and mix are *instructions* in `project.json`, applied in one render pass, never intermediate videos.

**Re-run logic**
- `project.py` `OWNERS` and `DOWNSTREAM` define key ownership and the dependency graph (`project.py deps <key>`).
- `config.py diff` maps `demo.yaml` field changes to the owners to re-run.
- `/fix` routes a symptom to one owner, then re-runs only dependents.

**Toolkit** (nothing is pre-installed)
1. An agent runs `setup_tools.py --check <feature>`; if missing it returns `needs-input` with the `--plan` output.
2. The director asks the user.
3. Only `toolsmith` runs `--install` (into `.demo/.venv`, recorded in `.demo/toolkit.json`).

- Toolkit code always runs via the interpreter from `setup_tools.py --python`, never a hard-coded path.
- Feature → pip deps: `scripts/requirements/<feature>.txt`.

**Render engine**
- Remotion (feature `remotion`) is the default renderer for every pipeline.
- Fallback: ffmpeg filters (`motion-basic`) when the user declines it or Node ≥18 is missing; `cinematic` then drops to `basic`, and `config.py diff` re-runs motion when the engine flips.
- The plugin ships only source, with exact versions pinned in `remotion/package.json`. Agents run `node .demo/remotion/render.mjs` and never edit that copy.
- `setup_tools.py --install remotion`:
  1. copies the source into `.demo/remotion/` (hash in `.sync.json`, re-synced after a plugin change)
  2. installs `node_modules` + headless Chrome there
  3. smoke-tests a render on every OS; replaces a hanging Chrome by a copy in the per-user cache (macOS `~/Library/Caches`, Windows `%LOCALAPPDATA%`, Linux `~/.cache`)
  4. records that copy in `toolkit.json` and `<workspace>/remotion/.browser.json` (read by `render.mjs`; `DEMO_STUDIO_BROWSER` overrides)
- Keep `setup_tools.py` OS-neutral: paths via `pathlib`, `current_os()` (`DEMO_STUDIO_OS` forces it in tests), `.exe` names on Windows.

## Things to keep consistent when editing

| When you change | Update together |
|---|---|
| a `demo.yaml` field | `config.py` `SCHEMA`, `templates/demo.yaml` (every field commented with allowed values + default), the README `demo.yaml` section, any agent that reads it |
| a user choice (new or changed) | nullable in `SCHEMA` when it must be asked (`DECISIONS`), listed in `pending_fields`; never a silent default |
| `project.json` keys/owners/deps | `project.py` `OWNERS`/`DOWNSTREAM`, the README ownership table, the `media-specs` schemas, the owning agent |
| roster, pipelines, `/fix` routing, handoff format | `skills/run-kits/SKILL.md` (the definition), then the README tables that mirror it |
| `render.mjs` flags or exit codes (0 ok, 1 render failed, 2 usage/bad data) | `motion-fx`, `render-engineer`, the README |
| `render.mjs --art` | `key-art` `svg-craft.md`, `media-specs` `#art` |
| an effect type | `remotion/src/`, the `motion-fx` recipes, the `media-specs` `#motion` schema |
| timeline `segments` → frames | `remotion/src/timemap.mjs` and `project.py` `_shots`/`_frame_times` (`check-timeline` exit 0/1, `map-time`) |
| recipe hexes | `styles.md` `## Core recipes` and `skills/key-art/assets/style-picker.html` (`test_style_picker.py` enforces it) |

**Prompts**
- Agent/command Markdown references scripts as `python ${CLAUDE_PLUGIN_ROOT}/scripts/...`; keep that form.
- Pipelines never commit or push.
- `model` (agents): always fixed, never `inherit`. `opus` = creative work and the final judge, `sonnet` = judgement or real actions, `haiku` = scripted work with a measured pass/fail. Same value in the `run-kits` and README rosters.
- `description` (agents, skills, commands): one line on what it does, plus when to use it (agents: "Use PROACTIVELY when ..."). Files written, steps and limits belong in the body.
- Privacy: hiding is opt-in (`privacy.blur` / `privacy.real_data`; default nothing, demos use test data). What is hidden is blurred, never replaced with fake data.

**Key art**
- `art-designer` owns `art/` and `#art`; `privacy` audits it (`#privacy`, never edits); `demo-qa` art mode writes `qa-art.md`.
- Only the director copies art into the repo, after gate GA.
- Visual rules live only in `skills/key-art`.
- Character sheets: the director relays art-designer's sheet prompt in the chat (no file) and the user runs it in their own image tool; agents never drive it (`key-art` `characters.md`).

**`remotion/`**
- Never commit `node_modules`; pin exact versions.
- `--art` (raster mode: SVG/PNG layers to one PNG; `FILE.png@X,Y,W,H` places an approved character asset) is the only mode that needs no `project.json`.
- Verify any blur change on a rendered frame: CSS `backdrop-filter` and plain `blur()` both leak in headless Chrome (see the comment in `src/DemoVideo.tsx`).
- Step band: `remotion/src/{band.mjs,StepBand.tsx}`, `--layout step_band` + `--band-accent/--band-from/--band-to` (needs burn-in). `spotlight` is a motion effect.

**Scripts**: stdlib-only. Exit codes are part of the agent contract:

```
# Python 3.9+
vo.py             0 ok, 1 check failed, 2 usage
mobile_driver.py  0 ok, 1 step, 2 usage, 3 environment
flow_run.py       0 ok, 2 bad flow/usage/missing approval (error_class: approval), 10 step, 20 environment
art_assets.py     0 ok, 1 split failed, 2 usage/bad PNG
style_picker.py   0 ok, 2 usage/bad combo/catalogue mismatch
# Python 3.10+
project.py        0 ok, 1 check failed, 2 usage, 3 version conflict, 4 wrong writer, 5 lock timeout
config.py         0 ok, 2 usage/validation
setup_tools.py    0 ok, 1 feature missing/blocked/failed, 2 usage, 3 no venv (--python)
```
