import type { EconIndicator, LegendBin } from '@/types/api'
import { formatNumber, formatValue } from '@/utils/format'

/** Section routes, in navigation order. `category` is the backend indicator category. */
export const ECON_SECTIONS = {
  industry: { category: 'econ-industry', title: 'Industry and Business', path: '/economy/industry' },
  agriculture: { category: 'econ-agriculture', title: 'Agriculture', path: '/economy/agriculture' },
  employment: { category: 'econ-employment', title: 'Employment', path: '/economy/employment' },
  infrastructure: { category: 'econ-infrastructure', title: 'Infrastructure and Development', path: '/economy/infrastructure' },
  living: { category: 'econ-living', title: 'Living Standards', path: '/economy/living-standards' },
} as const

export const CATEGORY_TITLE: Record<string, string> = {
  'econ-performance': 'Economic performance', 'econ-industry': 'Industry and business', 'econ-agriculture': 'Agriculture',
  'econ-employment': 'Employment', 'econ-infrastructure': 'Infrastructure and development', 'econ-living': 'Living standards',
}

export const LEVEL_NAME: Record<string, string> = { country: 'India', state: 'States & UTs', district: 'Districts' }

export function fmt(v: number | null | undefined, ind: Pick<EconIndicator, 'unit'>): string {
  if (v === null || v === undefined) return '—'
  if (ind.unit === 'index') return formatNumber(v, { maximumFractionDigits: 3, minimumFractionDigits: 3 })
  if (ind.unit === '%') return `${formatNumber(v, { maximumFractionDigits: 2 })}%`
  return formatValue(v, ind.unit)
}

/** Value in the indicator's unit, plus the unit as a separate label (for tables and axes). */
export function unitLabel(ind: Pick<EconIndicator, 'unit' | 'price_basis' | 'base_year'>): string {
  const basis = ind.price_basis ? `${ind.price_basis === 'constant' ? `constant ${ind.base_year ?? ''} prices` : 'current prices'}` : ''
  return [ind.unit === 'index' ? 'index 0–1' : ind.unit, basis].filter(Boolean).join(' · ')
}

export function directionText(ind: Pick<EconIndicator, 'higher_is'>): string {
  return ind.higher_is === 'better' ? 'Rank 1 = highest value' : ind.higher_is === 'worse' ? 'Rank 1 = lowest value (better)' : 'Ranked from highest value'
}

/** Quantile classes (up to 6) for a set of values, in the legend format used by the map components. */
export function quantileBins(values: number[], k = 6): LegendBin[] {
  if (!values.length) return []
  const s = [...values].sort((a, b) => a - b)
  const q = (p: number) => s[Math.min(s.length - 1, Math.max(0, Math.round(p * (s.length - 1))))]
  const edges = [...new Set(Array.from({ length: k + 1 }, (_, i) => q(i / k)))]
  if (edges.length < 2) return [{ min: s[0], max: s[s.length - 1], label: formatNumber(s[0]), color_index: 0 }]
  return edges.slice(0, -1).map((lo, i) => ({ min: lo, max: edges[i + 1], label: `${formatNumber(lo)}–${formatNumber(edges[i + 1])}`, color_index: i }))
}

export function binIndex(v: number, bins: LegendBin[]): number {
  const i = bins.findIndex((b) => v <= b.max)
  return i === -1 ? bins.length - 1 : i
}

// Primary/secondary/tertiary: one ordered, muted scale (it is a composition, not three unrelated categories).
export const SECTOR_COLOR: Record<string, string> = { primary: '#5f8f6b', secondary: '#c08a3e', tertiary: '#2f5f8f' }

export { regionPath as profilePath } from '@/seo/paths'

export const STATUS_LABEL = { integrated: 'Integrated', partial: 'Partial', not_integrated: 'Not integrated', not_ingested: 'Not ingested here' } as const
