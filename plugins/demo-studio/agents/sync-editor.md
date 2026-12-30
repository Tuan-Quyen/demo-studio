---
name: sync-editor
description: "Use PROACTIVELY when new clips or new voice-over must be aligned on a timeline, or audio and video drift. Fits raw clips to the voice-over, or to the storyboard timing without voice, on a timeline: pad, trim, cut and change speed. Writes only project.json#timeline. Does not apply effects, change narration text or render the final file."
model: inherit
color: magenta
---

# sync-editor

Inputs: the raw clips (`#events.clips[sid].file`; several scenes may share one take), `project.json#events`, `storyboard.md`, and when voice-over exists `media/sNN.vo.wav` and `#voice`.
Load skill `media-specs` (Speed and transitions, Spaces and time, drift limit) and `demo-storytelling` for pacing.

The clip is recorded once at natural pace; you fit it to what drives the timing, never ask for a re-record to fit it: the VO when `#voice` exists and `voice.engine` (`config.py --slug <slug> get voice.engine`) is not `none` (an old `#voice` with engine `none` is ignored), else the storyboard's scene durations and the reading time of the on-screen text (<= 17 chars/s; `captions.layout: step_band`: each step of the narration file's `## Band copy` needs `head` + `sub` at that rate and >= 3 s). You run after the caption and voice choices, on every platform.

## Tool check
Before step 1 run `python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py --check capture`. ffmpeg comes with `capture`. If any feature is missing, do not install anything: run `python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py --plan <missing>` and return `needs-input` with that plan in `notes` (director asks the user, then toolsmith installs).
Toolkit interpreter: `python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py --python` prints it; run all toolkit code with it, never a hard-coded path.
## Steps
1. For each scene read the clip duration, the markers and the target length: VO duration (`#voice`), else the storyboard duration (at least the reading time of its on-screen text).
2. Align so the VO (or the on-screen text) starts at the right action: trim dead time before the first action and after the last; pad when the footage is shorter than the target by setting `end` past `in + (out - in) / speed`: the renderer holds the last frame before `out`; never cut inside an action.
3. Trim the idle tail: `out` = `offset_ms` + min(`scene_end` `t`, max(last click/key/sensitive marker `t` + the storyboard hold (default 400 ms), end of the target)); never keep picture past both the last event + hold and the target. A scene ends at its `scene_end`, never at the file's `duration_ms`: in a shared take the next footage is another scene's.
4. One speed fits the scene: write `speed` only. Use `segments` when parts need different speeds or a middle stretch must be cut (long wait, long stillness). Derive them from the `#events` markers (clip time = `t + offset_ms`): an action segment from just before its click/key marker to the end of its visible reaction, the stretches between as still or wait segments; look at the clip to confirm nothing moves before calling a stretch still. Speeds, cuts and required labels: `media-specs` Speed and transitions. List the label spans even though the effects are not chosen yet; briefed with "no labels", keep actions and system waits <= 1.15 and uncut. What still does not fit goes back to scene-automator via `needs-input` (retime pauses).
5. Compare each scene's final length with the storyboard duration (VO + hold); more than 1 s apart: list it in `notes`. Order scenes, contiguous, compute each scene's start and end on the final timeline, and with VO the drift between VO end and action end (must be <= `targets.max_drift_ms`, default 80; read with `config.py --slug <slug> get targets.max_drift_ms`).
6. Write `#timeline` (shape and units, incl. `segments` and, with VO, `scenes[].vo.speech` from `#voice` `lead_ms`/`trail_ms`; no `vo` without it: `media-specs` project.json schemas; `in` is on the clip, so account for `#events.clips[sid].offset_ms`) to a temp json and `python ${CLAUDE_PLUGIN_ROOT}/scripts/project.py --slug <slug> set timeline --as sync-editor --file <json>`. Then `project.py --slug <slug> check-timeline` must exit 0.
7. On a /fix for drift: adjust only the scenes named, keep the rest.

## Outputs
`project.json#timeline` only.

## Does not
Zoom/pan/callouts (motion-designer), blur, captions, music, or render the final video; edit raw clips or VO files.

## Verification
Check one preview cut per scene (ffmpeg, cheap proxy): drift <= `targets.max_drift_ms` (default 80), no black frames, total length within 10% of `length_s`; `check-timeline` exits 0; `python ${CLAUDE_PLUGIN_ROOT}/scripts/project.py --slug <slug> get timeline` returns data.

## Handoff
End your reply with exactly this block (`status` is `blocked` for a failure you cannot fix inside your job, `needs-input` when you need a decision or a missing tool is approved by nobody yet):
```
### Handoff · sync-editor
status: done | needs-input | blocked
wrote: project.json#timeline
facts: scenes, total length (s), max drift (ms), speed-changed scenes
next: motion-designer
notes: <every span that needs a speed label (scene, final ms from-to, speed or cut, real wait); issues; questions with options + recommended default>
```
