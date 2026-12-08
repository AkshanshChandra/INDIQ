import { ArrowUpRight, CalendarRange, Database, GitCompareArrows, Map as MapIcon, MapPin, Radio, X } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useMemo, useRef } from 'react'
import { Link, useParams } from 'react-router-dom'

import { rise, stagger } from '@/animations/motion'
import { useBoundary, useRegion, useRegionChildren, useRegionDatasets, useRegionIndicators } from '@/api/hooks'
import { TrendChart } from '@/components/datasets/RegionPanel'
import { IndiaMap, type IndiaMapHandle } from '@/components/maps/IndiaMap'
import { AqiChip } from '@/components/ui/Badges'
import { Badge } from '@/components/ui/Badge'
import { buttonClass } from '@/components/ui/Button'
import { KeyValue, PageHeader, PanelHeader } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import { useFilters } from '@/contexts/FiltersContext'
import { useRecentRegions } from '@/hooks/useLocalStorage'
import { CATEGORY_LABEL, formatNumber, formatPeriod, formatValue, LEVEL_LABEL } from '@/utils/format'

const LOCATOR_LAYERS = new Set(['base', 'states', 'labels'])

/** Everything CivicPulse holds for one region: latest values, history (within the global date range), sub-regions and sources. */
export default function RegionDashboard() {
  const { id = '' } = useParams()
  const region = useRegion(id)
  const indicators = useRegionIndicators(id)
  const datasets = useRegionDatasets(id)
  const r = region.data
  const boundary = useBoundary(r?.has_boundary ? id : null)
  const children = useRegionChildren(r?.level === 'state' ? id : null, 'district')
  const { range, setRange, setRegion } = useFilters()
  const { push } = useRecentRegions()
  const mapRef = useRef<IndiaMapHandle>(null)

  useEffect(() => {
    if (!r) return
    setRegion({ id: r.id, name: r.name, level: r.level })
    push({ id: r.id, name: r.name, level: r.level })
    document.title = `${r.name} · CivicPulse`
  }, [r, setRegion, push])
  useEffect(() => {
    if (boundary.data) setTimeout(() => mapRef.current?.fitBbox(boundary.data!.bbox, { maxZoom: 8 }), 300)
    else if (r && !r.has_boundary && r.lon && r.lat) setTimeout(() => mapRef.current?.flyToPoint(r.lon!, r.lat!, 8), 300)
  }, [boundary.data, r])

  const grouped = useMemo(() => {
    const g = new Map<string, NonNullable<typeof indicators.data>>()
    for (const it of indicators.data ?? []) g.set(it.dataset_title, [...(g.get(it.dataset_title) ?? []), it])
    return [...g.entries()]
  }, [indicators.data])

  if (region.isError) return <ErrorState error={region.error} onRetry={() => region.refetch()} />
  const hasRange = !!(range.from || range.to)

  return (
    <div className="space-y-6">
      <nav aria-label="Breadcrumb" className="text-[12.5px] text-ink-3">
        <Link to="/explore" className="hover:text-ink-1">India</Link>
        {r?.state && r.state.id !== r.id && <> / <Link to={`/regions/${r.state.id}`} className="hover:text-ink-1">{r.state.name}</Link></>}
        {r?.parent && r.parent.level === 'district' && <> / <Link to={`/regions/${r.parent.id}`} className="hover:text-ink-1">{r.parent.name}</Link></>}
        {r && <> / <span className="text-ink-2">{r.name}</span></>}
      </nav>

      {region.isLoading || !r ? <Skeleton className="h-20" /> : (
        <PageHeader title={r.name}
          eyebrow={<span className="flex flex-wrap items-center gap-2"><Badge tone="accent" icon={<MapPin size={11} aria-hidden />}>{LEVEL_LABEL[r.level] ?? r.level}</Badge>
            {r.station_count > 0 && <Badge icon={<Radio size={11} aria-hidden />}><span className="num">{r.station_count}</span> monitoring stations</Badge>}</span>}
          description={<>{[r.parent && r.parent.level !== 'country' ? r.parent.name : null, 'India'].filter(Boolean).join(', ')}{r.area_km2 ? <> · <span className="num">{formatNumber(r.area_km2)}</span> km²</> : null}</>}
          actions={<>
            <Link to={`/explore?region=${r.id}`} className={buttonClass('primary', 'md')}><MapIcon size={15} aria-hidden /> View on map</Link>
            <Link to={`/compare?regions=${r.id}`} className={buttonClass('secondary', 'md')}><GitCompareArrows size={15} aria-hidden /> Compare</Link>
          </>} />
      )}

      {hasRange && (
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-line bg-surface-1 px-3 py-2 text-[12.5px] text-ink-2">
          <CalendarRange size={14} className="text-accent" aria-hidden />
          Charts limited to <span className="num text-ink-1">{range.from ? formatPeriod(range.from, 'month') : 'the first period'}</span> – <span className="num text-ink-1">{range.to ? formatPeriod(range.to, 'month') : 'latest'}</span> (set on the map)
          <button onClick={() => setRange({ from: null, to: null })} className="ml-auto flex items-center gap-1 text-accent hover:underline"><X size={13} aria-hidden /> Show all time</button>
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
        <div className="space-y-5">
          {/* Latest values */}
          <section aria-labelledby="latest-h" className="panel">
            <PanelHeader title={<span id="latest-h">Latest values</span>} description="Most recent stored observation of each indicator" />
            {indicators.isLoading ? <div className="grid gap-3 p-4 sm:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-16" />)}</div>
              : indicators.isError ? <ErrorState error={indicators.error} className="m-4" onRetry={() => indicators.refetch()} />
                : !indicators.data?.length ? <EmptyState title="No indicator values stored" className="m-4">CivicPulse has no observations for this region yet.</EmptyState>
                  : (
                    <motion.ul variants={stagger} initial="initial" animate="animate" className="grid gap-px bg-line sm:grid-cols-2 xl:grid-cols-3">
                      {indicators.data.map((it) => (
                        <motion.li variants={rise} key={it.indicator.id} className="bg-surface-1 px-4 py-3">
                          <p className="truncate text-[12.5px] text-ink-3">{it.indicator.short_name}</p>
                          <div className="mt-1">{it.indicator.id === 'aqi' ? <AqiChip value={it.latest_value} /> : <span className="num text-[20px] font-medium tracking-[-0.02em] text-ink-1">{formatValue(it.latest_value, it.indicator.unit)}</span>}</div>
                          <p className="mt-0.5 truncate text-[11.5px] text-ink-3">{formatPeriod(it.latest_period, it.granularity)}{it.resolved_region_id !== id ? ' · from containing district' : ''}</p>
                        </motion.li>
                      ))}
                    </motion.ul>
                  )}
          </section>

          {/* History */}
          {grouped.map(([title, items]) => (
            <section key={title} aria-label={`${title} history`} className="space-y-3">
              <h2 className="eyebrow">{title}</h2>
              <div className="grid gap-4 xl:grid-cols-2">
                {items.map((it) => <TrendChart key={it.indicator.id} regionId={id} indicator={it.indicator} range={range} height={220} />)}
              </div>
            </section>
          ))}
        </div>

        <aside className="space-y-5">
          <section className="panel overflow-hidden" aria-label="Location">
            <div className="relative h-[260px]">
              <IndiaMap ref={mapRef} className="absolute inset-0" level="state" layers={LOCATOR_LAYERS} colors={null} selectedId={id} selectedBoundary={boundary.data}
                ariaLabel={r ? `Locator map of ${r.name}` : 'Locator map'} />
            </div>
          </section>

          {r && (
            <section className="panel" aria-labelledby="id-h">
              <PanelHeader title={<span id="id-h">Identification</span>} />
              <dl className="px-4 py-1">
                <KeyValue label="Region ID" mono>{r.id}</KeyValue>
                <KeyValue label="Level">{LEVEL_LABEL[r.level] ?? r.level}</KeyValue>
                {r.iso_code && <KeyValue label="ISO 3166-2" mono>{r.iso_code}</KeyValue>}
                {r.census_2011_code && <KeyValue label="Census 2011 code" mono>{r.census_2011_code}</KeyValue>}
                {r.name_variants.length > 1 && <KeyValue label="Also known as">{r.name_variants.filter((n) => n !== r.name).join(', ')}</KeyValue>}
                {boundary.data && <KeyValue label="Boundary">{boundary.data.properties.provenance.attribution}</KeyValue>}
              </dl>
            </section>
          )}

          {children.data && children.data.length > 0 && (
            <section className="panel" aria-labelledby="child-h">
              <PanelHeader title={<span id="child-h">Districts</span>} description={<><span className="num">{children.data.length}</span> with stored boundaries or records</>} />
              <ul className="max-h-[320px] overflow-y-auto py-1">
                {children.data.map((c) => (
                  <li key={c.id}><Link to={`/regions/${c.id}`} className="flex items-center justify-between px-4 py-1.5 text-[13px] text-ink-2 hover:bg-surface-2 hover:text-ink-1">{c.name}<ArrowUpRight size={13} className="text-ink-3" aria-hidden /></Link></li>
                ))}
              </ul>
            </section>
          )}

          <section className="panel" aria-labelledby="src-h">
            <PanelHeader title={<span id="src-h">Datasets & provenance</span>} />
            {datasets.isLoading ? <Skeleton className="m-4 h-16" /> : (
              <ul className="space-y-1.5 p-3">
                {datasets.data?.map((d) => (
                  <li key={d.id}>
                    <Link to={`/datasets/${d.id}`} className="group flex items-start gap-2.5 rounded-md border border-line px-3 py-2 hover:border-line-strong hover:bg-surface-2">
                      <Database size={14} className="mt-0.5 shrink-0 text-ink-3" aria-hidden />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-[12.5px] text-ink-1">{d.title}</span>
                        <span className="block truncate text-[11.5px] text-ink-3">{CATEGORY_LABEL[d.category] ?? d.category} · {d.provider} · {d.license_name}</span>
                      </span>
                      <ArrowUpRight size={13} className="mt-0.5 text-ink-3 group-hover:text-ink-1" aria-hidden />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </aside>
      </div>
    </div>
  )
}
