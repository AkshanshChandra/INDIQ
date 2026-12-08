import { fireEvent, screen } from '@testing-library/react'

import { axeViolations, renderWithProviders } from '@/test/utils'
import type { Choropleth, GeoLayerGroup } from '@/types/api'

import { LayerPanel } from './LayerPanel'
import { MapLegend } from './Legend'
import { TimelineControl } from './TimelineControl'

const PERIODS = ['2015-06-01T00:00:00Z', '2016-06-01T00:00:00Z', '2017-06-01T00:00:00Z', '2018-06-01T00:00:00Z']

describe('TimelineControl', () => {
  it('steps only through stored periods', () => {
    const onChange = vi.fn()
    renderWithProviders(<TimelineControl periods={PERIODS} value={PERIODS[1]} granularity="season" from={null} to={null} onChange={onChange} onRange={vi.fn()} />)
    expect(screen.getByText('Jun–Sep 2016', { selector: 'output' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Next period' }))
    expect(onChange).toHaveBeenLastCalledWith(PERIODS[2])
    fireEvent.click(screen.getByRole('button', { name: 'Previous period' }))
    expect(onChange).toHaveBeenLastCalledWith(PERIODS[0])
    fireEvent.change(screen.getByRole('slider', { name: 'Observation period' }), { target: { value: '3' } })
    expect(onChange).toHaveBeenLastCalledWith(PERIODS[3])
  })

  it('limits the slider to the date range', () => {
    renderWithProviders(<TimelineControl periods={PERIODS} value={PERIODS[2]} granularity="season" from={PERIODS[1]} to={PERIODS[2]} onChange={vi.fn()} onRange={vi.fn()} />)
    expect(screen.getByRole('slider')).toHaveAttribute('max', '1')
    expect(screen.getByText('2 / 2')).toBeInTheDocument()
  })

  it('labels hourly ticks with the date when the day changes', () => {
    const hours = ['2026-12-05T06:30:00Z', '2026-12-05T07:30:00Z', '2026-12-08T05:30:00Z']
    const { container } = renderWithProviders(<TimelineControl periods={hours} value={hours[2]} granularity="hour" from={null} to={null} onChange={vi.fn()} onRange={vi.fn()} />)
    const ticks = [...container.querySelectorAll('[aria-hidden] > span')].map((e) => e.textContent)
    expect(ticks).toEqual(['5 Dec 12:00', '8 Dec 11:00'])
  })

  it('says so when only one period exists instead of drawing a slider', () => {
    renderWithProviders(<TimelineControl periods={['2011-03-01T00:00:00Z']} value={null} granularity="census" from={null} to={null} onChange={vi.fn()} onRange={vi.fn()} />)
    expect(screen.queryByRole('slider')).toBeNull()
    expect(screen.getByText(/No other periods are stored/)).toBeInTheDocument()
  })
})

const choropleth = (over: Partial<Choropleth> = {}): Choropleth => ({
  indicator: { id: 'rainfall_jjas', dataset_id: 'imd-rainfall-gridded', name: 'Monsoon rainfall', short_name: 'Monsoon rainfall', description: '', unit: 'mm',
    comparability_key: '', granularity: 'season', aggregation: 'sum', higher_is: 'neutral', geographic_levels: ['state', 'district'], methodology: null },
  level: 'district', period: PERIODS[3], periods: PERIODS, values: { a: 100, b: 900 }, counts: { a: 1, b: 1 },
  legend: [{ min: 100, max: 500, label: '', color_index: 0 }, { min: 500, max: 900, label: '', color_index: 1 }], legend_kind: 'sequential',
  coverage: { with_data: 2, total: 5 }, note: null, requested_date: null, flags: {}, stats: { min: 100, max: 900, mean: 500, count: 2 },
  classification: 'quantile', value_type: 'gridded_area_mean', measurement: '', ...over,
})

describe('MapLegend', () => {
  it('shows actual ranges, coverage, no-data and what the values mean', () => {
    renderWithProviders(<MapLegend data={choropleth()} colors={['#111', '#222']} level="district" showStations={false} />)
    expect(screen.getByText('2')).toBeInTheDocument() // with data
    expect(screen.getByText('No data')).toBeInTheDocument()
    expect(screen.getByText('100 mm')).toBeInTheDocument()
    expect(screen.getByText(/IMD 0.25° gridded cells inside each district/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '500 to 900 mm' })).toBeInTheDocument()
  })

  it('never presents a station mean as a district-wide measurement', () => {
    renderWithProviders(<MapLegend data={choropleth({ value_type: 'station_mean', legend_kind: 'categorical', classification: 'cpcb_categories' })} colors={[]} level="district" showStations />)
    expect(screen.getByText(/not every place in the district/)).toBeInTheDocument()
    expect(screen.getByText(/One station.s reading/)).toBeInTheDocument()
  })

  it('compact mode keeps the classes and drops the notes', () => {
    renderWithProviders(<MapLegend data={choropleth()} colors={['#111', '#222']} level="district" showStations compact />)
    expect(screen.queryByText(/gridded cells inside/)).toBeNull()
    expect(screen.queryByText('Monitoring stations')).toBeNull()
    expect(screen.getByText('No data')).toBeInTheDocument()
  })
})

const groups: GeoLayerGroup[] = [
  { id: 'rainfall', label: 'Rainfall', available: true, reason: null, indicators: [{
    id: 'rainfall_jjas', name: 'Monsoon rainfall', short_name: 'Monsoon', unit: 'mm', granularity: 'season', dataset_id: 'imd-rainfall-gridded', dataset_title: 'IMD',
    provider: 'IMD', license_name: 'open', levels: ['state', 'district'], has_points: false, value_type: 'gridded_area_mean', measurement: '', periods: 11,
    first_period: PERIODS[0], last_period: PERIODS[3], observations: 10, higher_is: 'neutral' }] },
  { id: 'infrastructure', label: 'Infrastructure', available: false, reason: 'No verified infrastructure dataset is integrated yet.', indicators: [] },
]

describe('LayerPanel', () => {
  it('offers only layers with data and toggles them independently', async () => {
    const onToggle = vi.fn()
    const onShade = vi.fn()
    const { container } = renderWithProviders(<LayerPanel groups={groups} indicatorId="rainfall_jjas" shading level="district" layers={new Set(['states', 'fill'])}
      onShade={onShade} onIndicator={vi.fn()} onLevel={vi.fn()} onToggle={onToggle} />)
    expect(screen.queryByRole('radio', { name: /Infrastructure/ })).toBeNull()
    expect(screen.getByText(/Not shown: infrastructure/)).toBeInTheDocument()
    // No station dataset in these groups, so no station toggle either.
    expect(screen.queryByRole('switch', { name: /stations/i })).toBeNull()
    expect(screen.getByRole('radio', { name: /Rainfall/ })).toHaveAttribute('aria-checked', 'true')
    fireEvent.click(screen.getByRole('switch', { name: /District boundaries/ }))
    expect(onToggle).toHaveBeenCalledWith('districts', true)
    fireEvent.click(screen.getByRole('switch', { name: /State boundaries/ }))
    expect(onToggle).toHaveBeenCalledWith('states', false)
    fireEvent.click(screen.getByRole('radio', { name: /None/ }))
    expect(onShade).toHaveBeenCalledWith(null)
    expect(await axeViolations(container)).toEqual([])
  })
})
