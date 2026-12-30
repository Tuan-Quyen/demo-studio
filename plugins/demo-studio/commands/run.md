---
description: "Any demo-video request: the director picks the pipeline (empty = resume)"
argument-hint: "[request]"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the right pipeline for: $ARGUMENTS

Empty `$ARGUMENTS` → read `.demo/STATE.md`, run `config.py --slug <slug> validate` then `diff` (changed `demo.yaml` fields invalidate the keys and approvals `diff` lists), show where the work stands (stage, decisions), resume at the recorded step (or the earliest invalidated one). Otherwise classify the request:

- new video from scratch → `new` · only brief and storyboard → `script` · approved storyboard to film and render → `shoot`
- marketing images (hero, social, pipeline, roster) from a doc such as README.md, no video → `art`
- UI changed in a scene → `rerecord` · wording, voice or language, or adding a voice → `revoice` · extra aspect ratio or shorter cut → `cut`
- edited `demo.yaml` or something wrong in a finished video → `fix` (director runs `config.py diff`) · inspect an existing video → `review` · tools → `tools` · progress → `status`

State the chosen pipeline in one line, then follow that command's steps (see `${CLAUDE_PLUGIN_ROOT}/skills/run-kits/SKILL.md` §2). Unclear → ask one question with options and a recommended default. Gates: per chosen pipeline.

Rules: slug, STATE.md, briefs and handoffs follow the director file and the `run-kits` skill. Tools just in time: right before a step, if `setup_tools.py --stage <name>` is not ready, the director briefs toolsmith `suggest` for that stage, asks the user, then toolsmith `install` (director file, **Tools, just in time**); install nothing for later stages. Never record, render or install without the gate or approval named above. Do not commit or push.
