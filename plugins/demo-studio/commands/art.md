---
description: "Make marketing images (SVG + PNG) from a source doc, privacy-audited and QA-checked, then place them in the repo"
argument-hint: "<source doc, e.g. README.md>"
disable-model-invocation: true
---

Act as demo-director: read `${CLAUDE_PLUGIN_ROOT}/agents/demo-director.md` and run the art pipeline for: $ARGUMENTS

Source doc missing, empty or not given → ask for its path, then stop; generate nothing. No video here: no `brief.md`, `demo.yaml`, `.demo.applied.json`, storyboard, voice or recording; never call `config.py`.

Setup: slug `<source-stem>-art` (README.md → `readme-art`); state and install answers go in `.demo/STATE.md`.
```
python ${CLAUDE_PLUGIN_ROOT}/scripts/project.py --slug <slug> init
.demo/<slug>/   art/  project.json  qa-art.md      # nothing else
```

Steps (details: director file, **Art sub-pipeline**):
0. **Style** — style question, once per run; skipped when the request names valid codes or keywords, or `#art.style` is set.
1. **Tools** — stage `art`; not ready → ask: install Remotion for PNG / SVG-only (`png: null`, stated at GA with an install offer).
2. **Art** — art-designer → `art/hero`, `pipeline`, `roster`, `social` (`.svg` + `.png`), `art/readme-snippet.md`, `#art`. Every text traces to a repo file (`texts[].from`), never invented.
3. **Audit** — privacy (check only) → `#privacy.art`.
4. **QA** — demo-qa in art mode → `qa-art.md`. FAIL → the finding's owner fixes, then steps 3-4 again; same finding 3 rounds → ask the user.
5. **GA: show the previews (PNG, else SVG), the `qa-art.md` verdict and the target files; wait for the answer.** Options: approve and place / edit art / keep in `.demo/` only. A different style → step 0 again (**Re-pick**).
6. **Place** — director, only after "approve and place": copy the `#art.repo.files` (to `docs/images/`), insert the snippet into the source doc, check its links, report the changed files (director file, **Placement**).

Rules: the director file and `run-kits` apply (briefs, handoffs, tools just in time). Never render, install or copy files into the repo without its gate or approval. Do not commit or push.
