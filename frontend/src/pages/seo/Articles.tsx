import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { ArrowRight, Search } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, Navigate, useParams, useSearchParams } from 'react-router-dom'

import { type ArticleSummary, type ArticleView, articles } from '@/api/articles'
import { track } from '@/analytics'
import { ArticleBody, useProseLinks } from '@/components/articles/ArticleBody'
import { buttonClass } from '@/components/ui/Button'
import { Skeleton } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import NotFound from '@/pages/NotFound'
import { formatDate } from '@/utils/format'

const date = (iso: string | null) => (iso ? formatDate(iso, { day: 'numeric', month: 'long', year: 'numeric' }) : '')

/** Typographic cover for articles without an image: the category over a faint map grid, never a stock picture. */
function Cover({ a, className = '' }: { a: ArticleSummary; className?: string }) {
  if (a.image) return <img src={a.image} alt={a.image_alt} loading="lazy" decoding="async" className={`h-full w-full object-cover ${className}`} />
  return (
    <div aria-hidden className={`article-cover flex h-full w-full items-end p-4 ${className}`}>
      <span className="font-sans text-[11px] font-semibold tracking-[0.08em] text-ink-2 uppercase">{a.category.name}</span>
    </div>
  )
}

function Card({ a, onOpen }: { a: ArticleSummary; onOpen?: () => void }) {
  return (
    <article className="group flex flex-col">
      <Link to={`/articles/${a.slug}`} onClick={onOpen} className="block aspect-[16/9] overflow-hidden rounded-[6px] border border-line bg-surface-2" tabIndex={-1} aria-hidden>
        <Cover a={a} className="transition-transform duration-300 group-hover:scale-[1.02]" />
      </Link>
      <p className="mt-3 font-sans text-[11.5px] font-semibold tracking-[0.07em] text-accent uppercase">{a.category.name}</p>
      <h3 className="mt-1 font-serif text-[19px] leading-snug font-semibold text-ink-1">
        <Link to={`/articles/${a.slug}`} onClick={onOpen} className="hover:text-accent">{a.title}</Link>
      </h3>
      <p className="mt-1.5 line-clamp-3 text-[14px] leading-relaxed text-ink-2">{a.excerpt || a.description}</p>
      <p className="mt-2 text-[12px] text-ink-3"><time dateTime={a.published_at ?? undefined}>{date(a.published_at)}</time> · {a.reading_minutes} min read</p>
    </article>
  )
}

export function ArticlesIndex() {
  const { category } = useParams()
  const [params, setParams] = useSearchParams()
  const q = params.get('q') ?? ''
  const cat = category ?? params.get('category') ?? ''
  const [draft, setDraft] = useState(q)
  const [shownQ, setShownQ] = useState(q)
  if (q !== shownQ) { setShownQ(q); setDraft(q) }  // the query changed from outside the box (back button, a link)
  const list = useInfiniteQuery({
    queryKey: ['articles', q, cat],
    queryFn: ({ pageParam }) => articles.list({ q: q || undefined, category: cat || undefined, page: pageParam, per_page: 12 }),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page < last.pages ? last.page + 1 : undefined),
  })
  const first = list.data?.pages[0]
  const filtered = !!(q || cat)
  const featured = !filtered ? first?.featured : null
  const items = useMemo(() => (list.data?.pages.flatMap((p) => p.items) ?? []).filter((a) => a.slug !== featured?.slug), [list.data, featured])
  const cats = first?.categories ?? []
  const current = cats.find((c) => c.slug === cat)
  const catHref = (c: { slug: string; has_page?: boolean }) => (c.has_page ? `/articles/category/${c.slug}` : `/articles?category=${c.slug}`)

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    const next = new URLSearchParams(params)
    if (draft.trim()) { next.set('q', draft.trim()); track('search', { search_term: draft.trim().slice(0, 60), context: 'articles' }) } else next.delete('q')
    setParams(next)
  }

  if (category && first && !current?.has_page) return <Navigate to={`/articles?category=${category}`} replace />
  return (
    <div className="mx-auto max-w-[1120px]">
      <header className="border-b border-line pb-6">
        <nav aria-label="Breadcrumb" className="text-[12.5px] text-ink-3"><Link to="/" className="hover:text-ink-1">INDIQ</Link> / {current ? <Link to="/articles" className="hover:text-ink-1">Articles</Link> : 'Articles'}</nav>
        <h1 className="mt-2 font-serif text-[34px] leading-tight font-semibold tracking-[-0.015em] text-ink-1 md:text-[42px]">{current ? current.name : 'Articles'}</h1>
        <p className="mt-2 max-w-2xl text-[15px] leading-relaxed text-ink-2">
          {current ? current.description : "Data-backed writing on India's economy, states, districts and public data. Every figure links to the official dataset and period it comes from."}
        </p>
        <div className="mt-5 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <nav aria-label="Topics" className="-mx-1 flex flex-wrap gap-1.5">
            <Link to="/articles" className={`rounded-full border px-3 py-1 text-[12.5px] ${!cat ? 'border-ink-1 bg-ink-1 text-bg' : 'border-line-strong text-ink-2 hover:text-ink-1'}`}>All</Link>
            {cats.filter((c) => (c.count ?? 0) > 0).map((c) => (
              <Link key={c.slug} to={catHref(c)} className={`rounded-full border px-3 py-1 text-[12.5px] ${cat === c.slug ? 'border-ink-1 bg-ink-1 text-bg' : 'border-line-strong text-ink-2 hover:text-ink-1'}`}>
                {c.name} <span className="text-ink-3">{c.count}</span>
              </Link>
            ))}
          </nav>
          <form role="search" onSubmit={submit} className="relative w-full md:w-72">
            <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-ink-3" />
            <label htmlFor="article-search" className="sr-only">Search articles</label>
            <input id="article-search" type="search" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="Search articles"
              className="h-9 w-full rounded-[6px] border border-line-strong bg-surface-1 pr-3 pl-9 text-[13.5px] text-ink-1 placeholder:text-ink-3 focus:border-accent focus:outline-none" />
          </form>
        </div>
      </header>

      {list.isError ? <ErrorState error={list.error} className="mt-8" /> : list.isLoading ? (
        <div className="mt-8 grid gap-8 md:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-72" />)}</div>
      ) : !items.length && !featured ? (
        <EmptyState className="mt-8" title={filtered ? 'No articles match' : 'No articles published yet'}>
          {filtered ? <Link to="/articles" className="text-accent hover:underline">Show all articles</Link> : <>Meanwhile, explore <Link to="/economy" className="text-accent hover:underline">India's economy</Link> or <Link to="/states" className="text-accent hover:underline">the states</Link>.</>}
        </EmptyState>
      ) : (
        <>
          {featured && (
            <article className="group grid gap-6 border-b border-line py-8 md:grid-cols-[1.25fr_1fr] md:items-center">
              <Link to={`/articles/${featured.slug}`} className="block aspect-[16/9] overflow-hidden rounded-[6px] border border-line bg-surface-2" tabIndex={-1} aria-hidden>
                <Cover a={featured} />
              </Link>
              <div>
                <p className="font-sans text-[11.5px] font-semibold tracking-[0.07em] text-accent uppercase">Featured · {featured.category.name}</p>
                <h2 className="mt-2 font-serif text-[28px] leading-tight font-semibold text-ink-1 md:text-[32px]">
                  <Link to={`/articles/${featured.slug}`} className="hover:text-accent">{featured.title}</Link>
                </h2>
                <p className="mt-3 text-[15.5px] leading-relaxed text-ink-2">{featured.excerpt || featured.description}</p>
                <p className="mt-3 text-[12.5px] text-ink-3">{featured.author} · <time dateTime={featured.published_at ?? undefined}>{date(featured.published_at)}</time> · {featured.reading_minutes} min read</p>
              </div>
            </article>
          )}
          {items.length > 0 && (
            <section aria-labelledby="latest-h" className="pt-8">
              <h2 id="latest-h" className="font-sans text-[12px] font-semibold tracking-[0.08em] text-ink-3 uppercase">{filtered ? `${first?.total ?? items.length} articles` : 'Latest'}</h2>
              <div className="mt-5 grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">{items.map((a) => <Card key={a.slug} a={a} />)}</div>
            </section>
          )}
          {list.hasNextPage && (
            <div className="mt-10 flex justify-center">
              <button type="button" onClick={() => list.fetchNextPage()} disabled={list.isFetchingNextPage} className={buttonClass('secondary', 'md')}>
                {list.isFetchingNextPage ? 'Loading…' : 'Load more articles'}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}

/** Reports how far readers get (50 % and 90 % of the article), once each. */
function useReadDepth(slug: string, category: string) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const sent = new Set<number>()
    const onScroll = () => {
      const r = el.getBoundingClientRect()
      const pct = Math.min(100, Math.max(0, ((window.innerHeight - r.top) / r.height) * 100))
      for (const d of [50, 90]) if (pct >= d && !sent.has(d)) { sent.add(d); track('article_engagement', { article: slug, category, percent_read: d }) }
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [slug, category])
  return ref
}

export function ArticleLayout({ a, preview = false }: { a: ArticleView; preview?: boolean }) {
  const readRef = useReadDepth(a.slug, a.category.slug)
  const onClick = useProseLinks(a.slug)
  const updated = a.updated_at && a.published_at && a.updated_at.slice(0, 10) !== a.published_at.slice(0, 10)
  const toc = a.toc.filter((t) => t.level === 2)
  return (
    <article className="mx-auto max-w-[1120px]">
      <nav aria-label="Breadcrumb" className="text-[12.5px] text-ink-3">
        <Link to="/" className="hover:text-ink-1">INDIQ</Link> / <Link to="/articles" className="hover:text-ink-1">Articles</Link>
        {a.category.has_page && <> / <Link to={`/articles/category/${a.category.slug}`} className="hover:text-ink-1">{a.category.name}</Link></>}
      </nav>
      <div className="mt-6 grid gap-10 lg:grid-cols-[minmax(0,720px)_220px] lg:justify-center">
      <header className="min-w-0">
        <Link to={a.category.has_page ? `/articles/category/${a.category.slug}` : `/articles?category=${a.category.slug}`} className="font-sans text-[12px] font-semibold tracking-[0.08em] text-accent uppercase hover:underline">{a.category.name}</Link>
        <h1 className="mt-2 font-serif text-[32px] leading-[1.15] font-semibold tracking-[-0.015em] text-ink-1 md:text-[44px]">{a.title}</h1>
        {a.excerpt_html && <div className="article-standfirst mt-4" onClick={onClick} dangerouslySetInnerHTML={{ __html: a.excerpt_html }} />}
        <div className="mt-6 flex flex-wrap items-center gap-x-3 gap-y-1 border-y border-line py-3 text-[13px] text-ink-2">
          <span>By {a.author_info.url ? <a href={a.author_info.url} rel="author noopener" target="_blank" className="font-medium text-ink-1 hover:text-accent">{a.author_info.name}</a> : <span className="font-medium text-ink-1">{a.author_info.name}</span>}{a.author_info.role && <span className="text-ink-3">, {a.author_info.role}</span>}</span>
          <span aria-hidden className="text-ink-3">·</span>
          <time dateTime={a.published_at ?? undefined}>{a.published_at ? date(a.published_at) : 'Not published'}</time>
          {updated && <><span aria-hidden className="text-ink-3">·</span><span>Updated <time dateTime={a.updated_at!}>{date(a.updated_at)}</time></span></>}
          <span aria-hidden className="text-ink-3">·</span><span>{a.reading_minutes} min read</span>
        </div>
        {a.image && (
          <figure className="mt-8">
            <img src={a.image} alt={a.image_alt} className="w-full rounded-[6px] border border-line" decoding="async" fetchPriority="high" />
            {a.image_caption && <figcaption className="mt-2 text-[12.5px] text-ink-3">{a.image_caption}</figcaption>}
          </figure>
        )}
      </header>
      <div aria-hidden className="hidden lg:block" />
      </div>
      <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(0,720px)_220px] lg:justify-center">
        <div ref={readRef} className="min-w-0">
          {toc.length > 0 && (
            <nav aria-label="Contents" className="mb-8 rounded-[6px] border border-line bg-surface-1 px-4 py-3 lg:hidden">
              <p className="text-[12px] font-semibold tracking-[0.06em] text-ink-3 uppercase">Contents</p>
              <ol className="mt-2 space-y-1 text-[14px]">{toc.map((t) => <li key={t.id}><a href={`#${t.id}`} className="text-ink-2 hover:text-accent">{t.text}</a></li>)}</ol>
            </nav>
          )}
          <ArticleBody segments={a.segments} slug={a.slug} preview={preview} />
          {a.ai_assisted && <p className="mt-8 text-[12.5px] text-ink-3">Drafted with AI assistance from INDIQ data, then checked and edited by {a.author_info.name}.</p>}

          {(a.sources.length > 0 || a.references.length > 0) && (
            <section aria-labelledby="sources-h" className="mt-12 border-t border-line pt-6">
              <h2 id="sources-h" className="font-sans text-[13px] font-semibold tracking-[0.06em] text-ink-1 uppercase">Sources and references</h2>
              {a.sources.length > 0 && (
                <ul className="mt-3 space-y-2 text-[13.5px] text-ink-2">
                  {a.sources.map((s) => (
                    <li key={s.dataset_id}>
                      <Link to={`/datasets/${s.dataset_id}`} onClick={() => track('article_dataset_click', { article: a.slug, dataset_id: s.dataset_id })} className="font-medium text-ink-1 hover:text-accent">{s.title}</Link>
                      {' '}— {s.publisher}{s.periods.length ? ` · ${s.periods.slice(0, 4).join(', ')}` : ''}{s.version ? ` · INDIQ version ${s.version}` : ''}
                      {s.source_url && <> · <a href={s.source_url} target="_blank" rel="noopener" className="text-accent hover:underline">original</a></>}
                    </li>
                  ))}
                </ul>
              )}
              {a.references.length > 0 && (
                <ol className="mt-3 list-decimal space-y-1 pl-5 text-[13.5px] text-ink-2">
                  {a.references.map((r) => <li key={r.url}><a href={r.url} target="_blank" rel="noopener" className="text-accent hover:underline">{r.title}</a>{r.publisher ? ` — ${r.publisher}` : ''}</li>)}
                </ol>
              )}
              {a.data_refreshed_at && <p className="mt-3 text-[12px] text-ink-3">Figures as stored in INDIQ on {date(a.data_refreshed_at)}.</p>}
            </section>
          )}

          {(a.links.regions.length > 0 || a.links.datasets.length > 0) && (
            <section aria-labelledby="explore-h" className="mt-10">
              <h2 id="explore-h" className="font-sans text-[13px] font-semibold tracking-[0.06em] text-ink-1 uppercase">Explore the data</h2>
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                {[...a.links.regions.map((r) => ({ to: r.path, title: r.name, sub: r.level === 'country' ? 'Country profile' : r.level === 'state' ? 'State profile' : 'District profile', ds: null as string | null })),
                  ...a.links.datasets.map((d) => ({ to: d.path, title: d.title, sub: d.publisher, ds: d.id }))].map((x) => (
                  <Link key={x.to} to={x.to} onClick={() => x.ds && track('article_dataset_click', { article: a.slug, dataset_id: x.ds })}
                    className="flex items-center justify-between gap-3 rounded-[6px] border border-line bg-surface-1 px-3.5 py-2.5 hover:border-line-strong hover:bg-surface-2">
                    <span><span className="block text-[13.5px] font-medium text-ink-1">{x.title}</span><span className="block text-[12px] text-ink-3">{x.sub}</span></span>
                    <ArrowRight aria-hidden className="h-4 w-4 shrink-0 text-ink-3" />
                  </Link>
                ))}
              </div>
            </section>
          )}
        </div>
        {toc.length > 0 && (
          <aside className="hidden lg:block">
            <nav aria-label="Contents" className="sticky top-24">
              <p className="font-sans text-[11.5px] font-semibold tracking-[0.08em] text-ink-3 uppercase">Contents</p>
              <ol className="mt-3 space-y-2 border-l border-line text-[13px]">{toc.map((t) => <li key={t.id}><a href={`#${t.id}`} className="-ml-px block border-l border-transparent pl-3 text-ink-2 hover:border-accent hover:text-ink-1">{t.text}</a></li>)}</ol>
            </nav>
          </aside>
        )}
      </div>

      {a.related.length > 0 && (
        <section aria-labelledby="related-h" className="mt-16 border-t border-line pt-8">
          <h2 id="related-h" className="font-sans text-[12px] font-semibold tracking-[0.08em] text-ink-3 uppercase">Related articles</h2>
          <div className="mt-5 grid gap-8 sm:grid-cols-2 lg:grid-cols-3">
            {a.related.map((r) => <Card key={r.slug} a={r} onOpen={() => track('select_content', { content_type: 'related_article', item_id: r.slug, article: a.slug })} />)}
          </div>
        </section>
      )}

      <section className="mt-16 rounded-[8px] border border-line bg-surface-1 px-6 py-8 text-center md:px-10">
        <h2 className="font-serif text-[24px] font-semibold text-ink-1">Explore the numbers yourself</h2>
        <p className="mx-auto mt-2 max-w-xl text-[14.5px] text-ink-2">Every state and district profile, map and dataset behind this article is open on INDIQ.</p>
        <div className="mt-5 flex flex-col justify-center gap-2 sm:flex-row">
          <Link to="/explore" onClick={() => track('article_cta_click', { article: a.slug, cta: 'explore' })} className={buttonClass('primary', 'lg', 'w-full sm:w-auto')}>Open the map</Link>
          <Link to="/intelligence" onClick={() => track('article_cta_click', { article: a.slug, cta: 'intelligence' })} className={buttonClass('secondary', 'lg', 'w-full sm:w-auto')}>Ask INDIQ Intelligence</Link>
        </div>
      </section>
    </article>
  )
}

export function ArticlePage() {
  const { slug = '' } = useParams()
  const q = useQuery({ queryKey: ['article', slug], queryFn: () => articles.get(slug), retry: false })
  const data = q.data
  useEffect(() => {
    if (data && 'slug' in data) track('view_article', { article: data.slug, category: data.category.slug, ai_assisted: data.ai_assisted })
  }, [data])
  if (q.isError) return (q.error as { status?: number }).status === 404 ? <NotFound /> : <ErrorState error={q.error} />
  if (!data) return <div className="mx-auto max-w-[720px] space-y-4"><Skeleton className="h-10" /><Skeleton className="h-6 w-2/3" /><Skeleton className="h-96" /></div>
  if ('redirect' in data) return <Navigate to={data.redirect} replace />
  return <ArticleLayout a={data} />
}
