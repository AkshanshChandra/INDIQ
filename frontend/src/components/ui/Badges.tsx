import { clsx } from 'clsx'
import { ShieldCheck } from 'lucide-react'

import { aqiCategory } from '@/utils/colors'

import { Badge } from './Badge'

export function QualityBadge({ score, grade, className }: { score: number | null | undefined; grade: string | null | undefined; className?: string }) {
  if (score === null || score === undefined) return <Badge className={className}>Quality n/a</Badge>
  const tone = score >= 90 ? 'good' : score >= 75 ? 'accent' : score >= 60 ? 'warning' : 'critical'
  return (
    <Badge tone={tone} className={className} icon={<ShieldCheck size={12} aria-hidden />}>
      <span className="num">{score.toFixed(0)}</span>
      <span className="sr-only">out of 100,</span> grade {grade}
    </Badge>
  )
}

export function AqiChip({ value, size = 'md', className }: { value: number | null | undefined; size?: 'sm' | 'md'; className?: string }) {
  const cat = aqiCategory(value)
  if (!cat || value === null || value === undefined) return <Badge className={className}>No reading</Badge>
  return (
    <span className={clsx('inline-flex items-center gap-1.5 rounded-[5px] font-medium leading-none', size === 'sm' ? 'h-5 px-1.5 text-[11px]' : 'h-6 px-2 text-xs', className)}
      style={{ background: cat.color, color: cat.ink }}>
      <span className="num font-semibold">{Math.round(value)}</span>
      <span>{cat.label}</span>
    </span>
  )
}

export function StatusDot({ status }: { status: string }) {
  const color = status === 'succeeded' || status === 'active' || status === 'integrated' ? 'bg-good' : status === 'failed' ? 'bg-critical'
    : status === 'running' || status === 'queued' ? 'bg-accent' : 'bg-warning'
  return <span className={clsx('inline-block size-1.5 rounded-full', color)} aria-hidden />
}
