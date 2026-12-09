import { useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { MapPin, Search, SlidersHorizontal, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { ease } from '@/animations/motion'
import { api } from '@/api/client'
import { useBoundary, useChoropleth, useGeoIndicators, useObservations, useRegion, useRegionLabels, useSearch } from '@/api/hooks'
import { RegionPanel } from '@/components/datasets/RegionPanel'
import { IndiaMap, type HoverInfo, type IndiaMapHandle, type Viewport } from '@/components/maps/IndiaMap'
import { LayerPanel } from '@/components/maps/LayerPanel'
import { MapLegend, NoDataSwatch } from '@/components/maps/Legend'
import { TimelineControl } from '@/components/maps/TimelineControl'
import { AqiChip } from '@/components/ui/Badges'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import { useFilters } from '@/contexts/FiltersContext'
import { useTheme } from '@/contexts/ThemeContext'
import { useDebounced } from '@/hooks/useDebounced'
import { useRecentRegions } from '@/hooks/useLocalStorage'
import { useMediaQuery } from '@/hooks/useMediaQuery'
import type { Choropleth, GeoIndicator } from '@/types/api'
import { aqiCategory, sequentialColors } from '@/utils/colors'
import { formatPeriod, formatValue, timeAgo } from '@/utils/format'
import { track } from '@/analytics'

const DEFAULT_INDICATOR = 'aqi'
const STATION_DATASET = 'cpcb-aqi-realtime'

function RegionSearch({ onPick }: { onPick: (id: string) => void }) {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const debounced = useDebounced(q, 150)
  const { data, isFetching } = useSearch(debounced)
  const hits = data?.groups.regions ?? []
  const pick = (id: string) => { onPick(id); setQ(''); setOpen(false) }
  return (
    <div className="relative">
      <label htmlFor="region-search" className="sr-only">Search a state, district or city</label>
      <Search size={14} className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-ink-3" aria-hidden />
      <input id="region-search" value={q} onChange={(e) => { setQ(e.target.value); setOpen(true); setActive(0) }} onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, hits.length - 1)) }
          if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
          if (e.key === 'Enter' && hits[active]) pick(hits[active].id)
          if (e.key === 'Escape') setOpen(false)
        }}
        role="combobox" aria-expanded={open && hits.length > 0} aria-controls="region-hits" aria-autocomplete="list"
        aria-activedescendant={open && hits[active] ? `hit-${hits[active].id}` : undefined}
        placeholder="Search states, districts, cities" className="h-9 w-full rounded-lg border border-line bg-surface-2 pr-2 pl-8 text-[13px] text-ink-1 outline-none placeholder:text-ink-3 focus:border-line-strong" />
      {open && debounced.length >= 2 && (
        <ul id="region-hits" role="listbox" className="panel absolute inset-x-0 top-[calc(100%+4px)] z-30 max-h-64 overflow-y-auto p-1">
          {hits.length === 0 ? <li className="px-2.5 py-2 text-[12.5px] text-ink-3">{isFetching ? 'Searching…' : `No places match “${debounced}”.`}</li> : hits.map((h, i) => (
            <li key={h.id} id={`hit-${h.id}`} role="option" aria-selected={i === active} onMouseDown={() => pick(h.id)} onMouseMove={() => setActive(i)}
              className={clsx('cursor-pointer rounded px-2.5 py-1.5', i === active && 'bg-surface-3')}>
              <span className="block text-[13px] text-ink-1">{h.title}</span>
              <span className="block text-[11.5px] text-ink-3">{h.subtitle}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** Snap a viewport outward to a 1° grid so nearby pans share a cached request. */
const snapBbox = (b: [number, number, number, number]) =>
  [Math.floor(b[0]), Math.floor(b[1]), Math.ceil(b[2]), Math.ceil(b[3])].map((v, i) => Math.max(i % 2 ? -90 : -180, Math.min(i % 2 ? 90 : 180, v))).join(',')

export default function Explore() {
  const [params, setParams] = useSearchParams()
  const qc = useQueryClient()
  const { theme } = useTheme()
  const { push } = useRecentRegions()
  const filters = useFilters()
  const mapRef = useRef<IndiaMapHandle>(null)
  const stageRef = useRef<HTMLDivElement>(null)
  const selectionFromClick = useRef(false)
  const [viewport, setViewport] = useState<Viewport | null>(null)
  const wide = useMediaQuery('(min-width: 768px)')
  const [legendExpanded, setLegendExpanded] = useState(false)
  // On phones the panel starts collapsed so the map is visible first.
  const [panelOpen, setPanelOpen] = useState(() => typeof window === 'undefined' || window.innerWidth >= 768)

  const geoIndicators = useGeoIndicators()
  const groups = useMemo(() => geoIndicators.data?.groups ?? [], [geoIndicators.data])
  const allIndicators = useMemo(() => groups.flatMap((g) => g.indicators), [groups])

  const indicatorId = params.get('indicator') ?? DEFAULT_INDICATOR
  const indicator: GeoIndicator | undefined = allIndicators.find((i) => i.id === indicatorId)
  const isAq = indicator?.dataset_id === STATION_DATASET
  const levelParam = (params.get('level') as 'state' | 'district') ?? 'state'
  const level = indicator && !indicator.levels.includes(levelParam) ? indicator.levels[0] : levelParam
  const layers = useMemo(() => {
    const raw = params.get('layers')
    if (raw !== null) return new Set(raw.split(',').filter(Boolean))
    return new Set(['base', 'states', 'labels', 'fill', ...(level === 'district' ? ['districts'] : []), ...(isAq || !params.get('indicator') ? ['stations'] : [])])
  }, [params, level, isAq])
  const shading = layers.has('fill')
  const selected = params.get('region')
  const from = params.get('from')
  const to = params.get('to')
  const periodParam = params.get('period')

  const update = useCallback((patch: Record<string, string | null>) => {
    setParams((prev) => {
      const next = new URLSearchParams(prev)
      for (const [k, v] of Object.entries(patch)) {
        if (v === null) next.delete(k)
        else next.set(k, v)
      }
      return next
    }, { replace: true })
  }, [setParams])
  const setLayers = (next: Set<string>) => update({ layers: [...next].join(',') })

  // ---------------------------------------------------------------- data
  const choro = useChoropleth({ indicator: indicatorId, level, date: periodParam }, shading && !!indicator)
  const data: Choropleth | undefined = choro.data?.indicator.id === indicatorId && choro.data.level === level ? choro.data : undefined
  const period = data?.period ?? null
  const periods = useMemo(() => data?.periods ?? [], [data])

  // Prefetch neighbouring periods so stepping through time is instant.
  useEffect(() => {
    if (!data?.period || periods.length < 2) return
    const i = periods.indexOf(data.period)
    for (const p of [periods[i - 1], periods[i + 1]].filter(Boolean)) {
      const key = { indicator: indicatorId, level, date: p }
      void qc.prefetchQuery({ queryKey: ['choropleth', key], queryFn: () => api.choropleth(key), staleTime: 60_000 })
    }
  }, [data?.period, periods, indicatorId, level, qc])

  const stationIndicator = isAq && indicator?.has_points ? indicatorId : 'aqi'
  const bbox = viewport && viewport.zoom >= 6 ? snapBbox(viewport.bbox) : null
  const stations = useObservations({ indicator: stationIndicator, date: isAq && shading ? period : null, bbox }, layers.has('stations'))

  const stateLabels = useRegionLabels('state', layers.has('labels'))
  const districtLabels = useRegionLabels('district', layers.has('labels') && (level === 'district' || (viewport?.zoom ?? 0) >= 5.4))
  const labels = useMemo(() => [stateLabels.data, districtLabels.data].filter((x): x is NonNullable<typeof x> => !!x), [stateLabels.data, districtLabels.data])

  const selectedRegion = useRegion(selected)
  const boundary = useBoundary(selected && selectedRegion.data?.has_boundary ? selected : null)

  // ---------------------------------------------------------------- colours
  const ramp = sequentialColors(indicatorId, theme)
  const colors = useMemo(() => {
    if (!data || !shading) return null
    const out = new Map<string, string>()
    for (const [id, v] of Object.entries(data.values)) {
      if (data.legend_kind === 'categorical') { const c = aqiCategory(v); if (c) out.set(id, c.color); continue }
      const bin = data.legend.find((b, i, arr) => v >= b.min && (v <= b.max || i === arr.length - 1))
      if (bin) out.set(id, ramp[Math.min(bin.color_index, ramp.length - 1)])
    }
    return out
  }, [data, shading, ramp])

  // ---------------------------------------------------------------- selection <-> camera <-> global filters
  useEffect(() => {
    // Adopt the globally focused region when the map opens without one (not on phones, where the drawer would cover the map).
    if (!selected && filters.region && !params.has('region') && window.matchMedia('(min-width: 768px)').matches) update({ region: filters.region.id })
    if (!from && !to && (filters.range.from || filters.range.to)) update({ from: filters.range.from, to: filters.range.to })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  useEffect(() => { filters.setRange({ from, to }) }, [from, to]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const r = selectedRegion.data
    if (!r) return
    push({ id: r.id, name: r.name, level: r.level })
    filters.setRegion({ id: r.id, name: r.name, level: r.level })
    if (r.level === 'district' && level !== 'district' && indicator?.levels.includes('district')) {
      update({ level: 'district', layers: [...new Set([...layers, 'districts'])].join(',') })
    }
    if (!r.has_boundary && r.lon && r.lat && !selectionFromClick.current) mapRef.current?.flyToPoint(r.lon, r.lat, r.level === 'city' ? 9 : 6)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedRegion.data?.id])
  useEffect(() => {
    if (!boundary.data) return
    if (!selectionFromClick.current) mapRef.current?.fitBbox(boundary.data.bbox, { maxZoom: boundary.data.properties.level === 'state' ? 6.5 : 8.5 })
    selectionFromClick.current = false
  }, [boundary.data])

  const select = (id: string | null, fromClick: boolean) => {
    selectionFromClick.current = fromClick
    update({ region: id })
    if (!id) filters.setRegion(null)
  }

  // ---------------------------------------------------------------- layer actions
  const onShade = (groupId: string | null) => {
    const next = new Set(layers)
    if (!groupId) { next.delete('fill'); setLayers(next); return }
    const g = groups.find((x) => x.id === groupId)
    const ind = g?.indicators.find((i) => i.id === indicatorId) ?? g?.indicators[0]
    if (!ind) return
    next.add('fill')
    if (ind.dataset_id === STATION_DATASET && ind.has_points) next.add('stations')
    update({ indicator: ind.id, period: null, level: ind.levels.includes(level) ? level : ind.levels[0], layers: [...next].join(',') })
  }
  const onLevel = (l: 'state' | 'district') => {
    const next = new Set(layers)
    if (l === 'district') next.add('districts')
    update({ level: l, period: null, layers: [...next].join(',') })
  }
  const onToggle = (layer: string, on: boolean) => {
    const next = new Set(layers)
    if (on) next.add(layer)
    else next.delete(layer)
    setLayers(next)
  }
  const onRange = (f: string | null, t: string | null) => {
    const patch: Record<string, string | null> = { from: f, to: t }
    if (period && ((f && period < f) || (t && period > t))) patch.period = (t && period > t ? [...periods].reverse().find((p) => p <= t) : periods.find((p) => !f || p >= f)) ?? null
    update(patch)
  }

  // ---------------------------------------------------------------- tooltip
  const unit = data?.indicator.unit ?? indicator?.unit ?? ''
  const tooltip = (h: HoverInfo) => {
    if (h.kind === 'station') {
      const p = h.props
      return (
        <>
          <p className="font-medium leading-snug text-ink-1">{p.name}</p>
          <p className="mt-1.5 flex items-center gap-2"><AqiChip value={p.value} size="sm" />{p.predominant && <span className="text-[11px] text-ink-3">{p.predominant}</span>}</p>
          <p className="mt-1.5 text-[11px] text-ink-3">Measured at this station · {formatPeriod(p.observed_at, 'hour')} ({timeAgo(p.observed_at)})</p>
        </>
      )
    }
    if (h.kind === 'cluster') {
      return (
        <>
          <p className="font-medium text-ink-1"><span className="num">{h.count}</span> stations</p>
          {h.max !== null && <p className="mt-1.5 flex items-center gap-2 text-[11.5px] text-ink-2">Worst reading <AqiChip value={h.max} size="sm" /></p>}
          {h.mean !== null && <p className="mt-1 text-[11.5px] text-ink-2">Mean of <span className="num">{h.reporting}</span> reporting: <span className="num text-ink-1">{Math.round(h.mean)}</span></p>}
          <p className="mt-1.5 text-[11px] text-ink-3">Click to zoom into the individual stations</p>
        </>
      )
    }
    const v = shading ? data?.values[h.id] : undefined
    const n = data?.counts[h.id]
    const flag = data?.flags[h.id]
    return (
      <>
        <p className="font-medium text-ink-1">{h.name}</p>
        {shading && data && (v === undefined ? (
          <p className="mt-1 flex items-center gap-1.5 text-[11.5px] text-ink-3"><NoDataSwatch /> No {data.indicator.short_name.toLowerCase()} value{data.value_type === 'station_mean' ? ' (no station here)' : ''}</p>
        ) : data.legend_kind === 'categorical' ? (
          <p className="mt-1.5 flex items-center gap-2"><AqiChip value={v} size="sm" /><span className="text-[11px] text-ink-3">mean of {n} station{n === 1 ? '' : 's'}</span></p>
        ) : (
          <p className="mt-0.5"><span className="num text-[15px] font-medium text-ink-1">{formatValue(v, unit)}</span>
            <span className="ml-1.5 text-[11px] text-ink-3">{formatPeriod(data.period, data.indicator.granularity)}</span></p>
        ))}
        {flag === 'estimated' && <p className="mt-1 text-[11px] text-ink-3">Estimated from the nearest grid cell (district smaller than one cell)</p>}
        {flag && flag !== 'estimated' && <p className="mt-1 text-[11px] text-ink-3">Flagged: {flag}</p>}
        <p className="mt-1.5 text-[11px] text-ink-3">Click for details</p>
      </>
    )
  }

  const drawerOpen = !!selected
  const showLegend = (shading && (!!data || choro.isError)) || layers.has('stations')
  const timeline = (
    <AnimatePresence>
      {shading && data && (
        <motion.div key="timeline" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0, transition: { duration: 0.24, ease, delay: 0.04 } }} exit={{ opacity: 0, y: 10, transition: { duration: 0.12 } }}
          className="glass pointer-events-auto w-full max-w-[620px] shrink-0 px-3 py-2.5" role="group" aria-label="Time">
          <TimelineControl periods={periods} value={period} granularity={data.indicator.granularity} from={from} to={to} busy={choro.isFetching}
            onChange={(p) => update({ period: p })} onRange={onRange} />
        </motion.div>
      )}
    </AnimatePresence>
  )
  const insets = { left: 336, right: drawerOpen ? 400 : 0 }
  const loadingData = (shading && choro.isFetching) || stations.isFetching

  return (
    <div ref={stageRef} className="relative h-[calc(100dvh-112px)] overflow-hidden bg-bg lg:h-[calc(100dvh-56px)] [&:fullscreen]:h-dvh">
      <IndiaMap ref={mapRef} className="absolute inset-0" level={level} layers={layers} colors={colors} selectedId={selected} selectedBoundary={boundary.data}
        stations={layers.has('stations') ? stations.data : undefined} labels={labels} renderTooltip={tooltip} insets={insets} fullscreenTarget={stageRef}
        loading={loadingData} onViewportChange={setViewport} fillOpacity={data?.value_type === 'station_mean' ? 0.5 : 0.88}
        ariaLabel={`Map of India${shading && indicator ? ` shaded by ${indicator.name} per ${level}` : ''}. Use the search box to select a region without a mouse.`}
        onSelect={(id) => { select(id, true); if (id) track('map_select_region', { region_id: id, map: 'explore' }) }}
        onStationClick={(p) => select(p.district_id ?? p.city_region_id ?? null, true)} />

      {/* Left column: controls on top, legend at the bottom. On phones the timeline joins this column. */}
      <div className="pointer-events-none absolute inset-x-3 top-3 bottom-3 z-10 flex flex-col gap-2 md:right-auto md:w-[324px]">
        <AnimatePresence initial={false} mode="popLayout">
          {panelOpen ? (
            <motion.section key="panel" initial={{ opacity: 0, x: -14 }} animate={{ opacity: 1, x: 0, transition: { duration: 0.24, ease } }} exit={{ opacity: 0, x: -14, transition: { duration: 0.14 } }}
              aria-label="Map layers and search" className="glass pointer-events-auto flex min-h-[120px] shrink flex-col overflow-hidden max-md:max-h-[55%]">
              <div className="flex items-center justify-between px-3.5 pt-3 pb-2">
                <div>
                  <h1 className="text-[15px] font-semibold tracking-[-0.015em] text-ink-1">Explore India</h1>
                  <p className="text-[11.5px] text-ink-3">Real observations, shown where they were measured</p>
                </div>
                <button onClick={() => setPanelOpen(false)} className="grid size-7 place-items-center rounded-md text-ink-3 hover:bg-surface-2 hover:text-ink-1" aria-label="Hide map controls"><X size={15} /></button>
              </div>
              <div className="min-h-0 space-y-4 overflow-y-auto px-3.5 pt-1 pb-3.5">
                <RegionSearch onPick={(id) => select(id, false)} />
                {geoIndicators.isLoading ? <div className="space-y-2"><Skeleton className="h-20" /><Skeleton className="h-32" /></div>
                  : geoIndicators.isError ? <ErrorState error={geoIndicators.error} onRetry={() => geoIndicators.refetch()} />
                    : <LayerPanel groups={groups} indicatorId={indicatorId} shading={shading} level={level} layers={layers}
                        onShade={onShade} onIndicator={(id) => update({ indicator: id, period: null })} onLevel={onLevel} onToggle={onToggle} />}
              </div>
            </motion.section>
          ) : (
            <motion.button key="open" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setPanelOpen(true)}
              className="glass pointer-events-auto flex h-9 items-center gap-2 self-start px-3 text-[13px] text-ink-1" aria-label="Show map controls">
              <SlidersHorizontal size={14} aria-hidden /> {shading && indicator ? indicator.short_name : 'Layers'}
            </motion.button>
          )}
        </AnimatePresence>
        <div className="mt-auto" />
        {!wide && timeline}
        <AnimatePresence>
          {showLegend && (
            <motion.div key="legend" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0, transition: { duration: 0.24, ease } }} exit={{ opacity: 0, y: 10, transition: { duration: 0.12 } }}
              className="glass pointer-events-auto shrink-0 overflow-y-auto p-3 max-md:max-h-[30dvh] md:max-h-[46%]" role="group" aria-label="Map legend">
              {shading && choro.isError ? <ErrorState error={choro.error} onRetry={() => choro.refetch()} />
                : <MapLegend data={shading ? data : undefined} colors={ramp} level={level} showStations={layers.has('stations')} stationSnapshot={stations.data?.snapshot}
                    compact={!wide && !legendExpanded} />}
              {!wide && (
                <button onClick={() => setLegendExpanded((v) => !v)} aria-expanded={legendExpanded} className="mt-1 text-[11.5px] font-medium text-accent">
                  {legendExpanded ? 'Less' : 'What do these values mean?'}
                </button>
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Timeline (wide screens): centred in the space between the left column and the drawer. */}
      {wide && (
        <div className="pointer-events-none absolute bottom-3 z-10 flex justify-center" style={{ left: 348, right: drawerOpen ? 412 : 72 }}>
          {timeline}
        </div>
      )}

      {!selected && !layers.has('fill') && !layers.has('stations') && (
        <div className="pointer-events-none absolute top-3 left-1/2 z-10 hidden -translate-x-1/2 items-center gap-2 rounded-[6px] border border-line-strong bg-surface-1 px-3.5 py-1.5 text-[12px] text-ink-2 md:flex">
          <MapPin size={13} className="text-accent" aria-hidden /> No data layer is on. Choose one under “Shade regions by”.
        </div>
      )}

      <AnimatePresence>
        {selected && (
          <RegionPanel key={selected} regionId={selected} focusIndicator={indicatorId} period={period} range={{ from, to }} mapValue={data}
            boundary={boundary.data} onClose={() => select(null, true)} />
        )}
      </AnimatePresence>
    </div>
  )
}
