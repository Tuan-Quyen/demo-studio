---
description: "Add an aspect-ratio variant or a shorter cut"
argument-hint: "<ratio 9:16|1:1|16:9 and/or target length>"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the cut pipeline for: $ARGUMENTS

Empty request → ask for ratio and/or length, then stop. No new recording. A new ratio is a `formats` change: the director records it in `demo.yaml` (user-approved) and runs `config.py diff` (art: only the new ratios).

1. Shorter cut → agree which scenes to drop with the user first, then sync-editor updates `#timeline`.
2. motion-designer updates `#motion` (safe areas, reframing); caption-writer updates `#captions` when captions are on.
3. render-engineer → new `final-*.mp4` + `#checks`; demo-qa.
4. **G3: show the result, wait for approval.**

Rules: slug, STATE.md, briefs and handoffs follow the director file and the `run-kits` skill. Tools just in time: right before a step, if `setup_tools.py --stage <name>` is not ready, the director briefs toolsmith `suggest` for that stage, asks the user, then toolsmith `install` (director file, **Tools, just in time**); install nothing for later stages. Never record, render or install without the gate or approval named above. Do not commit or push.
