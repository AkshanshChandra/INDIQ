import { clsx } from 'clsx'
import { Info } from 'lucide-react'
import { useState } from 'react'

import type { Choropleth, LegendBin } from '@/types/api'
import { AQI_CATEGORIES } from '@/utils/colors'
import { formatNumber, formatPeriod, formatValue } from '@/utils/format'

const unitLabel = (u: string) => (u === 'index' ? 'index' : u)

/** Hatched swatch matching the map's no-data pattern. */
export function NoDataSwatch({ className }: { className?: string }) {
  return <span aria-hidden className={clsx('inline-block shrink-0 rounded-[2px] border border-line-strong', className ?? 'size-2.5')}
    style={{ backgroundImage: 'repeating-linear-gradient(135deg, var(--text-3) 0 1px, transparent 1px 4px)' }} />
}

/** Quantile classes with every class boundary labelled, so the ranges are explicit. */
export function SequentialLegend({ bins, colors, unit }: { bins: LegendBin[]; colors: string[]; unit: string }) {
  const [active, setActive] = useState<number | null>(null)
  if (!bins.length) return null
  const edges = [bins[0].min, ...bins.map((b) => b.max)]
  const shown = active === null ? null : bins[active]
  return (
    <div>
      <div className="flex h-3 overflow-hidden rounded-[3px] ring-1 ring-line" onMouseLeave={() => setActive(null)}>
        {bins.map((b, i) => (
          <button key={b.color_index} type="button" className={clsx('flex-1 transition-opacity', active !== null && active !== i && 'opacity-40')}
            style={{ background: colors[Math.min(b.color_index, colors.length - 1)] }} onMouseEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)}
            aria-label={`${formatNumber(b.min)} to ${formatNumber(b.max)} ${unit}`} />
        ))}
      </div>
      <div className="num relative mt-1 flex justify-between text-[10px] text-ink-3" aria-hidden>
        {edges.map((e, i) => <span key={i} className={clsx(i > 0 && i < edges.length - 1 && 'hidden sm:inline')}>{formatNumber(e, { notation: Math.abs(e) >= 1e5 ? 'compact' : 'standard' })}</span>)}
      </div>
      <p className="mt-1 h-4 text-[11px] text-ink-2" aria-live="polite">
        {shown ? <>Class {active! + 1}: <span className="num">{formatNumber(shown.min)}–{formatNumber(shown.max)}</span> {unitLabel(unit)}</> : null}
      </p>
    </div>
  )
}

export function AqiLegend() {
  return (
    <ul className="grid grid-cols-2 gap-x-4 gap-y-1">
      {AQI_CATEGORIES.map((c) => (
        <li key={c.label} className="flex items-center gap-1.5 text-[11px] text-ink-2">
          <span className="size-2.5 shrink-0 rounded-[2px]" style={{ background: c.color }} aria-hidden />
          <span className="truncate">{c.label}</span>
          <span className="num ml-auto text-[10px] text-ink-3">{c.min}–{c.max}</span>
        </li>
      ))}
    </ul>
  )
}

const MEASUREMENT_SHORT: Record<string, (level: string) => string> = {
  station_mean: (l) => `Shading = mean of the CPCB stations inside each ${l}. It describes those stations, not every place in the ${l}. Blank areas have no station.`,
  gridded_area_mean: (l) => `Shading = mean of IMD 0.25° gridded cells inside each ${l} (gridded from rain gauges by IMD). Rainfall varies within a ${l}.`,
  census_enumeration: () => 'Shading = Census of India 2011 count. Regions redrawn since 2011 have no value.',
}

/** The full legend card for the active map: shading classes, stations and what the numbers mean. */
export function MapLegend({ data, colors, showStations, stationSnapshot, level, compact = false }: {
  data?: Choropleth; colors: string[]; showStations: boolean; stationSnapshot?: string | null; level: 'state' | 'district'
  /** Classes only, without the explanatory notes (small screens). */
  compact?: boolean
}) {
  const levelWord = level === 'state' ? 'state' : 'district'
  return (
    <div className="space-y-3">
      {data && (
        <figure aria-label={`${data.indicator.short_name} legend`}>
          <figcaption className="mb-2 flex items-baseline justify-between gap-2">
            <span className="min-w-0">
              <span className="block truncate text-[12.5px] font-medium text-ink-1">{data.indicator.short_name}</span>
              <span className="block text-[11px] text-ink-3">{data.period ? formatPeriod(data.period, data.indicator.granularity) : 'No data for the selected date'}</span>
            </span>
            <span className="num shrink-0 text-[10.5px] text-ink-3">{unitLabel(data.indicator.unit)}</span>
          </figcaption>
          {data.legend_kind === 'categorical' ? <AqiLegend /> : <SequentialLegend bins={data.legend} colors={colors} unit={data.indicator.unit} />}
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-ink-3">
            <span className="flex items-center gap-1.5"><NoDataSwatch /> No data</span>
            {data.stats.count > 0 && data.legend_kind !== 'categorical' && (
              <span>Range <span className="num text-ink-2">{formatValue(data.stats.min, data.indicator.unit)}</span> – <span className="num text-ink-2">{formatValue(data.stats.max, data.indicator.unit)}</span></span>
            )}
            <span><span className="num text-ink-2">{data.coverage.with_data}</span>/<span className="num">{data.coverage.total}</span> {level === 'state' ? 'states/UTs' : 'districts'}</span>
          </div>
          {!compact && data.classification === 'quantile' && data.legend.length > 0 && <p className="mt-1 text-[10.5px] text-ink-3">Quantile classes of this period&apos;s values; classes change between periods.</p>}
          {!compact && <p className="mt-2 flex gap-1.5 text-[11px] leading-snug text-ink-3">
            <Info size={12} className="mt-px shrink-0 text-accent" aria-hidden />
            {MEASUREMENT_SHORT[data.value_type]?.(levelWord) ?? data.measurement}
          </p>}
        </figure>
      )}
      {showStations && !compact && (
        <div className={clsx(data && 'border-t border-line pt-2.5')}>
          <p className="mb-1.5 text-[12px] font-medium text-ink-1">Monitoring stations <span className="font-normal text-ink-3">· measured</span></p>
          {!data || data.legend_kind !== 'categorical' ? <AqiLegend /> : null}
          <ul className="mt-1.5 space-y-1 text-[11px] text-ink-3">
            <li className="flex items-center gap-2"><span className="size-2.5 rounded-full ring-[1.5px] ring-ink-1/70" style={{ background: AQI_CATEGORIES[2].color }} aria-hidden />One station&apos;s reading (AQI)</li>
            <li className="flex items-center gap-2"><span className="grid size-3.5 place-items-center rounded-full text-[7px] font-bold text-black" style={{ background: AQI_CATEGORIES[3].color }} aria-hidden>9</span>Cluster: count; colour = worst station</li>
          </ul>
          {stationSnapshot && <p className="mt-1 text-[10.5px] text-ink-3">Readings up to {formatPeriod(stationSnapshot, 'hour')}</p>}
        </div>
      )}
    </div>
  )
}
