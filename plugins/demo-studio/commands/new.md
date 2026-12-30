---
description: "Make a new demo video from scratch (brief to final render)"
argument-hint: "<what to demo, audience, platform>"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the new pipeline for: $ARGUMENTS

Empty request → ask what to demo, then stop. Create slug and `.demo/<slug>/` from `${CLAUDE_PLUGIN_ROOT}/templates/`, set STATE.md. Config check and stage routine: director file. Ask each choice only when its stage starts (`config.py pending --stage <stage>`).

1. **content** — demo-strategist → `brief.md`, `demo.yaml` (platform, length). **G1.**
2. **prepare** — app-scout → `app-map.md`; storyboarder → `storyboard.md`.
3. **record** — **RECORD confirmation** (before anything runs on the app) → scene-automator → capture-operator (→ privacy when the user named something to hide). **G2: the user approves the recorded draft.**
4. **captions** — scriptwriter → (localizer) when text is needed → **text confirmation**.
5. **voice** — voice-producer (samples first); skipped with `voice.engine: none`.
6. **timing** — sync-editor.
7. **effects** — motion level, engine, ratios, style → art sub-pipeline (art-designer → privacy → demo-qa) → **art approval**.
8. **music** — ask; then motion-designer ∥ caption-writer (captions on) ∥ sound-mixer (voice or music).
9. **output** — render-engineer → demo-qa → **G3** → packager. A failed check or QA FAIL goes to the owner, then render and QA again (same finding 3 rounds → ask the user).

Rules: slug, STATE.md, briefs and handoffs follow the director file and the `run-kits` skill. Tools just in time: right before a step, if `setup_tools.py --stage <name>` is not ready, the director briefs toolsmith `suggest` for that stage, asks the user, then toolsmith `install` (director file, **Tools, just in time**); install nothing for later stages. Never record, render or install without the gate or approval named above. Do not commit or push.
