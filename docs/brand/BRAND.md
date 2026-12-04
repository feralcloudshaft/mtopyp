# Assay brand

**Assay** (n.): the test of a metal's purity. Here, the test of whether a model's edge is real: every
forecast is scored against what the market actually did.

## Mark

A reliability diagram, the chart that measures calibration: two axes with calibration ticks, the
diagonal of perfect calibration (green), and one amber point exactly on it, a forecast that held up.
The diagonal stops short of the point on both sides, so the mark works on any background.

| File | Use |
|---|---|
| `assay-logo-dark.svg` / `assay-logo-light.svg` | Mark + wordmark, for dark / light backgrounds (README, docs) |
| `assay-mark-dark.svg` / `assay-mark-light.svg` | Mark alone, 32 px and up |
| `assay-icon.svg` (= `web-next/app/icon.svg`) | Favicon and app icon: dark tile, heavier strokes, no ticks (they vanish below 32 px) |

The top bar draws the heavy cut inline (`web-next/components/TopBar.tsx`) in the theme tokens.

## Colour

| Role | Dark | Light | UI token |
|---|---|---|---|
| Ink (axes, wordmark) | `#F0F0F0` | `#0A0A0A` | `--text` |
| Calibration line | `#3AD08A` | `#128250` | `--up` |
| Forecast point | `#FFA028` | `#E08600` | `--amber` |
| Background | `#000000` / `#0A0A0A` tile | `#FFFFFF` | `--bg` |

Light-theme green and amber are darker so they hold contrast on white.

## Type

- Wordmark: **IBM Plex Mono SemiBold**, uppercase `ASSAY`, tracking +0.12 em; outlined in the SVGs so
  it renders without the font installed.
- Interface: IBM Plex Mono (data) and IBM Plex Sans Condensed (labels), as in the terminal.

## Rules

- Keep clear space around the mark of at least the size of the amber point.
- Do not recolour the point or the line, rotate the mark, or add effects (shadows, gradients).
- Do not set the wordmark in another font or in lowercase.
- The Python package (`ctb`) and env vars (`CTB_*`) keep their old names on purpose.


---

[📡 free trading signals — daily picks](https://194-242-56-10.sslip.io/m/gh)
