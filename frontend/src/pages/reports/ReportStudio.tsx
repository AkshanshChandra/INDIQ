import { useQuery, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import { AlertTriangle, Check, Circle, Download, Eye, FileText, Loader2, Trash2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { downloadReport, type ReportItem, type ReportOptions, type ReportPlan, reports } from '@/api/ai'
import { Badge } from '@/components/ui/Badge'
import { buttonClass } from '@/components/ui/Button'
import { PageHeader, PanelHeader } from '@/components/ui/Section'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState } from '@/components/ui/States'
import { timeAgo } from '@/utils/format'

const EXAMPLES = [
  'Generate a detailed economic report for Maharashtra',
  'Prepare a district-wise development report for Uttar Pradesh',
  'Create an air-quality report for Delhi covering the last 12 months',
  'Compare agricultural and economic performance of Punjab and Haryana',
  'Generate a comprehensive India development report',
  'Analyse the economic performance of Gujarat over the last five years',
]
const STATUS_TONE: Record<ReportItem['status'], 'neutral' | 'good' | 'warning' | 'critical' | 'accent'> = {
  queued: 'neutral', running: 'accent', succeeded: 'good', failed: 'critical', cancelled: 'neutral', expired: 'neutral',
}

export default function ReportStudio() {
  const { id } = useParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const meta = useQuery({ queryKey: ['report-options'], queryFn: reports.options, staleTime: Infinity })
  const history = useQuery({ queryKey: ['reports'], queryFn: reports.list, refetchInterval: (q) => (q.state.data?.items.some((r) => r.status === 'queued' || r.status === 'running') ? 3000 : false) })
  const [request, setRequest] = useState('')
  const [type, setType] = useState('')
  const [depth, setDepth] = useState<'auto' | 'summary' | 'standard' | 'detailed'>('auto')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [plan, setPlan] = useState<ReportPlan | null>(null)
  const [planning, setPlanning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const prepare = async (opts?: ReportOptions) => {
    setPlanning(true)
    setError(null)
    try {
      const res = await reports.plan(opts ?? {
        request, report_type: type || null, depth: depth === 'auto' ? null : depth,
        start_year: from ? Number(from) : null, end_year: to ? Number(to) : null,
      })
      setPlan(res.plan)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setPlanning(false)
    }
  }

  const generate = async () => {
    if (!plan) return
    setSubmitting(true)
    setError(null)
    try {
      const r = await reports.generate(plan, request)
      setPlan(null)
      qc.invalidateQueries({ queryKey: ['reports'] })
      navigate(`/reports/${r.id}`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSubmitting(false)
    }
  }

  const toggleIndicator = (iid: string) => plan && setPlan({ ...plan, indicators: plan.indicators.filter((i) => i.id !== iid) })
  const toggleSection = (sid: string) => plan && setPlan({ ...plan, sections: plan.sections.filter((s) => s.id !== sid || ['executive_summary', 'limitations', 'sources'].includes(s.id)) })

  return (
    <div className="space-y-6">
      <PageHeader title="Report Studio"
        description="Describe the report you need. INDIQ plans it against the data it actually stores, shows you what is available and missing, then builds a branded PDF with charts, maps, sources and methodology." />

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-6">
          <section className="panel" aria-labelledby="req-h">
            <PanelHeader title={<span id="req-h">New report</span>} />
            <div className="space-y-4 p-4">
              <div>
                <label htmlFor="report-request" className="mb-1.5 block text-[13px] font-medium text-ink-2">What should the report cover?</label>
                <textarea id="report-request" value={request} onChange={(e) => setRequest(e.target.value)} rows={3} maxLength={1500}
                  placeholder="e.g. Prepare a district-wise development report for Uttar Pradesh"
                  className="w-full resize-y rounded-[6px] border border-line-strong bg-surface-1 px-3 py-2 text-[14px] text-ink-1 outline-none placeholder:text-ink-3 focus:border-accent" />
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {EXAMPLES.map((ex) => (
                    <button key={ex} type="button" onClick={() => setRequest(ex)} className="rounded-[6px] border border-line px-2.5 py-1 text-left text-[12px] text-ink-2 hover:border-line-strong hover:text-ink-1">{ex}</button>
                  ))}
                </div>
              </div>
              <div className="grid gap-4 sm:grid-cols-[1fr_auto]">
                <div className="grid gap-3 sm:grid-cols-3">
                  <label className="text-[12.5px] text-ink-2">Report type
                    <select value={type} onChange={(e) => setType(e.target.value)} className="mt-1 h-9 w-full rounded-[6px] border border-line-strong bg-surface-1 px-2 text-[13px] text-ink-1">
                      <option value="">From the request</option>
                      {meta.data?.report_types.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
                    </select>
                  </label>
                  <label className="text-[12.5px] text-ink-2">From year
                    <input value={from} onChange={(e) => setFrom(e.target.value.replace(/\D/g, '').slice(0, 4))} inputMode="numeric" placeholder="Any" className="mt-1 h-9 w-full rounded-[6px] border border-line-strong bg-surface-1 px-2.5 text-[13px]" />
                  </label>
                  <label className="text-[12.5px] text-ink-2">To year
                    <input value={to} onChange={(e) => setTo(e.target.value.replace(/\D/g, '').slice(0, 4))} inputMode="numeric" placeholder="Latest" className="mt-1 h-9 w-full rounded-[6px] border border-line-strong bg-surface-1 px-2.5 text-[13px]" />
                  </label>
                </div>
                <div className="text-[12.5px] text-ink-2">Depth
                  <div className="mt-1"><Segmented label="Report depth" size="sm" value={depth} onChange={setDepth}
                    options={[{ value: 'auto', label: 'Auto' }, { value: 'summary', label: 'Summary' }, { value: 'standard', label: 'Standard' }, { value: 'detailed', label: 'Detailed' }]} /></div>
                </div>
              </div>
              {error && <p role="alert" className="text-[13px] text-critical">{error}</p>}
              <div className="flex items-center gap-3">
                <button type="button" onClick={() => prepare()} disabled={planning || request.trim().length < 3} className={buttonClass('primary', 'md')}>
                  {planning ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <FileText size={15} aria-hidden />} Prepare plan
                </button>
                <span className="text-[12px] text-ink-3">Nothing is generated until you confirm the plan.</span>
              </div>
            </div>
          </section>

          {plan && <PlanPreview plan={plan} onRemoveIndicator={toggleIndicator} onRemoveSection={toggleSection} onGenerate={generate} submitting={submitting} onClose={() => setPlan(null)} />}
          {id && <ReportProgress key={id} id={id} stages={meta.data?.stages ?? []} />}
        </div>

        <section className="panel" aria-labelledby="hist-h">
          <PanelHeader title={<span id="hist-h">Your reports</span>} description={meta.data ? `Kept for ${meta.data.retention_days} days, in this browser only` : undefined} />
          {history.data?.items.length ? (
            <ul className="divide-y divide-line">
              {history.data.items.map((r) => (
                <li key={r.id} className={clsx('px-4 py-3', r.id === id && 'bg-surface-2')}>
                  <Link to={`/reports/${r.id}`} className="block text-[13px] leading-snug font-medium text-ink-1 hover:text-accent">{r.title}</Link>
                  <p className="mt-0.5 text-[11.5px] text-ink-3">{r.type_label} · {r.scope} · {timeAgo(r.created_at)}</p>
                  <div className="mt-1.5 flex items-center gap-2">
                    <Badge tone={STATUS_TONE[r.status]}>{r.status === 'running' ? (meta.data?.stages.find((s) => s.id === r.stage)?.label ?? 'Running') : r.status}</Badge>
                    {r.page_count && <span className="text-[11.5px] text-ink-3">{r.page_count} pages</span>}
                    <span className="ml-auto flex gap-1">
                      {r.downloadable && <button type="button" onClick={() => downloadReport(r.id, r.title)} className="grid size-7 place-items-center rounded-[6px] text-ink-3 hover:bg-surface-2 hover:text-ink-1" aria-label={`Download ${r.title}`}><Download size={14} /></button>}
                      <button type="button" onClick={async () => { await reports.remove(r.id); qc.invalidateQueries({ queryKey: ['reports'] }); if (r.id === id) navigate('/reports') }}
                        className="grid size-7 place-items-center rounded-[6px] text-ink-3 hover:bg-surface-2 hover:text-critical" aria-label={`Delete ${r.title}`}><Trash2 size={14} /></button>
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="No reports yet" className="m-4">Reports you generate appear here.</EmptyState>}
        </section>
      </div>
    </div>
  )
}

function PlanPreview({ plan, onRemoveIndicator, onRemoveSection, onGenerate, submitting, onClose }: {
  plan: ReportPlan; onRemoveIndicator: (id: string) => void; onRemoveSection: (id: string) => void; onGenerate: () => void; submitting: boolean; onClose: () => void
}) {
  return (
    <section className="panel" aria-labelledby="plan-h">
      <div className="flex items-start justify-between gap-3 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <h2 id="plan-h" className="text-[15px] font-semibold text-ink-1">{plan.title}</h2>
          <p className="mt-0.5 text-[12.5px] text-ink-3">{plan.scope_label} · {plan.period_label} · {plan.depth} · {plan.indicators.length} indicators</p>
        </div>
        <button type="button" onClick={onClose} className="grid size-7 shrink-0 place-items-center rounded-[6px] text-ink-3 hover:bg-surface-2" aria-label="Discard plan"><X size={15} /></button>
      </div>
      <div className="space-y-4 p-4 text-[13px]">
        <p className="text-ink-2">
          Request read by {plan.interpreter === 'gemini' ? 'Gemini' : plan.interpreter === 'rules' ? 'INDIQ rules (no AI)' : 'your choices'}.
          {' '}Narrative: {plan.narrative === 'gemini' ? 'written by Gemini from the retrieved data, then figure-checked.' : 'data-only sentences (AI not configured).'}
        </p>
        {plan.warnings.length > 0 && (
          <ul className="space-y-1.5">{plan.warnings.map((w) => <li key={w} className="flex gap-2 text-ink-2"><AlertTriangle size={14} className="mt-0.5 shrink-0 text-warning" aria-hidden />{w}</li>)}</ul>
        )}
        <div>
          <h3 className="mb-1.5 text-[12.5px] font-medium text-ink-3">Indicators (remove any you do not need)</h3>
          <ul className="divide-y divide-line rounded-[6px] border border-line">
            {plan.indicators.map((i) => (
              <li key={i.id} className="flex items-center gap-3 px-3 py-2">
                <span className="min-w-0 flex-1"><span className="block truncate text-ink-1">{i.name}</span><span className="text-[11.5px] text-ink-3">{i.publisher} · {i.value_kind}{i.note ? ` · ${i.note}` : ''}</span></span>
                {i.status === 'partial' && <Badge tone="warning">partial</Badge>}
                <button type="button" onClick={() => onRemoveIndicator(i.id)} className="grid size-7 place-items-center rounded-[6px] text-ink-3 hover:bg-surface-2" aria-label={`Remove ${i.name}`}><X size={13} /></button>
              </li>
            ))}
          </ul>
        </div>
        {plan.missing.length > 0 && (
          <div>
            <h3 className="mb-1.5 text-[12.5px] font-medium text-ink-3">Not available in INDIQ</h3>
            <ul className="space-y-1 text-ink-2">{plan.missing.map((m) => <li key={m.indicator}><span className="text-ink-1">{m.indicator}</span>: {m.reason}</li>)}</ul>
          </div>
        )}
        <div>
          <h3 className="mb-1.5 text-[12.5px] font-medium text-ink-3">Sections</h3>
          <div className="flex flex-wrap gap-1.5">
            {plan.sections.map((s) => {
              const fixed = ['executive_summary', 'limitations', 'sources'].includes(s.id)
              return <span key={s.id} className="inline-flex items-center gap-1 rounded-[4px] bg-surface-2 py-0.5 pr-1 pl-2 text-[12px] text-ink-2">{s.label}
                {!fixed && <button type="button" onClick={() => onRemoveSection(s.id)} className="grid size-4 place-items-center rounded-[3px] hover:bg-surface-3" aria-label={`Remove section ${s.label}`}><X size={10} /></button>}</span>
            })}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
          <button type="button" onClick={onGenerate} disabled={!plan.ready || !plan.indicators.length || submitting} className={buttonClass('primary', 'md')}>
            {submitting ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <FileText size={15} aria-hidden />} Generate PDF
          </button>
          <span className="text-[12px] text-ink-3">Runs in the background; you can keep using INDIQ.</span>
        </div>
      </div>
    </section>
  )
}

function ReportProgress({ id, stages }: { id: string; stages: { id: string; label: string }[] }) {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['report', id], queryFn: () => reports.get(id),
    refetchInterval: (s) => (s.state.data && ['queued', 'running'].includes(s.state.data.status) ? 1500 : false) })
  const [preview, setPreview] = useState<string | null>(null)
  const scrolled = useRef(false)
  const panel = (el: HTMLElement | null) => { if (el && !scrolled.current) { scrolled.current = true; el.scrollIntoView({ behavior: 'smooth', block: 'nearest' }) } }
  const r = q.data
  useEffect(() => { if (r && !['queued', 'running'].includes(r.status)) qc.invalidateQueries({ queryKey: ['reports'] }) }, [r?.status]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])
  if (q.isError) return <section className="panel p-4 text-[13px] text-ink-2">This report was not found. It may have been deleted, or created in another browser.</section>
  if (!r) return null
  const reached = new Set(r.stages.map((s) => s.stage))
  const active = ['queued', 'running'].includes(r.status)
  const openPreview = async () => setPreview(URL.createObjectURL(await reports.pdf(id, true)))
  return (
    <section ref={panel} className="panel scroll-mt-20" aria-labelledby="prog-h">
      <div className="flex items-start justify-between gap-3 border-b border-line px-4 py-3">
        <div className="min-w-0">
          <h2 id="prog-h" className="text-[15px] font-semibold text-ink-1">{r.title}</h2>
          <p className="mt-0.5 text-[12.5px] text-ink-3">{r.type_label} · {r.scope} · {r.period}</p>
        </div>
        <Badge tone={STATUS_TONE[r.status]}>{r.status}</Badge>
      </div>
      <div className="grid gap-6 p-4 md:grid-cols-[240px_1fr]">
        <ol className="space-y-2 text-[13px]" aria-label="Generation progress">
          {stages.map((s) => {
            const done = reached.has(s.id) && (s.id !== r.stage || r.status === 'succeeded')
            const current = s.id === r.stage && r.status === 'running'
            const detail = r.stages.find((x) => x.stage === s.id)?.detail
            return (
              <li key={s.id} className="flex gap-2">
                {done ? <Check size={15} className="mt-0.5 shrink-0 text-good" aria-hidden /> : current ? <Loader2 size={15} className="mt-0.5 shrink-0 animate-spin text-accent" aria-hidden />
                  : <Circle size={15} className="mt-0.5 shrink-0 text-line-strong" aria-hidden />}
                <span className="min-w-0"><span className={clsx(done || current ? 'text-ink-1' : 'text-ink-3')}>{s.label}</span>
                  {detail && (done || current) && <span className="block truncate text-[11.5px] text-ink-3">{detail}</span>}</span>
              </li>
            )
          })}
        </ol>
        <div className="space-y-3 text-[13px]">
          {active && <p className="text-ink-2">The report is being built from INDIQ's data. This page updates as each stage completes.</p>}
          {active && <button type="button" onClick={async () => { await reports.cancel(id); q.refetch() }} className={buttonClass('secondary', 'sm')}>Cancel</button>}
          {r.status === 'failed' && <p role="alert" className="flex gap-2 text-critical"><AlertTriangle size={15} className="mt-0.5 shrink-0" aria-hidden />{r.error ?? 'The report could not be generated.'}</p>}
          {r.status === 'cancelled' && <p className="text-ink-2">This report was cancelled.</p>}
          {r.status === 'expired' && <p className="text-ink-2">This PDF was deleted after the retention period. Generate it again for current data.</p>}
          {r.status === 'succeeded' && (
            <>
              <p className="text-ink-2">{r.page_count} pages · {((r.file_bytes ?? 0) / 1024 / 1024).toFixed(1)} MB · narrative {r.narrative === 'gemini' ? 'by Gemini (figure-checked)' : 'data-only'} ·
                {' '}available until {r.expires_at ? new Date(r.expires_at).toLocaleDateString() : '—'}</p>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => downloadReport(r.id, r.title)} className={buttonClass('primary', 'md')}><Download size={15} aria-hidden /> Download PDF</button>
                <button type="button" onClick={openPreview} className={buttonClass('secondary', 'md')}><Eye size={15} aria-hidden /> Preview</button>
              </div>
              {preview && <iframe title={`Preview of ${r.title}`} src={preview} className="h-[640px] w-full rounded-[6px] border border-line bg-white" />}
            </>
          )}
        </div>
      </div>
    </section>
  )
}
