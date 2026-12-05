// Validated palettes (see docs/design-system.md). Text never uses these colours; marks do.

export const SERIES_VARS = ['--series-1', '--series-2', '--series-3', '--series-4', '--series-5', '--series-6']
export const seriesColor = (i: number) => `var(${SERIES_VARS[i % SERIES_VARS.length]})`

/** CPCB National AQI categories. Always shown with a text label, never colour alone. */
export const AQI_CATEGORIES = [
  { min: 0, max: 50, label: 'Good', color: '#3ba55c', ink: '#04130a' },
  { min: 51, max: 100, label: 'Satisfactory', color: '#a3c853', ink: '#111806' },
  { min: 101, max: 200, label: 'Moderate', color: '#f2c94c', ink: '#1d1503' },
  { min: 201, max: 300, label: 'Poor', color: '#f2994a', ink: '#1f0f02' },
  { min: 301, max: 400, label: 'Very poor', color: '#eb5757', ink: '#200404' },
  { min: 401, max: 500, label: 'Severe', color: '#a8323e', ink: '#ffffff' },
] as const

export function aqiCategory(v: number | null | undefined) {
  if (v === null || v === undefined) return null
  const r = Math.round(v)
  return AQI_CATEGORIES.find((c) => r >= c.min && r <= c.max) ?? AQI_CATEGORIES[AQI_CATEGORIES.length - 1]
}

// Sequential single-hue ramps (low -> high). Dark: low values recede into the dark surface.
const RAMPS = {
  blue: { dark: ['#0f2a47', '#1757ac', '#2370cd', '#338ced', '#6aabf1', '#b6d5f8'], light: ['#cce3fd', '#9dc8f7', '#6aabf1', '#338ced', '#2370cd', '#0e3d7e'] },
  teal: { dark: ['#0c2d33', '#0b5a66', '#0b7d8e', '#14a8bd', '#57cbdb', '#a8e6ee'], light: ['#d3f0f4', '#a4dfe8', '#5fc3d3', '#14a8bd', '#0a7d91', '#06505d'] },
}

export function rampFor(indicatorId: string): keyof typeof RAMPS {
  return indicatorId.startsWith('rainfall') ? 'blue' : 'teal'
}

export function sequentialColors(indicatorId: string, theme: 'dark' | 'light'): string[] {
  return RAMPS[rampFor(indicatorId)][theme]
}

export function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}
