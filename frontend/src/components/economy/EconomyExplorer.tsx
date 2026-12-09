import { ArrowUpRight, GitCompareArrows, Info, MapPin, TriangleAlert, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { useBoundary, useEconDistribution, useEconIndicators, useRegions } from '@/api/hooks'
import { IndiaMap, type HoverInfo, type IndiaMapHandle } from '@/components/maps/IndiaMap'
import { NoDataSwatch, SequentialLegend } from '@/components/maps/Legend'
import { buttonClass } from '@/components/ui/Button'
import { PanelHeader } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import { useTheme } from '@/contexts/ThemeContext'
import type { EconIndicatorWithCoverage } from '@/types/api'
import { sequentialColors } from '@/utils/colors'

import { binIndex, directionText, fmt, LEVEL_NAME, profilePath, quantileBins, unitLabel } from './econ'
import { IndicatorSelect } from './IndicatorSelect'
import { ProvenancePanel } from './ProvenancePanel'
import { RankingTable } from './RankingTable'
import { RevisionBadge, ValueKindBadge } from './ValueKind'
import { track } from '@/analytics'

const MAP_LAYERS = { state: new Set(['base', 'states', 'labels', 'fill']), district: new Set(['base', 'states', 'districts', 'labels', 'fill']) }

/**
 * Map + ranking for one indicator at one level. The indicator list only offers indicators that have stored values
 * at this level, so a district map can never fall back to state figures.
 */
export function EconomyExplorer({ level, category, defaultIndicator, emptyHint }: {
  level: 'state' | 'district'; category?: string; defaultIndicator?: string; emptyHint?: React.ReactNode
}) {
  const [params, setParams] = useSearchParams()
  const { theme } = useTheme()
  const mapRef = useRef<IndiaMapHandle>(null)
  const inds = useEconIndicators({ category, level })
  const list = inds.data ?? []
  const indicatorId = params.get('indicator') && list.some((i) => i.id === params.get('indicator')) ? params.get('indicator')!
    : (list.find((i) => i.id === defaultIndicator) ?? list[0])?.id ?? null
  const indicator: EconIndicatorWithCoverage | undefined = list.find((i) => i.id === indicatorId)
  const period = params.get('period')
  const stateFilter = level === 'district' ? params.get('state') : null
  const selected = params.get('region')
  const [hover, setHover] = useState<string | null>(null)
  const set = (k: string, v: string | null) => setParams((p) => { const n = new URLSearchParams(p); if (v) n.set(k, v); else n.delete(k); return n }, { replace: true })

  const dist = useEconDistribution({ indicator: indicatorId, level, period, state: stateFilter })
  // The map always shows all of India: a state filter narrows the ranking, it does not turn other states into "no data".
  const distAll = useEconDistribution({ indicator: indicatorId, level, period, state: null })
  const states = useRegions({ level: 'state', page_size: 100 })
  const stateBoundary = useBoundary(stateFilter)
  useEffect(() => {
    if (!stateBoundary.data) return
    const t = setTimeout(() => mapRef.current?.fitBbox(stateBoundary.data!.bbox, { maxZoom: 7 }), 400)
    return () => clearTimeout(t)
  }, [stateBoundary.data])
  useEffect(() => { if (!stateFilter) mapRef.current?.reset() }, [stateFilter])

  const data = dist.data
  const all = distAll.data
  const ramp = sequentialColors(indicatorId ?? '', theme)
  const bins = useMemo(() => quantileBins((all?.items ?? []).map((i) => i.value)), [all])
  const colors = useMemo(() => {
    if (!all || all.status !== 'ok') return null
    // Higher-is-worse indicators use the same single-hue ramp: darker = higher value. The legend states the direction.
    return new Map(all.items.map((i) => [i.region_id, ramp[Math.min(binIndex(i.value, bins), ramp.length - 1)]]))
  }, [all, bins, ramp])
  const byId = useMemo(() => new Map((all?.items ?? []).map((i) => [i.region_id, i])), [all])
  const sel = selected ? byId.get(selected) : undefined

  const tooltip = (h: HoverInfo) => {
    if (h.kind !== 'region' || !indicator) return null
    const it = byId.get(h.id)
    return (
      <div className="map-tooltip">
        <p className="font-medium text-ink-1">{h.name}</p>
        {it ? <p className="num text-ink-1">{fmt(it.value, indicator)} <span className="text-ink-3">· #{it.rank} of {all?.items.length}</span></p>
          : <p className="text-ink-3">No value{level === 'district' ? ' for this district' : ''}</p>}
        <p className="text-[11px] text-ink-3">{data?.period_label}</p>
      </div>
    )
  }

  if (inds.isLoading) return <Skeleton className="h-[560px]" />
  if (inds.isError) return <ErrorState error={inds.error} onRetry={() => inds.refetch()} />
  if (!list.length) return <EmptyState title={`No indicator in this section has ${LEVEL_NAME[level].toLowerCase()} data yet`}>{emptyHint}</EmptyState>

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_400px]">
      <div className="space-y-5">
        <section className="panel overflow-hidden" aria-label="Indicator map">
          <div className="grid gap-3 border-b border-line p-3 sm:grid-cols-[minmax(0,1fr)_170px] lg:grid-cols-[minmax(0,1fr)_170px_200px]">
            <IndicatorSelect indicators={list} value={indicatorId} onChange={(v) => setParams((p) => { const n = new URLSearchParams(p); n.set('indicator', v); n.delete('period'); return n }, { replace: true })} />
            <div>
              <label htmlFor="econ-period" className="eyebrow mb-1 block">Period</label>
              <select id="econ-period" value={data?.period_label ?? ''} onChange={(e) => set('period', e.target.value)} disabled={!data?.periods.length}
                className="h-9 w-full rounded-lg border border-line bg-surface-2 px-2.5 text-[13px] text-ink-1 outline-none focus:border-line-strong disabled:opacity-50">
                {[...(data?.periods ?? [])].reverse().map((p) => <option key={p.label} value={p.label}>{p.label}</option>)}
              </select>
            </div>
            {level === 'district' && (
              <div className="sm:col-span-2 lg:col-span-1">
                <label htmlFor="econ-state" className="eyebrow mb-1 block">State / UT</label>
                <select id="econ-state" value={stateFilter ?? ''} onChange={(e) => set('state', e.target.value || null)}
                  className="h-9 w-full rounded-lg border border-line bg-surface-2 px-2.5 text-[13px] text-ink-1 outline-none focus:border-line-strong">
                  <option value="">All India</option>
                  {(states.data?.items ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </div>
            )}
          </div>
          <div className="relative h-[440px] md:h-[520px]">
            <IndiaMap ref={mapRef} className="absolute inset-0" level={level} layers={MAP_LAYERS[level]} colors={colors} selectedId={selected ?? hover}
              renderTooltip={tooltip} onSelect={(id) => { set('region', id); if (id) track('map_select_region', { region_id: id, map: `economy-${level}`, indicator: indicatorId ?? '' }) }} loading={distAll.isFetching} fillOpacity={0.86}
              ariaLabel={indicator ? `Map of ${indicator.name} by ${level}` : 'Economic map'} />
            {all && all.status === 'ok' && indicator && (
              <div className="glass absolute bottom-3 left-3 w-[min(300px,calc(100%-24px))] rounded-lg p-3">
                <p className="text-[12px] font-medium text-ink-1">{indicator.short_name} · {all.period_label}</p>
                <p className="mb-2 text-[11px] text-ink-3">{unitLabel(indicator)} · darker = higher</p>
                <SequentialLegend bins={bins} colors={ramp} unit={indicator.unit} />
                <p className="flex items-center gap-1.5 text-[11px] text-ink-3"><NoDataSwatch /> No value published ({all.coverage.total - all.coverage.with_data} of {all.coverage.total})</p>
              </div>
            )}
          </div>
          {indicator && (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 border-t border-line px-4 py-2.5 text-[12px] text-ink-2">
              <ValueKindBadge indicator={indicator} />
              {indicator.base_year && <span>Base year {indicator.base_year}</span>}
              <span>{indicator.provider}</span>
              {data?.national && <span>India: <span className="num text-ink-1">{fmt(data.national.value, indicator)}</span></span>}
              <span className="text-ink-3">{directionText(indicator)}</span>
            </div>
          )}
        </section>
        {dist.isError && <ErrorState error={dist.error} onRetry={() => dist.refetch()} />}
        {indicatorId && <ProvenancePanel indicatorId={indicatorId} />}
      </div>

      <aside className="space-y-5">
        {sel && indicator && (
          <section className="panel" aria-label="Selected region">
            <PanelHeader eyebrow={level === 'district' ? sel.state_name ?? 'District' : 'State / UT'} title={<span className="flex items-center gap-1.5"><MapPin size={14} className="text-accent" aria-hidden />{sel.name}</span>}
              action={<button onClick={() => set('region', null)} className="grid size-7 place-items-center rounded-md text-ink-3 hover:bg-surface-2 hover:text-ink-1" aria-label="Clear selection"><X size={14} /></button>} />
            <div className="space-y-3 px-4 py-3">
              <div>
                <p className="num text-[24px] font-medium tracking-[-0.02em] text-ink-1">{fmt(sel.value, indicator)}</p>
                <p className="flex flex-wrap items-center gap-2 text-[12px] text-ink-3">{all?.period_label} · #{sel.rank} of {all?.items.length} {level === 'district' ? 'districts in India' : 'states/UTs'} <RevisionBadge revision={sel.revision} /></p>
              </div>
              {sel.notes.map((n) => <p key={n} className="flex gap-1.5 rounded-md bg-warning/10 px-2.5 py-2 text-[11.5px] text-ink-2"><TriangleAlert size={13} className="mt-px shrink-0 text-warning" aria-hidden />{n}</p>)}
              <div className="flex flex-wrap gap-2">
                <Link to={profilePath(sel.region_id)} className={buttonClass('primary', 'sm')}>Economic profile <ArrowUpRight size={13} aria-hidden /></Link>
                <Link to={`/economy/compare?regions=${[sel.region_id, level === 'district' ? sel.state_id : null, 'in'].filter(Boolean).join(',')}&indicators=${indicator.id}`} className={buttonClass('secondary', 'sm')}>
                  <GitCompareArrows size={13} aria-hidden /> Compare{level === 'district' ? ' with state & India' : ' with India'}
                </Link>
              </div>
            </div>
          </section>
        )}
        <section className="panel flex max-h-[760px] flex-col" aria-label="Ranking">
          <PanelHeader eyebrow={data?.period_label ?? undefined} title={indicator ? `${indicator.short_name} by ${level === 'state' ? 'state / UT' : 'district'}` : 'Ranking'}
            description={data ? <><span className="num">{data.coverage.with_data}</span> of <span className="num">{data.coverage.total}</span> {LEVEL_NAME[level].toLowerCase()} have a value</> : undefined} />
          <div className="min-h-0 flex-1 overflow-y-auto">
            {dist.isLoading ? <div className="p-4"><Skeleton className="h-64" /></div>
              : data && data.status === 'ok' && indicator ? <RankingTable items={data.items} indicator={indicator} selectedId={selected} onHover={setHover} showState={level === 'district' && !stateFilter} />
                : <p className="flex gap-1.5 p-4 text-[12.5px] text-ink-3"><Info size={13} className="mt-0.5 shrink-0" aria-hidden />No values at this level for the selected period.</p>}
          </div>
        </section>
      </aside>
    </div>
  )
}
