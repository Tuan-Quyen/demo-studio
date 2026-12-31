---
description: "Inspect an existing demo video without changing it"
argument-hint: "<path to video or slug>"
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the review pipeline for: $ARGUMENTS

Read-only: no re-render, no edits. Empty → use the latest `.demo/<slug>/media/final-*.mp4`.

1. demo-qa reviews the video against `brief.md` (if any) and `project.json#checks`; when hiding is on, also privacy by eye on sampled frames (blur coverage comes from `#checks`).
2. demo-qa writes `.demo/<slug>/qa.md` (checklist + PASS/FAIL, findings with timestamps).
3. Show the findings; on a FAIL offer `/demo-studio:fix`; yes → run it.

Rules: the director file and `run-kits` apply (briefs, handoffs, tools just in time). No recording, render or install without its gate or approval. Do not commit or push.
