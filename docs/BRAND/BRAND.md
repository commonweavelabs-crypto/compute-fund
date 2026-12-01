# Compute Fund — Official Brand Kit (SET IN STONE 2026-11-26, Gui's order)

> **THE logo = two solid bright-green squares, one upper-left + one lower-right, meeting
> corner-to-corner (stepped diagonal), on any background (transparent by default).**
> Wordmark when needed: **COMPUTE FUND** in bold caps to the right of the mark.
> This is the ONLY logo for social media, videos, webpages and all marketing material.
> NO re-designs, NO new variants, NO draft marks. Never regenerate/re-draw the mark —
> paste the ready-made assets below. Source of the order: Gui, 2026-11-26 (the "back
> and forth ends today" message). The website header signature glyph (`▚` in
> `chrome.tsx`) already matches this mark; the 10 episode slide decks use it too.

## Sampled brand colors (exact, from Gui's official files)
| Token | Hex | Where sampled |
|---|---|---|
| **Brand Green** | **`#5CFE9D`** | interior core of BOTH squares, median + mean identical (`#5DFE9D` median) |
| Navy Black (bg) | `#060E17` | the composition's dark navy-black background |
| Text (dark bg) | `#FFFFFF` | wordmark over dark backgrounds |
| Text (bright bg) | `#060E17` | wordmark over bright/white backgrounds (inverted variant) |

Use `#5CFE9D` everywhere the accent green is needed. Do NOT eyeball a different green.

## Asset inventory
All under `Documents/Compute-Fund/BRAND/` (mirrored into this repo at `docs/BRAND/`):

| File | Use |
|---|---|
| `cf_logo_official_mark.jpg` / `.png` | the master raster (Gui's verbatim file) — 468×404, on navy-black |
| `cf_logo_official_with_text.jpg` / `.png` | master lockup banner — 1524×404, on navy-black |
| `cf_logo_mark_transparent_468.png` | **transparent mark** — paste on any background |
| `cf_logo_mark_transparent_936.png` | 2× transparent mark (NEAREST upscale — squares stay perfect) |
| `cf_logo_with_text_transparent_dark.png` | transparent lockup, WHITE text → use on dark backgrounds |
| `cf_logo_with_text_transparent_light.png` | transparent lockup, NAVY text → use on bright/white backgrounds |
| `cf_logo_vector_only_squares.svg` | **vector mark** — squares are exact rects, infinitely scalable |
| `cf_logo_vector_lockup_white-text.svg` | vector lockup, white wordmark (dark bg) — text embedded as paths |
| `cf_logo_vector_lockup_navy-text.svg` | vector lockup, navy wordmark (bright bg) — text embedded as paths |

Desktop working copies: `Desktop\COMPUTE FUND Logo-Animations\`.
Archive (DO NOT USE): `Documents/Compute-Fund/logo-archive/` — the old chevron draft + its composites.

## Vector geometry (canonical, from the master)
- Square edge: **117 units** each (measured ≈112–123 in the raster incl. glow; 117 standardized, equal).
- Arrangement: upper-left rect at (0,0); lower-right at (117,117) — **corner-to-corner, no gap**.
- Wordmark: consolas bold (site font-family is JetBrains Mono/"Cascadia Mono"/mono; Consolas Bold
  is the installed stand-in — text is embedded as paths so no font is needed to render the SVG).
- Gap mark→wordmark = 42 units (0.357 × SQ). Wordmark cap-height = 46 units (0.393 × SQ) →
  font-size 71 (@2048 upm). Text center raised 7 units above the squares' center.

## PROPORTION LAW (text ↔ squares — measured from the official reference, 2026-11-26)
Measured straight off `cf_logo_official_with_text.png` (Gui's correct reference). **Every
lockup — raster and vector, every size — is built to these exact ratios. No exceptions.**
Let S = square edge length (S = 244 px in the master; S = 117 units in the SVGs):
1. **Wordmark cap-height = 0.393 × S** (96 px at S=244; 46 units at S=117). Font = Consolas
   Bold (cap ≈ 0.647 em → font-size ≈ 0.607 × S).
2. **Gap mark → wordmark = 0.357 × S** (87 px; 42 units), measured ink-to-ink.
3. **Wordmark center sits 0.061 × S above the squares' center** (−15 px; −7 units) — text rides
   slightly high, exactly as in the official file.
4. **Word gap (ink blank between COMPUTE and FUND) = 0.213 × S** (52 px; 25 units) — the official
   runs its letters tight; don't loosen the word space.
All raster lockups + both vector lockups + the video initial frame (the S=244 lockup centered
on 1600×896 black) were rebuilt to this law on 2026-11-26 and verified programmatically against
their own ink (cap/S = 0.389–0.393, gap/S = 0.357–0.359, off/S = −0.059…−0.061, wordgap/S = 0.213
on every file). Never hand-eye a bigger or smaller wordmark again — rebuild via these numbers.

## Website implementation (the logo AS CODE — the header is the living proof)
The homepage header renders the brand **entirely with real text + CSS — no image file at all**:

```html
<!-- components/chrome.tsx (verbatim) -->
<Link href="/" className="brand" aria-label="Compute Fund home">
  <span className="sig">▚</span>
  <b>COMPUTE&nbsp;FUND</b>
</Link>
```
```css
/* app/globals.css (verbatim, dark "Terminal Commons" theme) */
.brand { display: flex; align-items: center; gap: 10px; }
.brand .sig { color: var(--accent); font-size: 20px; }   /* --accent: #5cff9d "phosphor green" */
.brand b { font-family: var(--font-display); letter-spacing: 1px; }  /* JetBrains Mono/mono */
```
That is the header logo: the `▚` (U+259A quadrant block) glyph colored by `--accent`, plus
real text **COMPUTE FUND** (non-breaking space between words) in the mono display font.
It is vector by nature (text), infinitely crisp, and it is already exactly the official
two-squares-with-wordmark lockup. **This code IS the website usage law — do not redesign it,
do not swap it for a raster image.** (Color nuance: site token `#5cff9d` vs sampled official
`#5CFE9D` differ in the blue channel by one 8-bit step (255 vs 254) — JPEG noise from Gui's
screenshot; treat `#5CFE9D` as the brand token, keep the site CSS untouched.)

## Usage rules
1. Background is NEVER baked in — use the transparent/vector assets on any color.
2. Dark background → white-text variant. Bright background → navy-text variant. The squares
   stay `#5CFE9D` in both.
3. For AI-video initial frames: generate the ambience (image model), then composite the
   transparent/vector mark on top — the mark itself is never AI-baked (Gui's standing law).
4. Upscaling for print/billboards: use the SVG. If rasterizing, scale the transparent PNG with
   NEAREST so squares stay perfectly sharp.
