import { clsx } from 'clsx'
import { ArrowUpRight, ChevronRight, Database, GitCompareArrows, Info, MapPin, Radio, X } from 'lucide-react'
import { motion } from 'motion/react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { drawer } from '@/animations/motion'
import { useDatasets, useRegion, useRegionDatasets, useRegionIndicators, useSeries } from '@/api/hooks'
import { ChartFrame } from '@/components/charts/ChartFrame'
import { Sparkline } from '@/components/charts/Sparkline'
import { TimeSeriesChart } from '@/components/charts/TimeSeriesChart'
import { AqiChip } from '@/components/ui/Badges'
import { Badge } from '@/components/ui/Badge'
import { buttonClass } from '@/components/ui/Button'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import type { RegionIndicator } from '@/types/api'
import { CATEGORY_LABEL, formatNumber, formatPeriod, formatValue, LEVEL_LABEL } from '@/utils/format'

const MISSING_REASON: Record<string, string> = {
  'cpcb-aqi-realtime': 'No CPCB continuous monitoring station is located here.',
  'census-2011-population': 'No reliable Census 2011 match: this boundary was created or redrawn after 2011.',
  'imd-rainfall-gridded': 'Rainfall is not aggregated for this region type.',
}

function IndicatorRow({ item, regionId, expanded, onToggle }: { item: RegionIndicator; regionId: string; expanded: boolean; onToggle: () => void }) {
  const ind = item.indicator
  const series = useSeries(expanded ? regionId : null, ind.id)
  const isAqi = ind.id === 'aqi'
  return (
    <li className="border-b border-line last:border-0">
      <button onClick={onToggle} aria-expanded={expanded} className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface-2/60">
        <div className="min-w-0 flex-1">
          <p className="truncate text-[13px] text-ink-2">{ind.short_name}</p>
          <div className="mt-0.5 flex items-baseline gap-2">
            {isAqi ? <AqiChip value={item.latest_value} /> : <span className="num text-[17px] font-medium text-ink-1">{formatValue(item.latest_value, ind.unit)}</span>}
            <span className="truncate text-[11.5px] text-ink-3">{formatPeriod(item.latest_period, item.granularity)}</span>
          </div>
        </div>
        <Sparkline values={item.sparkline.map((p) => p.value)} label={`${ind.short_name} trend`} width={84} height={28} />
        <ChevronRight size={15} className={clsx('shrink-0 text-ink-3 transition-transform', expanded && 'rotate-90')} aria-hidden />
      </button>
      {expanded && (
        <div className="space-y-2 px-3 pb-3">
          {item.note && <p className="flex gap-1.5 rounded-md bg-surface-2 px-2.5 py-2 text-[11.5px] text-ink-2"><Info size={13} className="mt-px shrink-0 text-accent" aria-hidden />{item.note}</p>}
          {series.isLoading ? <Skeleton className="h-48" /> : series.data && series.data.points.length > 1 ? (
            <ChartFrame title={ind.name} subtitle={`${item.dataset_title}`} height={190}
              data={series.data.points.map((p) => ({ period: p.t, value: p.value, unit: ind.unit, stations: p.n ?? '' }))}>
              <TimeSeriesChart unit={ind.unit} granularity={ind.granularity} series={[{ key: 'v', label: ind.short_name, colorIndex: 0, points: series.data.points }]} />
            </ChartFrame>
          ) : (
            <p className="px-1 text-[12px] text-ink-3">{ind.granularity === 'hour' ? 'History builds hourly as CivicPulse polls CPCB; only one snapshot is stored so far.' : 'Single observation: no trend to plot.'}</p>
          )}
          <p className="px-1 text-[11.5px] text-ink-3">{ind.methodology}</p>
        </div>
      )}
    </li>
  )
}

export function RegionPanel({ regionId, onClose, focusIndicator }: { regionId: string; onClose: () => void; focusIndicator?: string }) {
  const region = useRegion(regionId)
  const indicators = useRegionIndicators(regionId)
  const datasets = useRegionDatasets(regionId)
  const integrated = useDatasets({ status: 'integrated', page_size: 50 })
  const [expanded, setExpanded] = useState<string | null>(null)
  const focusDataset = indicators.data?.find((i) => i.indicator.id === focusIndicator)?.indicator.dataset_id
  const ordered = [...(indicators.data ?? [])].sort((a, b) => Number(b.indicator.id === focusIndicator) - Number(a.indicator.id === focusIndicator)
    || Number(b.indicator.dataset_id === focusDataset) - Number(a.indicator.dataset_id === focusDataset))
  const r = region.data
  const presentDatasets = new Set(indicators.data?.map((i) => i.indicator.dataset_id))
  const missing = integrated.data?.items.filter((d) => d.category !== 'boundaries' && !presentDatasets.has(d.id)) ?? []

  return (
    <motion.aside variants={drawer} initial="initial" animate="animate" exit="exit" aria-label={r ? `${r.name} details` : 'Region details'}
      className="absolute inset-y-0 right-0 z-20 flex w-full max-w-[400px] flex-col border-l border-line bg-surface-1 shadow-panel">
      <header className="flex items-start gap-3 border-b border-line px-4 py-3.5">
        <div className="min-w-0 flex-1">
          {region.isLoading ? <Skeleton className="h-6 w-40" /> : r && (
            <>
              <div className="mb-1 flex flex-wrap items-center gap-1.5">
                <Badge tone="accent" icon={<MapPin size={11} aria-hidden />}>{LEVEL_LABEL[r.level] ?? r.level}</Badge>
                {r.station_count > 0 && <Badge icon={<Radio size={11} aria-hidden />}><span className="num">{r.station_count}</span> stations</Badge>}
              </div>
              <h2 className="truncate text-[19px] font-semibold tracking-[-0.02em] text-ink-1">{r.name}</h2>
              <p className="mt-0.5 truncate text-[12px] text-ink-3">
                {[r.parent && r.parent.level !== 'country' ? r.parent.name : null, r.state && r.state.id !== r.parent?.id ? r.state.name : null, 'India'].filter(Boolean).join(' · ')}
                {r.area_km2 ? <> · <span className="num">{formatNumber(r.area_km2)}</span> km²</> : null}
              </p>
            </>
          )}
        </div>
        <button onClick={onClose} className="grid size-8 place-items-center rounded-md text-ink-3 hover:bg-surface-2 hover:text-ink-1" aria-label="Close region panel"><X size={16} /></button>
      </header>
      <div className="flex-1 overflow-y-auto">
        {region.isError && <ErrorState error={region.error} className="m-4" onRetry={() => region.refetch()} />}
        <section aria-labelledby="ind-h">
          <h3 id="ind-h" className="eyebrow px-4 pt-4 pb-2">Indicators</h3>
          {indicators.isLoading ? <div className="space-y-2 px-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-14" />)}</div>
            : indicators.data?.length ? <ul>{ordered.map((it) => (
              <IndicatorRow key={it.indicator.id} item={it} regionId={regionId} expanded={expanded === it.indicator.id} onToggle={() => setExpanded((e) => (e === it.indicator.id ? null : it.indicator.id))} />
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
          <h3 id="ds-h" className="eyebrow mb-2">Datasets & sources</h3>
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
        </section>
      </div>
      <footer className="flex gap-2 border-t border-line p-3">
        <Link to={`/compare?regions=${regionId}`} className={buttonClass('primary', 'md', 'flex-1')}><GitCompareArrows size={15} aria-hidden /> Compare</Link>
        <Link to={`/insights?region=${regionId}`} className={buttonClass('secondary', 'md', 'flex-1')}>Insights</Link>
      </footer>
    </motion.aside>
  )
}
