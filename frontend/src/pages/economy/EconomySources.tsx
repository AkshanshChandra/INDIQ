import { ExternalLink, Search } from 'lucide-react'
import { Fragment, useMemo, useState } from 'react'

import { useEconAvailability } from '@/api/hooks'
import { CATEGORY_TITLE, LEVEL_NAME, STATUS_LABEL } from '@/components/economy/econ'
import { Badge } from '@/components/ui/Badge'
import { PageHeader, PanelHeader } from '@/components/ui/Section'
import { Segmented } from '@/components/ui/Segmented'
import { SkeletonRows } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import { formatNumber } from '@/utils/format'


const TONE = { integrated: 'good', partial: 'warning', not_integrated: 'neutral', not_ingested: 'neutral' } as const
type Filter = 'all' | 'integrated' | 'partial' | 'not_integrated'

const PRINCIPLES = [
  ['No substitution', 'A district shows only figures published for that district. Where none exist the page says so, names the levels that are published and links the source. State figures appear as labelled references, never in place of district data.'],
  ['Comparability checks', 'Comparisons are refused when an indicator is not published at a region\'s level, when totals are compared across levels, or when periods do not overlap. Base-year, revision-stage, survey and boundary differences are disclosed.'],
  ['Base years kept apart', 'State accounts use base 2011-12 and India\'s new GDP series base 2022-23. They are separate indicators with separate comparability keys and are never drawn on one axis.'],
  ['Derived values are labelled', 'Primary, secondary and tertiary shares are computed by INDIQ from MoSPI\'s GSVA by industry, only where every industry and the total are reported and add up within 0.5%.'],
  ['Territory changes', 'Jammu & Kashmir figures are filed under the UT only when the same source reports Ladakh separately for that period; otherwise under the former state (2011), with a note. Pre-merger Dadra & Nagar Haveli and Daman & Diu rows are not mapped to the merged UT.'],
  ['PDF tables are verified', 'NITI Aayog publishes district MPI only as PDF tables. INDIQ reads them by position, removes stray table copies embedded in some pages, and keeps a row only if MPI = headcount × intensity holds within rounding. District names are matched exactly or through a reviewed alias list, never fuzzily.'],
] as const

export default function EconomySources() {
  const q = useEconAvailability()
  const [filter, setFilter] = useState<Filter>('all')
  const [text, setText] = useState('')
  const rows = useMemo(() => (q.data ?? []).filter((r) => (filter === 'all' || r.status === filter || (filter === 'not_integrated' && r.status === 'not_ingested'))
    && (!text || `${r.family} ${r.source}`.toLowerCase().includes(text.toLowerCase()))), [q.data, filter, text])
  const counts = (s: string) => (q.data ?? []).filter((r) => r.status === s).length
  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Economic Intelligence" title="Sources and coverage"
        description="Every indicator family the module covers or was asked to cover: the official source investigated, what it publishes, how INDIQ accesses it, the years and regions actually stored, and what is missing and why." />

      <section className="panel" aria-labelledby="matrix-h">
        <PanelHeader title={<span id="matrix-h">Indicator availability matrix</span>}
          description={q.data ? <><span className="num">{counts('integrated')}</span> integrated · <span className="num">{counts('partial')}</span> partial · <span className="num">{counts('not_integrated')}</span> not integrated (live counts from the database)</> : undefined} />
        <div className="flex flex-wrap items-center gap-3 border-b border-line px-4 py-2.5">
          <Segmented label="Status filter" size="sm" value={filter} onChange={setFilter}
            options={[{ value: 'all', label: 'All' }, { value: 'integrated', label: 'Integrated' }, { value: 'partial', label: 'Partial' }, { value: 'not_integrated', label: 'Not integrated' }]} />
          <div className="relative ml-auto w-full sm:w-64">
            <Search size={14} className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-ink-3" aria-hidden />
            <input aria-label="Filter by indicator or source" value={text} onChange={(e) => setText(e.target.value)} placeholder="Filter by indicator or source"
              className="h-8 w-full rounded-md border border-line bg-surface-2 pr-2 pl-8 text-[12.5px] text-ink-1 outline-none placeholder:text-ink-3 focus:border-line-strong" />
          </div>
        </div>
        {q.isError ? <ErrorState error={q.error} className="m-4" onRetry={() => q.refetch()} /> : q.isLoading ? <SkeletonRows rows={8} className="p-4" /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[1040px] table-fixed text-[12.5px]">
              <caption className="sr-only">Indicator availability matrix</caption>
              <colgroup>
                {[200, 220, 140, 120, 130, 100, 150, 120].map((w, i) => <col key={i} style={{ width: w }} />)}
              </colgroup>
              <thead className="text-left text-[11px] text-ink-3">
                <tr className="border-b border-line">
                  {['Indicator', 'Source', 'Coverage (regions with data)', 'Years', 'Frequency', 'Unit', 'Access', 'Status'].map((h) => <th key={h} scope="col" className="px-3 py-2 font-medium first:pl-4">{h}</th>)}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <Fragment key={r.key}>
                  <tr className="align-top">
                    <th scope="row" className="py-2.5 pr-3 pl-4 text-left font-medium text-ink-1">{r.family}<span className="block text-[11px] font-normal text-ink-3">{CATEGORY_TITLE[r.category]}</span></th>
                    <td className="px-3 py-2.5 text-ink-2">{r.source_url ? <a href={r.source_url} target="_blank" rel="noreferrer" className="hover:text-accent">{r.source}<ExternalLink size={10} className="ml-0.5 inline text-ink-3" aria-hidden /></a> : r.source}</td>
                    <td className="px-3 py-2.5 text-ink-2">
                      {Object.keys(r.regions_with_data).length ? Object.entries(r.regions_with_data).map(([lvl, n]) => <span key={lvl} className="block"><span className="num text-ink-1">{n}</span> {lvl === 'country' ? 'India' : LEVEL_NAME[lvl].toLowerCase()}</span>)
                        : <span className="text-ink-3">{r.levels.map((l) => LEVEL_NAME[l]).join(', ') || '—'} (not stored)</span>}
                      {r.records > 0 && <span className="num block text-[11px] text-ink-3">{formatNumber(r.records)} observations</span>}
                    </td>
                    <td className="num px-3 py-2.5 text-ink-2">{r.available_years ?? '—'}</td>
                    <td className="px-3 py-2.5 text-ink-2">{r.frequency}</td>
                    <td className="px-3 py-2.5 text-ink-2">{r.unit}</td>
                    <td className="px-3 py-2.5 text-ink-2">{r.access}</td>
                    <td className="px-3 py-2.5"><Badge tone={TONE[r.status]}>{STATUS_LABEL[r.status]}</Badge></td>
                  </tr>
                  <tr className="border-b border-line/60 last:border-0">
                    <td colSpan={8} className="px-4 pt-0 pb-3 text-[12px] leading-relaxed text-ink-3"><span className="font-medium text-ink-2">Known limitations: </span>{r.limitations}</td>
                  </tr>
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section aria-labelledby="principles-h" className="space-y-3">
        <h2 id="principles-h" className="text-[15px] font-semibold text-ink-1">How INDIQ handles economic data</h2>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {PRINCIPLES.map(([title, body]) => (
            <div key={title} className="panel px-4 py-3.5">
              <p className="text-[13.5px] font-medium text-ink-1">{title}</p>
              <p className="mt-1 text-[12.5px] leading-relaxed text-ink-2">{body}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
