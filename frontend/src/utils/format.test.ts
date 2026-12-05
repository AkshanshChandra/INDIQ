import { describe, expect, it } from 'vitest'

import { aqiCategory } from './colors'
import { toCsv } from './download'
import { formatCompact, formatPeriod, formatValue, timeAgo } from './format'

describe('format', () => {
  it('uses Indian units for large counts', () => {
    expect(formatCompact(1_210_854_977)).toBe('121.09 Cr')
    expect(formatCompact(9_429_408)).toBe('94.3 L')
    expect(formatCompact(4_568)).toBe('4.6k')
    expect(formatCompact(null)).toBe('—')
  })
  it('formats values by unit', () => {
    expect(formatValue(31.14, '%')).toBe('31.1%')
    expect(formatValue(942.45, 'mm')).toBe('942 mm')
    expect(formatValue(null, 'mm')).toBe('—')
  })
  it('labels periods by granularity', () => {
    expect(formatPeriod('2025-06-01T00:00:00Z', 'season')).toBe('Jun–Sep 2025')
    expect(formatPeriod('2025-01-01T00:00:00Z', 'year')).toBe('2025')
    expect(formatPeriod('2011-03-01T00:00:00Z', 'census')).toBe('Census 2011')
  })
  it('describes recency', () => {
    expect(timeAgo(new Date(Date.now() - 5 * 60_000).toISOString())).toBe('5 min ago')
    expect(timeAgo(null)).toBe('never')
  })
})

describe('aqiCategory', () => {
  it.each([[0, 'Good'], [100, 'Satisfactory'], [101, 'Moderate'], [301, 'Very poor'], [500, 'Severe']])('%i → %s', (v, label) => {
    expect(aqiCategory(v)?.label).toBe(label)
  })
  it('returns null without a reading', () => expect(aqiCategory(null)).toBeNull())
})

describe('toCsv', () => {
  it('escapes quotes, commas and spreadsheet formulas', () => {
    const csv = toCsv([{ region: 'Pune, MH', note: 'say "hi"', v: '=1+1' }])
    expect(csv.split('\n')[1]).toBe(`"Pune, MH","say ""hi""",'=1+1`)
  })
})
