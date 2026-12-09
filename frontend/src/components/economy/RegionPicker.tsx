import { clsx } from 'clsx'
import { Search } from 'lucide-react'
import { useId, useState } from 'react'

import { useSearch } from '@/api/hooks'
import { useDebounced } from '@/hooks/useDebounced'

/** Search India, states/UTs and districts (monitoring-network cities are excluded: they have no economic data). */
export function RegionPicker({ onPick, placeholder = 'Search a state or district', exclude = [], className }: {
  onPick: (id: string, name: string) => void; placeholder?: string; exclude?: string[]; className?: string
}) {
  const id = useId()
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const debounced = useDebounced(q, 150)
  const { data, isFetching } = useSearch(debounced)
  const india = 'india'.startsWith(debounced.trim().toLowerCase()) && debounced.trim().length >= 2 ? [{ id: 'in', title: 'India', subtitle: 'Country' }] : []
  const hits = [...india, ...(data?.groups.regions ?? []).filter((h) => !h.id.includes('-city-') && !h.id.startsWith('in-2011'))].filter((h) => !exclude.includes(h.id)).slice(0, 10)
  const pick = (h: { id: string; title: string }) => { onPick(h.id, h.title); setQ(''); setOpen(false) }
  return (
    <div className={clsx('relative', className)}>
      <label htmlFor={id} className="sr-only">{placeholder}</label>
      <Search size={14} className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-ink-3" aria-hidden />
      <input id={id} value={q} placeholder={placeholder} autoComplete="off" role="combobox" aria-expanded={open && hits.length > 0} aria-controls={`${id}-list`}
        aria-activedescendant={open && hits[active] ? `${id}-${hits[active].id}` : undefined}
        onChange={(e) => { setQ(e.target.value); setOpen(true); setActive(0) }} onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, hits.length - 1)) }
          if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
          if (e.key === 'Enter' && hits[active]) { e.preventDefault(); pick(hits[active]) }
          if (e.key === 'Escape') setOpen(false)
        }}
        className="h-9 w-full rounded-lg border border-line bg-surface-2 pr-2 pl-8 text-[13px] text-ink-1 outline-none placeholder:text-ink-3 focus:border-line-strong" />
      {open && debounced.length >= 2 && (
        <ul id={`${id}-list`} role="listbox" className="panel absolute inset-x-0 top-[calc(100%+4px)] z-30 max-h-64 overflow-y-auto p-1">
          {hits.length === 0 ? <li className="px-2.5 py-2 text-[12.5px] text-ink-3">{isFetching ? 'Searching…' : `No state or district matches “${debounced}”.`}</li> : hits.map((h, i) => (
            <li key={h.id} id={`${id}-${h.id}`} role="option" aria-selected={i === active} onMouseDown={() => pick(h)} onMouseMove={() => setActive(i)}
              className={clsx('cursor-pointer rounded px-2.5 py-1.5', i === active && 'bg-surface-3')}>
              <span className="block text-[13px] text-ink-1">{h.title}</span>
              <span className="block text-[11.5px] text-ink-3">{h.subtitle}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
