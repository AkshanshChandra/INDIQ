import { CheckCircle2, ExternalLink, FileText, TriangleAlert } from 'lucide-react'
import { Link } from 'react-router-dom'

import { useEconProvenance } from '@/api/hooks'
import { KeyValue, PanelHeader } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import { formatDateTime, formatNumber } from '@/utils/format'

import { LEVEL_NAME } from './econ'
import { ValueKindBadge } from './ValueKind'

/** The indicator passport: everything needed to verify a number, from the live /economy/indicators/{id} endpoint. */
export function ProvenancePanel({ indicatorId, compact = false }: { indicatorId: string; compact?: boolean }) {
  const q = useEconProvenance(indicatorId)
  if (q.isLoading) return <div className="panel p-4"><Skeleton className="h-40" /></div>
  if (q.isError || !q.data) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const p = q.data
  const issues = Object.entries(p.version?.issues ?? {})
  return (
    <section className="panel" aria-labelledby={`prov-${indicatorId}`}>
      <PanelHeader title={<span id={`prov-${indicatorId}`}>Source and methodology</span>} eyebrow="Dataset passport"
        action={<ValueKindBadge indicator={p.indicator} />} />
      <dl className="px-4 py-1">
        <KeyValue label="Indicator">{p.indicator.name}</KeyValue>
        <KeyValue label="Dataset"><Link to={`/datasets/${p.dataset.id}`} className="text-accent hover:underline">{p.dataset.title}</Link></KeyValue>
        <KeyValue label="Source organisation">{p.dataset.provider}</KeyValue>
        <KeyValue label="Original source">
          <a href={p.dataset.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 break-all text-accent hover:underline">
            {p.dataset.source_url.replace(/^https?:\/\//, '').slice(0, 64)} <ExternalLink size={11} aria-hidden />
          </a>
        </KeyValue>
        {p.source_table && <KeyValue label="Source table">{p.source_table}</KeyValue>}
        <KeyValue label="Unit">{p.unit}{p.price_basis ? ` · ${p.price_basis} prices` : ''}</KeyValue>
        {p.base_year && <KeyValue label="Base year">{p.base_year}</KeyValue>}
        <KeyValue label="Reporting periods">{p.reporting_periods.length > 6 ? `${p.reporting_periods[0]} – ${p.reporting_periods[p.reporting_periods.length - 1]} (${p.reporting_periods.length})` : p.reporting_periods.join(', ')}</KeyValue>
        <KeyValue label="Geographic resolution">{p.geographic_resolution.map((l) => LEVEL_NAME[l]).join(', ')}
          {p.unavailable_levels.length > 0 && <span className="text-ink-3"> · not published for {p.unavailable_levels.map((l) => LEVEL_NAME[l].toLowerCase()).join(', ')}</span>}</KeyValue>
        {Object.entries(p.coverage).map(([lvl, c]) => c && (
          <KeyValue key={lvl} label={`Coverage: ${LEVEL_NAME[lvl]}`}>
            <span className="num">{c.regions}</span> of <span className="num">{c.expected_regions}</span>{c.missing_regions > 0 && <span className="text-ink-3"> · {c.missing_regions} without a value</span>}
          </KeyValue>
        ))}
        {Object.keys(p.revision_stages).length > 0 && (
          <KeyValue label="Revision stages">{Object.entries(p.revision_stages).map(([k, n]) => `${k.replace(' Estimates', '')} (${n})`).join(', ')}</KeyValue>
        )}
        <KeyValue label="Last updated in INDIQ">{formatDateTime(p.last_updated)}{p.version && <span className="text-ink-3"> · version {p.version.number}</span>}</KeyValue>
        <KeyValue label="Licence">{p.dataset.license_name}</KeyValue>
      </dl>
      {!compact && (
        <div className="space-y-3 border-t border-line px-4 py-3 text-[12.5px] text-ink-2">
          {p.methodology && <p><span className="font-medium text-ink-1">Methodology. </span>{p.methodology}</p>}
          {p.dataset.caveats.length > 0 && (
            <ul className="space-y-1">
              {p.dataset.caveats.map((c) => <li key={c} className="flex gap-1.5"><TriangleAlert size={13} className="mt-0.5 shrink-0 text-warning" aria-hidden />{c}</li>)}
            </ul>
          )}
          {p.version && (
            <div>
              <p className="mb-1 flex items-center gap-1.5 font-medium text-ink-1"><FileText size={13} aria-hidden /> Validation of the latest version</p>
              <ul className="space-y-0.5 text-[12px]">
                {p.version.checks.filter((c) => !c.name.startsWith('schema.columns')).map((c) => (
                  <li key={c.name} className="flex gap-1.5"><CheckCircle2 size={12} className={c.passed ? 'mt-0.5 text-good' : 'mt-0.5 text-critical'} aria-hidden />{c.detail}</li>
                ))}
                {issues.length > 0 && <li className="text-ink-3">Logged issues: {issues.map(([k, n]) => `${k.replaceAll('_', ' ')} (${formatNumber(n)})`).join(', ')}</li>}
              </ul>
            </div>
          )}
          <p className="text-[11.5px] text-ink-3">{p.dataset.attribution}</p>
        </div>
      )}
    </section>
  )
}
