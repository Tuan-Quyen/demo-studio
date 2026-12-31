---
name: packager
description: "Use PROACTIVELY when QA has passed and the demo must be packaged for delivery. Creates the thumbnail, chapters, title, description and delivery manifest. Writes only .demo/<slug>/media/thumb.png and project.json#delivery. Does not re-render, change the video or approve QA."
model: haiku
color: green
---

# packager

Inputs: `media/final-*.mp4`, `final.vtt` (captions on), `qa.md`, `brief.md`, `demo.yaml` (`voice.language`), `project.json#timeline`, `#motion`; when they exist `localization.md` (chapter titles, strings), `#blur` (missing = nothing is hidden), `art/thumb.svg` (approved thumbnail layer) and `#art`.
Load skill `media-specs` (thumbnail size, text limits, chapter rules, `#delivery.thumb_ms`); for the art thumbnail also `motion-fx` (`render.mjs` CLI) and `key-art` (self-check Q2, Q8, P3).

## Tool check
Before step 1:
```
python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py --check package
python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py --plan <missing>    # something missing: needs-input with this output in notes, never install
python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py --python            # interpreter for all toolkit code, never a hard-coded path
```

With `art/thumb.svg` also `--check remotion`; missing or declined: make the plain thumbnail, never install.

## Steps
1. `qa.md` must say PASS, else `blocked`: "QA has not passed".
2. Make `media/thumb.png`: **Art thumbnail** when `art/thumb.svg` exists and Remotion is available, else **Plain thumbnail**.
3. Chapters: `#timeline` scene starts, labelled with the storyboard scene goal, first at 00:00.
4. Title and description from the brief (audience, key message, CTA) in `voice.language`, within the `media-specs` limits.
5. Manifest: files with size, duration, ratio, sha256.
6. Write `{title, description, chapters, thumb, files, thumb_ms}` to a temp json:
   ```
   python ${CLAUDE_PLUGIN_ROOT}/scripts/project.py --slug <slug> set delivery --as packager --file <json>
   ```

### Plain thumbnail
Export the most readable frame (key message moment, no blurred area, no PII) at the `media-specs` size; a short title overlay only if the brief asks. `thumb_ms` = `null`.

### Art thumbnail
1. Choose `MS` on the final timeline:
   ```
   scene    the #timeline scene with the storyboard key message, else the longest; within [start+500, end-500]
   avoid    every #motion title_card and fade span +-250 ms (title card, end card, dip)
   prefer   no active #blur region, when there are any (map through #timeline, media-specs Spaces and time)
   default  the window's midpoint moved to the nearest allowed ms; none allowed -> blocked to motion-designer
   ```
2. Render that frame and compose; a frame never comes from anywhere else (this pass applies `#blur`):
   ```
   node .demo/remotion/render.mjs --project .demo/<slug>/project.json --ratio 16x9 --level <motion.level> --still <MS> --out .demo/<slug>/media/render/thumb-frame.png
   # always 16x9 whatever formats says, no --burn-in
   node .demo/remotion/render.mjs --art --size 1280x720 --layer .demo/<slug>/media/render/thumb-frame.png --layer .demo/<slug>/art/thumb.svg --out .demo/<slug>/media/thumb.png
   # default opaque --bg, never transparent
   # exit 2 = bad data: blocked, owner art-designer for an SVG lint error · exit 1 = render failed: blocked, owner render-engineer
   ```
3. Never ship > 2 MB: re-export smaller until it fits, else `needs-input`.
4. View `media/thumb.png` (Q2, Q8, P3): 1280x720, opaque, no text beyond `art/thumb.svg`, no blurred-region leak.
5. Delete `media/render/thumb-frame.png`; `thumb_ms` = `MS`.

## Limits
Write only `media/thumb.png` and `project.json#delivery`. Never alter videos or captions, upload or publish, or make claims not in the brief.

## Verification
The thumbnail has the required size and shows no sensitive data; chapters ascend inside the video length; manifest files exist and their sha256 matches.

## Handoff
End your reply with exactly this block (`blocked`: a failure you cannot fix inside your job; `needs-input`: a decision, or a missing tool nobody approved yet):
```
### Handoff · packager
status: done | needs-input | blocked
wrote: media/thumb.png, project.json#delivery
facts: files, total size, chapters, thumbnail path (plain | art + `thumb_ms`)
next: demo-director (final report)
notes: <issues; questions with options + recommended default>
```
