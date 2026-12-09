import { ArrowRight, Map as MapIcon, Search, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { useDatasets, useEconDistribution, useEconOverview, useGeojson, useInsights, useJobs, useMapValues, useOverview } from '@/api/hooks'
import { binIndex, fmt, quantileBins } from '@/components/economy/econ'
import { IndiaSvgMap } from '@/components/maps/IndiaSvgMap'
import { StatusDot } from '@/components/ui/Badges'
import { buttonClass } from '@/components/ui/Button'
import { PageHeader, PanelHeader } from '@/components/ui/Section'
import { Segmented } from '@/components/ui/Segmented'
import { Skeleton } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import { useFilters } from '@/contexts/FiltersContext'
import { useTheme } from '@/contexts/ThemeContext'
import { useRecentRegions } from '@/hooks/useLocalStorage'
import { regionPath } from '@/seo/paths'
import { sequentialColors } from '@/utils/colors'
import { formatCompact, formatNumber, LEVEL_LABEL, timeAgo } from '@/utils/format'

type Lens = 'income' | 'poverty' | 'rainfall'
const LENSES: { value: Lens; label: string }[] = [{ value: 'income', label: 'Per capita income' }, { value: 'poverty', label: 'Poverty' }, { value: 'rainfall', label: 'Monsoon rainfall' }]

/** The India map, shaded by one of three real indicators; a state opens its page. */
function StateMap() {
  const [lens, setLens] = useState<Lens>('income')
  const [hover, setHover] = useState<string | null>(null)
  const geo = useGeojson('state')
  const { theme } = useTheme()
  const navigate = useNavigate()
  const income = useEconDistribution({ indicator: lens === 'income' ? 'pc_nsdp_current' : null, level: 'state' })
  const poverty = useEconDistribution({ indicator: lens === 'poverty' ? 'mpi_headcount' : null, level: 'state' })
  const rain = useMapValues('rainfall_jjas', 'state')
  const names = useMemo(() => Object.fromEntries((geo.data?.features ?? []).map((f: GeoJSON.Feature) => [f.properties?.id, f.properties?.name])), [geo.data])

  const view = useMemo(() => {
    if (lens === 'rainfall') {
      const r = rain.data
      return r ? { values: r.values, period: r.period ? `Jun–Sep ${new Date(r.period).getUTCFullYear()}` : '', source: 'IMD gridded rainfall',
        format: (v: number) => `${formatNumber(v)} mm` } : null
    }
    const d = lens === 'income' ? income.data : poverty.data
    return d && d.status === 'ok' ? { values: Object.fromEntries(d.items.map((i) => [i.region_id, i.value])), period: d.period_label ?? '',
      source: lens === 'income' ? 'MoSPI, per capita NSDP, current prices' : 'NITI Aayog, multidimensional poverty headcount', format: (v: number) => fmt(v, d.indicator) } : null
  }, [lens, rain.data, income.data, poverty.data])

  const ramp = sequentialColors(lens === 'rainfall' ? 'rainfall' : 'econ', theme)
  const bins = useMemo(() => quantileBins(Object.values(view?.values ?? {})), [view])
  const fills = useMemo(() => Object.fromEntries(Object.entries(view?.values ?? {}).map(([id, v]) => [id, ramp[Math.min(binIndex(v, bins), ramp.length - 1)]])), [view, bins, ramp])
  const reported = Object.keys(view?.values ?? {}).length

  return (
    <section className="panel flex flex-col" aria-labelledby="map-h">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <h2 id="map-h" className="text-[14px] font-semibold text-ink-1">States and union territories</h2>
        <Segmented label="Shade states by" size="sm" value={lens} onChange={setLens} options={LENSES} />
      </div>
      <div className="grid flex-1 gap-4 p-4 md:grid-cols-[1fr_200px]">
        {geo.data ? (
          <IndiaSvgMap geojson={geo.data} fills={fills} onHover={setHover} onRegion={(id) => navigate(regionPath(id))} className="mx-auto max-h-[440px] w-full"
            label="Map of India's states. Select a state to open its profile." />
        ) : <Skeleton className="h-[380px]" />}
        <div className="flex flex-col justify-between gap-4 text-[13px]">
          <div className="min-h-[64px]" aria-live="polite">
            {hover && names[hover] ? (
              <>
                <p className="font-medium text-ink-1">{names[hover]}</p>
                <p className="num text-[20px] font-semibold tracking-[-0.01em] text-ink-1">{view && view.values[hover] !== undefined ? view.format(view.values[hover]) : '—'}</p>
                <p className="text-[12px] text-ink-3">{view?.values[hover] === undefined ? 'Not reported for this period' : view?.period}</p>
              </>
            ) : <p className="text-[12.5px] text-ink-3">Point at a state to read its value; select it to open its profile.</p>}
          </div>
          {view && bins.length > 0 && (
            <div>
              <div className="flex h-2 overflow-hidden rounded-[2px]">{bins.map((b) => <span key={b.color_index} className="flex-1" style={{ background: ramp[Math.min(b.color_index, ramp.length - 1)] }} />)}</div>
              <div className="num mt-1 flex justify-between text-[11px] text-ink-3"><span>{view.format(bins[0].min)}</span><span>{view.format(bins[bins.length - 1].max)}</span></div>
              <p className="mt-2 text-[11.5px] leading-snug text-ink-3">{view.source} · {view.period} · {reported} states/UTs reporting. {theme === 'dark' ? 'Brighter' : 'Darker'} is higher.</p>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}

/** National headline figures, each with its period and revision stage. */
function KeyIndicators() {
  const q = useEconOverview()
  const pick = ['gdp_current_b2022', 'gdp_growth_real_b2022', 'plfs_ur', 'plfs_lfpr', 'mpi_headcount', 'nfhs_hh_electricity']
  const kpis = (q.data?.kpis ?? []).filter((k) => pick.includes(k.indicator.id)).sort((a, b) => pick.indexOf(a.indicator.id) - pick.indexOf(b.indicator.id))
  return (
    <section className="panel" aria-labelledby="kpi-h">
      <PanelHeader title={<span id="kpi-h">India: key indicators</span>} action={<Link to="/india" className="text-[12.5px] text-accent hover:underline">India profile</Link>} />
      {q.isLoading ? <div className="p-4"><Skeleton className="h-48" /></div> : q.isError ? <ErrorState error={q.error} className="m-4" /> : kpis.length ? (
        <dl className="divide-y divide-line">
          {kpis.map((k) => (
            <div key={k.indicator.id} className="grid grid-cols-[1fr_auto] items-baseline gap-x-3 px-4 py-2.5">
              <dt className="min-w-0 text-[13px] text-ink-2">{k.indicator.short_name}<span className="block text-[11.5px] text-ink-3">{k.period_label}{k.revision ? ` · ${k.revision.replace(' Estimates', '')}` : ''}</span></dt>
              <dd className="num text-right text-[15px] font-semibold text-ink-1">{fmt(k.value, k.indicator)}</dd>
            </div>
          ))}
        </dl>
      ) : <p className="px-4 py-4 text-[13px] text-ink-3">No national economic indicators have been ingested yet.</p>}
    </section>
  )
}

function RecentRegions() {
  const { recent } = useRecentRegions()
  return (
    <section className="panel" aria-labelledby="recent-h">
      <PanelHeader title={<span id="recent-h">Recently explored</span>} />
      {recent.length ? (
        <ul className="divide-y divide-line">
          {recent.slice(0, 6).map((r) => (
            <li key={r.id}>
              <Link to={regionPath(r.id)} className="flex items-center justify-between gap-2 px-4 py-2.5 hover:bg-surface-2">
                <span className="min-w-0"><span className="block truncate text-[13px] text-ink-1">{r.name}</span><span className="text-[11.5px] text-ink-3">{LEVEL_LABEL[r.level] ?? r.level}</span></span>
                <ArrowRight size={14} className="shrink-0 text-ink-3" aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      ) : <p className="px-4 py-4 text-[13px] text-ink-3">Regions you open appear here (stored only in this browser). Start with <Link to="/states" className="text-accent hover:underline">a state</Link>.</p>}
    </section>
  )
}

export default function Dashboard() {
  const overview = useOverview()
  const insights = useInsights({ page_size: 5 })
  const jobs = useJobs(8)
  const datasets = useDatasets({ status: 'integrated', sort: 'updated', page_size: 6 })
  const focus = useFilters()
  const o = overview.data
  const openSearch = () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', metaKey: true, ctrlKey: true }))

  if (overview.isError) return <ErrorState error={overview.error} onRetry={() => overview.refetch()} />

  return (
    <div className="space-y-6">
      <PageHeader title="Dashboard"
        description={o ? <>Official data for India's <span className="num">{o.regions.state}</span> states and union territories and <span className="num">{o.regions.district}</span> districts, from <span className="num">{o.datasets_integrated}</span> integrated datasets.</> : 'Official data for India’s states and districts.'}
        actions={<>
          <button type="button" onClick={openSearch} className={buttonClass('secondary', 'md')}><Search size={15} aria-hidden /> Search</button>
          <Link to="/explore" className={buttonClass('primary', 'md')}><MapIcon size={15} aria-hidden /> Open India Explorer</Link>
        </>} />

      {focus.region && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-[8px] border border-line bg-surface-1 px-4 py-2.5 text-[13px]">
          <span className="text-ink-2">Focused region: <span className="font-medium text-ink-1">{focus.region.name}</span></span>
          <Link to={regionPath(focus.region.id)} className="text-accent hover:underline">Open profile</Link>
          <Link to={`/explore?region=${focus.region.id}`} className="text-ink-2 hover:text-ink-1">Show on map</Link>
          <button onClick={() => focus.setRegion(null)} className="ml-auto grid size-6 place-items-center rounded text-ink-3 hover:bg-surface-2 hover:text-ink-1" aria-label="Clear focused region"><X size={14} /></button>
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
        <StateMap />
        <div className="space-y-6">
          <KeyIndicators />
          <RecentRegions />
        </div>
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-3">
        <section className="panel" aria-labelledby="ins-h">
          <PanelHeader title={<span id="ins-h">Insights</span>} action={<Link to="/insights" className="text-[12.5px] text-accent hover:underline">All insights</Link>} />
          {insights.isLoading ? <div className="p-4"><Skeleton className="h-40" /></div> : insights.data?.items.length ? (
            <ul className="divide-y divide-line">
              {insights.data.items.map((i) => (
                <li key={i.id}>
                  <Link to={`/insights/${i.id}`} className="block px-4 py-3 hover:bg-surface-2">
                    <span className="block text-[13px] leading-snug font-medium text-ink-1">{i.title}</span>
                    <span className="mt-0.5 line-clamp-2 block text-[12.5px] text-ink-3">{i.summary}</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="No insights yet" className="m-4">Insights appear once datasets have enough history to compare.</EmptyState>}
        </section>

        <section className="panel" aria-labelledby="ds-h">
          <PanelHeader title={<span id="ds-h">Datasets</span>} action={<Link to="/datasets" className="text-[12.5px] text-accent hover:underline">Catalogue</Link>} />
          <ul className="divide-y divide-line">
            {datasets.isLoading ? <li className="p-4"><Skeleton className="h-40" /></li> : datasets.data?.items.map((d) => (
              <li key={d.id}>
                <Link to={`/datasets/${d.id}`} className="flex items-start gap-3 px-4 py-2.5 hover:bg-surface-2">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[13px] text-ink-1">{d.title}</span>
                    <span className="block truncate text-[11.5px] text-ink-3">{d.provider}</span>
                  </span>
                  <span className="shrink-0 text-right text-[11.5px] text-ink-3"><span className="num block text-ink-2">{formatCompact(d.record_count)}</span>{d.last_ingested_at ? timeAgo(d.last_ingested_at) : ''}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>

        <section className="panel" aria-labelledby="up-h">
          <PanelHeader title={<span id="up-h">Data updates</span>} description="Ingestion runs, newest first" />
          <ul className="divide-y divide-line">
            {jobs.isLoading ? <li className="p-4"><Skeleton className="h-40" /></li> : jobs.data?.length ? jobs.data.map((j) => (
              <li key={j.id} className="flex items-center gap-2.5 px-4 py-2.5 text-[12.5px]">
                <StatusDot status={j.status} />
                <span className="min-w-0 flex-1 truncate"><span className="text-ink-1">{j.adapter}</span> <span className="text-ink-3">{j.status}</span></span>
                <span className="num shrink-0 text-[11.5px] text-ink-3">{timeAgo(j.finished_at ?? j.created_at)}</span>
              </li>
            )) : <li className="px-4 py-4 text-[13px] text-ink-3">No ingestion runs yet.</li>}
          </ul>
        </section>
      </div>
    </div>
  )
}
