import { clsx } from 'clsx'
import { AlertTriangle, CheckCircle2, ChevronDown, Copy, Download, ExternalLink, FileJson, Info, XCircle } from 'lucide-react'
import { useMemo, useState, useEffect } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'

import { api, API_BASE } from '@/api/client'
import { useDataset, useMapValues, useRecords, useRegions, useSeries, useVersions } from '@/api/hooks'
import { BarList } from '@/components/charts/BarList'
import { ChartFrame } from '@/components/charts/ChartFrame'
import { TimeSeriesChart } from '@/components/charts/TimeSeriesChart'
import { DataTable } from '@/components/tables/DataTable'
import { Badge } from '@/components/ui/Badge'
import { AqiChip, QualityBadge } from '@/components/ui/Badges'
import { buttonClass } from '@/components/ui/Button'
import { KeyValue, PageHeader, PanelHeader } from '@/components/ui/Section'
import { Skeleton, SkeletonRows } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import { Tabs } from '@/components/ui/Tabs'
import type { DatasetDetail, DataRecord, Version } from '@/types/api'
import { aqiCategory } from '@/utils/colors'
import { CATEGORY_LABEL, formatDate, formatDateTime, formatNumber, formatPeriod, FREQUENCY_LABEL, LEVEL_LABEL, timeAgo } from '@/utils/format'
import { track } from '@/analytics'

type Tab = 'overview' | 'passport' | 'preview' | 'charts' | 'api' | 'versions'

function CodeBlock({ code, label }: { code: string; label: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <div className="relative">
      <pre aria-label={label} className="overflow-x-auto rounded-md border border-line bg-surface-2 p-3 pr-10 font-mono text-[12px] leading-relaxed text-ink-2">{code}</pre>
      <button onClick={() => { navigator.clipboard?.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 1500) }}
        className="absolute top-2 right-2 grid size-7 place-items-center rounded text-ink-3 hover:bg-surface-3 hover:text-ink-1" aria-label={`Copy ${label}`}>
        {copied ? <CheckCircle2 size={14} className="text-good" /> : <Copy size={14} />}
      </button>
    </div>
  )
}

function Overview({ d }: { d: DatasetDetail }) {
  return (
    <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
      <div className="space-y-6">
        <section className="panel p-5">
          <h2 className="eyebrow mb-2">About this dataset</h2>
          <p className="text-[14.5px] leading-relaxed text-ink-1">{d.description}</p>
          {d.methodology && (<><h3 className="eyebrow mt-5 mb-2">Methodology</h3><p className="text-[13.5px] leading-relaxed text-ink-2">{d.methodology}</p></>)}
        </section>
        <section className="panel">
          <PanelHeader title="Indicators" eyebrow={`${d.indicators.length} measures`} />
          {d.indicators.length ? (
            <ul>
              {d.indicators.map((i) => (
                <li key={i.id} className="border-b border-line px-4 py-3 last:border-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-[13.5px] font-medium text-ink-1">{i.name}</span>
                    <Badge><span className="num">{i.unit}</span></Badge><Badge>{i.granularity}</Badge>
                    <Link to={`/explore?indicator=${i.id}`} className="ml-auto text-[12px] text-accent">Map →</Link>
                  </div>
                  <p className="mt-1 text-[12.5px] text-ink-2">{i.description}</p>
                  <p className="num mt-1 text-[11px] text-ink-3">id: {i.id}</p>
                </li>
              ))}
            </ul>
          ) : <p className="p-4 text-[13px] text-ink-3">This dataset provides geometry rather than indicator values.</p>}
        </section>
      </div>
      <div className="space-y-6">
        <section className="panel px-4 py-2">
          <dl>
            <KeyValue label="Provider">{d.provider}</KeyValue>
            <KeyValue label="Category">{CATEGORY_LABEL[d.category] ?? d.category}</KeyValue>
            <KeyValue label="Geographic levels">{d.geographic_levels.map((l) => LEVEL_LABEL[l] ?? l).join(', ') || '—'}</KeyValue>
            <KeyValue label="Temporal coverage" mono>{d.temporal_start ? `${formatDate(d.temporal_start)} – ${formatDate(d.temporal_end)}` : '—'}</KeyValue>
            <KeyValue label="Update frequency">{FREQUENCY_LABEL[d.update_frequency] ?? d.update_frequency}</KeyValue>
            <KeyValue label="Last ingested">{formatDateTime(d.last_ingested_at)}</KeyValue>
            <KeyValue label="Licence">{d.license_url ? <a className="text-accent hover:underline" href={d.license_url} target="_blank" rel="noreferrer">{d.license_name}</a> : d.license_name}</KeyValue>
            <KeyValue label="Source format">{d.source_format}</KeyValue>
            <KeyValue label="Records" mono>{formatNumber(d.record_count)}</KeyValue>
          </dl>
        </section>
        {d.caveats.length > 0 && (
          <section className="rounded-[10px] border border-warning/30 bg-warning/5 p-4">
            <h2 className="mb-2 flex items-center gap-1.5 text-[13px] font-medium text-ink-1"><AlertTriangle size={14} className="text-warning" aria-hidden /> Read before using</h2>
            <ul className="list-disc space-y-1.5 pl-4 text-[12.5px] text-ink-2">{d.caveats.map((c) => <li key={c}>{c}</li>)}</ul>
          </section>
        )}
        <section className="panel p-4">
          <h2 className="eyebrow mb-2">Attribution</h2>
          <p className="text-[13px] text-ink-1">{d.attribution}</p>
          {d.citation && <><h3 className="eyebrow mt-3 mb-1">Citation</h3><p className="text-[12.5px] text-ink-2">{d.citation}</p></>}
        </section>
      </div>
    </div>
  )
}

function Passport({ d }: { d: DatasetDetail }) {
  const versions = useVersions(d.id)
  const latest = versions.data?.[0]
  const v = latest?.validation
  const q = d.quality
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <section className="panel">
        <PanelHeader title="Source & provenance" eyebrow="Where this comes from" />
        <dl className="px-4 py-2">
          <KeyValue label="Original source">{d.source.name}</KeyValue>
          <KeyValue label="Publisher">{d.source.provider}</KeyValue>
          <KeyValue label="Source URL"><a href={d.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 break-all text-accent hover:underline">{d.source_url}<ExternalLink size={11} aria-hidden /></a></KeyValue>
          <KeyValue label="Access method">{d.source.access_method}{d.source.requires_credentials ? ' · API key required' : ' · no credentials'}</KeyValue>
          <KeyValue label="Licence">{d.license_name}</KeyValue>
          <KeyValue label="First collected">{formatDateTime(d.first_collected_at)}</KeyValue>
          <KeyValue label="Last ingestion">{formatDateTime(d.last_ingested_at)}</KeyValue>
          <KeyValue label="Newest observation">{d.update_frequency === 'hourly' ? formatDateTime(d.last_source_update_at) : formatDate(d.last_source_update_at)}</KeyValue>
          <KeyValue label="Update frequency">{FREQUENCY_LABEL[d.update_frequency] ?? d.update_frequency}</KeyValue>
          <KeyValue label="Terms">{d.source.terms_notes ?? '—'}</KeyValue>
        </dl>
      </section>

      <section className="panel">
        <PanelHeader title="Quality score" eyebrow="Transparent heuristic" action={<QualityBadge score={q?.score} grade={q?.grade} />} />
        <div className="space-y-3 p-4">
          {q?.components.map((c) => (
            <div key={c.key}>
              <div className="flex items-baseline justify-between text-[12.5px]">
                <span className="text-ink-1">{c.label} <span className="num text-[11px] text-ink-3">× {(c.weight * 100).toFixed(0)}%</span></span>
                <span className="num text-ink-1">{c.value.toFixed(1)}</span>
              </div>
              <div className="mt-1 h-1.5 rounded-full bg-surface-2"><div className="h-full rounded-full bg-accent" style={{ width: `${c.value}%` }} /></div>
              <p className="mt-1 text-[11.5px] text-ink-3">{c.detail}</p>
            </div>
          ))}
          {q?.not_applicable.length ? <p className="text-[11.5px] text-ink-3">Not applicable (weights redistributed): {q.not_applicable.join(', ')}.</p> : null}
          <p className="flex gap-1.5 rounded-md bg-surface-2 px-3 py-2 text-[11.5px] text-ink-2"><Info size={13} className="mt-px shrink-0 text-accent" aria-hidden />{q?.disclaimer}</p>
          <details className="text-[12px] text-ink-2">
            <summary className="cursor-pointer text-accent">How the score is calculated</summary>
            <p className="mt-2 leading-relaxed">Score = weighted mean of completeness (30%), validity (20%), uniqueness (10%), timeliness (20%) and geographic match (20%), each 0–100, computed from the latest version's validation report. Timeliness is 100 up to 1.5× the publisher's update cadence and falls linearly to 0 at 10×; it does not apply to static or decennial data. Grades: A ≥ 90, B ≥ 75, C ≥ 60, D below. Full definition in docs/data-quality.md.</p>
          </details>
        </div>
      </section>

      <section className="panel">
        <PanelHeader title="Coverage" eyebrow="Geographic & temporal" />
        <dl className="px-4 py-2">
          <KeyValue label="Levels">{d.geographic_levels.map((l) => LEVEL_LABEL[l] ?? l).join(', ') || '—'}</KeyValue>
          <KeyValue label="Regions with data" mono>{formatNumber(d.region_count)}</KeyValue>
          <KeyValue label="States / UTs covered" mono>{d.state_coverage.length} of 36</KeyValue>
          <KeyValue label="Temporal range" mono>{d.temporal_start ? `${formatDate(d.temporal_start)} → ${formatDate(d.temporal_end)}` : '—'}</KeyValue>
        </dl>
        <div className="flex flex-wrap gap-1 px-4 pb-4">
          {d.state_coverage.map((s) => <Link key={s} to={`/explore?region=${s}`} className="num rounded border border-line px-1.5 py-0.5 text-[11px] text-ink-2 uppercase hover:border-line-strong hover:text-ink-1">{s.replace('in-', '')}</Link>)}
        </div>
      </section>

      <section className="panel">
        <PanelHeader title="Validation results" eyebrow={latest ? `Version ${latest.version_number} · ${timeAgo(latest.created_at)}` : 'Latest version'} />
        {versions.isLoading ? <SkeletonRows rows={4} className="p-4" /> : v ? (
          <div className="p-4">
            <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-md border border-line bg-line sm:grid-cols-4">
              {[['Rows received', v.rows_in], ['Valid', v.rows_valid], ['Rejected', v.rows_rejected], ['Duplicates', v.duplicates], ['Missing values', v.missing_values], ['Missing %', v.missing_pct], ['Unmatched regions', v.unmatched_regions], ['Checksum', latest?.source_checksum?.slice(0, 10)]].map(([k, val]) => (
                <div key={String(k)} className="bg-surface-1 px-3 py-2"><dt className="text-[11px] text-ink-3">{k}</dt><dd className="num mt-0.5 truncate text-[13px] text-ink-1">{typeof val === 'number' ? formatNumber(val, { maximumFractionDigits: 2 }) : val ?? '—'}</dd></div>
              ))}
            </dl>
            <ul className="mt-3 space-y-1.5">
              {v.checks?.map((c, i) => (
                <li key={`${c.name}-${i}`} className="flex items-start gap-2 text-[12.5px]">
                  {c.passed ? <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-good" aria-label="Passed" /> : <XCircle size={14} className="mt-0.5 shrink-0 text-critical" aria-label="Failed" />}
                  <span><span className="num text-ink-1">{c.name}</span> <span className="text-ink-3">— {c.detail}</span></span>
                </li>
              ))}
            </ul>
            {v.issues && Object.keys(v.issues).length > 0 && (
              <div className="mt-3">
                <p className="eyebrow mb-1.5">Issues recorded</p>
                <ul className="space-y-1">
                  {Object.entries(v.issues).map(([k, n]) => (
                    <li key={k} className="text-[12px] text-ink-2"><span className="num text-ink-1">{formatNumber(n)}</span> × {k.replace(/_/g, ' ')}
                      {v.examples?.[k]?.length ? <span className="block truncate pl-4 text-[11px] text-ink-3">e.g. {v.examples[k].slice(0, 2).join('; ')}</span> : null}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        ) : <p className="p-4 text-[13px] text-ink-3">No validation report yet.</p>}
      </section>

      <section className="panel lg:col-span-2">
        <PanelHeader title="Data schema" eyebrow={`${d.schema_fields.length} fields`} />
        <div className="overflow-x-auto"><table className="w-full text-[13px]">
          <caption className="sr-only">Schema fields</caption>
          <thead><tr className="border-b border-line text-left text-[11.5px] text-ink-3 uppercase"><th className="px-4 py-2 font-medium">Field</th><th className="px-4 py-2 font-medium">Type</th><th className="px-4 py-2 font-medium">Description</th></tr></thead>
          <tbody>{d.schema_fields.map((f) => <tr key={f.name} className="border-b border-line last:border-0"><td className="num px-4 py-2 text-ink-1">{f.name}</td><td className="num px-4 py-2 text-ink-3">{f.type}</td><td className="px-4 py-2 text-ink-2">{f.description}</td></tr>)}</tbody>
        </table></div>
      </section>
    </div>
  )
}

function Preview({ d }: { d: DatasetDetail }) {
  const [indicator, setIndicator] = useState(d.indicators[0]?.id ?? '')
  const [region, setRegion] = useState('')
  const [sort, setSort] = useState('-period')
  const [page, setPage] = useState(1)
  const states = useRegions({ level: 'state', page_size: 100 })
  const records = useRecords(d.id, { indicator, region: region || undefined, sort, page, page_size: 25 })
  if (!d.export_formats.includes('csv')) {
    return <EmptyState title="Geometry dataset" action={<a className={buttonClass('primary')} href={`${API_BASE}/regions/geojson?level=state`}>Download states GeoJSON</a>}>
      Boundary polygons are served as GeoJSON from <code className="num">/regions/geojson</code> rather than as tabular records.</EmptyState>
  }
  const ind = d.indicators.find((i) => i.id === indicator)
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-2">
        <label className="text-[12px] text-ink-3">Indicator
          <select value={indicator} onChange={(e) => { setIndicator(e.target.value); setPage(1) }} className="mt-1 block h-9 rounded-md border border-line bg-surface-1 px-2 text-[13px] text-ink-1">
            {d.indicators.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
          </select>
        </label>
        <label className="text-[12px] text-ink-3">State / UT
          <select value={region} onChange={(e) => { setRegion(e.target.value); setPage(1) }} className="mt-1 block h-9 rounded-md border border-line bg-surface-1 px-2 text-[13px] text-ink-1">
            <option value="">All regions</option>{states.data?.items.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </label>
        <div className="ml-auto flex gap-2">
          <a href={api.exportUrl('csv', { dataset: d.id, indicator, region: region || undefined })} onClick={() => track('file_download', { dataset_id: d.id, file_extension: 'csv' })} className={buttonClass('secondary', 'md')} download><Download size={14} aria-hidden /> CSV</a>
          <a href={api.exportUrl('json', { dataset: d.id, indicator, region: region || undefined })} onClick={() => track('file_download', { dataset_id: d.id, file_extension: 'json' })} className={buttonClass('secondary', 'md')} download><FileJson size={14} aria-hidden /> JSON</a>
        </div>
      </div>
      {records.isError ? <ErrorState error={records.error} onRetry={() => records.refetch()} /> : (
        <DataTable<DataRecord> caption={`${d.title} records`} loading={records.isFetching} rows={records.data?.items ?? []} rowKey={(r, i) => `${r.region_id}-${r.station}-${r.period_start}-${i}`}
          sort={sort} onSort={(s) => { setSort(s); setPage(1) }} page={page} pageSize={25} total={records.data?.total} onPage={setPage}
          empty={<EmptyState title="No records for this filter">Try another state or indicator.</EmptyState>}
          columns={[
            { key: 'region', header: 'Region', sortable: true, render: (r) => <span>{r.region_name ?? '—'}{r.station && <span className="block text-[11.5px] text-ink-3">{r.station}</span>}</span> },
            { key: 'period', header: 'Period', sortable: true, render: (r) => <span className="num text-[12.5px]">{formatPeriod(r.period_start, r.granularity)}</span> },
            { key: 'value', header: `Value (${ind?.unit ?? ''})`, align: 'right', sortable: true, render: (r) => ind?.id === 'aqi' ? <AqiChip value={r.value} size="sm" /> : <span className="num">{formatNumber(r.value, { maximumFractionDigits: 2 })}</span> },
            { key: 'flag', header: 'Quality flag', render: (r) => <Badge tone={r.quality_flag === 'ok' ? 'good' : r.quality_flag === 'missing' ? 'critical' : 'warning'}>{r.quality_flag}</Badge> },
          ]} />
      )}
    </div>
  )
}

function Charts({ d }: { d: DatasetDetail }) {
  const charted = d.indicators.filter((i) => i.granularity !== 'month')
  const [indicator, setIndicator] = useState(charted[0]?.id ?? '')
  const ind = d.indicators.find((i) => i.id === indicator)
  const national = useSeries(ind ? 'in' : null, indicator)
  const ranking = useMapValues(indicator, 'state')
  const states = useRegions({ level: 'state', page_size: 100 })
  const names = useMemo(() => Object.fromEntries(states.data?.items.map((s) => [s.id, s.name]) ?? []), [states.data])
  if (!ind) return <EmptyState title="No chartable indicators">This dataset provides geometry, not values.</EmptyState>
  const ranked = Object.entries(ranking.data?.values ?? {}).sort((a, b) => b[1] - a[1])
  return (
    <div className="space-y-4">
      <label className="text-[12px] text-ink-3">Indicator
        <select value={indicator} onChange={(e) => setIndicator(e.target.value)} className="mt-1 block h-9 rounded-md border border-line bg-surface-1 px-2 text-[13px] text-ink-1">
          {charted.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
        </select>
      </label>
      <div className="grid gap-4 xl:grid-cols-2">
        {national.isLoading ? <Skeleton className="h-72" /> : national.data && national.data.points.length > 1 ? (
          <ChartFrame title={`${ind.name} · India`} subtitle={national.data.note ?? ind.methodology ?? undefined} data={national.data.points.map((p) => ({ period: p.t, value: p.value, unit: ind.unit }))}>
            <TimeSeriesChart unit={ind.unit} granularity={ind.granularity} series={[{ key: 'in', label: 'India', colorIndex: 0, points: national.data.points }]} />
          </ChartFrame>
        ) : <EmptyState title="Not enough history for a trend" className="h-full">Only one period is stored at national level for this indicator.</EmptyState>}
        <ChartFrame title={`${ind.short_name} by state · ${formatPeriod(ranking.data?.period, ind.granularity)}`} subtitle={ranking.data?.note ?? 'Highest to lowest'} height={420}
          data={ranked.map(([id, v]) => ({ region_id: id, region: names[id], value: v, unit: ind.unit }))}>
          <div className="h-full overflow-y-auto pr-2">
            <BarList unit={ind.unit === 'index' ? '' : ind.unit} items={ranked.map(([id, v]) => ({ key: id, label: names[id] ?? id, value: v,
              color: ind.id === 'aqi' || ind.id.endsWith('subindex') ? aqiCategory(v)?.color : 'var(--series-1)' }))} />
          </div>
        </ChartFrame>
      </div>
    </div>
  )
}

function ApiTab({ d }: { d: DatasetDetail }) {
  const origin = typeof location !== 'undefined' ? location.origin : ''
  const ind = d.indicators[0]?.id
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <section className="panel space-y-3 p-5">
        <h2 className="text-[14px] font-semibold">Endpoints for this dataset</h2>
        <p className="text-[13px] text-ink-2">No API key is needed to read public data. Please keep requests under the published rate limit and credit the source: <em>{d.attribution}</em></p>
        <CodeBlock label="Dataset passport" code={`curl ${origin}/api/v1/datasets/${d.id}`} />
        <CodeBlock label="Records" code={`curl "${origin}/api/v1/datasets/${d.id}/records?${ind ? `indicator=${ind}&` : ''}page_size=100"`} />
        <CodeBlock label="Versions" code={`curl ${origin}/api/v1/datasets/${d.id}/versions`} />
        <CodeBlock label="CSV export" code={`curl -OJ "${origin}/api/v1/export/csv?dataset=${d.id}${ind ? `&indicator=${ind}` : ''}"`} />
      </section>
      <section className="panel space-y-3 p-5">
        <h2 className="text-[14px] font-semibold">Python</h2>
        <CodeBlock label="Python example" code={`import httpx, pandas as pd

r = httpx.get("${origin}/api/v1/datasets/${d.id}/records",
              params={${ind ? `"indicator": "${ind}", ` : ''}"page_size": 500})
df = pd.DataFrame(r.json()["items"])
print(df[["region_name", "period_start", "value"]].head())`} />
        <Link to="/developers" className="text-[13px] text-accent">Full API reference →</Link>
      </section>
    </div>
  )
}

function Versions({ d }: { d: DatasetDetail }) {
  const versions = useVersions(d.id)
  const [open, setOpen] = useState<number | null>(null)
  if (versions.isLoading) return <SkeletonRows rows={5} />
  if (versions.isError) return <ErrorState error={versions.error} onRetry={() => versions.refetch()} />
  if (!versions.data?.length) return <EmptyState title="No versions yet">Versions are created by ingestion runs.</EmptyState>
  return (
    <ol className="panel overflow-hidden">
      {versions.data.map((v: Version) => (
        <li key={v.id} className="border-b border-line last:border-0">
          <button onClick={() => setOpen((o) => (o === v.id ? null : v.id))} aria-expanded={open === v.id} className="grid w-full grid-cols-[auto_1fr_auto] items-center gap-4 px-4 py-3 text-left hover:bg-surface-2/60">
            <span className="num grid h-7 min-w-10 place-items-center rounded-md border border-line bg-surface-2 px-1.5 text-[12px] text-ink-1">v{v.version_number}</span>
            <span className="min-w-0">
              <span className="block text-[13px] text-ink-1">{v.notes}</span>
              <span className="block text-[11.5px] text-ink-3">{formatDateTime(v.created_at)}{v.temporal_start && <> · data {formatDate(v.temporal_start)} → {formatDate(v.temporal_end)}</>}</span>
            </span>
            <ChevronDown size={15} className={clsx('text-ink-3 transition-transform', open === v.id && 'rotate-180')} aria-hidden />
          </button>
          {open === v.id && (
            <div className="grid gap-3 px-4 pb-4 text-[12px] sm:grid-cols-3">
              <p><span className="text-ink-3">Inserted</span><br /><span className="num text-ink-1">{formatNumber(v.records_inserted)}</span></p>
              <p><span className="text-ink-3">Updated</span><br /><span className="num text-ink-1">{formatNumber(v.records_updated)}</span></p>
              <p><span className="text-ink-3">Source checksum (SHA-256)</span><br /><span className="num break-all text-ink-1">{v.source_checksum ?? '—'}</span></p>
              <pre className="num overflow-x-auto rounded-md bg-surface-2 p-3 text-[11px] text-ink-2 sm:col-span-3">{JSON.stringify(v.validation.issues ?? {}, null, 2)}</pre>
            </div>
          )}
        </li>
      ))}
    </ol>
  )
}

export default function DatasetDetails() {
  const { id } = useParams()
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') as Tab) ?? 'overview'
  const { data: d, isLoading, isError, error, refetch } = useDataset(id)
  useEffect(() => { if (d) track('view_dataset', { dataset_id: d.id, category: d.category }) }, [d])
  if (isLoading) return <div className="space-y-4"><Skeleton className="h-10 w-2/3" /><Skeleton className="h-5 w-1/2" /><Skeleton className="h-80" /></div>
  if (isError) return <ErrorState error={error} onRetry={() => refetch()} />
  if (!d) return null
  const canExport = d.export_formats.includes('csv')
  return (
    <div className="space-y-5">
      <nav aria-label="Breadcrumb" className="text-[12.5px] text-ink-3"><Link to="/datasets" className="hover:text-ink-1">Datasets</Link> / <span className="text-ink-2">{CATEGORY_LABEL[d.category] ?? d.category}</span></nav>
      <PageHeader title={d.title} description={d.summary}
        eyebrow={<span className="flex flex-wrap items-center gap-2"><Badge tone="accent">{CATEGORY_LABEL[d.category] ?? d.category}</Badge><QualityBadge score={d.quality?.score} grade={d.quality?.grade} />
          <Badge>{d.integration_status}</Badge></span>}
        actions={<>
          {canExport && <a href={api.exportUrl('csv', { dataset: d.id })} onClick={() => track('file_download', { dataset_id: d.id, file_extension: 'csv' })} className={buttonClass('primary', 'md')} download><Download size={14} aria-hidden /> Download CSV</a>}
          {canExport && <a href={api.exportUrl('json', { dataset: d.id })} onClick={() => track('file_download', { dataset_id: d.id, file_extension: 'json' })} className={buttonClass('secondary', 'md')} download><FileJson size={14} aria-hidden /> JSON</a>}
          <a href={d.source_url} target="_blank" rel="noreferrer" className={buttonClass('outline', 'md')}>Original source <ExternalLink size={13} aria-hidden /></a>
        </>} />
      <Tabs<Tab> label="Dataset sections" value={tab} onChange={(t) => setParams({ tab: t }, { replace: true })}
        tabs={[{ value: 'overview', label: 'Overview' }, { value: 'passport', label: 'Dataset Passport' }, { value: 'preview', label: 'Data preview' }, { value: 'charts', label: 'Charts' }, { value: 'api', label: 'API access' }, { value: 'versions', label: 'Version history' }]} />
      <div role="tabpanel">
        {tab === 'overview' && <Overview d={d} />}
        {tab === 'passport' && <Passport d={d} />}
        {tab === 'preview' && <Preview d={d} />}
        {tab === 'charts' && <Charts d={d} />}
        {tab === 'api' && <ApiTab d={d} />}
        {tab === 'versions' && <Versions d={d} />}
      </div>
    </div>
  )
}
