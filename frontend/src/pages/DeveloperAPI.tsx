import { clsx } from 'clsx'
import { ExternalLink, Play } from 'lucide-react'
import { useState } from 'react'

import { API_BASE } from '@/api/client'
import { Badge } from '@/components/ui/Badge'
import { Button, buttonClass } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/Section'

const GROUPS: { title: string; endpoints: { method: 'GET' | 'POST'; path: string; desc: string; example?: string; auth?: boolean }[] }[] = [
  { title: 'System', endpoints: [
    { method: 'GET', path: '/health', desc: 'Liveness, database and cache status, last ingestion.', example: '/health' },
    { method: 'GET', path: '/stats/overview', desc: 'Application statistics computed from the database.', example: '/stats/overview' },
    { method: 'GET', path: '/search?q=', desc: 'Grouped search across regions, datasets, indicators and insights.', example: '/search?q=pune' },
  ] },
  { title: 'Regions', endpoints: [
    { method: 'GET', path: '/regions', desc: 'List regions. Filters: level, state, q. Paginated.', example: '/regions?level=state&page_size=5' },
    { method: 'GET', path: '/regions/geojson', desc: 'Web-simplified boundaries as GeoJSON (level=state|district).', example: '/regions/geojson?level=state&state=in-ga' },
    { method: 'GET', path: '/regions/{id}', desc: 'Region detail: parent, state, area, station count.', example: '/regions/in-mh-pune' },
    { method: 'GET', path: '/regions/{id}/indicators', desc: 'Latest value and sparkline for every indicator available.', example: '/regions/in-kl/indicators' },
    { method: 'GET', path: '/regions/{id}/series', desc: 'Time series for one indicator (start, end optional).', example: '/regions/in/series?indicator=rainfall_jjas' },
    { method: 'GET', path: '/regions/{id}/datasets', desc: 'Datasets with records for the region.', example: '/regions/in-dl/datasets' },
  ] },
  { title: 'Geography & maps', endpoints: [
    { method: 'GET', path: '/geo/states', desc: 'State/UT boundaries as GeoJSON. Filters: bbox, ids; geometry=simplified|full|point|none. Paginated.', example: '/geo/states?geometry=none&page_size=3' },
    { method: 'GET', path: '/geo/districts', desc: 'District boundaries as GeoJSON. Filters: bbox, state, ids; geometry as above. Paginated.', example: '/geo/districts?state=in-ga&geometry=point' },
    { method: 'GET', path: '/geo/boundaries/{id}', desc: 'One region at full resolution, with bounding box, label point and boundary provenance.', example: '/geo/boundaries/in-ga-north-goa?simplify=0.01' },
    { method: 'GET', path: '/geo/indicators', desc: 'Mappable layers and their stored periods; layers without data are reported unavailable.', example: '/geo/indicators' },
    { method: 'GET', path: '/geo/choropleth', desc: 'Values per region for the latest period at or before date; start/end, state, bbox; legend classes and value_type.', example: '/geo/choropleth?indicator=rainfall_jjas&level=state&date=2020-09-30T00:00:00Z' },
    { method: 'GET', path: '/geo/observations', desc: 'Station readings at a snapshot as GeoJSON points. Filters: date, bbox, state, district. Paginated.', example: '/geo/observations?indicator=aqi&state=in-ga' },
    { method: 'GET', path: '/geo/tiles/{level}/{z}/{x}/{y}.pbf', desc: 'State or district polygons as Mapbox Vector Tiles (layer "regions").' },
  ] },
  { title: 'Economic intelligence', endpoints: [
    { method: 'GET', path: '/economy/overview', desc: 'National overview: headline indicators, state leaders, India sector mix, dataset freshness.', example: '/economy/overview' },
    { method: 'GET', path: '/economy/categories', desc: 'Indicator categories with live coverage and integration counts.', example: '/economy/categories' },
    { method: 'GET', path: '/economy/indicators', desc: 'Economic indicators with stored data. Filters: category, level (country|state|district).', example: '/economy/indicators?level=district' },
    { method: 'GET', path: '/economy/indicators/{id}', desc: 'Indicator passport: source, methodology, base year, price basis, periods, coverage, revisions, versions.', example: '/economy/indicators/pc_nsdp_current' },
    { method: 'GET', path: '/economy/regions/{id}/profile', desc: 'Economic profile of India, a state/UT or a district; unavailable indicators are listed with the levels that do publish them.', example: '/economy/regions/in-br-araria/profile' },
    { method: 'GET', path: '/economy/regions/{id}/sectors', desc: 'GVA by industry and primary/secondary/tertiary shares for a fiscal year (period=2023-24).', example: '/economy/regions/in-mh/sectors' },
    { method: 'GET', path: '/economy/distribution', desc: 'One indicator across states or districts, ranked, with India for the same period. Filters: level, period, state.', example: '/economy/distribution?indicator=mpi_headcount&level=district&state=in-br' },
    { method: 'GET', path: '/economy/observations', desc: 'Historical observations with revision stage and notes. Filters: region, level, state, start, end. Paginated.', example: '/economy/observations?indicator=plfs_ur&region=in-kl' },
    { method: 'GET', path: '/economy/compare', desc: 'Compare 2–8 regions on up to 6 indicators (mode=history) or on sector composition (mode=sectors), with comparability status.', example: '/economy/compare?regions=in-br-araria,in-br,in&indicators=mpi_headcount' },
    { method: 'GET', path: '/economy/availability', desc: 'Indicator availability matrix: source, levels, years, frequency, access, status and limitations.', example: '/economy/availability' },
  ] },
  { title: 'Datasets', endpoints: [
    { method: 'GET', path: '/datasets', desc: 'Catalogue search. Filters: q, category, state, district, source, format, frequency, status, start, end. Sort: updated|records|quality|title.', example: '/datasets?category=climate' },
    { method: 'GET', path: '/datasets/{id}', desc: 'Dataset Passport: metadata, provenance, schema, quality.', example: '/datasets/imd-rainfall-gridded' },
    { method: 'GET', path: '/datasets/{id}/records', desc: 'Records with indicator, region, start, end, sort, pagination.', example: '/datasets/census-2011-population/records?indicator=sex_ratio&region=in-kl&page_size=5' },
    { method: 'GET', path: '/datasets/{id}/versions', desc: 'Version history with validation reports and checksums.', example: '/datasets/cpcb-aqi-realtime/versions?limit=3' },
    { method: 'GET', path: '/datasets/{id}/quality', desc: 'Quality score with component breakdown.', example: '/datasets/cpcb-aqi-realtime/quality' },
    { method: 'GET', path: '/sources', desc: 'Upstream sources and their integration status.', example: '/sources' },
    { method: 'GET', path: '/indicators', desc: 'All indicators with units and comparability keys.', example: '/indicators?dataset=cpcb-aqi-realtime' },
  ] },
  { title: 'Analysis', endpoints: [
    { method: 'GET', path: '/explore/map', desc: 'Indicator values per state/district for a period, with legend classes.', example: '/explore/map?indicator=rainfall_annual&level=state' },
    { method: 'GET', path: '/explore/stations', desc: 'Latest CPCB station readings as GeoJSON points.' },
    { method: 'GET', path: '/compare', desc: 'Compare 1–6 regions on 1–8 indicators with compatibility checks.', example: '/compare?regions=in-kl,in-rj&indicators=rainfall_jjas' },
    { method: 'GET', path: '/insights', desc: 'Rule-based insights with evidence. Filters: kind, region, dataset.', example: '/insights?kind=trend&page_size=3' },
    { method: 'POST', path: '/comparisons', desc: 'Save a comparison and receive a shareable slug.' },
  ] },
  { title: 'Export', endpoints: [
    { method: 'GET', path: '/export/csv', desc: 'Stream records as CSV (dataset required; indicator, region, start, end optional).' },
    { method: 'GET', path: '/export/json', desc: 'Stream records as JSON with attribution metadata.' },
  ] },
  { title: 'Ingestion (management)', endpoints: [
    { method: 'GET', path: '/ingestion/jobs', desc: 'Recent ingestion runs, public for transparency.', example: '/ingestion/jobs?limit=3' },
    { method: 'GET', path: '/ingestion/adapters', desc: 'Source adapters, their availability and schedules.', example: '/ingestion/adapters' },
    { method: 'POST', path: '/ingestion/jobs', desc: 'Queue an ingestion run.', auth: true },
    { method: 'POST', path: '/ingestion/uploads', desc: 'Upload a CSV dataset (≤10 MB, UTF-8) with provenance metadata.', auth: true },
  ] },
]

function TryIt({ example }: { example: string }) {
  const [out, setOut] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const run = async () => {
    setBusy(true)
    try {
      const r = await fetch(`${API_BASE}${example}`)
      const text = await r.text()
      let pretty = text
      try { pretty = JSON.stringify(JSON.parse(text), null, 2) } catch { /* not JSON */ }
      setOut(`HTTP ${r.status}\n${pretty.length > 4000 ? `${pretty.slice(0, 4000)}\n… (truncated)` : pretty}`)
    } catch (e) {
      setOut(String(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="mt-2">
      <Button size="sm" variant="ghost" icon={<Play size={12} className="shrink-0" />} onClick={run} disabled={busy}
        className="h-auto min-h-8 py-1 text-left break-all whitespace-normal">{busy ? 'Requesting…' : `Try GET ${example}`}</Button>
      {out && <pre className="num mt-2 max-h-72 overflow-auto rounded-md border border-line bg-surface-2 p-3 text-[11.5px] leading-relaxed text-ink-2">{out}</pre>}
    </div>
  )
}

export default function DeveloperAPI() {
  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Developers" title="INDIQ REST API"
        description="Versioned, documented and free to read. Responses are JSON; errors use a consistent { error: { code, message } } shape."
        actions={<a href="/api/docs" className={buttonClass('primary', 'md')}>OpenAPI explorer <ExternalLink size={13} aria-hidden /></a>} />
      <div className="grid gap-6 lg:grid-cols-[1fr_300px]">
        <div className="space-y-6">
          {GROUPS.map((g) => (
            <section key={g.title} className="panel overflow-hidden" aria-labelledby={`g-${g.title}`}>
              <h2 id={`g-${g.title}`} className="border-b border-line px-4 py-3 text-[14px] font-semibold">{g.title}</h2>
              <ul>
                {g.endpoints.map((e) => (
                  <li key={`${e.method}${e.path}`} className="border-b border-line px-4 py-3 last:border-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className={clsx('num rounded px-1.5 py-0.5 text-[11px] font-medium', e.method === 'GET' ? 'bg-accent-soft text-accent' : 'bg-warning/15 text-warning')}>{e.method}</span>
                      <code className="num text-[13px] text-ink-1">/api/v1{e.path}</code>
                      {e.auth && <Badge tone="warning">X-API-Key</Badge>}
                    </div>
                    <p className="mt-1 text-[12.5px] text-ink-2">{e.desc}</p>
                    {e.example && <TryIt example={e.example} />}
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
        <aside className="space-y-4 lg:sticky lg:top-20 lg:self-start">
          <section className="panel p-4 text-[13px] text-ink-2">
            <h2 className="mb-2 text-[13.5px] font-semibold text-ink-1">Essentials</h2>
            <ul className="space-y-2">
              <li><span className="text-ink-1">Base URL:</span> <code className="num">/api/v1</code></li>
              <li><span className="text-ink-1">Auth:</span> none for reading. Management endpoints need an <code className="num">X-API-Key</code> created with <code className="num">python -m app.cli create-api-key</code>.</li>
              <li><span className="text-ink-1">Rate limit:</span> 240 requests/min per IP by default (HTTP 429 with Retry-After).</li>
              <li><span className="text-ink-1">Pagination:</span> <code className="num">page</code>, <code className="num">page_size</code> (≤500). Responses include <code className="num">total</code>.</li>
              <li><span className="text-ink-1">Times:</span> ISO 8601 in UTC; CPCB observation hours are published in IST.</li>
            </ul>
          </section>
          <section className="panel p-4 text-[13px] text-ink-2">
            <h2 className="mb-2 text-[13.5px] font-semibold text-ink-1">Attribution</h2>
            <p>INDIQ code is MIT-licensed. Data keeps its publisher's licence: always credit the source shown in each dataset's <code className="num">attribution</code> field.</p>
          </section>
        </aside>
      </div>
    </div>
  )
}
