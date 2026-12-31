---
name: run-kits
description: Runbook for the demo-studio team — roster (agent, job, writes, model), the pipeline commands and their gates, the scene-automator/capture-operator boundary, how to write a brief, the handoff format, the .demo/ workspace and project.json keys, /fix routing, toolkit install approval, and resume rules. Load it when running a pipeline, writing a brief, reading a handoff, or when the user asks what the team or a command does.
---

# demo-studio run-kits

Plugin files: `${CLAUDE_PLUGIN_ROOT}/…`. Commands: `/demo-studio:<name>`. Only the director runs pipelines (a subagent cannot spawn agents), so each command starts with "Act as demo-director". "Director file" = `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md`.

## 1. Roster

| Agent | One job | Writes | Model |
|---|---|---|---|
| `demo-director` | classify request, pick pipeline, delegate, keep resume point, record the user's decisions; after gate GA only, place approved art in the repo | `.demo/STATE.md`, user decisions in `demo.yaml`, repo files after GA | opus |
| `toolsmith` | `suggest` (read-only): what a stage needs, options, plan · `install`: only the approved features | `.demo/.venv`, `toolkit.json` | haiku |
| `demo-strategist` | content stage: audience, goal, message, CTA, flows (prose), platform and length | `brief.md`, `demo.yaml` (create) | inherit |
| `app-scout` | explore app, check it matches `platform` in `demo.yaml`, map flows/selectors | `app-map.md` | inherit |
| `storyboarder` | scenes and shots: on-screen action, camera intent, duration | `storyboard.md` | opus |
| `scriptwriter` | per-scene narration and, for `step_band`, the Band copy, in `language`, to fit the recording | `narration.md` | opus |
| `localizer` | only when `language` ≠ `voice.language`: translate narration and Band copy, UI-term glossary, lexicon proposals, on-screen strings | `localization.md`, `narration.<voice.language>.md` | inherit |
| `art-designer` | marketing images from `brief.md` + `localization.md` (video) or a source doc (standalone): static SVG + PNG (skill `key-art`); proposes the repo placement | `art/<id>.svg` + `.png`, `art/assets/*.png` (approved character images, or a character sheet + its crops), `art/readme-snippet.md` (standalone), `#art` | inherit |
| `voice-producer` | voice samples, then TTS or own-voice VO per scene (skill `voice-over`), measure duration | `media/sNN.vo.wav`, `#voice` | haiku |
| `scene-automator` | action-only scene scripts at natural pace, `mark()`, dry-run | android: `flow.json` (+ `run/`) · others: `scenes.<platform>.*`, `demo_ctx.py`, `mobile_driver.py` (copy, ios) | inherit |
| `capture-operator` | record the script unmodified, collect markers, save raw clips, look at the footage | `media/*.raw.*`, `#events` | haiku |
| `privacy` | recordings, only when the user named something to hide: blur regions over time; art: audit only, never blurs or edits it; no fake data, no video | `#blur`, `#privacy` | haiku |
| `sync-editor` | fit clips to the VO, else to the text or storyboard: pad, trim, cut, speed | `#timeline` | inherit |
| `motion-designer` | zoom/pan on click, highlights, callouts, speed labels, title cards, device frames | `#motion` | inherit |
| `caption-writer` | caption cues (word-timed with voice), step band text | `#captions` | haiku |
| `sound-mixer` | music, ducking, loudness targets from `demo.yaml` (default −14 LUFS / −1 dBTP) | `#mix` | haiku |
| `render-engineer` | single-pass render 16:9, 9:16, 1:1; measure while rendering | `media/final-*.mp4`, `final.vtt`, `#checks` | haiku |
| `demo-qa` | what machines cannot measure: spelling, broken UI, pacing, leaked PII (hiding on) → PASS/FAIL; art mode checks the art set | `qa.md` (video, G3), `qa-art.md` (art) | inherit |
| `packager` | thumbnail, chapters, title, description, manifest | `media/thumb.png`, `#delivery` | haiku |

19 agents. `#key` = `project.json#key`. Only the owner writes its file or key; everyone reads.

## 2. Stages, commands, gates

`→` sequential, `∥` parallel, `(x)` only when it applies.

```
gates          G1 content (brief) · G2 recorded draft · G3 finals after QA · GA art set (standalone `art` only)
confirmations  storyboard (`script`) · RECORD (before any filming action) · text (narration, Band copy) · art approval
```
What each shows and its options: director file, **Gates**.

| Stage | Asks at its start | Skip when | Then |
|---|---|---|---|
| 1 content | goal, audience, platform, approximate length, flows to show | already answered | demo-strategist → **G1** |
| (prepare) | nothing, unless something comes up | | app-scout → storyboarder (shot list) |
| 2 record | **RECORD**: shot list, device, account, sample data, anything to hide (default nothing), ids of consequential steps (send / pay / delete / post) | never; privacy: hiding off | scene-automator → capture-operator → (privacy `#blur`) → **G2** |
| 3 captions | captions or not, form (sidecar, overlay, band, `step_band`), language, band colours | text: no captions and no voice, or already written | scriptwriter → (localizer) → **text** |
| 4 voice | voice or not, engine, voice (after samples), rate, pronunciation | voice-producer: `voice.engine: none` | (text, if not yet confirmed) → voice-producer |
| 5 timing | how to fix the length | result within 10% of `length_s` | sync-editor |
| 6 effects | motion level, render engine, aspect ratios, key-art style (title / end cards) | style: already set | **[art]** → **art approval** |
| 7 music | music or not, the user's file, level | | (nothing) |
| 8 output | nothing | caption-writer: captions off · sound-mixer: no voice and no music | motion-designer ∥ caption-writer ∥ sound-mixer → render-engineer → demo-qa → **G3** → packager |

Rules (how to ask, "recommended for the rest": director file, **Stage by stage**):
- Ask a choice only when its stage starts; `config.py pending --stage <stage> --json` lists the undecided fields. Something that comes up inside a stage (lexicon term, missing tool, extra scene) is asked there and recorded.
- **Hiding is opt-in.** On = `privacy.blur` names something or `privacy.real_data` is true. Off (default) = no privacy step for recordings and no `#blur` key; every later step accepts the missing key.
- Changing a choice re-runs only its dependents (`config.py diff`). Voice, captions, music and effects changes **never re-record**.
- Text is written when the first stage that needs it starts (3, else 4), from the storyboard **and the recording**. (localizer) runs only when `language` is set and differs from `voice.language`.
- motion-designer, caption-writer and sound-mixer need `#timeline`: never before sync-editor.
- Clips are recorded at natural pace, before captions and voice; sync-editor fits them.
- Render check failure → owner of that key. QA FAIL → owner of the finding, re-render, QA. Same finding 3 rounds → ask the user.
- **Speed labels:** sync-editor lists the spans in `notes`; the director passes them to motion-designer. `motion.level: none` or ffmpeg without `drawtext` cannot draw them → first re-brief sync-editor with "no labels".

| Command | For | Stages | Gates |
|---|---|---|---|
| `run` | any request; empty = resume | director classifies, then runs one below | per pipeline |
| `new` | video from scratch | 1 → 8 | G1, G2, G3 |
| `script` | pre-production only | 1 → scout → storyboarder → storyboard approval | G1, storyboard |
| `shoot` | approved storyboard → video | 2 → 8 | G2, G3 (needs the storyboard approval) |
| `art` | marketing images from a source doc (e.g. README.md), no video | **[art]**, then the director places the files | GA |
| `rerecord` | UI changed in a scene | 2 for those scenes → sync-editor → (motion ∥ captions ∥ mix) → render → qa | G2, G3 |
| `revoice` | new text, voice or language (also adding a voice); never a re-record | scriptwriter → (localizer) → text → ([art] if `diff` lists `art`) → voice-producer → sync-editor → (motion ∥ captions ∥ mix) → render → qa | text, G3 |
| `cut` | new aspect ratio or shorter cut | (sync-editor if scenes are dropped) → ([art] new ratios) → (motion ∥ captions) → render → qa | G3 |
| `fix` | symptom text; empty = read `qa.md` + `#checks` | director diagnoses → owner → dependent keys → render → qa | G3 |
| `tools` | view/install toolkit | `--list`/`--options`/`--stages` → toolsmith `suggest` → ask → toolsmith `install` | install approval |
| `review` | inspect existing video, no edits | demo-qa | — |
| `status` | where are we | read `STATE.md` only | — |

**[art] = art sub-pipeline**, one unit run to the end before the next step. Steps, style question, character images and placement: director file, **Art sub-pipeline**.

```
style question (director) → art-designer → privacy (audit, #privacy.art) → demo-qa (art mode, qa-art.md)
  FAIL → the finding's owner fixes → privacy → demo-qa     (same finding 3 rounds → ask the user)
  PASS → art approval (video run) | GA → director places the files (standalone)
```
- Standalone workspace: slug `<source-stem>-art`, only `.demo/<slug>/{art/, project.json, qa-art.md}`. No `brief.md`, `demo.yaml` or `.demo.applied.json`; the director never calls `config.py` and keeps the render-engine and install answers in STATE.md.
- Missing or empty source doc → `needs-input`, nothing generated.
- Remotion declined → SVG-only art (`png: null`, `missing_png`); the handoff is `needs-input` and the gate offers the install.

## 3. scene-automator ↔ capture-operator boundary

| Concern | scene-automator | capture-operator |
|---|---|---|
| App actions, selectors, natural pauses | owns | never edits |
| `mark()` for clicks and sensitive bboxes | calls in script | collects into `#events` |
| Recording on/off, fps, resolution, viewport, DND | does not touch | owns (recorder adapter) |
| Run script | dry-run, no recording | real run with recording |
| Step / selector failure | fixes it | stops, returns `blocked` with log + screenshot |
| Environment failure (timeout, device, network) | — | retries max 2, then reports |

```
RECORD confirmation → automator writes the script and rehearses (acts on the real app) → operator records → media/*.raw.* + #events
```
Both briefs carry: recording confirmed, account/data, device, and three id lists, each only from the **user's** answer:

| List (flag) | Meaning |
|---|---|
| approved (`run --record --approved ids`) | perform while recording |
| rehearse (`--rehearse-danger ids`) | also perform in rehearsal; only when the user explicitly agreed to it happening twice |
| repeat (`--repeat ids`) | perform again an id already in `run/performed.json`; a fresh answer each time |

- Consequential steps (send / pay / delete / post, and keys that submit) are never stored as approved in a script and never invented. Android marks them `danger` in `flow.json`; scripts call `ctx.danger(id, kind)`.
- A rehearsal stops before the first such step (`REHEARSED up to ..; not rehearsed: ..`): it and everything after it runs for the first time while recording.
- A refusal (exit 2, `error_class: approval`, `performed: [ids]`) → the director asks the user, never decides.
- capture-operator and privacy look at the transition sheets (android).

Android (details: `platform-automation` `references/flow.md`):
```
script    .demo/<slug>/flow.json
runner    scripts/flow_run.py <flow.json> check | preflight | run [--record] [--from] [--to] [--approved ids]
exit      0 ok · 2 bad flow or approval refusal · 10 step · 20 environment
          20 with "record this scene again" → capture-operator records it with --from (ask first when it holds a consequential step)
run/      steps.jsonl sheet.png sensitive.json summary.json events.json transitions-NN.png
          partial.json: after a failed record, the scenes --from builds on
          events.json still holds the last complete result then: check summary.json `ok`
media/    take-N.raw.mp4
```
Other platforms: `scenes.<platform>.*`, recorded without voice. Shared contract (`mark()`, recorder adapters): skill `platform-automation`.

## 4. Writing a brief

Every agent starts cold and sees only the brief.

```
Slug: <slug> · Pipeline: <name> · Step: <n — name> · Scene(s): <sNN or all>
Goal: <what this step must produce>
Read: <.demo/ files, project.json keys, code/app paths>
Write: <the files / keys it owns for this step>
Python: python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py --python   (prints the toolkit interpreter; use it for all toolkit code)
Constraints: <names of the `demo.yaml` fields the step needs (e.g. platform, voice.language), finding IDs to fix, gates passed, features approved for install>
User's language: <language>
```

- Name files and keys, never "the above" or a summary.
- Do not paste `demo.yaml` values: the agent reads them itself with `config.py get`.
- `templates/brief.md` is the demo brief (strategist's prose), not this work order.

## 5. Handoff

Every agent ends with:

```
### Handoff · <agent>
status: done | needs-input | blocked
wrote: <paths / project.json#key>
facts: <key numbers: scenes, seconds, words, drift ms, LUFS>
next: <agent or user>
notes: <issues; questions with options + recommended default>
```

- **Handoff truth:** after every `project.py set`, quote the printed line (`<key> version N (<path>)`) in `facts`; never claim a write without it.
- **Evidence rule:** a `wrote:` claim about media (raw clips, finals) comes with ffprobe w x h @ fps + duration and a checked frame in `facts`.
- Director checks: `wrote:` is within the agent's allowed outputs and exists; the quoted version = `project.py --slug <slug> get <key> --version`. Mismatch, a path outside `.demo/<slug>/` or missing evidence → re-brief.
- What to do with each status: director file, **Read a handoff**.

## 6. Workspace

```
.demo/STATE.md  .venv/  toolkit.json  artifact_design/key_design_picker.html (director, style picker)
.demo/<slug>/
  brief.md  demo.yaml  app-map.md  storyboard.md  narration.md  qa.md  qa-art.md
  localization.md  narration.<voice.language>.md     (only when language ≠ voice.language)
  art/  <id>.svg  <id>.png  readme-snippet.md (standalone)
  scenes.<platform>.*  (android: flow.json  run/)
  project.json  .demo.applied.json
  media/  sNN.raw.*  sNN.vo.wav  final-16x9.mp4  final-9x16.mp4  final-1x1.mp4  final.vtt  thumb.png
```

- Only two kinds of video file: raw clips and finals. Blur, motion, captions and mix are instructions in `project.json`, not intermediate videos.
- Owners of files and keys: §1, column Writes. `art/`: art-designer only; the director copies from it into the repo after GA.
- voice-producer reads `narration.<voice.language>.md` when it exists.
- `.demo.applied.json` = snapshot written by `config.py apply`: director, full after G1 and G3, `--field` for a stage's answers.

**`demo.yaml`** (owned by **the user**; demo-strategist creates it, demo-director records each stage's decisions, every other agent only reads) controls the video. Allowed values and defaults: `${CLAUDE_PLUGIN_ROOT}/templates/demo.yaml`.

```
platform  length_s  formats  language
voice {engine, name, language, rate, lexicon}   motion {level}   music {enabled, file, style, duck_db}
captions {enabled, burn_in, layout, max_chars, band}
targets {lufs, true_peak, max_drift_ms, caption_offset_ms}   privacy {blur, real_data}   install {approved, declined}
```
- A value lives only there; agents read it, never copy it.
- `null` on `voice.engine`, `captions.enabled`, `music.enabled`, `motion.level`, `formats` = not decided: an agent that needs one returns `needs-input`.
- `voice.engine: none`, `captions.enabled: false`, `music.enabled: false` = that stage's output is not used, even if an old key exists.

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/config.py --slug <slug> <command>     # exit 2 on a bad file, with the line
  init | validate
  get <dotted.path>                    # JSON, defaults applied: get targets.max_drift_ms → 80
  pending [--stage S] [--json]         # undecided fields, options, recommended default
  diff [--json]                        # against .demo.applied.json: changed fields, keys to re-run, agent/gate to reopen (no snapshot = first run)
  apply [--field F ...]                # write the snapshot
  apply-lexicon (--text T | --file F | stdin) [--json]   # voice-producer only: TTS input with voice.lexicon substituted + `applied` list

python ${CLAUDE_PLUGIN_ROOT}/scripts/project.py --slug <slug> <command>    # locked and owner-checked; never edit project.json by hand
  get <key> [--version]                # version 0 = never set; `schema` is the format version, not the data version
  set <key> --as <agent> --file <json>
  keys                                 # every key with its version

python ${CLAUDE_PLUGIN_ROOT}/scripts/vo.py ...                             # JSON output; never hand-roll audio trimming
  trim IN OUT [--lead-ms 200 --trail-ms 150]
  join OUT IN... [--gap-ms 300 --edge-ms 50]
  check IN [--lead-max 200 --trail-max 150 --gap-max 500 --pause-ms N...]   # exit 1 on fail
```
- `--slug` finds the nearest `.demo/<slug>` above cwd and refuses to run from inside `.demo/` without one.
- voice-producer builds scenes with `vo.py`; render-engineer and sound-mixer check with it.
- A lexicon change re-runs voice, no confirmation.

**Dependency order** (`project.py deps <key>`):
```
art → privacy, motion, delivery
voice → timeline, captions, mix
events → blur (hiding on), timeline
timeline → motion, captions, mix
{blur, motion, captions, mix} → checks → delivery
length_s change: storyboarder → timeline → motion, captions, mix → checks → delivery; voice only if narration changes
```

**Render checks** (`#checks`; thresholds from `demo.yaml` `targets`/`captions`, defaults in skill `media-specs`):

| Check | Owner on failure |
|---|---|
| sync drift ≤`targets.max_drift_ms` (80) per scene | sync-editor |
| `targets.lufs` (−14) ±1 LUFS, ≤`targets.true_peak` (−1) dBTP | sound-mixer |
| every `sensitive` marker covered by `#blur` (`project.py check-blur`, geometric, no OCR); no markers and no `#blur` = pass | privacy |
| no unintended black/freeze | capture-operator |
| captions ≤`captions.max_chars` (42) chars/line, ≤`targets.caption_offset_ms` (200) off | caption-writer |
| total length ±10% of `length_s` | storyboarder |

## 7. /fix routing

| Symptom | Owner | Then re-run |
|---|---|---|
| Audio/video out of sync; bad `segments` or another scene's footage (`check-timeline`, `check-blur`) | sync-editor | render → qa |
| Email, name, amount still visible (video) | privacy | render → qa |
| Wrong click, UI changed, scene broken, flow step failure, missed sensitive item | scene-automator | **RECORD** first → capture → (blur ∥ timeline) → **G2** → motion → render → qa |
| Black frame, freeze, bad recording | capture-operator | **RECORD** first → (blur ∥ timeline) → **G2** → motion → render → qa |
| Wrong translation, UI term, on-screen text language | localizer → voice-producer | timeline → (motion ∥ captions ∥ mix) → render → qa |
| Wrong or awkward narration or Band copy | scriptwriter → (localizer) → voice-producer (voice on) | timeline → (motion ∥ captions ∥ mix) → render → qa |
| Caption wrong or off | caption-writer | render → qa |
| Music too loud, voice too quiet, LUFS off | sound-mixer | render → qa |
| Zoom in wrong place, missing callout or speed label | motion-designer | render → qa |
| Wrong key art, title/end/thumbnail art | art-designer | privacy → demo-qa (art) → art approval → motion → render → qa → G3 → packager |
| Wrong look or style of key art (user wants a different style) | director: style question again (re-pick, list shown with current choice marked; not a finding, 3-round cap restarts), then art-designer redoes all items | privacy → demo-qa (art) → art approval → motion → render → qa → G3 → packager |
| Private data visible in key art | art-designer (the `#privacy.art` finding) | privacy → demo-qa (art) → art approval → motion → render → qa → G3 → packager |
| Changed `demo.yaml` (user edited it) | director runs `config.py validate` + `diff` | from the earliest owner `diff` lists, then downstream keys → render → qa |

- **Art approval** in these rows: the new previews and the `qa-art.md` verdict in one question. `approve` → motion; `edit art` → art-designer again; `keep previous art` restores nothing and ends the fix. G3 still follows the render.
- `blur` in these rows applies only when hiding is on. A user who names private data in a finished video turns it on: record the item in `privacy.blur` first.
- A narration change (scriptwriter or localizer) needs the text confirmation. Every render ends at G3.
- Owner unclear, or two plausible → ask the user with options, do not guess.
- Re-run only the owner and the keys downstream of it (§6 dependency order), never the whole pipeline.
- One STATE.md line per fix (symptom, owner, result). Same defect after 2 attempts → stop and report.
- `/rerecord` and `/revoice` are shortcuts when the cause is known.

## 8. Toolkit

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py <one of>     # never prompts; installs into .demo/, records .demo/toolkit.json
  --list                               # catalog
  --check [features]                   # installed / missing / blocked
  --plan <features>                    # what, how many MB
  --install <features>                 # only after approval; .venv, remotion/, appium/ (macOS desktop only)
  --options [voice|render] [--json]    # alternatives per job, recommended first, and the demo.yaml field that records the choice
  --stage [name] | --stages            # read-only: what a stage needs, alternatives, suggested --plan
      [--platform P] [--choose cap=value] [--with feature] [--json]
  --python                             # toolkit interpreter path; never hard-code .demo/.venv/...
```

| Feature | Gives |
|---|---|
| `capture` | web recording (Playwright Chromium) + bundled ffmpeg; needed for every platform |
| `capture-desktop` / `capture-android` / `capture-ios` | desktop (pywinauto / Appium Mac2), Android (`adb` + `scripts/mobile_driver.py`, scrcpy; nothing downloaded), iOS (Simulator via AXe + simctl; macOS + Xcode only, else `blocked`) |
| `voice-edge` (default) / `voice-kokoro` / `voice-elevenlabs` | free online TTS / offline, heavy (torch) / paid, needs `ELEVENLABS_API_KEY` |
| `captions` | word-level timing (faster-whisper) |
| `mix` | ducking and loudness normalisation |
| `blur` | moving-region blur for the ffmpeg fallback renderer (OpenCV) |
| `remotion` (default) / `motion-basic` | render engine for every pipeline: Remotion, all motion levels (Node ≥18, ~550 MB, `.demo/remotion/`) / ffmpeg fallback, motion none + basic only (0 MB) |
| `package` | thumbnails |

Where several features do the same job the user picks; no agent hard-codes one:

| Capability | demo.yaml | Values (features) |
|---|---|---|
| `voice` | `voice.engine` | `edge` (`voice-edge`) · `kokoro` · `elevenlabs` · `recorded` (no feature) · `none` (no voice) |
| `render` | `install.approved` / `install.declined` (`remotion`) | `remotion` (recommended) · `ffmpeg` (`motion-basic`, motion none/basic only) |

- A feature not in `--list` is not installed by the script → report `blocked`, do not improvise.
- Blur coverage needs no tool choice: `project.py check-blur` is the only check, no OCR.
- A new alternative = a `CATALOG` entry with `capability` and its `CAPABILITIES` value.
- Stage `art` needs the render choice (`remotion` for PNG).

**Just-in-time flow:** nothing is installed at the start of a pipeline or before a step needs it, Remotion included. Steps and fallbacks: director file, **Tools, just in time**.

## 9. Resume

`.demo/STATE.md` is the director's file. `/demo-studio:run` with no argument, or a new session:
1. Read STATE.md.
2. Run `config.py validate`, then `diff` (director file, **Start or resume**): invalid → show the errors and stop; changed fields → invalidate the listed keys and gates, restart at the earliest owner `diff` names.
3. Check the listed outputs exist (`project.py keys` for keys).
4. Continue at the first step not `done`.

- Approved gates are not asked again; a changed input (`demo.yaml` field, storyboard, narration, scene) invalidates the approvals and keys downstream of it.
- The recording gate is `G2 recording`. An older bare `G2: approved` is the storyboard approval only (storyboard and narration in the old order): the recording still gets its G2.
- STATE.md and the files on disk disagree → trust the files, tell the user, fix STATE.md.
- Pipelines never commit or push.
