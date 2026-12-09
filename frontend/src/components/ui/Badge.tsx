import { clsx } from 'clsx'
import type { ReactNode } from 'react'

type Tone = 'neutral' | 'accent' | 'good' | 'warning' | 'critical'
const tones: Record<Tone, string> = {
  neutral: 'border-line text-ink-2 bg-surface-2',
  accent: 'border-transparent text-accent bg-accent-soft',
  good: 'border-transparent text-good bg-good/10',
  warning: 'border-transparent text-warning bg-warning/10',
  critical: 'border-transparent text-critical bg-critical/10',
}

export function Badge({ tone = 'neutral', children, className, icon }: { tone?: Tone; children: ReactNode; className?: string; icon?: ReactNode }) {
  return (
    <span className={clsx('inline-flex h-5 items-center gap-1 rounded-[4px] border px-1.5 text-[11.5px] font-medium leading-none whitespace-nowrap', tones[tone], className)}>
      {icon}
      {children}
    </span>
  )
}
