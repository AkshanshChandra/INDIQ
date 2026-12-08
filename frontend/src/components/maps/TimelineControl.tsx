import { clsx } from 'clsx'
import { CalendarRange, ChevronLeft, ChevronRight, Pause, Play } from 'lucide-react'
import { useEffect, useId, useMemo, useState } from 'react'

import { formatDate, formatPeriod } from '@/utils/format'

/**
 * Steps through the periods that are actually stored. There is no interpolation and no tweening between periods:
 * "play" just advances to the next real observation period.
 */
export function TimelineControl({ periods, value, granularity, from, to, onChange, onRange, busy }: {
  periods: string[]
  value: string | null
  granularity: string
  from: string | null
  to: string | null
  onChange: (period: string) => void
  onRange: (from: string | null, to: string | null) => void
  busy?: boolean
}) {
  const id = useId()
  const [playing, setPlaying] = useState(false)
  const [showRange, setShowRange] = useState(!!(from || to))
  const all = useMemo(() => [...periods].sort(), [periods])
  const visible = useMemo(() => all.filter((p) => (!from || p >= from) && (!to || p <= to)), [all, from, to])
  const idx = value ? visible.indexOf(value) : visible.length - 1
  const at = idx < 0 ? visible.length - 1 : idx
  const label = (p: string | null | undefined) => formatPeriod(p, granularity)

  // Playback stops by itself at the last period.
  const isPlaying = playing && at < visible.length - 1
  // Advance one real period at a time; wait for the previous request to finish before stepping again.
  useEffect(() => {
    if (!isPlaying || busy) return
    const t = setTimeout(() => onChange(visible[at + 1]), 1100)
    return () => clearTimeout(t)
  }, [isPlaying, busy, at, visible, onChange])

  if (all.length <= 1) {
    return (
      <div className="flex items-center gap-2 px-1 text-[12px] text-ink-2">
        <CalendarRange size={14} className="text-ink-3" aria-hidden />
        <span>{all.length ? <>Single snapshot: <span className="font-medium text-ink-1">{label(all[0])}</span>. No other periods are stored.</> : 'No stored periods for this layer.'}</span>
      </div>
    )
  }

  const step = (d: number) => { const n = visible[at + d]; if (n) onChange(n) }
  // Tick labels: every period when few, otherwise evenly thinned; long monthly series get one label per year.
  const yearly = granularity === 'month' && visible.length > 24
  // Hourly data spanning several days gets one tick per day (the slider label always shows the exact hour).
  const day = (p: string) => formatDate(p, { day: 'numeric', month: 'short' })
  const multiDay = granularity === 'hour' && new Set(visible.map(day)).size > 1
  const pool = yearly ? visible.filter((p) => new Date(p).getUTCMonth() === 0)
    : multiDay ? visible.filter((p, i) => i === 0 || day(visible[i - 1]) !== day(p)) : visible
  const every = Math.ceil(pool.length / (yearly ? 7 : multiDay ? 5 : 8))
  const ticks = pool.length <= (yearly ? 7 : multiDay ? 5 : 12) ? pool : pool.filter((_, i) => i % every === 0)
  const tickLabel = (p: string, i: number) => granularity === 'hour'
    ? `${i === 0 || day(ticks[i - 1]) !== day(p) ? `${day(p)} ` : ''}${formatDate(p, { hour: '2-digit', minute: '2-digit', hour12: false })}`
    : granularity === 'month' && !yearly ? formatDate(p, { month: 'short' }) : String(new Date(p).getUTCFullYear())

  return (
    <div className="space-y-2">
      <div className="flex items-center gap-2">
        <div className="flex shrink-0 items-center">
          <button onClick={() => step(-1)} disabled={at <= 0} aria-label="Previous period" className="grid size-8 place-items-center rounded-md text-ink-2 hover:bg-surface-2 hover:text-ink-1 disabled:opacity-35"><ChevronLeft size={16} /></button>
          <button onClick={() => setPlaying(!isPlaying)} disabled={at >= visible.length - 1} aria-label={isPlaying ? 'Pause' : 'Step through periods'} aria-pressed={isPlaying}
            className="grid size-8 place-items-center rounded-full bg-accent-soft text-accent hover:bg-accent hover:text-accent-ink disabled:opacity-35">
            {isPlaying ? <Pause size={14} /> : <Play size={14} className="translate-x-px" />}
          </button>
          <button onClick={() => step(1)} disabled={at >= visible.length - 1} aria-label="Next period" className="grid size-8 place-items-center rounded-md text-ink-2 hover:bg-surface-2 hover:text-ink-1 disabled:opacity-35"><ChevronRight size={16} /></button>
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline justify-between gap-2">
            <output htmlFor={`${id}-slider`} className="num truncate text-[13px] font-medium text-ink-1" aria-live="polite">{label(visible[at])}</output>
            <span className="num shrink-0 text-[10.5px] text-ink-3">{at + 1} / {visible.length}</span>
          </div>
          <input id={`${id}-slider`} type="range" min={0} max={visible.length - 1} step={1} value={at} onChange={(e) => onChange(visible[Number(e.target.value)])}
            aria-label="Observation period" aria-valuetext={label(visible[at])} className="timeline-range w-full cursor-pointer accent-[var(--accent)]" />
          <div className="num relative -mt-0.5 hidden h-3 text-[9.5px] text-ink-3 sm:block" aria-hidden>
            {ticks.map((p, ti) => {
              const i = visible.indexOf(p)
              const pct = visible.length > 1 ? (i / (visible.length - 1)) * 100 : 0
              return <span key={p} className={clsx('absolute whitespace-nowrap', ti === 0 && pct === 0 ? '' : pct === 100 ? '-translate-x-full' : '-translate-x-1/2')} style={{ left: pct === 0 ? 0 : pct === 100 ? '100%' : `calc(8px + (100% - 16px) * ${pct / 100})` }}>{tickLabel(p, ti)}</span>
            })}
          </div>
        </div>
        <button onClick={() => setShowRange((s) => !s)} aria-expanded={showRange} aria-controls={`${id}-range`} title="Date range"
          className={clsx('grid size-8 shrink-0 place-items-center rounded-md hover:bg-surface-2 hover:text-ink-1', from || to ? 'text-accent' : 'text-ink-3')} aria-label="Date range">
          <CalendarRange size={15} />
        </button>
      </div>
      {showRange && (
        <div id={`${id}-range`} className="flex flex-wrap items-center gap-2 border-t border-line pt-2 text-[12px] text-ink-2">
          <label htmlFor={`${id}-from`}>From</label>
          <select id={`${id}-from`} value={from ?? ''} onChange={(e) => onRange(e.target.value || null, to)}
            className="h-7 rounded-md border border-line bg-surface-2 px-1.5 text-[12px] text-ink-1 outline-none focus:border-line-strong">
            <option value="">{label(all[0])} (first)</option>
            {all.filter((p) => !to || p <= to).map((p) => <option key={p} value={p}>{label(p)}</option>)}
          </select>
          <label htmlFor={`${id}-to`}>to</label>
          <select id={`${id}-to`} value={to ?? ''} onChange={(e) => onRange(from, e.target.value || null)}
            className="h-7 rounded-md border border-line bg-surface-2 px-1.5 text-[12px] text-ink-1 outline-none focus:border-line-strong">
            <option value="">{label(all[all.length - 1])} (latest)</option>
            {all.filter((p) => !from || p >= from).map((p) => <option key={p} value={p}>{label(p)}</option>)}
          </select>
          {(from || to) && <button onClick={() => onRange(null, null)} className="text-accent hover:underline">Clear</button>}
          <span className="basis-full text-[10.5px] text-ink-3">Also limits the trend charts. Only stored periods are listed.</span>
        </div>
      )}
    </div>
  )
}
