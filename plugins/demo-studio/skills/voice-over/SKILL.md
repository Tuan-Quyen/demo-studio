---
name: voice-over
description: Load when choosing a voice engine or voice, setting `voice` in demo.yaml, generating or measuring voice-over, fixing pronunciation (lexicon) or pacing, or when the user records their own voice (voice-producer, demo-director, scriptwriter). Engines, voice choice, lexicon, natural speech rates, `[pause]`, own-voice recording, VO output and sync consequences.
---

# Voice-over

Settings live in `demo.yaml` (`config.py --slug <slug> get voice`): `engine`, `name`, `language`, `rate`, `pitch`, `lexicon`. Never copy values elsewhere. Owner of the audio: voice-producer. Decisions are the user's; the director asks and records them. `setup_tools.py --options voice` shows the engines with status and size.

## 1. Engines
| Engine | Cost / key | Quality | Vietnamese | Toolkit feature | Settings |
|---|---|---|---|---|---|
| `edge` (recommended) | free, needs internet | good, neutral | `vi-VN-HoaiMyNeural` (warm female), `vi-VN-NamMinhNeural` (calm male) | `voice-edge` | `name`, `rate`, `pitch` |
| `kokoro` | free, offline, heavy (PyTorch) | good, fewer languages | check the voice list for `language`; else use `edge` | `voice-kokoro` | `name`, `rate` |
| `elevenlabs` | paid, key `ELEVENLABS_API_KEY` | most natural, emotional | multilingual model | `voice-elevenlabs` | `name` (voice id), `rate` |
| `recorded` | the user's own voice | the user's | any | none (ffmpeg via `capture`) | section 5 |
| `none` | no voice-over | - | - | none | - |

Recommended `rate` (edge voices read fast; cut words before slowing further): `en-US-AndrewNeural` -10% (tested), other `en-*` neural voices -5%, `vi-VN-*` +0%. After scene 1 check `#voice.scenes[].words_per_s` and adjust in 5% steps (director records it in `demo.yaml`).

`rate` ("+0%", -30..+30%) is global; `pitch` ("+0Hz", -50..+50) is `edge` only. Cloning a voice only with the owner's written consent. OpenAI and Google TTS are not supported yet (no toolkit feature): do not offer them. API keys live only in environment variables, never in files, `demo.yaml`, briefs or chat; never print them.

## 2. Choosing
- Default by brief: no-budget Vietnamese demo -> `edge` with `vi-VN-NamMinhNeural` (male, calm; recommended default), HoaiMy (female, warm) as the alternative; premium or emotional launch -> `elevenlabs`; founder/personal story -> `recorded`.
- One voice per video. Match gender and tone to the brief's audience and tone.
- Ask at the voice stage (`config.py pending --stage voice`): engine first, then voice from samples (voice-producer `samples` mode), then rate; the director records the answer in `demo.yaml`; a paid engine also needs the install-approval flow in `run-kits`.

## 3. Pronunciation lexicon
When `language` ≠ `voice.language` the localizer proposes entries for kept source-language terms; the narration read here is `narration.<voice.language>.md`.
`voice.lexicon` maps a written term to its spoken spelling. It changes the **TTS input only**: whole word, case-sensitive, longest match first, done by `config.py --slug <slug> apply-lexicon (--text|--file|stdin) [--json]` (returns the text and an `applied` list; never substitute by hand). `narration.md` and captions keep the written text; caption-writer aligns to it.
- Before TTS scan the narration for terms likely mispronounced in `voice.language`: English words and brands in a non-English narration, acronyms, numbers, money, dates, domains, abbreviations. A term not in the lexicon -> `needs-input` with proposed entries (term -> spelling) and a default; the director asks the user (auto mode may approve) and records them. Never invent spellings silently.
- Examples (`vi`): `AI` -> `ây ai`, `YouTube` -> `du túp`, `UI` -> `diu ai`, `URL` -> `diu a eo`, `1.250.000 ₫` -> `một triệu hai trăm năm mươi nghìn đồng`, `example.com` -> `example chấm com`. Suggestions only, never auto-applied.
- Test tricky terms on one scene first. After TTS transcribe the scene (faster-whisper, feature `captions`): this round-trip only catches gross errors, because whisper writes "AI" (or the written form) for any pronunciation of an acronym or loanword. So for each lexicon-candidate term voice-producer also cuts a <= 3 s preview to `media/preview/lex-<term>.wav` and lists it in the handoff; the director asks the user to listen (auto mode: accept and log the term as unverified in STATE.md).
- Still wrong after the lexicon -> `needs-input` proposing a rephrase to scriptwriter. Never edit `narration.md`.

## 4. Pacing
| language | natural words/s |
|---|---|
| `en` | 2.4-2.6 |
| `vi` | 2.8-3.0 (measured: `edge` HoaiMy ~2.9-3.0 incl. pauses) |

Budget: `demo-storytelling` (rate en 2.5, vi 3.0, else 2.5; calibrate from `#voice` after the first scene). A scene whose **measured** `words_per_s` (words / speech seconds) > 1.3x natural is rushed (e.g. a 19-word comma-less sentence read at 4.7 words/s): `needs-input` to scriptwriter/localizer with the line; cut or split words, never change speed per scene. `voice.rate` is global: change it in steps of +-5% and re-measure. `[pause]` in `narration.md` is a 400 ms gap between sentence clips (`vo.py join`); captions ignore it. The measured VO decides lengths (rules in `demo-storytelling`).

## 5. Recording your own voice (`engine: recorded`)
Quiet room, close mic, pop filter, same distance and energy for every take. One 48 kHz WAV per scene at `.demo/<slug>/vo-src/sNN.wav`, about 0.3 s of silence at both ends. voice-producer cleans each file (`ffmpeg -nostdin -af highpass=f=80,afftdn=nf=-25`), then normalises loudness to the `media-specs` targets, writes `media/sNN.vo.wav` and measures it like TTS. No lexicon (the speaker reads the written text); missing or unusable takes -> `needs-input` listing scene ids.

## 6. Output and measurement
`media/sNN.vo.wav` in the format of `media-specs`; `project.json#voice` shape in `media-specs` (project.json schemas, incl. `scenes[].lexicon_applied`). Durations come from `ffprobe`, not from the engine. Raw TTS has ~0.85 s tails and ~0.9 s gaps inside one request, so: **one sentence per TTS call**, then `vo.py join <out> <wavs...> --gap-ms 300 --edge-ms 50` (a `[pause]` = gap 400 ms), `vo.py trim <in> <out> --lead-ms 200 --trail-ms 150`, `vo.py check <file> --pause-ms 400` (one per `[pause]`; exit 1 = fail, blocks the handoff). Never hand-roll trimming. Record `lead_ms`, `trail_ms`, `sentences`, `words_per_s` in `#voice`; check clipping (peaks <= -3 dBFS). render-engineer and sound-mixer re-run `vo.py check` before mixing.

## 7. Sync consequences
The footage is recorded before the voice; sync-editor fits it to the VO (speed, hold, cut). A narration, voice or lexicon change -> `config.py diff` -> voice -> timeline -> motion, captions, mix -> render (dependency order: `run-kits` §6; a lexicon change needs no confirmation). A voice change never re-records.

Adapted from the voiceover skill of DemoBuilder (https://github.com/quocthai179/DemoBuilder, MIT, (c) 2026 quocthai179).
