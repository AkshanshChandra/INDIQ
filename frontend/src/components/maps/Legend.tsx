import type { LegendBin } from '@/types/api'
import { AQI_CATEGORIES } from '@/utils/colors'
import { formatNumber } from '@/utils/format'

export function SequentialLegend({ bins, colors, unit, title }: { bins: LegendBin[]; colors: string[]; unit: string; title: string }) {
  if (!bins.length) return null
  return (
    <figure aria-label={`${title} legend`}>
      <figcaption className="mb-1.5 flex items-baseline justify-between gap-2 text-[11.5px] text-ink-2"><span>{title}</span><span className="num text-ink-3">{unit}</span></figcaption>
      <div className="flex h-2.5 overflow-hidden rounded-sm">
        {bins.map((b) => <span key={b.color_index} className="flex-1" style={{ background: colors[Math.min(b.color_index, colors.length - 1)] }} />)}
      </div>
      <div className="num mt-1 flex justify-between text-[10.5px] text-ink-3">
        <span>{formatNumber(bins[0].min)}</span>
        <span>{formatNumber(bins[Math.floor(bins.length / 2)].min)}</span>
        <span>{formatNumber(bins[bins.length - 1].max)}</span>
      </div>
      <p className="mt-1 text-[10.5px] text-ink-3">Quantile classes · blank = no data</p>
    </figure>
  )
}

export function AqiLegend({ title = 'CPCB National AQI' }: { title?: string }) {
  return (
    <figure aria-label="AQI legend">
      <figcaption className="mb-1.5 text-[11.5px] text-ink-2">{title}</figcaption>
      <ul className="grid grid-cols-3 gap-x-3 gap-y-1">
        {AQI_CATEGORIES.map((c) => (
          <li key={c.label} className="flex items-center gap-1.5 text-[11px] text-ink-2">
            <span className="size-2.5 shrink-0 rounded-[2px]" style={{ background: c.color }} aria-hidden />
            <span className="truncate">{c.label}</span>
            <span className="num ml-auto text-[10px] text-ink-3">{c.min}</span>
          </li>
        ))}
      </ul>
    </figure>
  )
}
