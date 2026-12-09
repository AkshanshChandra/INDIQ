import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api } from './client'

const MIN = 60_000

export const useHealth = () => useQuery({ queryKey: ['health'], queryFn: api.health, refetchInterval: 5 * MIN })
export const useOverview = () => useQuery({ queryKey: ['overview'], queryFn: api.overview, staleTime: MIN })
export const useSources = () => useQuery({ queryKey: ['sources'], queryFn: api.sources, staleTime: 10 * MIN })
export const useIndicators = () => useQuery({ queryKey: ['indicators'], queryFn: api.indicators, staleTime: 30 * MIN })
export const useSearch = (q: string) =>
  useQuery({ queryKey: ['search', q], queryFn: () => api.search(q), enabled: q.trim().length >= 2, placeholderData: keepPreviousData, staleTime: MIN })
export const useRegion = (id?: string | null) => useQuery({ queryKey: ['region', id], queryFn: () => api.region(id!), enabled: !!id, staleTime: 10 * MIN })
export const useRegionIndicators = (id?: string | null) =>
  useQuery({ queryKey: ['region-indicators', id], queryFn: () => api.regionIndicators(id!), enabled: !!id, staleTime: 5 * MIN })
export const useRegionDatasets = (id?: string | null) =>
  useQuery({ queryKey: ['region-datasets', id], queryFn: () => api.regionDatasets(id!), enabled: !!id, staleTime: 10 * MIN })
export const useRegions = (params: Record<string, string | number | undefined>) =>
  useQuery({ queryKey: ['regions', params], queryFn: () => api.regions(params), staleTime: 30 * MIN })
export const useCities = () => useQuery({ queryKey: ['cities'], queryFn: api.cities, staleTime: 30 * MIN })
export const useSeries = (id?: string | null, indicator?: string | null) =>
  useQuery({ queryKey: ['series', id, indicator], queryFn: () => api.series(id!, indicator!), enabled: !!id && !!indicator, staleTime: 5 * MIN })
export const useGeojson = (level: 'state' | 'district') =>
  useQuery({ queryKey: ['geojson', level], queryFn: () => api.geojson(level), staleTime: Infinity, gcTime: Infinity })
export const useDatasets = (params: Record<string, any>) =>
  useQuery({ queryKey: ['datasets', params], queryFn: () => api.datasets(params), placeholderData: keepPreviousData, staleTime: MIN })
export const useFacets = () => useQuery({ queryKey: ['facets'], queryFn: api.facets, staleTime: 10 * MIN })
export const useDataset = (id?: string) => useQuery({ queryKey: ['dataset', id], queryFn: () => api.dataset(id!), enabled: !!id, staleTime: MIN })
export const useRecords = (id: string, params: Record<string, any>) =>
  useQuery({ queryKey: ['records', id, params], queryFn: () => api.records(id, params), placeholderData: keepPreviousData, staleTime: MIN })
export const useVersions = (id?: string) => useQuery({ queryKey: ['versions', id], queryFn: () => api.versions(id!), enabled: !!id, staleTime: MIN })
export const useMapValues = (indicator: string, level: string, period?: string | null) =>
  useQuery({ queryKey: ['map', indicator, level, period], queryFn: () => api.mapValues(indicator, level, period), placeholderData: keepPreviousData, staleTime: MIN })
export const useStations = (enabled = true) => useQuery({ queryKey: ['stations'], queryFn: () => api.stations(), enabled, staleTime: 2 * MIN })
export const useCompare = (regions: string[], indicators: string[], start?: string, end?: string) =>
  useQuery({
    queryKey: ['compare', regions, indicators, start, end],
    queryFn: () => api.compare(regions, indicators, start, end),
    enabled: regions.length >= 1 && indicators.length >= 1,
    placeholderData: keepPreviousData,
  })
export const useInsights = (params: Record<string, any>) =>
  useQuery({ queryKey: ['insights', params], queryFn: () => api.insights(params), placeholderData: keepPreviousData, staleTime: MIN })
export const useInsight = (id?: string) => useQuery({ queryKey: ['insight', id], queryFn: () => api.insight(id!), enabled: !!id })
export const useJobs = (limit = 20) => useQuery({ queryKey: ['jobs', limit], queryFn: () => api.jobs(limit), staleTime: MIN, refetchInterval: 2 * MIN })

// ---------------------------------------------------------------- geo
export const useGeoIndicators = () => useQuery({ queryKey: ['geo-indicators'], queryFn: api.geoIndicators, staleTime: 5 * MIN })
export const useChoropleth = (p: { indicator: string; level: string; date?: string | null }, enabled = true) =>
  useQuery({ queryKey: ['choropleth', p], queryFn: () => api.choropleth(p), enabled: enabled && !!p.indicator, placeholderData: keepPreviousData, staleTime: MIN })
export const useObservations = (p: { indicator: string; date?: string | null; bbox?: string | null }, enabled = true) =>
  useQuery({ queryKey: ['observations', p], queryFn: () => api.observations({ ...p, page_size: 2000 }), enabled, placeholderData: keepPreviousData, staleTime: 2 * MIN })
export const useBoundary = (id?: string | null) =>
  useQuery({ queryKey: ['boundary', id], queryFn: () => api.boundary(id!), enabled: !!id, staleTime: Infinity, retry: false })
/** District labels are only needed once the user zooms in, so they load lazily. */
export const useRegionLabels = (level: 'state' | 'district', enabled = true) =>
  useQuery({ queryKey: ['region-labels', level], queryFn: () => api.regionLabels(level), enabled, staleTime: Infinity, gcTime: Infinity })
export const useSeriesRange = (id?: string | null, indicator?: string | null, start?: string | null, end?: string | null) =>
  useQuery({ queryKey: ['series', id, indicator, start, end], queryFn: () => api.series(id!, indicator!, start ?? undefined, end ?? undefined),
    enabled: !!id && !!indicator, placeholderData: keepPreviousData, staleTime: 5 * MIN })
export const useRegionChildren = (id?: string | null, level?: string) =>
  useQuery({ queryKey: ['region-children', id, level], queryFn: () => api.regionChildren(id!, level), enabled: !!id, staleTime: 30 * MIN })

// ---------------------------------------------------------------- economic intelligence
export const useEconCategories = () => useQuery({ queryKey: ['econ-categories'], queryFn: api.econCategories, staleTime: 30 * MIN })
export const useEconIndicators = (p: { category?: string; level?: string } = {}) =>
  useQuery({ queryKey: ['econ-indicators', p], queryFn: () => api.econIndicators(p), staleTime: 30 * MIN })
export const useEconProvenance = (id?: string | null) =>
  useQuery({ queryKey: ['econ-provenance', id], queryFn: () => api.econProvenance(id!), enabled: !!id, staleTime: 30 * MIN })
export const useEconOverview = () => useQuery({ queryKey: ['econ-overview'], queryFn: api.econOverview, staleTime: 10 * MIN })
export const useEconProfile = (id?: string | null) =>
  useQuery({ queryKey: ['econ-profile', id], queryFn: () => api.econProfile(id!), enabled: !!id, staleTime: 10 * MIN })
export const useEconSectors = (id?: string | null, period?: string | null, enabled = true) =>
  useQuery({ queryKey: ['econ-sectors', id, period], queryFn: () => api.econSectors(id!, period), enabled: enabled && !!id, placeholderData: keepPreviousData, staleTime: 10 * MIN })
export const useEconDistribution = (p: { indicator?: string | null; level: string; period?: string | null; state?: string | null }) =>
  useQuery({ queryKey: ['econ-dist', p], queryFn: () => api.econDistribution({ ...p, indicator: p.indicator! }), enabled: !!p.indicator,
    placeholderData: keepPreviousData, staleTime: 10 * MIN, retry: false })
export const useEconCompare = (regions: string[], indicators: string[], mode: 'history' | 'sectors') =>
  useQuery({ queryKey: ['econ-compare', regions, indicators, mode], queryFn: () => api.econCompare(regions, indicators, mode),
    enabled: regions.length >= 2 && (mode === 'sectors' || indicators.length >= 1), placeholderData: keepPreviousData, staleTime: 10 * MIN })
export const useEconAvailability = () => useQuery({ queryKey: ['econ-availability'], queryFn: api.econAvailability, staleTime: 30 * MIN })
