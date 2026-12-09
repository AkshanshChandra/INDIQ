import { clsx } from 'clsx'
import { ArrowRight, ArrowUpRight, AtSign, BadgeCheck, CloudRain, Database, FileSearch, Flag, GitBranch, Globe, Layers, Link2, Mail, Map as MapIcon, Radio, ShieldCheck, Users, Wind } from 'lucide-react'
import { motion, useReducedMotion } from 'motion/react'
import { useMemo } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { rise, stagger } from '@/animations/motion'
import { CREATOR } from '@/brand'
import { useDataset, useDatasets, useGeojson, useInsights, useMapValues, useOverview, useSeries, useStations } from '@/api/hooks'
import { IndiaSvgMap, type SvgMarker } from '@/components/maps/IndiaSvgMap'
import { Footer, PublicNav } from '@/components/layout/PublicNav'
import { REPO_URL } from '@/components/navigation/Sidebar'
import { AqiChip, QualityBadge } from '@/components/ui/Badges'
import { buttonClass } from '@/components/ui/Button'
import { GithubMark } from '@/components/ui/GithubMark'
import { Skeleton } from '@/components/ui/Skeleton'
import { aqiCategory } from '@/utils/colors'
import { CATEGORY_LABEL, formatCompact, formatDateTime, formatNumber, FREQUENCY_LABEL, timeAgo } from '@/utils/format'
import { regionPath, STATE_LIST } from '@/seo/paths'

function Reveal({ children, className }: { children: React.ReactNode; className?: string }) {
  const reduce = useReducedMotion()
  return (
    <motion.div className={clsx('min-w-0', className)} initial={reduce ? false : { opacity: 0, y: 16 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: '-80px' }}
      transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}>
      {children}
    </motion.div>
  )
}

function FloatingStat({ label, value, sub, className, delay = 0, icon }: { label: string; value: React.ReactNode; sub?: string; className?: string; delay?: number; icon: React.ReactNode }) {
  const reduce = useReducedMotion()
  return (
    <motion.div initial={reduce ? false : { opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.5 + delay, duration: 0.5 }}
      className={clsx('panel absolute z-10 w-[210px] px-3.5 py-3 backdrop-blur', className)} style={{ background: 'color-mix(in srgb, var(--surface-1) 88%, transparent)' }}>
      <p className="flex items-center gap-1.5 text-[11px] text-ink-3">{icon}{label}</p>
      <div className="mt-1 text-ink-1">{value}</div>
      {sub && <p className="mt-0.5 text-[11px] text-ink-3">{sub}</p>}
    </motion.div>
  )
}

function Hero() {
  const navigate = useNavigate()
  const geo = useGeojson('state')
  const aqi = useMapValues('aqi', 'state')
  const stations = useStations()
  const monsoon = useSeries('in', 'rainfall_jjas')
  const pop = useSeries('in', 'population_total')
  const overview = useOverview()

  const fills = useMemo(() => {
    const out: Record<string, string> = {}
    for (const [id, v] of Object.entries(aqi.data?.values ?? {})) {
      const c = aqiCategory(v)
      if (c) out[id] = `color-mix(in srgb, ${c.color} 58%, var(--map-land))`
    }
    return out
  }, [aqi.data])

  // Worst-reading cities right now (mean of their stations), from live CPCB data
  const cities = useMemo(() => {
    const by = new Map<string, { name: string; sum: number; n: number; lon: number; lat: number }>()
    for (const f of stations.data?.features ?? []) {
      const p = f.properties
      if (p.value === null || !p.city_region_id) continue
      const e = by.get(p.city_region_id) ?? { name: p.city, sum: 0, n: 0, lon: 0, lat: 0 }
      e.sum += p.value; e.n += 1; e.lon += f.geometry.coordinates[0]; e.lat += f.geometry.coordinates[1]
      by.set(p.city_region_id, e)
    }
    return [...by.entries()].map(([id, e]) => ({ id, name: e.name, aqi: e.sum / e.n, lon: e.lon / e.n, lat: e.lat / e.n, n: e.n })).sort((a, b) => b.aqi - a.aqi)
  }, [stations.data])

  const markers: SvgMarker[] = useMemo(() => cities.map((c, i) => ({
    id: c.id, lon: c.lon, lat: c.lat, color: aqiCategory(c.aqi)?.color ?? 'var(--text-3)', label: c.name, value: `AQI ${Math.round(c.aqi)}`, emphasis: i < 6,
  })), [cities])

  const monsoonLast = monsoon.data?.points.at(-1)
  const worst = cities[0]

  return (
    <section className="relative overflow-hidden border-b border-line">
      <div className="hairline-grid pointer-events-none absolute inset-0 [mask-image:radial-gradient(ellipse_at_70%_40%,black,transparent_70%)]" aria-hidden />
      <div className="pointer-events-none absolute -top-40 right-0 h-[520px] w-[720px] rounded-full opacity-[0.16] blur-3xl" style={{ background: 'radial-gradient(closest-side, var(--accent), transparent)' }} aria-hidden />
      <div className="relative mx-auto grid max-w-[1240px] items-center gap-10 px-5 pt-14 pb-16 lg:grid-cols-[1.02fr_1fr] lg:pt-20 lg:pb-24">
        <motion.div variants={stagger} initial="initial" animate="animate" className="min-w-0">
          <motion.p variants={rise} className="mb-5 inline-flex items-center gap-2 rounded-full border border-line bg-surface-1 px-3 py-1 text-[12px] text-ink-2">
            <span className="relative flex size-2"><span className="absolute inline-flex size-full animate-ping rounded-full bg-good opacity-50 motion-reduce:hidden" /><span className="relative size-2 rounded-full bg-good" /></span>
            {stations.data ? <>Live: <span className="num text-ink-1">{stations.data.features.length}</span> CPCB stations · {timeAgo(stations.data.latest)}</> : 'Connecting to live data…'}
          </motion.p>
          <motion.h1 variants={rise} className="max-w-[13ch] text-[44px] leading-[1.02] font-semibold tracking-[-0.035em] text-ink-1 sm:text-[56px] lg:text-[64px]">
            India, <span className="text-accent">Decoded.</span>
          </motion.h1>
          <motion.p variants={rise} className="mt-5 max-w-[48ch] text-[17px] leading-relaxed text-ink-2">
            INDIQ turns India's public data into maps you can question. Explore air quality, rainfall and population by state and district, compare regions, and trace every number back to its official source.
          </motion.p>
          <motion.div variants={rise} className="mt-8 flex flex-wrap gap-3">
            <Link to="/explore" className={buttonClass('primary', 'lg')}>Explore the Data <ArrowRight size={16} aria-hidden /></Link>
            <Link to="/datasets" className={buttonClass('secondary', 'lg')}>Explore Datasets</Link>
          </motion.div>
          <motion.dl variants={rise} className="mt-10 grid max-w-md grid-cols-3 gap-6 border-t border-line pt-5">
            <HeroFact label="Districts mapped" value="735" />
            <HeroFact label="Rainfall years" value={monsoon.data ? String(monsoon.data.points.length) : '—'} />
            <HeroFact label="Official sources" value={overview.data ? String(overview.data.sources_active) : '—'} />
          </motion.dl>
        </motion.div>

        <div className="relative mx-auto aspect-[0.92] w-full max-w-[560px]">
          {geo.data ? (
            <IndiaSvgMap geojson={geo.data} fills={fills} markers={markers} className="h-full w-full" onRegion={(id) => navigate(`/explore?region=${id}`)} />
          ) : <Skeleton className="h-full w-full opacity-40" label="Loading map" />}
          {worst && (
            <FloatingStat className="top-[6%] -left-2 sm:-left-8" icon={<Wind size={12} aria-hidden />} label="Highest city AQI right now" delay={0}
              value={<span className="flex items-center gap-2"><span className="truncate text-[15px] font-medium">{worst.name}</span><AqiChip value={worst.aqi} size="sm" /></span>}
              sub={`Mean of ${worst.n} station${worst.n > 1 ? 's' : ''} · CPCB`} />
          )}
          {monsoonLast && (
            <FloatingStat className="right-0 bottom-[22%] sm:-right-6" icon={<CloudRain size={12} aria-hidden />} label={`All-India monsoon ${new Date(monsoonLast.t).getUTCFullYear()}`} delay={0.15}
              value={<span className="num text-[20px] font-medium">{formatNumber(monsoonLast.value)} <span className="text-[12px] text-ink-3">mm</span></span>} sub="Jun–Sep · IMD 0.25° gridded" />
          )}
          {pop.data?.points[0] && (
            <FloatingStat className="bottom-[2%] left-[4%]" icon={<Users size={12} aria-hidden />} label="Population (Census 2011)" delay={0.3}
              value={<span className="num text-[20px] font-medium">{formatCompact(pop.data.points[0].value)}</span>} sub="Office of the Registrar General" />
          )}
        </div>
      </div>
    </section>
  )
}

function HeroFact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-[11.5px] text-ink-3">{label}</dt>
      <dd className="num mt-0.5 text-[22px] font-medium text-ink-1">{value}</dd>
    </div>
  )
}

function SectionHead({ eyebrow, title, children, action }: { eyebrow: string; title: string; children?: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="mb-8 flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
      <div className="max-w-2xl">
        <p className="eyebrow mb-2 text-accent">{eyebrow}</p>
        <h2 className="text-[28px] leading-tight font-semibold tracking-[-0.025em] text-ink-1 md:text-[34px]">{title}</h2>
        {children && <p className="mt-3 text-[15px] text-ink-2">{children}</p>}
      </div>
      {action}
    </div>
  )
}

const CATEGORY_ICON: Record<string, React.ReactNode> = {
  'air-quality': <Wind size={16} aria-hidden />, climate: <CloudRain size={16} aria-hidden />, demographics: <Users size={16} aria-hidden />, boundaries: <MapIcon size={16} aria-hidden />,
}

function FeaturedDatasets() {
  const { data, isLoading } = useDatasets({ status: 'integrated', sort: 'records', page_size: 4 })
  return (
    <section className="mx-auto max-w-[1240px] px-5 py-20">
      <Reveal>
        <SectionHead eyebrow="Featured datasets" title="Verified sources, ingested end to end."
          action={<Link to="/datasets" className={buttonClass('outline', 'md')}>Browse the catalogue <ArrowRight size={14} aria-hidden /></Link>}>
          Every dataset is fetched from its official publisher, validated, normalised and versioned. No numbers are typed in by hand.
        </SectionHead>
      </Reveal>
      <div className="overflow-hidden rounded-[12px] border border-line">
        {isLoading ? <div className="space-y-px">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-24 rounded-none" />)}</div> : data?.items.map((d, i) => (
          <Reveal key={d.id}>
            <Link to={`/datasets/${d.id}`} className={clsx('group grid gap-4 bg-surface-1 px-5 py-5 transition-colors hover:bg-surface-2 md:grid-cols-[auto_1fr_auto] md:items-center', i > 0 && 'border-t border-line')}>
              <span className="grid size-10 place-items-center rounded-lg border border-line bg-surface-2 text-accent">{CATEGORY_ICON[d.category] ?? <Database size={16} />}</span>
              <span className="min-w-0">
                <span className="flex flex-wrap items-center gap-2">
                  <span className="text-[15.5px] font-medium text-ink-1">{d.title}</span>
                  <QualityBadge score={d.quality_score} grade={d.quality_grade} />
                </span>
                <span className="mt-1 block text-[13.5px] text-ink-2">{d.summary}</span>
                <span className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-ink-3">
                  <span>{d.provider}</span><span>{FREQUENCY_LABEL[d.update_frequency]}</span><span>{d.license_name}</span>
                  <span className="num">{formatNumber(d.record_count)} records</span>
                </span>
              </span>
              <ArrowUpRight size={18} className="hidden text-ink-3 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-ink-1 md:block" aria-hidden />
            </Link>
          </Reveal>
        ))}
      </div>
    </section>
  )
}

const FEATURED_STATES = ['in-mh', 'in-dl', 'in-kl', 'in-rj', 'in-wb', 'in-tn', 'in-up', 'in-as']

function RegionsSection() {
  const aqi = useMapValues('aqi', 'state')
  const rain = useMapValues('rainfall_jjas', 'state')
  const geo = useGeojson('state')
  const names = useMemo(() => Object.fromEntries((geo.data?.features ?? []).map((f: GeoJSON.Feature) => [f.properties?.id, f.properties?.name])), [geo.data])
  const year = rain.data?.period ? new Date(rain.data.period).getUTCFullYear() : ''
  return (
    <section className="border-y border-line bg-surface-1/40">
      <div className="mx-auto max-w-[1240px] px-5 py-20">
        <Reveal>
          <SectionHead eyebrow="Explore India by region" title="From states to 735 districts."
            action={<Link to="/explore" className={buttonClass('outline', 'md')}>Open the map <MapIcon size={14} aria-hidden /></Link>}>
            Each region page links its indicators, history and sources. These figures come from the live database.
          </SectionHead>
        </Reveal>
        <div className="grid gap-px overflow-hidden rounded-[12px] border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
          {FEATURED_STATES.map((id) => (
            <Link key={id} to={regionPath(id)} className="group bg-surface-1 p-5 transition-colors hover:bg-surface-2">
              <p className="flex items-center justify-between text-[15px] font-medium text-ink-1">{names[id] ?? <Skeleton className="h-4 w-24" />}<ArrowUpRight size={15} className="text-ink-3 group-hover:text-ink-1" aria-hidden /></p>
              <dl className="mt-4 space-y-2.5 text-[12.5px]">
                <div className="flex items-center justify-between gap-2"><dt className="text-ink-3">AQI now</dt><dd>{aqi.data?.values[id] !== undefined ? <AqiChip value={aqi.data.values[id]} size="sm" /> : <span className="text-ink-3">no station</span>}</dd></div>
                <div className="flex items-center justify-between gap-2"><dt className="text-ink-3">Monsoon {year}</dt><dd className="num text-ink-1">{formatNumber(rain.data?.values[id])} mm</dd></div>
              </dl>
            </Link>
          ))}
        </div>
        <nav aria-label="All states and union territories" className="mt-8">
          <p className="eyebrow mb-3">All states and union territories</p>
          <ul className="flex flex-wrap gap-x-4 gap-y-2 text-[13px]">
            {STATE_LIST.map((s) => (
              <li key={s.id}><Link to={regionPath(s.id)} className="text-ink-2 hover:text-accent">{names[s.id] ?? s.slug.replace(/-/g, ' ')}</Link></li>
            ))}
            <li><Link to="/districts" className="font-medium text-accent hover:underline">All districts →</Link></li>
          </ul>
        </nav>
      </div>
    </section>
  )
}

function Categories() {
  const { data } = useOverview()
  const info: Record<string, string> = {
    'air-quality': 'Hourly AQI and pollutant sub-indices from CPCB monitoring stations.',
    climate: 'District rainfall from IMD gridded data: monthly, monsoon and annual totals.',
    demographics: 'Population, density, households, sex ratio and urbanisation from Census 2011.',
    boundaries: 'State and district polygons that power every map and aggregation.',
  }
  return (
    <section className="mx-auto max-w-[1240px] px-5 py-20">
      <Reveal><SectionHead eyebrow="Data categories" title="Start with what matters most." /></Reveal>
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        {(data?.categories ?? []).filter((c) => info[c.category]).map((c) => (
          <Reveal key={c.category}>
            <Link to={`/datasets?category=${c.category}`} className="group block h-full border-t-2 border-line pt-5 transition-colors hover:border-accent">
              <span className="text-accent">{CATEGORY_ICON[c.category]}</span>
              <p className="mt-3 text-[16px] font-medium text-ink-1">{CATEGORY_LABEL[c.category] ?? c.category}</p>
              <p className="mt-1.5 text-[13.5px] text-ink-2">{info[c.category]}</p>
              <p className="num mt-3 text-[12px] text-ink-3">{c.n} dataset{c.n > 1 ? 's' : ''} · {formatCompact(c.recs)} records</p>
            </Link>
          </Reveal>
        ))}
      </div>
    </section>
  )
}

const STEPS = [
  { icon: <Radio size={16} />, title: 'Fetch', text: 'Adapters pull from CPCB, IMD, Census and other official sources on a schedule, with retries and rate limits.' },
  { icon: <BadgeCheck size={16} />, title: 'Validate', text: 'Schema, temporal and geographic checks. Duplicates and missing values are counted, never hidden.' },
  { icon: <Layers size={16} />, title: 'Normalise', text: 'Units, periods and places are aligned to one model. Stations and grids are joined to districts in PostGIS.' },
  { icon: <FileSearch size={16} />, title: 'Publish with provenance', text: 'Each run creates a version with checksums, logs and a transparent quality score.' },
]

function HowItWorks() {
  return (
    <section className="border-y border-line bg-surface-1/40">
      <div className="mx-auto max-w-[1240px] px-5 py-20">
        <Reveal><SectionHead eyebrow="How INDIQ works" title="A pipeline you can audit." /></Reveal>
        <ol className="grid gap-px overflow-hidden rounded-[12px] border border-line bg-line md:grid-cols-4">
          {STEPS.map((s, i) => (
            <li key={s.title} className="relative bg-surface-1 p-6">
              <span className="num absolute top-5 right-5 text-[11px] text-ink-3">0{i + 1}</span>
              <span className="grid size-9 place-items-center rounded-md border border-line bg-surface-2 text-accent">{s.icon}</span>
              <p className="mt-4 text-[15px] font-medium text-ink-1">{s.title}</p>
              <p className="mt-1.5 text-[13.5px] text-ink-2">{s.text}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

function Transparency() {
  const ds = useDataset('cpcb-aqi-realtime')
  const d = ds.data
  return (
    <section className="mx-auto grid max-w-[1240px] items-center gap-12 px-5 py-20 lg:grid-cols-2">
      <Reveal>
        <p className="eyebrow mb-2 text-accent">Data transparency</p>
        <h2 className="text-[28px] leading-tight font-semibold tracking-[-0.025em] text-ink-1 md:text-[34px]">Every dataset carries a passport.</h2>
        <p className="mt-3 text-[15px] text-ink-2">Original source, licence, coverage, schema, validation results, version history and a quality score with its formula shown. The score is INDIQ's own heuristic and never an official rating.</p>
        <ul className="mt-6 space-y-2.5 text-[14px] text-ink-2">
          {['Checksummed raw files kept for every version', 'Missing and rejected rows reported, with reasons', 'Geographic substitutions explained in place'].map((t) => (
            <li key={t} className="flex gap-2.5"><ShieldCheck size={16} className="mt-0.5 shrink-0 text-accent" aria-hidden />{t}</li>
          ))}
        </ul>
      </Reveal>
      <Reveal>
        <div className="panel overflow-hidden">
          <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
            <div>
              <p className="eyebrow">Dataset Passport</p>
              <p className="mt-0.5 text-[14px] font-medium text-ink-1">{d?.title ?? <Skeleton className="h-4 w-60" />}</p>
            </div>
            {d && <QualityBadge score={d.quality?.score} grade={d.quality?.grade} />}
          </div>
          <dl className="grid grid-cols-2 gap-px bg-line text-[12.5px]">
            {[
              ['Provider', d?.provider], ['Licence', d?.license_name], ['Update frequency', d && FREQUENCY_LABEL[d.update_frequency]],
              ['Last ingested', d && formatDateTime(d.last_ingested_at)], ['Records', d && formatNumber(d.record_count)], ['Format', d?.source_format],
            ].map(([k, v]) => (
              <div key={k} className="bg-surface-1 px-5 py-3"><dt className="text-ink-3">{k}</dt><dd className="mt-0.5 truncate text-ink-1">{v ?? '—'}</dd></div>
            ))}
          </dl>
          <div className="space-y-2.5 border-t border-line px-5 py-4">
            {d?.quality?.components.map((c) => (
              <div key={c.key} className="grid grid-cols-[120px_1fr_44px] items-center gap-3 text-[12px]">
                <span className="text-ink-2">{c.label}</span>
                <span className="h-1.5 rounded-full bg-surface-2"><span className="block h-full rounded-full bg-accent" style={{ width: `${c.value}%` }} /></span>
                <span className="num text-right text-ink-1">{c.value.toFixed(0)}</span>
              </div>
            ))}
          </div>
          <Link to="/datasets/cpcb-aqi-realtime" className="flex items-center justify-between border-t border-line px-5 py-3 text-[13px] text-accent hover:bg-surface-2">Open full passport <ArrowRight size={14} aria-hidden /></Link>
        </div>
      </Reveal>
    </section>
  )
}

function DeveloperSection() {
  const insights = useInsights({ page_size: 1, kind: 'ranking' })
  const sample = `curl "${location.origin}/api/v1/compare?regions=in-mh-city-mumbai,in-mh-city-pune&indicators=aqi,rainfall_annual"`
  return (
    <section className="border-y border-line bg-surface-1/40">
      <div className="mx-auto grid max-w-[1240px] items-center gap-12 px-5 py-20 lg:grid-cols-[1fr_1.15fr]">
        <Reveal>
          <p className="eyebrow mb-2 text-accent">Developer API</p>
          <h2 className="text-[28px] leading-tight font-semibold tracking-[-0.025em] text-ink-1 md:text-[34px]">The same data, as a versioned REST API.</h2>
          <p className="mt-3 text-[15px] text-ink-2">Regions, datasets, records, comparisons and insights, with pagination, filtering and CSV/JSON export. Reading public data needs no key.</p>
          <div className="mt-6 flex flex-wrap gap-3">
            <Link to="/developers" className={buttonClass('primary', 'md')}>API reference</Link>
            <a href="/api/docs" className={buttonClass('secondary', 'md')}>OpenAPI explorer <ArrowUpRight size={14} aria-hidden /></a>
          </div>
        </Reveal>
        <Reveal>
          <div className="panel overflow-hidden font-mono text-[12.5px]">
            <div className="flex items-center gap-1.5 border-b border-line px-4 py-2.5">
              {[0, 1, 2].map((i) => <span key={i} className="size-2.5 rounded-full bg-surface-3" />)}
              <span className="ml-2 text-[11.5px] text-ink-3">terminal</span>
            </div>
            <pre className="overflow-x-auto p-4 leading-relaxed text-ink-2"><span className="text-accent">$</span> {sample}{'\n\n'}<span className="text-ink-3">{`// Each series says which region it really used:`}</span>{'\n'}{`"note": "Annual rainfall for Mumbai uses Mumbai Suburban\n         district, which contains most of its stations."`}{'\n\n'}<span className="text-ink-3">{`// GET /api/v1/insights?kind=ranking`}</span>{'\n'}{insights.data?.items[0] ? `"title": "${insights.data.items[0].title}"` : '…'}</pre>
          </div>
        </Reveal>
      </div>
    </section>
  )
}

const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase()

/** Who builds INDIQ, with only the links that have been filled in (src/brand.ts). */
function Creator() {
  const { name, photo, role, bio, email, links } = CREATOR
  const items = [
    links.github && { href: links.github, label: 'GitHub', icon: <GithubMark className="size-4" /> },
    links.linkedin && { href: links.linkedin, label: 'LinkedIn', icon: <Link2 size={16} aria-hidden /> },
    links.x && { href: links.x, label: 'X', icon: <AtSign size={16} aria-hidden /> },
    links.website && { href: links.website, label: 'Website', icon: <Globe size={16} aria-hidden /> },
    email && { href: `mailto:${email}`, label: email, icon: <Mail size={16} aria-hidden /> },
  ].filter(Boolean) as { href: string; label: string; icon: React.ReactNode }[]
  return (
    <section aria-labelledby="creator-h" className="mx-auto max-w-[1240px] px-5 pb-20">
      <Reveal>
        <div className="grid gap-6 rounded-[14px] border border-line bg-surface-1 px-6 py-8 md:grid-cols-[auto_1fr_auto] md:items-center md:px-10">
          {photo ? (
            <img src={photo} alt={`Portrait of ${name}`} width={112} height={112} loading="lazy" decoding="async"
              className="size-24 rounded-full border border-line object-cover ring-4 ring-accent/10 md:size-28" />
          ) : (
            <div className="grid size-16 place-items-center rounded-full border border-accent/40 bg-accent-soft text-[20px] font-semibold tracking-[-0.02em] text-accent" aria-hidden>
              {initials(name)}
            </div>
          )}
          <div className="min-w-0">
            <p className="eyebrow mb-1 text-accent">Built by</p>
            <h2 id="creator-h" className="text-[22px] leading-tight font-semibold tracking-[-0.02em] text-ink-1">{name}</h2>
            {role && <p className="mt-0.5 text-[13.5px] text-ink-3">{role}</p>}
            <p className="mt-2 max-w-2xl text-[14.5px] text-ink-2">
              {bio || `INDIQ is designed and built by ${name}. Questions, corrections or ideas about the data are welcome: report a wrong number and it will be checked against the source.`}
            </p>
          </div>
          <div className="flex flex-wrap gap-2 md:justify-end">
            {items.map((it) => (
              <a key={it.href} href={it.href} target={it.href.startsWith('mailto:') ? undefined : '_blank'} rel="noreferrer me" className={buttonClass('secondary', 'md')}>
                {it.icon}{it.label}
              </a>
            ))}
            <a href={`${REPO_URL}/issues/new`} target="_blank" rel="noreferrer" className={buttonClass('outline', 'md')}><Flag size={16} aria-hidden /> Report a data issue</a>
          </div>
        </div>
      </Reveal>
    </section>
  )
}

function OpenSource() {
  return (
    <section className="mx-auto max-w-[1240px] px-5 py-20">
      <Reveal>
        <div className="relative overflow-hidden rounded-[14px] border border-line bg-surface-1 px-6 py-12 md:px-12">
          <div className="hairline-grid pointer-events-none absolute inset-0 opacity-60 [mask-image:linear-gradient(to_left,black,transparent_60%)]" aria-hidden />
          <div className="relative max-w-xl">
            <p className="eyebrow mb-2 text-accent">Open source</p>
            <h2 className="text-[28px] leading-tight font-semibold tracking-[-0.025em] text-ink-1 md:text-[34px]">Help make India's data easier to use.</h2>
            <p className="mt-3 text-[15px] text-ink-2">Add a source adapter, improve a map, or check our methods. Adapters share one small interface, so a new source is often a single file plus tests.</p>
            <div className="mt-7 flex flex-wrap gap-3">
              <a href={REPO_URL} target="_blank" rel="noreferrer" className={buttonClass('primary', 'lg')}><GithubMark className="size-4" /> Star on GitHub</a>
              <a href={`${REPO_URL}/blob/main/CONTRIBUTING.md`} target="_blank" rel="noreferrer" className={buttonClass('secondary', 'lg')}><GitBranch size={16} aria-hidden /> Contributing guide</a>
            </div>
          </div>
        </div>
      </Reveal>
    </section>
  )
}

export default function Landing() {
  return (
    <div className="min-h-dvh">
      <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[60] focus:rounded-md focus:bg-accent focus:px-3 focus:py-2 focus:text-accent-ink">Skip to content</a>
      <PublicNav />
      <main id="content">
        <Hero />
        <div className="border-b border-line">
          <p className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-x-8 gap-y-2 px-5 py-5 text-[12.5px] text-ink-3">
            <span className="eyebrow">Sources</span>
            {['Ministry of Statistics and Programme Implementation', 'NITI Aayog', 'Central Pollution Control Board', 'India Meteorological Department', 'Census of India', 'geoBoundaries'].map((s) => <span key={s}>{s}</span>)}
          </p>
        </div>
        <FeaturedDatasets />
        <RegionsSection />
        <Categories />
        <HowItWorks />
        <Transparency />
        <DeveloperSection />
        <OpenSource />
        <Creator />
      </main>
      <Footer />
    </div>
  )
}
