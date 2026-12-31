---
name: motion-fx
description: Load when choosing or designing motion effects or rendering them (demo-director asking the motion level and the render engine, motion-designer writing project.json#motion, render-engineer applying it). Render engines (Remotion default, ffmpeg fallback), levels none/basic/cinematic (the user's choice is `motion.level` in demo.yaml), effect recipes, safe areas, the motion schema.
---

# Motion FX

## Render engine (one per project, every pipeline)
| engine | feature | renders | cost |
|---|---|---|---|
| **Remotion** (default) | `remotion` (Node >= 18; plugin source `remotion/` copied to `.demo/remotion/`, `node_modules` + headless Chrome installed there) | every level in one pass: blur, zoom/pan, highlight, ripple, callout, spotlight, title card, fade (dip and cross), device frame, reframe, burned-in captions incl. the step band, audio | ~550 MB once per project, ~1-2x real time |
| ffmpeg (fallback) | `motion-basic` (ffmpeg from `capture`) | levels none and basic only: cuts, zoompan, drawbox, drawtext, fade, crop; moving blur via OpenCV (`blur`). No spotlight, speed label or `step_band` | 0 MB |

- Use Remotion unless `remotion` is in `install.declined` or `setup_tools.py --check remotion` is `blocked` (no Node >= 18).
- Fallback to ffmpeg: `cinematic` drops to `basic` (say so in the handoff).
- The engine is the one available **before** motion-designer runs. A failed Remotion render is `blocked` (owner render-engineer), never a retry on ffmpeg.

## Levels (what effects motion-designer writes; same on both engines unless noted)
| level | gives |
|---|---|
| A none | straight cuts between scenes (blur, captions, reframe still applied) |
| B basic | zoom to click, pan, fade, cursor/touch highlight (ring), spotlight (Remotion), title card, reframe |
| C cinematic | basic + ripple, callouts with arrows, spring-animated title cards and callouts, cross-fades, device frame (Remotion only) |

### Ask once per project (director, at the start of the effects stage)
1. Engine: if `remotion` is in neither `install.approved` nor `install.declined`, run `python ${CLAUDE_PLUGIN_ROOT}/scripts/setup_tools.py --check remotion`.
   - Missing -> show `--plan remotion` (size, Node) and ask: **install Remotion (recommended)** / use the ffmpeg fallback (basic effects only).
   - `blocked` (no Node) -> tell the user, use the fallback.
   - Record the answer in `install.approved`/`install.declined`; toolsmith installs only after "install".
2. Level: read `config.py --slug <slug> get motion.level`. If null ask (AskUserQuestion) and save `motion.level`:
```
What level of motion effects should the video have?
  A - None        straight cuts
  B - Basic       zoom to clicks, fades, highlights            # recommended for short social clips
  C - Cinematic   adds ripple, callouts, animated titles; needs Remotion   # recommended for launch videos
```

## Effect recipes (all sources of truth are `#events` markers on the `#timeline`)
**Zoom to click**
```
center   click bbox center, clamped so the crop stays inside the frame
scale    1.5-2.0x (default 1.6), ease in/out cubic
in       t_click - 500 .. t_click        # 500 ms, finishing right at the click
hold     until t_click + 1000, then ease out
```
- If the next click is outside the zoomed window, ease out first. Skip targets already larger than ~40% of the frame.
- Keep `#blur` regions out of the crop only when the scale allows (infeasible below ~1.11x); otherwise rely on blur being applied before zoom.

**Cursor/touch highlight**: ring at the **click point** (bbox center), never sized from the element bbox.
- Diameter ~56 px at 1080p output (scaled with the zoom factor), 3 px stroke, 40-60% fill, from 250 ms before to 400 ms after the marker.
- Web clips have an injected cursor dot and desktop clips the real cursor: do not double it. Mobile gets a touch circle (iOS and many Android recordings show none).

**Ripple** (level C; B uses highlight only): ring expanding 0 -> ~2x bbox over ~400 ms with fading opacity at the click time.

**Callout**: label <= 6 words with an arrow, beside the bbox, never over the target or a `sensitive` region; shown 1.5-3 s; fade 150 ms.

**Speed label** (when required, and what happens when it cannot be drawn: `media-specs` Speed and transitions; at `basic` and `cinematic` alike):
- `callout` with `text` (e.g. "Sped up") and `anchor` in a free corner inside the safe area, no `arrow_to`.
- Shown for the whole sped-up span, at least 1.5 s; it may run over the neighbouring footage of the same scene.

**Spotlight** (Remotion, `basic` and `cinematic`): dims the picture except the target, outlines it in the accent colour, fades 0.3 s, follows the camera.
- Params: `bbox` (source px), `pad` (source px, default 8), `radius` (px at 1080p, default 12), `dim` (0-1, default 0.55).
- At least 1.2 s, one at a time. Target from a `measure` or tap/click marker, its time through `map-time`.
- Never a target under a blurred region, never on the step band.

**Title card**: opening/ending cards <= 2.5 s, one line + optional subline; the CTA end card holds >= 3 s.
- Fade through black is an *intended* black: list it in `#checks.allow.black`.
- With key art (Remotion only): `params.image` = `art/title-<r>.png` (end card `art/end-<r>.png`, from `#art.items[].png`), one effect per ratio with `params.aspects:["<r>"]`, the hold in `allow.freeze`. The image must exist under `.demo/<slug>/` (else `render.mjs` exit 2).
- No art, `png: null` or engine `ffmpeg`: the text card.

**Device frame (mobile)**: 16:9 output only; generic bezel (no brand marks) around the 9:16 clip, screen scaled to fit, background solid or blurred copy. For 9:16 output use the clip full-bleed.

**Reframe (16:9 source -> 9:16 / 1:1)**: crop a window of the target aspect that follows the current focus (last click bbox), smoothed over ~500 ms; or the whole frame centered over a blurred copy. Blur regions go through the same transform.

**Fade**
- 300 ms cross-fade between scenes only for image-like screens; text-heavy screens get a hard cut or a dip through black <= 200 ms. No wipes/spins.
- An end-card fade starts after the last spoken word of the previous scene (`#timeline.scenes[].vo.speech[1]`), never over speech.
- In a cross-fade Remotion holds the first / last selected frame and never plays footage outside the scene's selected range (only that range is privacy-checked).

**ffmpeg fallback (levels A/B)**
```
zoom       zoompan=z='<expr of on>':x='<expr>':y='<expr>':d=1:s=1920x1080:fps=<output fps>    # on = output frame number; several zooms: if(between(on,a,b),...)
highlight  drawbox=...:enable='between(t,a,b)'
title      drawtext        # needs a font file
```
Preview a 3 s sample first: zoompan can jitter on video.

### Remotion CLI (`render.mjs`, run from the project root)
```
node .demo/remotion/render.mjs --project .demo/<slug>/project.json --ratio 16x9|9x16|1x1 --out <file>
     [--audio .demo/<slug>/media/render/mix.wav] [--burn-in] [--layout overlay|band|step_band] [--level <motion.level>]
     [--band-accent|--band-from|--band-to #RRGGBB]   # step_band (needs --burn-in)
     [--from-ms A --to-ms B]   # preview range (motion-designer)
     [--still MS]              # one PNG frame (blur / effect check)
     [--props-only]            # print the normalized props, no render
node .demo/remotion/render.mjs --art --size WxH --layer <file.svg|png>[@X,Y,W,H] [--layer ...] --out <file>.png
     [--bg #RRGGBB|transparent]   # default #0B1020
     [--check-only]               # size, paths, SVG lint, PNG header; prints JSON, no render, loads no Remotion
# exit: 0 ok, 1 render failed, 2 bad arguments or data (size, path, SVG lint, placement)
# stdout of a render: one JSON line with renderer, remotion (version), w, h, fps, duration_s
```
- Never edit `.demo/remotion/` (setup_tools overwrites it on re-sync). A missing effect or a renderer bug goes to the user as a plugin issue.
- Video mode reads `#timeline` (with `segments`), `#events.clips`, `#blur`, `#motion`, `#captions` (cues only with `--burn-in`).
- It evaluates blur at the scene time of the frame shown (`media-specs` Spaces and time), on the source frame before zoom/reframe, and encodes in one pass per `media-specs` Encode (fps = lowest clip fps).
- Effects are drawn from their `params` exactly as in the `#motion` schema; unknown types are ignored, so write only the listed types.

`--art` (raster mode) draws the layers bottom to top into ONE PNG (key art, thumbnail; rules in `key-art`):
- It needs no `project.json` and is refused with `--project`, `--still` or `--ratio`; `--size` is `WxH` in the allowed range.
- Every layer and `--out` must sit inside the first layer's `.demo/<slug>/` folder.
- A layer covers the canvas, except a PNG written `FILE.png@X,Y,W,H` (approved character assets, `key-art` P2): drawn in that rect with its aspect kept, inside the canvas and no larger than the PNG, else exit 2.

## Safe areas (keep text, callouts, captions inside; fractions of width/height; with `step_band`, inside the picture above the band)
| aspect | size | margins |
|---|---|---|
| 16:9 | 1920x1080 | 5% all sides; captions bottom, above 8% |
| 9:16 | 1080x1920 | sides 6%, top 14%, bottom 20% (platform UI covers these) |
| 1:1 | 1080x1080 | 8% all sides |

The 9:16 values are conventions: tune per target platform.

## project.json#motion
Schema, spaces and time: `media-specs` (project.json schemas, Spaces and time). Times are ms on the **final timeline** (after sync-editor), coordinates source-frame px of the scene's clip. Map a marker with `project.py map-time` before placing an effect.
```
zoom             {center, scale, ease_in_ms, ease_out_ms, source_event}
cursor_highlight {bbox}
ripple           {center}
callout          {text, anchor, arrow_to}
spotlight        {bbox, pad, radius, dim}
title_card       {title, subtitle, bg, image}      # image optional
fade             {mode}
```
