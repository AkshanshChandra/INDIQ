import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { axeViolations, renderWithProviders } from '@/test/utils'
import type { DatasetSummary } from '@/types/api'

import { DatasetRow } from './DatasetRow'

const D: DatasetSummary = {
  id: 'imd-rainfall-gridded', title: 'Rainfall — IMD gridded', summary: 'District rainfall.', category: 'climate', tags: [], provider: 'IMD', source_id: 'imd',
  license_name: 'IMD open download', update_frequency: 'annual', geographic_levels: ['state', 'district'], source_format: 'NetCDF', export_formats: ['csv'],
  integration_status: 'integrated', temporal_start: '2015-01-01', temporal_end: '2025-12-31', record_count: 118888, region_count: 772,
  last_ingested_at: '2026-12-05T06:00:00Z', last_source_update_at: '2025-12-01T00:00:00Z', quality_score: 100, quality_grade: 'A',
}

describe('DatasetRow', () => {
  it('shows the passport essentials and links to the dataset', async () => {
    const { container } = renderWithProviders(<DatasetRow d={D} />)
    expect(screen.getByRole('link')).toHaveAttribute('href', '/datasets/imd-rainfall-gridded')
    expect(screen.getByText('2015–2025')).toBeInTheDocument()
    expect(screen.getByText('IMD open download')).toBeInTheDocument()
    expect(screen.getByText('Climate & rainfall')).toBeInTheDocument()
    expect(await axeViolations(container)).toEqual([])
  })
})
