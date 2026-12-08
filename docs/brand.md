# INDIQ brand

**INDIQ** · *India, Decoded.*

An India-focused geospatial and open-data platform: interactive maps, regional analytics and datasets, with the source of every number. The voice is precise, calm and evidence-first. INDIQ explains what a number is and where it came from, and never overstates it.

## Logo

The symbol is an abstract, geometric India: a broad north tapering to a peninsula, drawn as a kite of four facets. Its inner lines read as coordinate axes and as links in a data network. They meet at a node near the country's geographic centre (the Zero Mile Stone in Nagpur). The wordmark is uppercase and drawn as geometric strokes. The tail of the **Q** carries the accent, a small "decode" gesture.

| Asset | File | Use |
|---|---|---|
| Primary logo, dark backgrounds | [`frontend/public/brand/indiq-logo-on-dark.svg`](../frontend/public/brand/indiq-logo-on-dark.svg) | Headers, slides, README (dark mode) |
| Primary logo, light backgrounds | [`frontend/public/brand/indiq-logo-on-light.svg`](../frontend/public/brand/indiq-logo-on-light.svg) | Documents, README (light mode) |
| Symbol only | [`frontend/public/brand/indiq-mark.svg`](../frontend/public/brand/indiq-mark.svg) | Avatars, compact spaces; mid-teal works on light and dark |
| Wordmark only | `frontend/public/brand/indiq-wordmark-on-{dark,light}.svg` | Where the symbol already appears nearby |
| Favicon | `frontend/public/favicon.svg`, `favicon.ico` (16/32/48), `apple-touch-icon.png` | Browser and home-screen icons |
| App icons | `frontend/public/brand/icon-192.png`, `icon-512.png` (from `app-icon.svg`), `site.webmanifest` | Installed web app |
| Social preview | `frontend/public/brand/og-image.png` (1200×630, from `og-image.svg`) | Open Graph / Twitter cards |

In the app, use the components in `frontend/src/components/navigation/Logo.tsx`: `<Logo />` for the lockup, `<Logo compact />` or `<LogoMark />` for the symbol, and `<Wordmark />`. They take their colours from the theme tokens, so they adapt to light and dark. Product constants (name, tagline, repository URL) live in `frontend/src/brand.ts`.

**Do:** keep clear space of at least half the symbol's width around the logo. Use the symbol alone below 24 px. Keep the symbol accent-coloured and the wordmark in the text colour.
**Don't:** recolour the facets individually, add glows or gradients, stretch the logo, set the wordmark in another typeface, or place it on busy imagery without a solid backing.

All marks are vector paths with no font dependency. PNGs were rasterised from the SVG sources in this folder; regenerate them if the sources change.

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
