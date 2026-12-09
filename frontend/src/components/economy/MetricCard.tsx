import { clsx } from 'clsx'
import { ArrowDownRight, ArrowUpRight, ExternalLink, Info, Minus, Slash } from 'lucide-react'

import { Sparkline } from '@/components/charts/Sparkline'
import type { ProfileCard } from '@/types/api'

import { fmt, LEVEL_NAME, unitLabel } from './econ'
import { RevisionBadge } from './ValueKind'

function Change({ card }: { card: ProfileCard }) {
  const prev = card.previous
  if (!prev || prev.change_pct === null || card.value === undefined) return null
  const up = prev.change > 0
  const good = card.indicator.higher_is === 'neutral' ? null : (card.indicator.higher_is === 'better') === up
  const Icon = prev.change === 0 ? Minus : up ? ArrowUpRight : ArrowDownRight
  const pts = card.indicator.unit === '%'
  return (
    <span className={clsx('inline-flex items-center gap-0.5 text-[11.5px]', good === null ? 'text-ink-2' : good ? 'text-good' : 'text-critical')}>
      <Icon size={12} aria-hidden />
      <span className="num">{pts ? `${prev.change > 0 ? '+' : ''}${prev.change.toFixed(2)} pts` : `${prev.change_pct > 0 ? '+' : ''}${prev.change_pct.toFixed(1)}%`}</span>
      <span className="text-ink-3">vs {prev.period_label}</span>
    </span>
  )
}

/** One indicator for one region: value, period, change, rank and references, or an explicit unavailable state. */
export function MetricCard({ card, onSelect, selected, regionLevel }: { card: ProfileCard; onSelect?: () => void; selected?: boolean; regionLevel: string }) {
  const ind = card.indicator
  if (card.status !== 'available') {
    return (
      <div className="flex h-full flex-col rounded-lg border border-dashed border-line bg-surface-1/50 px-3.5 py-3">
        <p className="flex items-center gap-1.5 text-[12.5px] text-ink-2"><Slash size={12} className="text-ink-3" aria-hidden />{ind.short_name}</p>
        <p className="mt-1 text-[12px] text-ink-3">{card.status === 'unavailable_at_level' ? `Not published for ${LEVEL_NAME[regionLevel]?.toLowerCase() ?? regionLevel}` : 'No value for this region'}</p>
        <p className="mt-1.5 text-[11.5px] leading-snug text-ink-3">
          {card.status === 'unavailable_at_level'
            ? <>Available for {card.supported_levels?.map((l) => LEVEL_NAME[l].toLowerCase()).join(' and ')}{card.latest_period_label ? <> · latest {card.latest_period_label}</> : null}</>
            : card.reason}
        </p>
        {card.source_url && <a href={card.source_url} target="_blank" rel="noreferrer" className="mt-auto inline-flex items-center gap-1 pt-2 text-[11.5px] text-accent hover:underline">Source <ExternalLink size={10} aria-hidden /></a>}
      </div>
    )
  }
  const Wrapper = onSelect ? 'button' : 'div'
  return (
    <Wrapper {...(onSelect ? { type: 'button' as const, onClick: onSelect, 'aria-pressed': selected } : {})}
      className={clsx('flex h-full w-full flex-col rounded-lg border bg-surface-1 px-3.5 py-3 text-left transition-colors',
        selected ? 'border-accent/60 ring-1 ring-accent/30' : 'border-line', onSelect && 'hover:border-line-strong')}>
      <div className="flex items-start justify-between gap-2">
        <p className="min-w-0 text-[12.5px] leading-snug text-ink-2">{ind.short_name}</p>
        {card.series && card.series.length > 2 && <Sparkline values={card.series.map((p) => p.value)} label={`${ind.short_name} trend`} width={64} height={22} />}
      </div>
      <p className="num mt-1.5 text-[20px] leading-tight font-medium tracking-[-0.02em] text-ink-1">{fmt(card.value, ind)}</p>
      <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[11.5px] text-ink-3">
        <span>{card.period_label}</span><RevisionBadge revision={card.revision} />
      </p>
      <div className="mt-1.5 space-y-0.5"><Change card={card} /></div>
      <div className="mt-auto space-y-0.5 pt-2 text-[11.5px] text-ink-3">
        {card.rank && <p><span className="num text-ink-2">#{card.rank.rank}</span> of <span className="num">{card.rank.of}</span> {card.rank.scope}</p>}
        {card.state_rank && <p><span className="num text-ink-2">#{card.state_rank.rank}</span> of <span className="num">{card.state_rank.of}</span> {card.state_rank.scope}</p>}
        {card.parent && <p>State: <span className="num text-ink-2">{fmt(card.parent.value, ind)}</span></p>}
        {card.national && <p>India: <span className="num text-ink-2">{fmt(card.national.value, ind)}</span></p>}
        {card.notes && card.notes.length > 0 && <p className="flex gap-1 text-warning" title={card.notes.join(' ')}><Info size={12} className="mt-px shrink-0" aria-hidden />Boundary or territory note</p>}
      </div>
      <p className="sr-only">{unitLabel(ind)}</p>
    </Wrapper>
  )
}
