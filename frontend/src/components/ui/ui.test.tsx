import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { axeViolations } from '@/test/utils'

import { AqiChip, QualityBadge } from './Badges'
import { Segmented } from './Segmented'
import { EmptyState, ErrorState } from './States'
import { Tabs } from './Tabs'

function TabsHarness() {
  const [v, setV] = useState<'a' | 'b' | 'c'>('a')
  return <Tabs label="Sections" value={v} onChange={setV} tabs={[{ value: 'a', label: 'Alpha' }, { value: 'b', label: 'Beta' }, { value: 'c', label: 'Gamma' }]} />
}

describe('Tabs', () => {
  it('supports arrow-key navigation with roving tabindex', async () => {
    render(<TabsHarness />)
    const alpha = screen.getByRole('tab', { name: 'Alpha' })
    alpha.focus()
    fireEvent.keyDown(alpha, { key: 'ArrowRight' })
    expect(screen.getByRole('tab', { name: 'Beta' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Beta' })).toHaveFocus()
    fireEvent.keyDown(screen.getByRole('tab', { name: 'Beta' }), { key: 'ArrowLeft' })
    fireEvent.keyDown(screen.getByRole('tab', { name: 'Alpha' }), { key: 'ArrowLeft' })
    expect(screen.getByRole('tab', { name: 'Gamma' })).toHaveAttribute('aria-selected', 'true')
    expect(await axeViolations(document.body)).toEqual([])
  })
})

describe('Segmented', () => {
  it('is a labelled radio group', async () => {
    const onChange = vi.fn()
    render(<Segmented label="Region level" value="state" onChange={onChange} options={[{ value: 'state', label: 'States' }, { value: 'district', label: 'Districts' }]} />)
    expect(screen.getByRole('radiogroup', { name: 'Region level' })).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'States' })).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(screen.getByRole('radio', { name: 'Districts' }))
    expect(onChange).toHaveBeenCalledWith('district')
  })
})

describe('Badges', () => {
  it('never relies on colour alone for AQI', () => {
    render(<AqiChip value={412} />)
    expect(screen.getByText('Severe')).toBeInTheDocument()
    expect(screen.getByText('412')).toBeInTheDocument()
  })
  it('shows quality grade and handles missing scores', () => {
    const { rerender } = render(<QualityBadge score={97.7} grade="A" />)
    expect(screen.getByText(/grade A/)).toBeInTheDocument()
    rerender(<QualityBadge score={null} grade={null} />)
    expect(screen.getByText('Quality n/a')).toBeInTheDocument()
  })
})

describe('States', () => {
  it('error state is announced and offers retry', async () => {
    const retry = vi.fn()
    render(<ErrorState error={new Error('Network down')} onRetry={retry} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Network down')
    await userEvent.click(screen.getByRole('button', { name: /retry/i }))
    expect(retry).toHaveBeenCalled()
  })
  it('empty state explains itself and passes axe', async () => {
    const { container } = render(<EmptyState title="No datasets match">Try removing a filter.</EmptyState>)
    expect(screen.getByText('Try removing a filter.')).toBeInTheDocument()
    expect(await axeViolations(container)).toEqual([])
  })
})
