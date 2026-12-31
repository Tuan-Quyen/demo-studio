---
name: media-specs
description: Load when encoding, mixing, captioning, blurring, verifying a demo render or recording key art (voice-producer, privacy, caption-writer, sound-mixer, render-engineer, demo-qa, art-designer, packager). Encode specs, loudness, caption rules, file naming, the default render-check thresholds (the user's values live in demo.yaml) and measuring commands, the time mapping and speed rules (sync-editor, motion-designer), plus the #events #voice #timeline #blur #mix #captions #checks #art #privacy #delivery schemas.
---

# Media specs

- Tunable values (loudness, true peak, drift, caption width and offset, burn-in, formats, music, duck level): read `python ${CLAUDE_PLUGIN_ROOT}/scripts/config.py --slug <slug> get <path>`. The numbers here are the **defaults** (same as the `demo.yaml` template); never hard-code them in an agent.
- Fixed values (codec, resolution, sample rate, tolerance of the length check) live here.

## Encode
```
ffmpeg -nostdin -y <inputs/filtergraph> -c:v libx264 -preset slow -crf 18 -maxrate 20M -bufsize 40M -profile:v high -pix_fmt yuv420p -r <source fps> -c:a aac -b:a 192k -ar 48000 -movflags +faststart media/final-16x9.mp4
```
| output | size |
|---|---|
| 16:9 | 1920x1080 |
| 9:16 | 1080x1920 |
| 1:1 | 1080x1080 |

- One encode, from raw clips + project.json: blur, motion, captions and mix applied in the same pass.
- Renderer: Remotion (`.demo/remotion/render.mjs`, default) or the ffmpeg fallback (`motion-fx` Render engine). Both meet every spec below; `#checks` measures both the same way.
- Record at the largest native size the platform gives; the render scales (`scale=1920:1080:flags=lanczos`). Never claim 1440p for a clip `ffprobe` does not show as 1440p.
- Web: Playwright `recordVideo` size MUST equal the viewport (a larger size pads, it does not scale). Default 1280x720; a larger viewport only if the app layout allows.
- **fps = source fps**, never faked by frame duplication. Web raw is capped at 25 fps, so its output is 25 fps. 60 fps only when every raw clip is a real 60 fps recording. Mixed fps: output at the lowest, resample only down. Record the real value in `#checks.outputs`.
- H.264 High, yuv420p, AAC 48 kHz 192 kbps, `+faststart`. **CRF governs quality; there is no bitrate target** (`-maxrate` is only a safety cap).
- Blur first in the graph (before scale/reframe) so bboxes stay in source-frame pixels.

## Loudness
Target **`targets.lufs` integrated (default -14) +-1 LUFS, true peak <= `targets.true_peak` dBTP (default -1)**.
```
loudnorm=I=<targets.lufs>:TP=<true_peak - 0.5>:LRA=11        # two-pass; default I=-14:TP=-1.5 (0.5 dB margin); set -ar 48000, loudnorm upsamples
[music][vo]sidechaincompress=threshold=0.05:ratio=8:attack=20:release=400     # ducking
```
- Music: `music.duck_db` (default -20) dB under VO when not ducked, fade-in 500 ms, fade-out 1500 ms.
- VO peaks <= -3 dBFS before mixing.

## Captions
Files: `media/final.vtt` and `media/final.srt`; per language add `.<lang>` (`final.vi.vtt`).

| limit | value |
|---|---|
| line | <= **`captions.max_chars` (default 42)** characters, <= 2 lines |
| cue | 1-6 s, <= 17 chars/s (soft) |
| start | within **`targets.caption_offset_ms` (default 200)** of the measured onset of its first word (captions check) |

- Break at phrases, never mid-word. No speaker labels or sound tags unless asked.
- Text = the written narration in `voice.language` (`narration.<voice.language>.md` if it exists, else `narration.md`), spelling and punctuation as written, never the spoken (lexicon) spelling.
- `captions.burn_in` (default false): burn in only when true; read it from demo.yaml, never store it in `#captions`.
- `captions.enabled: false`: no `#captions`, no VTT/SRT, no captions check.

| `captions.layout` | what it does |
|---|---|
| `overlay` | text over the picture at the cue `pos` |
| `band` | picture scaled to fit the width and aligned top, captions in the remaining bottom band (`#blur`/`#motion` coordinates go through the same scale) |
| `step_band` | a band naming each step, under the picture and never over it. Needs `burn_in: true` and Remotion |

`step_band`:
- Height: 168 px at 1080p for 16:9; 22% of the height for 9:16 and 1:1 (stacked, text may wrap). A title card covers the band too.
- Look: gradient `captions.band.from` -> `to`, progress bar for the whole video, `pill` in `captions.band.accent`, bold `head`, `sub`.
- Limits, replacing `max_chars`: `head` <= 36 characters, `sub` <= 57 (optional), one line each; `pill` short (<= 16); cue >= 3 s, `head` + `sub` <= 17 chars/s.
- Text comes from the `## Band copy` section of the narration file (step id, pill, head, sub). VTT/SRT text = `head` then `sub`.

## File naming
`<slug>` = lowercase ascii kebab-case. Scenes `sNN` (two digits).
```
.demo/<slug>/
  media/
    sNN.raw.webm            # non-web platforms may be .mp4/.mov/.mkv
    take-N.raw.mp4          # flow runner: one take, 30 fps constant rate, shared by its scenes
    sNN.vo.wav
    final-16x9.mp4  final-9x16.mp4  final-1x1.mp4      # language variant: final-16x9.<lang>.mp4
    final.vtt  final.srt
    thumb.png               # 1280x720 PNG
    render/                 # work folder (mix.wav = #mix.chain output), deleted once #checks pass
  art/                      # key art, owner art-designer: <id>.svg + <id>.png, readme-snippet.md
  qa-art.md                 # its QA report
```
`#events.clips[sid].file` is authoritative for raw clips. No other intermediate videos are kept.

## Delivery limits
- Thumbnail `media/thumb.png`: 1280x720 PNG (16:9, opaque, <= 2 MB).
- Title <= 100 characters, description <= 5000 characters. First chapter at 00:00.

## Render checks
Thresholds are the defaults; the project's `demo.yaml` overrides them (key in the threshold column). `#checks.results.*.threshold_*` records the value actually used.
| id | what | threshold (demo.yaml key, default) | how measured | owner on fail |
|---|---|---|---|---|
| vo | each `sNN.vo.wav` clean; `#voice` fields present | lead <= 200, trail <= 150, gaps <= 500 ms except declared pauses | `vo.py check <file> [--pause-ms N...]` exit 0 (run before mixing) | voice-producer |
| sync | rendered scene length vs timeline | drift <= `targets.max_drift_ms` (80) per scene | `ffprobe` the final; compare scene durations and VO onsets with `#timeline` (render-engineer knows each scene's cut points) | sync-editor |
| loudness | integrated LUFS, true peak | `targets.lufs` (-14) +-1 LUFS, <= `targets.true_peak` (-1) dBTP | ebur128 snippet: summary `I:` and `True peak` | sound-mixer |
| blur | every `sensitive` marker covered by `#blur` in space and time; bbox valid; strength enough | 0 gaps, 0 invalid, 0 weak | `project.py check-blur` (below) | privacy (`invalid`: the row's `owner`) |
| black | black frames not intended | none (>0.2 s) outside `allow.black` | blackdetect snippet | capture-operator |
| freeze | frozen video not intended | none (>=3 s) outside `allow.freeze` | freezedetect snippet | capture-operator |
| captions | chars/line, lines, onset offset (`step_band`: the limits under Captions) | <= `captions.max_chars` (42), <= 2 lines; **for EVERY cue** `abs(t_start - onset of its first word) <= targets.caption_offset_ms` (200) | parse `final.vtt`; onsets below | caption-writer |
| length | total duration vs `length_s` | +-10% (fixed) | `ffprobe -v error -show_entries format=duration -of csv=p=0 F` | storyboarder |

**Not applicable:** record `{"pass": true, "na": true, "why": "..."}`. Voice and music are off only by the `demo.yaml` decision: a missing `#voice` with an engine set is a FAIL.
```
voice.engine: none                            -> vo; sync: durations only; captions: chars and lines only
voice.engine: none and music.enabled: false   -> loudness too
captions.layout: step_band                    -> caption onset offset
no sensitive marker anywhere                  -> blur passes; #blur may be absent
```
**`allow` spans** (`#checks.allow`, from `#motion.allow` and the storyboard): intentional black (fade through black, title cards) and deliberate holds (screen static while VO explains) are not failures.
- List them per hold. If they cover > 30% of the duration the check is blind there: render-engineer puts the covered % in `detail`, and demo-qa samples frames inside allowed spans.
- Black/freeze are measured on the final render and tied to the nearest scene for blame.

**Caption onsets:** measure each word onset in the final audio.
1. Take a 10 ms RMS window; onset = first window above -40 dBFS after a silence, merging silences < 150 ms.
2. Match cues to words by order in `narration.md`.
3. Report the max over all cues and the count over the limit; one cue over = fail.

**`check-blur`** is geometric (no OCR, milliseconds); source px suffice because both renderers blur the source frame before zoom/reframe.
- Checks every frame the renderer shows (render fps = lowest fps of the clips on the timeline; per segment with `segments`); without `#timeline`, every clip frame.
- Frames shown after `scene_end` count while the last marker of a label has a box.
- Between two markers of a label the whole hull of both boxes must be covered (box shrunk 1 px for rounding).
- Strength `>= max(8, 0.3 x box height)`; pixelate counts x1.6.
- A scene showing another scene's footage of a shared clip file is `invalid` (owner sync-editor; with no `sensitive` marker `check-timeline` still reports it).
- Duplicate scene ids or bad `segments` = exit 2.

Change a project's values in its `demo.yaml`; change the defaults here and in `templates/demo.yaml` together.

Measuring snippets:
```
# loudness
ffmpeg -nostdin -nostats -i media/final-16x9.mp4 -vn -af ebur128=peak=true -f null - 2>&1 | tail -n 14
# black + freeze in one pass
ffmpeg -nostdin -i media/final-16x9.mp4 -vf "blackdetect=d=0.2:pix_th=0.10,freezedetect=n=-60dB:d=3" -an -f null - 2>&1 | grep -E "black_start|freeze_start"
# timeline shape (exit 0 pass, 1 fail; JSON with problems)
python ${CLAUDE_PLUGIN_ROOT}/scripts/project.py --slug <slug> check-timeline
# scene ms (#events marker t) -> final-timeline ms; "cut": true = not in the video
python ${CLAUDE_PLUGIN_ROOT}/scripts/project.py --slug <slug> map-time --scene s01 --t 1300 --t 3300
# blur coverage (exit 0 pass, 1 fail; JSON with gaps / invalid / weak)
python ${CLAUDE_PLUGIN_ROOT}/scripts/project.py --slug <slug> check-blur
# placement frame (privacy, one per region): raw frame at clip time t + offset_ms, region box drawn
ffmpeg -nostdin -y -ss T -i media/<clip file> -frames:v 1 -vf drawbox=x=X:y=Y:w=W:h=H:color=red:t=3 media/preview/b1.png
```
Every ffmpeg call in a script or snippet carries `-nostdin` (else it waits on a prompt or eats a loop's input) and `-y` when it writes a file (else a rerun keeps the stale file).

Blur filter, ffmpeg fallback only (Remotion draws its own blur from `#blur`):
```
[0:v]split[a][b];[b]crop=W:H:X:Y,boxblur=lr=min(25\,min(w\,h)/4):lp=3:cr=min(12\,min(cw\,ch)/4):cp=3[bl];[a][bl]overlay=X:Y:enable='between(t,T0,T1)'
# stronger, text-proof alternative: pixelate
[b]crop=W:H:X:Y,scale=iw/16:ih/16,scale=iw*16:ih*16:flags=neighbor[bl]
# clip time in s, each widened outward by one output frame of clip time (speed / fps s, the scene's highest speed)
T0 = t_start - margin_ms + offset_ms
T1 = t_end + margin_ms + offset_ms
```
- Blur the raw clip first, retime after.
- Moving regions (scroll): one region over the hull of consecutive markers. `keyframes` are optional and must still cover that hull; Remotion interpolates them, the ffmpeg fallback needs the OpenCV path (feature `blur`).

## Voice lexicon
Pronunciation rules, `apply-lexicon` and starter entries: skill `voice-over`.

## Spaces and time (one rule per key)
| key | space | time | mapping to the final render |
|---|---|---|---|
| `#events` bbox | recorded frame px of the scene clip (`bbox_space`) | marker `t` = ms since `scene_start` | clip time = `t + clips[sid].offset_ms` |
| `#blur` | `space:"source"`: frame px of the scene clip | `time:"scene"`: ms since `scene_start` (`t_start`, `t_end`, `margin_ms`, `keyframes`) | none stored: the render evaluates regions at the scene time of the clip frame it shows, through `segments` and cuts |
| `#motion` | `space:"source"`: frame px of the scene clip | `time:"timeline"`: ms on the final timeline | none for time; coordinates go through the same crop/scale/reframe as the clip |
| `#captions`, `#mix`, `#checks.allow` | n/a | ms on the final timeline | none |
| `#timeline` | n/a | ms: `in`/`out` on the clip, `start`/`end` on the final timeline; `speed` a factor (1.0 = unchanged) | n/a |

- `offset_ms` = clip time of `scene_start`.
- `#blur` does not depend on `#timeline`: it runs in parallel with sync-editor.
- To place anything that comes from a marker on the final timeline use `project.py map-time`, never your own arithmetic. A cut-out moment returns the start of the next kept segment, one before or after the kept footage the nearest end, both with `"cut": true`.

Frame rule (renderer and check-blur):
```
segment shows output frames  round(start*fps) .. round(end*fps) - 1
its frame j shows clip time  round(in*fps)/fps + j*speed/fps      # never past out: the last frame inside is held
scene without segments = one segment from in for end - start, then holds the last frame before out
```

## Speed and transitions
| footage | speed | on screen |
|---|---|---|
| action: tap, typing, scroll and its visible reaction | 1.0 to 1.15 | nothing |
| still: screen not changing, nothing processing | 0.5 to 4; longer stillness: cut it out | nothing |
| action sped up beyond 1.15 (max 2), or cut | max 2 | label required |
| system wait (loading, AI writing) sped up beyond 1.15, or cut | any | label required, with the real wait when known |

1. Label = a `callout` from motion-designer (e.g. "Sped up", "Sped up, 40 s wait").
2. sync-editor always lists every span that needs a label in its handoff `notes`; the director carries them into the effects stage.
3. No label can be drawn (`motion.level: none`, or the ffmpeg fallback): the director re-briefs sync-editor with "no labels" (actions and system waits <= 1.15, uncut) before motion and render.
4. motion-designer returns `blocked` (owner sync-editor) for listed spans it cannot label.

Transitions: scenes are contiguous on the timeline (no gap); a fade or dip is a `#motion` effect drawn over the boundary (`motion-fx`). Segment boundaries inside a scene are hard cuts.

## project.json schemas
Single source for every shape below; agents reference this section and never restate it. `schema` is always `1`. Write plain JSON: the comments are only for you.

**#events** (capture-operator; written per `platform-automation`):
```jsonc
{"schema":1,"platform":"web",
 "bbox_space":{"unit":"px","frame":[1280,720],"scale":1.0,"origin":[0,0]},      // the space of every marker bbox
 "clips":{"s01":{"file":"media/s01.raw.webm","w":1280,"h":720,"fps":25,"scale":1.0,"offset_ms":120,"duration_ms":9800}},
 "markers":[{"t":0,"scene":"s01","type":"scene_start","bbox":null,"label":""}],  // t = ms since scene_start
 "retries":{"s03":1}}
```
- `measure` marker: the on-screen box of a named target (`label` = its name), for spotlights and callouts; ignored by check-blur.
- A `key` marker may have `bbox: null`; a flow runner's `tap` `label` is the step id.
- Several scenes may share one clip `file` (a take), each with its own `offset_ms`. `duration_ms` is then the whole file's: bound a scene by its `scene_start`/`scene_end` markers, never by `duration_ms`, and keep its `#timeline` range inside them.

**#voice** (voice-producer):
```jsonc
{"engine":"edge","voice":"...","language":"en",
 "scenes":[{"id":"s01","file":"media/s01.vo.wav","duration_s":7.4,"words":18,
   "lead_ms":180,"trail_ms":140,                               // mandatory from here ...
   "sentences":[{"words":9,"start_ms":180,"end_ms":3600}],     // scene-relative ms
   "words_per_s":2.5,
   "pauses_ms":[400],                                          // ... to here; declared [pause] gaps, [] if none
   "lexicon_applied":[{"term":"AI","spoken":"ây ai"}]}]}
```
The mandatory fields are measured after `vo.py join` + `trim`; a scene without them fails the `vo` check.

**#timeline** (sync-editor):
```jsonc
{"total_s":14.0,
 "scenes":[
  {"id":"s01","clip":"media/s01.raw.webm","in":120,"out":7920,"speed":1.0,"start":0,"end":8000,"pad_end":200,"drift_ms":0,
   "vo":{"file":"media/s01.vo.wav","start":300,"end":7700,"speech":[480,7560]}},
  {"id":"s02","clip":"media/s02.raw.webm","in":500,"out":13000,"start":8000,"end":14000,"pad_end":0,"drift_ms":0,
   "segments":[{"in":500,"out":4500,"start":8000,"end":12000,"speed":1.0},       // optional
               {"in":9000,"out":13000,"start":12000,"end":14000,"speed":2.0}]}]}
```
- `vo.start/end` = the trimmed VO file on the final timeline; `vo.speech` = first and last spoken ms (from `lead_ms`/`trail_ms`). End cards and fades key off `speech[1]`.
- `voice.engine: none`: no `vo` in the scene entry, `drift_ms` 0.
- The sync check compares each rendered scene with `scenes[].start/end`.
- No `segments` = one segment from `in`, `start`, `end`, `speed`: footage stops at `out` and the last selected frame holds up to `end` (this is how a scene is padded). Without `out` the clip plays on, and check-blur requires cover for those frames too.

`segments` = several speeds or cuts inside one scene. `project.py check-timeline` validates it; `render.mjs` and `check-blur` exit 2 on bad segments:
```
non-empty and ordered; no hold segment
first start = scene start, last end = scene end; contiguous on the final timeline
in >= previous out                       # a gap = footage cut out
speed > 0; end - start = (out - in) / speed   # within one output frame
scene in/out = first in / last out; scene speed omitted
```

**#blur** (privacy). May be absent when nothing is to be hidden: `check-blur` passes without it as long as no `sensitive` marker exists.
```jsonc
{"schema":1,"space":"source","time":"scene",
 "regions":[{"id":"b1","scene":"s03","t_start":4100,"t_end":9200,"bbox":[820,300,420,60],
   "pad":12,"margin_ms":150,                       // px on all sides; ms before/after
   "mode":"boxblur","strength":25,                 // boxblur|pixelate
   "source":"events:sensitive:customer email","keyframes":null,
   "preview":"logs/b1.png"}]}                      // the placement frame
```
Every `sensitive` marker in `#events` must be covered (verified by `project.py check-blur`).

**#motion** (motion-designer; recipes in `motion-fx`):
```jsonc
{"schema":1,
 "engine":"ffmpeg",          // remotion (default)|ffmpeg|opencv|null: a hint, not a contract (used renderer: #checks.outputs.<ratio>.renderer)
 "level":"basic",            // none|basic|cinematic, copied from motion.level; none -> engine:null, effects:[]
 "space":"source","time":"timeline",
 "allow":{"black":[[0,300]],"freeze":[]},     // intentional spans for the checks, ms on the final timeline
 "effects":[
  {"scene":"s02","type":"zoom","t_start":4200,"t_end":5700,"params":{"center":[1240,610],"scale":1.6,"ease_in_ms":500,"ease_out_ms":400,"source_event":"s02@4700"}},
  {"scene":"s02","type":"cursor_highlight","t_start":4450,"t_end":5100,"params":{"bbox":[1180,580,120,60]}},
  {"scene":"s02","type":"ripple","t_start":4700,"t_end":5100,"params":{"center":[1240,610]}},
  {"scene":"s02","type":"callout","t_start":6000,"t_end":8500,"params":{"text":"Pick a template","anchor":[900,300],"arrow_to":[1240,610]}},
  {"scene":"s02","type":"spotlight","t_start":9000,"t_end":10500,"params":{"bbox":[1180,580,120,60],"pad":8,"radius":12,"dim":0.55}},   // only bbox required (source px): without it render.mjs exits 2
  {"scene":null,"type":"title_card","t_start":0,"t_end":2500,"params":{"title":"Invoice in 60 seconds","subtitle":"","bg":"#0B1020","image":"art/title-16x9.png"}},   // image optional
  {"scene":"s02","type":"fade","t_start":12000,"t_end":12300,"params":{"mode":"cross"}}]}
```
- `type` in `zoom, pan, cursor_highlight, ripple, callout, spotlight, title_card, fade, device_frame, reframe`.
- `title_card` `params.image`: path relative to `.demo/<slug>/`; the file must exist or `render.mjs` exits 2. The end card is the same effect with `art/end-<r>.png`. No image or engine `ffmpeg` = the text card.
- `params.aspects` (optional, e.g. `["9x16"]`) limits an effect to some outputs.
- Every effect derives from an `#events` marker or a storyboard camera note; none over a `#blur` region; effects the level cannot do are not written.

**#mix** (sound-mixer):
```jsonc
{"schema":1,"voice":{"gain_db":0},
 "music":{"file":"assets/music.mp3","license":"...","gain_db":-20,"fade_in_ms":500,"fade_out_ms":1500},   // or null (voice only); gain_db from music.duck_db
 "ducking":{"threshold":0.05,"ratio":8,"attack_ms":20,"release_ms":400},
 "chain":"<complete audio filter_complex incl. make-up gain and limiter>",   // single source of the final audio: render-engineer runs it as-is
 "target":{"lufs":-14,"tp_db":-1.5},          // from demo.yaml; tp_db = targets.true_peak - 0.5
 "preview":{"lufs":-14.2,"tp_db":-1.8}}       // that chain measured
```

**#captions** (caption-writer; not written when `captions.enabled` is false; times ms on the final timeline):
```jsonc
{"schema":1,"lang":"en","max_chars":42,"max_lines":2,      // from voice.language, captions.max_chars
 "cues":[{"i":1,"scene":"s01","t_start":300,"t_end":2900,"pos":"bottom","lines":["Create an invoice","in three clicks."]}]}   // pos: bottom|top
// layout step_band, cues without lines or pos:
{"i":1,"scene":"s01","t_start":300,"t_end":3900,"pill":"Step 1","head":"Create an invoice","sub":"Three clicks from the dashboard"}   // sub optional
```
Any other layout needs `lines`: the wrong shape is `render.mjs` exit 2. Burn-in is never mirrored here: render-engineer reads `captions.burn_in` from demo.yaml.

**#checks** (render-engineer, after render; every result carries its `owner`):
```json
{"schema":1,"outputs":{"16x9":{"file":"media/final-16x9.mp4","w":1920,"h":1080,"fps":25,"duration_s":84.2,"video_kbps":2400,"renderer":"ffmpeg"}},
 "allow":{"black":[[0,300]],"freeze":[]},
 "results":{"sync":{"pass":true,"measured_ms_max":42,"threshold_ms":80,"owner":"sync-editor","detail":""},
            "vo":{"pass":true,"scenes_checked":4,"failures":[],"owner":"voice-producer","detail":""},
            "loudness":{"pass":true,"lufs":-14.1,"tp_db":-1.6,"owner":"sound-mixer","detail":""},
            "blur":{"pass":true,"tracks":3,"frames_checked":620,"fps":25,"gaps":[],"invalid":[],"weak":[],"owner":"privacy","detail":""},
            "black":{"pass":true,"hits":[],"owner":"capture-operator","detail":""},
            "freeze":{"pass":true,"hits":[],"owner":"capture-operator","detail":""},
            "captions":{"pass":true,"max_chars":38,"cues":24,"cues_over_offset":0,"max_offset_ms":120,"owner":"caption-writer","detail":""},
            "length":{"pass":true,"target_s":90,"actual_s":84.2,"delta_pct":-6.4,"owner":"storyboarder","detail":""}},
 "pass":true}
```
`pass` = all results pass. `allow` = `#motion.allow` plus deliberate holds from the storyboard. A failing result names the owner; the director routes the fix and reruns only dependent keys.

**#art** (art-designer; key art, see skill `key-art`; paths relative to `.demo/<slug>/`):
```jsonc
{"schema":1,"mode":"video|standalone","source":"brief.md|<doc path>","language":"en","engine":"remotion|none","round":1,
 "style":null,               // below
 "assets":{"approved":"2026-11-25",     // below; null or missing = none
   "sheet":{"file":"art/assets/sheet.png","w":1024,"h":1536,"sha256":"<hex>","bg":"transparent|#FF00FF","flags":[]},
   "files":[{"id":"c01","role":"developer","file":"art/assets/c01.png","w":204,"h":312,"sha256":"<hex>","src":{"x":40,"y":36,"w":204,"h":312}}]},
 "items":[{"id":"title-16x9","role":"title_card|end_card|thumbnail|hero|social|pipeline|roster","ratio":"16x9|9x16|1x1|null",
   "w":1920,"h":1080,"svg":"art/title-16x9.svg","png":"art/title-16x9.png|null","bytes":{"svg":0,"png":0},   // w/h = SVG size = PNG IHDR
   "texts":[{"text":"...","from":"brief.md#Key message"}],      // every shown string: repo file path + line or anchor
   "places":[{"asset":"c01","x":64,"y":160,"w":136,"h":208}]}],
 "missing_png":[{"id":"...","why":"remotion declined | node < 18 | render failed"}],
 "repo":{"dir":"docs/images","files":[{"from":"art/hero.png","to":"docs/images/hero.png"}],"snippet":"art/readme-snippet.md"}}   // standalone only; the director places the files
```
| mode | ids and sizes (`art/<id>.svg` + `.png`) |
|---|---|
| video | `title-<r>` and `end-<r>` for each ratio in `formats` (16x9 1920x1080, 9x16 1080x1920, 1x1 1080x1080), `thumb` 1280x720, `hero` 1280x640, `social` 1200x630 |
| standalone | `hero` 1280x640, `pipeline` 1280x720, `roster` 1280x1600, `social` 1200x630 |

- An omitted element has no `texts` entry. `mode:"standalone"` has no `demo.yaml` (`language` from the source doc).
- `engine:"none"` = SVG only: every `png` null and listed in `missing_png`.
- Every PNG is opaque. No raster image or logo inside any art SVG.
- `thumb`: `art/thumb.svg` is an overlay layer that may leave a transparent window; `art/thumb.png` is its opaque preview on the style `bg` (`--bg <hex>`; `#0B1020` when `style` is null). The delivered `media/thumb.png` is the packager's.

`assets` = the user's own character images, only when the director recorded the user's approval (`approved` = that date). Rules: `key-art` `styles.md` (characters) and `checks.md` (P2).
- `files`: each copied to `art/assets/<id>.png` (RGBA); `role` = the agent or role it depicts; `sha256` of that PNG. The user's original path is never stored (P1).
- `sheet` (`null` or missing = one image per role): the one character sheet the user generated from the sheet prompt (`key-art` `characters.md`), copied byte for byte, never placed.
- With a sheet, `files` are its crops from `scripts/art_assets.py split`: ids `c01`... in reading order = the approved role order; `src` = the crop rect on the sheet; `bg`, `w`/`h` and `flags` (the split JSON `sheet.flags`: non-default flags, normally `[]`) from the split JSON.
- `places` (optional, per item, never on `thumb`): assets drawn over the SVG in list order; the SVG itself holds no character. `w`/`h` keep the aspect and never exceed the asset's size:
```
--layer art/<id>.svg --layer art/assets/<asset>.png@x,y,w,h ...
```

`style` (optional; written by art-designer, chosen by the user through demo-director; `null` or missing = no style, valid, no forced re-run):
```jsonc
{"codes":["A14","B5"],              // 1-3 catalogue codes (key-art/references/styles.md), at most one per group
 "core":"dark-artifact",            // the recipe resolved by the combination rule
 "custom":["accent #FF7A00"],       // at most 3 confirmed deltas (hex, type, shape)
 "source":"recommended",            // recommended: recommended combo, "you choose", skip or auto mode | catalogue: typed codes or keywords
                                    // custom: free text | reference: URL or image
 "confirmed":true,                  // false only in auto mode
 "reason":"...",
 "note":"...",                      // style attributes in words, never a URL, brand name, logo or private text
 "approximated":["A6 -> clipped blurred duplicate"],     // what art-designer could not apply as written
 "adjusted":["muted #8A93B0 -> #B8C0D9 for Q3"]}         // same
```

**#privacy** (privacy; audit results, separate from `#blur`; checks P1-P5 in `key-art/references/checks.md`):
```jsonc
{"schema":1,"art":{"art_version":3,      // `project.py get art --version` at audit time; lower than the current version = stale audit
  "pass":false,"checked":[{"id":"hero","svg":true,"png":true}],        // png:false = PNG not checked (SVG-only run)
  "findings":[{"id":"P1","item":"social","what":"email jo@acme.io in footer text","where":"svg text + png","severity":"blocker","owner":"art-designer"}]}}
```
- A finding's `id` is its check ID (P1-P5); its `owner` is `art-designer` (`privacy` for an audit gap).
- Any `<image>` or `data:image/*` is a blocker.
- The `recording` sub-key is a placeholder, not built in v1.

**#delivery** (packager):
```jsonc
{"title":"...","description":"...","chapters":[],"thumb":"media/thumb.png","files":[],
 "thumb_ms":31200}      // or null
```
`thumb_ms` = ms on the final timeline of the frame rendered under `art/thumb.svg` for `media/thumb.png`: inside the key-message scene, outside every `title_card` and `fade` span +-250 ms. `null` when no frame was rendered (no `art/thumb.svg` or no Remotion: the packager's plain thumbnail step).
