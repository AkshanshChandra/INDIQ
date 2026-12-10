import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { KeyRound, LogOut, Plus, Search, Sparkles, Star } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { type AdminMeta, type AdminRow, type ArticleState, type BacklogItem, admin, adminKey } from '@/api/articles'
import { ApiError } from '@/api/client'
import { Badge } from '@/components/ui/Badge'
import { Button, buttonClass } from '@/components/ui/Button'
import { PageHeader } from '@/components/ui/Section'
import { SkeletonRows } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import { Tabs } from '@/components/ui/Tabs'
import { formatDate, timeAgo } from '@/utils/format'

export const inputClass = 'h-9 w-full rounded-[6px] border border-line-strong bg-surface-1 px-3 text-[13.5px] text-ink-1 placeholder:text-ink-3 focus:border-accent focus:outline-none'

export const stateTone: Record<ArticleState, 'neutral' | 'warning' | 'good'> = { draft: 'neutral', scheduled: 'warning', published: 'good' }
export const stateLabel: Record<ArticleState, string> = { draft: 'Draft', scheduled: 'Scheduled', published: 'Published' }

/** The admin area uses the existing admin API keys (ADMIN_TOKEN or `python -m app.cli create-api-key`), kept in this tab only. */
export function AdminGate({ children }: { children: (meta: AdminMeta) => ReactNode }) {
  const [key, setKey] = useState(adminKey.get())
  const [input, setInput] = useState('')
  const meta = useQuery({ queryKey: ['admin-meta', key], queryFn: admin.meta, enabled: !!key, retry: false })
  const denied = meta.error instanceof ApiError && (meta.error.status === 401 || meta.error.status === 403)
  if (!key || denied) {
    return (
      <div className="mx-auto mt-10 max-w-md">
        <div className="panel px-6 py-7">
          <KeyRound aria-hidden className="h-5 w-5 text-ink-3" />
          <h1 className="mt-3 text-[20px] font-semibold text-ink-1">Article admin</h1>
          <p className="mt-1.5 text-[13.5px] text-ink-2">Enter an INDIQ admin API key. It is kept for this browser tab only and sent as <code className="num">X-API-Key</code>.</p>
          <form className="mt-5 space-y-3" onSubmit={(e) => { e.preventDefault(); if (input.trim()) { adminKey.set(input.trim()); setKey(input.trim()); setInput('') } }}>
            <label htmlFor="admin-key" className="text-[12.5px] font-medium text-ink-1">Admin API key</label>
            <input id="admin-key" type="password" autoComplete="off" value={input} onChange={(e) => setInput(e.target.value)} className={inputClass} />
            {denied && <p role="alert" className="text-[12.5px] text-critical">That key was not accepted.</p>}
            <Button type="submit" variant="primary" className="w-full">Continue</Button>
          </form>
        </div>
      </div>
    )
  }
  if (meta.isError) return <ErrorState error={meta.error} onRetry={() => meta.refetch()} />
  if (!meta.data) return <SkeletonRows rows={6} />
  return <>{children(meta.data)}</>
}

export function signOut() {
  adminKey.clear()
  window.location.assign('/admin/articles')
}

function ScoreBar({ s }: { s: AdminRow['score'] }) {
  const pct = Math.round((s.passed / Math.max(1, s.total)) * 100)
  const tone = s.errors ? 'bg-critical' : pct >= 85 ? 'bg-good' : 'bg-warning'
  return (
    <div className="flex items-center gap-2" title={`${s.passed} of ${s.total} checks pass${s.errors ? `, ${s.errors} blocking` : ''}`}>
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-surface-3"><div className={`h-full ${tone}`} style={{ width: `${pct}%` }} /></div>
      <span className="num text-[12px] text-ink-2">{s.passed}/{s.total}</span>
      {s.errors > 0 && <span className="text-[11.5px] text-critical">{s.errors} to fix</span>}
    </div>
  )
}

/** A first draft from a backlog topic: headings to fill and data blocks for the suggested indicators. */
export function starterBody(b: BacklogItem): string {
  const ind = b.indicators
  const parts = [`_${b.question}_`, '', '## What the data shows', '', 'Write what the figures say, with the period of each.', '']
  if (ind.length && b.regions.length >= 2) parts.push('```indiq table', `regions: ${b.regions.join(', ')}`, `indicators: ${ind.slice(0, 4).join(', ')}`, '```', '', '```indiq line', `indicator: ${ind[0]}`, `regions: ${b.regions.join(', ')}`, '```')
  else if (ind.length && b.regions.length === 1 && b.regions[0] !== 'in') parts.push('```indiq stats', `region: ${b.regions[0]}`, `indicators: ${ind.slice(0, 6).join(', ')}`, '```')
  else if (ind.length) parts.push('```indiq bar', `indicator: ${ind[0]}`, 'level: state', 'limit: 10', '```', '', '```indiq map', `indicator: ${ind[0]}`, 'level: state', '```')
  parts.push('', '## What it means', '', 'Interpretation, clearly marked as analysis.', '', '## Limitations of the data', '', `- ${b.gaps || 'Describe what the data cannot show.'}`, '')
  return parts.join('\n')
}

function AiDraftDialog({ meta, initial, onClose }: { meta: AdminMeta; initial?: BacklogItem; onClose: () => void }) {
  const navigate = useNavigate()
  const [topic, setTopic] = useState(initial?.title ?? '')
  const [category, setCategory] = useState(initial?.category ?? meta.categories[0].slug)
  const [brief, setBrief] = useState(initial ? `${initial.question}${initial.gaps ? ` Limitation to state: ${initial.gaps}` : ''}` : '')
  const [indicators, setIndicators] = useState((initial?.indicators ?? []).join(', '))
  const [regions, setRegions] = useState((initial?.regions ?? []).join(', '))
  const [level, setLevel] = useState<'state' | 'district'>('state')
  const run = useMutation({
    mutationFn: () => admin.aiDraft({ topic, category, brief, level, indicator_ids: indicators.split(',').map((x) => x.trim()).filter(Boolean).slice(0, 4), region_ids: regions.split(',').map((x) => x.trim()).filter(Boolean) }),
    onSuccess: (a) => navigate(`/admin/articles/${a.id}`),
  })
  return (
    <div role="dialog" aria-modal="true" aria-labelledby="ai-h" className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onKeyDown={(e) => e.key === 'Escape' && !run.isPending && onClose()}>
      <form className="panel max-h-[90vh] w-full max-w-lg overflow-y-auto px-6 py-6" onSubmit={(e) => { e.preventDefault(); run.mutate() }}>
        <h2 id="ai-h" className="flex items-center gap-2 text-[17px] font-semibold text-ink-1"><Sparkles aria-hidden className="h-4 w-4 text-accent" /> Draft with AI</h2>
        <p className="mt-1 text-[13px] text-ink-2">Gemini writes from the INDIQ data you select, and only from it. The result is saved as a draft; you review and publish it yourself.</p>
        <div className="mt-4 space-y-3 text-[12.5px]">
          <label className="block"><span className="font-medium text-ink-1">Topic</span><input required minLength={8} value={topic} onChange={(e) => setTopic(e.target.value)} className={`${inputClass} mt-1`} /></label>
          <label className="block"><span className="font-medium text-ink-1">Category</span>
            <select value={category} onChange={(e) => setCategory(e.target.value)} className={`${inputClass} mt-1`}>{meta.categories.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}</select></label>
          <label className="block"><span className="font-medium text-ink-1">Indicator ids (1–4, comma-separated)</span>
            <input required value={indicators} onChange={(e) => setIndicators(e.target.value)} placeholder="pc_nsdp_current, gdp_growth_real" className={`${inputClass} num mt-1`} /></label>
          <label className="block"><span className="font-medium text-ink-1">Region ids (optional)</span>
            <input value={regions} onChange={(e) => setRegions(e.target.value)} placeholder="in-mh, in-gj" className={`${inputClass} num mt-1`} /></label>
          <label className="block"><span className="font-medium text-ink-1">Rank and map</span>
            <select value={level} onChange={(e) => setLevel(e.target.value as 'state' | 'district')} className={`${inputClass} mt-1`}><option value="state">States</option><option value="district">Districts</option></select></label>
          <label className="block"><span className="font-medium text-ink-1">Brief (angle, questions to answer)</span>
            <textarea value={brief} onChange={(e) => setBrief(e.target.value)} rows={3} className={`${inputClass} mt-1 h-auto py-2`} /></label>
        </div>
        {run.isError && <p role="alert" className="mt-3 text-[12.5px] text-critical">{(run.error as Error).message}</p>}
        <div className="mt-5 flex justify-end gap-2">
          <Button onClick={onClose} disabled={run.isPending}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={run.isPending}>{run.isPending ? 'Writing the draft… (up to a minute)' : 'Generate draft'}</Button>
        </div>
      </form>
    </div>
  )
}

function DeleteButton({ row }: { row: AdminRow }) {
  const qc = useQueryClient()
  const [confirm, setConfirm] = useState(false)
  const del = useMutation({ mutationFn: () => admin.remove(row.id), onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-articles'] }) })
  if (row.state === 'published') return null
  return confirm
    ? <span className="inline-flex gap-1"><Button size="sm" variant="ghost" onClick={() => setConfirm(false)}>Keep</Button><Button size="sm" className="text-critical" onClick={() => del.mutate()} disabled={del.isPending}>Delete draft</Button></span>
    : <Button size="sm" variant="ghost" onClick={() => setConfirm(true)} aria-label={`Delete ${row.title}`}>Delete</Button>
}

function ArticleList({ meta }: { meta: AdminMeta }) {
  const navigate = useNavigate()
  const [status, setStatus] = useState<'all' | ArticleState>('all')
  const [q, setQ] = useState('')
  const [category, setCategory] = useState('')
  const [ai, setAi] = useState<{ open: boolean; item?: BacklogItem }>({ open: false })
  const list = useQuery({ queryKey: ['admin-articles', q, category], queryFn: () => admin.list({ q: q || undefined, category: category || undefined }) })
  const create = useMutation({ mutationFn: admin.create, onSuccess: (a) => navigate(`/admin/articles/${a.id}`) })
  const rows = (list.data ?? []).filter((r) => status === 'all' || r.state === status)
  const count = (s: ArticleState) => (list.data ?? []).filter((r) => r.state === s).length
  const catName = Object.fromEntries(meta.categories.map((c) => [c.slug, c.name]))
  const statusTabs: { value: 'all' | ArticleState; label: string; count?: number }[] = [{ value: 'all', label: 'All', count: list.data?.length },
    { value: 'draft', label: 'Drafts', count: count('draft') }, { value: 'scheduled', label: 'Scheduled', count: count('scheduled') }, { value: 'published', label: 'Published', count: count('published') }]

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Admin" title="Articles" description="Write, review and publish data-backed articles. Drafts and scheduled articles are never public."
        actions={<div className="flex flex-wrap gap-2">
          {meta.ai_enabled && <Button icon={<Sparkles className="h-4 w-4" />} onClick={() => setAi({ open: true })}>Draft with AI</Button>}
          <Button variant="primary" icon={<Plus className="h-4 w-4" />} disabled={create.isPending} onClick={() => create.mutate({ title: 'Untitled article', category: meta.categories[0].slug })}>New article</Button>
          <Button variant="ghost" icon={<LogOut className="h-4 w-4" />} onClick={signOut}>Sign out</Button>
        </div>} />

      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="hidden sm:block">
          <Tabs label="Status" value={status} onChange={setStatus} tabs={statusTabs} />
        </div>
        <div className="flex flex-col gap-2 sm:flex-row">
          <select aria-label="Status" value={status} onChange={(e) => setStatus(e.target.value as typeof status)} className={`${inputClass} sm:hidden`}>
            {statusTabs.map((t) => <option key={t.value} value={t.value}>{t.label} ({t.count ?? 0})</option>)}
          </select>
          <div className="relative w-full sm:w-64">
            <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-ink-3" />
            <input aria-label="Search articles" type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search articles" className={`${inputClass} pl-9`} />
          </div>
          <select aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)} className={`${inputClass} sm:w-48`}>
            <option value="">All categories</option>{meta.categories.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}
          </select>
        </div>
      </div>

      {list.isError ? <ErrorState error={list.error} /> : list.isLoading ? <SkeletonRows rows={6} /> : !rows.length ? (
        <EmptyState title={list.data?.length ? 'No articles match' : 'No articles yet'}>Start with <strong>New article</strong>, or pick a topic from the backlog below.</EmptyState>
      ) : (
        <>
        {/* Phones: one card per article, with every action visible. */}
        <ul className="space-y-2 md:hidden">
          {rows.map((r) => (
            <li key={r.id} className="panel px-4 py-3">
              <div className="flex items-start justify-between gap-3">
                <Link to={`/admin/articles/${r.id}`} className="text-[14px] font-medium text-ink-1 hover:text-accent">{r.title}</Link>
                <Badge tone={stateTone[r.state]}>{stateLabel[r.state]}</Badge>
              </div>
              <p className="mt-1 text-[12px] break-all text-ink-3">/articles/{r.slug}</p>
              <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-ink-2">
                <span>{catName[r.category] ?? r.category}</span><span aria-hidden>·</span>
                <span>{r.published_at ? formatDate(r.published_at) : 'Not published'}</span><span aria-hidden>·</span><span>updated {timeAgo(r.updated_at)}</span>
                {r.featured && <Star aria-label="Featured" className="h-3.5 w-3.5 fill-warning text-warning" />}{r.ai_assisted && <Badge>AI-assisted</Badge>}
              </p>
              <div className="mt-2"><ScoreBar s={r.score} /></div>
              <div className="mt-2 -ml-2.5 flex flex-wrap gap-1">
                <Link to={`/admin/articles/${r.id}`} className={buttonClass('ghost', 'sm')}>Edit</Link>
                {r.state === 'published' ? <Link to={`/articles/${r.slug}`} className={buttonClass('ghost', 'sm')}>View</Link> : <Link to={`/admin/articles/${r.id}/preview`} className={buttonClass('ghost', 'sm')}>Preview</Link>}
                <DeleteButton row={r} />
              </div>
            </li>
          ))}
        </ul>
        <div className="panel hidden overflow-x-auto md:block">
          <table className="w-full min-w-[860px] text-[13px]">
            <thead className="bg-surface-2 text-left text-[12px] text-ink-2"><tr>
              <th className="px-4 py-2 font-medium">Article</th><th className="px-3 py-2 font-medium">Category</th><th className="px-3 py-2 font-medium">Status</th>
              <th className="px-3 py-2 font-medium">SEO and quality</th><th className="px-3 py-2 font-medium">Publication</th><th className="px-3 py-2 font-medium">Updated</th><th className="px-3 py-2" />
            </tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className="border-t border-line align-top">
                  <td className="px-4 py-3">
                    <Link to={`/admin/articles/${r.id}`} className="font-medium text-ink-1 hover:text-accent">{r.title}</Link>
                    <div className="mt-0.5 flex items-center gap-1.5 text-[12px] text-ink-3">/articles/{r.slug}{r.featured && <Star aria-label="Featured" className="h-3.5 w-3.5 fill-warning text-warning" />}{r.ai_assisted && <Badge>AI-assisted</Badge>}</div>
                  </td>
                  <td className="px-3 py-3 text-ink-2">{catName[r.category] ?? r.category}</td>
                  <td className="px-3 py-3"><Badge tone={stateTone[r.state]}>{stateLabel[r.state]}</Badge></td>
                  <td className="px-3 py-3"><ScoreBar s={r.score} /></td>
                  <td className="px-3 py-3 text-ink-2">{r.published_at ? formatDate(r.published_at) : '—'}</td>
                  <td className="px-3 py-3 text-ink-3">{timeAgo(r.updated_at)}</td>
                  <td className="px-3 py-3 text-right whitespace-nowrap">
                    <Link to={`/admin/articles/${r.id}`} className={buttonClass('ghost', 'sm')}>Edit</Link>
                    {r.state === 'published' ? <Link to={`/articles/${r.slug}`} className={buttonClass('ghost', 'sm')}>View</Link> : <Link to={`/admin/articles/${r.id}/preview`} className={buttonClass('ghost', 'sm')}>Preview</Link>}
                    <DeleteButton row={r} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        </>
      )}

      <section aria-labelledby="backlog-h" className="space-y-3">
        <div>
          <h2 id="backlog-h" className="text-[15px] font-semibold text-ink-1">Topic backlog</h2>
          <p className="text-[13px] text-ink-2">Questions to research, each checked against the data INDIQ stores. They are not conclusions: write only what the data shows.</p>
        </div>
        <ol className="grid gap-2 md:grid-cols-2">
          {meta.backlog.map((b, i) => (
            <li key={b.title} className="panel flex flex-col gap-1.5 px-4 py-3">
              <div className="flex items-start justify-between gap-3">
                <p className="text-[13.5px] font-medium text-ink-1"><span className="num text-ink-3">{i + 1}.</span> {b.title}</p>
                <Badge tone={b.data === 'available' ? 'good' : 'warning'}>{b.data === 'available' ? 'Data available' : 'Partial data'}</Badge>
              </div>
              <p className="text-[12.5px] text-ink-2">{catName[b.category]} · {b.question}</p>
              {b.gaps && <p className="text-[12px] text-ink-3">{b.gaps}</p>}
              {b.indicators.length > 0 && <p className="num text-[11.5px] text-ink-3">{b.indicators.join(', ')}{b.regions.length ? ` · ${b.regions.join(', ')}` : ''}</p>}
              <div className="mt-1 flex gap-2">
                <Button size="sm" disabled={create.isPending} onClick={() => create.mutate({ title: b.title, category: b.category, tags: b.keywords.slice(0, 3), keywords: b.keywords, region_ids: b.regions.filter((r) => r !== 'in'), body: starterBody(b) })}>Start draft</Button>
                {meta.ai_enabled && b.indicators.length > 0 && <Button size="sm" variant="ghost" icon={<Sparkles className="h-3.5 w-3.5" />} onClick={() => setAi({ open: true, item: b })}>Draft with AI</Button>}
              </div>
            </li>
          ))}
        </ol>
      </section>
      {ai.open && <AiDraftDialog meta={meta} initial={ai.item} onClose={() => setAi({ open: false })} />}
    </div>
  )
}

export default function AdminArticles() {
  return <AdminGate>{(meta) => <ArticleList meta={meta} />}</AdminGate>
}
