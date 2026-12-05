import { clsx } from 'clsx'
import { ArrowDownRight, ArrowUpRight, BarChart3, Scale, TrendingUp, Zap } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Sparkline } from '@/components/charts/Sparkline'
import { Badge } from '@/components/ui/Badge'
import type { Insight } from '@/types/api'
import { formatDate } from '@/utils/format'

export const KIND = {
  anomaly: { label: 'Anomaly', icon: Zap },
  trend: { label: 'Trend', icon: TrendingUp },
  ranking: { label: 'Ranking', icon: BarChart3 },
  contrast: { label: 'Regional contrast', icon: Scale },
} as const

export function InsightCard({ i }: { i: Insight }) {
  const K = KIND[i.kind]
  const series = (i.evidence.series as { value: number }[] | undefined)?.map((p) => p.value)
  return (
    <Link to={`/insights/${i.id}`} className="group flex h-full flex-col border-b border-line bg-surface-1 p-4 transition-colors hover:bg-surface-2 md:border-r">
      <div className="flex items-center gap-2">
        <Badge icon={<K.icon size={11} aria-hidden />}>{K.label}</Badge>
        {i.direction && (
          <span className={clsx('inline-flex items-center text-[11.5px]', i.direction === 'up' ? 'text-accent' : 'text-serious')}>
            {i.direction === 'up' ? <ArrowUpRight size={13} aria-hidden /> : <ArrowDownRight size={13} aria-hidden />}{i.direction === 'up' ? 'Higher' : 'Lower'}
          </span>
        )}
        <span className="num ml-auto text-[11px] text-ink-3">{formatDate(i.period_end, { month: 'short', year: 'numeric' })}</span>
      </div>
      <h3 className="mt-2.5 text-[14px] leading-snug font-medium text-ink-1">{i.title}</h3>
      <p className="mt-1.5 line-clamp-3 flex-1 text-[12.5px] text-ink-2">{i.summary}</p>
      {series && series.length > 2 && <div className="mt-3"><Sparkline values={series} width={220} height={34} label={`Evidence series for ${i.title}`} color={i.direction === 'down' ? 'var(--series-2)' : 'var(--series-1)'} /></div>}
    </Link>
  )
}
