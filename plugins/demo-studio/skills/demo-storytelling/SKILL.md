---
name: demo-storytelling
description: Load when writing or reviewing a demo's brief, storyboard or narration (demo-strategist, storyboarder, scriptwriter, demo-director). Story structure, hook, CTA, length and word budgets, scene-count rules.
---

# Demo storytelling

## Structure: Problem -> Solution -> Outcome
1. **Problem** (10-20%): one concrete pain of the target user, in their words. Not a feature list.
2. **Solution** (60-70%): the shortest path in the product that removes that pain. Skip settings, onboarding and anything "also you can".
3. **Outcome** (10-20%): the end state the user cares about (invoice sent, time saved), shown on screen, then the CTA.

## Hook (first 5 seconds)
- Open on (a) the finished outcome on screen + one line, or (b) the pain stated in one line over the starting screen.
- Never open on a logo, "Hi, today I'll show you", or a loading screen.
- Show motion or a visible change within 2 s.

## One CTA
Exactly one, last, specific and doable ("Start a free trial at example.com"), in VO and as an end card. No second ask, no recap of features after it.

## Length budgets
| format | length | scenes | use |
|---|---|---|---|
| short / social | 60-90 s | 4-6 | one job, one outcome |
| full demo | 2-3 min | 6-10 | one workflow, end to end |

`demo.yaml` `length_s` is the target in seconds; the render check allows +-10% (`media-specs`). Over 3 min: split into two videos, do not stretch.

## Narration budget
The one formula; strategist and scriptwriter use it, they do not restate it:
```
words <= length_s x rate(lang) x 0.85        # 15% is air for on-screen action and holds
rate: en 2.5, vi 3.0, any other language 2.5 words/s; calibrate from #voice after the first scene (measured words/s incl. pauses)
en: 50 s -> ~106 words, 90 s -> ~191         vi: 50 s -> ~127, 90 s -> ~229
```
- Per scene use the scene's seconds: the storyboard's, or what the recorded actions need when longer (the footage comes first; text fits it).
- This is a first estimate: the **measured VO decides** (`project.json#voice`). Natural ranges: `voice-over`.
- Measured VO over the scene budget by >10%: cut words (scriptwriter), do not speed up audio.
- Fitted timeline more than 10% off `length_s`: the director asks to change `length_s`, the text or a scene.

## Scene count rules
- One idea and one on-screen goal per scene, 8-20 s (hook <= 8 s). Split a scene with more than ~3 user actions.
- Scene ids `s01..sNN` are permanent: reuse them in storyboard, narration, scripts, media and project.json.
- Insert by renumbering only before recording; after it a new scene takes the next free id (row order = play order).
- Every cut changes something the viewer can see (screen, zoom target or state). Never two scenes on the same unchanged screen.

## Storyboard rules (storyboarder -> storyboard.md)
Per scene:
```
id
goal                  # one sentence
on-screen actions     # in order, using app-map names
start / end screen
reading hold (s)      # after the last action; default 0.4, 1-2 only where asked
target duration (s)   # on-screen actions at natural pace + hold
camera intent         # where to zoom/highlight, or "none"
motion hint
consequential steps
sensitive elements visible   # from app-map
```
Use only flows that exist in app-map.md; if one is missing, ask app-scout, do not invent UI.

## Narration rules (scriptwriter -> narration.md)
- Write for the ear: present tense, second person ("you"), contractions, numerals as people say them.
- Sentences <= ~14 words; a longer one needs a comma or a split; never over 20.
- Say the outcome of an action, not the click ("Your invoice is on its way"), unless the click is the point. Never read button labels or URLs aloud.
- Narration leads the action by ~0.3-0.5 s: the line starts, then the pointer moves.
- One scene = one block of text with its word count and a target duration; no stage directions inside the spoken text.
- Give brand names, numbers and acronyms a pronunciation hint if the TTS may fail.
- Never speak real private data. Use generic words ("a customer"), even if the screen shows a real name.
- Total words must pass the budget above; list `facts:` words and estimated duration in the handoff.
