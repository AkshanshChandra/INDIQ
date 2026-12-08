import 'maplibre-gl/dist/maplibre-gl.css'

import { AlertTriangle, Maximize2, Minimize2, Minus, Plus, RotateCcw } from 'lucide-react'
import * as maplibregl from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import type { GeoJSONSource, Map as MLMap, MapGeoJSONFeature, MapMouseEvent } from 'maplibre-gl'
import { forwardRef, useEffect, useImperativeHandle, useRef, useState, type ReactNode, type RefObject } from 'react'

import { api } from '@/api/client'
import { useTheme } from '@/contexts/ThemeContext'
import type { BoundaryFeature, ObservationCollection, ObservationProps, RegionLabelCollection } from '@/types/api'

import { buildStyle, HAS_BASEMAP, hatchImage, INDIA_BOUNDS, LAYER_GROUPS, PALETTES, SOURCE_LAYER, themePaint } from './mapStyle'

maplibregl.setWorkerUrl(workerUrl)

export type Level = 'state' | 'district'
export type HoverInfo =
  | { kind: 'region'; id: string; name: string; x: number; y: number }
  | { kind: 'station'; props: ObservationProps; x: number; y: number }
  | { kind: 'cluster'; count: number; max: number | null; mean: number | null; reporting: number; x: number; y: number }

export interface Viewport { bbox: [number, number, number, number]; zoom: number }
export interface IndiaMapHandle {
  fitBbox: (bbox: number[], opts?: { maxZoom?: number }) => void
  flyToPoint: (lon: number, lat: number, zoom?: number) => void
  reset: () => void
}

interface Props {
  level: Level
  /** Visible toggles: base, states, districts, labels, fill, stations */
  layers: Set<string>
  /** Region id -> fill colour for the active level. Regions absent from the map are hatched as "no data" when shading is on. */
  colors: Map<string, string> | null
  selectedId?: string | null
  selectedBoundary?: BoundaryFeature | null
  stations?: ObservationCollection
  labels?: RegionLabelCollection[]
  renderTooltip?: (h: HoverInfo) => ReactNode
  onSelect?: (id: string | null, name?: string) => void
  onStationClick?: (p: ObservationProps) => void
  onViewportChange?: (v: Viewport) => void
  fullscreenTarget?: RefObject<HTMLElement | null>
  /** Space taken by floating panels on wide screens, so fits keep the region visible. */
  insets?: { left: number; right: number }
  loading?: boolean
  /** Opacity of shaded regions. Aggregates of point measurements use a lighter fill so measured points stand out. */
  fillOpacity?: number
  className?: string
  ariaLabel: string
}

const reduceMotion = () => typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
const empty: GeoJSON.FeatureCollection = { type: 'FeatureCollection', features: [] }
const sourceOf = (level: Level) => (level === 'state' ? 'states' : 'districts')

export const IndiaMap = forwardRef<IndiaMapHandle, Props>(function IndiaMap(props, ref) {
  const { level, layers, colors, selectedId, selectedBoundary, stations, labels, renderTooltip, onSelect, onStationClick, onViewportChange,
    fullscreenTarget, insets = { left: 0, right: 0 }, loading, fillOpacity = 0.88, className, ariaLabel } = props
  const container = useRef<HTMLDivElement>(null)
  const wrapper = useRef<HTMLDivElement>(null)
  const map = useRef<MLMap | null>(null)
  const [ready, setReady] = useState(false)
  const [firstPaint, setFirstPaint] = useState(false)
  const [fatal, setFatal] = useState<string | null>(null)
  const [basemapDown, setBasemapDown] = useState(false)
  const [boundaryError, setBoundaryError] = useState(false)
  const [hover, setHover] = useState<HoverInfo | null>(null)
  const [fullscreen, setFullscreen] = useState(false)
  const { theme } = useTheme()
  const hoverRef = useRef<{ source: string; id: string } | null>(null)
  const painted = useRef<{ source: string; ids: string[] }>({ source: 'states', ids: [] })
  const live = useRef({ level, onSelect, onStationClick, onViewportChange, insets })
  live.current = { level, onSelect, onStationClick, onViewportChange, insets }

  const padding = (base: number) => {
    const wide = (container.current?.clientWidth ?? 0) > 900
    const { left, right } = live.current.insets
    // Phones: legend and timeline sit over the bottom of the map.
    const narrow = (container.current?.clientWidth ?? 1000) < 768 && live.current.insets.left > 0
    return { top: base, bottom: base + (wide ? 40 : narrow ? 190 : 0), left: wide && left ? left + base : base, right: wide && right ? right + base : base }
  }

  // ---------------------------------------------------------------- create once
  useEffect(() => {
    if (!container.current) return
    let m: MLMap
    try {
      m = new maplibregl.Map({
        container: container.current,
        style: buildStyle(theme, { state: api.tileUrl('state'), district: api.tileUrl('district') }, reduceMotion()),
        bounds: INDIA_BOUNDS,
        fitBoundsOptions: { padding: padding(16) },
        attributionControl: false,
        dragRotate: false,
        pitchWithRotate: false,
        maxBounds: [[45, -8], [120, 48]],
        minZoom: 2.5,
        maxZoom: 13,
        fadeDuration: reduceMotion() ? 0 : 200,
      })
    } catch {
      setFatal('This browser cannot draw the interactive map (WebGL is unavailable or disabled).')
      return
    }
    m.touchZoomRotate.disableRotation()
    m.keyboard.disableRotation()
    m.addControl(new maplibregl.AttributionControl({ compact: true }), 'bottom-right')
    m.addControl(new maplibregl.ScaleControl({ maxWidth: 90, unit: 'metric' }), 'bottom-right')
    m.on('load', () => {
      m.addImage('hatch', hatchImage(PALETTES[theme].noData, window.devicePixelRatio > 1 ? 2 : 1), { pixelRatio: window.devicePixelRatio > 1 ? 2 : 1 })
      setReady(true)
      m.once('idle', () => setFirstPaint(true))
      // Keep the credits one tap away on small maps instead of covering them (still shown in full on wide maps).
      if ((container.current?.clientWidth ?? 0) < 640) container.current?.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show')
    })
    m.on('error', (e) => {
      const sid = (e as unknown as { sourceId?: string }).sourceId
      if (sid === 'basemap') setBasemapDown(true)
      else if (sid === 'states' || sid === 'districts') setBoundaryError(true)
    })

    const setHoverState = (next: { source: string; id: string } | null) => {
      const prev = hoverRef.current
      if (prev && (prev.id !== next?.id || prev.source !== next?.source)) m.setFeatureState({ source: prev.source, sourceLayer: SOURCE_LAYER, id: prev.id }, { hover: false })
      if (next) m.setFeatureState({ source: next.source, sourceLayer: SOURCE_LAYER, id: next.id }, { hover: true })
      hoverRef.current = next
    }
    const hitLayers = () => ['station-point', 'station-cluster', live.current.level === 'state' ? 'state-fill' : 'district-fill', live.current.level === 'state' ? 'india-land' : 'district-nodata']
      .filter((id) => m.getLayer(id) && (id === 'india-land' || m.getLayoutProperty(id, 'visibility') !== 'none'))
    const topFeature = (e: MapMouseEvent): MapGeoJSONFeature | undefined => m.queryRenderedFeatures(e.point, { layers: hitLayers() })[0]

    m.on('mousemove', (e) => {
      const f = topFeature(e)
      const { x, y } = e.point
      if (!f) { setHoverState(null); m.setFilter('station-hover', ['==', ['get', 'id'], -1]); setHover(null); m.getCanvas().style.cursor = ''; return }
      m.getCanvas().style.cursor = 'pointer'
      if (f.layer.id === 'station-point') {
        setHoverState(null)
        m.setFilter('station-hover', ['==', ['get', 'id'], Number(f.properties.id)])
        setHover({ kind: 'station', props: f.properties as unknown as ObservationProps, x, y })
      } else if (f.layer.id === 'station-cluster') {
        setHoverState(null)
        const n = Number(f.properties.n) || 0
        setHover({ kind: 'cluster', count: Number(f.properties.point_count), max: Number(f.properties.max) >= 0 ? Number(f.properties.max) : null,
          mean: n ? Number(f.properties.sum) / n : null, reporting: n, x, y })
      } else {
        m.setFilter('station-hover', ['==', ['get', 'id'], -1])
        const id = String(f.properties.id)
        setHoverState({ source: sourceOf(live.current.level), id })
        setHover({ kind: 'region', id, name: String(f.properties.name ?? id), x, y })
      }
    })
    m.getCanvas().addEventListener('mouseleave', () => { setHoverState(null); setHover(null) })
    m.on('click', async (e) => {
      const f = topFeature(e)
      if (f?.layer.id === 'station-point') { live.current.onStationClick?.(f.properties as unknown as ObservationProps); return }
      if (f?.layer.id === 'station-cluster') {
        const zoom = await (m.getSource('stations') as GeoJSONSource).getClusterExpansionZoom(Number(f.properties.cluster_id))
        m.easeTo({ center: (f.geometry as GeoJSON.Point).coordinates as [number, number], zoom: zoom + 0.2, duration: reduceMotion() ? 0 : 500 })
        return
      }
      live.current.onSelect?.(f ? String(f.properties.id) : null, f ? String(f.properties.name) : undefined)
    })
    const emitViewport = () => {
      const b = m.getBounds()
      live.current.onViewportChange?.({ bbox: [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()], zoom: m.getZoom() })
    }
    m.on('moveend', emitViewport)
    m.on('load', emitViewport)

    map.current = m
    if (import.meta.env.DEV) (window as unknown as { __cpMap?: MLMap }).__cpMap = m
    const ro = new ResizeObserver(() => m.resize())
    ro.observe(container.current)
    return () => { ro.disconnect(); m.remove(); map.current = null }
    // Created once; theme and data are applied by the effects below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // ---------------------------------------------------------------- visibility of layer groups
  useEffect(() => {
    if (!ready) return
    const m = map.current!
    const vis = (id: string, on: boolean) => m.getLayer(id) && m.setLayoutProperty(id, 'visibility', on ? 'visible' : 'none')
    for (const [group, ids] of Object.entries(LAYER_GROUPS)) for (const id of ids) vis(id, layers.has(group))
    const shading = layers.has('fill') && !!colors
    vis('state-fill', shading && level === 'state'); vis('state-nodata', shading && level === 'state')
    vis('district-fill', shading && level === 'district'); vis('district-nodata', shading && level === 'district')
    vis('state-hover', level === 'state'); vis('district-hover', level === 'district')
    // Without shading, district hit-testing still needs a (transparent) district fill.
    if (!shading && level === 'district') { vis('district-nodata', true); m.setPaintProperty('district-nodata', 'fill-opacity', 0) }
    else m.setPaintProperty('district-nodata', 'fill-opacity', ['case', ['!=', ['feature-state', 'color'], null], 0, 0.55])
    // When stations sit on top of shading, recede the shading a little.
    const fo = layers.has('stations') ? Math.min(fillOpacity, 0.72) : fillOpacity
    for (const id of ['state-fill', 'district-fill']) m.setPaintProperty(id, 'fill-opacity', ['case', ['!=', ['feature-state', 'color'], null], ['case', ['boolean', ['feature-state', 'hover'], false], 1, fo], 0])
  }, [ready, layers, level, colors, fillOpacity])

  // ---------------------------------------------------------------- choropleth colours (feature state)
  useEffect(() => {
    if (!ready) return
    const m = map.current!
    const source = sourceOf(level)
    const prev = painted.current
    for (const id of prev.ids) m.setFeatureState({ source: prev.source, sourceLayer: SOURCE_LAYER, id }, { color: null })
    const ids: string[] = []
    if (colors) for (const [id, color] of colors) { m.setFeatureState({ source, sourceLayer: SOURCE_LAYER, id }, { color }); ids.push(id) }
    painted.current = { source, ids }
  }, [ready, colors, level])

  // ---------------------------------------------------------------- stations, labels, selection
  useEffect(() => {
    if (!ready) return
    ;(map.current!.getSource('stations') as GeoJSONSource).setData((stations ?? empty) as GeoJSON.FeatureCollection)
  }, [ready, stations])

  useEffect(() => {
    if (!ready) return
    const features = (labels ?? []).flatMap((c) => c.features) as unknown as GeoJSON.Feature[]
    ;(map.current!.getSource('labels') as GeoJSONSource).setData({ type: 'FeatureCollection', features })
  }, [ready, labels])

  useEffect(() => {
    if (!ready) return
    const show = selectedBoundary && selectedBoundary.id === selectedId
    ;(map.current!.getSource('selected') as GeoJSONSource).setData(show ? (selectedBoundary as unknown as GeoJSON.Feature) : empty)
  }, [ready, selectedBoundary, selectedId])

  // ---------------------------------------------------------------- theme
  useEffect(() => {
    if (!ready) return
    const m = map.current!
    for (const [id, paint] of Object.entries(themePaint(PALETTES[theme]))) {
      if (!m.getLayer(id)) continue
      for (const [prop, value] of Object.entries(paint)) m.setPaintProperty(id, prop as never, value as never)
    }
    const ratio = window.devicePixelRatio > 1 ? 2 : 1
    m.updateImage('hatch', hatchImage(PALETTES[theme].noData, ratio))
  }, [ready, theme])

  // ---------------------------------------------------------------- camera
  const duration = (ms: number) => (reduceMotion() ? 0 : ms)
  useImperativeHandle(ref, () => ({
    fitBbox: (b, opts) => map.current?.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: padding(48), maxZoom: opts?.maxZoom ?? 8.5, duration: duration(800) }),
    flyToPoint: (lon, lat, zoom = 9) => map.current?.flyTo({ center: [lon, lat], zoom, duration: duration(800) }),
    reset: () => map.current?.fitBounds(INDIA_BOUNDS, { padding: padding(16), duration: duration(700) }),
  }))

  // ---------------------------------------------------------------- fullscreen
  useEffect(() => {
    const target = () => fullscreenTarget?.current ?? wrapper.current
    const onFs = () => setFullscreen(!!document.fullscreenElement && document.fullscreenElement === target())
    document.addEventListener('fullscreenchange', onFs)
    return () => document.removeEventListener('fullscreenchange', onFs)
  }, [fullscreenTarget])
  const toggleFs = () => {
    if (document.fullscreenElement) document.exitFullscreen()
    else (fullscreenTarget?.current ?? wrapper.current)?.requestFullscreen?.()
  }
  const retryBoundaries = () => {
    const m = map.current
    if (!m) return
    setBoundaryError(false)
    for (const lvl of ['state', 'district'] as const) (m.getSource(sourceOf(lvl)) as maplibregl.VectorTileSource).setTiles([api.tileUrl(lvl)])
  }

  const canFs = typeof document !== 'undefined' && !!document.fullscreenEnabled
  const tipLeft = hover ? Math.min(hover.x + 16, (container.current?.clientWidth ?? 400) - 280) : 0
  const tipTop = hover ? Math.min(hover.y + 16, (container.current?.clientHeight ?? 400) - 150) : 0

  return (
    <div ref={wrapper} className={`overflow-hidden bg-bg ${className ?? 'relative'}`}>
      <div ref={container} className="h-full w-full" role="region" aria-label={ariaLabel} />

      {fatal && (
        <div className="absolute inset-0 grid place-items-center p-6">
          <div className="panel max-w-sm p-5 text-center" role="alert">
            <AlertTriangle className="mx-auto mb-2 text-warning" size={20} aria-hidden />
            <p className="text-[13.5px] text-ink-1">{fatal}</p>
            <p className="mt-1 text-[12px] text-ink-3">Every value is still available from the region pages and the API.</p>
          </div>
        </div>
      )}

      {!fatal && !firstPaint && (
        <div className="pointer-events-none absolute inset-0 grid place-items-center" role="status" aria-label="Loading map">
          <div className="flex flex-col items-center gap-3">
            <svg viewBox="0 0 40 40" className="size-9 animate-spin text-accent motion-reduce:animate-none" aria-hidden>
              <circle cx="20" cy="20" r="16" fill="none" stroke="currentColor" strokeOpacity="0.2" strokeWidth="3" />
              <path d="M20 4a16 16 0 0 1 16 16" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
            </svg>
            <span className="text-[12px] text-ink-3">Loading boundaries…</span>
          </div>
        </div>
      )}

      {loading && firstPaint && (
        <div className="pointer-events-none absolute inset-x-0 top-0 z-10 h-0.5 overflow-hidden" role="status" aria-label="Loading map data">
          <div className="map-progress h-full w-1/3 bg-accent" />
        </div>
      )}

      {(boundaryError || basemapDown) && (
        <div className="absolute bottom-10 left-1/2 z-10 flex -translate-x-1/2 items-center gap-2 rounded-full border border-line bg-surface-1/95 px-3 py-1.5 text-[12px] text-ink-2 shadow-panel" role="status">
          <AlertTriangle size={13} className="text-warning" aria-hidden />
          {boundaryError ? <>Some boundary tiles failed to load. <button onClick={retryBoundaries} className="font-medium text-accent hover:underline">Retry</button></>
            : <>Base map tiles are unavailable; showing boundaries and data only.</>}
        </div>
      )}

      {hover && renderTooltip && (
        <div className="map-tooltip pointer-events-none absolute z-20 w-max max-w-[264px]" style={{ left: tipLeft, top: tipTop }}>
          {renderTooltip(hover)}
        </div>
      )}

      <div className="absolute top-3 right-3 z-10 flex flex-col overflow-hidden rounded-lg border border-line bg-surface-1/90 shadow-panel backdrop-blur-md" data-print-hide>
        {[
          { label: 'Zoom in', icon: <Plus size={15} />, on: () => map.current?.zoomIn({ duration: duration(250) }) },
          { label: 'Zoom out', icon: <Minus size={15} />, on: () => map.current?.zoomOut({ duration: duration(250) }) },
          { label: 'Reset view to India', icon: <RotateCcw size={14} />, on: () => map.current?.fitBounds(INDIA_BOUNDS, { padding: padding(16), duration: duration(700) }) },
          ...(canFs ? [{ label: fullscreen ? 'Exit fullscreen' : 'Fullscreen', icon: fullscreen ? <Minimize2 size={14} /> : <Maximize2 size={14} />, on: toggleFs }] : []),
        ].map((b) => (
          <button key={b.label} onClick={b.on} aria-label={b.label} title={b.label}
            className="grid size-9 place-items-center border-b border-line text-ink-2 transition-colors last:border-0 hover:bg-surface-2 hover:text-ink-1 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-accent">
            {b.icon}
          </button>
        ))}
      </div>
      {!HAS_BASEMAP && <span className="sr-only">Base map disabled by configuration.</span>}
    </div>
  )
})
