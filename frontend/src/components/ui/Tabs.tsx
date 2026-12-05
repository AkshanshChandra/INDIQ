import { clsx } from 'clsx'
import { motion } from 'motion/react'
import { useId, useRef, type KeyboardEvent } from 'react'

import { spring } from '@/animations/motion'

export function Tabs<T extends string>({ tabs, value, onChange, label }: { tabs: { value: T; label: string; count?: number }[]; value: T; onChange: (v: T) => void; label: string }) {
  const id = useId()
  const refs = useRef<(HTMLButtonElement | null)[]>([])
  const onKey = (e: KeyboardEvent, i: number) => {
    const dir = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!dir) return
    e.preventDefault()
    const next = (i + dir + tabs.length) % tabs.length
    refs.current[next]?.focus()
    onChange(tabs[next].value)
  }
  return (
    <div role="tablist" aria-label={label} className="flex gap-1 overflow-x-auto border-b border-line [scrollbar-width:none]">
      {tabs.map((t, i) => {
        const active = t.value === value
        return (
          <button key={t.value} ref={(el) => { refs.current[i] = el }} role="tab" type="button" aria-selected={active} tabIndex={active ? 0 : -1}
            id={`${id}-${t.value}`} onKeyDown={(e) => onKey(e, i)} onClick={() => onChange(t.value)}
            className={clsx('relative -mb-px flex h-10 shrink-0 items-center gap-1.5 px-3 text-[13.5px] font-medium transition-colors', active ? 'text-ink-1' : 'text-ink-3 hover:text-ink-1')}>
            {t.label}
            {t.count !== undefined && <span className="num rounded bg-surface-2 px-1 text-[11px] text-ink-3">{t.count}</span>}
            {active && <motion.span layoutId={`tab-${id}`} transition={spring} className="absolute inset-x-2 bottom-0 h-[2px] rounded-full bg-accent" />}
          </button>
        )
      })}
    </div>
  )
}
