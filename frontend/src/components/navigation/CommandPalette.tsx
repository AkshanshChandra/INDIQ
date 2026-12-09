import { clsx } from 'clsx'
import { ArrowRight, CornerDownLeft, Database, Gauge, Lightbulb, MapPin, Search, X } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'

import { useSearch } from '@/api/hooks'
import { Kbd } from '@/components/ui/Section'
import { useDebounced } from '@/hooks/useDebounced'
import type { SearchHit } from '@/types/api'
import { track } from '@/analytics'

const GROUPS = [
  { key: 'regions', label: 'Places', icon: MapPin },
  { key: 'datasets', label: 'Datasets', icon: Database },
  { key: 'indicators', label: 'Indicators', icon: Gauge },
  { key: 'insights', label: 'Insights', icon: Lightbulb },
] as const

const SUGGESTIONS = ['Mumbai', 'Maharashtra', 'Air quality', 'Rainfall', 'Population', 'Delhi']

export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [q, setQ] = useState('')
  const [active, setActive] = useState(0)
  const debounced = useDebounced(q, 160)
  const { data, isFetching } = useSearch(debounced)
  useEffect(() => { if (debounced.trim().length >= 3) track('search', { search_term: debounced.trim().slice(0, 60) }) }, [debounced])
  const navigate = useNavigate()
  const inputRef = useRef<HTMLInputElement>(null)
  const listRef = useRef<HTMLDivElement>(null)

  const flat: SearchHit[] = useMemo(() => (data && debounced.trim().length >= 2 ? GROUPS.flatMap((g) => data.groups[g.key] ?? []) : []), [data, debounced])

  const close = () => {
    setQ('')
    setActive(0)
    onClose()
  }
  useEffect(() => {
    listRef.current?.querySelector(`[data-index="${active}"]`)?.scrollIntoView({ block: 'nearest' })
  }, [active])

  const go = (hit: SearchHit) => {
    close()
    navigate(hit.href)
  }
  const onKey = (e: KeyboardEvent) => {
    if (e.key === 'Escape') close()
    else if (e.key === 'ArrowDown') { e.preventDefault(); setActive((a) => Math.min(a + 1, flat.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
    else if (e.key === 'Enter' && flat[active]) { e.preventDefault(); go(flat[active]) }
  }

  // Position of each group's first hit in the flat, keyboard-navigable list
  const starts = GROUPS.reduce<{ acc: number; map: Record<string, number> }>((st, g) => ({ acc: st.acc + (data?.groups[g.key]?.length ?? 0), map: { ...st.map, [g.key]: st.acc } }), { acc: 0, map: {} }).map
  return (
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex items-start justify-center bg-black/50 px-3 pt-[12vh] backdrop-blur-[2px]"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, transition: { duration: 0.1 } }} onMouseDown={close}>
          <motion.div role="dialog" aria-modal="true" aria-label="Search INDIQ" onMouseDown={(e) => e.stopPropagation()}
            initial={{ opacity: 0, y: -8, scale: 0.985 }} animate={{ opacity: 1, y: 0, scale: 1, transition: { duration: 0.18 } }} exit={{ opacity: 0, scale: 0.99, transition: { duration: 0.1 } }}
            className="panel w-full max-w-[620px] overflow-hidden">
            <div className="flex items-center gap-2.5 border-b border-line px-4">
              <Search size={17} className="text-ink-3" aria-hidden />
              <input ref={inputRef} autoFocus value={q} onChange={(e) => { setQ(e.target.value); setActive(0) }} onKeyDown={onKey}
                placeholder="Search states, districts, cities, datasets…" aria-label="Search" role="combobox" aria-expanded={flat.length > 0}
                aria-controls={flat.length ? 'cmdk-list' : undefined} aria-activedescendant={flat[active] ? `cmdk-${active}` : undefined}
                className="h-13 flex-1 bg-transparent text-[15px] text-ink-1 outline-none placeholder:text-ink-3" />
              {isFetching && <span className="size-3.5 animate-spin rounded-full border-2 border-line-strong border-t-accent" aria-label="Searching" />}
              <button onClick={close} className="rounded p-1 text-ink-3 hover:text-ink-1" aria-label="Close search"><X size={16} /></button>
            </div>
            <div ref={listRef} id="cmdk-list" role={flat.length ? 'listbox' : undefined} aria-label={flat.length ? 'Search results' : undefined}
              className="max-h-[min(60vh,460px)] overflow-y-auto p-2">
              {debounced.trim().length < 2 ? (
                <div className="p-2">
                  <p className="eyebrow mb-2">Try</p>
                  <div className="flex flex-wrap gap-1.5">
                    {SUGGESTIONS.map((s) => (
                      <button key={s} onClick={() => { setQ(s); setActive(0) }} className="rounded-md border border-line bg-surface-2 px-2.5 py-1 text-[13px] text-ink-2 hover:border-line-strong hover:text-ink-1">{s}</button>
                    ))}
                  </div>
                </div>
              ) : flat.length === 0 && !isFetching ? (
                <div className="px-3 py-8 text-center text-[13.5px] text-ink-2">
                  No matches for “{debounced}”. Try a state (Kerala), a district (Pune), or a topic such as <button className="text-accent underline-offset-2 hover:underline" onClick={() => setQ('rainfall')}>rainfall</button>.
                </div>
              ) : (
                GROUPS.map((g) => {
                  const hits = data?.groups[g.key] ?? []
                  if (!hits.length) return null
                  return (
                    <div key={g.key} role="group" aria-label={g.label} className="mb-1">
                      <p className="eyebrow px-2 pt-2 pb-1">{g.label}</p>
                      {hits.map((h, j) => {
                        const i = starts[g.key] + j
                        const Icon = g.icon
                        return (
                          <div key={`${h.type}-${h.id}`} id={`cmdk-${i}`} data-index={i} role="option" aria-selected={i === active}
                            onMouseMove={() => setActive(i)} onClick={() => go(h)}
                            className={clsx('flex cursor-pointer items-center gap-3 rounded-md px-2.5 py-2', i === active ? 'bg-surface-3' : '')}>
                            <span className="grid size-7 shrink-0 place-items-center rounded-md border border-line bg-surface-2 text-ink-3"><Icon size={14} aria-hidden /></span>
                            <span className="min-w-0 flex-1">
                              <span className="block truncate text-[13.5px] text-ink-1">{h.title}</span>
                              {h.subtitle && <span className="block truncate text-[12px] text-ink-3">{h.subtitle}</span>}
                            </span>
                            {i === active && <ArrowRight size={14} className="text-ink-3" aria-hidden />}
                          </div>
                        )
                      })}
                    </div>
                  )
                })
              )}
            </div>
            <div className="flex items-center gap-3 border-t border-line px-4 py-2 text-[11.5px] text-ink-3">
              <span className="flex items-center gap-1"><Kbd>↑</Kbd><Kbd>↓</Kbd> navigate</span>
              <span className="flex items-center gap-1"><Kbd><CornerDownLeft size={10} /></Kbd> open</span>
              <span className="flex items-center gap-1"><Kbd>esc</Kbd> close</span>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
