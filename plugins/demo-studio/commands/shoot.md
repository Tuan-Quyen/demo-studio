---
description: "From an approved storyboard to the rendered, QA-checked video"
argument-hint: "[slug]"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the shoot pipeline for: $ARGUMENTS

Needs an approved storyboard (`storyboard.md` Approval; an older bare `G2: approved` line counts here, never as `G2 recording`). Missing or unapproved → say so and point to `/demo-studio:script`; stop.

Stages 2-8 of `run-kits` §2, each asking its own choices when it starts: **RECORD confirmation** → scene-automator → capture-operator (→ privacy when hiding is on) → **G2** (recorded draft) → captions → voice → sync-editor → effects + art approval → music → motion-designer ∥ caption-writer ∥ sound-mixer → render-engineer → demo-qa → **G3** → packager.

Rules: slug, STATE.md, briefs and handoffs follow the director file and the `run-kits` skill. Tools just in time: right before a step, if `setup_tools.py --stage <name>` is not ready, the director briefs toolsmith `suggest` for that stage, asks the user, then toolsmith `install` (director file, **Tools, just in time**); install nothing for later stages. Never record, render or install without the gate or approval named above. Do not commit or push.
