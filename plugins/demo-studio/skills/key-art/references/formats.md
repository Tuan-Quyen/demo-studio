# Formats and sizes

Enforced by Q2, Q8 (`checks.md`). Record shape (`project.json#art`, ids, `missing_png`): `media-specs`.

## Image ids and sizes (px)
| Run | id | Size | Role | Notes |
|---|---|---|---|---|
| video | `title-16x9`, `end-16x9` | 1920x1080 | `title_card`, `end_card` | only ratios listed in `formats` of `demo.yaml` |
| video | `title-9x16`, `end-9x16` | 1080x1920 | same | same |
| video | `title-1x1`, `end-1x1` | 1080x1080 | same | same |
| video | `thumb` | 1280x720 | `thumbnail` | layer with a transparent window, see below |
| video | `hero` | 1280x640 | `hero` | text from `brief.md` only |
| video | `social` | 1200x630 | `social` | text from `brief.md` only |
| standalone | `hero` | 1280x640 | `hero` | from the source doc |
| standalone | `pipeline` | 1280x720 | `pipeline` | stage flow with gates |
| standalone | `roster` | 1280x1600 | `roster` | all agents by role; taller than the other ids |
| standalone | `social` | 1200x630 | `social` | from the source doc |

- Files: `art/<id>.svg` + `art/<id>.png`.
- A ratio missing from `formats` gets no card; adding one produces that ratio's cards only.

## Size rules
- SVG `width` and `height` equal the id's size, and so does the PNG IHDR read back by `render.mjs --art` (Q2).
- `hero` (1280x640) is GitHub's recommended social preview size; `social` (1200x630) is the open-graph size for other platforms. The user uploads, not the team.
- Budgets (Q8): delivered `media/thumb.png` <= 2 MB; `social` and `hero` PNGs <= 1 MB (GitHub's limit).
- Over budget: simplify the SVG (fewer shapes) or shrink the `places` rects of character assets, then re-render; still over -> `needs-input`. PNG has no quality knob.

## Thumbnail layer model
| File | What | Transparency |
|---|---|---|
| `art/thumb.svg` | overlay layer; text on the left, a transparent window on the right | window transparent (the only transparent area in any art file) |
| `art/thumb.png` | preview of the SVG rendered over the style `bg` (`--bg <hex>`; `#0B1020` when `#art.style` is null) | opaque |
| `media/thumb.png` | delivered file: packager composites a blurred frame (`--layer frame.png --layer art/thumb.svg`, default opaque `--bg`) | opaque, 1280x720, <= 2 MB |

- Only the packager builds `media/thumb.png`, from a render-pass frame that applies `#blur`; it also picks the frame. The frame is always 16:9 whatever `formats` says.
- Keep the bottom-right 22% x 16% empty (player duration badge); put nothing over the window (P4).

## Sources
- GitHub Docs, Customizing your repository's social media preview: https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/customizing-your-repositorys-social-media-preview (fetched 2026-11-24: PNG, JPG or GIF; under 1 MB; 640x320 minimum; 1280x640 recommended; PNG transparency supported).
- 1200x630 for `social`, the 2 MB thumbnail budget and the other sizes are project decisions (`media-specs`), not claims of that page.
