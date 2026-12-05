import { clsx } from 'clsx'
import { Layers, MapPin, Search, SlidersHorizontal, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { useGeojson, useIndicators, useMapValues, useRegion, useSearch, useStations } from '@/api/hooks'
import { RegionPanel } from '@/components/datasets/RegionPanel'
import { AqiLegend, SequentialLegend } from '@/components/maps/Legend'
import { IndiaMap, type IndiaMapHandle } from '@/components/maps/IndiaMap'
import { AqiChip } from '@/components/ui/Badges'
import { Segmented } from '@/components/ui/Segmented'
import { ErrorState } from '@/components/ui/States'
import { useTheme } from '@/contexts/ThemeContext'
import { useDebounced } from '@/hooks/useDebounced'
import { useRecentRegions } from '@/hooks/useLocalStorage'
import { aqiCategory, sequentialColors } from '@/utils/colors'
import { formatPeriod, formatValue, LEVEL_LABEL } from '@/utils/format'

const DEFAULT_INDICATOR = 'aqi'

function RegionSearch({ onPick }: { onPick: (id: string) => void }) {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const debounced = useDebounced(q, 150)
  const { data } = useSearch(debounced)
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
        placeholder="Search state, district or city" className="h-9 w-full rounded-md border border-line bg-surface-2 pr-2 pl-8 text-[13px] text-ink-1 outline-none placeholder:text-ink-3 focus:border-line-strong" />
      {open && debounced.length >= 2 && (
        <ul id="region-hits" role="listbox" className="panel absolute inset-x-0 top-[calc(100%+4px)] z-30 max-h-64 overflow-y-auto p-1">
          {hits.length === 0 ? <li className="px-2.5 py-2 text-[12.5px] text-ink-3">No places match “{debounced}”.</li> : hits.map((h, i) => (
            <li key={h.id} role="option" aria-selected={i === active} onMouseDown={() => pick(h.id)} onMouseMove={() => setActive(i)}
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

export default function Explore() {
  const [params, setParams] = useSearchParams()
  const indicatorId = params.get('indicator') ?? DEFAULT_INDICATOR
  const level = (params.get('level') as 'state' | 'district') ?? 'state'
  const period = params.get('period')
  const selected = params.get('region')
  const isStationIndicator = indicatorId === 'aqi' || indicatorId.endsWith('_subindex')
  const layers = new Set((params.get('layers') ?? (isStationIndicator ? 'fill,stations' : 'fill')).split(',').filter(Boolean))
  // On phones the panel starts collapsed so the map is visible first.
  const [panelOpen, setPanelOpen] = useState(() => typeof window === 'undefined' || window.innerWidth >= 768)
  const mapRef = useRef<IndiaMapHandle>(null)
  const { theme } = useTheme()
  const { push } = useRecentRegions()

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

  const indicators = useIndicators()
  const geo = useGeojson(level)
  const values = useMapValues(indicatorId, level, period)
  const stations = useStations(isStationIndicator && (layers.has('stations') || layers.has('heat')))
  const selectedRegion = useRegion(selected)
  const indicator = values.data?.indicator ?? indicators.data?.find((i) => i.id === indicatorId)

  const ramp = sequentialColors(indicatorId, theme)
  const colorFor = useCallback((id: string) => {
    const v = values.data?.values[id]
    if (v === undefined) return null
    if (values.data?.legend_kind === 'categorical') return aqiCategory(v)?.color ?? null
    const bin = values.data?.legend.find((b, i, arr) => v >= b.min && (v <= b.max || i === arr.length - 1))
    return bin ? ramp[Math.min(bin.color_index, ramp.length - 1)] : null
  }, [values.data, ramp])

  // Fly to the selected region and remember it
  useEffect(() => {
    const r = selectedRegion.data
    if (!r) return
    push({ id: r.id, name: r.name, level: r.level })
    if (r.level === 'district' && level !== 'district' && r.has_boundary) update({ level: 'district' })
    const t = setTimeout(() => {
      const ok = mapRef.current?.flyToRegion(r.id)
      if (!ok && r.lon && r.lat) mapRef.current?.flyToPoint(r.lon, r.lat, r.level === 'city' ? 9 : 6)
    }, 250)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedRegion.data?.id, geo.data])

  const toggleLayer = (l: string) => {
    const next = new Set(layers)
    if (next.has(l)) next.delete(l)
    else next.add(l)
    update({ layers: [...next].join(',') })
  }

  const grouped = useMemo(() => {
    const g = new Map<string, typeof indicators.data>()
    for (const i of indicators.data ?? []) {
      if (!i.geographic_levels.some((l) => l === 'state' || l === 'district')) continue
      g.set(i.dataset_id, [...(g.get(i.dataset_id) ?? []), i])
    }
    return g
  }, [indicators.data])
  const DATASET_LABEL: Record<string, string> = { 'cpcb-aqi-realtime': 'Air quality · CPCB', 'imd-rainfall-gridded': 'Rainfall · IMD', 'census-2011-population': 'Population · Census 2011' }

  const tooltip = (id: string, name: string) => {
    const v = values.data?.values[id]
    const n = values.data?.counts[id]
    return (
      <>
        <p className="font-medium text-ink-1">{name}</p>
        {v === undefined ? <p className="text-ink-3">No data for this period</p> : isStationIndicator ? (
          <p className="mt-1 flex items-center gap-2"><AqiChip value={v} size="sm" />{n ? <span className="text-[11px] text-ink-3">mean of {n} station{n > 1 ? 's' : ''}</span> : null}</p>
        ) : <p className="num mt-0.5 text-ink-1">{formatValue(v, indicator?.unit ?? '')}</p>}
        <p className="mt-1 text-[11px] text-ink-3">Click for details</p>
      </>
    )
  }

  return (
    <div className="relative h-[calc(100dvh-56px)] overflow-hidden">
      <IndiaMap ref={mapRef} className="absolute inset-0" leftInset={panelOpen ? 340 : 16} ariaLabel={`Map of India showing ${indicator?.name ?? 'data'} by ${level}`}
        geojson={geo.data} colorFor={colorFor} colorKey={`${indicatorId}-${level}-${values.data?.period}-${theme}`} selectedId={selected}
        showFill={layers.has('fill')} showStations={isStationIndicator && layers.has('stations')} showHeatmap={isStationIndicator && layers.has('heat')}
        stations={stations.data} renderTooltip={tooltip}
        onSelect={(id) => update({ region: id })}
        onStationClick={(p) => p.city_region_id && update({ region: String(p.city_region_id) })} />

      {/* Control panel */}
      <AnimatePresence initial={false}>
        {panelOpen ? (
          <motion.section key="panel" initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0, transition: { duration: 0.2 } }} exit={{ opacity: 0, x: -12, transition: { duration: 0.12 } }}
            aria-label="Map controls" className="panel absolute top-3 left-3 z-10 flex max-h-[calc(100%-24px)] w-[min(320px,calc(100%-24px))] flex-col overflow-hidden">
            <div className="flex items-center justify-between border-b border-line px-3.5 py-2.5">
              <h1 className="text-[14px] font-semibold tracking-[-0.01em]">Explore India</h1>
              <button onClick={() => setPanelOpen(false)} className="grid size-7 place-items-center rounded text-ink-3 hover:bg-surface-2 hover:text-ink-1" aria-label="Hide controls"><X size={15} /></button>
            </div>
            <div className="space-y-4 overflow-y-auto p-3.5">
              <RegionSearch onPick={(id) => update({ region: id })} />
              <div>
                <label htmlFor="indicator" className="eyebrow mb-1.5 block">Dataset & indicator</label>
                <select id="indicator" value={indicatorId} onChange={(e) => update({ indicator: e.target.value, period: null, layers: null })}
                  className="h-9 w-full rounded-md border border-line bg-surface-2 px-2.5 text-[13px] text-ink-1 outline-none focus:border-line-strong">
                  {[...grouped.entries()].map(([ds, inds]) => (
                    <optgroup key={ds} label={DATASET_LABEL[ds] ?? ds}>
                      {inds!.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
                    </optgroup>
                  ))}
                </select>
                {indicator && <p className="mt-1.5 text-[11.5px] leading-relaxed text-ink-3">{indicator.description}</p>}
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="eyebrow">Regions</span>
                <Segmented label="Region level" size="sm" value={level} onChange={(v) => update({ level: v, period: null })}
                  options={[{ value: 'state', label: 'States' }, { value: 'district', label: 'Districts' }]} />
              </div>
              {values.data && values.data.periods.length > 1 && (
                <div>
                  <label htmlFor="period" className="eyebrow mb-1.5 block">Period</label>
                  <select id="period" value={period ?? values.data.period ?? ''} onChange={(e) => update({ period: e.target.value })}
                    className="h-9 w-full rounded-md border border-line bg-surface-2 px-2.5 text-[13px] text-ink-1 outline-none focus:border-line-strong">
                    {values.data.periods.map((p) => <option key={p} value={p}>{formatPeriod(p, indicator?.granularity ?? 'year')}</option>)}
                  </select>
                </div>
              )}
              <fieldset>
                <legend className="eyebrow mb-1.5 flex items-center gap-1.5"><Layers size={12} aria-hidden /> Layers</legend>
                <div className="space-y-1">
                  {[
                    { id: 'fill', label: `${level === 'state' ? 'State' : 'District'} choropleth`, enabled: true },
                    { id: 'stations', label: 'Monitoring stations', enabled: isStationIndicator },
                    { id: 'heat', label: 'Station heatmap', enabled: isStationIndicator },
                  ].map((l) => (
                    <label key={l.id} className={clsx('flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px]', l.enabled ? 'text-ink-1 hover:bg-surface-2' : 'text-ink-3 opacity-60')}>
                      <input type="checkbox" checked={l.enabled && layers.has(l.id)} disabled={!l.enabled} onChange={() => toggleLayer(l.id)} className="size-3.5 accent-[var(--accent-strong)]" />
                      {l.label}
                      {!l.enabled && <span className="ml-auto text-[10.5px]">air quality only</span>}
                    </label>
                  ))}
                </div>
              </fieldset>
              <div className="border-t border-line pt-3.5">
                {values.isError ? <ErrorState error={values.error} onRetry={() => values.refetch()} /> : values.data && (
                  values.data.legend_kind === 'categorical' ? <AqiLegend title={`${indicator?.short_name} · ${formatPeriod(values.data.period, 'hour')}`} />
                    : <SequentialLegend bins={values.data.legend} colors={ramp} unit={indicator?.unit ?? ''} title={`${indicator?.short_name} · ${formatPeriod(values.data.period, indicator?.granularity ?? 'year')}`} />
                )}
                {values.data && (
                  <p className="mt-2.5 text-[11.5px] text-ink-3">
                    <span className="num text-ink-2">{values.data.coverage.with_data}</span> of <span className="num">{values.data.coverage.total}</span> {level === 'state' ? 'states/UTs' : 'districts'} have data.
                    {values.data.note && <> {values.data.note}</>}
                  </p>
                )}
              </div>
            </div>
          </motion.section>
        ) : (
          <motion.button key="open" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setPanelOpen(true)}
            className="panel absolute top-3 left-3 z-10 flex h-9 items-center gap-2 px-3 text-[13px] text-ink-1" aria-label="Show map controls">
            <SlidersHorizontal size={14} aria-hidden /> {indicator?.short_name ?? 'Controls'}
          </motion.button>
        )}
      </AnimatePresence>

      {!selected && (
        <div className="pointer-events-none absolute bottom-8 left-1/2 z-10 hidden -translate-x-1/2 items-center gap-2 rounded-full border border-line bg-surface-1/90 px-3.5 py-1.5 text-[12px] text-ink-2 shadow-panel md:flex">
          <MapPin size={13} className="text-accent" aria-hidden /> Click a {level === 'state' ? 'state' : 'district'}{isStationIndicator ? ' or station' : ''} to see its indicators and sources · {LEVEL_LABEL[level]} view
        </div>
      )}

      <AnimatePresence>{selected && <RegionPanel key={selected} regionId={selected} focusIndicator={indicatorId} onClose={() => update({ region: null })} />}</AnimatePresence>
    </div>
  )
}
