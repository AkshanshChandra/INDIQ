import { clsx } from 'clsx'
import { ArrowUpRight, ChevronDown, GitCompareArrows, Info, Map as MapIcon, MapPin, Slash, TriangleAlert } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { rise, stagger } from '@/animations/motion'
import { useBoundary, useEconProfile, useEconSectors } from '@/api/hooks'
import { ChartFrame } from '@/components/charts/ChartFrame'
import { TimeSeriesChart, type TSSeries } from '@/components/charts/TimeSeriesChart'
import { fmt, LEVEL_NAME, profilePath, unitLabel } from '@/components/economy/econ'
import { MetricCard } from '@/components/economy/MetricCard'
import { ProvenancePanel } from '@/components/economy/ProvenancePanel'
import { RegionPicker } from '@/components/economy/RegionPicker'
import { SectorComposition } from '@/components/economy/SectorComposition'
import { RevisionBadge, ValueKindBadge } from '@/components/economy/ValueKind'
import { IndiaMap, type IndiaMapHandle } from '@/components/maps/IndiaMap'
import { Badge } from '@/components/ui/Badge'
import { buttonClass } from '@/components/ui/Button'
import { PageHeader, PanelHeader } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import { useRecentRegions } from '@/hooks/useLocalStorage'
import type { EconProfile, ProfileCard } from '@/types/api'
import { formatNumber } from '@/utils/format'

const LOCATOR = new Set(['base', 'states', 'labels'])
const HEADLINE_COLS: Record<number, string> = { 1: 'xl:grid-cols-1', 2: 'xl:grid-cols-2', 3: 'xl:grid-cols-3', 4: 'xl:grid-cols-4', 5: 'xl:grid-cols-5' }

/** History of one indicator for this region, with its state and India drawn on the same axis (same indicator, same unit). */
function TrendPanel({ card, profile }: { card: ProfileCard; profile: EconProfile }) {
  const ind = card.indicator
  const series: TSSeries[] = [{ key: 'self', label: profile.region.name, colorIndex: 0, points: (card.series ?? []).map((p) => ({ t: p.label, value: p.value })) }]
  const pts = card.series ?? []
  return (
    <div className="space-y-3">
      {pts.length >= 2 ? (
        <ChartFrame title={ind.name} subtitle={`${pts[0].label} – ${pts[pts.length - 1].label} · ${unitLabel(ind)}`} height={240}
          data={pts.map((p) => ({ period: p.label, value: p.value, unit: ind.unit, revision: p.revision ?? '' }))}
          footer={<>Source: {ind.provider}. {ind.value_kind_label}.{card.parent ? ' State reference shown for the same period only.' : ''}</>}>
          <TimeSeriesChart unit={ind.unit} granularity="label" series={series}
            reference={card.national ? { value: card.national.value, label: `India ${fmt(card.national.value, ind)} (${card.national.period_label})` } : undefined} />
        </ChartFrame>
      ) : (
        <div className="panel px-4 py-3 text-[12.5px] text-ink-2">
          <p className="font-medium text-ink-1">{ind.name}</p>
          <p className="mt-1">One observation: <span className="num text-ink-1">{fmt(card.value, ind)}</span> ({card.period_label}). No trend to plot.</p>
          {card.parent && <p className="mt-1 text-ink-3">State, same period: <span className="num text-ink-2">{fmt(card.parent.value, ind)}</span></p>}
          {card.national && <p className="text-ink-3">India, same period: <span className="num text-ink-2">{fmt(card.national.value, ind)}</span></p>}
        </div>
      )}
      {(card.notes ?? []).map((n) => <p key={n} className="flex gap-1.5 rounded-md bg-warning/10 px-2.5 py-2 text-[11.5px] text-ink-2"><TriangleAlert size={13} className="mt-px shrink-0 text-warning" aria-hidden />{n}</p>)}
      <ProvenancePanel indicatorId={ind.id} compact />
    </div>
  )
}

function CategorySection({ cat, profile, selected, onSelect }: { cat: EconProfile['categories'][number]; profile: EconProfile; selected: string | null; onSelect: (id: string) => void }) {
  const [showMissing, setShowMissing] = useState(false)
  const available = cat.cards.filter((c) => c.status === 'available')
  const missing = cat.cards.filter((c) => c.status !== 'available')
  const level = profile.region.level === 'former_state' ? 'state' : profile.region.level
  const active = available.find((c) => c.indicator.id === selected)
  return (
    <section aria-labelledby={`cat-${cat.id}`} className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 id={`cat-${cat.id}`} className="text-[15px] font-semibold tracking-[-0.01em] text-ink-1">{cat.name}</h2>
          <p className="text-[12.5px] text-ink-3">{cat.description}</p>
        </div>
        <p className="text-[12px] text-ink-3"><span className="num text-ink-2">{available.length}</span> available · <span className="num">{missing.length}</span> not published at this level</p>
      </div>
      {available.length > 0 && (
        <motion.ul variants={stagger} initial="initial" animate="animate" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {available.map((c) => (
            <motion.li variants={rise} key={c.indicator.id}>
              <MetricCard card={c} regionLevel={level} selected={selected === c.indicator.id} onSelect={() => onSelect(c.indicator.id)} />
            </motion.li>
          ))}
        </motion.ul>
      )}
      {active && <TrendPanel card={active} profile={profile} />}
      {missing.length > 0 && (
        <div className="rounded-lg border border-dashed border-line">
          <button type="button" onClick={() => setShowMissing((v) => !v)} aria-expanded={showMissing}
            className="flex w-full items-center gap-2 px-3.5 py-2.5 text-left text-[12.5px] text-ink-2 hover:text-ink-1">
            <Slash size={13} className="text-ink-3" aria-hidden />
            {missing.length} indicator{missing.length === 1 ? '' : 's'} not available for this {LEVEL_NAME[level] ? (level === 'country' ? 'country' : level) : 'region'}
            <ChevronDown size={14} className={clsx('ml-auto transition-transform', showMissing && 'rotate-180')} aria-hidden />
          </button>
          {showMissing && (
            <ul className="grid gap-3 border-t border-dashed border-line p-3 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
              {missing.map((c) => <li key={c.indicator.id}><MetricCard card={c} regionLevel={level} /></li>)}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}

export default function EconomicProfile({ regionId }: { regionId?: string }) {
  const params = useParams()
  const id = regionId ?? params.id ?? 'in'
  const q = useEconProfile(id)
  const p = q.data
  const isDistrict = p?.region.level === 'district'
  const sectors = useEconSectors(id, null, !!p && !isDistrict)
  const boundary = useBoundary(p && p.region.level !== 'country' ? id : null)
  const mapRef = useRef<IndiaMapHandle>(null)
  const { push } = useRecentRegions()
  const navigate = useNavigate()
  // The selected card belongs to one region; navigating to another region clears it without an effect.
  const [pick, setPick] = useState<{ region: string; indicator: string } | null>(null)
  const selected = pick?.region === id ? pick.indicator : null

  useEffect(() => {
    if (!p) return
    if (p.region.id !== 'in') push({ id: p.region.id, name: p.region.name, level: p.region.level })
  }, [p, push])
  useEffect(() => { if (boundary.data) setTimeout(() => mapRef.current?.fitBbox(boundary.data!.bbox, { maxZoom: 7.5 }), 250) }, [boundary.data])

  const compareHref = useMemo(() => {
    if (!p) return '/economy/compare'
    const regions = [p.region.id, isDistrict ? p.region.state_id : null, p.region.id !== 'in' ? 'in' : null].filter(Boolean)
    const ind = p.headline[0]?.indicator.id
    return `/economy/compare?regions=${regions.join(',')}${ind ? `&indicators=${ind}` : ''}`
  }, [p, isDistrict])

  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  if (q.isLoading || !p) return <div className="space-y-4"><Skeleton className="h-24" /><div className="grid gap-3 sm:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-32" />)}</div></div>
  const level = p.region.level
  return (
    <div className="space-y-7">
      <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-1 text-[12.5px] text-ink-3">
        <Link to="/economy" className="hover:text-ink-1">Economic Intelligence</Link>
        {p.breadcrumbs.map((b, i) => (
          <span key={b.id} className="flex items-center gap-1">/{i === p.breadcrumbs.length - 1 ? <span className="text-ink-2">{b.name}</span> : <Link to={profilePath(b.id)} className="hover:text-ink-1">{b.name}</Link>}</span>
        ))}
      </nav>

      <PageHeader title={level === 'country' ? 'India' : p.region.name}
        eyebrow={<span className="flex flex-wrap items-center gap-2"><Badge tone="accent" icon={<MapPin size={11} aria-hidden />}>{level === 'country' ? 'Country' : level === 'state' ? 'State / UT' : level === 'district' ? 'District' : 'Former state (2011)'}</Badge>
          {p.region.area_km2 && <Badge><span className="num">{formatNumber(p.region.area_km2)}</span> km²</Badge>}</span>}
        description={isDistrict ? `District of ${p.region.state_name}. Only indicators officially published for districts are shown with values; state and national figures appear as references, never in place of district data.`
          : level === 'state' ? 'Economic profile from official state-level statistics. Select any indicator card for its history, rank and source.'
            : level === 'former_state' ? 'Former state (before the 2019 reorganisation). Figures filed here describe Jammu and Kashmir including Ladakh.'
              : 'National economic profile.'}
        actions={<>
          <RegionPicker className="w-full sm:w-56" placeholder="Go to a state or district" onPick={(rid) => navigate(profilePath(rid))} />
          <Link to={compareHref} className={buttonClass('primary', 'md')}><GitCompareArrows size={15} aria-hidden /> Compare</Link>
          {level !== 'country' && <Link to={`/explore?region=${p.region.id}`} className={buttonClass('secondary', 'md')}><MapIcon size={15} aria-hidden /> Map</Link>}
        </>} />

      {p.headline.length > 0 && (
        <section aria-label="Headline indicators">
          <motion.ul variants={stagger} initial="initial" animate="animate" className={clsx('grid gap-px overflow-hidden rounded-[8px] border border-line bg-line sm:grid-cols-2 lg:grid-cols-3', HEADLINE_COLS[p.headline.length] ?? 'xl:grid-cols-6')}>
            {p.headline.map((c) => (
              <motion.li variants={rise} key={c.indicator.id} className="bg-surface-1 px-4 py-3.5">
                <p className="truncate text-[12px] text-ink-3" title={c.indicator.name}>{c.indicator.short_name}</p>
                <p className={clsx('num mt-1.5 leading-none font-medium tracking-[-0.02em] whitespace-nowrap text-ink-1', fmt(c.value, c.indicator).length > 9 ? 'text-[18px]' : 'text-[22px]')}>{fmt(c.value, c.indicator)}</p>
                <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-[11.5px] text-ink-3">{c.period_label}<RevisionBadge revision={c.revision} /></p>
                {c.rank && <p className="mt-1 text-[11.5px] text-ink-3"><span className="num text-ink-2">#{c.rank.rank}</span> of {c.rank.of} {c.rank.scope}</p>}
              </motion.li>
            ))}
          </motion.ul>
        </section>
      )}

      {p.district_note && (
        <div className="flex gap-2.5 rounded-lg border border-line bg-surface-1 px-4 py-3 text-[12.5px] text-ink-2">
          <Info size={15} className="mt-0.5 shrink-0 text-accent" aria-hidden />
          <p><span className="font-medium text-ink-1">{p.district_note.title}. </span>{p.district_note.detail}{' '}
            {p.district_note.source_url && <a href={p.district_note.source_url} target="_blank" rel="noreferrer" className="text-accent hover:underline">MoSPI DDP guideline</a>}</p>
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-9">
          {!isDistrict && level !== 'former_state' && (
            <section aria-labelledby="sectors-h" className="panel">
              <PanelHeader title={<span id="sectors-h">Sector composition</span>} description="Gross value added by industry, current prices (MoSPI National Accounts, base 2011-12)"
                action={sectors.data?.period_label ? <ValueKindBadge indicator={{ value_kind: 'derived', value_kind_label: 'Shares derived by INDIQ' }} /> : undefined} />
              <div className="p-4">{sectors.isLoading ? <Skeleton className="h-40" /> : sectors.data ? <SectorComposition data={sectors.data} regionName={p.region.name} /> : null}</div>
            </section>
          )}
          {p.categories.filter((c) => c.cards.length > 0).map((cat) => (
            <CategorySection key={cat.id} cat={cat} profile={p} selected={selected} onSelect={(iid) => setPick(selected === iid ? null : { region: id, indicator: iid })} />
          ))}
        </div>

        <aside className="space-y-5">
          {level !== 'country' && (
            <section className="panel overflow-hidden" aria-label="Location">
              <div className="relative h-[240px]">
                <IndiaMap ref={mapRef} className="absolute inset-0" level={isDistrict ? 'district' : 'state'} layers={LOCATOR} colors={null} selectedId={id} selectedBoundary={boundary.data}
                  ariaLabel={`Locator map of ${p.region.name}`} />
              </div>
            </section>
          )}
          {isDistrict && p.region.state_id && (
            <Link to={profilePath(p.region.state_id)} className="panel flex items-center justify-between px-4 py-3 text-[13px] text-ink-1 hover:border-line-strong">
              <span><span className="block text-[11.5px] text-ink-3">Up to state</span>{p.region.state_name} economy</span><ArrowUpRight size={15} className="text-ink-3" aria-hidden />
            </Link>
          )}
          {p.children.length > 0 && (
            <section className="panel" aria-labelledby="dist-h">
              <PanelHeader title={<span id="dist-h">Districts</span>} description={<><span className="num">{p.children.length}</span> districts · drill down for district indicators</>} />
              <ul className="max-h-[420px] overflow-y-auto py-1">
                {p.children.map((c) => (
                  <li key={c.id}><Link to={profilePath(c.id)} className="flex items-center justify-between px-4 py-1.5 text-[13px] text-ink-2 hover:bg-surface-2 hover:text-ink-1">{c.name}<ArrowUpRight size={13} className="text-ink-3" aria-hidden /></Link></li>
                ))}
              </ul>
            </section>
          )}
          <section className="panel px-4 py-3 text-[12px] text-ink-3" aria-label="How to read this page">
            <p className="mb-1.5 font-medium text-ink-2">How to read this page</p>
            <ul className="list-disc space-y-1 pl-4">
              <li>Each value shows its reporting period and, for national accounts, its revision stage (advance and provisional estimates are revised).</li>
              <li>Ranks compare the same period only; rank 1 is the best value where “higher is better/worse” is defined, otherwise the highest.</li>
              <li>State estimates use base year 2011-12; India's headline GDP uses base 2022-23. They are never mixed on one chart.</li>
            </ul>
          </section>
        </aside>
      </div>
    </div>
  )
}
