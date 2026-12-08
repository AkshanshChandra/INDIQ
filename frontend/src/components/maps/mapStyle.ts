/**
 * MapLibre style for INDIQ.
 *
 * Base map: OpenMapTiles-schema vector tiles from OpenFreeMap (OpenStreetMap data, ODbL; no key, no cookies).
 * We deliberately do NOT draw the basemap's `boundary` layer or its country/state labels. International and
 * state boundaries come only from the boundary datasets INDIQ ingests (see docs/adr/0005-basemap-without-borders.md).
 *
 * Every colour is a theme token here so dark and light maps stay consistent with the rest of the UI.
 */
import type { ExpressionSpecification, LayerSpecification, SourceSpecification, StyleSpecification } from 'maplibre-gl'

import { AQI_CATEGORIES } from '@/utils/colors'

const env = import.meta.env as Record<string, string | undefined>
/** TileJSON of an OpenMapTiles-schema vector tileset. Set VITE_BASEMAP_TILEJSON=none to run without a base map. */
export const BASEMAP_TILEJSON = env.VITE_BASEMAP_TILEJSON ?? 'https://tiles.openfreemap.org/planet'
export const MAP_GLYPHS = env.VITE_MAP_GLYPHS ?? 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf'
export const HAS_BASEMAP = BASEMAP_TILEJSON !== 'none'
export const HAS_GLYPHS = MAP_GLYPHS !== 'none'

export const BASEMAP_ATTRIBUTION = '<a href="https://openfreemap.org" target="_blank" rel="noreferrer">OpenFreeMap</a> '
  + '<a href="https://www.openmaptiles.org/" target="_blank" rel="noreferrer">© OpenMapTiles</a> '
  + 'Data from <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a>'
export const BOUNDARY_ATTRIBUTION = 'Boundaries: <a href="https://datameet.org" target="_blank" rel="noreferrer">DataMeet</a> (CC BY 2.5 IN), '
  + 'Pathways/LGD (ODbL) via <a href="https://www.geoboundaries.org" target="_blank" rel="noreferrer">geoBoundaries</a> · not for legal use'

export const INDIA_BOUNDS: [[number, number], [number, number]] = [[67.5, 6.0], [98.5, 37.6]]
export const SOURCE_LAYER = 'regions'

export interface MapPalette {
  background: string; water: string; waterway: string; road: string; roadMajor: string; place: string; placeHalo: string
  india: string; stateLine: string; districtLine: string; hover: string; selected: string; label: string; labelHalo: string
  noData: string; stationStroke: string; clusterText: string
}

export const PALETTES: Record<'dark' | 'light', MapPalette> = {
  dark: {
    background: '#0b111d', water: '#05080f', waterway: '#0c1626', road: '#141e30', roadMajor: '#1c2940', place: '#6c7c96', placeHalo: '#05080f',
    india: '#111b2e', stateLine: '#4a5f86', districtLine: '#26354f', hover: '#e7edf6', selected: '#2cc7db', label: '#b9c5d8', labelHalo: '#070b14',
    noData: '#3a4a66', stationStroke: '#070b14', clusterText: '#e7edf6',
  },
  light: {
    background: '#e9e6dd', water: '#d5dfe6', waterway: '#c4d2dd', road: '#f6f4ef', roadMajor: '#ffffff', place: '#6f7888', placeHalo: '#f3f1ec',
    india: '#fbfaf6', stateLine: '#8e8572', districtLine: '#cbc3b1', hover: '#0e1726', selected: '#0a7d91', label: '#3b4659', labelHalo: '#fbfaf6',
    noData: '#a59d8c', stationStroke: '#ffffff', clusterText: '#0e1726',
  },
}

const NAME: ExpressionSpecification = ['coalesce', ['get', 'name:en'], ['get', 'name_en'], ['get', 'name:latin'], ['get', 'name']]
const FONT = ['Noto Sans Regular']
const FONT_BOLD = ['Noto Sans Bold']
const FONT_ITALIC = ['Noto Sans Italic']

/** Station marker colour from the CPCB category bands. */
export const aqiStep = (input: ExpressionSpecification, fallback: string): ExpressionSpecification => [
  'step', ['coalesce', input, -1], fallback,
  0, AQI_CATEGORIES[0].color, 51, AQI_CATEGORIES[1].color, 101, AQI_CATEGORIES[2].color,
  201, AQI_CATEGORIES[3].color, 301, AQI_CATEGORIES[4].color, 401, AQI_CATEGORIES[5].color,
]

const hasColor: ExpressionSpecification = ['!=', ['feature-state', 'color'], null]
const hovered: ExpressionSpecification = ['boolean', ['feature-state', 'hover'], false]

/** Paint properties that depend on the theme, keyed by layer id. Applied at build time and on theme change. */
export function themePaint(p: MapPalette): Record<string, Record<string, unknown>> {
  return {
    background: { 'background-color': p.background },
    'base-water': { 'fill-color': p.water },
    'base-waterway': { 'line-color': p.waterway },
    'base-road': { 'line-color': p.road },
    'base-road-major': { 'line-color': p.roadMajor },
    'base-water-label': { 'text-color': p.place, 'text-halo-color': p.placeHalo },
    'base-place': { 'text-color': p.place, 'text-halo-color': p.placeHalo },
    'india-land': { 'fill-color': p.india },
    'state-nodata': { 'fill-color': p.noData },
    'district-nodata': { 'fill-color': p.noData },
    'district-line': { 'line-color': p.districtLine },
    'state-line': { 'line-color': p.stateLine },
    'state-hover': { 'line-color': p.hover },
    'district-hover': { 'line-color': p.hover },
    'selected-casing': { 'line-color': p.labelHalo },
    'selected-line': { 'line-color': p.selected },
    'label-state': { 'text-color': p.label, 'text-halo-color': p.labelHalo },
    'label-district': { 'text-color': p.label, 'text-halo-color': p.labelHalo },
    'station-cluster': { 'circle-stroke-color': p.stationStroke, 'circle-color': aqiStep(['get', 'max'], p.noData) },
    'station-cluster-count': { 'text-color': '#0b111d' },
    'station-point': { 'circle-stroke-color': p.stationStroke, 'circle-color': aqiStep(['get', 'value'], p.noData) },
    'station-hover': { 'circle-stroke-color': p.hover },
  }
}

/** Layers grouped by the toggle that controls them. */
export const LAYER_GROUPS: Record<string, string[]> = {
  base: ['base-water', 'base-waterway', 'base-road', 'base-road-major', 'base-water-label', 'base-place'],
  states: ['state-line'],
  districts: ['district-line'],
  labels: ['label-state', 'label-district'],
  stations: ['station-cluster', 'station-cluster-count', 'station-point', 'station-hover'],
}

function regionSource(url: string): SourceSpecification {
  return { type: 'vector', tiles: [url], minzoom: 0, maxzoom: 12, promoteId: { [SOURCE_LAYER]: 'id' }, attribution: BOUNDARY_ATTRIBUTION }
}

export function buildStyle(theme: 'dark' | 'light', tiles: { state: string; district: string }, reduceMotion: boolean): StyleSpecification {
  const p = PALETTES[theme]
  const paint = themePaint(p)
  const sources: StyleSpecification['sources'] = {
    states: regionSource(tiles.state),
    districts: regionSource(tiles.district),
    selected: { type: 'geojson', data: { type: 'FeatureCollection', features: [] } },
    labels: { type: 'geojson', data: { type: 'FeatureCollection', features: [] } },
    stations: {
      type: 'geojson', data: { type: 'FeatureCollection', features: [] }, cluster: true, clusterRadius: 38, clusterMaxZoom: 8,
      // Aggregates for cluster markers. Colour is the WORST station in the cluster; the tooltip says so.
      clusterProperties: {
        max: ['max', ['coalesce', ['get', 'value'], -1]],
        sum: ['+', ['coalesce', ['get', 'value'], 0]],
        n: ['+', ['case', ['==', ['typeof', ['get', 'value']], 'number'], 1, 0]],
      },
    },
  }
  if (HAS_BASEMAP) sources.basemap = { type: 'vector', url: BASEMAP_TILEJSON, attribution: BASEMAP_ATTRIBUTION }

  const L = (spec: LayerSpecification): LayerSpecification => {
    const extra = paint[spec.id]
    return extra ? ({ ...spec, paint: { ...(spec as { paint?: object }).paint, ...extra } } as LayerSpecification) : spec
  }
  const base: LayerSpecification[] = HAS_BASEMAP ? [
    L({ id: 'base-water', type: 'fill', source: 'basemap', 'source-layer': 'water', filter: ['!=', ['get', 'brunnel'], 'tunnel'], paint: {} }),
    L({ id: 'base-waterway', type: 'line', source: 'basemap', 'source-layer': 'waterway', minzoom: 5, filter: ['in', ['get', 'class'], ['literal', ['river', 'canal']]],
      paint: { 'line-width': ['interpolate', ['exponential', 1.4], ['zoom'], 5, 0.4, 12, 2.2] } }),
    L({ id: 'base-road', type: 'line', source: 'basemap', 'source-layer': 'transportation', minzoom: 8,
      filter: ['in', ['get', 'class'], ['literal', ['secondary', 'tertiary', 'minor']]], layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-width': ['interpolate', ['exponential', 1.5], ['zoom'], 8, 0.3, 14, 3] } }),
    L({ id: 'base-road-major', type: 'line', source: 'basemap', 'source-layer': 'transportation', minzoom: 5,
      filter: ['in', ['get', 'class'], ['literal', ['motorway', 'trunk', 'primary']]], layout: { 'line-cap': 'round', 'line-join': 'round' },
      paint: { 'line-width': ['interpolate', ['exponential', 1.5], ['zoom'], 5, 0.35, 10, 1.6, 14, 5] } }),
  ] : []
  const baseLabels: LayerSpecification[] = HAS_BASEMAP && HAS_GLYPHS ? [
    L({ id: 'base-water-label', type: 'symbol', source: 'basemap', 'source-layer': 'water_name', maxzoom: 7, filter: ['in', ['get', 'class'], ['literal', ['ocean', 'sea', 'bay']]],
      layout: { 'text-field': NAME, 'text-font': FONT_ITALIC, 'text-size': 11, 'text-letter-spacing': 0.15, 'text-max-width': 6 },
      paint: { 'text-halo-width': 1 } }),
    // Towns and cities only (no country, state or continent labels from the base map).
    L({ id: 'base-place', type: 'symbol', source: 'basemap', 'source-layer': 'place', minzoom: 4.5,
      filter: ['any', ['all', ['==', ['get', 'class'], 'city'], ['<=', ['coalesce', ['get', 'rank'], 99], 6]],
        ['all', ['==', ['get', 'class'], 'city'], ['>=', ['zoom'], 6]], ['all', ['==', ['get', 'class'], 'town'], ['>=', ['zoom'], 8]],
        ['all', ['in', ['get', 'class'], ['literal', ['village', 'suburb']]], ['>=', ['zoom'], 11]]],
      layout: { 'text-field': NAME, 'text-font': FONT, 'text-size': ['interpolate', ['linear'], ['zoom'], 5, 10, 10, 13], 'text-max-width': 8,
        'symbol-sort-key': ['coalesce', ['get', 'rank'], 99] },
      paint: { 'text-halo-width': 1.2, 'text-opacity': 0.9 } }),
  ] : []

  const fill = (id: string, source: 'states' | 'districts'): LayerSpecification =>
    L({ id, type: 'fill', source, 'source-layer': SOURCE_LAYER, layout: { visibility: 'none' },
      paint: { 'fill-color': ['coalesce', ['feature-state', 'color'], 'rgba(0,0,0,0)'], 'fill-opacity': ['case', hasColor, ['case', hovered, 1, 0.88], 0] } })
  // No-data regions get a hatch pattern so "no value" never looks like a low value.
  const nodata = (id: string, source: 'states' | 'districts'): LayerSpecification =>
    L({ id, type: 'fill', source, 'source-layer': SOURCE_LAYER, layout: { visibility: 'none' },
      paint: { 'fill-pattern': 'hatch', 'fill-opacity': ['case', hasColor, 0, 0.55] } as never })
  const hover = (id: string, source: 'states' | 'districts'): LayerSpecification =>
    L({ id, type: 'line', source, 'source-layer': SOURCE_LAYER, layout: { visibility: 'none', 'line-join': 'round' },
      paint: { 'line-width': ['case', hovered, 2, 0], 'line-opacity': 0.9 } })

  const labels: LayerSpecification[] = HAS_GLYPHS ? [
    L({ id: 'label-state', type: 'symbol', source: 'labels', minzoom: 3.6, maxzoom: 7.5, filter: ['==', ['get', 'level'], 'state'],
      layout: { 'text-field': ['get', 'name'], 'text-font': FONT_BOLD, 'text-transform': 'uppercase', 'text-letter-spacing': 0.12,
        'text-size': ['interpolate', ['linear'], ['zoom'], 3.6, 8.5, 7, 12.5], 'text-max-width': 7, 'symbol-sort-key': ['-', 0, ['coalesce', ['get', 'area_km2'], 0]] },
      paint: { 'text-halo-width': 1.4, 'text-opacity': ['interpolate', ['linear'], ['zoom'], 3.6, 0.7, 6.5, 0.85, 7.5, 0.3] } }),
    L({ id: 'label-district', type: 'symbol', source: 'labels', minzoom: 5.6, filter: ['==', ['get', 'level'], 'district'],
      // Spaced capitals so administrative areas never read like the base map's town names (which can share the name).
      layout: { 'text-field': ['get', 'name'], 'text-font': FONT, 'text-transform': 'uppercase', 'text-letter-spacing': 0.1,
        'text-size': ['interpolate', ['linear'], ['zoom'], 5.6, 8.5, 9, 11], 'text-max-width': 8,
        'symbol-sort-key': ['-', 0, ['coalesce', ['get', 'area_km2'], 0]] },
      paint: { 'text-halo-width': 1.3, 'text-opacity': 0.8 } }),
  ] : []

  const layers: LayerSpecification[] = [
    L({ id: 'background', type: 'background', paint: {} }),
    ...base,
    // India's land, drawn from the ingested state polygons (also the hit area for region clicks without shading).
    L({ id: 'india-land', type: 'fill', source: 'states', 'source-layer': SOURCE_LAYER, paint: { 'fill-opacity': HAS_BASEMAP ? 0.9 : 1 } }),
    nodata('state-nodata', 'states'), nodata('district-nodata', 'districts'),
    fill('state-fill', 'states'), fill('district-fill', 'districts'),
    L({ id: 'district-line', type: 'line', source: 'districts', 'source-layer': SOURCE_LAYER, layout: { visibility: 'none', 'line-join': 'round' },
      paint: { 'line-width': ['interpolate', ['linear'], ['zoom'], 3, 0.25, 6, 0.6, 10, 1.2], 'line-opacity': ['interpolate', ['linear'], ['zoom'], 3, 0.6, 7, 1] } }),
    L({ id: 'state-line', type: 'line', source: 'states', 'source-layer': SOURCE_LAYER, layout: { 'line-join': 'round' },
      paint: { 'line-width': ['interpolate', ['linear'], ['zoom'], 3, 0.6, 6, 1.2, 10, 2] } }),
    hover('state-hover', 'states'), hover('district-hover', 'districts'),
    L({ id: 'selected-casing', type: 'line', source: 'selected', layout: { 'line-join': 'round' }, paint: { 'line-width': 5, 'line-opacity': 0.55 } }),
    L({ id: 'selected-line', type: 'line', source: 'selected', layout: { 'line-join': 'round' }, paint: { 'line-width': 2.2 } }),
    ...baseLabels,
    ...labels,
    L({ id: 'station-cluster', type: 'circle', source: 'stations', filter: ['has', 'point_count'], layout: { visibility: 'none' },
      paint: { 'circle-radius': ['step', ['get', 'point_count'], 11, 10, 14, 40, 18], 'circle-stroke-width': 1.5, 'circle-opacity': 0.92 } }),
    ...(HAS_GLYPHS ? [L({ id: 'station-cluster-count', type: 'symbol', source: 'stations', filter: ['has', 'point_count'], layout: { visibility: 'none',
      'text-field': ['get', 'point_count_abbreviated'], 'text-font': FONT_BOLD, 'text-size': 10.5, 'text-allow-overlap': true }, paint: {} })] : []),
    L({ id: 'station-point', type: 'circle', source: 'stations', filter: ['!', ['has', 'point_count']], layout: { visibility: 'none' },
      paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, 3.6, 8, 5.5, 12, 8], 'circle-stroke-width': 1.2 } }),
    L({ id: 'station-hover', type: 'circle', source: 'stations', filter: ['==', ['get', 'id'], -1], layout: { visibility: 'none' },
      paint: { 'circle-radius': ['interpolate', ['linear'], ['zoom'], 4, 7, 8, 9, 12, 12], 'circle-color': 'rgba(0,0,0,0)', 'circle-stroke-width': 1.6 } }),
  ]
  return {
    version: 8,
    ...(HAS_GLYPHS ? { glyphs: MAP_GLYPHS } : {}),
    transition: { duration: reduceMotion ? 0 : 280, delay: 0 },
    sources,
    layers,
  }
}

/** A small diagonal hatch, drawn at runtime (no image assets). */
export function hatchImage(color: string, ratio = 2): { width: number; height: number; data: Uint8Array } {
  const size = 8 * ratio
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  const ctx = canvas.getContext('2d')!
  ctx.strokeStyle = color
  ctx.lineWidth = ratio
  ctx.beginPath()
  for (let o = -size; o <= size; o += 4 * ratio) { ctx.moveTo(o, size); ctx.lineTo(o + size, 0) }
  ctx.stroke()
  return { width: size, height: size, data: new Uint8Array(ctx.getImageData(0, 0, size, size).data.buffer) }
}
