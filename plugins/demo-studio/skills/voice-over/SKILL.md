---
name: voice-over
description: Load when choosing a voice engine or voice, setting `voice` in demo.yaml, generating or measuring voice-over, fixing pronunciation (lexicon) or pacing, or when the user records their own voice (voice-producer, demo-director, scriptwriter). Engines, voice choice, lexicon, natural speech rates, `[pause]`, own-voice recording, VO output and sync consequences.
---

# Voice-over

- Settings live in `demo.yaml` (`config.py --slug <slug> get voice`): `engine`, `name`, `language`, `rate`, `pitch`, `lexicon`. Never copy values elsewhere.
- Owner of the audio: voice-producer. Decisions are the user's; the director asks and records them.
- `setup_tools.py --options voice` shows the engines with status and size.

## 1. Engines
| Engine | Cost / key | Quality | Vietnamese | Toolkit feature | Settings |
|---|---|---|---|---|---|
| `edge` (recommended) | free, needs internet | good, neutral | `vi-VN-HoaiMyNeural` (warm female), `vi-VN-NamMinhNeural` (calm male) | `voice-edge` | `name`, `rate`, `pitch` |
| `kokoro` | free, offline, heavy (PyTorch) | good, fewer languages | check the voice list for `language`; else use `edge` | `voice-kokoro` | `name`, `rate` |
| `elevenlabs` | paid, key `ELEVENLABS_API_KEY` | most natural, emotional | multilingual model | `voice-elevenlabs` | `name` (voice id), `rate` |
| `recorded` | the user's own voice | the user's | any | none (ffmpeg via `capture`) | section 5 |
| `none` | no voice-over | - | - | none | - |

| setting | range | recommended |
|---|---|---|
| `rate` (global) | "+0%", -30..+30% | `en-US-AndrewNeural` -10% (tested), other `en-*` neural voices -5%, `vi-VN-*` +0% |
| `pitch` (`edge` only) | "+0Hz", -50..+50 | - |

- Edge voices read fast: cut words before slowing further. After scene 1 check `#voice.scenes[].words_per_s` and adjust `rate` in 5% steps (director records it in `demo.yaml`).
- Clone a voice only with the owner's written consent.
- Do not offer OpenAI or Google TTS: no toolkit feature yet.
- API keys live only in environment variables, never in files, `demo.yaml`, briefs or chat; never print them.

## 2. Choosing
| brief | default |
|---|---|
| no-budget Vietnamese demo | `edge` with `vi-VN-NamMinhNeural` (male, calm); alternative HoaiMy (female, warm) |
| premium or emotional launch | `elevenlabs` |
| founder/personal story | `recorded` |

1. One voice per video; match gender and tone to the brief's audience and tone.
2. Ask at the voice stage (`config.py pending --stage voice`): engine, then voice from samples (voice-producer `samples` mode), then rate.
3. The director records the answer in `demo.yaml`; a paid engine also needs the install-approval flow in `run-kits`.

## 3. Pronunciation lexicon
`voice.lexicon` maps a written term to its spoken spelling. It changes the **TTS input only**: `narration.md` and captions keep the written text; caption-writer aligns to it.
```
config.py --slug <slug> apply-lexicon (--text|--file|stdin) [--json]    # returns the text and an `applied` list; never substitute by hand
# whole word, case-sensitive, longest match first
```
When `language` ≠ `voice.language`: read `narration.<voice.language>.md`; the localizer proposes entries for kept source-language terms.
1. Before TTS scan the narration for terms likely mispronounced in `voice.language`: English words and brands in a non-English narration, acronyms, numbers, money, dates, domains, abbreviations.
2. A term not in the lexicon -> `needs-input` with proposed entries (term -> spelling) and a default. The director asks the user (auto mode may approve) and records them. Never invent spellings silently.
3. Test tricky terms on one scene first.
4. After TTS transcribe the scene (faster-whisper, feature `captions`). This catches gross errors only: whisper writes "AI" for any pronunciation of it.
5. So for each lexicon-candidate term cut a <= 3 s preview to `media/preview/lex-<term>.wav` and list it in the handoff. The director asks the user to listen (auto mode: accept and log the term as unverified in STATE.md).
6. Still wrong -> `needs-input` proposing a rephrase to scriptwriter. Never edit `narration.md`.
```
# examples for vi: suggestions only, never auto-applied
AI -> ây ai      YouTube -> du túp      UI -> diu ai      URL -> diu a eo
1.250.000 ₫ -> một triệu hai trăm năm mươi nghìn đồng
example.com -> example chấm com
```

## 4. Pacing
| language | natural words/s |
|---|---|
| `en` | 2.4-2.6 |
| `vi` | 2.8-3.0 (measured: `edge` HoaiMy ~2.9-3.0 incl. pauses) |

- Budget and which length decides: `demo-storytelling` (rate en 2.5, vi 3.0, else 2.5; calibrate from `#voice` after the first scene). The measured VO decides lengths.
- A scene whose **measured** `words_per_s` (words / speech seconds) > 1.3x natural is rushed: `needs-input` to scriptwriter/localizer with the line. Cut or split words, never change speed per scene.
- `voice.rate` is global: change it in steps of +-5% and re-measure.
- `[pause]` in `narration.md` is a 400 ms gap between sentence clips (`vo.py join`); captions ignore it.

## 5. Recording your own voice (`engine: recorded`)
1. The user records in a quiet room: close mic, pop filter, same distance and energy for every take.
2. One 48 kHz WAV per scene at `.demo/<slug>/vo-src/sNN.wav`, about 0.3 s of silence at both ends. No lexicon (the speaker reads the written text).
3. voice-producer cleans each file (`ffmpeg -nostdin -af highpass=f=80,afftdn=nf=-25`) and normalises loudness to the `media-specs` targets.
4. It writes `media/sNN.vo.wav` and measures it like TTS.
5. Missing or unusable takes -> `needs-input` listing scene ids.

## 6. Output and measurement
`media/sNN.vo.wav` in the format of `media-specs`; `project.json#voice` shape in `media-specs` (project.json schemas, incl. `scenes[].lexicon_applied`).
1. Make **one sentence per TTS call** (raw TTS has ~0.85 s tails and ~0.9 s gaps inside one request).
2. Join, trim and check; never hand-roll trimming:
```
vo.py join <out> <wavs...> --gap-ms 300 --edge-ms 50      # a [pause] = gap 400 ms
vo.py trim <in> <out> --lead-ms 200 --trail-ms 150
vo.py check <file> --pause-ms 400                         # one per [pause]; exit 1 = fail, blocks the handoff
```
3. Take durations from `ffprobe`, not from the engine; check clipping (peaks <= -3 dBFS).
4. Record `lead_ms`, `trail_ms`, `sentences`, `words_per_s` in `#voice`.
5. render-engineer and sound-mixer re-run `vo.py check` before mixing.

## 7. Sync consequences
The footage is recorded before the voice: sync-editor fits it to the VO (speed, hold, cut), and a voice change never re-records.
```
narration, voice or lexicon change -> config.py diff -> voice -> timeline -> motion, captions, mix -> render
```
Dependency order: `run-kits` §6. A lexicon change needs no confirmation.

Adapted from the voiceover skill of DemoBuilder (https://github.com/quocthai179/DemoBuilder, MIT, (c) 2026 quocthai179).
