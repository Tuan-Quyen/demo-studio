---
description: "Add an aspect-ratio variant or a shorter cut"
argument-hint: "<ratio 9:16|1:1|16:9 and/or target length>"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the cut pipeline for: $ARGUMENTS

Empty request → ask for ratio and/or length, then stop. No new recording.

1. New ratio → record `formats` in `demo.yaml` (user-approved), run `config.py diff`; art re-runs only for the new ratios.
2. Shorter cut → agree with the user which scenes to drop, then sync-editor updates `#timeline`.
3. motion-designer updates `#motion` (safe areas, reframing); caption-writer updates `#captions` when captions are on.
4. render-engineer → new `final-*.mp4` + `#checks`; demo-qa.
5. **G3: show the result, wait for approval.**

Rules: the director file and `run-kits` apply (briefs, handoffs, tools just in time). No recording, render or install without its gate or approval. Do not commit or push.
