import { clsx } from 'clsx'
import { Info } from 'lucide-react'
import { Link } from 'react-router-dom'

import type { DistributionItem, EconIndicator } from '@/types/api'

import { fmt, profilePath } from './econ'

/** Ranked values with a bar per row anchored at zero; notes (territory, boundary) are flagged, never hidden. */
export function RankingTable({ items, indicator, selectedId, onHover, max = 400, showState }: {
  items: DistributionItem[]; indicator: EconIndicator; selectedId?: string | null; onHover?: (id: string | null) => void; max?: number; showState?: boolean
}) {
  const top = Math.max(...items.map((i) => Math.abs(i.value)), 1e-9)
  return (
    <table className="w-full text-[12.5px]">
      <caption className="sr-only">{indicator.name}, ranked</caption>
      <thead className="sticky top-0 z-[1] bg-surface-1 text-left text-[11px] text-ink-3">
        <tr className="border-b border-line">
          <th scope="col" className="w-10 py-2 pl-3 font-medium">#</th>
          <th scope="col" className="py-2 font-medium">Region</th>
          <th scope="col" className="w-[38%] py-2 pr-3 text-right font-medium">Value</th>
        </tr>
      </thead>
      <tbody>
        {items.slice(0, max).map((it) => (
          <tr key={it.region_id} onMouseEnter={() => onHover?.(it.region_id)} onMouseLeave={() => onHover?.(null)}
            className={clsx('border-b border-line/60 last:border-0', selectedId === it.region_id ? 'bg-accent-soft' : 'hover:bg-surface-2')}>
            <td className="num py-1.5 pl-3 text-ink-3">{it.rank}</td>
            <td className="py-1.5">
              <Link to={profilePath(it.region_id)} className="text-ink-1 hover:text-accent">{it.name}</Link>
              {showState && it.state_name && <span className="block text-[11px] text-ink-3">{it.state_name}</span>}
              {it.notes.length > 0 && (
                <span title={it.notes.join(' ')} className="ml-1 inline-flex align-middle text-warning"><Info size={12} aria-label="Has a territory or boundary note" /></span>
              )}
            </td>
            <td className="py-1.5 pr-3">
              <div className="flex items-center justify-end gap-2">
                <span className="relative hidden h-1.5 flex-1 rounded-full bg-surface-2 sm:block" aria-hidden>
                  <span className="absolute inset-y-0 left-0 rounded-full bg-accent/70" style={{ width: `${Math.max(2, (Math.abs(it.value) / top) * 100)}%` }} />
                </span>
                <span className="num shrink-0 text-ink-1">{fmt(it.value, indicator)}</span>
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
