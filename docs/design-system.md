# Design system

The INDIQ identity (logo, colour roles, typography and tone) is described in [brand.md](brand.md). This page covers the interface system built on it.

Built with the **UI/UX Pro Max** skill (`--design-system` for "geospatial data intelligence analytics platform", density 8, motion 4) and the **dataviz** method for charts.

* **Style:** Data-Dense Dashboard. Hairline grids and borders instead of stacked rounded cards, mono numerals, restrained motion.
* **Palette:** The skill's default for this product type was corporate blue on light. Following the brief (navy/charcoal, cyan/teal accent, dark first), the base was changed to deep navy surfaces (`#070b14` → `#16223a`) with a cyan accent (`#2cc7db`), plus a warm off-white light theme (`#f6f5f1`).
* **Typography:** Geist Variable (UI and headings) + IBM Plex Mono (numbers, metadata, code), self-hosted via Fontsource. Base size 15 px, line height 1.55.
* **Tokens:** CSS custom properties in `frontend/src/index.css`, exposed to Tailwind v4 through `@theme inline` (`bg-surface-1`, `text-ink-2`, `border-line`, …). Components never use raw hex values.

## Chart colours (validated)
Run through the dataviz palette validator (CVD separation, normal-vision floor, lightness band, chroma, contrast) against the actual surfaces:

| Slot | Dark (`#0b1220`) | Light (`#ffffff`) |
|---|---|---|
| 1 teal | `#14a8bd` | `#0891a8` |
| 2 orange | `#e76624` | `#f47230` |
| 3 violet | `#9887ef` | `#6a4ce2` |
| 4 amber | `#d28e05` | `#f2a600` |
| 5 magenta | `#e24d8b` | `#ee7fac` |
| 6 green | `#0aac23` | `#008a17` |

Dark passes every check; light passes with a contrast warning for slots 2, 4 and 5, so every chart also carries a legend, a data table and CSV export (the "relief rule").

* **Sequential:** single-hue blue for rainfall and teal for demographics, light→dark on light backgrounds and dark→light on dark (low values recede into the surface).
* **AQI:** CPCB's six National AQI categories. They always appear with a text label, never as colour alone.
* **Rules applied:** one y-axis per chart (incompatible units are never dual-axised), colours follow the entity rather than its rank, values in text tokens rather than series colours, and legends whenever there are two or more series.

## Maps
Map styles are built in code (`frontend/src/components/maps/mapStyle.ts`) from the same tokens, with a dark and a light palette. The base map recedes, and data layers and the selected region carry the contrast. Floating map panels use a translucent surface with a light blur so the geography stays visible behind controls; nowhere else in the product uses blur.

## Motion
Motion (framer-motion) for page transitions, the shared-layout nav indicator, number count-ups, drawer and modal transitions, chart entrances and scroll reveals. Durations are 120–300 ms, exits faster than entrances. `MotionConfig reducedMotion="user"` plus a CSS `prefers-reduced-motion` override disable non-essential motion.

## Accessibility
Skip links; visible focus rings; keyboard-operable map controls, tabs (roving tabindex), segmented radios and the ⌘K combobox; `aria-live` result counts; colour never the sole carrier of meaning; axe-core checks in component tests.
