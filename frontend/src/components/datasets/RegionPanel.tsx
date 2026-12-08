import { clsx } from 'clsx'
import { ArrowUpRight, ChevronRight, Database, GitCompareArrows, Info, LayoutDashboard, Map as MapIcon, MapPin, Radio, X } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { drawer } from '@/animations/motion'
import { useDatasets, useRegion, useRegionDatasets, useRegionIndicators, useSeriesRange } from '@/api/hooks'
import { ChartFrame } from '@/components/charts/ChartFrame'
import { Sparkline } from '@/components/charts/Sparkline'
import { TimeSeriesChart } from '@/components/charts/TimeSeriesChart'
import { AqiChip } from '@/components/ui/Badges'
import { Badge } from '@/components/ui/Badge'
import { buttonClass } from '@/components/ui/Button'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import type { BoundaryFeature, Choropleth, Indicator, RegionIndicator } from '@/types/api'
import { CATEGORY_LABEL, formatNumber, formatPeriod, formatValue, LEVEL_LABEL } from '@/utils/format'

const MISSING_REASON: Record<string, string> = {
  'cpcb-aqi-realtime': 'No CPCB continuous monitoring station is located here.',
  'census-2011-population': 'No reliable Census 2011 match: this boundary was created or redrawn after 2011.',
  'imd-rainfall-gridded': 'Rainfall is not aggregated for this region type.',
}
const VALUE_NOTE: Record<string, (level: string, n?: number) => string> = {
  station_mean: (l, n) => `Mean of ${n ?? 'the'} CPCB station${n === 1 ? '' : 's'} in this ${l} at this hour. It describes ${n === 1 ? 'that station' : 'those stations'}, not every location in the ${l}.`,
  gridded_area_mean: (l) => `Mean of IMD 0.25° gridded rainfall cells inside this ${l}. IMD derives the grid from rain gauges; rainfall varies within the ${l}.`,
  census_enumeration: () => 'Census of India 2011 enumeration for this boundary.',
}

export interface Range { from: string | null; to: string | null }

export function TrendChart({ regionId, indicator, range, markT, height = 180 }: { regionId: string; indicator: Indicator; range?: Range; markT?: string | null; height?: number }) {
  const series = useSeriesRange(regionId, indicator.id, range?.from, range?.to)
  if (series.isLoading) return <Skeleton className="h-44" />
  if (series.isError) return <ErrorState error={series.error} onRetry={() => series.refetch()} />
  const pts = series.data?.points ?? []
  if (pts.length < 2) {
    return <p className="px-1 text-[12px] text-ink-3">{indicator.granularity === 'hour' ? 'History builds hourly as CivicPulse polls CPCB; fewer than two snapshots are stored in this range.' : 'Fewer than two observations in this range: no trend to plot.'}</p>
  }
  return (
    <>
      {series.data?.note && <p className="mb-2 flex gap-1.5 rounded-md bg-surface-2 px-2.5 py-2 text-[11.5px] text-ink-2"><Info size={13} className="mt-px shrink-0 text-accent" aria-hidden />{series.data.note}</p>}
      <ChartFrame title={indicator.name} subtitle={`${formatPeriod(pts[0].t, indicator.granularity)} – ${formatPeriod(pts[pts.length - 1].t, indicator.granularity)} · ${pts.length} observations`} height={height}
        data={pts.map((p) => ({ period: p.t, value: p.value, unit: indicator.unit, stations: p.n ?? '' }))}>
        <TimeSeriesChart unit={indicator.unit} granularity={indicator.granularity} markT={markT} series={[{ key: 'v', label: indicator.short_name, colorIndex: 0, points: pts }]} />
      </ChartFrame>
    </>
  )
}

function IndicatorRow({ item, regionId, expanded, onToggle, range }: { item: RegionIndicator; regionId: string; expanded: boolean; onToggle: () => void; range?: Range }) {
  const ind = item.indicator
  return (
    <li className="border-b border-line last:border-0">
      <button onClick={onToggle} aria-expanded={expanded} className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface-2/60">
        <div className="min-w-0 flex-1">
          <p className="truncate text-[13px] text-ink-2">{ind.short_name}</p>
          <div className="mt-0.5 flex items-baseline gap-2">
            {ind.id === 'aqi' ? <AqiChip value={item.latest_value} /> : <span className="num text-[17px] font-medium text-ink-1">{formatValue(item.latest_value, ind.unit)}</span>}
            <span className="truncate text-[11.5px] text-ink-3">{formatPeriod(item.latest_period, item.granularity)}</span>
          </div>
        </div>
        <Sparkline values={item.sparkline.map((p) => p.value)} label={`${ind.short_name} trend`} width={84} height={28} />
        <ChevronRight size={15} className={clsx('shrink-0 text-ink-3 transition-transform', expanded && 'rotate-90')} aria-hidden />
      </button>
      {expanded && (
        <div className="space-y-2 px-3 pb-3">
          {item.note && <p className="flex gap-1.5 rounded-md bg-surface-2 px-2.5 py-2 text-[11.5px] text-ink-2"><Info size={13} className="mt-px shrink-0 text-accent" aria-hidden />{item.note}</p>}
          <TrendChart regionId={regionId} indicator={ind} range={range} height={170} />
          <p className="px-1 text-[11.5px] text-ink-3">{ind.methodology}</p>
        </div>
      )}
    </li>
  )
}

export function RegionPanel({ regionId, onClose, focusIndicator, period, range, mapValue, boundary }: {
  regionId: string
  onClose: () => void
  focusIndicator?: string
  /** The period currently shown on the map, marked on the trend chart. */
  period?: string | null
  range?: Range
  /** The active choropleth, to explain this region's value on the map. */
  mapValue?: Choropleth
  boundary?: BoundaryFeature | null
}) {
  const region = useRegion(regionId)
  const indicators = useRegionIndicators(regionId)
  const datasets = useRegionDatasets(regionId)
  const integrated = useDatasets({ status: 'integrated', page_size: 50 })
  const [expanded, setExpanded] = useState<string | null>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  const r = region.data

  useEffect(() => { closeRef.current?.focus({ preventScroll: true }) }, [])
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const focusDataset = mapValue?.indicator.dataset_id ?? indicators.data?.find((i) => i.indicator.id === focusIndicator)?.indicator.dataset_id
  const ordered = [...(indicators.data ?? [])].sort((a, b) => Number(b.indicator.dataset_id === focusDataset) - Number(a.indicator.dataset_id === focusDataset))
  const presentDatasets = new Set(indicators.data?.map((i) => i.indicator.dataset_id))
  const missing = integrated.data?.items.filter((d) => d.category !== 'boundaries' && !presentDatasets.has(d.id)) ?? []
  const latestObs = (indicators.data ?? []).map((i) => i.latest_period).filter((x): x is string => !!x).sort().at(-1)
  const onMapLevel = mapValue && r && mapValue.level === r.level
  const mapV = onMapLevel ? mapValue.values[regionId] : undefined
  const prov = boundary?.id === regionId ? boundary.properties.provenance : null

  return (
    <motion.aside variants={drawer} initial="initial" animate="animate" exit="exit" aria-label={r ? `${r.name} details` : 'Region details'}
      className="absolute inset-y-0 right-0 z-20 flex w-full max-w-[400px] flex-col border-l border-line bg-surface-1/97 shadow-panel backdrop-blur-xl">
      <header className="flex items-start gap-3 border-b border-line px-4 py-3.5">
        <div className="min-w-0 flex-1">
          {region.isLoading ? <Skeleton className="h-6 w-40" /> : r && (
            <>
              <div className="mb-1 flex flex-wrap items-center gap-1.5">
                <Badge tone="accent" icon={<MapPin size={11} aria-hidden />}>{LEVEL_LABEL[r.level] ?? r.level}</Badge>
                {r.station_count > 0 && <Badge icon={<Radio size={11} aria-hidden />}><span className="num">{r.station_count}</span> station{r.station_count === 1 ? '' : 's'}</Badge>}
              </div>
              <h2 className="truncate text-[19px] font-semibold tracking-[-0.02em] text-ink-1">{r.name}</h2>
              <p className="mt-0.5 truncate text-[12px] text-ink-3">
                {[r.parent && r.parent.level !== 'country' ? r.parent.name : null, r.state && r.state.id !== r.parent?.id ? r.state.name : null, 'India'].filter(Boolean).join(' · ')}
                {r.area_km2 ? <> · <span className="num">{formatNumber(r.area_km2)}</span> km²</> : null}
              </p>
            </>
          )}
        </div>
        <button ref={closeRef} onClick={onClose} className="grid size-8 place-items-center rounded-md text-ink-3 hover:bg-surface-2 hover:text-ink-1" aria-label="Close region panel"><X size={16} /></button>
      </header>

      <div className="flex-1 overflow-y-auto">
        {region.isError && <ErrorState error={region.error} className="m-4" onRetry={() => region.refetch()} />}

        {r && (
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2 border-b border-line px-4 py-3 text-[12px]">
            <div><dt className="text-ink-3">Region ID</dt><dd className="num truncate text-ink-1">{r.id}</dd></div>
            {r.iso_code && <div><dt className="text-ink-3">ISO 3166-2</dt><dd className="num text-ink-1">{r.iso_code}</dd></div>}
            {r.census_2011_code && <div><dt className="text-ink-3">Census 2011 code</dt><dd className="num text-ink-1">{r.census_2011_code}</dd></div>}
            <div><dt className="text-ink-3">Latest observation</dt><dd className="text-ink-1">{latestObs ? formatPeriod(latestObs, (indicators.data ?? []).find((i) => i.latest_period === latestObs)?.granularity ?? 'day') : indicators.isLoading ? '…' : '—'}</dd></div>
          </dl>
        )}

        {mapValue && r && (
          <section aria-labelledby="onmap-h" className="border-b border-line px-4 py-4">
            <h3 id="onmap-h" className="eyebrow mb-2 flex items-center gap-1.5"><MapIcon size={12} aria-hidden /> On the map</h3>
            <div className="mb-3 flex items-end justify-between gap-3">
              <div className="min-w-0">
                <p className="truncate text-[13px] text-ink-2">{mapValue.indicator.short_name}</p>
                <div className="mt-0.5">
                  {!onMapLevel ? <span className="text-[12.5px] text-ink-3">Shown per {mapValue.level}; open the {mapValue.level} for its value.</span>
                    : mapV === undefined ? <span className="text-[13px] text-ink-3">No value for {formatPeriod(mapValue.period, mapValue.indicator.granularity)}</span>
                      : mapValue.legend_kind === 'categorical' ? <AqiChip value={mapV} />
                        : <span className="num text-[22px] font-medium tracking-[-0.02em] text-ink-1">{formatValue(mapV, mapValue.indicator.unit)}</span>}
                </div>
              </div>
              <span className="shrink-0 text-right text-[11.5px] text-ink-3">{formatPeriod(mapValue.period, mapValue.indicator.granularity)}</span>
            </div>
            {onMapLevel && mapV !== undefined && (
              <p className="mb-3 flex gap-1.5 text-[11.5px] leading-snug text-ink-3"><Info size={12} className="mt-0.5 shrink-0 text-accent" aria-hidden />
                {VALUE_NOTE[mapValue.value_type]?.(r.level === 'state' ? 'state' : 'district', mapValue.counts[regionId]) ?? mapValue.measurement}
                {mapValue.flags[regionId] === 'estimated' && ' Estimated from the nearest grid cell.'}
              </p>
            )}
            <TrendChart regionId={regionId} indicator={mapValue.indicator} range={range} markT={period} />
          </section>
        )}

        <section aria-labelledby="ind-h">
          <h3 id="ind-h" className="eyebrow px-4 pt-4 pb-2">All indicators</h3>
          {indicators.isLoading ? <div className="space-y-2 px-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-14" />)}</div>
            : indicators.isError ? <ErrorState error={indicators.error} className="mx-4" onRetry={() => indicators.refetch()} />
              : indicators.data?.length ? <ul>{ordered.map((it) => (
                <IndicatorRow key={it.indicator.id} item={it} regionId={regionId} range={range} expanded={expanded === it.indicator.id}
                  onToggle={() => setExpanded((e) => (e === it.indicator.id ? null : it.indicator.id))} />
              ))}</ul>
                : <p className="px-4 text-[13px] text-ink-2">No indicator values are stored for this region yet.</p>}
        </section>

        {missing.length > 0 && (
          <section aria-labelledby="miss-h" className="px-4 pt-5">
            <h3 id="miss-h" className="eyebrow mb-2">Data availability</h3>
            <ul className="space-y-1.5">
              {missing.map((d) => (
                <li key={d.id} className="rounded-md border border-dashed border-line px-3 py-2 text-[12px]">
                  <span className="text-ink-1">{CATEGORY_LABEL[d.category] ?? d.category}: not available</span>
                  <span className="block text-ink-3">{MISSING_REASON[d.id] ?? 'No records for this region.'}</span>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section aria-labelledby="ds-h" className="px-4 pt-5 pb-5">
          <h3 id="ds-h" className="eyebrow mb-2">Datasets & provenance</h3>
          {datasets.isLoading ? <Skeleton className="h-16" /> : (
            <ul className="space-y-1.5">
              {datasets.data?.map((d) => (
                <li key={d.id}>
                  <Link to={`/datasets/${d.id}`} className="group flex items-start gap-2.5 rounded-md border border-line px-3 py-2 hover:border-line-strong hover:bg-surface-2">
                    <Database size={14} className="mt-0.5 shrink-0 text-ink-3" aria-hidden />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[12.5px] text-ink-1">{d.title}</span>
                      <span className="block truncate text-[11.5px] text-ink-3">{d.provider} · {d.license_name}</span>
                    </span>
                    <ArrowUpRight size={13} className="mt-0.5 text-ink-3 group-hover:text-ink-1" aria-hidden />
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {prov && (
            <div className="mt-3 rounded-md bg-surface-2 px-3 py-2.5 text-[11.5px] leading-relaxed text-ink-3">
              <p className="mb-0.5 font-medium text-ink-2">Boundary on the map</p>
              <p>{prov.attribution}</p>
              <p className="mt-1">
                <span className="num">{formatNumber(boundary!.properties.vertices)}</span> vertices at full resolution
                {prov.version_number ? <> · version <span className="num">{prov.version_number}</span></> : null}
                {prov.source_url && <> · <a href={prov.source_url} target="_blank" rel="noreferrer" className="text-accent hover:underline">source</a></>}
              </p>
              <p className="mt-1">For visualisation and statistics only; consult the Survey of India for official boundaries.</p>
            </div>
          )}
        </section>
      </div>

      <footer className="grid grid-cols-3 gap-2 border-t border-line p-3">
        <Link to={`/regions/${regionId}`} className={buttonClass('primary', 'md', 'col-span-3')}><LayoutDashboard size={15} aria-hidden /> Open region dashboard</Link>
        <Link to={`/compare?regions=${regionId}`} className={buttonClass('secondary', 'md', 'col-span-2')}><GitCompareArrows size={15} aria-hidden /> Compare</Link>
        <Link to={`/insights?region=${regionId}`} className={buttonClass('secondary', 'md')}>Insights</Link>
      </footer>
    </motion.aside>
  )
}
