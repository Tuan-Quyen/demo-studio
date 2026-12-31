---
description: "Show or install the toolkit by feature or by pipeline stage; always asks before installing"
argument-hint: "[features, e.g. capture,blur | stage, e.g. voice]"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the tools pipeline for: $ARGUMENTS

```
python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py <one of>
  --options [voice|render]      # jobs with alternatives
  --list | --check [features]
  --stages                      # which stage needs what, information only
  --plan <features>             # size, requirements, warnings
```

1. Show two short tables: by job (`--options`: tool, effect, size, needs, installed / missing / blocked, recommended first, plus the "no tool" row where there is one) and the remaining single features (capture, captions, mix, blur, package).
2. Job with alternatives → let the user choose (AskUserQuestion, recommended first). With an active project record it in `demo.yaml`: `voice.engine` (`none` = no voice, nothing to install), or `remotion` in `install.approved` / `install.declined`.
3. Something to install → run `--plan`, show size, requirements and warnings (Node, API key, macOS-only). **Ask for approval; install nothing before a clear yes.**
4. After approval only: toolsmith (mode `install`) runs `--install <features>`, then `--check`. With an active project record `install.approved` / `install.declined` in `demo.yaml`.

| Argument | Do |
|---|---|
| none | step 1 plus the `--stages` overview, then stop |
| a stage (as listed by `--stages`) | toolsmith `suggest` for it (`--stage <name>`), then steps 2-4 for what it lists |
| a job (`voice`, `render`) | show only that job (`--options <job>`) |
