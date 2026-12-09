import type {
  AvailabilityRow, EconCategory, EconCompare, EconDistribution, EconIndicatorWithCoverage, EconObservation, EconOverview, EconProfile, EconProvenance, EconSectors,
  BoundaryFeature, Choropleth, CompareResult, DatasetDetail, GeoIndicators, ObservationCollection, RegionLabelCollection, DatasetSummary, DataRecord, Health, Indicator, Insight, Job, JobDetail, MapValues, Overview, Page,
  Region, RegionDetail, RegionIndicator, SearchResult, Series, Source, StationCollection, Version,
} from '@/types/api'

export const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? '/api/v1'

export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

type Params = Record<string, string | number | boolean | null | undefined | string[]>

export function buildUrl(path: string, params?: Params): string {
  const qs = new URLSearchParams()
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v === undefined || v === null || v === '') continue
    if (Array.isArray(v)) v.forEach((x) => qs.append(k, x))
    else qs.set(k, String(v))
  }
  const q = qs.toString()
  return `${API_BASE}${path}${q ? `?${q}` : ''}`
}

async function request<T>(path: string, params?: Params, init?: RequestInit): Promise<T> {
  const res = await fetch(buildUrl(path, params), { headers: { Accept: 'application/json', ...(init?.headers ?? {}) }, ...init })
  if (!res.ok) {
    let code = 'error'
    let message = `Request failed (${res.status})`
    try {
      const body = await res.json()
      code = body?.error?.code ?? code
      message = body?.error?.message ?? message
    } catch { /* non-JSON error */ }
    throw new ApiError(res.status, code, message)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<Health>('/health'),
  overview: () => request<Overview>('/stats/overview'),
  search: (q: string) => request<SearchResult>('/search', { q }),
  sources: () => request<Source[]>('/sources'),
  indicators: () => request<Indicator[]>('/indicators'),
  regions: (params: Params) => request<Page<Region>>('/regions', params),
  region: (id: string) => request<RegionDetail>(`/regions/${encodeURIComponent(id)}`),
  regionIndicators: (id: string) => request<RegionIndicator[]>(`/regions/${encodeURIComponent(id)}/indicators`),
  regionDatasets: (id: string) => request<DatasetSummary[]>(`/regions/${encodeURIComponent(id)}/datasets`),
  regionChildren: (id: string, level?: string) => request<Region[]>(`/regions/${encodeURIComponent(id)}/children`, { level }),
  series: (id: string, indicator: string, start?: string, end?: string) =>
    request<Series>(`/regions/${encodeURIComponent(id)}/series`, { indicator, start, end }),
  geojson: (level: 'state' | 'district', state?: string) => request<GeoJSON.FeatureCollection>('/regions/geojson', { level, state }),
  datasets: (params: Params) => request<Page<DatasetSummary>>('/datasets', params),
  facets: () => request<Record<string, { value: string; count: number }[]>>('/datasets/facets'),
  dataset: (id: string) => request<DatasetDetail>(`/datasets/${encodeURIComponent(id)}`),
  records: (id: string, params: Params) => request<Page<DataRecord>>(`/datasets/${encodeURIComponent(id)}/records`, params),
  versions: (id: string) => request<Version[]>(`/datasets/${encodeURIComponent(id)}/versions`),
  mapValues: (indicator: string, level: string, period?: string | null) => request<MapValues>('/explore/map', { indicator, level, period }),
  stations: (indicator = 'aqi') => request<StationCollection>('/explore/stations', { indicator }),
  compare: (regions: string[], indicators: string[], start?: string, end?: string) =>
    request<CompareResult>('/compare', { regions: regions.join(','), indicators: indicators.join(','), start, end }),
  cities: () => request<Region[]>('/cities'),
  insights: (params: Params) => request<Page<Insight>>('/insights', params),
  insight: (id: string) => request<Insight>(`/insights/${encodeURIComponent(id)}`),
  jobs: (limit = 20) => request<Job[]>('/ingestion/jobs', { limit }),
  job: (id: number) => request<JobDetail>(`/ingestion/jobs/${id}`),
  saveComparison: (body: { title: string; region_ids: string[]; indicator_ids: string[]; config?: Record<string, unknown> }) =>
    request<{ slug: string }>('/comparisons', undefined, { method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } }),
  loadComparison: (slug: string) => request<{ slug: string; title: string; region_ids: string[]; indicator_ids: string[]; config: Record<string, unknown> }>(`/comparisons/${slug}`),
  geoIndicators: () => request<GeoIndicators>('/geo/indicators'),
  choropleth: (p: { indicator: string; level: string; date?: string | null; start?: string | null; end?: string | null; state?: string; bbox?: string }) =>
    request<Choropleth>('/geo/choropleth', p),
  observations: (p: { indicator?: string; date?: string | null; bbox?: string | null; page_size?: number }) => request<ObservationCollection>('/geo/observations', p),
  boundary: (id: string) => request<BoundaryFeature>(`/geo/boundaries/${encodeURIComponent(id)}`),
  /** Label points for every state or district, following pagination. */
  regionLabels: async (level: 'state' | 'district') => {
    const path = `/geo/${level === 'state' ? 'states' : 'districts'}`
    const first = await request<RegionLabelCollection>(path, { geometry: 'point', page_size: 500, page: 1 })
    const features = [...first.features]
    for (let page = 2; features.length < first.total && page <= 10; page++) {
      features.push(...(await request<RegionLabelCollection>(path, { geometry: 'point', page_size: 500, page })).features)
    }
    return { ...first, features }
  },
  /** Absolute URL template for MapLibre (it cannot resolve relative tile URLs inside its worker). */
  tileUrl: (level: 'state' | 'district') => new URL(`${API_BASE}/geo/tiles/${level}/{z}/{x}/{y}.pbf`, window.location.origin).href.replace(/%7B/g, '{').replace(/%7D/g, '}'),
  exportUrl: (format: 'csv' | 'json', params: Params) => buildUrl(`/export/${format}`, params),

  // ---------------------------------------------------------------- economic intelligence
  econCategories: () => request<EconCategory[]>('/economy/categories'),
  econIndicators: (p: { category?: string; level?: string } = {}) => request<EconIndicatorWithCoverage[]>('/economy/indicators', p),
  econProvenance: (id: string) => request<EconProvenance>(`/economy/indicators/${encodeURIComponent(id)}`),
  econOverview: () => request<EconOverview>('/economy/overview'),
  econProfile: (id: string) => request<EconProfile>(`/economy/regions/${encodeURIComponent(id)}/profile`),
  econSectors: (id: string, period?: string | null) => request<EconSectors>(`/economy/regions/${encodeURIComponent(id)}/sectors`, { period }),
  econDistribution: (p: { indicator: string; level: string; period?: string | null; state?: string | null }) => request<EconDistribution>('/economy/distribution', p),
  econCompare: (regions: string[], indicators: string[], mode: 'history' | 'sectors') =>
    request<EconCompare>('/economy/compare', { regions: regions.join(','), indicators: indicators.join(','), mode }),
  econAvailability: () => request<AvailabilityRow[]>('/economy/availability'),
  econObservations: (p: { indicator: string; region?: string; level?: string; page?: number; page_size?: number }) =>
    request<{ items: EconObservation[]; total: number; page: number; page_size: number }>('/economy/observations', p),
}
