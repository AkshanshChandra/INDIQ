import { analyticsEnabled, track } from '@/analytics'

import { regionFromPath, regionPath } from './paths'

describe('canonical region URLs', () => {
  it('maps India, states and districts to public paths and back', () => {
    expect(regionPath('in')).toBe('/india')
    expect(regionPath('in-mh')).toBe('/states/maharashtra')
    expect(regionPath('in-mh-pune')).toBe('/states/maharashtra/pune')
    expect(regionPath('in-an')).toBe('/states/andaman-and-nicobar-islands')
    expect(regionFromPath('maharashtra', 'pune')).toBe('in-mh-pune')
    expect(regionFromPath('dadra-and-nagar-haveli-and-daman-and-diu')).toBe('in-dh')
    expect(regionFromPath('atlantis')).toBeNull()
  })

  it('keeps regions without a public page on their app URL', () => {
    expect(regionPath('in-2011-jk')).toBe('/economy/regions/in-2011-jk')
    expect(regionPath('in-mh-city-mumbai')).toBe('/economy/regions/in-mh-city-mumbai')
  })
})

describe('analytics', () => {
  it('sends nothing unless the server configured GA4', () => {
    const gtag = vi.fn()
    window.gtag = gtag
    expect(analyticsEnabled()).toBe(false)
    track('view_dataset', { dataset_id: 'x' })
    expect(gtag).not.toHaveBeenCalled()
    window.__INDIQ__ = { ga4: 'G-TEST' }
    track('view_dataset', { dataset_id: 'x' })
    expect(gtag).toHaveBeenCalledWith('event', 'view_dataset', { dataset_id: 'x' })
    delete window.__INDIQ__
    delete window.gtag
  })
})
