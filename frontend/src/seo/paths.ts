import { STATE_SLUGS } from './stateSlugs'

const STATE_BY_SLUG: Record<string, string> = Object.fromEntries(Object.entries(STATE_SLUGS).map(([id, slug]) => [slug, id]))

/** Canonical public URL of India, a state/UT or a district (the URLs search engines index). */
export function regionPath(id: string): string {
  if (id === 'in') return '/india'
  if (STATE_SLUGS[id]) return `/states/${STATE_SLUGS[id]}`
  const state = id.slice(0, 5)
  if (STATE_SLUGS[state] && id.length > 6 && !id.includes('-city-')) return `/states/${STATE_SLUGS[state]}/${id.slice(6)}`
  return `/economy/regions/${id}` // former states (e.g. Jammu and Kashmir (2011)) have no public landing page
}

/** Region id for /states/:state[/:district], or null when the state slug is unknown. */
export function regionFromPath(stateSlug?: string, districtSlug?: string): string | null {
  const stateId = stateSlug ? STATE_BY_SLUG[stateSlug] : undefined
  if (!stateId) return null
  return districtSlug ? `${stateId}-${districtSlug}` : stateId
}

export const STATE_LIST = Object.entries(STATE_SLUGS).map(([id, slug]) => ({ id, slug }))
