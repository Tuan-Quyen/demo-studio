# flow.json: a declarative Android flow

`.demo/<slug>/flow.json` (owner scene-automator) is the default on **Android**; `flow_run.py` runs and records it with no model in the loop.
- `scenes.android.py` instead only when the flow cannot express the logic: conditions, loops over data, computed values, adb setup between steps. Never both for one scene. Other platforms always use `scenes.<platform>.*`.
- The flow holds only what the app does: no captions, narration, callout text, spotlight styling (those refer to step `id`s) or approval.
- It is recorded once at natural pace; voice, captions and music never change it.

```
PY=$(python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py --python)
FLOW=.demo/<slug>/flow.json      # start from ${CLAUDE_PLUGIN_ROOT}/templates/flow.json
$PY ${CLAUDE_PLUGIN_ROOT}/scripts/flow_run.py $FLOW check                 # static, no device
$PY ${CLAUDE_PLUGIN_ROOT}/scripts/flow_run.py $FLOW preflight             # device, app, files, first screen
# rehearsal (--fast skips the holds)
$PY ${CLAUDE_PLUGIN_ROOT}/scripts/flow_run.py $FLOW run [--fast] [--from STEP] [--to STEP] [--rehearse-danger id,id] [--device ID]
# recording
$PY ${CLAUDE_PLUGIN_ROOT}/scripts/flow_run.py $FLOW run --record [--approved id,id] [--repeat id,id] [--from STEP] [--to STEP] [--device ID]
# exit: 0 ok, 2 bad flow / usage / missing approval, 10 step failure, 20 environment / preflight
# 10 and 20: one JSON line on stderr (SKILL.md Failure classes, plus "step")
```

## Top level
| field | meaning |
|---|---|
| `app`, `activity` | package id; activity optional (else the launcher activity is resolved; `monkey` only as a last resort) |
| `strings` | string files (ARB / flat JSON) for `l10n` selectors, paths relative to flow.json |
| `preflight` | `first` (selector of the first screen), `files` (must exist), `gallery_images` (exact count) |
| `start` | steps off camera that reach the start state (no `scene`) |
| `steps` | on-camera steps; each has `id` and `scene` (`sNN`, contiguous, ascending) |
| `take_max_s` | default 120 (max 170): a new take starts at the next scene boundary after this |
| `scan`, `public` | see Sensitive data; `scan` default `false` |

## Step
| field | meaning |
|---|---|
| `id`, `scene` | unique id (letters, digits, `-`, `_`); storyboard scene |
| `do` | the action (block below) |
| `target` | selector, found by itself; scrolls when it is not visible |
| `scroll` | way that lookup scrolls: `down` (default), `up`, `left`, `right`, `none` |
| `in` | selector in the row to swipe sideways: on `scroll` (`way`) and on `tap` / `scroll_to` (`scroll`). `text`, `l10n`, `id` or `cls`, never `xy`; several rows match: set `index` (missing = step failure). Needs `danger` |
| `expect` / `gone` | selector or list that must appear / disappear (`timeout_ms`, default 10000) |
| `window` / `window_gone` | the same for an Android window name (system sheets, e.g. `ChooserActivity`) |
| `measure` | `{name: selector or [x,y,w,h]}`: boxes for spotlights and callouts, emitted as `measure` markers |
| `sensitive`, `public` | see Sensitive data |
| `empty` | selector that must **not** be on screen once it is still (an empty state = wrong data) |
| `empty_ok` | silences the automatic warning (visible text of an `*Empty*`, `*NoResult*`, `*NoData*` or camelCase `*No<Thing>` string) |
| `hold_ms` | still moment after the step, default 600; longer only for a storyboard reading hold, never for narration |
| `no_touch_ms` | wait before reading the screen, when an animation must not be disturbed |
| `danger`, `why` | see Danger |

```
do               its fields
tap, scroll_to   target, scroll, in
type             text (printable ASCII, no newline), chunk
key              key (back, enter, tab, ... or KEYCODE_*), times
scroll           way, part (0-0.6 of the screen), times, in
wait, hold       -
```
Selectors:
```jsonc
{"l10n": "doneCount", "args": {"n": 6}}   // first choice: key in the string files
{"text": "literal"}                       // system UI, server data
{"id": "new_invoice"}
{"cls": "EditText"}
{"xy": [540, 1210]}                       // last resort, only as `target`
// options: "index": 0, "match": "auto" (whole label, one line of it, or its start) | "exact" | "line" | "prefix" | "contains"
// index picks one match in target, in, measure, expect, preflight.first; check rejects it in gone, empty, sensitive, public (every match counts)
```

## Danger
`danger` is `send`, `pay`, `delete`, `post` or `none` (`none` needs `why`). `check` exits 2 when one of these steps has none:

- `tap` whose target text, `l10n` key or id has a danger word;
- `key` that submits: enter, numpad enter, dpad center, search, space;
- `scroll` with `way: left|right` and `in`: a row swipe can delete or archive;
- `tap` / `scroll_to` with `scroll: left|right` and `in`: the same row swipe (not without `in` or with an `xy` target).

```
# danger words: whole words, also inside ids (btnSend, btn_xoa)
send pay buy order checkout delete remove post publish submit confirm purchase subscribe unsubscribe
transfer erase withdraw donate refund
gửi, thanh toán, đặt, xóa, đăng, xác nhận, chuyển tiền, chuyển khoản, mua, nạp, rút, hủy
# text with no diacritics at all matches too; accented text matches only the accented word ("Đạt" is not "đặt")
```
```jsonc
{"id": "send", "scene": "s03", "do": "tap", "target": {"text": "Send invoice"}, "danger": "send"}
{"id": "open-checkout", "scene": "s03", "do": "tap", "target": {"text": "Checkout"},
 "danger": "none", "why": "only opens the summary screen"}
{"id": "pick-travel", "scene": "s04", "do": "tap", "target": {"text": "Travel"}, "scroll": "left", "in": {"text": "Food"},
 "danger": "none", "why": "filter chips, a swipe only scrolls them"}
```
- Declare every consequential step yourself. **Word matching is a safety net, not proof**: an icon, another word or another language passes it. The control is your declaration and the user's review of the step list.
- Before a tap the runner checks again every element under the tap point (except near full-screen containers) and inside the target; a target with no readable text, description or id is refused.
- Any declared `danger` turns that check off, also when declared only for the row swipe.
- `danger: none` on an element with a danger word is printed by `check` and `run` and listed in `summary.json` `danger_none`: the director shows it to the user when asking to record.
- With `danger` other than `none`, `times` stays 1: one approval, one input. A row swipe during lookup also happens once: target still not there = step failure; a further swipe is its own approved `scroll` step.
- While a share sheet or app chooser has the focus, **every** tap needs `danger`; the tap that opens it does not.
- The ids in the flags come from the user through the director's brief. The author of the flow never approves it; nothing is stored in the file.
- A `run` performs real actions: run one only as the brief allows.

A consequential step happens once:

| run | what happens |
|---|---|
| **Rehearsal** (no `--record`) | stops before the first step whose `danger` is not `none` (start steps too): exit 0, `REHEARSED up to <id>; not rehearsed: <ids>`. That step and everything after is first performed while recording |
| `--rehearse-danger <ids>` | performs them in a rehearsal: only when the brief says the user agreed to a repeat (sandbox data) |
| **Recording** | performs only `--approved` ids (`--approved` without `--record`: exit 2) |
| range with an already performed id | refused (exit 2, JSON line `error_class: approval`) unless in `--repeat <ids>`: a new approval from the user each time |

- Performed ids are kept in `run/performed.json`: never delete it. Failure lines carry `performed` (ever) and `performed_now` (this run).
- A `danger` step with a row swipe counts as performed as soon as its lookup swipes, even if the target is then not found: running it again needs `--repeat`.

## Sensitive data
**Hiding is opt-in.** Declare `sensitive` (or `scan: true`) only when the brief names something to hide. With neither, search for nothing: no scan, no `sensitive` markers, no sheet review.

```jsonc
// a card read as one element (Flutter merges its labels): cover only the name and the order code on it
{"id": "open-orders", "scene": "s02", "do": "tap", "target": {"text": "Orders"},
 "sensitive": [
   {"label": "customer name", "target": {"text": "Demo Customer"}, "part": [0, 0, 0.6, 0.4]},
   {"label": "order code", "target": {"text": "Demo Customer"}, "part": [0, 0.6, 0.5, 0.4]},
   {"label": "avatar", "target": [40, 300, 120, 120]}],
 // with scan: true, amounts and codes on this element stay visible
 "public": [{"target": {"text": "List price"}, "why": "price on the public site"}]}
```

| entry | what it covers |
|---|---|
| selector `target` (`text`, `l10n`, `id` or `cls`) | every element containing the text, whatever the case or diacritics, from that step on (also when `--from` skips the step) |
| box `[x,y,w,h]` | only the steps that declare it: repeat it while it stays on screen. Off the screen = a warning and `not_seen` |
| same `label`, another target | its own track (`name`, `name#2`) |
| `part: [x,y,w,h]` | fractions of the element; narrows the entry **and** the automatic hit on it. The parts must hold every private value: one entry per value. An element with an email or phone always stays covered whole |
| `scan: true` (flow) | adds emails, phones, amounts and codes from the element list; never names or pictures |
| `public` (flow, or a step: from that step on) | automatic amounts and codes on every element containing the target are not marked; emails and phones always are |

- Declare each item the brief asks to hide: names, avatars, order cards, anything drawn in a picture.
- `check` and `run` print each `public` entry, `summary.json` lists it: the director shows it to the user when asking to record.
- `not_seen` = an expected item never found: check the screen, do not just delete the entry. No items with none expected is a normal pass.

The runner over-blurs on purpose; none of this is a bug:
- An item is covered from the action that led to the screen until it is in neither the element list nor the picture, also dimmed behind a sheet (`<label> behind`) or under the same header after a tab switch.
- During a swipe or fling it is covered along the whole scroll axis; one that moves by itself is covered from its old to its new place.

**Look at every `run/transitions-NN.png`**; step screenshots alone are not enough. Not caught:
- an item that appears and leaves between two reads of the list (every 1.5 s while the screen moves), e.g. text flashing while a page loads;
- an item never listed because the run or a `--from` started under an open sheet;
- a background blurred or shrunk behind a sheet.

## Outputs
| file in `run/` | content |
|---|---|
| `summary.json` | `ok`, `time_s`, `not_seen`, `warnings`, `offset`, `not_rehearsed`, `danger_none`, `public`, `complete`, `partial`, `performed`, `unsampled`, `missing_scenes`, `transitions` |
| `fail.txt`, `fail.png` | element boxes, ids, app-string keys and text lengths (no screen text); the screen |
| `performed.json` | consequential ids and times |
| `steps.jsonl`, `NN-<id>.png`, `sheet.png` | step log, step pictures, the pictures on one sheet |
| `sensitive.json` | items found, values masked (`sensitive.rehearsal.json` for a rehearsal after a recording) |
| `partial.json` | scenes a failed record did finish; `--record --from` builds on it |
| `events.json` (`--record`) | the `#events` shape; scenes of one take share `file`, each with its `offset_ms` |
| `transitions-NN.png` (`--record`) | every scene from its start and from each action to the next, a frame every 0.2 s, repeats dropped |
| `aborted-N.mp4`, `aborted-device-N.mp4` | recordings that are not in `events.json` (below) |

`--record` also writes `media/take-N.raw.mp4` at 30 fps constant rate. Typed values are never written.
- A stretch over 30 s is cut from the sheets and listed in `unsampled`: watch the clip. A flash shorter than 0.2 s can still be missed.
- `offset_ms` uses the median delay from a tap to the first changed frame; only taps on a still screen count (not in the first 0.2 s of a take).
- Offset `confidence` `low` (under 3 agreeing taps, or scattered) or `none` (assumes 0.5 s): check one tap frame and tell privacy to widen `margin_ms`.

| when | result |
|---|---|
| run fails or is interrupted | a complete result is never replaced (`events.json`, `sensitive.json`, transition sheets); `summary.json` has `ok: false`; the scenes a record finished are in `partial.json` |
| Ctrl-C | the same, but step PNGs and `steps.jsonl` may be lost or partly overwritten |
| run is killed | `summary.json` keeps `ok: false`, `running: true` |
| run is interrupted while recording | the pulled take is kept as `run/aborted-N.mp4` |
| converting or probing a take fails after the run | exit 20; that take and the later ones are kept as `run/aborted-N.mp4` |
| a recorder or take of ours is still on the device | the next run stops it, pulls the take to `run/aborted-device-N.mp4`, only then removes it (a failed pull keeps it there, with a warning) |
| a kept scene of the earlier result has wrong marker times | exit 20 ("record this scene again"; `scene` and its first step in the JSON line): record it with `--from` that step |

`N` in `aborted-N.mp4` may differ from the take number: it never overwrites an earlier one.

## Repair loop
1. Dry run = one `run` without `--record` and without `--fast` that passes (to the end, or to its `REHEARSED up to` line).
2. On failure read **only** `run/fail.txt` and one picture (`run/fail.png`), fix that step, continue with `--from <id>`.
3. `--from` does not restart the app: put the app where that step starts.
4. With `--record`, `--from` / `--to` widen to whole scenes: bring the app to that scene's first screen. The other scenes' takes and data are kept.
5. Expect one or two repair rounds: server data and composed labels ("Done (1)", "Home, tab 1 of 5") are not in the docs.
6. After a consequential step was performed, resume with `--from` a step after it (app on that screen; with `--record`, a later scene). A range that contains it is refused: return `needs-input`, so the director asks the user before `--repeat`.
