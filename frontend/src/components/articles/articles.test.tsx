import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

import type { Segment } from '@/api/articles'
import { starterBody } from '@/pages/admin/AdminArticles'

import { ArticleBody } from './ArticleBody'

const segments: Segment[] = [
  { type: 'html', html: '<h2 id="size">Size</h2><p>See <a href="/states/kerala">Kerala</a>.</p>' },
  { type: 'callout', kind: 'findings', title: null, html: '<ul><li>One</li></ul>' },
  { type: 'block', key: null, spec: { kind: 'bar' }, data: null, error: 'Unknown indicator' },
  { type: 'block', key: 'k', spec: { kind: 'stats' }, data: { kind: 'stats', ok: true, title: 'Kerala: key figures', items: [
    { indicator: 'gdp_current', name: 'GSDP', unit: '₹ crore', value: 1000, period: '2023-24', value_kind: 'Official estimate', rank: { rank: 3, of: 30 }, national: null, dataset_id: 'mospi-state-accounts' }],
    sources: [{ dataset_id: 'mospi-state-accounts', dataset_title: 'State accounts', publisher: 'MoSPI', periods: ['2023-24'] }] }, error: null },
]

describe('Article body', () => {
  it('renders prose, findings, statistics with their source, and hides block errors from readers', () => {
    render(<MemoryRouter><ArticleBody segments={segments} slug="a" /></MemoryRouter>)
    expect(screen.getByRole('heading', { name: 'Size' })).toBeInTheDocument()
    expect(screen.getByText('Key findings')).toBeInTheDocument()
    expect(screen.getByText('GSDP')).toBeInTheDocument()
    expect(screen.getByText(/2023-24 · rank 3 of 30/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'State accounts' })).toHaveAttribute('href', '/datasets/mospi-state-accounts')
    expect(screen.queryByRole('alert')).toBeNull()
  })
  it('shows block errors in the editor preview', () => {
    render(<MemoryRouter><ArticleBody segments={segments} slug="a" preview /></MemoryRouter>)
    expect(screen.getByRole('alert')).toHaveTextContent('Unknown indicator')
  })
  it('starts backlog drafts with data blocks for the suggested indicators', () => {
    const md = starterBody({ title: 't', category: 'indian-economy', question: 'q?', keywords: [], indicators: ['gdp_current'], regions: ['in-mh', 'in-gj'], data: 'available', gaps: '' })
    expect(md).toContain('```indiq table\nregions: in-mh, in-gj\nindicators: gdp_current\n```')
    expect(md).toContain('## Limitations of the data')
  })
})
