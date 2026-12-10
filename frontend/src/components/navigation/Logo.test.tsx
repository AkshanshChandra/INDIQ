import { render, screen } from '@testing-library/react'

import { BRAND } from '@/brand'

import { Logo, LogoMark } from './Logo'

describe('INDIQ logo', () => {
  it('exposes the product name to assistive technology', () => {
    render(<a href="/"><Logo /></a>)
    expect(screen.getByRole('link')).toHaveAccessibleName('INDIQ')
  })
  it('uses the supplied artwork, one file per theme', () => {
    const { container } = render(<Logo />)
    const srcs = [...container.querySelectorAll('img')].map((i) => i.getAttribute('src'))
    expect(srcs).toEqual(['/brand/indiq-logo-light.webp', '/brand/indiq-logo-dark.webp'])
  })
  it('compact variant renders the map symbol only', () => {
    const { container } = render(<Logo compact />)
    expect([...container.querySelectorAll('img')].map((i) => i.getAttribute('src'))).toEqual(['/brand/indiq-mark-light.webp', '/brand/indiq-mark-dark.webp'])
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
