import type { MouseEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import type { BlockData, Segment } from '@/api/articles'
import { track } from '@/analytics'
import { ArtifactView } from '@/components/ai/ArtifactView'
import { formatValue } from '@/utils/format'

/** Internal links in server-rendered HTML navigate inside the app; dataset links are counted as article dataset clicks. */
export function useProseLinks(slug: string) {
  const navigate = useNavigate()
  return (e: MouseEvent<HTMLElement>) => {
    const a = (e.target as HTMLElement).closest('a')
    const href = a?.getAttribute('href')
    if (!a || !href) return
    if (href.startsWith('/datasets/')) track('article_dataset_click', { article: slug, dataset_id: href.split('/')[2] })
    if (href.startsWith('/') && !href.startsWith('//') && !e.metaKey && !e.ctrlKey && !e.shiftKey && a.target !== '_blank') {
      e.preventDefault()
      navigate(href)
    }
  }
}

function SourceLine({ data, slug }: { data: BlockData; slug: string }) {
  if (!data.sources?.length) return null
  return (
    <p className="mt-2 font-sans text-[12px] text-ink-3">
      Source:{' '}
      {data.sources.map((s, i) => (
        <span key={s.dataset_id}>
          {i > 0 && '; '}
          <Link to={`/datasets/${s.dataset_id}`} onClick={() => track('article_dataset_click', { article: slug, dataset_id: s.dataset_id })} className="text-accent hover:underline">{s.dataset_title}</Link>
          {' '}({s.publisher}{s.periods.length ? `, ${s.periods.slice(0, 3).join(', ')}` : ''})
        </span>
      ))}
    </p>
  )
}

function Stats({ data }: { data: BlockData }) {
  return (
    <div className="rounded-[8px] border border-line bg-surface-1 p-4 sm:p-5">
      <p className="font-sans text-[12px] font-medium tracking-[0.06em] text-ink-3 uppercase">{data.title}</p>
      <dl className="mt-3 grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
        {data.items?.map((i) => (
          <div key={i.indicator} className="border-l-2 border-accent/60 pl-3">
            <dt className="font-sans text-[12.5px] text-ink-2">{i.name}</dt>
            <dd className="num mt-0.5 font-sans text-[22px] leading-tight font-semibold tracking-[-0.01em] text-ink-1">{formatValue(i.value, i.unit)}</dd>
            <dd className="mt-0.5 font-sans text-[11.5px] text-ink-3">
              {i.period}
              {i.rank ? ` · rank ${i.rank.rank} of ${i.rank.of}` : ''}
              {i.national != null ? ` · India ${formatValue(i.national, i.unit)}` : ''}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

function DatasetCard({ data, slug }: { data: BlockData; slug: string }) {
  const d = data.dataset!
  const cov = d.temporal_coverage.filter(Boolean).map((x) => x!.slice(0, 4)).join('–')
  return (
    <aside className="flex flex-col gap-1 rounded-[8px] border border-line bg-surface-2/60 px-4 py-3.5 font-sans">
      <span className="text-[11px] font-medium tracking-[0.06em] text-ink-3 uppercase">Dataset</span>
      <Link to={`/datasets/${d.id}`} onClick={() => track('article_dataset_click', { article: slug, dataset_id: d.id })} className="text-[15px] font-semibold text-ink-1 hover:text-accent">{d.title}</Link>
      <span className="text-[12.5px] text-ink-2">{d.publisher}{cov ? ` · ${cov}` : ''}{d.update_frequency ? ` · updated ${d.update_frequency}` : ''}</span>
      {d.methodology && <p className="mt-1 text-[12.5px] leading-relaxed text-ink-2">{d.methodology.length > 280 ? d.methodology.slice(0, 280).replace(/\s+\S*$/, '') + '…' : d.methodology}</p>}
    </aside>
  )
}

/** Article body: prose from the server's Markdown renderer, data blocks drawn with the same components as INDIQ Intelligence. */
export function ArticleBody({ segments, slug, preview = false }: { segments: Segment[]; slug: string; preview?: boolean }) {
  const onClick = useProseLinks(slug)
  return (
    <div className="article-body" onClick={onClick}>
      {segments.map((s, i) => {
        if (s.type === 'html') return <div key={i} className="article-prose" dangerouslySetInnerHTML={{ __html: s.html }} />
        if (s.type === 'callout') return (
          <aside key={i} className={s.kind === 'findings' ? 'article-callout article-callout--findings' : 'article-callout'}>
            <p className="font-sans text-[12px] font-semibold tracking-[0.06em] uppercase">{s.title || (s.kind === 'findings' ? 'Key findings' : 'Note')}</p>
            <div className="article-prose article-prose--compact" dangerouslySetInnerHTML={{ __html: s.html }} />
          </aside>
        )
        if (!s.data) return preview && s.error ? (
          <div key={i} role="alert" className="my-6 rounded-[8px] border border-critical/40 bg-critical/5 px-4 py-3 font-sans text-[13px] text-critical">
            <strong>Data block{s.spec?.kind ? ` (${String(s.spec.kind)})` : ''}:</strong> {s.error}
          </div>
        ) : null
        return (
          <figure key={i} className={preview ? "article-figure" : "article-figure article-figure--wide"}>
            {s.data.kind === 'stats' ? <Stats data={s.data} /> : s.data.kind === 'dataset' ? <DatasetCard data={s.data} slug={slug} /> : s.data.artifact ? <ArtifactView a={s.data.artifact} /> : null}
            {s.data.cautions?.length ? <p className="mt-2 font-sans text-[12px] text-warning">Note: {s.data.cautions.join(' ')}</p> : null}
            {s.data.kind !== 'dataset' && <SourceLine data={s.data} slug={slug} />}
          </figure>
        )
      })}
    </div>
  )
}
