---
description: "Change narration text, voice or language, then re-render"
argument-hint: "<what to change>"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the revoice pipeline for: $ARGUMENTS

Empty request → ask what to change, then stop. Never a re-record: the footage stays.

1. Record the change in `demo.yaml`, run `config.py diff`. Adding a voice or switching engine → ask the engine first (edge recommended, recorded, kokoro, elevenlabs), record it, then `config.py pending --stage voice` for the rest.
2. Text missing or changed → scriptwriter edits `narration.md`; languages differ → localizer re-translates the changed scenes. **Text confirmation: show the diff.**
3. `diff` lists `art` → art sub-pipeline (style question only when `#art.style` is missing).
4. voice-producer (voice on) → sync-editor → motion-designer ∥ caption-writer ∥ sound-mixer (those that apply) → render-engineer → demo-qa.
5. **G3: show the result, wait for approval.**

Rules: the director file and `run-kits` apply (briefs, handoffs, tools just in time). No recording, render or install without its gate or approval. Do not commit or push.
