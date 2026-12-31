---
description: "Any demo-video request: the director picks the pipeline (empty = resume)"
argument-hint: "[request]"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the right pipeline for: $ARGUMENTS

**Empty → resume:**
1. Read `.demo/STATE.md`, run `config.py --slug <slug> validate`, then `diff` (changed `demo.yaml` fields invalidate the keys and approvals it lists).
2. Show where the work stands (stage, decisions).
3. Resume at the recorded step, or the earliest invalidated one.

**Otherwise classify the request:**

| Request | Pipeline |
|---|---|
| new video from scratch | `new` |
| only brief and storyboard | `script` |
| approved storyboard to film and render | `shoot` |
| marketing images (hero, social, pipeline, roster) from a doc such as README.md, no video | `art` |
| UI changed in a scene | `rerecord` |
| wording, voice or language, or adding a voice | `revoice` |
| extra aspect ratio or shorter cut | `cut` |
| edited `demo.yaml`, or something wrong in a finished video | `fix` |
| inspect an existing video | `review` |
| tools | `tools` |
| progress | `status` |

State the chosen pipeline in one line, then follow its command's steps and gates (`${CLAUDE_PLUGIN_ROOT}/commands/<name>.md`, `run-kits` §2). Unclear → ask one question with options and a recommended default.

Rules: the director file and `run-kits` apply (briefs, handoffs, tools just in time). No recording, render or install without its gate or approval. Do not commit or push.
