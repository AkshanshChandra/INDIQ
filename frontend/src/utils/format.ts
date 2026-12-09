const IST = 'Asia/Kolkata'

export function formatNumber(v: number | null | undefined, opts: Intl.NumberFormatOptions = {}): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—'
  return new Intl.NumberFormat('en-IN', { maximumFractionDigits: Math.abs(v) >= 100 ? 0 : 1, ...opts }).format(v)
}

/** Compact Indian-style: 12.5 L, 1.21 Cr. */
export function formatCompact(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  const a = Math.abs(v)
  if (a >= 1e7) return `${(v / 1e7).toFixed(2)} Cr`
  if (a >= 1e5) return `${(v / 1e5).toFixed(1)} L`
  if (a >= 1e3) return `${(v / 1e3).toFixed(1)}k`
  return formatNumber(v)
}

/** Rupee amounts in the Indian convention: ₹ crore values above 1 lakh crore are shown in lakh crore. */
export function formatRupees(v: number | null | undefined, unit: string): string {
  if (v === null || v === undefined) return '—'
  if (unit === '₹ crore') {
    if (Math.abs(v) >= 1e5) return `₹${formatNumber(v / 1e5, { maximumFractionDigits: 2 })} lakh cr`
    return `₹${formatNumber(v, { maximumFractionDigits: 0 })} cr`
  }
  if (unit === '₹ lakh') return `₹${formatNumber(v, { maximumFractionDigits: 0 })} lakh`
  return `₹${formatNumber(v, { maximumFractionDigits: 0 })}`
}

export function formatValue(v: number | null | undefined, unit: string): string {
  if (v === null || v === undefined) return '—'
  if (unit.startsWith('₹')) return formatRupees(v, unit)
  if (unit === 'persons' || unit === 'households') return formatCompact(v)
  if (unit === '%') return `${formatNumber(v, { maximumFractionDigits: 1 })}%`
  if (unit === 'index') return formatNumber(v, { maximumFractionDigits: 0 })
  return `${formatNumber(v)}${unit ? ` ${unit}` : ''}`
}

export function formatDate(iso: string | null | undefined, opts: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }): string {
  if (!iso) return '—'
  return new Intl.DateTimeFormat('en-IN', { timeZone: IST, ...opts }).format(new Date(iso))
}

export function formatDateTime(iso: string | null | undefined): string {
  return formatDate(iso, { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false }) + (iso ? ' IST' : '')
}

/** Period label appropriate for an indicator granularity. */
export function formatPeriod(iso: string | null | undefined, granularity: string): string {
  if (!iso) return '—'
  switch (granularity) {
    case 'label': return iso
    case 'hour': return formatDate(iso, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false }) + ' IST'
    case 'month': return formatDate(iso, { month: 'short', year: 'numeric' })
    case 'season': return `Jun–Sep ${new Date(iso).getUTCFullYear()}`
    case 'year': return String(new Date(iso).getUTCFullYear())
    case 'census': return 'Census 2011'
    case 'fiscal_year':
    case 'agri_year': { const y = new Date(iso).getUTCFullYear(); return `${y}-${String((y + 1) % 100).padStart(2, '0')}` }
    case 'survey': { const y = new Date(iso).getUTCFullYear(); return y === 2015 ? 'NFHS-4 (2015-16)' : y === 2019 ? 'NFHS-5 (2019-21)' : String(y) }
    default: return formatDate(iso)
  }
}

export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return 'never'
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.round(s / 60)} min ago`
  if (s < 86400) return `${Math.round(s / 3600)} h ago`
  if (s < 86400 * 45) return `${Math.round(s / 86400)} days ago`
  if (s < 86400 * 400) return `${Math.round(s / 86400 / 30)} months ago`
  return `${(s / 86400 / 365).toFixed(1)} years ago`
}

export const CATEGORY_LABEL: Record<string, string> = {
  'air-quality': 'Air quality', climate: 'Climate & rainfall', demographics: 'Demographics', boundaries: 'Boundaries', economy: 'Economy', other: 'Other',
}
export const LEVEL_LABEL: Record<string, string> = {
  country: 'Country', state: 'State / UT', district: 'District', city: 'City', former_state: 'Former state (2011)', station: 'Station',
}
export const FREQUENCY_LABEL: Record<string, string> = {
  hourly: 'Hourly', daily: 'Daily', monthly: 'Monthly', annual: 'Annual', decennial: 'Every 10 years', static: 'Static', unknown: 'Unknown',
}
