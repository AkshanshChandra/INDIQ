import { ArrowLeft, Database, FlaskConical, MapPin } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'

import { useDataset, useIndicators, useInsight } from '@/api/hooks'
import { BarList } from '@/components/charts/BarList'
import { ChartFrame } from '@/components/charts/ChartFrame'
import { TimeSeriesChart } from '@/components/charts/TimeSeriesChart'
import { KIND } from '@/components/datasets/InsightCard'
import { Badge } from '@/components/ui/Badge'
import { buttonClass } from '@/components/ui/Button'
import { KeyValue } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import { aqiCategory } from '@/utils/colors'
import { formatDate, formatDateTime, formatNumber } from '@/utils/format'

export default function InsightDetail() {
  const { id } = useParams()
  const q = useInsight(id)
  const i = q.data
  const ds = useDataset(i?.dataset_id)
  const indicators = useIndicators()
  if (q.isLoading) return <div className="space-y-4"><Skeleton className="h-10 w-2/3" /><Skeleton className="h-72" /></div>
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  if (!i) return null
  const ind = indicators.data?.find((x) => x.id === i.indicator_id)
  const series = i.evidence.series as { year: number; value: number }[] | undefined
  const ranking = i.evidence.ranking as { region_id: string; name: string; value?: number; aqi?: number; state?: string }[] | undefined
  const K = KIND[i.kind]
  const baseline = i.evidence.baseline_mean_mm as number | undefined
  const scalar = Object.entries(i.evidence).filter(([, v]) => typeof v === 'number' || typeof v === 'string')

  return (
    <article className="mx-auto max-w-4xl space-y-6">
      <Link to="/insights" className="inline-flex items-center gap-1.5 text-[12.5px] text-ink-3 hover:text-ink-1"><ArrowLeft size={13} aria-hidden /> All insights</Link>
      <header>
        <div className="flex flex-wrap gap-2"><Badge tone="accent" icon={<K.icon size={11} aria-hidden />}>{K.label}</Badge><Badge>{formatDate(i.period_start)} – {formatDate(i.period_end)}</Badge></div>
        <h1 className="mt-3 text-[26px] leading-tight font-semibold tracking-[-0.025em] text-ink-1">{i.title}</h1>
        <p className="mt-3 text-[15px] leading-relaxed text-ink-2">{i.summary}</p>
      </header>

      {series && series.length > 1 && (
        <ChartFrame title={`Evidence: ${ind?.name ?? i.indicator_id}`} subtitle={baseline ? 'Dashed line: baseline mean used by the rule' : undefined} data={series.map((p) => ({ year: p.year, value: p.value, unit: ind?.unit }))}>
          <TimeSeriesChart unit={ind?.unit ?? ''} granularity="year" reference={baseline ? { value: baseline, label: 'baseline mean' } : undefined}
            series={[{ key: 'v', label: i.region_name ?? 'Value', colorIndex: i.direction === 'down' ? 1 : 0, points: series.map((p) => ({ t: `${p.year}-01-01T00:00:00Z`, value: p.value })) }]} />
        </ChartFrame>
      )}
      {ranking && (
        <ChartFrame title="Evidence: ranking" data={ranking as unknown as Record<string, unknown>[]} height={Math.min(520, 40 + ranking.length * 30)}>
          <div className="h-full overflow-y-auto px-2"><BarList unit={ind?.unit === 'index' ? '' : ind?.unit} items={ranking.slice(0, 15).map((r) => ({
            key: r.region_id, label: r.state ? `${r.name}, ${r.state}` : r.name, value: (r.value ?? r.aqi) as number,
            color: i.indicator_id === 'aqi' ? aqiCategory(r.aqi ?? r.value)?.color : 'var(--series-1)' }))} /></div>
        </ChartFrame>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        <section className="panel p-4">
          <h2 className="mb-2 flex items-center gap-1.5 text-[13.5px] font-semibold"><FlaskConical size={14} className="text-accent" aria-hidden /> Calculation method</h2>
          <p className="text-[13px] leading-relaxed text-ink-2">{i.method}</p>
          {scalar.length > 0 && <dl className="mt-3">{scalar.map(([k, v]) => <KeyValue key={k} label={k.replace(/_/g, ' ')} mono>{typeof v === 'number' ? formatNumber(v, { maximumFractionDigits: 3 }) : String(v)}</KeyValue>)}</dl>}
        </section>
        <section className="panel p-4">
          <h2 className="mb-2 flex items-center gap-1.5 text-[13.5px] font-semibold"><Database size={14} className="text-accent" aria-hidden /> Source</h2>
          <dl>
            <KeyValue label="Dataset">{ds.data ? <Link className="text-accent hover:underline" to={`/datasets/${ds.data.id}`}>{ds.data.title}</Link> : i.dataset_id}</KeyValue>
            <KeyValue label="Indicator">{ind?.name ?? i.indicator_id}</KeyValue>
            <KeyValue label="Attribution">{ds.data?.attribution ?? '—'}</KeyValue>
            <KeyValue label="Generated">{formatDateTime(i.generated_at)}</KeyValue>
            <KeyValue label="Rule" mono>{i.rule}</KeyValue>
          </dl>
          {i.region_id && <Link to={`/explore?region=${i.region_id}&indicator=${i.indicator_id}`} className={buttonClass('secondary', 'sm', 'mt-3')}><MapPin size={13} aria-hidden /> View {i.region_name ?? 'region'} on map</Link>}
        </section>
      </div>
    </article>
  )
}
