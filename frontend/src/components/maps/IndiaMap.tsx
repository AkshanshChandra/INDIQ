import 'maplibre-gl/dist/maplibre-gl.css'

import { Maximize2, Minimize2, Minus, Plus, RotateCcw } from 'lucide-react'
import * as maplibregl from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import type { ExpressionSpecification, GeoJSONSource, Map as MLMap, MapLayerMouseEvent, MapMouseEvent } from 'maplibre-gl'
import { forwardRef, useEffect, useImperativeHandle, useRef, useState, type ReactNode } from 'react'

import { useTheme } from '@/contexts/ThemeContext'
import type { StationCollection } from '@/types/api'
import { AQI_CATEGORIES, cssVar } from '@/utils/colors'

maplibregl.setWorkerUrl(workerUrl)

export const INDIA_BOUNDS: [[number, number], [number, number]] = [[67.5, 6.0], [98.5, 37.6]]
const ATTRIBUTION = 'Boundaries: <a href="https://datameet.org" target="_blank" rel="noreferrer">DataMeet</a> (CC BY 2.5 IN), Pathways/LGD (ODbL) via <a href="https://www.geoboundaries.org" target="_blank" rel="noreferrer">geoBoundaries</a> · For visualisation only'

export interface IndiaMapHandle { flyToRegion: (id: string) => boolean; flyToPoint: (lon: number, lat: number, zoom?: number) => void; reset: () => void }

interface Props {
  geojson?: GeoJSON.FeatureCollection
  colorFor: (id: string) => string | null
  colorKey: string // changes when colours change, to trigger repaint
  selectedId?: string | null
  onSelect?: (id: string | null, name?: string) => void
  renderTooltip?: (id: string, name: string) => ReactNode
  stations?: StationCollection
  showStations?: boolean
  showHeatmap?: boolean
  showFill?: boolean
  onStationClick?: (props: Record<string, unknown>) => void
  interactive?: boolean
  leftInset?: number
  className?: string
  ariaLabel: string
}

function bboxOf(geom: GeoJSON.Geometry): [[number, number], [number, number]] {
  let minX = 180, minY = 90, maxX = -180, maxY = -90
  const walk = (c: unknown): void => {
    if (Array.isArray(c) && typeof c[0] === 'number') {
      const [x, y] = c as number[]
      minX = Math.min(minX, x); maxX = Math.max(maxX, x); minY = Math.min(minY, y); maxY = Math.max(maxY, y)
    } else if (Array.isArray(c)) c.forEach(walk)
  }
  walk((geom as GeoJSON.Polygon).coordinates)
  return [[minX, minY], [maxX, maxY]]
}

const aqiColorExpr = (): ExpressionSpecification => [
  'step', ['coalesce', ['get', 'value'], -1], cssVar('--text-3') || '#7a89a3',
  0, AQI_CATEGORIES[0].color, 51, AQI_CATEGORIES[1].color, 101, AQI_CATEGORIES[2].color,
  201, AQI_CATEGORIES[3].color, 301, AQI_CATEGORIES[4].color, 401, AQI_CATEGORIES[5].color,
]

export const IndiaMap = forwardRef<IndiaMapHandle, Props>(function IndiaMap(props, ref) {
  const { geojson, colorFor, colorKey, selectedId, onSelect, renderTooltip, stations, showStations = false, showHeatmap = false, showFill = true,
    onStationClick, interactive = true, leftInset = 0, className, ariaLabel } = props
  const container = useRef<HTMLDivElement>(null)
  const wrapper = useRef<HTMLDivElement>(null)
  const map = useRef<MLMap | null>(null)
  const [ready, setReady] = useState(false)
  const [hover, setHover] = useState<{ id: string; name: string; x: number; y: number } | null>(null)
  const [fullscreen, setFullscreen] = useState(false)
  const { theme } = useTheme()
  const hoverId = useRef<string | null>(null)
  const cb = useRef({ onSelect, onStationClick })
  cb.current = { onSelect, onStationClick }

  // ---- init once
  useEffect(() => {
    if (!container.current) return
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const m = new maplibregl.Map({
      container: container.current,
      style: { version: 8, sources: {}, layers: [{ id: 'bg', type: 'background', paint: { 'background-color': cssVar('--map-water') || '#070b14' } }] },
      bounds: INDIA_BOUNDS,
      fitBoundsOptions: { padding: { top: 16, bottom: 16, right: 16, left: container.current.clientWidth > 900 ? leftInset || 16 : 16 } },
      attributionControl: false,
      interactive,
      dragRotate: false,
      pitchWithRotate: false,
      maxBounds: [[55, -2], [110, 45]],
      fadeDuration: reduce ? 0 : 200,
    })
    m.touchZoomRotate.disableRotation()
    m.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: ATTRIBUTION }), 'bottom-right')
    m.on('load', () => {
      m.addSource('regions', { type: 'geojson', data: { type: 'FeatureCollection', features: [] }, promoteId: 'id' })
      m.addSource('stations', { type: 'geojson', data: { type: 'FeatureCollection', features: [] } })
      m.addLayer({ id: 'region-fill', type: 'fill', source: 'regions', paint: { 'fill-color': ['coalesce', ['feature-state', 'color'], cssVar('--map-land')], 'fill-opacity': ['case', ['boolean', ['feature-state', 'hover'], false], 1, 0.92] } })
      m.addLayer({ id: 'region-line', type: 'line', source: 'regions', paint: { 'line-color': cssVar('--map-line'), 'line-width': ['interpolate', ['linear'], ['zoom'], 3, 0.4, 7, 1] } })
      m.addLayer({ id: 'region-hover', type: 'line', source: 'regions', paint: { 'line-color': cssVar('--text-1'), 'line-width': ['case', ['boolean', ['feature-state', 'hover'], false], 1.4, 0], 'line-opacity': 0.8 } })
      m.addLayer({ id: 'region-selected', type: 'line', source: 'regions', filter: ['==', ['get', 'id'], ''], paint: { 'line-color': cssVar('--accent'), 'line-width': 2.4 } })
      m.addLayer({ id: 'station-heat', type: 'heatmap', source: 'stations', layout: { visibility: 'none' }, paint: {
        'heatmap-weight': ['interpolate', ['linear'], ['coalesce', ['get', 'value'], 0], 0, 0, 100, 0.25, 300, 0.8, 450, 1],
        'heatmap-intensity': ['interpolate', ['linear'], ['zoom'], 3, 0.6, 8, 1.6],
        'heatmap-radius': ['interpolate', ['linear'], ['zoom'], 3, 14, 8, 36],
        'heatmap-opacity': 0.75,
        'heatmap-color': ['interpolate', ['linear'], ['heatmap-density'], 0, 'rgba(0,0,0,0)', 0.2, '#a3c853', 0.4, '#f2c94c', 0.6, '#f2994a', 0.8, '#eb5757', 1, '#a8323e'],
      } })
      m.addLayer({ id: 'station-dots', type: 'circle', source: 'stations', layout: { visibility: 'none' }, paint: {
        'circle-radius': ['interpolate', ['linear'], ['zoom'], 3, 2.6, 6, 4.5, 10, 7],
        'circle-color': aqiColorExpr(),
        'circle-stroke-color': cssVar('--surface-1'), 'circle-stroke-width': 1,
      } })
      setReady(true)
    })
    const onMove = (e: MapLayerMouseEvent) => {
      const f = e.features?.[0]
      const id = (f?.properties?.id as string) ?? null
      if (hoverId.current && hoverId.current !== id) m.setFeatureState({ source: 'regions', id: hoverId.current }, { hover: false })
      if (id) {
        m.setFeatureState({ source: 'regions', id }, { hover: true })
        setHover({ id, name: String(f?.properties?.name ?? id), x: e.point.x, y: e.point.y })
      }
      hoverId.current = id
      m.getCanvas().style.cursor = id ? 'pointer' : ''
    }
    const onLeave = () => {
      if (hoverId.current) m.setFeatureState({ source: 'regions', id: hoverId.current }, { hover: false })
      hoverId.current = null
      setHover(null)
      m.getCanvas().style.cursor = ''
    }
    m.on('mousemove', 'region-fill', onMove)
    m.on('mouseleave', 'region-fill', onLeave)
    m.on('click', (e: MapMouseEvent) => {
      const st = m.getLayer('station-dots') && m.getLayoutProperty('station-dots', 'visibility') === 'visible'
        ? m.queryRenderedFeatures(e.point, { layers: ['station-dots'] })[0] : undefined
      if (st && cb.current.onStationClick) { cb.current.onStationClick(st.properties as Record<string, unknown>); return }
      const f = m.queryRenderedFeatures(e.point, { layers: ['region-fill'] })[0]
      cb.current.onSelect?.(f ? String(f.properties?.id) : null, f ? String(f.properties?.name) : undefined)
    })
    map.current = m
    if (import.meta.env.DEV) (window as unknown as { __cpMap?: MLMap }).__cpMap = m
    const ro = new ResizeObserver(() => m.resize())
    ro.observe(container.current)
    return () => { ro.disconnect(); m.remove(); map.current = null }
    // The map is created once; leftInset only shapes the initial fit (later fits read it via sidePadding).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [interactive])

  // ---- data
  useEffect(() => {
    if (!ready || !geojson) return
    ;(map.current!.getSource('regions') as GeoJSONSource).setData(geojson)
  }, [ready, geojson])

  useEffect(() => {
    if (!ready || !geojson) return
    const m = map.current!
    for (const f of geojson.features) {
      const id = String(f.properties?.id)
      m.setFeatureState({ source: 'regions', id }, { color: showFill ? colorFor(id) : null })
    }
  }, [ready, geojson, colorKey, showFill, colorFor])

  useEffect(() => {
    if (!ready) return
    const m = map.current!
    ;(m.getSource('stations') as GeoJSONSource).setData((stations ?? { type: 'FeatureCollection', features: [] }) as GeoJSON.FeatureCollection)
    m.setLayoutProperty('station-dots', 'visibility', showStations ? 'visible' : 'none')
    m.setLayoutProperty('station-heat', 'visibility', showHeatmap ? 'visible' : 'none')
    m.setPaintProperty('region-fill', 'fill-opacity', ['case', ['boolean', ['feature-state', 'hover'], false], 0.95, showStations || showHeatmap ? 0.55 : 0.92])
  }, [ready, stations, showStations, showHeatmap])

  useEffect(() => {
    if (!ready) return
    map.current!.setFilter('region-selected', ['==', ['get', 'id'], selectedId ?? ''])
  }, [ready, selectedId])

  // ---- theme repaint
  useEffect(() => {
    if (!ready) return
    const m = map.current!
    m.setPaintProperty('bg', 'background-color', cssVar('--map-water'))
    m.setPaintProperty('region-fill', 'fill-color', ['coalesce', ['feature-state', 'color'], cssVar('--map-land')])
    m.setPaintProperty('region-line', 'line-color', cssVar('--map-line'))
    m.setPaintProperty('region-hover', 'line-color', cssVar('--text-1'))
    m.setPaintProperty('region-selected', 'line-color', cssVar('--accent'))
    m.setPaintProperty('station-dots', 'circle-stroke-color', cssVar('--surface-1'))
  }, [ready, theme])

  // Leave room for the floating control panel on wide screens.
  const sidePadding = (base: number, right: number) => {
    const wide = (container.current?.clientWidth ?? 0) > 900
    return { top: base, bottom: base, left: wide && leftInset ? leftInset : base, right: wide ? right : base }
  }
  const flyToRegion = (id: string) => {
    const f = geojson?.features.find((x: GeoJSON.Feature) => String(x.properties?.id) === id)
    if (f && map.current) map.current.fitBounds(bboxOf(f.geometry), { padding: sidePadding(60, 420), maxZoom: 6.5, duration: 700 })
    return !!f
  }
  const flyToPoint = (lon: number, lat: number, zoom = 9) => map.current?.flyTo({ center: [lon, lat], zoom, duration: 700 })
  const reset = () => map.current?.fitBounds(INDIA_BOUNDS, { padding: sidePadding(16, 16), duration: 600 })
  useImperativeHandle(ref, () => ({ flyToRegion, flyToPoint, reset }))

  useEffect(() => {
    const onFs = () => setFullscreen(document.fullscreenElement === wrapper.current)
    document.addEventListener('fullscreenchange', onFs)
    return () => document.removeEventListener('fullscreenchange', onFs)
  }, [])
  const toggleFs = () => {
    if (document.fullscreenElement) document.exitFullscreen()
    else wrapper.current?.requestFullscreen?.()
  }

  return (
    <div ref={wrapper} className={`overflow-hidden bg-bg ${className ?? 'relative'}`}>
      <div ref={container} className="h-full w-full" role="application" aria-label={ariaLabel} />
      {!ready && <div className="absolute inset-0 grid place-items-center"><div className="skeleton h-2/3 w-1/2 opacity-40" role="status" aria-label="Loading map" /></div>}
      {hover && renderTooltip && (
        <div className="pointer-events-none absolute z-10 max-w-[260px] rounded-md border border-line-strong bg-surface-1 px-3 py-2 text-[12.5px] shadow-panel"
          style={{ left: Math.min(hover.x + 14, (container.current?.clientWidth ?? 400) - 270), top: hover.y + 14 }}>
          {renderTooltip(hover.id, hover.name)}
        </div>
      )}
      {interactive && (
        <div className="absolute top-3 right-3 z-10 flex flex-col overflow-hidden rounded-md border border-line bg-surface-1/95 shadow-panel" data-print-hide>
          {[
            { label: 'Zoom in', icon: <Plus size={15} />, on: () => map.current?.zoomIn() },
            { label: 'Zoom out', icon: <Minus size={15} />, on: () => map.current?.zoomOut() },
            { label: 'Reset view to India', icon: <RotateCcw size={14} />, on: reset },
            { label: fullscreen ? 'Exit fullscreen' : 'Fullscreen', icon: fullscreen ? <Minimize2 size={14} /> : <Maximize2 size={14} />, on: toggleFs },
          ].map((b) => (
            <button key={b.label} onClick={b.on} aria-label={b.label} title={b.label} className="grid size-9 place-items-center border-b border-line text-ink-2 last:border-0 hover:bg-surface-2 hover:text-ink-1">{b.icon}</button>
          ))}
        </div>
      )}
    </div>
  )
})
