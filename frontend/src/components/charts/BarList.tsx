import { clsx } from 'clsx'
import { motion, useReducedMotion } from 'motion/react'
import type { ReactNode } from 'react'

import { formatNumber } from '@/utils/format'

export interface BarItem { key: string; label: ReactNode; value: number; color?: string; suffix?: ReactNode; href?: string }

/** Horizontal bars anchored at zero; values printed in text tokens (never in the series colour). */
export function BarList({ items, max, unit, onSelect, className }: { items: BarItem[]; max?: number; unit?: string; onSelect?: (key: string) => void; className?: string }) {
  const reduce = useReducedMotion()
  const top = max ?? Math.max(...items.map((i) => i.value), 1)
  return (
    <ul className={clsx('space-y-1.5', className)}>
      {items.map((it, i) => {
        const Row = onSelect ? 'button' : 'div'
        return (
          <li key={it.key}>
            <Row {...(onSelect ? { type: 'button' as const, onClick: () => onSelect(it.key) } : {})}
              className={clsx('group grid w-full grid-cols-[minmax(90px,34%)_1fr_auto] items-center gap-3 rounded-md px-1.5 py-1 text-left', onSelect && 'hover:bg-surface-2')}>
              <span className="truncate text-[12.5px] text-ink-2 group-hover:text-ink-1">{it.label}</span>
              <span className="relative h-2.5 rounded-[3px] bg-surface-2">
                <motion.span className="absolute inset-y-0 left-0 rounded-[3px]" style={{ background: it.color ?? 'var(--series-1)' }}
                  initial={reduce ? false : { width: 0 }} animate={{ width: `${Math.max(1.5, (it.value / top) * 100)}%` }} transition={{ duration: 0.5, delay: reduce ? 0 : i * 0.03, ease: [0.22, 1, 0.36, 1] }} />
              </span>
              <span className="num min-w-[56px] text-right text-[12px] text-ink-1">{formatNumber(it.value)}{unit && <span className="text-ink-3"> {unit}</span>}{it.suffix}</span>
            </Row>
          </li>
        )
      })}
    </ul>
  )
}
