import { clsx } from 'clsx'
import { ArrowRight, ArrowUpRight, Briefcase, Factory, HeartPulse, Info, Landmark, MapPinned, PlugZap, Scale, Wheat } from 'lucide-react'
import { motion } from 'motion/react'
import { Link, useNavigate } from 'react-router-dom'

import { rise, stagger } from '@/animations/motion'
import { useEconCategories, useEconOverview } from '@/api/hooks'
import { BarList } from '@/components/charts/BarList'
import { fmt, profilePath } from '@/components/economy/econ'
import { RegionPicker } from '@/components/economy/RegionPicker'
import { SectorComposition } from '@/components/economy/SectorComposition'
import { RevisionBadge } from '@/components/economy/ValueKind'
import { PageHeader, PanelHeader } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import type { EconLeaders } from '@/types/api'
import { formatDateTime, formatNumber } from '@/utils/format'

const SECTIONS = [
  { to: '/economy/states', label: 'State Economy', icon: Landmark, cat: 'econ-performance', blurb: 'GSDP, per capita income, growth, sector mix' },
  { to: '/economy/districts', label: 'District Economy', icon: MapPinned, cat: null, blurb: 'Poverty and demographics for every district' },
  { to: '/economy/industry', label: 'Industry and Business', icon: Factory, cat: 'econ-industry', blurb: 'Factories, industrial jobs, output' },
  { to: '/economy/agriculture', label: 'Agriculture', icon: Wheat, cat: 'econ-agriculture', blurb: 'Crops, livestock, forestry, fishing' },
  { to: '/economy/employment', label: 'Employment', icon: Briefcase, cat: 'econ-employment', blurb: 'Participation and unemployment' },
  { to: '/economy/infrastructure', label: 'Infrastructure', icon: PlugZap, cat: 'econ-infrastructure', blurb: 'Electricity, water, sanitation, internet' },
  { to: '/economy/living-standards', label: 'Living Standards', icon: HeartPulse, cat: 'econ-living', blurb: 'Multidimensional poverty, literacy' },
  { to: '/economy/compare', label: 'Comparison Studio', icon: Scale, cat: null, blurb: 'States, districts and India side by side' },
] as const

function Leaders({ title, data, note }: { title: string; data: EconLeaders | null; note?: string }) {
  const navigate = useNavigate()
  if (!data) return null
  const ind = data.indicator
  return (
    <section className="panel" aria-label={title}>
      <PanelHeader eyebrow={data.period_label} title={title} description={note ?? `${data.count} states/UTs reporting${data.national ? ` · India ${fmt(data.national.value, ind)}` : ''}`} />
      <div className="grid gap-4 p-4 sm:grid-cols-2">
        {([['Highest', data.top], ['Lowest', data.bottom]] as const).map(([label, items]) => (
          <div key={label}>
            <p className="eyebrow mb-1.5">{ind.higher_is === 'worse' ? (label === 'Highest' ? 'Lowest (best)' : 'Highest') : label}</p>
            <BarList items={items.map((i) => ({ key: i.region_id, label: i.name, value: i.value }))} unit={ind.unit === '%' ? '%' : undefined} onSelect={(id) => navigate(profilePath(id))}
              max={Math.max(...data.top.map((i) => i.value), ...data.bottom.map((i) => i.value))} />
          </div>
        ))}
      </div>
    </section>
  )
}

export default function EconomyOverview() {
  const q = useEconOverview()
  const cats = useEconCategories()
  const navigate = useNavigate()
  const o = q.data
  const catCount = (id: string | null) => cats.data?.find((c) => c.id === id)?.indicator_count
  return (
    <div className="space-y-7">
      <PageHeader eyebrow="Economic Intelligence" title="India's economy, state by state"
        description="Official national accounts, labour, industry, household and poverty statistics for India, every state and UT, and every district where they are published, each with its source, period and method."
        actions={<RegionPicker className="w-full sm:w-72" placeholder="Open a state or district profile" onPick={(id) => navigate(profilePath(id))} />} />

      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}

      <section aria-label="National indicators">
        {!o ? <Skeleton className="h-32" /> : (
          <motion.ul variants={stagger} initial="initial" animate="animate" className="grid gap-px overflow-hidden rounded-[8px] border border-line bg-line sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
            {o.kpis.map((k) => (
              <motion.li variants={rise} key={k.indicator.id} className="bg-surface-1 px-4 py-4">
                <p className="truncate text-[12px] text-ink-3" title={k.indicator.name}>{k.indicator.short_name}</p>
                <p className={clsx('num mt-2 leading-none font-medium tracking-[-0.02em] whitespace-nowrap text-ink-1', fmt(k.value, k.indicator).length > 9 ? 'text-[19px]' : 'text-[24px]')}>{fmt(k.value, k.indicator)}</p>
                <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11.5px] text-ink-3">{k.period_label}<RevisionBadge revision={k.revision} /></p>
                <p className="mt-1 truncate text-[11px] text-ink-3" title={k.indicator.dataset_title ?? ''}>{k.indicator.base_year ? `Base ${k.indicator.base_year} · ` : ''}{k.indicator.value_kind_label}</p>
              </motion.li>
            ))}
          </motion.ul>
        )}
        {o && <ul className="mt-3 space-y-1 text-[12px] text-ink-3">{o.notes.map((n) => <li key={n} className="flex gap-1.5"><Info size={13} className="mt-px shrink-0" aria-hidden />{n}</li>)}</ul>}
      </section>

      <nav aria-label="Economic Intelligence sections" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {SECTIONS.map(({ to, label, icon: Icon, cat, blurb }) => (
          <Link key={to} to={to} className="group panel flex items-start gap-3 px-4 py-3.5 transition-colors hover:border-line-strong">
            <span className="grid size-8 shrink-0 place-items-center rounded-[6px] border border-line text-ink-2"><Icon size={16} aria-hidden /></span>
            <span className="min-w-0 flex-1">
              <span className="flex items-center gap-1 text-[13.5px] font-medium text-ink-1">{label}<ArrowRight size={13} className="text-ink-3 transition-transform group-hover:translate-x-0.5" aria-hidden /></span>
              <span className="block text-[12px] text-ink-3">{blurb}{cat && catCount(cat) ? ` · ${catCount(cat)} indicators` : ''}</span>
            </span>
          </Link>
        ))}
      </nav>

      <div className="grid gap-5 xl:grid-cols-2">
        {o?.per_capita ? (
          <section className="panel xl:row-span-2" aria-label="Per capita income by state">
            <PanelHeader eyebrow={o.per_capita.period_label} title="Per capita income by state / UT"
              description={<>Per capita NSDP at current prices · median <span className="num">{fmt(o.per_capita.stats.median, o.per_capita.indicator)}</span> · {o.per_capita.count} states/UTs reporting this year</>}
              action={<Link to="/economy/states?indicator=pc_nsdp_current" className="text-[12.5px] text-accent hover:underline">Map</Link>} />
            <div className="max-h-[720px] overflow-y-auto p-4">
              <BarList unit="₹" items={o.per_capita.items.map((i) => ({ key: i.region_id, label: i.name, value: i.value }))} onSelect={(id) => navigate(profilePath(id))} />
            </div>
            <p className="border-t border-line px-4 py-2 text-[11.5px] text-ink-3">Year chosen as the latest with the widest state coverage; states that report late are not mixed with other years. The API does not publish an all-India per capita NNI.</p>
          </section>
        ) : <Skeleton className="h-96" />}
        <Leaders title="Real GSDP growth" data={o?.growth ?? null} />
        <Leaders title="Unemployment rate (PLFS, usual status, 15+)" data={o?.unemployment ?? null} />
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Leaders title="Multidimensional poverty (headcount ratio)" data={o?.poverty ?? null} note="NITI Aayog, NFHS-5 (2019-21). Districts: see District Economy." />
        {o?.sectors && (
          <section className="panel" aria-label="India sector composition">
            <PanelHeader eyebrow={o.sectors.period_label} title="What India produces" description="GVA by industry, current prices, base 2011-12" />
            <div className="p-4"><SectorComposition data={o.sectors} regionName="India" /></div>
          </section>
        )}
      </div>

      {o && (
        <section className="panel" aria-labelledby="ds-h">
          <PanelHeader title={<span id="ds-h">Datasets behind this module</span>} description={<><span className="num">{o.indicator_count}</span> economic indicators · values for <span className="num">{o.coverage.state ?? 0}</span> states/UTs and <span className="num">{o.coverage.district ?? 0}</span> districts</>}
            action={<Link to="/economy/sources" className="text-[12.5px] text-accent hover:underline">Availability matrix</Link>} />
          <ul className="divide-y divide-line">
            {o.datasets.map((d) => (
              <li key={d.id} className="grid gap-1 px-4 py-2.5 text-[12.5px] md:grid-cols-[1fr_180px_150px]">
                <Link to={`/datasets/${d.id}`} className="group text-ink-1 hover:text-accent">{d.title} <ArrowUpRight size={12} className="inline text-ink-3" aria-hidden /></Link>
                <span className="text-ink-3">{d.provider.split('(')[0].split(',')[0]}</span>
                <span className="num text-ink-3"><span className="text-ink-2">{formatNumber(d.record_count)}</span> rows · {formatDateTime(d.last_ingested_at).split(',')[0]}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
