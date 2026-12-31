# Characters (every style)

- Every key-art set shows its roles as chibi characters, whatever `#art.style` is (also `style: null`).
- A reader must tell the roles apart from the characters before reading a label.
- The style changes only the treatment (outline, fills, effects), named per recipe in `styles.md` `## Core recipes`.
- A B code never removes the characters: B1 line art, B5 robot details (visor, antenna), B6 doodle lines change the treatment only.
- Model = the user-approved README art set (`styles.md` Sources notes). Enforced by P2, Q5, Q7, Q10 (`checks.md`).

## Model
- Chibi, about 3 heads tall: big head, large dark eyes with one highlight, small mouth; full body, standing, front or three-quarter view.
- Same height and line weight across the set.
- Default treatment: dark outline 2–3 px, flat fills, one shadow tone per colour (cel shading), no gradients or textures. A recipe treatment replaces it.
- Shared kit: same hair and face model with small variations (ponytail, glasses, cap), ID badge on a lanyard, dark trousers, boots or sneakers.
- Role identity: one jacket colour per role (distinct within one image, from the recipe palette) + 1–2 props in hand that name the job.
- Same model for a role in every image of the set.
- No roles (video title, end and thumbnail art of a single app): one character as the user of the product, holding its main object.
- Jacket colours are shapes, never under text; labels sit on the card or background, never on a character.

| Role | Props | Role | Props |
|---|---|---|---|
| orchestrator | cape + compass | devops | cap + rocket + server box |
| developer | laptop `</>` + wrench | writer | open book |
| qa | clipboard with ticks + test tube | architect | ruler + set square |
| debugger | magnifier + bug tablet | pm | task board |
| reviewer | magnifier + checklist | designer | colour palette |
| security | sunglasses + shield with lock | analyst | magnifier + chart |
| database | cylinder stack | retrospective | binoculars |

Role not listed: pick the object its source line names.

## Size and placement
Heights are the character's drawn height; width follows the aspect.

| Image | Characters | Layout (px) |
|---|---|---|
| hero 1280x640 | 3: main role in the middle + 2 others | disc in the recipe's light shape tone (isometric `#C7D2FE`) c(983,330) r232; middle 320 tall, top 200, centred on the disc x; sides 0.8x (about 250), feet on the same baseline y 520, overlapping the middle by about 35 px; middle drawn last (on top); group width ≈ disc diameter |
| social 1200x630 | 3, as hero | disc c(930,340) r215; middle 320 tall, top 220, centred on x 930; sides 0.75x (about 240); baseline y 540 |
| pipeline 1280x720, up to 5 stages (node 200x290) | 1 per node | 190 tall, top = node top + 12, centred in the node; label below at node top + 250 |
| pipeline 1280x720, more than 5 stages (node 166 tall, width fits its characters) | 1 per character (a grouped stage holds several) | 120 tall, top = node top + 10, centred; label below; rows may snake with explicit arrows |
| command pipeline (node 140x204) | 1 per node | 120 tall, top = node top + 10, centred; label below |
| roster 1280x1600 (card 466x184; 368x184 with 15+ roles, `composition.md`) | 1 per card | 168 tall, top = card top + 8, centred in the card's left 172 px (148 px on a 368 card); name + job text from card x + 172 (x + 148) |
| video title / end card | 1–3 | group height = 50% of the canvas height, on the visual side (`composition.md`) |
| thumbnail | 1 | 50% of the height, outside the transparent window and the badge keep-out |

Never shrink the group to fit: shorten text instead. A character smaller than these sizes is a Q10 finding.

## Source
Pick one source per set, never mix the two (`thumb` alone is always vector):
1. The user's own character images, one per role, when the director recorded the approval (`#art.assets`): placed as PNG layers (`svg-craft.md` Verify 4; P2).
2. Otherwise vector, drawn by art-designer in the recipe treatment, under ~60 paths each; list simplifications in `style.approximated`.

Approved assets:
- Form: one image per role, or one character sheet made from the prompt below and cut with `scripts/art_assets.py split` (crops in reading order = the approved role order; `#art.assets.sheet`).
- Never placed on `thumb`.
- Never draw over or recolour an asset; no text on it.
- Keep the aspect; scale down only, never up, to the sizes above.

## Sheet prompt
Output of art-designer in `Mode: sheet-prompt`: one English prompt in a fenced block in the reply, never a file. The user runs it in their own image tool.
`facts` lists: the roles in order, the minimum crop height, the background rule.

The prompt must ask for:
- One image, every role of the run exactly once; reading order (row by row, left to right) = the role list; at most 5 per row.
- Same model, height and line weight for all (`## Model`); each with its jacket colour (hex from the recipe palette) and props.
- Background: transparent; if the tool cannot, one solid flat `#FF00FF` (no gradient, floor, shadow or vignette). Never white, grey or black: `art_assets.py` refuses them.
- Every character fully inside the image, with an empty gap of at least 5% of the image width to its neighbours and the edges.
- No overlap, shared prop, cast or ground shadow, or sparkles between characters.
- No text, letters, numbers, labels, logos, watermark or UI (a `</>` or tick drawn as a prop shape is fine); no real person's face or brand.
- The largest size the tool offers (portrait when there are more than 2 rows).

Limits:
- Each crop must be at least as tall as the largest height this run places that role at (`## Size and placement`; hero main 320 px). `facts` states that minimum.
- Shorter crop: regenerate or use vector characters, never upscale.
- Privacy: role names, props and visual words only. Never the product name, customer, user or app data, nor anything from `brief.md` beyond the roles.
- An asset keeps its own colours in every style; the style applies to everything around it.
