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
