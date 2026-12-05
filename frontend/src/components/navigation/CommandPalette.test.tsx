import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { axeViolations, mockFetch, renderWithProviders } from '@/test/utils'

import { CommandPalette } from './CommandPalette'

afterEach(() => vi.unstubAllGlobals())

const RESULTS = {
  query: 'mum',
  groups: {
    regions: [
      { type: 'region', id: 'in-mh-city-mumbai', title: 'Mumbai', subtitle: 'City · Maharashtra', href: '/explore?region=in-mh-city-mumbai', score: 1 },
      { type: 'region', id: 'in-mh-mumbai', title: 'Mumbai', subtitle: 'District · Maharashtra', href: '/explore?region=in-mh-mumbai', score: 0.9 },
    ],
    datasets: [{ type: 'dataset', id: 'cpcb-aqi-realtime', title: 'Real-time AQI', subtitle: 'CPCB', href: '/datasets/cpcb-aqi-realtime', score: 0.5 }],
    indicators: [], insights: [],
  },
}

function Where() {
  const l = useLocation()
  return <p data-testid="where">{l.pathname}{l.search}</p>
}

describe('CommandPalette', () => {
  it('shows grouped results and navigates with the keyboard', async () => {
    mockFetch({ '/search': RESULTS })
    const onClose = vi.fn()
    renderWithProviders(<><CommandPalette open onClose={onClose} /><Routes><Route path="*" element={<Where />} /></Routes></>)
    const input = screen.getByRole('combobox', { name: 'Search' })
    await userEvent.type(input, 'mum')
    await waitFor(() => expect(screen.getByRole('group', { name: 'Places' })).toBeInTheDocument())
    expect(screen.getByRole('group', { name: 'Datasets' })).toHaveTextContent('Real-time AQI')
    await userEvent.keyboard('{ArrowDown}')
    expect(screen.getAllByRole('option')[1]).toHaveAttribute('aria-selected', 'true')
    await userEvent.keyboard('{Enter}')
    expect(screen.getByTestId('where')).toHaveTextContent('/explore?region=in-mh-mumbai')
    expect(onClose).toHaveBeenCalled()
  })

  it('offers suggestions before typing and is accessible', async () => {
    mockFetch({})
    renderWithProviders(<CommandPalette open onClose={() => {}} />)
    expect(screen.getByRole('dialog', { name: 'Search CivicPulse' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Rainfall' })).toBeInTheDocument()
    expect(await axeViolations(document.body)).toEqual([])
  })

  it('explains empty results', async () => {
    mockFetch({ '/search': { query: 'zzz', groups: { regions: [], datasets: [], indicators: [], insights: [] } } })
    renderWithProviders(<CommandPalette open onClose={() => {}} />)
    await userEvent.type(screen.getByRole('combobox'), 'zzz')
    await waitFor(() => expect(screen.getByText(/No matches for/)).toBeInTheDocument())
  })
})
