import { clsx } from 'clsx'
import { ArrowRight, ArrowUpRight, Clock, Crosshair, X, Database, History, Lightbulb, Map as MapIcon, Radio, Rows3 } from 'lucide-react'
import { motion } from 'motion/react'
import { useMemo } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { rise, stagger } from '@/animations/motion'
import { useDatasets, useGeojson, useInsights, useJobs, useOverview } from '@/api/hooks'
import { BarList } from '@/components/charts/BarList'
import { IndiaSvgMap } from '@/components/maps/IndiaSvgMap'
import { AnimatedNumber } from '@/components/ui/AnimatedNumber'
import { QualityBadge, StatusDot } from '@/components/ui/Badges'
import { PageHeader, PanelHeader } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import { useFilters } from '@/contexts/FiltersContext'
import { useTheme } from '@/contexts/ThemeContext'
import { useRecentRegions } from '@/hooks/useLocalStorage'
import { sequentialColors } from '@/utils/colors'
import { CATEGORY_LABEL, formatCompact, formatDateTime, formatNumber, LEVEL_LABEL, timeAgo } from '@/utils/format'

function Kpi({ label, value, hint, icon, format = (v: number) => formatNumber(Math.round(v)) }: { label: string; value?: number; hint: string; icon: React.ReactNode; format?: (v: number) => string }) {
  return (
    <motion.div variants={rise} className="bg-surface-1 px-4 py-4">
      <p className="flex items-center gap-1.5 text-[12px] text-ink-3">{icon}{label}</p>
      <p className="num mt-2 text-[26px] leading-none font-medium tracking-[-0.02em] text-ink-1">{value === undefined ? <Skeleton className="h-7 w-20" /> : <AnimatedNumber value={value} format={format} />}</p>
      <p className="mt-1.5 text-[11.5px] text-ink-3">{hint}</p>
    </motion.div>
  )
}

function CoverageMap({ coverage }: { coverage: { id: string; name: string; datasets: number }[] }) {
  const geo = useGeojson('state')
  const { theme } = useTheme()
  const navigate = useNavigate()
  const ramp = sequentialColors('coverage', theme)
  const max = Math.max(1, ...coverage.map((c) => c.datasets))
  const fills = Object.fromEntries(coverage.map((c) => [c.id, ramp[Math.round((c.datasets / max) * (ramp.length - 1))]]))
  return (
    <div className="grid gap-4 p-4 sm:grid-cols-[1fr_180px]">
      {geo.data ? <IndiaSvgMap geojson={geo.data} fills={fills} className="mx-auto max-h-[300px] w-full" onRegion={(id) => navigate(`/explore?region=${id}`)} /> : <Skeleton className="h-[280px]" />}
      <div className="flex flex-col justify-end gap-2">
        <p className="text-[12px] text-ink-2">Integrated datasets with records in each state/UT</p>
        <div className="flex h-2.5 overflow-hidden rounded-sm">{ramp.map((c) => <span key={c} className="flex-1" style={{ background: c }} />)}</div>
        <div className="num flex justify-between text-[10.5px] text-ink-3"><span>0</span><span>{max}</span></div>
        <p className="text-[11.5px] text-ink-3">
          <span className="num text-ink-2">{coverage.filter((c) => c.datasets === max).length}</span> of {coverage.length} states/UTs are covered by all {max} datasets.
        </p>
      </div>
    </div>
  )
}

/** One insight per rule, so the overview shows a mix of anomalies, trends and rankings. */
function pickVaried<T extends { rule: string }>(items: T[], n: number): T[] {
  const seen = new Set<string>()
  const out: T[] = []
  for (const i of items) if (!seen.has(i.rule)) { seen.add(i.rule); out.push(i) }
  return out.slice(0, n)
}

export default function Dashboard() {
  const overview = useOverview()
  const insightsAll = useInsights({ page_size: 60 })
  const insights = { ...insightsAll, data: insightsAll.data && { ...insightsAll.data, items: pickVaried(insightsAll.data.items, 4) } }
  const jobs = useJobs(12)
  const largest = useDatasets({ status: 'integrated', sort: 'records', page_size: 5 })
  const { recent } = useRecentRegions()
  const focus = useFilters()
  const o = overview.data

  const activity = useMemo(() => {
    const days = new Map<string, { day: string; inserted: number; updated: number; versions: number }>()
    for (const a of o?.activity ?? []) {
      const e = days.get(a.day) ?? { day: a.day, inserted: 0, updated: 0, versions: 0 }
      e.inserted += a.inserted; e.updated += a.updated; e.versions += a.versions
      days.set(a.day, e)
    }
    return [...days.values()]
  }, [o])

  if (overview.isError) return <ErrorState error={overview.error} onRetry={() => overview.refetch()} />

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Overview" title="India's public data, at a glance"
        description="Every figure on this page is computed from the CivicPulse database at request time."
        actions={<Link to="/explore" className="inline-flex h-9 items-center gap-2 rounded-md bg-accent-strong px-3.5 text-sm font-medium text-accent-ink hover:brightness-110"><MapIcon size={15} aria-hidden /> Open the map</Link>} />

      {focus.region && (
        <section aria-label="Focused region" className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-[10px] border border-accent/30 bg-accent-soft px-4 py-3">
          <Crosshair size={16} className="text-accent" aria-hidden />
          <p className="text-[13.5px] text-ink-1">Focused on <span className="font-semibold">{focus.region.name}</span>
            <span className="text-ink-3"> · {LEVEL_LABEL[focus.region.level] ?? focus.region.level}, selected on the map</span></p>
          <div className="ml-auto flex items-center gap-3 text-[12.5px]">
            <Link to={`/regions/${focus.region.id}`} className="font-medium text-accent hover:underline">Region dashboard →</Link>
            <Link to={`/explore?region=${focus.region.id}`} className="text-ink-2 hover:text-ink-1">Map</Link>
            <button onClick={() => focus.setRegion(null)} className="grid size-6 place-items-center rounded text-ink-3 hover:bg-surface-2 hover:text-ink-1" aria-label="Clear focused region"><X size={14} /></button>
          </div>
        </section>
      )}

      <motion.section variants={stagger} initial="initial" animate="animate" aria-label="Application statistics"
        className="grid grid-cols-2 gap-px overflow-hidden rounded-[10px] border border-line bg-line md:grid-cols-3 xl:grid-cols-6">
        <Kpi label="Datasets integrated" value={o?.datasets_integrated} hint={o ? `${o.datasets_total} in the catalogue` : '…'} icon={<Database size={13} aria-hidden />} />
        <Kpi label="States & UTs" value={o?.regions.state} hint="with boundary polygons" icon={<MapIcon size={13} aria-hidden />} />
        <Kpi label="Districts" value={o?.regions.district} hint="2021 boundaries" icon={<MapIcon size={13} aria-hidden />} />
        <Kpi label="Monitoring stations" value={o?.stations} hint="CPCB CAAQMS network" icon={<Radio size={13} aria-hidden />} />
        <Kpi label="Records stored" value={o?.records} hint="observations across datasets" icon={<Rows3 size={13} aria-hidden />} format={(v) => formatCompact(Math.round(v))} />
        <Kpi label="Insights" value={o?.insights} hint="rule-based, evidence attached" icon={<Lightbulb size={13} aria-hidden />} />
      </motion.section>

      <div className="grid gap-6 xl:grid-cols-[1.35fr_1fr]">
        <section className="panel" aria-labelledby="insights-h">
          <PanelHeader title={<span id="insights-h">Featured insights</span>} eyebrow="From the insights engine" action={<Link to="/insights" className="text-[12.5px] text-accent">All insights →</Link>} />
          {insights.isLoading ? <div className="space-y-3 p-4">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-16" />)}</div> : insights.data?.items.length ? (
            <ul>
              {insights.data.items.map((i) => (
                <li key={i.id} className="border-b border-line last:border-0">
                  <Link to={`/insights/${i.id}`} className="group flex items-start gap-3 px-4 py-3.5 hover:bg-surface-2/60">
                    <span className={clsx('mt-1 grid size-6 shrink-0 place-items-center rounded-md text-[11px]', i.direction === 'up' ? 'bg-accent-soft text-accent' : 'bg-serious/15 text-serious')} aria-hidden>{i.direction === 'up' ? '▲' : '▼'}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13.5px] font-medium text-ink-1">{i.title}</span>
                      <span className="mt-0.5 line-clamp-2 block text-[12.5px] text-ink-2">{i.summary}</span>
                    </span>
                    <ArrowUpRight size={15} className="mt-1 shrink-0 text-ink-3 group-hover:text-ink-1" aria-hidden />
                  </Link>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="No insights yet" className="m-4">Insights appear once datasets have enough history to compare.</EmptyState>}
        </section>

        <section className="panel" aria-labelledby="cov-h">
          <PanelHeader title={<span id="cov-h">Geographic coverage</span>} eyebrow="By state / UT" />
          {o ? <CoverageMap coverage={o.coverage} /> : <Skeleton className="m-4 h-64" />}
        </section>
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-3">
        <section className="panel" aria-labelledby="cat-h">
          <PanelHeader title={<span id="cat-h">Category distribution</span>} eyebrow="Records by category" />
          <div className="p-4">
            {o ? <BarList unit="" items={o.categories.map((c) => ({ key: c.category, label: CATEGORY_LABEL[c.category] ?? c.category, value: c.recs, color: 'var(--series-1)',
              suffix: <span className="text-ink-3"> · {c.n} ds</span> }))} /> : <Skeleton className="h-28" />}
            <p className="mt-3 text-[11.5px] text-ink-3">Boundary polygons are counted as one record per region.</p>
          </div>
        </section>

        <section className="panel" aria-labelledby="act-h">
          <PanelHeader title={<span id="act-h">Dataset activity</span>} eyebrow="Versions written, last 30 days" />
          <div className="p-4">
            {activity.length ? (
              <>
                <div className="flex h-24 items-end gap-1" role="img" aria-label={`Records written per day over ${activity.length} active days`}>
                  {activity.map((a) => {
                    const max = Math.max(...activity.map((x) => x.inserted + x.updated), 1)
                    return <span key={a.day} title={`${a.day}: ${formatNumber(a.inserted)} inserted, ${formatNumber(a.updated)} updated`} className="max-w-10 min-w-2 flex-1 rounded-t-[3px] bg-[var(--series-1)]" style={{ height: `${Math.max(4, ((a.inserted + a.updated) / max) * 100)}%` }} />
                  })}
                </div>
                <p className="mt-2 text-[11.5px] text-ink-3"><span className="num text-ink-2">{activity.reduce((s, a) => s + a.versions, 0)}</span> versions across {activity.length} day{activity.length > 1 ? 's' : ''}. Bars show records inserted + updated.</p>
              </>
            ) : <Skeleton className="h-24" />}
            <ul className="mt-4 space-y-2">
              {o?.latest_versions.slice(0, 4).map((v) => (
                <li key={`${v.dataset_id}-${v.version_number}`} className="flex items-center gap-2 text-[12.5px]">
                  <History size={13} className="shrink-0 text-ink-3" aria-hidden />
                  <Link to={`/datasets/${v.dataset_id}`} className="min-w-0 flex-1 truncate text-ink-1 hover:text-accent">{v.title}</Link>
                  <span className="num text-[11px] text-ink-3">v{v.version_number} · {timeAgo(v.created_at)}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className="panel" aria-labelledby="jobs-h">
          <PanelHeader title={<span id="jobs-h">Latest dataset updates</span>} eyebrow="Ingestion runs" />
          <ul className="max-h-[300px] overflow-y-auto">
            {jobs.isLoading ? <li className="p-4"><Skeleton className="h-32" /></li> : jobs.data?.map((j) => (
              <li key={j.id} className="flex items-center gap-2.5 border-b border-line px-4 py-2.5 text-[12.5px] last:border-0">
                <StatusDot status={j.status} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-ink-1">{j.adapter}</span>
                  <span className="block truncate text-[11.5px] text-ink-3">{j.status}{j.error ? ` · ${j.error.slice(0, 60)}` : ''}</span>
                </span>
                <span className="num flex items-center gap-1 text-[11px] text-ink-3" title={formatDateTime(j.finished_at ?? j.created_at)}><Clock size={11} aria-hidden />{timeAgo(j.finished_at ?? j.created_at)}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-2">
        <section className="panel" aria-labelledby="recent-h">
          <PanelHeader title={<span id="recent-h">Recently viewed regions</span>} eyebrow="Stored in this browser only" />
          {recent.length ? (
            <ul className="grid sm:grid-cols-2">
              {recent.map((r) => (
                <li key={r.id} className="border-b border-line sm:odd:border-r">
                  <Link to={`/regions/${r.id}`} className="flex items-center justify-between gap-2 px-4 py-3 hover:bg-surface-2">
                    <span><span className="block text-[13px] text-ink-1">{r.name}</span><span className="text-[11.5px] text-ink-3">{LEVEL_LABEL[r.level] ?? r.level}</span></span>
                    <ArrowRight size={14} className="text-ink-3" aria-hidden />
                  </Link>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="No regions viewed yet" className="m-4" action={<Link to="/explore" className="text-[13px] text-accent">Open the map →</Link>}>Regions you open on the map will appear here.</EmptyState>}
        </section>

        <section className="panel" aria-labelledby="pop-h">
          <PanelHeader title={<span id="pop-h">Largest datasets</span>} eyebrow="By stored records" description="CivicPulse does not track usage, so popularity is shown by size." />
          <ul>
            {largest.data?.items.map((d) => (
              <li key={d.id} className="border-b border-line last:border-0">
                <Link to={`/datasets/${d.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-surface-2/60">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[13px] text-ink-1">{d.title}</span>
                    <span className="block text-[11.5px] text-ink-3">{d.provider}</span>
                  </span>
                  <span className="num text-[12px] text-ink-2">{formatCompact(d.record_count)}</span>
                  <QualityBadge score={d.quality_score} grade={d.quality_grade} />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  )
}
