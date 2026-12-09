import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

import { buildUrl } from '@/api/client'
import { pageView } from '@/analytics'

interface PageMeta {
  title: string; description: string; robots: string; canonical: string; og_type: string; image: string; status: number
  jsonld: Record<string, unknown>; redirect: string | null
}

function setMeta(attr: 'name' | 'property', key: string, value: string) {
  let el = document.head.querySelector<HTMLMetaElement>(`meta[${attr}="${key}"]`)
  if (!el) { el = document.createElement('meta'); el.setAttribute(attr, key); document.head.appendChild(el) }
  el.content = value
}

function apply(m: PageMeta) {
  document.title = m.title
  setMeta('name', 'description', m.description)
  setMeta('name', 'robots', m.robots)
  let link = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]')
  if (m.status === 200) {
    if (!link) { link = document.createElement('link'); link.rel = 'canonical'; document.head.appendChild(link) }
    link.href = m.canonical
  } else link?.remove()
  for (const [k, v] of [['og:title', m.title], ['og:description', m.description], ['og:url', m.canonical], ['og:type', m.og_type], ['og:image', m.image]] as const) setMeta('property', k, v)
  for (const [k, v] of [['twitter:title', m.title], ['twitter:description', m.description], ['twitter:image', m.image]] as const) setMeta('name', k, v)
  let ld = document.head.querySelector<HTMLScriptElement>('script[type="application/ld+json"]')
  if (!ld) { ld = document.createElement('script'); ld.type = 'application/ld+json'; document.head.appendChild(ld) }
  ld.textContent = JSON.stringify(m.jsonld)
}

/**
 * Keeps the document head in step with client-side navigation, using the same metadata the server renders
 * for the first request (GET /api/v1/seo/meta). Also records the GA4 page view, when analytics is enabled.
 */
export function SeoHead() {
  const { pathname } = useLocation()
  useEffect(() => {
    const ctrl = new AbortController()
    fetch(buildUrl('/seo/meta', { path: pathname }), { signal: ctrl.signal, headers: { Accept: 'application/json' } })
      .then((r) => (r.ok ? (r.json() as Promise<PageMeta>) : null))
      .then((m) => { if (m && m.title) { apply(m); pageView(pathname, m.title) } })
      .catch(() => { /* aborted or offline: keep the current head */ })
    return () => ctrl.abort()
  }, [pathname])
  return null
}
