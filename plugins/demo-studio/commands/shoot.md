---
description: "Film and render a demo video from an approved storyboard"
argument-hint: "[slug]"
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the shoot pipeline for: $ARGUMENTS

Needs an approved storyboard (`storyboard.md` Approval; an older bare `G2: approved` line counts here, never as `G2 recording`). Missing or unapproved → say so, run `/demo-studio:script` first, then continue here once the storyboard is approved.

Run stages 2-8 of `run-kits` §2, each asking its own choices when it starts:
```
RECORD confirmation → scene-automator → capture-operator (→ privacy when hiding is on) → G2 (recorded draft)
  → captions → voice → sync-editor → effects + art approval → music
  → motion-designer ∥ caption-writer ∥ sound-mixer → render-engineer → demo-qa → G3 → packager
```

Rules: the director file and `run-kits` apply (briefs, handoffs, tools just in time). No recording, render or install without its gate or approval. Do not commit or push.
