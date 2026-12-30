# flow.json: a declarative Android flow

`.demo/<slug>/flow.json` (owner scene-automator) is the default on **Android**. `${CLAUDE_PLUGIN_ROOT}/scripts/flow_run.py` runs and records it with no model in the loop. Write `scenes.android.py` instead only when the flow cannot express the logic (conditions, loops over data, computed values, adb setup between steps). Never both for one scene. Other platforms always use `scenes.<platform>.*`.

It holds what the app does, nothing else: no captions, narration, callout text or spotlight styling (storyboard, narration and `#motion` own those and refer to step `id`s), and no approval. It is recorded once at natural pace: voice, captions and music come later and never change it.

```
PY=$(python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py --python)
$PY ${CLAUDE_PLUGIN_ROOT}/scripts/flow_run.py .demo/<slug>/flow.json check                 # no device
$PY ${CLAUDE_PLUGIN_ROOT}/scripts/flow_run.py .demo/<slug>/flow.json preflight
$PY ${CLAUDE_PLUGIN_ROOT}/scripts/flow_run.py .demo/<slug>/flow.json run [--fast] [--from STEP] [--to STEP] [--rehearse-danger id,id] [--device ID]   # rehearsal
$PY ${CLAUDE_PLUGIN_ROOT}/scripts/flow_run.py .demo/<slug>/flow.json run --record [--approved id,id] [--repeat id,id] [--from STEP] [--to STEP]
```
Exit: 0 ok, 2 bad flow / usage, 10 step failure, 20 environment / preflight. On 10 and 20 one JSON line on stderr (failure-class format of SKILL.md plus `step`). Template: `${CLAUDE_PLUGIN_ROOT}/templates/flow.json`.

## Top level
| field | meaning |
|---|---|
| `app`, `activity` | package id; activity optional (else the launcher activity is resolved; `monkey` only as a last resort) |
| `strings` | string files (ARB / flat JSON), paths relative to flow.json, for `l10n` selectors |
| `preflight` | `first` (selector of the first screen), `files` (must exist), `gallery_images` (exact count) |
| `start` | steps off camera that reach the start state (no `scene`) |
| `steps` | on-camera steps; each has `id` and `scene` (`sNN`, contiguous, ascending) |
| `take_max_s` | default 120 (max 170): a new take starts at the next scene boundary after this |
| `scan` | `true` also marks emails, phones, amounts and codes found in the element list; default `false` |
| `public` | `[{target, why}]`, public data that must not be blurred (below); also a step field |

## Step
| field | meaning |
|---|---|
| `id`, `scene` | unique id (letters, digits, `-`, `_`); storyboard scene |
| `do` | `tap`, `type` (`text`, printable ASCII, no newline; `chunk`), `key` (`key`: back, enter, tab, ... or `KEYCODE_*`; `times`), `scroll_to`, `scroll` (`way`, `part` 0-0.6 of the screen, `times`), `wait`, `hold` |
| `target` | selector (tap, scroll_to); found by itself, scrolls `down` when not visible. Its `scroll` option: `up`, `left`, `right`, `none` |
| `in` | on a `scroll` step: a selector in the row to swipe |
| `expect` / `gone` | selector or list that must appear / disappear (`timeout_ms`, default 10000) |
| `window` / `window_gone` | the same for an Android window name (system sheets, e.g. `ChooserActivity`) |
| `measure` | `{name: selector or [x,y,w,h]}`: boxes for spotlights and callouts, emitted as `measure` markers |
| `sensitive` | `[{label, target: selector or [x,y,w,h], part?}]`, expected private items (below); a selector needs `text`, `l10n`, `id` or `cls` |
| `empty` | selector that must **not** be on screen once it is still (an empty state = wrong data) |
| `empty_ok` | silences the automatic warning (visible text matching an `*Empty*`, `*NoResult*`, `*NoData*` or camelCase `*No<Thing>` string) |
| `hold_ms` | short still moment after the step, default 600, longer only where the storyboard asks for a reading hold. Never a narration pause |
| `no_touch_ms` | wait before reading the screen, when an animation must not be disturbed |
| `danger`, `why` | `send`, `pay`, `delete`, `post` or `none` (below) |

Selector: `{"l10n": key, "args": {"n": 6}}`, `{"text": "literal"}` (system UI, server data), `{"id": ...}`, `{"cls": "EditText"}`, last resort `{"xy": [x, y]}`. Options: `index`, `match` (`auto`: whole label, one line of it, or its start; `exact`, `line`, `prefix`, `contains`).

## Danger
These must declare `danger`, or `check` exits 2: a `tap` whose target says send, pay, buy, order, checkout, delete, remove, post, publish, submit, confirm, purchase, subscribe, unsubscribe, transfer, erase, withdraw, donate, refund, gửi, thanh toán, đặt, xóa, đăng, xác nhận, chuyển tiền, chuyển khoản, mua, nạp, rút or hủy (also in ids such as `btnSend`, `btn_xoa`; on-screen text written with no diacritics at all matches too, accented text only matches the accented words, so a name such as "Đạt" is not "đặt"); a `key` that submits (enter, numpad enter, dpad center, search, space); a horizontal `scroll` inside a row (`in`). Before a tap, every element under the tap point (except near full-screen containers) and inside the target is checked again; a target with no readable text, description or id is refused until declared. A step with `danger` other than `none` cannot use `times` above 1: one approval, one input. While a share sheet or app chooser has the focus, **every** tap needs `danger` (`none` needs `why`); the tap that opens it does not.

`danger: none` needs `why` (it only opens a screen, a search box, ...). When its element says one of the words, `check` and `run` print the word with the step id and `summary.json` lists it in `danger_none`: the director shows these to the user when asking to record.

**Word matching is a safety net, not proof.** An icon, another word or another language passes it. The control is the author declaring every consequential step and the user reviewing the step list. The ids in the flags below come from the user through the director's brief: the author of the flow never approves it, and nothing is stored in the file. A `run` performs real actions, so run one only as the brief allows.

A consequential step happens once:
- **Rehearsal** (no `--record`) stops before the first step whose `danger` is not `none` (start steps too): exit 0, `REHEARSED up to <id>; not rehearsed: <ids>`, `not_rehearsed` in `summary.json`. It and everything after is first performed while recording. `--rehearse-danger <ids>` performs them anyway: only when the brief says the user agreed to a repeat (sandbox data). `--approved` without `--record` is exit 2.
- **Recording** performs only `--approved` ids.
- Performed ids and times are kept in `run/performed.json` (never delete it). A range that would perform one again is refused (exit 2, JSON line `error_class: approval`) unless it is in `--repeat <ids>`: a new approval from the user each time. Failure lines carry `performed: [ids]`.

## Sensitive data
**Hiding is opt-in.** Declare `sensitive` (or `scan: true`) only when the brief names something to hide; otherwise search for nothing. With neither, there is no scan, no picture tracking, no extra reads, no `sensitive` markers and no sheet review. The rules below apply once something is declared.
- Declare each item the brief asks to hide (names, avatars, order cards, anything drawn in a picture) with `sensitive`. With `scan: true`, emails, phones, amounts and codes in the element list are added by themselves; names and pictures never are. A selector is followed from that step on (also when `--from` skips the step) and marks every element that contains the text, whatever the case or diacritics; the same label on another target becomes its own track (`name`, `name#2`). A fixed box belongs to the steps that declare it (repeat it while it stays on screen); a box off the screen is a warning and `not_seen`.
- A card read as one element (Flutter merges its labels) is one big box: `part: [x,y,w,h]`, fractions of the element, narrows the entry **and** the automatic hit on that element. It must hold every private value of the element (one entry per value; automatic amounts and codes take their hull). An email or a phone on the element is never narrowed: the whole element stays covered.
- Public data (a list price, a public reference number): `public: [{target, why}]` on the flow or a step (from that step on). Automatic amounts and codes on every element containing the target are not marked; emails and phones always are. `check` and `run` print each one and `summary.json` lists them in `public`: the director shows them to the user when asking to record.
- Moving content: after any swipe (also the automatic ones) every tracked item is covered over the whole screen along the scroll axis, at its own cross-axis range, until the next list is read, and again while the lists keep changing (fling). Items that move by themselves (re-ordered, inserted while loading) are covered over the area between old and new places. Both over-blur on purpose. An item that appears and leaves between two reads is not seen: check the transition sheets.
- `not_seen` = an expected item never found: check the screen, do not just delete the entry. No items at all, with none expected, is a normal pass.
- A marker starts at the action that led to the screen and ends only when the item is neither in the element list nor in the picture: a sheet or dialog removes the page behind from the list while it stays readable, so the item's box is compared, in tiles, with the screenshot where it was last listed (dimmed or inverted still matches). Nothing to compare (a flat box) keeps it while it is the same screen. A fixed box outlives its step only on a recognised tile. An item listed again elsewhere while its old place still shows it (a sheet repeats it) keeps both, the old one as `<label> behind`. The list is also read while a step's screen keeps moving (every 1.5 s). Over-blurs on purpose, e.g. after a tab switch that keeps the same header at the same place.
- Not caught: an item that was never listed (the run or a `--from` started under an open sheet, text flashing while a page loads), a background that is blurred or shrunk behind a sheet: **look at every `run/transitions-NN.png`**. Step screenshots alone are not enough.

## Outputs
`run/`: `partial.json`, `performed.json`, `steps.jsonl`, `NN-<id>.png`, `sheet.png`, `sensitive.json` (values masked), `summary.json` (`time_s`, `not_seen`, `warnings`, `offset`, `not_rehearsed`, `danger_none`, `public`, `complete`, `partial`, `performed`, `unsampled`, `missing_scenes`, `transitions`), `fail.txt` + `fail.png` (element boxes, ids, app-string keys and text lengths; no screen text). A failed or interrupted run never replaces a complete result (`events.json`, `sensitive.json`, transition sheets; `summary.json` has `ok: false`); the scenes a failed record did finish are kept in `partial.json`, which `--record --from` builds on. A rehearsal after a recording writes `sensitive.rehearsal.json`. A kept scene of the earlier result with wrong marker times is exit 20 ("record this scene again", `scene` and its first step in the JSON line): record it with `--from` that step. Ctrl-C ends like a failure (`summary.json` `ok: false`, finished scenes in `partial.json`), but step PNGs and `steps.jsonl` may be lost or partly overwritten. A killed run leaves `summary.json` `ok: false`, `running: true`. An interrupted run keeps the pulled take as `run/aborted-N.mp4` (not in `events.json`); the next run stops a recorder of ours left on the device, pulls a take still there to `run/aborted-device-N.mp4` and only then removes it (a pull that fails keeps it on the device, with a warning). With `--record`: `media/take-N.raw.mp4`, `run/events.json` (the `#events` shape; scenes of one take share `file`, each with its `offset_ms`) and the transition sheets (each scene from its start and from every action to the next one, frames every 0.2 s, repeats and a blinking cursor dropped; swipes and typing are labelled from the start of the input; a stretch over 30 s is cut and listed in `unsampled`: watch the clip). A flash shorter than 0.2 s can still be missed. Typed values are never written.

Takes are converted to 30 fps constant rate (`screenrecord` writes a frame only when the screen changes; the last frame is held). `offset_ms` uses the median delay from a tap to the first changed frame; it includes the device's input latency. A tap counts only when the screen was still before it (not the case during an animation, or in the first 0.2 s of a take). `confidence` `low` / `none` (under 3 agreeing taps or scattered; `none` assumes 0.5 s): check one tap frame and tell privacy to widen `margin_ms`.

## Repair loop
1. Dry run = one `run` without `--record` and without `--fast` that passes (to the end, or to its `REHEARSED up to` line).
2. On failure read **only** `run/fail.txt` and one picture (`run/fail.png`), fix that step, continue with `--from <id>`. `--from` does not restart the app: it expects the app where that step starts.
3. With `--record`, `--from` / `--to` widen to whole scenes (bring the app to that scene's first screen); the other scenes' takes and data are kept.
4. Budget repair rounds: the first run usually stops once or twice, because server data and composed labels ("Done (1)", "Home, tab 1 of 5") are not in the docs.
5. After a consequential step was performed, resume with `--from` a step after it (app on that screen; with `--record`, a later scene). A range that contains it is refused: return `needs-input`, so the director asks the user before `--repeat`.
