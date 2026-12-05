import { clsx } from 'clsx'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight } from 'lucide-react'
import type { ReactNode } from 'react'

export interface Column<T> { key: string; header: string; render: (row: T) => ReactNode; align?: 'left' | 'right'; sortable?: boolean; className?: string }

export function DataTable<T>({ columns, rows, rowKey, sort, onSort, page, pageSize, total, onPage, loading, caption, empty }: {
  columns: Column<T>[]; rows: T[]; rowKey: (r: T, i: number) => string; sort?: string; onSort?: (key: string) => void
  page?: number; pageSize?: number; total?: number; onPage?: (p: number) => void; loading?: boolean; caption: string; empty?: ReactNode
}) {
  const pages = total && pageSize ? Math.max(1, Math.ceil(total / pageSize)) : 1
  const sortKey = sort?.replace(/^-/, '')
  const desc = sort?.startsWith('-')
  return (
    <div className="panel overflow-hidden">
      <div className="overflow-x-auto">
        <table className={clsx('w-full border-collapse text-[13px]', loading && 'opacity-60 transition-opacity')}>
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="border-b border-line bg-surface-2/60">
              {columns.map((c) => {
                const active = sortKey === c.key
                return (
                  <th key={c.key} scope="col" aria-sort={active ? (desc ? 'descending' : 'ascending') : undefined}
                    className={clsx('h-9 px-3 text-[11.5px] font-medium tracking-wide text-ink-3 uppercase', c.align === 'right' ? 'text-right' : 'text-left', c.className)}>
                    {c.sortable && onSort ? (
                      <button onClick={() => onSort(active && !desc ? `-${c.key}` : c.key)} className="inline-flex items-center gap-1 uppercase hover:text-ink-1">
                        {c.header}{active && (desc ? <ArrowDown size={11} /> : <ArrowUp size={11} />)}
                      </button>
                    ) : c.header}
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={rowKey(r, i)} className="border-b border-line last:border-0 hover:bg-surface-2/50">
                {columns.map((c) => <td key={c.key} className={clsx('h-10 px-3 text-ink-1', c.align === 'right' && 'text-right', c.className)}>{c.render(r)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
        {!loading && rows.length === 0 && <div className="p-6">{empty}</div>}
      </div>
      {onPage && total !== undefined && (
        <div className="flex items-center justify-between gap-3 border-t border-line px-3 py-2 text-[12px] text-ink-3">
          <span className="num">{total === 0 ? '0 rows' : `${((page! - 1) * pageSize! + 1).toLocaleString('en-IN')}–${Math.min(page! * pageSize!, total).toLocaleString('en-IN')} of ${total.toLocaleString('en-IN')}`}</span>
          <div className="flex items-center gap-1">
            <button disabled={page! <= 1} onClick={() => onPage(page! - 1)} className="grid size-7 place-items-center rounded-md hover:bg-surface-2 disabled:opacity-40" aria-label="Previous page"><ChevronLeft size={15} /></button>
            <span className="num px-1">{page} / {pages}</span>
            <button disabled={page! >= pages} onClick={() => onPage(page! + 1)} className="grid size-7 place-items-center rounded-md hover:bg-surface-2 disabled:opacity-40" aria-label="Next page"><ChevronRight size={15} /></button>
          </div>
        </div>
      )}
    </div>
  )
}
