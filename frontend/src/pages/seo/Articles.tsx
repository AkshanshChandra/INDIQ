import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'

import { buildUrl } from '@/api/client'
import { PageHeader } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { EmptyState, ErrorState } from '@/components/ui/States'
import NotFound from '@/pages/NotFound'

interface ArticleSummary { slug: string; title: string; description: string; published_on: string; updated_on?: string; author: string }
type Block = { type: 'h2' | 'h3' | 'p' | 'quote'; text: string } | { type: 'ul' | 'ol'; items: string[] }
  | { type: 'table'; caption?: string; head: string[]; rows: string[][] } | { type: 'figure'; src: string; alt: string; caption?: string }
interface Article extends ArticleSummary { body: Block[]; references: { title: string; url: string }[] }

const get = async <T,>(path: string): Promise<T> => {
  const r = await fetch(buildUrl(path))
  if (!r.ok) throw Object.assign(new Error(`Request failed (${r.status})`), { status: r.status })
  return r.json() as Promise<T>
}

/** Text with [label](url) links (https or site-relative only), rendered without HTML injection. */
function Inline({ text }: { text: string }) {
  const parts: React.ReactNode[] = []
  const re = /\[([^\]]+)\]\(((?:https:\/\/|\/)[^)\s]*)\)/g
  let last = 0
  for (let m = re.exec(text); m; m = re.exec(text)) {
    parts.push(text.slice(last, m.index))
    parts.push(m[2].startsWith('/') ? <Link key={m.index} to={m[2]} className="text-accent hover:underline">{m[1]}</Link>
      : <a key={m.index} href={m[2]} target="_blank" rel="noreferrer" className="text-accent hover:underline">{m[1]}</a>)
    last = m.index + m[0].length
  }
  parts.push(text.slice(last))
  return <>{parts}</>
}

export function ArticlesIndex() {
  const q = useQuery({ queryKey: ['articles'], queryFn: () => get<ArticleSummary[]>('/seo/articles') })
  return (
    <div className="space-y-6">
      <PageHeader eyebrow="INDIQ" title="Articles" description="Researched articles on India's economy, states and districts, with references and the datasets behind every figure." />
      {q.isError ? <ErrorState error={q.error} /> : q.isLoading ? <Skeleton className="h-40" /> : !q.data?.length ? (
        <EmptyState title="No articles published yet">Articles are reviewed before publication. Meanwhile, explore <Link to="/economy" className="text-accent hover:underline">India's economy</Link> or <Link to="/states" className="text-accent hover:underline">the states</Link>.</EmptyState>
      ) : (
        <ul className="space-y-3">
          {q.data.map((a) => (
            <li key={a.slug} className="panel px-5 py-4">
              <Link to={`/articles/${a.slug}`} className="text-[16px] font-semibold text-ink-1 hover:text-accent">{a.title}</Link>
              <p className="mt-1 text-[13px] text-ink-2">{a.description}</p>
              <p className="mt-1.5 text-[12px] text-ink-3">{a.author} · <time dateTime={a.published_on}>{a.published_on}</time></p>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function ArticlePage() {
  const { slug = '' } = useParams()
  const q = useQuery({ queryKey: ['article', slug], queryFn: () => get<Article>(`/seo/articles/${encodeURIComponent(slug)}`), retry: false })
  if (q.isError) return (q.error as { status?: number }).status === 404 ? <NotFound /> : <ErrorState error={q.error} />
  if (!q.data) return <Skeleton className="h-96" />
  const a = q.data
  return (
    <article className="mx-auto max-w-3xl space-y-4 text-[15px] leading-relaxed text-ink-2">
      <nav aria-label="Breadcrumb" className="text-[12.5px] text-ink-3"><Link to="/" className="hover:text-ink-1">INDIQ</Link> / <Link to="/articles" className="hover:text-ink-1">Articles</Link></nav>
      <h1 className="text-[28px] leading-tight font-semibold tracking-[-0.02em] text-ink-1">{a.title}</h1>
      <p className="text-[12.5px] text-ink-3">{a.author} · <time dateTime={a.published_on}>{a.published_on}</time>{a.updated_on ? <> · updated <time dateTime={a.updated_on}>{a.updated_on}</time></> : null}</p>
      {a.body.map((b, i) => {
        switch (b.type) {
          case 'h2': return <h2 key={i} className="pt-4 text-[20px] font-semibold text-ink-1"><Inline text={b.text} /></h2>
          case 'h3': return <h3 key={i} className="pt-2 text-[16px] font-semibold text-ink-1"><Inline text={b.text} /></h3>
          case 'p': return <p key={i}><Inline text={b.text} /></p>
          case 'quote': return <blockquote key={i} className="border-l-2 border-accent pl-4 text-ink-1"><Inline text={b.text} /></blockquote>
          case 'ul': return <ul key={i} className="list-disc space-y-1 pl-5">{b.items.map((t, k) => <li key={k}><Inline text={t} /></li>)}</ul>
          case 'ol': return <ol key={i} className="list-decimal space-y-1 pl-5">{b.items.map((t, k) => <li key={k}><Inline text={t} /></li>)}</ol>
          case 'table': return (
            <div key={i} className="overflow-x-auto"><table className="w-full text-[13px]">{b.caption && <caption className="pb-1 text-left text-[12px] text-ink-3"><Inline text={b.caption} /></caption>}
              <thead><tr className="border-b border-line text-left">{b.head.map((h, k) => <th key={k} className="py-1.5 pr-3 font-medium text-ink-1">{h}</th>)}</tr></thead>
              <tbody>{b.rows.map((r, k) => <tr key={k} className="border-b border-line/60">{r.map((c, j) => <td key={j} className="py-1.5 pr-3"><Inline text={c} /></td>)}</tr>)}</tbody></table></div>)
          case 'figure': return <figure key={i}><img src={b.src} alt={b.alt} loading="lazy" className="w-full rounded-lg border border-line" />{b.caption && <figcaption className="mt-1 text-[12px] text-ink-3"><Inline text={b.caption} /></figcaption>}</figure>
          default: return null
        }
      })}
      <section aria-labelledby="refs-h" className="border-t border-line pt-4">
        <h2 id="refs-h" className="text-[15px] font-semibold text-ink-1">References</h2>
        <ol className="mt-2 list-decimal space-y-1 pl-5 text-[13px]">{a.references.map((r) => <li key={r.url}><a href={r.url} target="_blank" rel="noreferrer" className="text-accent hover:underline">{r.title}</a></li>)}</ol>
      </section>
    </article>
  )
}
