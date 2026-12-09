import { motion, useReducedMotion } from 'motion/react'

import { BarList } from '@/components/charts/BarList'
import { ChartFrame } from '@/components/charts/ChartFrame'
import { TimeSeriesChart } from '@/components/charts/TimeSeriesChart'
import type { EconSectors, SectorGroup } from '@/types/api'
import { formatNumber } from '@/utils/format'

import { SECTOR_COLOR } from './econ'

/** A 100% bar of primary / secondary / tertiary shares with labelled segments. */
export function SectorBar({ groups, label }: { groups: SectorGroup[]; label?: string }) {
  const reduce = useReducedMotion()
  return (
    <div>
      {label && <p className="mb-1 text-[12px] text-ink-2">{label}</p>}
      <div className="flex h-7 overflow-hidden rounded-md ring-1 ring-line" role="img" aria-label={groups.map((g) => `${g.label} ${g.share.toFixed(1)}%`).join(', ')}>
        {groups.map((g, i) => (
          <motion.div key={g.id} className="flex items-center justify-center overflow-hidden text-[11px] font-medium text-[#06121c]" style={{ background: SECTOR_COLOR[g.id] }}
            initial={reduce ? false : { width: 0 }} animate={{ width: `${g.share}%` }} transition={{ duration: 0.6, delay: reduce ? 0 : i * 0.05, ease: [0.22, 1, 0.36, 1] }}>
            {g.share >= 9 && <span className="num truncate px-1">{g.share.toFixed(1)}%</span>}
          </motion.div>
        ))}
      </div>
    </div>
  )
}

export function SectorLegend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[11.5px] text-ink-2" aria-label="Sectors">
      {(['primary', 'secondary', 'tertiary'] as const).map((s) => (
        <li key={s} className="flex items-center gap-1.5"><span className="size-2.5 rounded-[2px]" style={{ background: SECTOR_COLOR[s] }} aria-hidden />
          {s === 'primary' ? 'Primary (agriculture, mining)' : s === 'secondary' ? 'Secondary (manufacturing, utilities, construction)' : 'Tertiary (services)'}</li>
      ))}
    </ul>
  )
}

/** Sector composition of one region: share bar (with India for reference), industries, and history of the three shares. */
export function SectorComposition({ data, regionName }: { data: EconSectors; regionName: string }) {
  if (data.status !== 'ok' || !data.groups || !data.industries) return <p className="text-[12.5px] text-ink-3">{data.reason ?? 'No sector breakdown is stored.'}</p>
  const national = data.national_groups
  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <SectorBar groups={data.groups} label={`${regionName}, ${data.period_label}`} />
        {national && <SectorBar groups={data.groups.map((g) => ({ ...g, share: national[g.id] ?? 0 }))} label={`India, ${data.period_label}`} />}
        <SectorLegend />
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <div>
          <p className="eyebrow mb-2">Share of GVA by industry, {data.period_label}</p>
          <BarList unit="%" items={[...data.industries].sort((a, b) => b.share - a.share).map((i) => ({ key: i.id, label: i.name, value: i.share, color: SECTOR_COLOR[i.sector] }))} />
          <p className="mt-2 text-[11.5px] text-ink-3">Total GVA <span className="num text-ink-2">₹{formatNumber((data.total_gva ?? 0) / 1e5, { maximumFractionDigits: 2 })} lakh crore</span>, current prices, base {data.base_year}{data.revision ? ` · ${data.revision}` : ''}.</p>
        </div>
        {data.history && data.history.length > 1 && (
          <ChartFrame title="Sector shares over time" subtitle="% of GVA at current prices" height={220} data={data.history}>
            <TimeSeriesChart unit="%" granularity="label" series={(['primary', 'secondary', 'tertiary'] as const).map((g, k) => ({
              key: g, label: g[0].toUpperCase() + g.slice(1), colorIndex: [5, 3, 0][k], points: data.history!.map((h) => ({ t: h.period_label, value: h[g] })),
            }))} />
          </ChartFrame>
        )}
      </div>
      {data.method && <p className="text-[11.5px] text-ink-3">{data.method}</p>}
    </div>
  )
}
