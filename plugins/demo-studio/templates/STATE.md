# Demo studio state

- Slug: <slug>
- Pipeline: <new | script | shoot | rerecord | revoice | cut | fix | review>
- Stage: <1 content | 2 record | 3 captions | 4 voice | 5 timing | 6 effects | 7 music | 8 output>
- Current step: <n — agent — task>
- Gates: G1 <pending|approved> · G2 recording <pending|approved> · G3 <pending|approved>
- Confirmations: storyboard <pending|approved> · RECORD <date, scenes, approved step ids | pending> · text <pending|approved|none> · art <pending|approved|none>
- Recommended for the rest: <no | yes, date>
- Decisions: <stage: choice (user | recommended), ...; demo.yaml holds the values>
- Tools approved: <features or none>
- Style (<slug>): <codes> + <custom> (source, confirmed, date) | none — one line per slug

## Steps
| # | Agent | Output | Status (todo/doing/done/blocked) | Note |
|---|---|---|---|---|
| <n> | <agent> | <file or project.json#key> | <status> | <note or none> |

## Fix log
- <date> <symptom> → <agent> → <result> (or none)

## Next action
<who does what next, or the question waiting for the user>
