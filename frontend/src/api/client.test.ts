import { afterEach, describe, expect, it, vi } from 'vitest'

import { mockFetch } from '@/test/utils'

import { api, ApiError, buildUrl } from './client'

afterEach(() => vi.unstubAllGlobals())

describe('api client', () => {
  it('builds query strings, skipping empty values and repeating arrays', () => {
    expect(buildUrl('/datasets', { q: 'rain', category: ['climate', 'air-quality'], state: '', page: 2, x: undefined }))
      .toBe('/api/v1/datasets?q=rain&category=climate&category=air-quality&page=2')
  })
  it('surfaces API error messages', async () => {
    mockFetch({})
    await expect(api.region('in-zz')).rejects.toMatchObject({ status: 404, code: 'not_found' })
    await expect(api.region('in-zz')).rejects.toBeInstanceOf(ApiError)
  })
  it('encodes path parameters', async () => {
    const f = mockFetch({ '/regions/a%2Fb': { id: 'a/b' } })
    await api.region('a/b')
    expect(String(f.mock.calls[0][0])).toContain('/regions/a%2Fb')
  })
})
