import { render, screen } from '@testing-library/react'

import { BRAND } from '@/brand'

import { Logo, LogoMark } from './Logo'

describe('INDIQ logo', () => {
  it('exposes the product name to assistive technology', () => {
    render(<a href="/"><Logo /></a>)
    expect(screen.getByRole('link')).toHaveAccessibleName('INDIQ')
  })
  it('compact variant renders the symbol only', () => {
    const { container } = render(<Logo compact />)
    expect(container.querySelectorAll('svg')).toHaveLength(1)
  })
  it('symbol can carry its own label', () => {
    render(<LogoMark title="INDIQ" />)
    expect(screen.getByRole('img', { name: 'INDIQ' })).toBeInTheDocument()
  })
  it('brand constants', () => {
    expect(BRAND.name).toBe('INDIQ')
    expect(BRAND.tagline).toBe('India, Decoded.')
  })
})
