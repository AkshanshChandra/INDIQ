import { motion, useReducedMotion } from 'motion/react'
import { useMemo, useState } from 'react'

// Lightweight SVG rendering of real state boundaries for the landing hero.
// Equirectangular projection with cos(22°) x-scaling: adequate for India's extent.
const K = Math.cos((22 * Math.PI) / 180)
const BOUNDS = { minX: 68 * K, maxX: 97.5 * K, minY: -37.2, maxY: -6.5 }
const W = 1000
const H = (W * (BOUNDS.maxY - BOUNDS.minY)) / (BOUNDS.maxX - BOUNDS.minX)

export const project = (lon: number, lat: number): [number, number] => [
  ((lon * K - BOUNDS.minX) / (BOUNDS.maxX - BOUNDS.minX)) * W,
  ((-lat - BOUNDS.minY) / (BOUNDS.maxY - BOUNDS.minY)) * H,
]

function pathFor(geom: GeoJSON.Geometry): string {
  const polys = geom.type === 'Polygon' ? [geom.coordinates] : geom.type === 'MultiPolygon' ? geom.coordinates : []
  let d = ''
  for (const poly of polys) for (const ring of poly) {
    ring.forEach(([x, y]: GeoJSON.Position, i: number) => {
      const [px, py] = project(x, y)
      d += `${i ? 'L' : 'M'}${px.toFixed(1)},${py.toFixed(1)}`
    })
    d += 'Z'
  }
  return d
}

export interface SvgMarker { id: string; lon: number; lat: number; color: string; label: string; value: string; emphasis?: boolean }

export function IndiaSvgMap({ geojson, fills, markers = [], onRegion, className }: {
  geojson: GeoJSON.FeatureCollection; fills?: Record<string, string>; markers?: SvgMarker[]; onRegion?: (id: string, name: string) => void; className?: string
}) {
  const reduce = useReducedMotion()
  const [hover, setHover] = useState<string | null>(null)
  const paths = useMemo(() => geojson.features.map((f: GeoJSON.Feature) => ({ id: String(f.properties?.id), name: String(f.properties?.name), d: pathFor(f.geometry) })), [geojson])
  return (
    <svg viewBox={`0 0 ${W} ${H.toFixed(0)}`} className={className} role="img" aria-label="Map of India's states and union territories">
      <g>
        {paths.map((p, i) => (
          <motion.path key={p.id} d={p.d} fill={fills?.[p.id] ?? 'var(--map-land)'} stroke="var(--map-line)" strokeWidth={0.7}
            initial={reduce ? false : { opacity: 0 }} animate={{ opacity: hover && hover !== p.id ? 0.55 : 1 }} transition={{ duration: 0.4, delay: reduce ? 0 : i * 0.012 }}
            onMouseEnter={() => setHover(p.id)} onMouseLeave={() => setHover(null)} onClick={() => onRegion?.(p.id, p.name)}
            style={{ cursor: onRegion ? 'pointer' : 'default' }}>
            <title>{p.name}</title>
          </motion.path>
        ))}
      </g>
      <g>
        {markers.map((m) => {
          const [x, y] = project(m.lon, m.lat)
          return (
            <g key={m.id} transform={`translate(${x.toFixed(1)},${y.toFixed(1)})`}>
              {m.emphasis && !reduce && (
                <motion.circle r={6} fill="none" stroke={m.color} strokeWidth={1.2} initial={{ r: 4, opacity: 0.9 }} animate={{ r: 16, opacity: 0 }}
                  transition={{ duration: 2.4, repeat: Infinity, ease: 'easeOut', delay: (m.id.length % 7) * 0.3 }} />
              )}
              <circle r={m.emphasis ? 4.2 : 2.4} fill={m.color} stroke="var(--surface-1)" strokeWidth={0.8}><title>{`${m.label}: ${m.value}`}</title></circle>
            </g>
          )
        })}
      </g>
    </svg>
  )
}
