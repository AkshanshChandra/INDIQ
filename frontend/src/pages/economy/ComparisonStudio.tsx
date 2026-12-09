import { clsx } from 'clsx'
import { Ban, CheckCircle2, ExternalLink, Info, Plus, TriangleAlert, X } from 'lucide-react'
import { useMemo } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { useEconCompare, useEconIndicators } from '@/api/hooks'
import { BarList } from '@/components/charts/BarList'
import { ChartFrame } from '@/components/charts/ChartFrame'
import { TimeSeriesChart } from '@/components/charts/TimeSeriesChart'
import { CATEGORY_TITLE, fmt, profilePath, unitLabel } from '@/components/economy/econ'
import { RegionPicker } from '@/components/economy/RegionPicker'
import { SectorBar, SectorLegend } from '@/components/economy/SectorComposition'
import { Badge } from '@/components/ui/Badge'
import { PageHeader, PanelHeader } from '@/components/ui/Section'
import { Segmented } from '@/components/ui/Segmented'
import { Skeleton } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import type { ComparePanel as Panel, EconCompare } from '@/types/api'
import { seriesColor } from '@/utils/colors'

const MAX_REGIONS = 8
const MAX_INDICATORS = 6
const PRESETS = [
  { label: 'Largest state economies', regions: ['in-mh', 'in-tn', 'in-up', 'in-ka', 'in-gj'], indicators: ['gdp_current', 'gdp_growth_real'] },
  { label: 'Southern states: per capita income', regions: ['in-ka', 'in-tn', 'in-kl', 'in-tg', 'in-ap'], indicators: ['pc_nsdp_current', 'plfs_ur'] },
  { label: 'District vs state vs India: poverty', regions: ['in-br-araria', 'in-br', 'in'], indicators: ['mpi_headcount', 'mpi_intensity'] },
  { label: 'Sector mix: Maharashtra, Bihar, India', regions: ['in-mh', 'in-br', 'in'], indicators: [], mode: 'sectors' as const },
]

const STATUS = {
  ok: { tone: 'good', icon: CheckCircle2, label: 'Comparable' },
  caution: { tone: 'warning', icon: TriangleAlert, label: 'Comparable with caveats' },
  blocked: { tone: 'critical', icon: Ban, label: 'Not comparable' },
} as const

function PanelView({ panel }: { panel: Panel }) {
  const ind = panel.indicator
  const st = STATUS[panel.status]
  const series = panel.series.filter((s) => s.points.length).map((s, k) => ({ key: s.region_id, label: s.name, colorIndex: k, points: s.points.map((p) => ({ t: p.period_label, value: p.value })) }))
  return (
    <section className="panel" aria-labelledby={`cmp-${ind.id}`}>
      <PanelHeader eyebrow={CATEGORY_TITLE[ind.category_id ?? ''] ?? undefined} title={<span id={`cmp-${ind.id}`}>{ind.name}</span>} description={unitLabel(ind)}
        action={<Badge tone={st.tone} icon={<st.icon size={11} aria-hidden />}>{st.label}</Badge>} />
      <div className="space-y-4 p-4">
        {(panel.reasons.length > 0 || panel.cautions.length > 0 || panel.excluded.length > 0) && (
          <ul className={clsx('space-y-1.5 rounded-md px-3 py-2.5 text-[12.5px]', panel.status === 'blocked' ? 'bg-critical/5 text-ink-1' : 'bg-warning/5 text-ink-2')}>
            {panel.reasons.map((r) => <li key={r} className="flex gap-1.5"><Ban size={13} className="mt-0.5 shrink-0 text-critical" aria-hidden />{r}</li>)}
            {panel.excluded.map((e) => <li key={e.region_id} className="flex gap-1.5"><Info size={13} className="mt-0.5 shrink-0 text-ink-3" aria-hidden /><span><span className="font-medium">{e.name}:</span> {e.reason}</span></li>)}
            {panel.cautions.map((c) => <li key={c} className="flex gap-1.5"><TriangleAlert size={13} className="mt-0.5 shrink-0 text-warning" aria-hidden />{c}</li>)}
          </ul>
        )}
        {panel.notes.map((n) => <p key={n} className="flex gap-1.5 text-[12px] text-ink-3"><Info size={13} className="mt-0.5 shrink-0 text-accent" aria-hidden />{n}</p>)}
        {panel.status !== 'blocked' && (
          <div className="grid gap-4 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
            {series.some((s) => s.points.length > 1) ? (
              <ChartFrame title="History" subtitle={`${ind.short_name} · ${unitLabel(ind)}`} height={240}
                legend={series.map((s) => ({ label: s.label, color: seriesColor(s.colorIndex) }))}
                data={panel.series.flatMap((s) => s.points.map((p) => ({ region: s.name, period: p.period_label, value: p.value, revision: p.revision ?? '' })))}>
                <TimeSeriesChart unit={ind.unit} granularity="label" series={series} />
              </ChartFrame>
            ) : <p className="text-[12.5px] text-ink-3">Only one reporting period: no history to plot.</p>}
            {panel.latest.length > 0 && (
              <div>
                <p className="eyebrow mb-2">Latest common period · {panel.latest_common_period}</p>
                <BarList items={panel.latest.map((l, k) => ({ key: l.region_id, label: l.name, value: l.value, color: seriesColor(k) }))} unit={ind.unit === '%' ? '%' : ind.unit === '₹' ? '₹' : undefined} />
                {ind.unit !== '%' && ind.unit !== '₹' && <ul className="mt-2 space-y-0.5 text-[11.5px] text-ink-3">{panel.latest.map((l) => <li key={l.region_id}>{l.name}: <span className="num text-ink-2">{fmt(l.value, ind)}</span>{l.revision ? ` (${l.revision.replace(' Estimates', '')})` : ''}</li>)}</ul>}
              </div>
            )}
          </div>
        )}
        <p className="border-t border-line pt-2.5 text-[11.5px] text-ink-3">
          {panel.disclosure.value_kind}{panel.disclosure.base_year ? ` · base ${panel.disclosure.base_year}` : ''}{panel.disclosure.price_basis ? ` · ${panel.disclosure.price_basis} prices` : ''}
          {panel.disclosure.reference_period ? ` · ${panel.disclosure.reference_period.replace('_', ' ')}` : ''} · Source:{' '}
          <a href={panel.disclosure.source_url} target="_blank" rel="noreferrer" className="text-accent hover:underline">{panel.disclosure.source}<ExternalLink size={10} className="ml-0.5 inline" aria-hidden /></a>
        </p>
      </div>
    </section>
  )
}

function SectorsView({ data }: { data: NonNullable<EconCompare['sectors']> }) {
  return (
    <section className="panel" aria-label="Sector composition comparison">
      <PanelHeader eyebrow={data.period_label} title="Sector composition of GVA" description={data.unit ?? 'Shares of GVA, current prices'}
        action={<Badge tone={data.status === 'ok' ? 'good' : 'critical'}>{data.status === 'ok' ? 'Comparable' : 'Not comparable'}</Badge>} />
      <div className="space-y-3 p-4">
        {data.status === 'blocked' && <p className="flex gap-1.5 text-[12.5px] text-ink-1"><Ban size={13} className="mt-0.5 shrink-0 text-critical" aria-hidden />{data.reason}</p>}
        {data.rows?.map((r) => <SectorBar key={r.region_id} groups={r.groups} label={`${r.name}${r.revision ? ` · ${r.revision.replace(' Estimates', '')}` : ''}`} />)}
        {data.rows && <SectorLegend />}
        {data.excluded.length > 0 && <ul className="space-y-1 text-[12px] text-ink-3">{data.excluded.map((e) => <li key={e.region_id} className="flex gap-1.5"><Info size={12} className="mt-0.5 shrink-0" aria-hidden />{e.region_id}: {e.reason}</li>)}</ul>}
        {data.rows && data.rows.length > 1 && (
          <div className="overflow-x-auto">
            <table className="w-full text-[12px]">
              <caption className="sr-only">Share of GVA by industry</caption>
              <thead><tr className="border-b border-line text-left text-ink-3"><th scope="col" className="py-1.5 font-medium">Industry (% of GVA)</th>{data.rows.map((r) => <th key={r.region_id} scope="col" className="py-1.5 text-right font-medium">{r.name}</th>)}</tr></thead>
              <tbody>
                {data.rows[0].industries.map((ind) => (
                  <tr key={ind.id} className="border-b border-line/60 last:border-0">
                    <th scope="row" className="py-1.5 pr-3 font-normal text-ink-2">{ind.name}</th>
                    {data.rows!.map((r) => <td key={r.region_id} className="num py-1.5 text-right text-ink-1">{r.industries.find((x) => x.id === ind.id)?.share.toFixed(1) ?? '—'}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  )
}

export default function ComparisonStudio() {
  const [params, setParams] = useSearchParams()
  const regions = useMemo(() => (params.get('regions') ?? '').split(',').filter(Boolean).slice(0, MAX_REGIONS), [params])
  const indicators = useMemo(() => (params.get('indicators') ?? '').split(',').filter(Boolean).slice(0, MAX_INDICATORS), [params])
  const mode = (params.get('mode') === 'sectors' ? 'sectors' : 'history') as 'history' | 'sectors'
  const all = useEconIndicators()
  const cmp = useEconCompare(regions, indicators, mode)
  const update = (patch: Record<string, string | null>) => setParams((p) => { const n = new URLSearchParams(p); for (const [k, v] of Object.entries(patch)) { if (v) n.set(k, v); else n.delete(k) } return n }, { replace: true })
  const names = new Map((cmp.data?.regions ?? []).map((r) => [r.id, r.name]))
  const levels = new Set((cmp.data?.regions ?? []).map((r) => r.level))
  const byCategory = useMemo(() => {
    const g = new Map<string, NonNullable<typeof all.data>>()
    for (const i of all.data ?? []) g.set(i.category_id ?? '', [...(g.get(i.category_id ?? '') ?? []), i])
    return [...g.entries()]
  }, [all.data])

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Economic Intelligence" title="Comparison Studio"
        description="Compare states, districts and India on the same indicator. INDIQ checks units, definitions, base years, reporting periods and geographic level before drawing a comparison, and says why when it will not." />

      <section className="panel" aria-label="Comparison setup">
        <div className="grid gap-4 p-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <div>
            <p className="eyebrow mb-1.5">Regions ({regions.length}/{MAX_REGIONS})</p>
            <div className="mb-2 flex flex-wrap gap-1.5">
              {regions.map((r) => (
                <span key={r} className="inline-flex h-7 items-center gap-1 rounded-md border border-line bg-surface-2 pr-1 pl-2.5 text-[12.5px] text-ink-1">
                  <Link to={profilePath(r)} className="hover:text-accent">{names.get(r) ?? r}</Link>
                  <button type="button" onClick={() => update({ regions: regions.filter((x) => x !== r).join(',') || null })} className="grid size-5 place-items-center rounded text-ink-3 hover:text-ink-1" aria-label={`Remove ${names.get(r) ?? r}`}><X size={12} /></button>
                </span>
              ))}
            </div>
            {regions.length < MAX_REGIONS && <RegionPicker placeholder="Add India, a state or a district" exclude={regions} onPick={(id) => update({ regions: [...regions, id].join(',') })} />}
          </div>
          <div>
            <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
              <p className="eyebrow">Compare</p>
              <Segmented label="Comparison type" size="sm" value={mode} onChange={(v) => update({ mode: v === 'sectors' ? 'sectors' : null })}
                options={[{ value: 'history', label: 'Indicators over time' }, { value: 'sectors', label: 'Sector composition' }]} />
            </div>
            {mode === 'history' ? (
              <>
                <div className="mb-2 flex flex-wrap gap-1.5">
                  {indicators.map((i) => (
                    <span key={i} className="inline-flex h-7 items-center gap-1 rounded-md border border-accent/30 bg-accent-soft pr-1 pl-2.5 text-[12.5px] text-ink-1">
                      {all.data?.find((x) => x.id === i)?.short_name ?? i}
                      <button type="button" onClick={() => update({ indicators: indicators.filter((x) => x !== i).join(',') || null })} className="grid size-5 place-items-center rounded text-ink-3 hover:text-ink-1" aria-label="Remove indicator"><X size={12} /></button>
                    </span>
                  ))}
                </div>
                {indicators.length < MAX_INDICATORS && (
                  <select aria-label="Add an indicator" value="" onChange={(e) => e.target.value && update({ indicators: [...indicators, e.target.value].join(',') })}
                    className="h-9 w-full rounded-lg border border-line bg-surface-2 px-2.5 text-[13px] text-ink-1 outline-none focus:border-line-strong">
                    <option value="">Add an indicator…</option>
                    {byCategory.map(([cat, items]) => (
                      <optgroup key={cat} label={CATEGORY_TITLE[cat] ?? cat}>
                        {items.filter((i) => !indicators.includes(i.id)).map((i) => <option key={i.id} value={i.id}>{i.name} ({i.levels.join(', ')})</option>)}
                      </optgroup>
                    ))}
                  </select>
                )}
              </>
            ) : <p className="text-[12.5px] text-ink-3">Primary, secondary and tertiary shares of GVA (current prices) for the latest year every selected region reports. Published for India and states/UTs.</p>}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 border-t border-line px-4 py-2.5">
          <span className="text-[12px] text-ink-3">Try:</span>
          {PRESETS.map((p) => (
            <button key={p.label} type="button" onClick={() => update({ regions: p.regions.join(','), indicators: p.indicators.join(',') || null, mode: ('mode' in p && p.mode) || null })}
              className="inline-flex h-7 items-center gap-1 rounded-md border border-line px-2.5 text-[12px] text-ink-2 hover:border-line-strong hover:text-ink-1"><Plus size={12} aria-hidden />{p.label}</button>
          ))}
        </div>
      </section>

      {regions.length < 2 ? (
        <EmptyState title="Choose at least two regions">Add India, states or districts above, or start from an example. A district can be compared with its state and India on indicators published for districts.</EmptyState>
      ) : mode === 'history' && indicators.length === 0 ? (
        <EmptyState title="Choose an indicator">Pick one or more indicators; each gets its own panel so different units and base years are never drawn on one axis.</EmptyState>
      ) : cmp.isError ? <ErrorState error={cmp.error} onRetry={() => cmp.refetch()} />
        : !cmp.data ? <Skeleton className="h-80" /> : (
          <div className={clsx('space-y-5 transition-opacity', cmp.isFetching && 'opacity-60')}>
            {cmp.data.cross_indicator_notes.map((n) => <p key={n} className="flex gap-1.5 rounded-md bg-surface-2 px-3 py-2 text-[12.5px] text-ink-2"><Info size={13} className="mt-0.5 shrink-0 text-accent" aria-hidden />{n}</p>)}
            {levels.size > 1 && mode === 'history' && <p className="flex gap-1.5 text-[12px] text-ink-3"><Info size={13} className="mt-0.5 shrink-0" aria-hidden />Mixed geographic levels: totals (GSDP, GVA, factories) are not compared across levels; rates, shares and per-capita values are.</p>}
            {mode === 'sectors' && cmp.data.sectors ? <SectorsView data={cmp.data.sectors} /> : cmp.data.panels.map((p) => <PanelView key={p.indicator.id} panel={p} />)}
          </div>
        )}
    </div>
  )
}
