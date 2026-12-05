import { ArrowUpRight, Calendar, Globe2, Lock, Scale } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Badge } from '@/components/ui/Badge'
import { QualityBadge } from '@/components/ui/Badges'
import type { DatasetSummary } from '@/types/api'
import { CATEGORY_LABEL, formatDate, formatNumber, FREQUENCY_LABEL, LEVEL_LABEL, timeAgo } from '@/utils/format'

export function DatasetRow({ d }: { d: DatasetSummary }) {
  const years = d.temporal_start && d.temporal_end ? `${new Date(d.temporal_start).getUTCFullYear()}–${new Date(d.temporal_end).getUTCFullYear()}` : 'n/a'
  return (
    <Link to={`/datasets/${d.id}`} className="group block border-b border-line px-5 py-4 transition-colors last:border-0 hover:bg-surface-2/60">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="accent">{CATEGORY_LABEL[d.category] ?? d.category}</Badge>
        {d.integration_status !== 'integrated' && <Badge tone="warning" icon={<Lock size={11} aria-hidden />}>{d.integration_status === 'needs_credentials' ? 'Needs API key' : d.integration_status}</Badge>}
        <QualityBadge score={d.quality_score} grade={d.quality_grade} />
        <span className="ml-auto text-[11.5px] text-ink-3">Updated {timeAgo(d.last_source_update_at ?? d.last_ingested_at)}</span>
      </div>
      <h3 className="mt-2 flex items-start gap-2 text-[15px] font-medium tracking-[-0.01em] text-ink-1">
        <span className="flex-1">{d.title}</span>
        <ArrowUpRight size={16} className="mt-0.5 shrink-0 text-ink-3 group-hover:text-ink-1" aria-hidden />
      </h3>
      <p className="mt-1 line-clamp-2 text-[13px] text-ink-2">{d.summary}</p>
      <dl className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-[12px] text-ink-3">
        <div className="flex items-center gap-1.5"><dt className="sr-only">Provider</dt><dd className="text-ink-2">{d.provider}</dd></div>
        <div className="flex items-center gap-1.5"><Globe2 size={12} aria-hidden /><dt className="sr-only">Coverage</dt><dd>{d.geographic_levels.map((l) => LEVEL_LABEL[l] ?? l).join(', ') || '—'}</dd></div>
        <div className="flex items-center gap-1.5"><Calendar size={12} aria-hidden /><dt className="sr-only">Temporal coverage</dt><dd className="num">{years}</dd></div>
        <div><dt className="sr-only">Frequency</dt><dd>{FREQUENCY_LABEL[d.update_frequency] ?? d.update_frequency}</dd></div>
        <div className="flex items-center gap-1.5"><Scale size={12} aria-hidden /><dt className="sr-only">Licence</dt><dd>{d.license_name}</dd></div>
        <div><dt className="sr-only">Format</dt><dd className="num">{d.source_format}</dd></div>
        <div><dt className="sr-only">Records</dt><dd className="num">{formatNumber(d.record_count)} records</dd></div>
        {d.last_ingested_at && <div className="hidden xl:block"><dt className="sr-only">Last ingested</dt><dd>Ingested {formatDate(d.last_ingested_at)}</dd></div>}
      </dl>
    </Link>
  )
}
