import { clsx } from 'clsx'
import { AlertTriangle, Check, Download, Info, Link2, Plus, Printer, Search, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { api } from '@/api/client'
import { useCompare, useIndicators, useSearch } from '@/api/hooks'
import { BarList } from '@/components/charts/BarList'
import { ChartFrame } from '@/components/charts/ChartFrame'
import { TimeSeriesChart } from '@/components/charts/TimeSeriesChart'
import { Badge } from '@/components/ui/Badge'
import { AqiChip } from '@/components/ui/Badges'
import { Button } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import { useDebounced } from '@/hooks/useDebounced'
import type { CompareIndicator, Region } from '@/types/api'
import { seriesColor } from '@/utils/colors'
import { downloadBlob, toCsv } from '@/utils/download'
import { formatPeriod, formatValue, LEVEL_LABEL } from '@/utils/format'

const PRESETS = [
  { label: 'Mumbai vs Pune', regions: ['in-mh-city-mumbai', 'in-mh-city-pune'], indicators: ['aqi', 'rainfall_annual', 'population_total'] },
  { label: 'Kerala vs Rajasthan', regions: ['in-kl', 'in-rj'], indicators: ['rainfall_jjas', 'urban_share', 'sex_ratio'] },
  { label: 'Delhi, Kolkata, Chennai', regions: ['in-dl-city-delhi', 'in-wb-city-kolkata', 'in-tn-city-chennai'], indicators: ['aqi', 'pm25_subindex', 'rainfall_annual'] },
]
const MAX_REGIONS = 6

function RegionPicker({ onAdd, disabled }: { onAdd: (id: string) => void; disabled: boolean }) {
  const [q, setQ] = useState('')
  const debounced = useDebounced(q, 150)
  const { data } = useSearch(debounced)
  const hits = data?.groups.regions ?? []
  return (
    <div className="relative">
      <Search size={14} className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-ink-3" aria-hidden />
      <input value={q} onChange={(e) => setQ(e.target.value)} disabled={disabled} aria-label="Add a region to compare"
        placeholder={disabled ? `Up to ${MAX_REGIONS} regions` : 'Add a state, district or city…'}
        className="h-9 w-full rounded-md border border-line bg-surface-2 pr-2 pl-8 text-[13px] text-ink-1 placeholder:text-ink-3 disabled:opacity-50" />
      {debounced.length >= 2 && q && (
        <ul role="listbox" className="panel absolute inset-x-0 top-[calc(100%+4px)] z-30 max-h-64 overflow-y-auto p-1">
          {hits.length === 0 ? <li className="px-2.5 py-2 text-[12.5px] text-ink-3">No places match.</li> : hits.map((h) => (
            <li key={h.id} role="option" aria-selected={false}>
              <button className="w-full rounded px-2.5 py-1.5 text-left hover:bg-surface-3" onClick={() => { onAdd(h.id); setQ('') }}>
                <span className="block text-[13px] text-ink-1">{h.title}</span><span className="block text-[11.5px] text-ink-3">{h.subtitle}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function IndicatorResult({ item, regions }: { item: CompareIndicator; regions: Region[] }) {
  const ind = item.indicator
  const colorIdx = (rid: string) => regions.findIndex((r) => r.id === rid)
  const withData = item.series.filter((s) => s.points.length)
  const multiPeriod = withData.some((s) => s.points.length > 1)
  const csv = item.series.flatMap((s) => s.points.map((p) => ({ region: s.region.name, data_region: s.resolved_region_id, indicator: ind.id, period: p.t, value: p.value, unit: ind.unit })))
  const isAqi = ind.id === 'aqi' || ind.id.endsWith('_subindex')
  return (
    <section className="space-y-3" aria-labelledby={`h-${ind.id}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h2 id={`h-${ind.id}`} className="text-[16px] font-semibold tracking-[-0.01em] text-ink-1">{ind.name}</h2>
        <Badge><span className="num">{ind.unit}</span></Badge>
        {item.comparable ? <Badge tone="good" icon={<Check size={11} aria-hidden />}>Comparable</Badge> : <Badge tone="warning" icon={<AlertTriangle size={11} aria-hidden />}>Limited comparability</Badge>}
      </div>
      {item.issues.length > 0 && (
        <ul className="space-y-1 rounded-md border border-warning/30 bg-warning/5 px-3 py-2">
          {item.issues.map((i) => <li key={i} className="flex gap-2 text-[12.5px] text-ink-1"><AlertTriangle size={13} className="mt-0.5 shrink-0 text-warning" aria-hidden />{i}</li>)}
        </ul>
      )}
      <div className="grid gap-4 xl:grid-cols-[1.5fr_1fr]">
        {withData.length === 0 ? <EmptyState title="No data for these regions" /> : (
          <ChartFrame title={ind.name} subtitle={multiPeriod ? `One y-axis, ${ind.unit}` : `${formatPeriod(withData[0].points.at(-1)?.t, ind.granularity)}`} data={csv}
            legend={item.series.map((s) => ({ label: s.region.name, color: seriesColor(colorIdx(s.region.id)) }))} height={multiPeriod ? 280 : Math.max(120, 52 * withData.length)}>
            {multiPeriod ? (
              <TimeSeriesChart unit={ind.unit} granularity={ind.granularity}
                series={withData.map((s) => ({ key: s.region.id, label: s.region.name, colorIndex: colorIdx(s.region.id), points: s.points }))} />
            ) : (
              <div className="px-2 pt-2"><BarList unit={ind.unit === 'index' ? '' : ind.unit} items={withData.map((s) => ({ key: s.region.id, label: s.region.name, value: s.points.at(-1)?.value ?? 0, color: seriesColor(colorIdx(s.region.id)) }))} /></div>
            )}
          </ChartFrame>
        )}
        <div className="panel overflow-x-auto">
          <table className="w-full text-[12.5px]">
            <caption className="sr-only">{ind.name} summary by region</caption>
            <thead><tr className="border-b border-line text-left text-[11px] text-ink-3 uppercase">
              <th className="px-3 py-2 font-medium">Region</th><th className="px-3 py-2 text-right font-medium">Latest</th><th className="px-3 py-2 text-right font-medium">Mean</th><th className="px-3 py-2 text-right font-medium">Range</th>
            </tr></thead>
            <tbody>
              {item.series.map((s) => (
                <tr key={s.region.id} className="border-b border-line align-top last:border-0">
                  <td className="px-3 py-2">
                    <span className="flex items-center gap-2 text-ink-1"><span className="h-[3px] w-3 shrink-0 rounded-full" style={{ background: seriesColor(colorIdx(s.region.id)) }} aria-hidden />{s.region.name}</span>
                    {s.note && <span className="mt-1 flex gap-1 text-[11px] text-ink-3"><Info size={11} className="mt-0.5 shrink-0" aria-hidden />{s.note}</span>}
                  </td>
                  <td className="num px-3 py-2 text-right whitespace-nowrap text-ink-1">{isAqi && ind.id === 'aqi' ? <AqiChip value={s.summary.latest} size="sm" /> : formatValue(s.summary.latest, ind.unit)}</td>
                  <td className="num px-3 py-2 text-right whitespace-nowrap text-ink-2">{(s.summary.count ?? 0) > 1 ? formatValue(s.summary.mean, ind.unit) : '—'}</td>
                  <td className="num px-3 py-2 text-right text-[11.5px] whitespace-nowrap text-ink-3">{(s.summary.count ?? 0) > 1 ? `${formatValue(s.summary.min, '')}–${formatValue(s.summary.max, '')}` : `n=${s.summary.count ?? 0}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}

export default function Compare() {
  const [params, setParams] = useSearchParams()
  const [saved, setSaved] = useState<string | null>(null)
  const regions = (params.get('regions') ?? '').split(',').filter(Boolean)
  const indicatorIds = (params.get('indicators') ?? '').split(',').filter(Boolean)
  const start = params.get('start') ?? ''
  const end = params.get('end') ?? ''
  const indicators = useIndicators()
  const effectiveIndicators = indicatorIds.length ? indicatorIds : regions.length ? ['aqi', 'rainfall_annual', 'population_total'] : []
  const result = useCompare(regions, effectiveIndicators, start ? `${start}-01-01T00:00:00Z` : undefined, end ? `${end}-12-31T23:59:59Z` : undefined)

  // Load a saved comparison (?saved=slug)
  const savedSlug = params.get('saved')
  useEffect(() => {
    if (!savedSlug) return
    api.loadComparison(savedSlug).then((c) => setParams({ regions: c.region_ids.join(','), indicators: c.indicator_ids.join(',') }, { replace: true })).catch(() => {})
  }, [savedSlug, setParams])

  const set = (patch: Record<string, string | null>) => setParams((p) => {
    const n = new URLSearchParams(p)
    for (const [k, v] of Object.entries(patch)) {
      if (v) n.set(k, v)
      else n.delete(k)
    }
    return n
  }, { replace: true })
  const addRegion = (id: string) => {
    if (!regions.includes(id) && regions.length < MAX_REGIONS) set({ regions: [...regions, id].join(',') })
  }
  const removeRegion = (id: string) => set({ regions: regions.filter((r) => r !== id).join(',') || null })
  const toggleIndicator = (id: string) => {
    const cur = indicatorIds.length ? indicatorIds : effectiveIndicators
    const next = cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id].slice(0, 8)
    set({ indicators: next.join(',') || null })
  }
  const regionMeta = result.data?.regions ?? []
  const nameOf = (id: string) => regionMeta.find((r) => r.id === id)?.name ?? id

  const grouped = useMemo(() => {
    const g: Record<string, typeof indicators.data> = {}
    for (const i of indicators.data ?? []) if (i.granularity !== 'month') (g[i.dataset_id] ??= []).push(i)
    return g
  }, [indicators.data])

  const save = async () => {
    const title = regionMeta.map((r) => r.name).join(' vs ')
    const { slug } = await api.saveComparison({ title, region_ids: regions, indicator_ids: effectiveIndicators })
    const url = `${location.origin}/compare?saved=${slug}`
    await navigator.clipboard?.writeText(url).catch(() => {})
    setSaved(url)
  }
  const downloadReport = () => {
    if (!result.data) return
    const rows = result.data.indicators.flatMap((it) => it.series.flatMap((s) => s.points.map((p) => ({
      region: s.region.name, region_id: s.region.id, data_region_id: s.resolved_region_id, indicator: it.indicator.name, unit: it.indicator.unit,
      period: p.t, value: p.value, comparable: it.comparable, note: s.note ?? '', issues: it.issues.join(' | '),
    }))))
    downloadBlob(`# CivicPulse comparison report, generated ${result.data.generated_at}\n# Sources: see each dataset page; credit the original publishers.\n${toCsv(rows)}`, 'civicpulse-comparison.csv', 'text/csv')
  }

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Comparison Studio" title="Compare regions side by side"
        description="Only indicators with matching units and methods share a chart. Every substitution or gap is flagged in place."
        actions={regions.length > 0 && (
          <div className="flex flex-wrap gap-2" data-print-hide>
            <Button icon={<Link2 size={14} />} onClick={save} disabled={!result.data}>{saved ? 'Link copied' : 'Save & share'}</Button>
            <Button icon={<Download size={14} />} onClick={downloadReport} disabled={!result.data}>Report (CSV)</Button>
            <Button icon={<Printer size={14} />} onClick={() => window.print()} disabled={!result.data}>Print / PDF</Button>
          </div>
        )} />
      {saved && <p className="text-[12.5px] text-ink-2" role="status">Shareable link: <a className="num text-accent break-all" href={saved}>{saved}</a></p>}

      <section className="panel grid gap-5 p-4 lg:grid-cols-[1fr_1.3fr_auto]" aria-label="Comparison setup" data-print-hide>
        <div className="space-y-2.5">
          <p className="eyebrow">Regions <span className="num">({regions.length}/{MAX_REGIONS})</span></p>
          <RegionPicker onAdd={addRegion} disabled={regions.length >= MAX_REGIONS} />
          <ul className="flex flex-wrap gap-1.5">
            {regions.map((r, i) => (
              <li key={r} className="flex h-7 items-center gap-1.5 rounded-md border border-line bg-surface-2 pr-1 pl-2 text-[12.5px] text-ink-1">
                <span className="h-[3px] w-3 rounded-full" style={{ background: seriesColor(i) }} aria-hidden />{nameOf(r)}
                {regionMeta.find((x) => x.id === r) && <span className="text-[10.5px] text-ink-3">{LEVEL_LABEL[regionMeta.find((x) => x.id === r)!.level]}</span>}
                <button onClick={() => removeRegion(r)} className="grid size-5 place-items-center rounded text-ink-3 hover:text-ink-1" aria-label={`Remove ${nameOf(r)}`}><X size={12} /></button>
              </li>
            ))}
          </ul>
        </div>
        <fieldset className="space-y-2">
          <legend className="eyebrow mb-2.5">Indicators</legend>
          {Object.entries(grouped).map(([ds, inds]) => (
            <div key={ds} className="flex flex-wrap gap-1.5">
              {inds!.map((i) => {
                const on = effectiveIndicators.includes(i.id)
                return (
                  <button key={i.id} type="button" aria-pressed={on} onClick={() => toggleIndicator(i.id)}
                    className={clsx('h-7 rounded-md border px-2 text-[12px] transition-colors', on ? 'border-accent/40 bg-accent-soft text-ink-1' : 'border-line text-ink-3 hover:border-line-strong hover:text-ink-1')}>
                    {on ? <Check size={11} className="mr-1 inline" aria-hidden /> : <Plus size={11} className="mr-1 inline" aria-hidden />}{i.short_name}
                  </button>
                )
              })}
            </div>
          ))}
        </fieldset>
        <fieldset className="flex gap-2 lg:flex-col">
          <legend className="eyebrow mb-2.5">Years</legend>
          {(['start', 'end'] as const).map((k) => (
            <label key={k} className="text-[11.5px] text-ink-3">{k === 'start' ? 'From' : 'To'}
              <input type="number" min={1901} max={2100} placeholder={k === 'start' ? 'any' : 'latest'} value={k === 'start' ? start : end}
                onChange={(e) => set({ [k]: /^\d{4}$/.test(e.target.value) ? e.target.value : e.target.value ? (k === 'start' ? start : end) : null })}
                className="num mt-1 block h-9 w-24 rounded-md border border-line bg-surface-2 px-2 text-[13px] text-ink-1" />
            </label>
          ))}
        </fieldset>
      </section>

      {regions.length === 0 ? (
        <div className="space-y-4">
          <EmptyState title="Pick two or more places to compare">Search for states, districts or monitoring-network cities above, or start from an example.</EmptyState>
          <div className="flex flex-wrap justify-center gap-2">
            {PRESETS.map((p) => <Button key={p.label} onClick={() => setParams({ regions: p.regions.join(','), indicators: p.indicators.join(',') })}>{p.label}</Button>)}
          </div>
        </div>
      ) : result.isError ? <ErrorState error={result.error} onRetry={() => result.refetch()} />
        : result.isLoading ? <div className="space-y-4">{[0, 1].map((i) => <Skeleton key={i} className="h-72" />)}</div>
        : (
          <div className={clsx('space-y-10 transition-opacity', result.isFetching && 'opacity-60')}>
            {regions.length === 1 && <p className="flex gap-2 rounded-md bg-surface-2 px-3 py-2 text-[12.5px] text-ink-2"><Info size={14} className="mt-0.5 text-accent" aria-hidden />Add at least one more region to compare.</p>}
            {result.data?.indicators.map((it) => <IndicatorResult key={it.indicator.id} item={it} regions={regionMeta} />)}
          </div>
        )}
    </div>
  )
}
