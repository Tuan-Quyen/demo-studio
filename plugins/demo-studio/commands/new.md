---
description: "Make a new demo video from scratch (brief to final render)"
argument-hint: "<what to demo, audience, platform>"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the new pipeline for: $ARGUMENTS

Empty request → ask what to demo, then stop. Create the slug, `.demo/<slug>/` from `${CLAUDE_PLUGIN_ROOT}/templates/`, and STATE.md. Ask each choice only when its stage starts (director file, **Stage by stage**).

1. **content** — demo-strategist → `brief.md`, `demo.yaml` (platform, length). **G1.**
2. **prepare** — app-scout → `app-map.md`; storyboarder → `storyboard.md`.
3. **record** — **RECORD confirmation** (before anything runs on the app) → scene-automator → capture-operator (→ privacy when hiding is on). **G2: the user approves the recorded draft.**
4. **captions** — scriptwriter → (localizer) when text is needed → **text confirmation**.
5. **voice** — voice-producer (samples first); skipped with `voice.engine: none`.
6. **timing** — sync-editor.
7. **effects** — motion level, engine, ratios, style → art sub-pipeline → **art approval**.
8. **music** — ask; then motion-designer ∥ caption-writer (captions on) ∥ sound-mixer (voice or music).
9. **output** — render-engineer → demo-qa → **G3** → packager. Failed check or QA FAIL → its owner, then render and QA again (same finding 3 rounds → ask the user).

Rules: the director file and `run-kits` apply (briefs, handoffs, tools just in time). No recording, render or install without its gate or approval. Do not commit or push.
