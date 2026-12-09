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

export function IndiaSvgMap({ geojson, fills, markers = [], onRegion, onHover, className, label = "Map of India's states and union territories" }: {
  geojson: GeoJSON.FeatureCollection; fills?: Record<string, string>; markers?: SvgMarker[]; onRegion?: (id: string, name: string) => void
  onHover?: (id: string | null) => void; className?: string; label?: string
}) {
  const [hover, setHover] = useState<string | null>(null)
  const paths = useMemo(() => geojson.features.map((f: GeoJSON.Feature) => ({ id: String(f.properties?.id), name: String(f.properties?.name), d: pathFor(f.geometry) })), [geojson])
  const set = (id: string | null) => { setHover(id); onHover?.(id) }
  return (
    <svg viewBox={`0 0 ${W} ${H.toFixed(0)}`} className={className} role="group" aria-label={label}>
      <g>
        {paths.map((p) => (
          <path key={p.id} d={p.d} fill={fills?.[p.id] ?? 'var(--map-land)'} stroke={hover === p.id ? 'var(--text-1)' : 'var(--map-line)'} strokeWidth={hover === p.id ? 1.6 : 0.7}
            onMouseEnter={() => set(p.id)} onMouseLeave={() => set(null)} onFocus={() => set(p.id)} onBlur={() => set(null)}
            onClick={() => onRegion?.(p.id, p.name)} onKeyDown={(e) => { if (onRegion && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); onRegion(p.id, p.name) } }}
            tabIndex={onRegion ? 0 : undefined} role={onRegion ? 'link' : undefined} aria-label={onRegion ? p.name : undefined}
            className="outline-none transition-[stroke] duration-100" style={{ cursor: onRegion ? 'pointer' : 'default' }}>
            <title>{p.name}</title>
          </path>
        ))}
        {hover && paths.filter((p) => p.id === hover).map((p) => <path key="hl" d={p.d} fill="none" stroke="var(--text-1)" strokeWidth={1.6} pointerEvents="none" />)}
      </g>
      <g>
        {markers.map((m) => {
          const [x, y] = project(m.lon, m.lat)
          return (
            <circle key={m.id} cx={x.toFixed(1)} cy={y.toFixed(1)} r={m.emphasis ? 4.2 : 2.4} fill={m.color} stroke="var(--surface-1)" strokeWidth={0.8}>
              <title>{`${m.label}: ${m.value}`}</title>
            </circle>
          )
        })}
      </g>
    </svg>
  )
}
