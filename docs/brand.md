# INDIQ brand

**INDIQ** · *India, Decoded.*

An India-focused geospatial and open-data platform: interactive maps, regional analytics and datasets, with the source of every number. The voice is precise, calm and evidence-first. INDIQ explains what a number is and where it came from, and never overstates it.

## Logo

The logo is the supplied artwork, used as it is: India's outline with a rising line of data points and a signal, a divider, the **INDIQ** wordmark with a teal **Q** tail, and *India, Decoded.* There are two originals, one for light backgrounds and one for dark backgrounds. They are never redrawn or recoloured.

| Asset | File | Use |
|---|---|---|
| Originals | `frontend/public/brand/source/indiq-logo-{light,dark}-original.png` | Source of every file below; do not edit |
| Full logo | `frontend/public/brand/indiq-logo-{light,dark}.png` (1200 px) and `.webp` (560 px, used in the app) | Documents, slides, README; app header and footer |
| Map symbol | `frontend/public/brand/indiq-mark-{light,dark}.png` / `.webp` | Square or very small spaces |
| Favicon | `frontend/public/favicon.ico` (16/32/48), `favicon.png` | Browser tabs (light artwork) |
| App icons | `frontend/public/apple-touch-icon.png`, `brand/icon-192.png`, `brand/icon-512.png` | Home screen and installed app (dark artwork) |
| Social preview | `frontend/public/brand/og-image.png` (1200×630) | Open Graph / Twitter cards |

All derived files are made by `python3 scripts/build_brand.py` (needs Pillow), which only trims empty margin, crops the map symbol and resizes. To change the logo, replace the two originals and rerun it.

In the app, use `frontend/src/components/navigation/Logo.tsx`: `<Logo />` (full logo), `<Logo compact />` or `<LogoMark />` (map symbol). The light artwork shows in the light theme and the dark artwork in the dark theme; a blend mode lets each plain background merge with the page surface.

**Do:** keep clear space around the logo and use the right version for the background.
**Don't:** recolour, redraw, stretch or crop the logo, or place it on busy imagery.

## Colour

| Role | Dark theme | Light theme |
|---|---|---|
| Background | `#070b14` (midnight) | `#f6f5f1` (paper) |
| Surface | `#0b1220` / `#101a2c` / `#16223a` | `#ffffff` / `#f1efe9` / `#e8e5dc` |
| Text | `#e7edf6` / `#a3b1c7` / `#7a89a3` | `#0e1726` / `#435066` / `#5f6b7e` |
| Accent (brand) | `#2cc7db` electric cyan | `#0a7d91` deep teal |
| Accent (fills, buttons) | `#14a8bd` | `#0891a8` |

Chart, map and AQI colours are separate, validated palettes; see [design-system.md](design-system.md). The brand accent is never used to encode data values.

## Typography

* **Geist Variable** for the interface and headings: tight tracking on large headings (−0.02 to −0.035 em).
* **IBM Plex Mono** for numbers, identifiers, metadata and code (tabular figures).
* The wordmark is custom geometry, not typeset text.

## Tone

* **Tagline:** "India, Decoded."
* **One-liner:** "Explore India's public data through interactive maps, regional analytics and datasets, with the source of every number."
* Say what a value *is* ("mean of 3 stations", "Census 2011 count"). Credit publishers by name. Avoid hype, "AI-powered" claims, and superlatives the data can't back up.
