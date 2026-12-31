# Demo Studio

<img src="docs/images/hero.png" alt="Demo Studio: a team of 19 agents. Privacy-safe demo videos for web, desktop, Android and iOS, with voice, captions and music as you choose. You approve at three gates." width="100%">

A [Claude Code](https://claude.com/claude-code) plugin: a team of 19 agents that plans, records, edits and packages privacy-safe demo videos for **web, desktop, Android and iOS** apps, and makes marketing images (SVG + PNG) from a doc such as this README.

- You describe what to demo; the team writes the brief and storyboard, then records the app.
- It adds what you choose: captions, voice-over, motion, music. Each choice is asked when its stage starts.
- It renders 16:9 / 9:16 / 1:1, checks the result and packages it. You approve at three gates.

This repo is a plugin marketplace (`demo-record-teams`) that ships one plugin: `plugins/demo-studio/` (v0.5.1).

## Install

```
/plugin marketplace add <path-to-this-repo or owner/repo>
/plugin install demo-studio@demo-record-teams
```

## Requirements

| Need | When |
|---|---|
| Python 3.10+ | always (the scripts are stdlib-only) |
| ffmpeg | bundled with the `capture` toolkit feature; no system install needed |
| Node.js >= 18 | for the default render engine (Remotion; without Node the ffmpeg fallback renders basic motion) and macOS desktop capture (Appium Mac2) |
| macOS + Xcode + [AXe](https://github.com/cameroncooke/AXe) | only for iOS (`capture-ios`, Simulator only); on other systems it reports `blocked` |
| `adb` on PATH | only for Android |
| Remotion (via Node) | only for the PNG half of key art; without it `/demo-studio:art` produces SVG-only images |
| `ELEVENLABS_API_KEY` | only for the paid `voice-elevenlabs` option |

## Quick start

```
/demo-studio:new Show how a new user creates a project in Acme Tasks, for first-time admins, web
/demo-studio:shoot      # you already have an approved storyboard
/demo-studio:run        # no argument: resume from .demo/STATE.md
```

Each stage asks its choices when it starts, recommended first. You can answer "use the recommended choices for the remaining stages".

| Stage | What you decide then | Then |
|---|---|---|
| 1 content | goal, audience, platform, approximate length, flows | **G1**: approve the brief |
| 2 record | RECORD confirmation: shot list, device, account, sample data, anything to hide (default: nothing), every send / pay / delete / post step (these act for real, once) | recording (and blur, if you named something), **G2**: approve the recorded draft |
| 3 captions | text on screen or not: sidecar, overlay, band or step band; language; colours | you confirm the text |
| 4 voice | voice or not; engine; voice from samples; rate | (confirm the text if not done) |
| 5 timing | nothing, unless the result is far from the wanted length | |
| 6 effects | motion level, render engine, aspect ratios, key-art style | you approve the art |
| 7 music | music or not, your own file, level | |
| 8 output | nothing | **G3**: approve the finals, then packaging |

- The app is recorded **before** captions and voice; clips are fitted to them afterwards. Voice, captions, music and effects never re-record it.
- `/demo-studio:art` (no video) has one gate, `GA`: you approve the images before anything is copied into your repo.

<img src="docs/images/pipeline.png" alt="Pipeline order, one character per stage: brief, gate G1, app-map, storyboard, RECORD confirmation, scene scripts, capture, blur, gate G2, narration (+ localize), voice, timeline, key art, then motion, captions and mix in parallel, render, QA, gate G3, packaging. You approve at three gates and choose captions, voice and music stage by stage.">

```
brief ─G1─▶ app-map ─▶ storyboard ─▶ RECORD confirmation ─▶ scene scripts ─▶ capture ─▶ (blur) ─G2─▶
  narration / band copy (+ localize) ─▶ voice ─▶ timeline
  ─▶ key art (style question ─▶ art-designer ─▶ privacy audit ─▶ demo-qa)
  ─▶ (motion ∥ captions ∥ mix) ─▶ render ─▶ QA ─G3─▶ package
```

- Android scenes are a declarative `flow.json` run by `scripts/flow_run.py`; other platforms use scene scripts.
- Web recordings are 25 fps at the viewport size (a Playwright limit); the render upscales and keeps the source fps.

## Commands

All are `/demo-studio:<name>`. Claude can also start or chain them itself; your approval gates always apply.

| Command | Purpose |
|---|---|
| `run [request]` | Any demo-video request; the director picks the pipeline. Empty = resume. |
| `new <what, audience, platform>` | Make a video from scratch, brief to final render (G1, G2, G3). |
| `script <what to demo>` | Pre-production only: brief and storyboard (G1, storyboard approval). |
| `shoot [slug]` | From an approved storyboard to the rendered, QA-checked video (G2, G3). |
| `rerecord <scenes and what changed>` | Re-shoot scenes after a UI change, then re-render. |
| `revoice <what to change>` | Change or add narration, voice or language, then re-render; never re-records. |
| `cut <ratio and/or length>` | Add an aspect-ratio variant (9:16, 1:1, 16:9) or a shorter cut. |
| `fix [symptom]` | Fix a problem in the finished video; empty = read QA report and render checks. |
| `review <video path or slug>` | Inspect an existing video without changing it. |
| `art <source doc>` | Marketing images (hero, pipeline, roster, social; SVG + PNG) from a doc such as `README.md`, privacy-audited and QA-checked. Asks the visual style first, and asks (GA) before placing files in `docs/images/` and the doc. No video. |
| `tools [features]` | Show or install the toolkit by feature; always asks first. |
| `status` | Show where the work stands (reads `STATE.md` only). |

## Agents

Only `demo-director` runs pipelines; the others each do one job and write only their own files. The director runs in your session, so it uses the model you picked there (opus recommended).

<img src="docs/images/roster.png" alt="A team of 19 agents, three per row, each with its character and one job: demo-director (highlighted, the only one that runs pipelines), toolsmith, demo-strategist, app-scout, storyboarder, scriptwriter, localizer, art-designer, voice-producer, scene-automator, capture-operator, privacy, sync-editor, motion-designer, caption-writer, sound-mixer, render-engineer, demo-qa, packager.">

| Agent | One job | Model |
|---|---|---|
| `demo-director` | Pick the pipeline, delegate, ask you at the gates, keep the resume point | opus |
| `toolsmith` | Suggests the tools a stage needs (read-only); installs only what you approved | haiku |
| `demo-strategist` | Audience, goal, message, CTA, flows; creates `demo.yaml` | sonnet |
| `app-scout` | Explore the app, check platform, map flows and selectors | sonnet |
| `storyboarder` | Scenes and shots: on-screen action, camera intent, duration | opus |
| `scriptwriter` | Narration per scene (and step band text) that fits the recording, in the source `language` | opus |
| `localizer` | When `language` differs from `voice.language`: translate narration and on-screen strings, UI-term glossary, lexicon proposals | sonnet |
| `voice-producer` | Text-to-speech per scene; measure durations | haiku |
| `scene-automator` | Scene scripts at natural pace (`flow.json` on Android); rehearsal | sonnet |
| `capture-operator` | Record the scripts unmodified; save raw clips and look at the footage | sonnet |
| `privacy` | Blur what you name (no fake data); audit key art for private data, never edit it | sonnet |
| `sync-editor` | Fit clips to the voice-over, else to the on-screen text: pad, trim, cut, speed | sonnet |
| `motion-designer` | Zoom/pan on clicks, highlights, spotlight, callouts, speed labels, title cards, device frames | sonnet |
| `caption-writer` | Word-timed captions | haiku |
| `sound-mixer` | Music, ducking, loudness (default -14 LUFS, -1 dBTP; set in `demo.yaml`) | haiku |
| `render-engineer` | One-pass render to 16:9, 9:16, 1:1; measure the result | sonnet |
| `demo-qa` | What machines cannot measure: spelling, broken UI, pacing, leaked personal data; PASS/FAIL. Art mode: Q1-Q10, including the chosen style | opus |
| `art-designer` | Marketing images from `brief.md` or a source doc: static SVG + PNG, text only from repo files; proposes where to place them | opus |
| `packager` | Thumbnail, chapters, title, description, delivery manifest | sonnet |

## Skills

Loaded by agents as needed; you do not call them.

| Skill | Holds |
|---|---|
| `run-kits` | Roster, pipelines, gates, handoffs, `/fix` routing |
| `voice-over` | Voice engines, pronunciation lexicon, speech rates, recording your own voice |
| `demo-storytelling` | Story structure, hook, CTA, length and word budgets |
| `platform-automation` | `mark()` contract, pace and rehearsal rules, one reference per platform |
| `motion-fx` | Motion levels, effect recipes, safe areas |
| `media-specs` | Encode specs, loudness, caption rules, render-check thresholds |
| `key-art` | Visual rules, checks (Q1-Q10), role characters, style catalogue (97 keywords in groups A-G, 12 core recipes) |

## Workspace

Everything lives in `.demo/` in your project:

```
.demo/
  STATE.md  toolkit.json  .venv/  remotion/
  artifact_design/key_design_picker.html      # style picker page
  <slug>/
    brief.md  demo.yaml  app-map.md  storyboard.md  narration.md  qa.md  qa-art.md
    art/  <id>.svg  <id>.png  readme-snippet.md  assets/   # assets = your approved character images or sheet + crops
    scenes.<platform>.*                       # Android: flow.json  run/
    project.json  .demo.applied.json
    media/  sNN.raw.*  sNN.vo.wav  final-16x9.mp4  final-9x16.mp4
            final-1x1.mp4  final.vtt  thumb.png
```

Only two kinds of video file exist: raw clips and finals. Blur, motion, captions and mix are instructions in `project.json`, not intermediate videos.

### `demo.yaml`: the video's properties (you own it)

- `.demo/<slug>/demo.yaml` holds everything you can tune; `brief.md` only prose (audience, goal, message, CTA, flows, out of scope).
- The strategist creates it from `templates/demo.yaml` (every field commented), the director records your decisions, other agents only read it.

```yaml
platform: null          # web | desktop | android | ios
length_s: null          # 5-600
language: null          # app UI language; null = same as voice.language
formats: null           # ["16:9", "9:16", "1:1"]; asked in the effects stage
voice:
  engine: null          # edge | kokoro | elevenlabs | recorded | none; asked in the voice stage
  name: null            # null = the engine's default voice
  rate: "+0%"           # -30%..+30%
  pitch: "+0Hz"         # -50Hz..+50Hz, edge only
  language: en          # narration and captions
  lexicon: {}           # written term -> spoken spelling; TTS input only, captions keep the written text
motion:
  level: null           # none | basic | cinematic; asked in the effects stage
music:
  enabled: null         # true | false; asked in the music stage
  file: null            # your track, a path inside the project
  style: null           # a note on the mood
  duck_db: -20          # music level under the voice
captions:
  enabled: null         # true | false; asked in the captions stage
  burn_in: false
  layout: overlay       # overlay | band | step_band (needs burn_in: true)
  max_chars: 42
  band:                 # step_band colours
    accent: "#FFC83D"
    from: "#0B1020"
    to: "#1B2540"
targets:
  lufs: -14
  true_peak: -1
  max_drift_ms: 80
  caption_offset_ms: 200
privacy:
  blur: []              # what to hide; default: nothing
  real_data: false      # true = hide all real people's data
install:
  approved: []          # toolkit features
  declined: []
```

- `null` on `voice.engine`, `captions.enabled`, `music.enabled`, `motion.level` or `formats` = not decided yet: you are asked at that stage, nothing is assumed.
- Older files still validate: `burn_in: true` counts as captions on, a set `music.style` or `music.file` as music on.
- `step_band` on 9:16: `config.py validate` warns that TikTok/Reels/Shorts buttons cover the band.

Edit it any time, then run `/demo-studio:run` or `/demo-studio:fix`:
1. The director validates the file and diffs it against the last snapshot (taken after G1, after a first decision and after every G3; no snapshot = first run).
2. It re-runs only what your change affects: `voice.*` re-runs voice and everything after it, `music.*` the mix; only `platform` re-records.
3. You confirm new or changed text.

```
python scripts/config.py --slug <slug> init | validate | get <dotted.path> | pending [--stage S] [--json] | diff [--json] | apply [--field F ...] | apply-lexicon (--text T | --file F | stdin) [--json]
python -m unittest discover -s scripts/tests     # tests
```

Stdlib only. The strict parser accepts plain maps, lists and scalars; anything else is an error with the line number.

### `project.json` key ownership

One owner per key. Writes go through `scripts/project.py`, which locks the file and rejects the wrong writer (exit 4). Never edit it by hand.

| Key | Owner | Key | Owner |
|---|---|---|---|
| `events` | capture-operator | `captions` | caption-writer |
| `voice` | voice-producer | `mix` | sound-mixer |
| `blur` | privacy | `checks` | render-engineer |
| `timeline` | sync-editor | `delivery` | packager |
| `motion` | motion-designer | `art` | art-designer |
| `privacy` | privacy (art audit) | | |

What re-runs when a key changes:

```
art       → privacy, motion, delivery
voice     → timeline, captions, mix
events    → blur, timeline
timeline  → motion, captions, mix
blur, motion, captions, mix → checks → delivery
length_s      (demo.yaml) → storyboarder → timeline → motion, captions, mix → checks → delivery   # voice only if the narration changes
voice.lexicon (demo.yaml) → voice and everything after it
```

```
python scripts/project.py deps voice                       # what to re-run if voice changes
python scripts/project.py owner blur                       # privacy
python scripts/project.py --slug <slug> keys
python scripts/project.py --slug <slug> check-blur         # blur covers every sensitive marker (exit 1 = gap)
python scripts/project.py --slug <slug> check-timeline     # timeline and segments are consistent (exit 0 ok, 1 problems)
python scripts/project.py --slug <slug> map-time --scene s01 --t 1300   # scene ms -> final-video ms
python scripts/flow_run.py .demo/<slug>/flow.json check | preflight | run [--record] [--approved ids] [--rehearse-danger ids] [--repeat ids]   # Android; exit 0, 2 (bad flow or missing approval), 10, 20
```

A timeline scene may carry `segments` (several speeds and cuts inside one scene); a speed-up or cut that needs it gets an on-screen label.

### Key-art style and characters

1. Before the style question the director rebuilds `.demo/artifact_design/key_design_picker.html` (`scripts/style_picker.py`): approximate previews of the recommended combos, the 12 core looks and every code. It works offline and sends nothing.
2. Click 1-3 codes (at most one per group) or a combo, copy the answer line and paste it into the chat.
3. Or reply R1-R3 (the recommended combos), describe a look, paste a reference link, or say skip. Each code is marked `[yes]` (exact) or `[approx]` (approximated in SVG).
4. No question if you name keywords or a style is already set; you can change the style at the gate. A run without a style stays valid.

Every style shows the roles as chibi characters:

| Characters | How |
|---|---|
| vector | drawn by art-designer in the chosen style |
| your own images, one per role | used only after you approve them; privacy checks each one |
| character sheet | see the steps below |

1. The director shows a prompt in the chat (no file).
2. You run it in ChatGPT or any image tool; the plugin never drives that tool for you.
3. You send back ONE image with every character, apart from each other, on a transparent or solid `#FF00FF` background.
4. After you approve the image and the role order, `scripts/art_assets.py split` cuts one PNG per character (exit 0 ok, 1 split failed: count or background, 2 bad input).

## Toolkit

Nothing is installed up front.
1. Right before a stage runs, the director checks what that stage needs.
2. If something is missing, toolsmith suggests the options for **that stage only**, recommended first, with size and effect.
3. **You are asked before any install.** Your choice is saved in `demo.yaml` (`voice.engine`, `install.approved`, `install.declined`), so you are not asked twice.
4. Installs go into `.demo/` (`.venv`, `remotion/`, `appium/` for macOS desktop) and are recorded in `.demo/toolkit.json`.
5. Declined features fall back: Remotion to the ffmpeg renderer with basic motion, word captions to sentence captions.

```
python scripts/setup_tools.py --list | --options [voice|render] | --stage [name] | --stages | --check [features] | --plan <features> | --install <features>
```

| Feature | What it gives | Size |
|---|---|---|
| `capture` | Web recording (Playwright Chromium) + bundled ffmpeg | ~250 MB |
| `capture-desktop` | Desktop window: pywinauto (Windows) / Appium Mac2 (macOS) | ~15 MB (Windows), ~270 MB (macOS) |
| `capture-android` | Android emulator/phone driven by `adb` (`mobile_driver.py`), recorded with scrcpy or adb | 0 MB (needs `adb`) |
| `capture-ios` | iOS Simulator driven by AXe + simctl (`mobile_driver.py`, macOS only; unverified) | 0 MB (needs Xcode, `axe`) |
| `voice-edge` | Microsoft Edge neural voices; online, free | ~5 MB |
| `voice-kokoro` | Kokoro TTS; fully offline, pulls PyTorch | ~2 GB |
| `voice-elevenlabs` | ElevenLabs voices; paid API | ~5 MB |
| `captions` | Word timing (faster-whisper), SRT/ASS | ~150 MB |
| `mix` | Music ducking, loudness normalisation | ~30 MB |
| `blur` | Moving-region blur for the ffmpeg fallback renderer (Remotion blurs by itself) | ~60 MB |
| `remotion` | Default render engine for every video: blur, motion (all levels), captions, audio in one pass | ~550 MB |
| `motion-basic` | Fallback renderer via ffmpeg filters (motion none/basic) | ~0 MB |
| `package` | Thumbnails, posters, covers | ~10 MB |

### Render engine (Remotion)

Every pipeline renders through one Remotion composition shipped in `plugins/demo-studio/remotion/` (`render.mjs` + `src/`). Agents only run it, never edit it:

```
node .demo/remotion/render.mjs --project .demo/<slug>/project.json --ratio 16x9 --out .demo/<slug>/media/final-16x9.mp4
     [--audio .demo/<slug>/media/render/mix.wav] [--burn-in] [--layout overlay|band|step_band]
     [--band-accent HEX --band-from HEX --band-to HEX] [--from-ms A --to-ms B | --still MS]

# key art: SVG layers, plus your approved character PNGs, to one PNG
node .demo/remotion/render.mjs --art --size WxH --layer FILE [--layer FILE.png@X,Y,W,H ...] --out FILE.png
```

```
python scripts/setup_tools.py --install remotion          # copy the source into .demo/remotion/, npm install, headless Chrome, then a render smoke test (90 s limit)
python scripts/setup_tools.py --check remotion            # also reports the copy as out of date after a plugin update; --install re-syncs it
python scripts/setup_tools.py --check remotion --smoke    # run the smoke test any time (plain --check does not launch Chrome)
```

- If the downloaded Chrome hangs (seen once on macOS, cause not confirmed), the install uses a copy in a per-user cache (about 300 MB more) and records it in `.demo/toolkit.json` and `.demo/remotion/.browser.json`.
- Cache: `demo-studio/chrome-headless-shell/` under `~/Library/Caches` (macOS), `%LOCALAPPDATA%` (Windows), `$XDG_CACHE_HOME` or `~/.cache` (Linux). `DEMO_STUDIO_BROWSER` overrides the browser.
- Any other failure stops the install with an OS hint (Linux: missing system libraries such as `libnss3`).
- Without Node, or with `remotion` declined: the ffmpeg fallback renders motion none/basic, and key art stays SVG-only.
- License: Remotion is free for individuals and companies of up to 3 people; larger companies need a [Remotion company license](https://www.remotion.dev/license).

## Fixing a finished video

```
/demo-studio:fix scene 3 out of sync    # no argument: read qa.md and the render checks
```

The director finds the one owner, re-runs only the dependent steps, re-renders and re-checks.

| Symptom | Owner |
|---|---|
| Audio/video out of sync | sync-editor |
| Email, name or amount still visible | privacy |
| Different look or style of key art | director re-asks the style, then art-designer redoes all items, privacy and demo-qa (art) |
| Wrong key art, or private data in it | art-designer, then privacy and demo-qa (art) |
| Wrong click, UI changed, scene broken, missed private item | scene-automator, then capture-operator (RECORD and G2 again) |
| Black frame, freeze, bad recording | capture-operator (RECORD and G2 again) |
| Wrong translation, UI term, on-screen text language | localizer, then voice-producer |
| Awkward narration or step band text | scriptwriter, (localizer), then voice-producer |
| Caption wrong or off | caption-writer |
| Music too loud, voice too quiet | sound-mixer |
| Zoom in the wrong place, missing callout | motion-designer |
| You edited `demo.yaml` | director runs `config.py diff`, then the owners it lists |

- Owner unclear: it asks you. Same defect after two attempts: it stops and reports.
- If you already know the cause, `/demo-studio:rerecord` and `/demo-studio:revoice` are shortcuts.

## Privacy

- Hiding is opt-in: record with test data and nothing is blurred.
- To hide, name items in `privacy.blur` or set `privacy.real_data: true`. They are **blurred, not replaced**: `privacy` never fakes or swaps content.
- With hiding on, scene scripts report the boxes with `mark()`, `privacy` checks the footage, and `demo-qa` looks for leaks by eye before G3.
- `project.py check-blur` proves by geometry, not OCR, that every `mark()`ed sensitive box is covered for its whole time on screen (a moving element: the whole path between two marks).
- Nothing runs on your app before the RECORD confirmation.
- Send / pay / delete / post steps run only with your approval of that step; inside a system share sheet every tap counts as one.
- A rehearsal stops before the first such step, so what follows runs for the first time while recording. Doing one in rehearsal or a second time needs your explicit answer.
- Android: a failed or interrupted recording keeps the last complete result.

## License

MIT. See [LICENSE](LICENSE).
