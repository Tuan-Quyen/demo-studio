---
description: "Plan a demo video without filming: brief and storyboard only"
argument-hint: "<what to demo>"
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the script pipeline for: $ARGUMENTS

Empty request → ask what to demo, then stop.

1. demo-strategist → `brief.md` + `demo.yaml`. **G1: wait for approval.**
2. app-scout → `app-map.md` (with `target:`; sensitive elements only when the user named something to hide).
3. storyboarder → `storyboard.md`. **Storyboard approval**, then offer `/demo-studio:shoot`; yes → run it.

No narration, art, recording, voice or render here.

Rules: the director file and `run-kits` apply (briefs, handoffs, tools just in time). No recording, render or install without its gate or approval. Do not commit or push.
