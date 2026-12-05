import { clsx } from 'clsx'
import { motion } from 'motion/react'
import { useId } from 'react'

import { spring } from '@/animations/motion'

export function Segmented<T extends string>({ value, onChange, options, label, size = 'md' }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: string; disabled?: boolean }[]; label: string; size?: 'sm' | 'md'
}) {
  const id = useId()
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-md border border-line bg-surface-2 p-0.5">
      {options.map((o) => {
        const active = o.value === value
        return (
          <button key={o.value} type="button" role="radio" aria-checked={active} disabled={o.disabled} onClick={() => onChange(o.value)}
            className={clsx('relative rounded-[5px] font-medium transition-colors duration-150 disabled:opacity-40', size === 'sm' ? 'h-7 px-2.5 text-[12.5px]' : 'h-8 px-3 text-[13px]',
              active ? 'text-ink-1' : 'text-ink-3 hover:text-ink-1')}>
            {active && <motion.span layoutId={`seg-${id}`} transition={spring} className="absolute inset-0 rounded-[5px] border border-line-strong bg-surface-1 shadow-sm" />}
            <span className="relative">{o.label}</span>
          </button>
        )
      })}
    </div>
  )
}
