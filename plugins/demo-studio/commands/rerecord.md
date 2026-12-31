---
description: "Re-shoot scenes after a UI change, then re-render"
argument-hint: "<scene ids and what changed>"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the rerecord pipeline for: $ARGUMENTS

Empty request → ask which scenes changed, then stop.

1. **RECORD confirmation** for those scenes first; a consequential step is asked again.
2. scene-automator fixes them → dry-run PASS → capture-operator re-shoots only those scenes (→ privacy when hiding is on) → **G2** for them.
3. sync-editor → (motion-designer ∥ caption-writer ∥ sound-mixer, those that apply) → render-engineer → demo-qa.
4. **G3: show the result, wait for approval.**

Text and voice stay unless a scene no longer fits them (sync-editor flags it; ask the user).

Rules: the director file and `run-kits` apply (briefs, handoffs, tools just in time). No recording, render or install without its gate or approval. Do not commit or push.
