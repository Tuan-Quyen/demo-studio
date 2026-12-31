# SVG craft

How to write an SVG that passes `render.mjs --art` and looks the same in the PNG. Enforced by P2, P5, Q2, Q5, Q7 (`checks.md`).

## Skeleton
```svg
<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="640" viewBox="0 0 1280 640">
  <title>alt text</title><desc>alt text</desc>
  <rect width="1280" height="640" fill="#0B1020"/>  <!-- first shape: full canvas in bg, so the PNG is opaque -->
  <text x="64" y="220" font-family="'Inter','Segoe UI','Helvetica Neue',Arial,'Liberation Sans','DejaVu Sans',sans-serif"
        font-size="88" font-weight="700" fill="#FFFFFF">Product name</text>
</svg>
```
- `width` and `height`: plain pixel numbers equal to the id's size (no `%`, no units); `viewBox` = `0 0 W H`. The top layer is checked against `--size`.
- `art/thumb.svg` only: draw `bg` outside the window (path with an even-odd hole, `fill-rule="evenodd"`), window transparent.
- `<title>` and `<desc>` carry the alt text: audited like any text (P1), no `from` entry unless shown.

## Allowed vs rejected by the lint
| Allowed | Rejected (exit 2) |
|---|---|
| shapes, `path`, `text`, `tspan`, `g`, `defs`, `linearGradient`/`radialGradient`, `pattern`, `clipPath`, `marker`, `use`, filters `feDropShadow` and `feGaussianBlur` (background shapes only) | `<script`, any `on*=` attribute, `<foreignObject>`, `<image>` (logos, screenshots, any raster) |
| `fill="url(#id)"`, `marker-end="url(#id)"`, `<use href="#id">` | `href` / `xlink:href` / `url(` pointing anywhere except `#id` or `data:font/*` (so also `<a href>`, `http(s):`, `file:`, `data:image/*`, `data:image/svg+xml`) |
| `style` and `<style>` with local rules | `@import`, `style="...url(http..)"` |
| `@font-face` with a `data:font/*` source (only for a missing script) | external fonts, web fonts |

- Write attributes literally: entity-encoding (`&#x6F;nclick`) or case-varying to dodge the lint is rejected or flagged as P5.
- Never `backdrop-filter` or CSS `blur()` on text or panels: both leak in headless Chrome.
- Fake glass with a blurred duplicate of the background clipped to the panel (`clipPath`).
- Gradients stay inside the opaque background (none to transparent); no raster texture (grain, noise, paper).
- No logos in v1: the product name is `<text>` in the sans stack; decline a logo request. An `<image>` or `data:image/*` found by privacy is a blocker.

## Text
- `<text>` with explicit `x`/`y`, one `<tspan>` per wrapped line; compute wraps with the 0.60 em budget (`typography.md`).
- RTL scripts: `text-anchor="end"` and `direction="rtl"`.
- Position by `y` baseline; avoid `dominant-baseline` (differs across renderers).
- No `textLength`/`lengthAdjust` to squeeze text: follow the overflow order (`typography.md`).
- PNG and SVG can differ in width (installed system fonts): keep a 10% width slack and check Q7.

## Verify
1. Lint; exit 2 means fix the SVG.
2. Render; `w`/`h` in the JSON come from the PNG IHDR and must equal the size.
3. View the PNG (squint test) and compare its text with the SVG (Q7).
4. With `places` (approved character assets): add one placed layer per place, in list order, after the SVG layer.
5. `art/thumb.png` preview: render `art/thumb.svg` alone over the style bg; never `--bg transparent`.
```
node .demo/remotion/render.mjs --art --size WxH --layer art/<id>.svg --out art/<id>.png --check-only   # 1: {ok:true, mode:"art", w, h, layers}
node .demo/remotion/render.mjs --art --size WxH --layer art/<id>.svg --out art/<id>.png                # 2
     --layer art/<id>.svg --layer art/assets/<a>.png@X,Y,W,H [--layer ...]                             # 4: layers of the same command
     --bg <style bg hex>                                                                               # 5: #0B1020 when #art.style is null
```
Placed assets (step 4):
- The engine keeps the aspect inside the rect; a rect outside the canvas or larger than the asset = exit 2: shrink the rect, never upscale.
- Leave the rect empty in the SVG: no text, arrow or label under an asset.

## Sources
Contract: `remotion/render.mjs --art` (README, `motion-fx` CLI section). The lint is the enforced rule, not the browser's own limits on SVG images (`unverified`).
