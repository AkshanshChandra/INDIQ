import { ExternalLink, KeyRound, Search, SlidersHorizontal, X } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import { useDatasets, useFacets, useRegions, useSources } from '@/api/hooks'
import { DatasetRow } from '@/components/datasets/DatasetRow'
import { FacetGroup } from '@/components/filters/FacetGroup'
import { Badge } from '@/components/ui/Badge'
import { StatusDot } from '@/components/ui/Badges'
import { Button } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/Section'
import { SkeletonRows } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import { Tabs } from '@/components/ui/Tabs'
import { useDebounced } from '@/hooks/useDebounced'
import { CATEGORY_LABEL, FREQUENCY_LABEL } from '@/utils/format'

const STATUS_LABEL = { integrated: 'Integrated', catalogued: 'Catalogued only', needs_credentials: 'Needs API key', planned: 'Planned' }
const MULTI = ['category', 'source', 'format', 'frequency'] as const

function SourcesTab() {
  const { data, isLoading, isError, error, refetch } = useSources()
  if (isError) return <ErrorState error={error} onRetry={() => refetch()} />
  return (
    <div className="panel overflow-hidden">
      {isLoading ? <SkeletonRows rows={5} className="p-4" /> : data?.map((s) => (
        <div key={s.id} className="grid gap-3 border-b border-line px-5 py-4 last:border-0 md:grid-cols-[1fr_auto]">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-[14.5px] font-medium text-ink-1">{s.name}</h3>
              <Badge tone={s.status === 'active' ? 'good' : 'warning'} icon={<StatusDot status={s.status} />}>{s.status === 'needs_credentials' ? 'Needs credentials' : s.status}</Badge>
              <Badge>{s.access_method}</Badge>
              {s.requires_credentials && <Badge icon={<KeyRound size={11} aria-hidden />}>API key</Badge>}
            </div>
            <p className="mt-1 text-[13px] text-ink-2">{s.provider}</p>
            {s.terms_notes && <p className="mt-1 text-[12px] text-ink-3">{s.terms_notes}</p>}
            {s.status_detail && <p className="mt-1.5 rounded-md bg-warning/10 px-2.5 py-1.5 text-[12px] text-ink-1">{s.status_detail}</p>}
          </div>
          <a href={s.homepage_url} target="_blank" rel="noreferrer" className="inline-flex h-8 items-center gap-1.5 self-start text-[12.5px] text-accent hover:underline">Source website <ExternalLink size={12} aria-hidden /></a>
        </div>
      ))}
    </div>
  )
}

export default function Datasets() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'sources' ? 'sources' : 'catalogue'
  const [q, setQ] = useState(params.get('q') ?? '')
  const [filtersOpen, setFiltersOpen] = useState(false)
  const debouncedQ = useDebounced(q, 250)
  const state = params.get('state') ?? ''
  const multi = Object.fromEntries(MULTI.map((k) => [k, params.getAll(k)])) as Record<(typeof MULTI)[number], string[]>
  const filters = {
    q: debouncedQ || undefined, ...multi, status: params.get('status') ?? undefined, state: state || undefined,
    district: params.get('district') ?? undefined, start: params.get('start') ? `${params.get('start')}-01-01T00:00:00Z` : undefined,
    end: params.get('end') ? `${params.get('end')}-12-31T23:59:59Z` : undefined, sort: params.get('sort') ?? 'updated', page: Number(params.get('page') ?? 1), page_size: 20,
  }
  const datasets = useDatasets(filters)
  const facets = useFacets()
  const states = useRegions({ level: 'state', page_size: 100 })
  const districts = useRegions({ level: 'district', state: state || undefined, page_size: 500 })

  const set = (k: string, v: string | null) => setParams((p) => { const n = new URLSearchParams(p); if (v) n.set(k, v); else n.delete(k); n.delete('page'); return n }, { replace: true })
  const toggle = (k: string, v: string) => setParams((p) => {
    const n = new URLSearchParams(p)
    const cur = n.getAll(k)
    n.delete(k)
    ;(cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v]).forEach((x) => n.append(k, x))
    n.delete('page')
    return n
  }, { replace: true })
  const activeCount = MULTI.reduce((s, k) => s + multi[k].length, 0) + ['status', 'state', 'district', 'start', 'end'].filter((k) => params.get(k)).length
  const clearAll = () => { setQ(''); setParams(new URLSearchParams(), { replace: true }) }

  const filterPanel = (
    <div className="space-y-4">
      <FacetGroup title="Category" options={facets.data?.category ?? []} selected={multi.category} onToggle={(v) => toggle('category', v)} labels={CATEGORY_LABEL} />
      <fieldset className="space-y-2 border-b border-line pb-4">
        <legend className="eyebrow mb-2">Geography</legend>
        <label className="block text-[12px] text-ink-3" htmlFor="f-state">State / UT</label>
        <select id="f-state" value={state} onChange={(e) => { set('state', e.target.value || null); set('district', null) }}
          className="h-9 w-full rounded-md border border-line bg-surface-2 px-2 text-[13px] text-ink-1">
          <option value="">All of India</option>
          {states.data?.items.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </select>
        <label className="block pt-1 text-[12px] text-ink-3" htmlFor="f-district">District</label>
        <select id="f-district" value={params.get('district') ?? ''} onChange={(e) => set('district', e.target.value || null)} disabled={!state}
          className="h-9 w-full rounded-md border border-line bg-surface-2 px-2 text-[13px] text-ink-1 disabled:opacity-50">
          <option value="">{state ? 'All districts' : 'Choose a state first'}</option>
          {state && districts.data?.items.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </select>
      </fieldset>
      <fieldset className="border-b border-line pb-4">
        <legend className="eyebrow mb-2">Date range (years covered)</legend>
        <div className="grid grid-cols-2 gap-2">
          {(['start', 'end'] as const).map((k) => (
            <label key={k} className="text-[12px] text-ink-3">{k === 'start' ? 'From' : 'To'}
              <input type="number" inputMode="numeric" min={1900} max={2100} placeholder={k === 'start' ? '1901' : '2026'} value={params.get(k) ?? ''}
                onChange={(e) => set(k, /^\d{4}$/.test(e.target.value) ? e.target.value : e.target.value === '' ? null : params.get(k))}
                className="num mt-1 h-9 w-full rounded-md border border-line bg-surface-2 px-2 text-[13px] text-ink-1" />
            </label>
          ))}
        </div>
      </fieldset>
      <FacetGroup title="Update frequency" options={facets.data?.frequency ?? []} selected={multi.frequency} onToggle={(v) => toggle('frequency', v)} labels={FREQUENCY_LABEL} />
      <FacetGroup title="Source format" options={facets.data?.format ?? []} selected={multi.format} onToggle={(v) => toggle('format', v)} />
      <FacetGroup title="Source" options={facets.data?.source ?? []} selected={multi.source} onToggle={(v) => toggle('source', v)} />
      <fieldset>
        <legend className="eyebrow mb-2">Integration status</legend>
        <select value={params.get('status') ?? ''} onChange={(e) => set('status', e.target.value || null)} aria-label="Integration status" className="h-9 w-full rounded-md border border-line bg-surface-2 px-2 text-[13px] text-ink-1">
          <option value="">Any status</option>
          {Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </fieldset>
    </div>
  )

  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Catalogue" title="Datasets" description="Public datasets from official Indian sources, each with a Dataset Passport covering source, licence, coverage and quality." />
      <Tabs label="Dataset views" value={tab} onChange={(v) => set('tab', v === 'sources' ? 'sources' : null)}
        tabs={[{ value: 'catalogue', label: 'Catalogue', count: datasets.data?.total }, { value: 'sources', label: 'Data sources' }]} />
      {tab === 'sources' ? <SourcesTab /> : (
        <div className="grid gap-6 lg:grid-cols-[250px_1fr]">
          <aside className="hidden lg:block" aria-label="Filters">{filterPanel}</aside>
          <section className="min-w-0 space-y-3" aria-label="Results">
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative min-w-[220px] flex-1">
                <Search size={15} className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-ink-3" aria-hidden />
                <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name, topic, provider…" aria-label="Search datasets"
                  className="h-9 w-full rounded-md border border-line bg-surface-1 pr-3 pl-9 text-[13.5px] text-ink-1 placeholder:text-ink-3 focus:border-line-strong" />
              </div>
              <Button className="lg:hidden" icon={<SlidersHorizontal size={14} />} onClick={() => setFiltersOpen((o) => !o)} aria-expanded={filtersOpen}>Filters{activeCount ? ` (${activeCount})` : ''}</Button>
              <label className="sr-only" htmlFor="sort">Sort by</label>
              <select id="sort" value={filters.sort} onChange={(e) => set('sort', e.target.value)} className="h-9 rounded-md border border-line bg-surface-1 px-2.5 text-[13px] text-ink-1">
                <option value="updated">Recently updated</option><option value="records">Most records</option><option value="quality">Highest quality score</option><option value="title">Title A–Z</option>
              </select>
              {activeCount > 0 && <Button variant="ghost" size="sm" icon={<X size={13} />} onClick={clearAll}>Clear {activeCount}</Button>}
            </div>
            {filtersOpen && <div className="panel p-4 lg:hidden">{filterPanel}</div>}
            {datasets.isError ? <ErrorState error={datasets.error} onRetry={() => datasets.refetch()} /> : (
              <div className="panel overflow-hidden" aria-busy={datasets.isFetching}>
                {datasets.isLoading ? <SkeletonRows rows={4} className="p-4" /> : datasets.data?.items.length ? datasets.data.items.map((d) => <DatasetRow key={d.id} d={d} />) : (
                  <EmptyState title="No datasets match these filters" className="m-4" action={<Button size="sm" onClick={clearAll}>Clear filters</Button>}>
                    Try removing a filter. CivicPulse currently integrates air quality, rainfall, census and boundary data, and new sources are added through adapters.
                  </EmptyState>
                )}
              </div>
            )}
            <p className="text-[12px] text-ink-3" aria-live="polite">{datasets.data ? `${datasets.data.total} dataset${datasets.data.total === 1 ? '' : 's'}` : ''}</p>
          </section>
        </div>
      )}
    </div>
  )
}
