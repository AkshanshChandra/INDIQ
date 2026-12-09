import { Download, Image as ImageIcon } from 'lucide-react'
import { useRef, type ReactNode } from 'react'

import { downloadBlob, downloadSvg, slug, toCsv } from '@/utils/download'
import { track } from '@/analytics'

export interface LegendItem { label: string; color: string; dashed?: boolean }

/** Wraps a chart with a title, legend and export actions (CSV of the plotted data, SVG of the figure). */
export function ChartFrame({ title, subtitle, legend, data, children, actions, footer, height = 260 }: {
  title: string; subtitle?: ReactNode; legend?: LegendItem[]; data?: Record<string, unknown>[]; children: ReactNode; actions?: ReactNode; footer?: ReactNode; height?: number
}) {
  const ref = useRef<HTMLDivElement>(null)
  return (
    <figure className="panel flex flex-col">
      <div className="flex flex-wrap items-start justify-between gap-2 px-4 pt-3.5">
        <div className="min-w-0">
          <figcaption className="text-[13.5px] font-semibold tracking-[-0.01em] text-ink-1">{title}</figcaption>
          {subtitle && <p className="mt-0.5 text-[12px] text-ink-3">{subtitle}</p>}
        </div>
        <div className="flex items-center gap-1" data-print-hide>
          {actions}
          {data && data.length > 0 && (
            <button onClick={() => { downloadBlob(toCsv(data), `${slug(title)}.csv`, 'text/csv'); track('file_download', { file_name: `${slug(title)}.csv`, file_extension: 'csv' }) }} className="grid size-7 place-items-center rounded-md text-ink-3 hover:bg-surface-2 hover:text-ink-1"
              aria-label={`Download data for ${title} as CSV`} title="Download CSV"><Download size={14} /></button>
          )}
          <button onClick={() => downloadSvg(ref.current, `${slug(title)}.svg`)} className="grid size-7 place-items-center rounded-md text-ink-3 hover:bg-surface-2 hover:text-ink-1"
            aria-label={`Download ${title} as SVG image`} title="Download SVG"><ImageIcon size={14} /></button>
        </div>
      </div>
      {legend && legend.length > 1 && (
        <ul className="flex flex-wrap gap-x-4 gap-y-1 px-4 pt-2" aria-label="Legend">
          {legend.map((l) => (
            <li key={l.label} className="flex items-center gap-1.5 text-[12px] text-ink-2">
              <span className="h-[3px] w-3.5 rounded-full" style={{ background: l.color }} aria-hidden />{l.label}
            </li>
          ))}
        </ul>
      )}
      <div ref={ref} className="px-2 pt-2 pb-3" style={{ height }}>{children}</div>
      {footer && <div className="border-t border-line px-4 py-2 text-[11.5px] text-ink-3">{footer}</div>}
    </figure>
  )
}
