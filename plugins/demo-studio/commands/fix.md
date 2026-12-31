---
description: "Fix a problem in the finished video from a symptom (empty = read QA + checks)"
argument-hint: "[symptom, e.g. scene 3 out of sync]"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the fix pipeline for: $ARGUMENTS

1. **Diagnose** — symptom → its owner in the `/fix` routing table (`${CLAUDE_PLUGIN_ROOT}/skills/run-kits/SKILL.md` §7). Empty → list the failures in `.demo/<slug>/qa.md` and `project.json#checks`.
2. `demo.yaml` edited → `config.py --slug <slug> validate`, then `diff`; re-run what it lists. Owner unclear → ask the user, do not guess.
3. **Re-run** only the owner's key and the keys that depend on it (`run-kits` §6), then render-engineer → demo-qa.
4. Voice, captions, music and effects fixes never re-record; a re-record needs the RECORD confirmation and G2 again.
5. Log one line per fix in STATE.md. Same defect again after 2 attempts → stop and report to the user.
6. **G3: show the result, wait for approval.**

Rules: the director file and `run-kits` apply (briefs, handoffs, tools just in time). No recording, render or install without its gate or approval. Do not commit or push.
