import { useQuery, useQueryClient } from '@tanstack/react-query'
import { clsx } from 'clsx'
import {
  AlertTriangle, ArrowUp, Check, ChevronDown, Copy, ExternalLink, FileText, Loader2, MessageSquarePlus, PanelLeft, RotateCcw, Search, ShieldCheck, Square, Trash2, X,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import { ai, type AIMessage, type AISource, type Conversation, type ConversationDetail, streamChat } from '@/api/ai'
import { ArtifactView } from '@/components/ai/ArtifactView'
import { Markdown } from '@/components/ai/Markdown'
import { buttonClass } from '@/components/ui/Button'
import { timeAgo } from '@/utils/format'

const SUGGESTIONS: { label: string; prompt: string; to?: string }[] = [
  { label: "Analyse India's economic performance", prompt: "Analyse India's economic performance: GDP, real growth and the sector mix, using the latest official figures." },
  { label: 'Compare Maharashtra and Gujarat', prompt: 'Compare Maharashtra and Gujarat on GSDP, per capita income, growth and unemployment.' },
  { label: "Explore India's air quality trends", prompt: 'Which states and cities have the highest air pollution in the readings INDIQ has, and how has it changed?' },
  { label: 'Identify regional development disparities', prompt: 'Where are the largest regional disparities in multidimensional poverty across states?' },
  { label: 'Analyse agricultural production across states', prompt: 'Analyse agriculture across states: which states have the largest agricultural GVA and how has it grown?' },
  { label: 'Compare district-level indicators', prompt: 'Which districts of Uttar Pradesh have the highest multidimensional poverty, and how wide is the gap?' },
  { label: 'Largest per capita income changes', prompt: 'Which states had the largest increase in per capita income over the last five years INDIQ stores?' },
  { label: 'Generate a report on a region', prompt: '', to: '/reports' },
]

interface Pending { question: string; text: string; tools: { name: string; label: string; state: string; error?: string }[]; error?: { code: string; message: string } }

export default function Intelligence() {
  const { id } = useParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const status = useQuery({ queryKey: ['ai-status'], queryFn: ai.status, staleTime: 60_000 })
  const [q, setQ] = useState('')
  const list = useQuery({ queryKey: ['ai-conversations', q], queryFn: () => ai.conversations(q || undefined) })
  const conv = useQuery({ queryKey: ['ai-conversation', id], queryFn: () => ai.conversation(id!), enabled: !!id })
  const [pending, setPending] = useState<Pending | null>(null)
  const [draft, setDraft] = useState('')
  const [sidebar, setSidebar] = useState(false)
  const abort = useRef<AbortController | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const convId = useRef<string | null>(id ?? null)
  useEffect(() => { convId.current = id ?? null }, [id])

  const messages = conv.data?.messages ?? []
  const enabled = status.data?.enabled ?? false
  const busy = pending !== null && !pending.error

  useEffect(() => {
    if (messages.length || pending) scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' })
  }, [messages.length, pending])

  const send = useCallback(async (text: string, regenerate = false) => {
    if (busy || (!regenerate && text.trim().length < 2)) return
    const controller = new AbortController()
    abort.current = controller
    setPending({ question: regenerate ? '' : text.trim(), text: '', tools: [] })
    setDraft('')
    if (regenerate && convId.current) {
      qc.setQueryData(['ai-conversation', convId.current], (old: ConversationDetail | undefined) => old ? { ...old, messages: old.messages.slice(0, old.messages.map((m) => m.role).lastIndexOf('user') + 1) } : old)
    }
    try {
      await streamChat({ conversation_id: convId.current, message: text, regenerate }, (e) => {
        if (e.event === 'conversation' && !convId.current) {
          convId.current = e.data.id
          navigate(`/intelligence/${e.data.id}`, { replace: true })
        } else if (e.event === 'delta') setPending((p) => p && { ...p, text: p.text + e.data.text })
        else if (e.event === 'reset') setPending((p) => p && { ...p, text: '' })
        else if (e.event === 'tool') setPending((p) => {
          if (!p) return p
          const rest = p.tools.filter((t) => !(t.name === e.data.name && t.state === 'running'))
          return { ...p, tools: [...rest, e.data] }
        })
        else if (e.event === 'error') setPending((p) => p && { ...p, error: e.data })
        else if (e.event === 'done') setPending(null)
      }, controller.signal)
    } catch (err) {
      if ((err as Error).name !== 'AbortError') setPending((p) => p && { ...p, error: { code: 'network', message: (err as Error).message } })
      else setPending(null)
    } finally {
      abort.current = null
      await qc.invalidateQueries({ queryKey: ['ai-conversation', convId.current] })
      qc.invalidateQueries({ queryKey: ['ai-conversations'] })
      setPending((p) => (p?.error ? p : null))
    }
  }, [busy, navigate, qc])

  const newChat = () => { abort.current?.abort(); setPending(null); convId.current = null; navigate('/intelligence'); setSidebar(false) }
  const remove = async (c: Conversation) => {
    await ai.remove(c.id)
    qc.invalidateQueries({ queryKey: ['ai-conversations'] })
    if (c.id === id) newChat()
  }
  const clear = async () => {
    if (!id) return
    await ai.clear(id)
    qc.invalidateQueries({ queryKey: ['ai-conversation', id] })
  }
  const lastAssistant = [...messages].reverse().find((m) => m.role === 'assistant')

  return (
    <div className="flex h-[calc(100dvh-112px)] bg-bg lg:h-[calc(100dvh-56px)]">
      {/* conversation history */}
      <aside className={clsx('absolute inset-y-0 left-0 z-30 w-[280px] flex-col border-r border-line bg-surface-1 md:static md:z-auto md:flex md:w-[264px]', sidebar ? 'flex' : 'hidden')}
        aria-label="Conversations">
        <div className="flex items-center gap-2 border-b border-line p-3">
          <button type="button" onClick={newChat} className={clsx(buttonClass('secondary', 'md'), 'flex-1 justify-start')}><MessageSquarePlus size={15} aria-hidden /> New conversation</button>
          <button type="button" onClick={() => setSidebar(false)} className="grid size-8 place-items-center rounded-[6px] text-ink-3 hover:bg-surface-2 md:hidden" aria-label="Close conversations"><X size={16} /></button>
        </div>
        <label className="mx-3 mt-3 flex h-8 items-center gap-2 rounded-[6px] bg-surface-2 px-2.5 text-[13px] text-ink-3">
          <Search size={14} aria-hidden />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search conversations" className="min-w-0 flex-1 bg-transparent text-ink-1 outline-none placeholder:text-ink-3" />
        </label>
        <ul className="mt-2 min-h-0 flex-1 overflow-y-auto px-2 pb-3">
          {list.data?.items.map((c) => (
            <li key={c.id} className="group relative">
              <Link to={`/intelligence/${c.id}`} onClick={() => setSidebar(false)} aria-current={c.id === id ? 'page' : undefined}
                className={clsx('block rounded-[6px] py-2 pr-8 pl-2.5 text-[13px]', c.id === id ? 'bg-surface-2 text-ink-1' : 'text-ink-2 hover:bg-surface-2')}>
                <span className="block truncate">{c.title}</span>
                <span className="text-[11.5px] text-ink-3">{timeAgo(c.updated_at)}</span>
              </Link>
              <button type="button" onClick={() => remove(c)} aria-label={`Delete conversation ${c.title}`}
                className="absolute top-2 right-1.5 grid size-7 place-items-center rounded-[6px] text-ink-3 opacity-0 group-hover:opacity-100 hover:bg-surface-3 hover:text-critical focus-visible:opacity-100">
                <Trash2 size={13} />
              </button>
            </li>
          ))}
          {list.data && !list.data.items.length && <li className="px-2.5 py-3 text-[12.5px] text-ink-3">{q ? 'No matching conversations.' : 'Your conversations appear here. They are kept in this browser only.'}</li>}
        </ul>
      </aside>

      <section className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-12 shrink-0 items-center gap-2 border-b border-line bg-surface-1 px-3 md:px-5">
          <button type="button" onClick={() => setSidebar(true)} className="grid size-8 place-items-center rounded-[6px] text-ink-2 hover:bg-surface-2 md:hidden" aria-label="Show conversations"><PanelLeft size={16} /></button>
          <h1 className="min-w-0 flex-1 truncate text-[14px] font-semibold text-ink-1">{conv.data?.title ?? 'INDIQ Intelligence'}</h1>
          {status.data?.model && <span className="hidden text-[12px] text-ink-3 sm:inline">Gemini · {status.data.model}</span>}
          {id && messages.length > 0 && <button type="button" onClick={clear} disabled={busy} className={buttonClass('ghost', 'sm')}>Clear</button>}
        </header>

        <div ref={scroller} className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto w-full max-w-[800px] px-4 pt-6 pb-10 md:px-6">
            {!id && !pending && <Welcome enabled={enabled} loading={status.isLoading} onPick={(s) => (s.to ? navigate(s.to) : send(s.prompt))} />}
            {conv.isError && <p className="text-[13px] text-critical">This conversation could not be loaded.</p>}
            <div className="space-y-8">
              {messages.map((m) => m.role === 'user'
                ? <UserBubble key={m.id} text={m.content} at={m.created_at} />
                : <AssistantMessage key={m.id} m={m} canRegenerate={m.id === lastAssistant?.id && !busy && enabled} onRegenerate={() => send('', true)} onFollowUp={(t) => send(t)} />)}
              {pending && (
                <>
                  {pending.question && <UserBubble text={pending.question} />}
                  <PendingAnswer p={pending} onRetry={() => { setPending(null); send(pending.question || '', !pending.question) }} />
                </>
              )}
            </div>
          </div>
        </div>

        <Composer value={draft} onChange={setDraft} onSend={() => send(draft)} busy={busy} disabled={!enabled}
          onStop={() => abort.current?.abort()} />
      </section>
    </div>
  )
}

function Welcome({ enabled, loading, onPick }: { enabled: boolean; loading: boolean; onPick: (s: (typeof SUGGESTIONS)[number]) => void }) {
  return (
    <div className="pt-4 pb-10 md:pt-10">
      <p className="text-[13px] font-medium text-ink-3">INDIQ Intelligence</p>
      <h2 className="mt-1 text-[24px] leading-tight font-semibold tracking-[-0.015em] text-ink-1">Ask about India's data</h2>
      <p className="mt-2 max-w-[62ch] text-[14.5px] leading-relaxed text-ink-2">
        An analyst that answers only from INDIQ's official datasets: state economies, labour, industry, household surveys, poverty, census, rainfall and air quality.
        Every answer shows its charts, sources and periods, and says what is not available.
      </p>
      {!loading && !enabled && (
        <div className="mt-5 flex gap-2.5 rounded-[8px] border border-warning/30 bg-warning/5 px-4 py-3 text-[13px] text-ink-2">
          <AlertTriangle size={16} className="mt-0.5 shrink-0 text-warning" aria-hidden />
          <span>The AI analyst is not configured on this server yet (no Gemini API key). You can still browse the data, and <Link to="/reports" className="text-accent hover:underline">Report Studio</Link> builds data-only reports.</span>
        </div>
      )}
      <div className="mt-7 grid gap-2 sm:grid-cols-2">
        {SUGGESTIONS.map((s) => (
          <button key={s.label} type="button" onClick={() => onPick(s)} disabled={!enabled && !s.to}
            className="flex items-center justify-between gap-3 rounded-[8px] border border-line bg-surface-1 px-3.5 py-3 text-left text-[13.5px] text-ink-1 transition-colors hover:border-line-strong hover:bg-surface-2 disabled:cursor-not-allowed disabled:opacity-50">
            <span>{s.label}</span>{s.to ? <FileText size={15} className="shrink-0 text-ink-3" aria-hidden /> : <ArrowUp size={15} className="shrink-0 rotate-45 text-ink-3" aria-hidden />}
          </button>
        ))}
      </div>
    </div>
  )
}

function UserBubble({ text, at }: { text: string; at?: string }) {
  return (
    <div className="flex flex-col items-end">
      <div className="max-w-[85%] rounded-[8px] bg-surface-3 px-3.5 py-2.5 text-[14px] leading-relaxed whitespace-pre-wrap text-ink-1">{text}</div>
      {at && <time className="mt-1 text-[11px] text-ink-3" dateTime={at}>{new Date(at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time>}
    </div>
  )
}

function ToolSteps({ tools }: { tools: Pending['tools'] }) {
  if (!tools.length) return null
  return (
    <ol className="mb-3 space-y-1 text-[12.5px]" aria-label="Analysis steps">
      {tools.map((t, i) => (
        <li key={`${t.name}-${i}`} className="flex items-center gap-2 text-ink-3">
          {t.state === 'running' ? <Loader2 size={13} className="animate-spin" aria-hidden /> : t.state === 'error' ? <AlertTriangle size={13} className="text-warning" aria-hidden /> : <Check size={13} className="text-good" aria-hidden />}
          <span className={t.state === 'running' ? 'text-ink-2' : ''}>{t.label}</span>
          {t.state === 'error' && t.error && <span className="truncate text-ink-3">· {t.error}</span>}
        </li>
      ))}
    </ol>
  )
}

function PendingAnswer({ p, onRetry }: { p: Pending; onRetry: () => void }) {
  return (
    <div aria-live="polite">
      <ToolSteps tools={p.tools} />
      {p.text ? <Markdown text={p.text} /> : !p.error && <p className="flex items-center gap-2 text-[13px] text-ink-3"><Loader2 size={14} className="animate-spin" aria-hidden /> {p.tools.length ? 'Working on the answer…' : 'Reading the question…'}</p>}
      {p.error && (
        <div role="alert" className="mt-3 flex items-start gap-2.5 rounded-[8px] border border-critical/30 bg-critical/5 px-3.5 py-3 text-[13px]">
          <AlertTriangle size={15} className="mt-0.5 shrink-0 text-critical" aria-hidden />
          <div className="flex-1"><p className="text-ink-1">{p.error.message}</p><button type="button" onClick={onRetry} className="mt-1 text-accent hover:underline">Try again</button></div>
        </div>
      )}
    </div>
  )
}

function AssistantMessage({ m, canRegenerate, onRegenerate, onFollowUp }: { m: AIMessage; canRegenerate: boolean; onRegenerate: () => void; onFollowUp: (t: string) => void }) {
  const [copied, setCopied] = useState(false)
  if (m.status === 'error') {
    return (
      <div role="alert" className="flex items-start gap-2.5 rounded-[8px] border border-critical/30 bg-critical/5 px-3.5 py-3 text-[13px]">
        <AlertTriangle size={15} className="mt-0.5 shrink-0 text-critical" aria-hidden />
        <div><p className="text-ink-1">This answer could not be completed. {m.error?.split(': ').slice(1).join(': ')}</p>
          {canRegenerate && <button type="button" onClick={onRegenerate} className="mt-1 text-accent hover:underline">Try again</button>}</div>
      </div>
    )
  }
  const copy = async () => { await navigator.clipboard.writeText(m.content); setCopied(true); setTimeout(() => setCopied(false), 1500) }
  return (
    <article className="min-w-0">
      <Markdown text={m.content} />
      {m.grounding?.status === 'unverified' && (
        <p className="mt-3 flex items-start gap-2 rounded-[6px] bg-warning/8 px-3 py-2 text-[12.5px] text-ink-2">
          <AlertTriangle size={14} className="mt-0.5 shrink-0 text-warning" aria-hidden />
          <span>{m.grounding.unmatched?.length} figure{m.grounding.unmatched?.length === 1 ? '' : 's'} in this answer ({m.grounding.unmatched?.slice(0, 4).join(', ')}) could not be matched to the data INDIQ retrieved. Check them against the sources below.</span>
        </p>
      )}
      {m.artifacts.length > 0 && <div className="mt-4 space-y-3">{m.artifacts.map((a, i) => <ArtifactView key={i} a={a} />)}</div>}
      {(m.sources.length > 0 || m.tools.length > 0) && <SourcesPanel sources={m.sources} m={m} />}
      <div className="mt-2 flex items-center gap-1 text-ink-3">
        <time className="mr-1 text-[11px]" dateTime={m.created_at}>{new Date(m.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time>
        <button type="button" onClick={copy} className="grid size-7 place-items-center rounded-[6px] hover:bg-surface-2 hover:text-ink-1" aria-label="Copy answer" title="Copy">{copied ? <Check size={14} /> : <Copy size={14} />}</button>
        {canRegenerate && <button type="button" onClick={onRegenerate} className="grid size-7 place-items-center rounded-[6px] hover:bg-surface-2 hover:text-ink-1" aria-label="Regenerate answer" title="Regenerate"><RotateCcw size={14} /></button>}
      </div>
      {m.follow_ups.length > 0 && canRegenerate && (
        <div className="mt-3 flex flex-wrap gap-2">
          {m.follow_ups.map((f) => (
            <button key={f} type="button" onClick={() => onFollowUp(f)} className="rounded-[6px] border border-line bg-surface-1 px-3 py-1.5 text-left text-[12.5px] text-ink-2 hover:border-line-strong hover:text-ink-1">{f}</button>
          ))}
        </div>
      )}
    </article>
  )
}

function SourcesPanel({ sources, m }: { sources: AISource[]; m: AIMessage }) {
  const [open, setOpen] = useState(false)
  const kinds = useMemo(() => [...new Set(sources.flatMap((s) => s.value_kinds))], [sources])
  return (
    <div className="mt-4 rounded-[8px] border border-line">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="flex w-full items-center gap-2 px-3.5 py-2.5 text-left text-[13px]">
        {m.grounding?.status === 'verified' ? <ShieldCheck size={15} className="text-good" aria-hidden /> : <FileText size={15} className="text-ink-3" aria-hidden />}
        <span className="font-medium text-ink-1">Sources and methodology</span>
        <span className="truncate text-ink-3">· {sources.length} dataset{sources.length === 1 ? '' : 's'}{kinds.length ? ` · ${kinds.join(', ')}` : ''}</span>
        <ChevronDown size={15} className={clsx('ml-auto shrink-0 text-ink-3 transition-transform', open && 'rotate-180')} aria-hidden />
      </button>
      {open && (
        <div className="space-y-3 border-t border-line px-3.5 py-3 text-[12.5px]">
          {sources.map((s) => (
            <div key={s.dataset_id}>
              <Link to={`/datasets/${s.dataset_id}`} className="font-medium text-ink-1 hover:text-accent">{s.dataset_title}</Link>
              <p className="text-ink-3">{s.publisher}{s.version_number ? ` · stored version ${s.version_number}` : ''}{s.last_updated ? ` · updated ${new Date(s.last_updated).toLocaleDateString()}` : ''}</p>
              <p className="text-ink-2">{[s.periods.length ? `Periods: ${s.periods.slice(0, 6).join(', ')}` : null, s.coverage ? `Coverage: ${s.coverage}` : null, s.value_kinds.length ? `Nature: ${s.value_kinds.join(', ')}` : null].filter(Boolean).join(' · ')}</p>
              {s.source_url && <a href={s.source_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-accent hover:underline">Original source <ExternalLink size={11} aria-hidden /></a>}
            </div>
          ))}
          <div className="border-t border-line pt-2.5 text-ink-3">
            <p>Retrieved with INDIQ's read-only data tools: {[...new Set(m.tools.map((t) => t.name.replace(/_/g, ' ')))].join(', ') || 'none'}.</p>
            <p className="mt-1">Figure check: {m.grounding?.status === 'verified' ? `all ${m.grounding.checked} figures match retrieved data.` : m.grounding?.status === 'unverified' ? `${m.grounding.unmatched?.length} figure(s) could not be matched.` : 'no figures to check.'}
              {' '}Changes, growth rates, averages and correlations are calculated by INDIQ; associations are not evidence of causation.{m.model ? ` Model: ${m.model}.` : ''}</p>
          </div>
        </div>
      )}
    </div>
  )
}

function Composer({ value, onChange, onSend, onStop, busy, disabled }: { value: string; onChange: (v: string) => void; onSend: () => void; onStop: () => void; busy: boolean; disabled: boolean }) {
  const ref = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 180)}px`
  }, [value])
  return (
    <div className="shrink-0 border-t border-line bg-surface-1 px-3 py-3 md:px-5">
      <form onSubmit={(e) => { e.preventDefault(); onSend() }} className="mx-auto flex max-w-[800px] items-end gap-2 rounded-[8px] border border-line-strong bg-surface-1 p-1.5 focus-within:border-accent">
        <label htmlFor="ai-composer" className="sr-only">Ask a question about India's data</label>
        <textarea id="ai-composer" ref={ref} rows={1} value={value} maxLength={2000} disabled={disabled}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); onSend() } }}
          placeholder={disabled ? 'The AI analyst is not configured on this server' : 'Ask about states, districts, the economy, poverty, rainfall or air quality…'}
          className="max-h-[180px] min-h-9 flex-1 resize-none bg-transparent px-2 py-1.5 text-[14px] leading-relaxed text-ink-1 outline-none placeholder:text-ink-3 disabled:cursor-not-allowed" />
        {busy
          ? <button type="button" onClick={onStop} className="grid size-9 shrink-0 place-items-center rounded-[6px] bg-surface-3 text-ink-1 hover:bg-line" aria-label="Stop answering"><Square size={14} /></button>
          : <button type="submit" disabled={disabled || value.trim().length < 2} className="grid size-9 shrink-0 place-items-center rounded-[6px] bg-accent-strong text-accent-ink hover:bg-accent-strong/90 disabled:opacity-40" aria-label="Send"><ArrowUp size={16} /></button>}
      </form>
      <p className="mx-auto mt-1.5 max-w-[800px] px-1 text-[11px] text-ink-3">Answers use INDIQ data only and can still be wrong; check the sources. Enter to send, Shift+Enter for a new line.</p>
    </div>
  )
}
