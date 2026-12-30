---
description: "Change narration text, voice or language, then re-render"
argument-hint: "<what to change>"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the revoice pipeline for: $ARGUMENTS

Empty request → ask what to change, then stop. Never a re-record: the footage stays.

1. Record the change in `demo.yaml` and run `config.py diff`. Adding a voice or switching engine: ask the engine first (edge recommended, recorded, kokoro, elevenlabs), record it, then `config.py pending --stage voice` for the rest.
2. Text missing or changed → scriptwriter edits `narration.md`; when `language` differs from `voice.language`, localizer re-translates the changed scenes. **Text confirmation: show the diff.**
   If `diff` lists `art`, run the art sub-pipeline; the style question (director step 0) is asked only when `#art.style` is missing.
3. voice-producer (voice on) → sync-editor → motion-designer ∥ caption-writer ∥ sound-mixer (those that apply) → render-engineer → demo-qa.
4. **G3: show the result, wait for approval.**

Rules: slug, STATE.md, briefs and handoffs follow the director file and the `run-kits` skill. Tools just in time: right before a step, if `setup_tools.py --stage <name>` is not ready, the director briefs toolsmith `suggest` for that stage, asks the user, then toolsmith `install` (director file, **Tools, just in time**); install nothing for later stages. Never record, render or install without the gate or approval named above. Do not commit or push.
