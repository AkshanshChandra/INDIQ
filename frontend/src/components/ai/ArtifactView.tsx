import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from 'recharts'

import type { Artifact } from '@/api/ai'
import { api } from '@/api/client'
import { BarList } from '@/components/charts/BarList'
import { ChartFrame } from '@/components/charts/ChartFrame'
import { TimeSeriesChart } from '@/components/charts/TimeSeriesChart'
import { binIndex, fmt, quantileBins } from '@/components/economy/econ'
import { Skeleton } from '@/components/ui/Skeleton'
import { useTheme } from '@/contexts/ThemeContext'
import { useThemeColors } from '@/hooks/useThemeColors'
import { sequentialColors } from '@/utils/colors'
import { formatNumber } from '@/utils/format'

/** Charts, maps and tables rendered from data the tools returned (never from the model's text). */
export function ArtifactView({ a }: { a: Artifact }) {
  if (a.type === 'line') return <LineArtifact a={a} />
  if (a.type === 'bar') return (
    <figure className="panel px-4 py-3.5">
      <figcaption className="text-[13.5px] font-semibold text-ink-1">{a.title}</figcaption>
      {a.caption && <p className="mt-0.5 mb-3 text-[12px] text-ink-3">{a.caption}</p>}
      <BarList unit={a.unit} items={a.items.map((i) => ({ key: i.id, label: i.label, value: i.value }))} />
    </figure>
  )
  if (a.type === 'map') return <MapArtifact a={a} />
  if (a.type === 'scatter') return <ScatterArtifact a={a} />
  return (
    <figure className="panel overflow-hidden">
      <figcaption className="border-b border-line px-4 py-2.5 text-[13.5px] font-semibold text-ink-1">{a.title}</figcaption>
      <div className="overflow-x-auto">
        {/* Wide enough that long indicator names stay readable on phones; the wrapper scrolls sideways. */}
        <table className="w-full min-w-[36rem] text-[12.5px]">
          <thead className="bg-surface-2 text-left text-ink-2"><tr>{a.columns.map((c) => <th key={c} className="px-3 py-1.5 font-medium whitespace-nowrap">{c}</th>)}</tr></thead>
          <tbody>
            {a.rows.map((r, i) => (
              <tr key={i} className="border-t border-line">
                {r.map((c, j) => <td key={j} className={typeof c === 'number' ? 'num px-3 py-1.5 text-right text-ink-1' : 'px-3 py-1.5 text-ink-2'}>{typeof c === 'number' ? formatNumber(c) : c}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  )
}

function LineArtifact({ a }: { a: Extract<Artifact, { type: 'line' }> }) {
  const c = useThemeColors()
  const timed = a.series.every((s) => s.points.every((p) => p.t)) && ['hour', 'day', 'month'].includes(a.granularity ?? '')
  const series = a.series.map((s, k) => ({ key: s.key, label: s.label, colorIndex: k, points: s.points.map((p) => ({ t: timed ? p.t! : p.label, value: p.value })) }))
  const rows = a.series.flatMap((s) => s.points.map((p) => ({ region: s.label, period: p.label, value: p.value })))
  return (
    <ChartFrame title={a.title} subtitle={a.caption} height={240} data={rows} legend={series.map((s, k) => ({ label: s.label, color: c.series[k % c.series.length] }))}>
      <TimeSeriesChart series={series} unit={a.unit} granularity={timed ? a.granularity! : 'label'} />
    </ChartFrame>
  )
}

function ScatterArtifact({ a }: { a: Extract<Artifact, { type: 'scatter' }> }) {
  const c = useThemeColors()
  return (
    <ChartFrame title={a.title} subtitle={a.caption} height={260} data={a.points}>
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 8, right: 16, bottom: 18, left: 4 }}>
          <CartesianGrid stroke={c.grid} />
          <XAxis type="number" dataKey="x" name={a.x_label} tick={{ fontSize: 11, fill: c.text3 }} label={{ value: a.x_label, position: 'insideBottom', offset: -10, fontSize: 11, fill: c.text3 }} />
          <YAxis type="number" dataKey="y" name={a.y_label} tick={{ fontSize: 11, fill: c.text3 }} width={56} />
          <ZAxis range={[36, 36]} />
          <Tooltip cursor={{ strokeDasharray: '3 3' }} content={({ payload }) => {
            const p = payload?.[0]?.payload as { label: string; x: number; y: number } | undefined
            return p ? <div className="rounded-md border border-line-strong bg-surface-1 px-3 py-2 text-[12px]"><b>{p.label}</b><br />x {formatNumber(p.x)} · y {formatNumber(p.y)}</div> : null
          }} />
          <Scatter data={a.points} fill={c.series[0]} />
        </ScatterChart>
      </ResponsiveContainer>
    </ChartFrame>
  )
}

/** Choropleth for states, or the districts of one state, fitted to its own extent. */
function MapArtifact({ a }: { a: Extract<Artifact, { type: 'map' }> }) {
  const { theme } = useTheme()
  const [hover, setHover] = useState<string | null>(null)
  const geo = useQuery({ queryKey: ['geojson', a.level, a.state_id], queryFn: () => api.geojson(a.level, a.state_id ?? undefined), staleTime: Infinity })
  const ramp = sequentialColors('econ', theme)
  const vals = Object.values(a.values).filter((v): v is number => v !== null)
  const bins = useMemo(() => quantileBins(vals), [a.values]) // eslint-disable-line react-hooks/exhaustive-deps
  const shapes = useMemo(() => {
    const feats = geo.data?.features ?? []
    if (!feats.length) return null
    const K = Math.cos((22 * Math.PI) / 180)
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity
    const rings: { id: string; name: string; rings: [number, number][][] }[] = []
    for (const f of feats) {
      const g = f.geometry
      const polys = g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : []
      const rs = polys.map((p) => (p[0] as number[][]).map(([x, y]) => { const px = x * K, py = -y; minX = Math.min(minX, px); maxX = Math.max(maxX, px); minY = Math.min(minY, py); maxY = Math.max(maxY, py); return [px, py] as [number, number] }))
      rings.push({ id: String(f.properties?.id), name: String(f.properties?.name), rings: rs })
    }
    const W = 600, s = W / (maxX - minX), H = (maxY - minY) * s
    return { W, H, paths: rings.map((r) => ({ ...r, d: r.rings.map((ring) => ring.map(([x, y], i) => `${i ? 'L' : 'M'}${((x - minX) * s).toFixed(1)},${((y - minY) * s).toFixed(1)}`).join('') + 'Z').join('') })) }
  }, [geo.data])
  const hv = hover ? shapes?.paths.find((p) => p.id === hover) : null
  return (
    <figure className="panel px-4 py-3.5">
      <figcaption className="text-[13.5px] font-semibold text-ink-1">{a.title}</figcaption>
      {a.caption && <p className="mt-0.5 text-[12px] text-ink-3">{a.caption}</p>}
      <div className="mt-3 grid gap-4 sm:grid-cols-[1fr_170px]">
        {shapes ? (
          <svg viewBox={`0 0 ${shapes.W} ${shapes.H.toFixed(0)}`} className="mx-auto max-h-[360px] w-full" role="img" aria-label={a.title}>
            {shapes.paths.map((p) => {
              const v = a.values[p.id]
              return <path key={p.id} d={p.d} fill={v === undefined || v === null ? 'var(--map-land)' : ramp[Math.min(binIndex(v, bins), ramp.length - 1)]}
                stroke={hover === p.id ? 'var(--text-1)' : 'var(--map-line)'} strokeWidth={hover === p.id ? 1.4 : 0.5} onMouseEnter={() => setHover(p.id)} onMouseLeave={() => setHover(null)}>
                <title>{`${p.name}: ${v === undefined || v === null ? 'no value' : fmt(v, { unit: a.unit })}`}</title>
              </path>
            })}
          </svg>
        ) : <Skeleton className="h-[300px]" />}
        <div className="flex flex-col justify-between gap-3 text-[12.5px]">
          <div className="min-h-[44px]" aria-live="polite">
            {hv ? <><p className="font-medium text-ink-1">{hv.name}</p><p className="num text-[16px] font-semibold">{a.values[hv.id] === undefined || a.values[hv.id] === null ? 'No value' : fmt(a.values[hv.id]!, { unit: a.unit })}</p></>
              : <p className="text-ink-3">Point at an area to read its value.</p>}
          </div>
          {bins.length > 0 && (
            <div>
              <div className="flex h-2 overflow-hidden rounded-[2px]">{bins.map((b) => <span key={b.color_index} className="flex-1" style={{ background: ramp[Math.min(b.color_index, ramp.length - 1)] }} />)}</div>
              <div className="num mt-1 flex justify-between text-[11px] text-ink-3"><span>{fmt(bins[0].min, { unit: a.unit })}</span><span>{fmt(bins[bins.length - 1].max, { unit: a.unit })}</span></div>
              <p className="mt-1.5 text-[11px] text-ink-3">{theme === 'dark' ? 'Brighter' : 'Darker'} is higher. Grey: no value.</p>
            </div>
          )}
        </div>
      </div>
    </figure>
  )
}
