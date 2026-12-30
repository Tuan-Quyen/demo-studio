---
description: "Re-shoot scenes after a UI change, then re-render"
argument-hint: "<scene ids and what changed>"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the rerecord pipeline for: $ARGUMENTS

Empty request → ask which scenes changed, then stop.

1. **RECORD confirmation** for those scenes first (director file; a consequential step is asked again).
2. scene-automator fixes them → dry-run PASS → capture-operator re-shoots only those scenes (→ privacy when hiding is on) → **G2** for them.
3. sync-editor → (motion-designer ∥ caption-writer ∥ sound-mixer, those that apply) → render-engineer → demo-qa.
4. **G3: show the result, wait for approval.**

Text and voice are not rewritten unless a scene no longer fits them (sync-editor flags it; ask the user).

Rules: slug, STATE.md, briefs and handoffs follow the director file and the `run-kits` skill. Tools just in time: right before a step, if `setup_tools.py --stage <name>` is not ready, the director briefs toolsmith `suggest` for that stage, asks the user, then toolsmith `install` (director file, **Tools, just in time**); install nothing for later stages. Never record, render or install without the gate or approval named above. Do not commit or push.
