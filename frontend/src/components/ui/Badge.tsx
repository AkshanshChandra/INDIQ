import { clsx } from 'clsx'
import type { ReactNode } from 'react'

type Tone = 'neutral' | 'accent' | 'good' | 'warning' | 'critical'
const tones: Record<Tone, string> = {
  neutral: 'border-line text-ink-2 bg-surface-2',
  accent: 'border-accent/30 text-accent bg-accent-soft',
  good: 'border-good/30 text-good bg-good/10',
  warning: 'border-warning/30 text-warning bg-warning/10',
  critical: 'border-critical/40 text-critical bg-critical/10',
}

export function Badge({ tone = 'neutral', children, className, icon }: { tone?: Tone; children: ReactNode; className?: string; icon?: ReactNode }) {
  return (
    <span className={clsx('inline-flex h-[22px] items-center gap-1 rounded-[5px] border px-1.5 text-[11.5px] font-medium leading-none whitespace-nowrap', tones[tone], className)}>
      {icon}
      {children}
    </span>
  )
}
