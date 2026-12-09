/**
 * Google Analytics 4, only when the server injects a measurement id (GA4_MEASUREMENT_ID on the API).
 * Nothing is sent otherwise. Events carry page paths and data identifiers only, never personal details.
 */
type Gtag = (...args: unknown[]) => void
declare global {
  interface Window { gtag?: Gtag; __INDIQ__?: { ga4?: string } }
}

export const analyticsEnabled = () => typeof window !== 'undefined' && !!window.__INDIQ__?.ga4 && typeof window.gtag === 'function'

export function track(event: string, params: Record<string, string | number | boolean | undefined> = {}) {
  if (!analyticsEnabled()) return
  window.gtag!('event', event, params)
}

export function pageView(path: string, title: string) {
  track('page_view', { page_path: path, page_location: window.location.origin + path, page_title: title })
}
