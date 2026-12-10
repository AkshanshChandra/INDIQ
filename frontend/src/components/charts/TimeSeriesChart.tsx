import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { useThemeColors } from '@/hooks/useThemeColors'
import { formatNumber, formatPeriod } from '@/utils/format'

/** Granularities whose tick label is the full period label; others are shown as a year. `label`: x values are already labels. */
const TICK_GRANULARITY = new Set(['hour', 'month', 'fiscal_year', 'agri_year', 'survey', 'census', 'label'])

export interface TSSeries { key: string; label: string; colorIndex: number; /** fixed colour, e.g. for a categorical meaning shared with another chart */ color?: string; points: { t: string; value: number | null; n?: number | null }[] }

/** Multi-series line chart on ONE y-axis. Callers must only pass series with the same unit. */
export function TimeSeriesChart({ series, unit, granularity, reference, markT }: {
  series: TSSeries[]; unit: string; granularity: string; reference?: { value: number; label: string }
  /** Highlight one period (e.g. the period shown on the map) with a vertical rule. */
  markT?: string | null
}) {
  const c = useThemeColors()
  const byT = new Map<string, Record<string, number | string | null>>()
  for (const s of series) for (const p of s.points) {
    const row = byT.get(p.t) ?? { t: p.t }
    row[s.key] = p.value
    if (p.n !== undefined && p.n !== null) row[`${s.key}__n`] = p.n
    byT.set(p.t, row)
  }
  const data = Array.from(byT.values()).sort((a, b) => String(a.t).localeCompare(String(b.t)))
  const sparse = data.length <= 2
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: 4 }}>
        <CartesianGrid stroke={c.grid} vertical={false} />
        <XAxis dataKey="t" tickFormatter={(t) => formatPeriod(t, TICK_GRANULARITY.has(granularity) ? granularity : 'year')}
          tick={{ fill: c.text3, fontSize: 11 }} axisLine={{ stroke: c.border }} tickLine={false} minTickGap={28} />
        <YAxis tick={{ fill: c.text3, fontSize: 11, fontFamily: 'IBM Plex Mono' }} axisLine={false} tickLine={false} width={52}
          tickFormatter={(v) => formatNumber(v, Math.abs(v) >= 1e5 ? { notation: 'compact', maximumFractionDigits: 1 } : {})} />
        {markT && data.some((d) => d.t === markT) && <ReferenceLine x={markT} stroke={c.series[0]} strokeOpacity={0.55} strokeDasharray="3 3" ifOverflow="extendDomain" />}
        {reference && <ReferenceLine y={reference.value} stroke={c.text3} strokeDasharray="4 4" label={{ value: reference.label, fill: c.text3, fontSize: 10.5, position: 'insideTopLeft' }} />}
        <Tooltip cursor={{ stroke: c.text3, strokeWidth: 1 }}
          content={({ active, payload, label }) => active && payload?.length ? (
            <div className="rounded-md border border-line-strong bg-surface-1 px-3 py-2 text-[12px] shadow-panel">
              <p className="mb-1 text-ink-3">{formatPeriod(String(label), granularity)}</p>
              {payload.map((p) => {
                const s = series.find((x) => x.key === p.dataKey)
                const n = (p.payload as Record<string, unknown>)[`${p.dataKey}__n`]
                return (
                  <p key={String(p.dataKey)} className="flex items-center gap-2 text-ink-1">
                    <span className="h-[3px] w-3 rounded-full" style={{ background: p.color }} aria-hidden />
                    <span className="text-ink-2">{s?.label}</span>
                    <span className="num ml-auto pl-3 font-medium">{formatNumber(p.value as number)} {unit === 'index' ? '' : unit}</span>
                    {n !== undefined && <span className="num text-[10.5px] text-ink-3">n={String(n)}</span>}
                  </p>
                )
              })}
            </div>
          ) : null} />
        {series.map((s) => (
          <Line key={s.key} dataKey={s.key} name={s.label} stroke={s.color ?? c.series[s.colorIndex % c.series.length]} strokeWidth={2} connectNulls={false} isAnimationActive
            animationDuration={600} dot={sparse ? { r: 4, strokeWidth: 0, fill: s.color ?? c.series[s.colorIndex % c.series.length] } : false}
            activeDot={{ r: 4, strokeWidth: 2, stroke: c.surface }} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  )
}
