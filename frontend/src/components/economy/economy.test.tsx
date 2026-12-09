import { fireEvent, screen } from '@testing-library/react'

import { axeViolations, renderWithProviders } from '@/test/utils'
import type { DistributionItem, EconIndicator, ProfileCard } from '@/types/api'
import { formatPeriod, formatValue } from '@/utils/format'

import { binIndex, fmt, quantileBins } from './econ'
import { MetricCard } from './MetricCard'
import { RankingTable } from './RankingTable'
import { SectorBar } from './SectorComposition'

// Test fixtures only (synthetic values).
const IND: EconIndicator = {
  id: 'pc_nsdp_current', name: 'Per capita income (per capita NSDP), current prices', short_name: 'Per capita income', description: '', unit: '₹',
  category_id: 'econ-performance', granularity: 'fiscal_year', aggregation: 'mean', higher_is: 'better', value_kind: 'official_estimate',
  value_kind_label: 'Official estimate', price_basis: 'current', base_year: '2011-12', reference_period: 'fiscal_year', breakdown: {},
  comparability_key: 'k', dataset_id: 'mospi-state-accounts', dataset_title: 'State accounts', provider: 'MoSPI', source_url: 'https://example.org', license_name: 'GODL',
}

describe('economic formatting', () => {
  it('formats rupees in the Indian convention and periods as published', () => {
    expect(formatValue(3024621, '₹ crore')).toBe('₹30.25 lakh cr')
    expect(formatValue(54000, '₹ crore')).toBe('₹54,000 cr')
    expect(formatValue(317801, '₹')).toBe('₹3,17,801')
    expect(formatPeriod('2023-04-01T00:00:00Z', 'fiscal_year')).toBe('2023-24')
    expect(formatPeriod('2019-06-01T00:00:00Z', 'survey')).toBe('NFHS-5 (2019-21)')
    expect(fmt(0.0661, { unit: 'index' })).toBe('0.066')
  })

  it('builds quantile classes that cover every value', () => {
    const values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
    const bins = quantileBins(values)
    expect(bins[0].min).toBe(1)
    expect(bins[bins.length - 1].max).toBe(12)
    expect(values.every((v) => binIndex(v, bins) >= 0 && binIndex(v, bins) < bins.length)).toBe(true)
    expect(quantileBins([5, 5, 5])).toHaveLength(1)
  })
})

describe('MetricCard', () => {
  it('shows value, period, change, rank and national reference', async () => {
    const card: ProfileCard = { indicator: IND, status: 'available', value: 317801, period_label: '2024-25', revision: null,
      previous: { value: 290000, period_label: '2023-24', change: 27801, change_pct: 9.59 }, rank: { rank: 9, of: 29, scope: 'states and UTs', direction: 'better' },
      national: { value: 200000, period_label: '2024-25' }, series: [] }
    const { container } = renderWithProviders(<MetricCard card={card} regionLevel="state" />)
    expect(screen.getByText('₹3,17,801')).toBeInTheDocument()
    expect(screen.getByText('+9.6%')).toBeInTheDocument()
    expect(screen.getByText('#9')).toBeInTheDocument()
    expect(screen.getByText('₹2,00,000')).toBeInTheDocument()
    expect(await axeViolations(container)).toEqual([])
  })

  it('states clearly when an indicator is not published for districts and shows no number', () => {
    const card: ProfileCard = { indicator: IND, status: 'unavailable_at_level', supported_levels: ['state'], latest_period_label: '2025-26',
      source_url: 'https://example.org', reason: 'x' }
    const { container } = renderWithProviders(<MetricCard card={card} regionLevel="district" />)
    expect(screen.getByText('Not published for districts')).toBeInTheDocument()
    expect(screen.getByText(/Available for states & uts/i)).toBeInTheDocument()
    expect(container.textContent).not.toMatch(/₹/)
  })
})

describe('RankingTable and SectorBar', () => {
  it('links regions to their profiles and flags notes', async () => {
    const items: DistributionItem[] = [
      { region_id: 'in-ka', name: 'Karnataka', state_id: null, state_name: null, value: 300000, rank: 1, revision: null, notes: [] },
      { region_id: 'in-2011-jk', name: 'Jammu and Kashmir (2011)', state_id: null, state_name: null, value: 150000, rank: 2, revision: null, notes: ['Includes Ladakh'] },
    ]
    const hover = vi.fn()
    const { container } = renderWithProviders(<RankingTable items={items} indicator={IND} onHover={hover} />)
    expect(screen.getByRole('link', { name: 'Karnataka' })).toHaveAttribute('href', '/states/karnataka')
    expect(screen.getByLabelText('Has a territory or boundary note')).toBeInTheDocument()
    fireEvent.mouseEnter(screen.getByText('Karnataka').closest('tr')!)
    expect(hover).toHaveBeenCalledWith('in-ka')
    expect(await axeViolations(container)).toEqual([])
  })

  it('describes the sector split in an accessible label', () => {
    renderWithProviders(<SectorBar groups={[{ id: 'primary', label: 'Primary', share: 20 }, { id: 'secondary', label: 'Secondary', share: 30 }, { id: 'tertiary', label: 'Tertiary', share: 50 }]} />)
    expect(screen.getByRole('img', { name: 'Primary 20.0%, Secondary 30.0%, Tertiary 50.0%' })).toBeInTheDocument()
  })
})
