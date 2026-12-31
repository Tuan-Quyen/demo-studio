---
name: key-art
description: "Load when making or checking marketing images (art-designer writing SVG + PNG key art, privacy auditing art, demo-qa verifying art). The single home of the visual rules for title/end cards, thumbnail art, hero, social, pipeline and roster images: composition, typography, color, formats and sizes, SVG craft for `render.mjs --art`, the chibi role characters used in every style, the style catalogue, and the one check list P1-P5 / Q1-Q10."
---

# Key art

Visual rules for static marketing images: the only home, agent files hold none.
- Schemas (`project.json#art`, `#privacy`, `title_card.params.image`, `#delivery.thumb_ms`): `media-specs`.
- Render command `render.mjs --art`: `motion-fx`.

## Who loads what
| Agent | Loads |
|---|---|
| art-designer | this file + all references, incl. `references/styles.md` (whole file) |
| demo-director (style question) | `references/styles.md`: the `## Picker` section and the keyword tables only |
| privacy (art audit) | `references/checks.md` (P1-P5 only) |
| demo-qa (art mode) | `references/checks.md` (Q1-Q10), `references/formats.md` for sizes, `references/color.md` and `references/composition.md` for thresholds, `references/styles.md` hints and core recipes and `references/characters.md` for Q10 |
| packager (thumbnail) | `references/formats.md` (thumbnail rows) + `references/checks.md` (Q2, Q8, P3) |

Style rules live only in `references/styles.md`. An agent, command or README names the file and the codes, never restates a rule.

## References
| File | Holds | Sources it cites |
|---|---|---|
| `references/composition.md` | hierarchy, focal point, grid, safe areas, whitespace | Figma design principles; opentextbc graphic design ch.3 |
| `references/typography.md` | font stacks, scale, text limits, overflow order, RTL/CJK | WCAG 2.2 contrast-minimum; opentextbc ch.3 |
| `references/color.md` | tokens, brand colors, contrast formula and ratios, opaque background | WCAG 2.2 contrast-minimum; WebAIM contrast; GitHub social preview docs |
| `references/formats.md` | image ids, sizes, roles, file budgets, thumbnail layers | GitHub social-media-preview docs |
| `references/svg-craft.md` | SVG that passes the `--art` lint and renders the same in PNG | project contract (`render.mjs --art`) |
| `references/characters.md` | chibi role characters: model, props, sizes, placement, vector or user assets, sheet prompt | project-own (user-approved README art set) |
| `references/styles.md` | keyword codes A-G, core recipes, combination and recommendation rules, picker copy | cited per row (S1-S29), project-own S0 |
| `references/checks.md` | the only check list: P1-P5, Q1-Q10, which file gets which check, copy rules, squint test | all of the above |
| `assets/style-picker.html` | template of the picker page (`scripts/style_picker.py`, director step 0): approximate previews of the 12 core recipes | tokens copied from `styles.md` (tested) |

## Mandatory rules
1. Trace every string to a source (`texts[].from` = repo file path + line or anchor). Never invent a count, version, claim or name; omit a missing fact (Q1).
2. No raster inside any SVG: no image, screenshot or logo. Vector illustration is allowed; the product name is a text wordmark (P2).
   - Only exception: the user's own character images, approved by the user and placed as PNG layers at render time (`#art.assets`, `characters.md`, `svg-craft.md`).
3. Opaque background in every PNG. Only the source layer `art/thumb.svg` may hold a transparent window (`formats.md`, Q2).
4. System font stacks only: no web fonts, no `@import`. Budget text width for the widest fallback (`typography.md`).
5. Minimum text size: 16 px native in video art, 22 px native in README images (`checks.md`, Q4).
6. Measure contrast on the pixels behind the text, never assume it from tokens (`color.md`, Q3).
7. Remove private data, never fake it (P1). No text, arrow or shape over a blurred region (P4).
8. One focal element per image; the accent color marks one idea (`composition.md`, squint test in `checks.md`).
9. SVG `width`/`height` equal the delivered PNG size exactly; `render.mjs --art --check-only` passes before any render (`svg-craft.md`).
10. Every set shows its roles as chibi characters, in every style, at the sizes in `characters.md`; the style only sets their treatment (Q10).
11. Findings name a check ID (P1-P5, Q1-Q10); never restate a check's content elsewhere.

## Workflow (art-designer)
1. Read the source: `brief.md` + `localization.md`, or the standalone source doc. Missing, empty or no product name -> `needs-input`, generate nothing.
2. Pick the ids and sizes for the run (`formats.md`).
3. Build the copy deck: each string with its `from`, within the text limits (`typography.md`).
4. If `#art.style` is set, resolve the codes from the brief into one recipe (`styles.md`); never ask the user.
5. If a style conflicts with a key-art rule, the rule wins; record the fix in `style.adjusted`.
6. Place the characters: model, role props, sizes; approved user assets first (`characters.md`).
7. Lay out on the grid and safe areas (`composition.md`), apply tokens (`color.md`), write the SVG (`svg-craft.md`).
8. Run `--check-only`, render each PNG, read the IHDR size from the JSON.
9. View each PNG once (squint test, `checks.md`).
10. Self-check Q1-Q7, Q9 and Q10 before handing off; privacy and demo-qa run the formal pass.

## Declined in v1
Decline with a one-line reason; `needs-input` only when the source cannot be served without one:
- screenshots, logos, photos, any raster other than approved character assets
- raster textures (grain, noise, paper), animation, web fonts
- gradients outside an opaque background
