import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, ArrowLeft, Bold, Check, CircleX, Database, Heading2, ImagePlus, Link2, ListChecks, RefreshCw, Sparkles } from 'lucide-react'
import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { type AdminArticle, type AdminMeta, type ArticleFields, type Preview, admin } from '@/api/articles'
import { api } from '@/api/client'
import { ArticleBody } from '@/components/articles/ArticleBody'
import { Badge } from '@/components/ui/Badge'
import { Button, buttonClass } from '@/components/ui/Button'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import { Tabs } from '@/components/ui/Tabs'
import { ArticleLayout } from '@/pages/seo/Articles'
import { formatDateTime } from '@/utils/format'

import { AdminGate, inputClass, stateLabel, stateTone } from './AdminArticles'

const FIELDS: (keyof ArticleFields)[] = ['slug', 'title', 'seo_title', 'description', 'excerpt', 'body', 'category', 'tags', 'keywords', 'image_url', 'image_alt', 'image_caption',
  'author_name', 'author_role', 'author_url', 'featured', 'region_ids', 'dataset_ids', 'references']
const pick = (a: AdminArticle): ArticleFields => Object.fromEntries(FIELDS.map((f) => [f, a[f]])) as unknown as ArticleFields
const list = (s: string) => s.split(',').map((x) => x.trim()).filter(Boolean)

/** Textarea that grows with its content (no clipped headlines on narrow screens). */
const autoGrow = (el: HTMLTextAreaElement | null) => {
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${el.scrollHeight + 2}px`
}

function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value)
  useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t) }, [value, ms])
  return v
}

function Field({ label, hint, children, count, max }: { label: string; hint?: ReactNode; children: ReactNode; count?: number; max?: [number, number] }) {
  const bad = count !== undefined && max && (count < max[0] || count > max[1])
  return (
    <label className="block text-[12.5px]">
      <span className="flex items-baseline justify-between gap-2">
        <span className="font-medium text-ink-1">{label}</span>
        {count !== undefined && <span className={`num text-[11.5px] ${bad ? 'text-warning' : 'text-ink-3'}`}>{count}{max ? ` / ${max[0]}–${max[1]}` : ''}</span>}
      </span>
      <span className="mt-1 block">{children}</span>
      {hint && <span className="mt-1 block text-[11.5px] text-ink-3">{hint}</span>}
    </label>
  )
}

/** Builds a data block from pickers (INDIQ's own indicator list and region search) and inserts it at the cursor. */
function BlockInserter({ meta, onInsert, onClose }: { meta: AdminMeta; onInsert: (md: string) => void; onClose: () => void }) {
  const [kind, setKind] = useState('bar')
  const [indicator, setIndicator] = useState('')
  const [indicators, setIndicators] = useState<string[]>([])
  const [regions, setRegions] = useState<{ id: string; name: string }[]>([])
  const [level, setLevel] = useState('state')
  const [within, setWithin] = useState('')
  const [limit, setLimit] = useState('10')
  const [dataset, setDataset] = useState('')
  const [q, setQ] = useState('')
  const inds = useQuery({ queryKey: ['indicators'], queryFn: api.indicators, staleTime: 600_000 })
  const ds = useQuery({ queryKey: ['datasets-all'], queryFn: () => api.datasets({ page_size: 100 }), staleTime: 600_000, enabled: kind === 'dataset' })
  const dq = useDebounced(q, 250)
  const found = useQuery({ queryKey: ['search', dq], queryFn: () => api.search(dq), enabled: dq.length >= 2 })
  const multiInd = kind === 'stats' || kind === 'table'
  const needsRegions = kind === 'stats' || kind === 'line' || kind === 'table'
  const needsLevel = kind === 'bar' || kind === 'map' || kind === 'scatter'
  const example = meta.blocks.find((b) => b.kind === kind)?.example ?? ''

  const build = (): string | null => {
    const lines: string[] = []
    if (kind === 'findings' || kind === 'note') return example
    if (kind === 'dataset') return dataset ? `\`\`\`indiq dataset\nid: ${dataset}\n\`\`\`` : null
    if (kind === 'stats') { if (regions.length !== 1 || !indicators.length) return null; lines.push(`region: ${regions[0].id}`, `indicators: ${indicators.join(', ')}`) }
    if (kind === 'table') { if (regions.length < 2 || !indicators.length) return null; lines.push(`regions: ${regions.map((r) => r.id).join(', ')}`, `indicators: ${indicators.join(', ')}`) }
    if (kind === 'line') { if (!regions.length || !indicator) return null; lines.push(`indicator: ${indicator}`, `regions: ${regions.map((r) => r.id).join(', ')}`) }
    if (kind === 'bar' || kind === 'map') { if (!indicator) return null; lines.push(`indicator: ${indicator}`, `level: ${level}`); if (within) lines.push(`within: ${within}`); if (kind === 'bar') lines.push(`limit: ${limit}`) }
    if (kind === 'scatter') { if (indicators.length !== 2) return null; lines.push(`x: ${indicators[0]}`, `y: ${indicators[1]}`, `level: ${level}`); if (within) lines.push(`within: ${within}`) }
    return `\`\`\`indiq ${kind}\n${lines.join('\n')}\n\`\`\``
  }
  const md = build()
  const indOptions = (inds.data ?? []).slice().sort((a, b) => a.name.localeCompare(b.name))
  return (
    <div className="panel mb-3 space-y-3 px-4 py-4 text-[12.5px]">
      <div className="flex items-center justify-between"><p className="text-[13px] font-semibold text-ink-1">Insert data</p><Button size="sm" variant="ghost" onClick={onClose}>Close</Button></div>
      <select aria-label="Block type" value={kind} onChange={(e) => { setKind(e.target.value); setIndicators([]) }} className={inputClass}>
        {meta.blocks.map((b) => <option key={b.kind} value={b.kind}>{b.label}</option>)}
      </select>
      {(kind === 'bar' || kind === 'map' || kind === 'line') && (
        <select aria-label="Indicator" value={indicator} onChange={(e) => setIndicator(e.target.value)} className={inputClass}>
          <option value="">Choose an indicator…</option>{indOptions.map((i) => <option key={i.id} value={i.id}>{i.name} ({i.unit})</option>)}
        </select>
      )}
      {(multiInd || kind === 'scatter') && (
        <div>
          <select aria-label="Add indicator" value="" onChange={(e) => e.target.value && setIndicators((xs) => [...new Set([...xs, e.target.value])].slice(0, kind === 'scatter' ? 2 : kind === 'table' ? 4 : 6))} className={inputClass}>
            <option value="">{kind === 'scatter' ? 'Add x, then y indicator…' : 'Add an indicator…'}</option>{indOptions.map((i) => <option key={i.id} value={i.id}>{i.name} ({i.unit})</option>)}
          </select>
          <div className="mt-1.5 flex flex-wrap gap-1">{indicators.map((i) => <button key={i} type="button" onClick={() => setIndicators((xs) => xs.filter((x) => x !== i))} className="num rounded-full bg-surface-2 px-2 py-0.5 text-[11.5px] text-ink-2 hover:text-critical">{i} ×</button>)}</div>
        </div>
      )}
      {(needsRegions || needsLevel) && (
        <div>
          <input aria-label="Find a region" value={q} onChange={(e) => setQ(e.target.value)} placeholder={needsRegions ? 'Find a state or district to add…' : 'Optional: limit to one state…'} className={inputClass} />
          {(found.data?.groups.regions ?? []).length > 0 && q && (
            <ul className="mt-1 max-h-40 overflow-y-auto rounded-[6px] border border-line">
              {found.data!.groups.regions.map((r) => (
                <li key={r.id}><button type="button" className="w-full px-3 py-1.5 text-left hover:bg-surface-2" onClick={() => {
                  if (needsRegions) setRegions((xs) => [...xs.filter((x) => x.id !== r.id), { id: r.id, name: r.title }].slice(0, 8)); else setWithin(r.id)
                  setQ('')
                }}>{r.title} <span className="text-ink-3">{r.subtitle}</span></button></li>
              ))}
            </ul>
          )}
          <div className="mt-1.5 flex flex-wrap gap-1">
            {regions.map((r) => <button key={r.id} type="button" onClick={() => setRegions((xs) => xs.filter((x) => x.id !== r.id))} className="rounded-full bg-surface-2 px-2 py-0.5 text-[11.5px] text-ink-2 hover:text-critical">{r.name} ×</button>)}
            {within && <button type="button" onClick={() => setWithin('')} className="num rounded-full bg-surface-2 px-2 py-0.5 text-[11.5px] text-ink-2 hover:text-critical">within {within} ×</button>}
          </div>
        </div>
      )}
      {needsLevel && (
        <div className="flex gap-2">
          <select aria-label="Level" value={level} onChange={(e) => setLevel(e.target.value)} className={inputClass}><option value="state">States</option><option value="district">Districts</option>{kind === 'bar' && <option value="city">Cities (air quality)</option>}</select>
          {kind === 'bar' && <input aria-label="How many" type="number" min={3} max={40} value={limit} onChange={(e) => setLimit(e.target.value)} className={`${inputClass} w-24`} />}
        </div>
      )}
      {kind === 'dataset' && (
        <select aria-label="Dataset" value={dataset} onChange={(e) => setDataset(e.target.value)} className={inputClass}>
          <option value="">Choose a dataset…</option>{(ds.data?.items ?? []).map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}
        </select>
      )}
      <pre className="num overflow-x-auto rounded-[6px] bg-surface-2 px-3 py-2 text-[11.5px] text-ink-2">{md ?? example}</pre>
      <Button size="sm" variant="primary" disabled={!md} onClick={() => md && onInsert(md)}>Insert at cursor</Button>
    </div>
  )
}

function Checks({ checks }: { checks: Preview['checks'] }) {
  return (
    <ul className="space-y-1.5">
      {checks.map((c) => (
        <li key={c.id} className="flex gap-2 text-[12.5px]">
          {c.ok ? <Check aria-hidden className="mt-0.5 h-3.5 w-3.5 shrink-0 text-good" /> : c.level === 'error' ? <CircleX aria-hidden className="mt-0.5 h-3.5 w-3.5 shrink-0 text-critical" /> : <AlertTriangle aria-hidden className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" />}
          <span><span className={c.ok ? 'text-ink-2' : 'text-ink-1'}>{c.label}</span>{!c.ok && c.detail && <span className="block text-[11.5px] text-ink-3">{c.detail}</span>}
            <span className="sr-only">{c.ok ? 'passed' : c.level === 'error' ? 'must fix before publishing' : 'advice'}</span></span>
        </li>
      ))}
    </ul>
  )
}

function Editor({ meta, article }: { meta: AdminMeta; article: AdminArticle }) {
  const qc = useQueryClient()
  const [doc, setDoc] = useState<AdminArticle>(article)
  const [f, setF] = useState<ArticleFields>(pick(article))
  const [tab, setTab] = useState<'preview' | 'details' | 'seo' | 'checks'>('preview')
  const [inserting, setInserting] = useState(false)
  const [scheduleAt, setScheduleAt] = useState('')
  const [reviewed, setReviewed] = useState(false)
  const [message, setMessage] = useState<{ tone: 'good' | 'critical'; text: string } | null>(null)
  const body = useRef<HTMLTextAreaElement>(null)
  const panels = useRef<HTMLDivElement>(null)
  const dirty = useMemo(() => JSON.stringify(f) !== JSON.stringify(pick(doc)), [f, doc])
  const set = <K extends keyof ArticleFields>(k: K, v: ArticleFields[K]) => setF((x) => ({ ...x, [k]: v }))

  useEffect(() => {
    const warn = (e: BeforeUnloadEvent) => { if (dirty) e.preventDefault() }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const debounced = useDebounced(f, 700)
  const preview = useQuery({ queryKey: ['admin-preview', doc.id, debounced], queryFn: () => admin.preview({ ...debounced, id: doc.id }), placeholderData: (p) => p })
  const done = (a: AdminArticle, text: string) => { setDoc(a); setF(pick(a)); setMessage({ tone: 'good', text }); qc.invalidateQueries({ queryKey: ['admin-articles'] }) }
  const fail = (e: unknown) => setMessage({ tone: 'critical', text: (e as Error).message })
  const save = useMutation({ mutationFn: () => admin.update(doc.id, { ...f, version: doc.version }), onSuccess: (a) => done(a, 'Saved.'), onError: fail })
  const publish = useMutation({
    mutationFn: async (at?: string) => {
      const saved = dirty ? await admin.update(doc.id, { ...f, version: doc.version }) : doc
      setDoc(saved)
      return admin.publish(saved.id, { publish_at: at ? new Date(at).toISOString() : undefined, confirm_reviewed: reviewed })
    },
    onSuccess: (a) => done(a, a.state === 'scheduled' ? `Scheduled for ${formatDateTime(a.published_at)}.` : 'Published. The page and sitemap are updated.'), onError: fail,
  })
  const unpublish = useMutation({ mutationFn: () => admin.unpublish(doc.id), onSuccess: (a) => done(a, 'Unpublished: removed from the site and the sitemap.'), onError: fail })
  const refresh = useMutation({ mutationFn: () => admin.refresh(doc.id), onSuccess: (a) => done(a, a.refresh_errors?.length ? `Data reloaded with errors: ${a.refresh_errors.join('; ')}` : 'Data reloaded from the current datasets.'), onError: fail })
  const aiSeo = useMutation({ mutationFn: () => admin.aiSeo(doc.id), onError: fail })
  const upload = useMutation({ mutationFn: admin.upload, onError: fail })

  const insert = (text: string, wrap?: [string, string]) => {
    const el = body.current
    const v = f.body
    const s = el?.selectionStart ?? v.length
    const e = el?.selectionEnd ?? v.length
    const chunk = wrap ? wrap[0] + (v.slice(s, e) || text) + wrap[1] : `${s > 0 && v[s - 1] !== '\n' ? '\n\n' : ''}${text}\n\n`
    set('body', v.slice(0, s) + chunk + v.slice(e))
    requestAnimationFrame(() => { el?.focus(); el?.setSelectionRange(s + chunk.length, s + chunk.length) })
  }
  const onImage = async (input: HTMLInputElement, inline: boolean) => {
    const file = input.files?.[0]
    input.value = ''  // choosing the same file again still triggers an upload
    if (!file) return
    try {
      const r = await upload.mutateAsync(file)
      setMessage(null)
      if (inline) insert(`![Describe the image](${r.url})`)
      else set('image_url', r.url)
    } catch { /* shown by the mutation's onError */ }
  }

  const blocking = (preview.data?.checks ?? doc.checks).filter((c) => !c.ok && c.level === 'error')
  const shownTitle = f.seo_title || f.title
  const notes = doc.ai_notes

  return (
    <div className="space-y-4">
      <div className="sticky top-14 z-20 -mx-4 flex flex-wrap items-center gap-2 border-b border-line bg-bg/95 px-4 py-2.5 backdrop-blur md:-mx-6 md:px-6 lg:top-0 lg:-mx-10 lg:px-10">
        <Link to="/admin/articles" className={buttonClass('ghost', 'sm')}><ArrowLeft className="h-4 w-4" /> Articles</Link>
        <Badge tone={stateTone[doc.state]}>{stateLabel[doc.state]}{doc.state === 'scheduled' && doc.published_at ? ` · ${formatDateTime(doc.published_at)}` : ''}</Badge>
        {doc.ai_assisted && <Badge tone="accent">AI-assisted</Badge>}
        <span className="text-[12px] text-ink-3" aria-live="polite">{dirty ? 'Unsaved changes' : `Saved ${formatDateTime(doc.updated_at)}`}</span>
        <div className="ml-auto flex flex-wrap gap-2">
          <Link to={`/admin/articles/${doc.id}/preview`} target="_blank" className={buttonClass('ghost', 'sm')}>Full preview</Link>
          {doc.state === 'published' && <Link to={`/articles/${doc.slug}`} target="_blank" className={buttonClass('ghost', 'sm')}>View live</Link>}
          <Button size="sm" onClick={() => save.mutate()} disabled={!dirty || save.isPending}>{save.isPending ? 'Saving…' : 'Save'}</Button>
          {doc.state !== 'draft'
            ? <Button size="sm" onClick={() => unpublish.mutate()} disabled={unpublish.isPending}>Unpublish</Button>
            : <Button size="sm" variant="primary" onClick={() => { setTab('checks'); requestAnimationFrame(() => panels.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })) }}>Publish…</Button>}
        </div>
      </div>
      {message && <p role="status" className={`rounded-[6px] px-3 py-2 text-[13px] ${message.tone === 'good' ? 'bg-good/10 text-good' : 'bg-critical/10 text-critical'}`}>{message.text}</p>}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-4">
          <label className="sr-only" htmlFor="title">Headline</label>
          <textarea id="title" rows={1} ref={autoGrow} value={f.title} onChange={(e) => { set('title', e.target.value.replace(/\n/g, ' ')); autoGrow(e.target) }} placeholder="Headline"
            className="w-full resize-none overflow-hidden border-0 bg-transparent font-serif text-[26px] leading-tight font-semibold text-ink-1 placeholder:text-ink-3 focus:outline-none sm:text-[30px]" />
          <Field label="Standfirst" hint="One or two sentences under the headline: what the reader will learn." count={f.excerpt.length}>
            <textarea rows={2} ref={autoGrow} value={f.excerpt} onChange={(e) => { set('excerpt', e.target.value); autoGrow(e.target) }} className={`${inputClass} h-auto resize-none overflow-hidden py-2 font-serif text-[15px]`} />
          </Field>
          <div>
            <div className="mb-2 flex flex-wrap items-center gap-1" role="toolbar" aria-label="Formatting">
              <Button size="sm" variant="ghost" icon={<Heading2 className="h-4 w-4" />} onClick={() => insert('## Section heading')}>Heading</Button>
              <Button size="sm" variant="ghost" icon={<Bold className="h-4 w-4" />} onClick={() => insert('bold text', ['**', '**'])}>Bold</Button>
              <Button size="sm" variant="ghost" icon={<Link2 className="h-4 w-4" />} onClick={() => insert('link text', ['[', '](/states/)'])}>Link</Button>
              <Button size="sm" variant="ghost" icon={<Database className="h-4 w-4" />} onClick={() => setInserting((x) => !x)}>Data</Button>
              <Button size="sm" variant="ghost" icon={<ListChecks className="h-4 w-4" />} onClick={() => insert('```indiq findings\n- A factual observation with its figure, period and source.\n```')}>Findings</Button>
              <label className={buttonClass('ghost', 'sm', 'cursor-pointer')}><ImagePlus className="h-4 w-4" /> Image
                <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={(e) => onImage(e.target, true)} /></label>
            </div>
            {inserting && <BlockInserter meta={meta} onInsert={(md) => { insert(md); setInserting(false) }} onClose={() => setInserting(false)} />}
            <label htmlFor="body" className="sr-only">Article body (Markdown)</label>
            <textarea id="body" ref={body} value={f.body} onChange={(e) => set('body', e.target.value)} spellCheck
              className="num min-h-[60vh] w-full rounded-[6px] border border-line-strong bg-surface-1 px-4 py-3 text-[13.5px] leading-relaxed text-ink-1 focus:border-accent focus:outline-none" />
            <p className="mt-1 text-[11.5px] text-ink-3">Markdown: ## headings, **bold**, [links](/states/kerala), lists, tables. Data blocks load INDIQ figures with their source and period.</p>
          </div>
        </div>

        <div className="min-w-0">
          {/* scroll-margin keeps the panel tabs clear of the sticky header and toolbar on phones */}
          <div ref={panels} className="scroll-mt-40 xl:sticky xl:top-28">
            <Tabs label="Panels" value={tab} onChange={setTab} tabs={[{ value: 'preview', label: 'Preview' }, { value: 'details', label: 'Details' }, { value: 'seo', label: 'SEO' },
              { value: 'checks', label: 'Checks & publish', count: blocking.length || undefined }]} />
            <div className="mt-3 xl:max-h-[calc(100vh-11rem)] xl:overflow-y-auto xl:pr-1">
              {tab === 'preview' && (preview.isError ? <ErrorState error={preview.error} /> : !preview.data ? <Skeleton className="h-96" /> : (
                <div className={`rounded-[8px] border border-line bg-bg px-5 py-6 transition-opacity ${preview.isFetching ? 'opacity-70' : ''}`}>
                  <p className="font-sans text-[11.5px] font-semibold tracking-[0.08em] text-accent uppercase">{preview.data.view.category.name}</p>
                  <h1 className="mt-1 font-serif text-[28px] leading-tight font-semibold text-ink-1">{preview.data.view.title}</h1>
                  {preview.data.view.excerpt_html && <div className="article-standfirst mt-3 !text-[17px]" dangerouslySetInnerHTML={{ __html: preview.data.view.excerpt_html }} />}
                  <p className="mt-3 border-y border-line py-2 text-[12px] text-ink-3">{preview.data.view.words} words · {preview.data.view.reading_minutes} min read</p>
                  <div className="mt-4"><ArticleBody segments={preview.data.view.segments} slug={doc.slug} preview /></div>
                </div>
              ))}

              {tab === 'details' && (
                <div className="space-y-4">
                  <Field label="URL" hint={doc.old_slugs.length ? `Old URLs redirect here: ${doc.old_slugs.map((s) => '/articles/' + s).join(', ')}` : 'Changing it after publication keeps the old URL working (301 redirect).'}>
                    <div className="flex items-center gap-1"><span className="text-[12.5px] text-ink-3">/articles/</span><input value={f.slug} onChange={(e) => set('slug', e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, '-'))} className={`${inputClass} num`} /></div>
                  </Field>
                  <Field label="Category"><select value={f.category} onChange={(e) => set('category', e.target.value)} className={inputClass}>{meta.categories.map((c) => <option key={c.slug} value={c.slug}>{c.name}</option>)}</select></Field>
                  <Field label="Tags" hint="Comma-separated; they connect related articles."><input value={f.tags.join(', ')} onChange={(e) => set('tags', list(e.target.value))} className={inputClass} /></Field>
                  <label className="flex items-center gap-2 text-[13px] text-ink-1"><input type="checkbox" checked={f.featured} onChange={(e) => set('featured', e.target.checked)} /> Feature on the articles page</label>
                  <fieldset className="space-y-3 border-t border-line pt-4">
                    <legend className="text-[13px] font-semibold text-ink-1">Featured image</legend>
                    {f.image_url && <img src={f.image_url} alt={f.image_alt} className="max-h-40 rounded-[6px] border border-line" />}
                    <div className="flex gap-2">
                      <input aria-label="Image URL" value={f.image_url ?? ''} onChange={(e) => set('image_url', e.target.value || null)} placeholder="/api/v1/media/… or https://…" className={`${inputClass} min-w-0 flex-1`} />
                      <label className={buttonClass('secondary', 'md', 'cursor-pointer')}>{upload.isPending ? 'Uploading…' : 'Upload'}<input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={(e) => onImage(e.target, false)} /></label>
                    </div>
                    <Field label="Alt text" hint="Describe what the image shows (required with an image)."><input value={f.image_alt} onChange={(e) => set('image_alt', e.target.value)} className={inputClass} /></Field>
                    <Field label="Caption and credit"><input value={f.image_caption} onChange={(e) => set('image_caption', e.target.value)} className={inputClass} /></Field>
                  </fieldset>
                  <fieldset className="space-y-3 border-t border-line pt-4">
                    <legend className="text-[13px] font-semibold text-ink-1">Author</legend>
                    <Field label="Name"><input value={f.author_name} onChange={(e) => set('author_name', e.target.value)} className={inputClass} /></Field>
                    <Field label="Role"><input value={f.author_role} onChange={(e) => set('author_role', e.target.value)} className={inputClass} /></Field>
                    <Field label="Profile link (https)"><input value={f.author_url ?? ''} onChange={(e) => set('author_url', e.target.value || null)} className={inputClass} /></Field>
                  </fieldset>
                  <fieldset className="space-y-3 border-t border-line pt-4">
                    <legend className="text-[13px] font-semibold text-ink-1">Linked INDIQ pages</legend>
                    <Field label="Region ids" hint="Shown under 'Explore the data', with the regions used by data blocks."><input value={f.region_ids.join(', ')} onChange={(e) => set('region_ids', list(e.target.value))} className={`${inputClass} num`} placeholder="in-mh, in-gj" /></Field>
                    <Field label="Dataset ids"><input value={f.dataset_ids.join(', ')} onChange={(e) => set('dataset_ids', list(e.target.value))} className={`${inputClass} num`} placeholder="mospi-state-accounts" /></Field>
                  </fieldset>
                  <fieldset className="space-y-2 border-t border-line pt-4">
                    <legend className="text-[13px] font-semibold text-ink-1">References</legend>
                    <p className="text-[11.5px] text-ink-3">Publications cited in the text that are not INDIQ datasets (https links, primary sources preferred).</p>
                    {f.references.map((r, i) => (
                      <div key={i} className="grid gap-1.5 rounded-[6px] border border-line p-2 sm:grid-cols-[1fr_1fr_auto]">
                        <input aria-label="Reference title" value={r.title} onChange={(e) => set('references', f.references.map((x, j) => (j === i ? { ...x, title: e.target.value } : x)))} placeholder="Title" className={inputClass} />
                        <input aria-label="Reference URL" value={r.url} onChange={(e) => set('references', f.references.map((x, j) => (j === i ? { ...x, url: e.target.value } : x)))} placeholder="https://" className={inputClass} />
                        <Button size="sm" variant="ghost" onClick={() => set('references', f.references.filter((_, j) => j !== i))}>Remove</Button>
                      </div>
                    ))}
                    <Button size="sm" onClick={() => set('references', [...f.references, { title: '', url: 'https://' }])}>Add reference</Button>
                  </fieldset>
                  <div className="border-t border-line pt-4">
                    <Button size="sm" icon={<RefreshCw className="h-3.5 w-3.5" />} onClick={() => refresh.mutate()} disabled={refresh.isPending || dirty}>Reload data blocks</Button>
                    <p className="mt-1 text-[11.5px] text-ink-3">Figures are kept as loaded {doc.data_refreshed_at ? `on ${formatDateTime(doc.data_refreshed_at)}` : ''} so a published article never changes silently. Reload after a dataset update, then reread the text.</p>
                  </div>
                </div>
              )}

              {tab === 'seo' && (
                <div className="space-y-4">
                  <Field label="Search title" count={shownTitle.length} max={[20, 65]} hint="Leave empty to use the headline. ' | INDIQ' is added."><input value={f.seo_title ?? ''} onChange={(e) => set('seo_title', e.target.value || null)} placeholder={f.title} className={inputClass} /></Field>
                  <Field label="Meta description" count={f.description.length} max={[70, 160]} hint="The snippet under the search result. Plain, specific, no exaggeration."><textarea rows={3} value={f.description} onChange={(e) => set('description', e.target.value)} className={`${inputClass} h-auto py-2`} /></Field>
                  <Field label="Search keywords" hint="Phrases readers type; used for planning and the keywords field, never stuffed into the text."><input value={f.keywords.join(', ')} onChange={(e) => set('keywords', list(e.target.value))} className={inputClass} /></Field>
                  <div className="rounded-[8px] border border-line bg-surface-1 px-4 py-3" aria-label="Search result preview">
                    <p className="text-[12px] text-ink-3">indiq.co.in › articles › {f.slug}</p>
                    <p className="mt-0.5 truncate text-[17px] text-[#1a0dab] dark:text-[#8ab4f8]">{shownTitle} | INDIQ</p>
                    <p className="mt-0.5 line-clamp-2 text-[13px] text-ink-2">{f.description || 'Write a meta description.'}</p>
                  </div>
                  {meta.ai_enabled && (
                    <div className="rounded-[8px] border border-line px-4 py-3">
                      <Button size="sm" icon={<Sparkles className="h-3.5 w-3.5" />} onClick={() => aiSeo.mutate()} disabled={aiSeo.isPending || dirty}>{aiSeo.isPending ? 'Thinking…' : 'Suggest with AI'}</Button>
                      {dirty && <span className="ml-2 text-[11.5px] text-ink-3">Save first.</span>}
                      {aiSeo.data && (
                        <div className="mt-3 space-y-2 text-[12.5px]">
                          {aiSeo.data.unverified_figures.length > 0 && <p className="text-warning">Check these figures: {aiSeo.data.unverified_figures.join(', ')}</p>}
                          <p><strong>Title:</strong> {aiSeo.data.seo_title} <Button size="sm" variant="ghost" onClick={() => set('seo_title', aiSeo.data!.seo_title)}>Use</Button></p>
                          <p><strong>Description:</strong> {aiSeo.data.description} <Button size="sm" variant="ghost" onClick={() => set('description', aiSeo.data!.description)}>Use</Button></p>
                          {aiSeo.data.excerpt && <p><strong>Standfirst:</strong> {aiSeo.data.excerpt} <Button size="sm" variant="ghost" onClick={() => set('excerpt', aiSeo.data!.excerpt)}>Use</Button></p>}
                          <p><strong>Tags:</strong> {aiSeo.data.tags.join(', ')} <Button size="sm" variant="ghost" onClick={() => set('tags', aiSeo.data!.tags)}>Use</Button></p>
                          <p><strong>Keywords:</strong> {aiSeo.data.keywords.join(', ')} <Button size="sm" variant="ghost" onClick={() => set('keywords', aiSeo.data!.keywords)}>Use</Button></p>
                        </div>
                      )}
                    </div>
                  )}
                  {doc.link_suggestions.length > 0 && (
                    <div>
                      <p className="text-[13px] font-semibold text-ink-1">Internal link suggestions</p>
                      <ul className="mt-1.5 space-y-1 text-[12.5px]">{doc.link_suggestions.map((s) => (
                        <li key={s.path} className="flex items-center justify-between gap-2"><span><span className="text-ink-1">{s.text}</span> <span className="num text-ink-3">{s.path}</span> <span className="text-ink-3">· {s.reason}</span></span>
                          <Button size="sm" variant="ghost" onClick={() => navigator.clipboard?.writeText(`[${s.text}](${s.path})`)}>Copy link</Button></li>))}</ul>
                    </div>
                  )}
                </div>
              )}

              {tab === 'checks' && (
                <div className="space-y-5">
                  {doc.ai_assisted && (
                    <div className="rounded-[8px] border border-accent/30 bg-accent-soft px-4 py-3 text-[12.5px] text-ink-1">
                      <p className="font-semibold">AI-assisted draft{notes.model ? ` (${notes.model})` : ''}</p>
                      <p className="mt-1 text-ink-2">Read every sentence against the charts. Figures the check could not trace: {notes.unverified_figures?.length ? <strong className="text-warning">{notes.unverified_figures.join(', ')}</strong> : 'none'}.</p>
                      {notes.skipped_blocks?.length ? <p className="mt-1 text-ink-3">Data left out: {notes.skipped_blocks.map((b) => `${b.block} (${b.error})`).join('; ')}</p> : null}
                      {doc.reviewed_at ? <p className="mt-1 text-good">Reviewed {formatDateTime(doc.reviewed_at)}.</p> : (
                        <label className="mt-2 flex items-start gap-2"><input type="checkbox" checked={reviewed} onChange={(e) => setReviewed(e.target.checked)} className="mt-0.5" /> I have checked every statement, figure, period and source in this draft.</label>
                      )}
                    </div>
                  )}
                  <Checks checks={preview.data?.checks ?? doc.checks} />
                  {doc.state === 'draft' ? (
                    <div className="space-y-3 border-t border-line pt-4">
                      {blocking.length > 0 && <p className="text-[12.5px] text-critical">Fix the items marked ✕ before publishing.</p>}
                      <Button variant="primary" className="w-full" onClick={() => publish.mutate(undefined)} disabled={publish.isPending || blocking.filter((c) => c.id !== 'review' || !reviewed).length > 0}>
                        {publish.isPending ? 'Publishing…' : 'Publish now'}
                      </Button>
                      <div className="flex items-end gap-2">
                        <Field label="Or schedule for"><input type="datetime-local" value={scheduleAt} onChange={(e) => setScheduleAt(e.target.value)} className={inputClass} /></Field>
                        <Button onClick={() => publish.mutate(scheduleAt)} disabled={!scheduleAt || publish.isPending || blocking.filter((c) => c.id !== 'review' || !reviewed).length > 0}>Schedule</Button>
                      </div>
                      <p className="text-[11.5px] text-ink-3">A scheduled article appears on its own at that time (in your time zone), and in the sitemap within an hour.</p>
                    </div>
                  ) : (
                    <p className="border-t border-line pt-4 text-[12.5px] text-ink-2">{doc.state === 'scheduled' ? 'Scheduled.' : 'Published.'} Saving changes updates the live page; <strong>Unpublish</strong> removes it from the site and the sitemap.</p>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

export default function ArticleEditor() {
  const { id = '' } = useParams()
  return (
    <AdminGate>{(meta) => <EditorLoader meta={meta} id={Number(id)} />}</AdminGate>
  )
}

function EditorLoader({ meta, id }: { meta: AdminMeta; id: number }) {
  const q = useQuery({ queryKey: ['admin-article', id], queryFn: () => admin.get(id), staleTime: Infinity, refetchOnWindowFocus: false })
  if (q.isError) return <ErrorState error={q.error} />
  if (!q.data) return <Skeleton className="h-[70vh]" />
  return <Editor key={q.data.id} meta={meta} article={q.data} />
}

/** Full-page preview of the saved article, exactly as readers will see it (drafts included). */
export function ArticlePreviewPage() {
  const { id = '' } = useParams()
  return (
    <AdminGate>{() => <PreviewLoader id={Number(id)} />}</AdminGate>
  )
}

function PreviewLoader({ id }: { id: number }) {
  const q = useQuery({ queryKey: ['admin-full-preview', id], queryFn: async () => { const a = await admin.get(id); return { a, p: await admin.preview({ ...pick(a), id }) } } })
  if (q.isError) return <ErrorState error={q.error} />
  if (!q.data) return <Skeleton className="h-[70vh]" />
  return (
    <div>
      <p className="mx-auto mb-6 max-w-[1120px] rounded-[6px] bg-warning/10 px-3 py-2 text-[12.5px] text-warning">Preview of the saved version ({stateLabel[q.data.a.state].toLowerCase()}). <Link to={`/admin/articles/${id}`} className="underline">Back to the editor</Link></p>
      <ArticleLayout a={q.data.p.view} preview />
    </div>
  )
}
