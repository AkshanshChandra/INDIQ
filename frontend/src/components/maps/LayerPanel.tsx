import { clsx } from 'clsx'
import { CloudRain, Factory, Layers, Map as MapIcon, Radio, Type, Users, Wind } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import type { ReactNode } from 'react'

import { ease } from '@/animations/motion'
import { Segmented } from '@/components/ui/Segmented'
import type { GeoIndicator, GeoLayerGroup } from '@/types/api'
import { formatPeriod } from '@/utils/format'

import { HAS_BASEMAP, HAS_GLYPHS } from './mapStyle'

const GROUP_ICON: Record<string, ReactNode> = {
  air_quality: <Wind size={15} aria-hidden />, rainfall: <CloudRain size={15} aria-hidden />, population: <Users size={15} aria-hidden />,
  infrastructure: <Factory size={15} aria-hidden />,
}
const VALUE_TYPE_SHORT: Record<string, string> = {
  station_mean: 'Regional mean of measuring stations',
  gridded_area_mean: 'Area mean of IMD gridded cells',
  census_enumeration: 'Census 2011 enumeration',
}

export function Switch({ checked, onChange, label, description, icon, disabled }: {
  checked: boolean; onChange: (v: boolean) => void; label: string; description?: ReactNode; icon?: ReactNode; disabled?: boolean
}) {
  return (
    <button type="button" role="switch" aria-checked={checked} disabled={disabled} onClick={() => onChange(!checked)}
      className="group flex w-full items-center gap-2.5 rounded-md px-2 py-1.5 text-left transition-colors hover:bg-surface-2 disabled:opacity-50 disabled:hover:bg-transparent">
      <span className={clsx('grid size-7 shrink-0 place-items-center rounded-md border transition-colors', checked ? 'border-accent/40 bg-accent-soft text-accent' : 'border-line text-ink-3')}>{icon}</span>
      <span className="min-w-0 flex-1">
        <span className="block text-[13px] text-ink-1">{label}</span>
        {description && <span className="block truncate text-[11px] text-ink-3">{description}</span>}
      </span>
      <span aria-hidden className={clsx('relative h-[18px] w-[30px] shrink-0 rounded-full transition-colors duration-200', checked ? 'bg-accent-strong' : 'bg-surface-3')}>
        <span className={clsx('absolute top-[3px] size-3 rounded-full bg-white shadow transition-transform duration-200', checked ? 'translate-x-[15px]' : 'translate-x-[3px]')} />
      </span>
    </button>
  )
}

const coverage = (i: GeoIndicator) => i.periods <= 1 ? formatPeriod(i.last_period, i.granularity)
  : `${formatPeriod(i.first_period, i.granularity === 'hour' ? 'hour' : 'year')} – ${formatPeriod(i.last_period, i.granularity === 'hour' ? 'hour' : 'year')} · ${i.periods} periods`

export function LayerPanel({ groups, indicatorId, shading, level, layers, onShade, onIndicator, onLevel, onToggle }: {
  groups: GeoLayerGroup[]
  indicatorId: string
  shading: boolean
  level: 'state' | 'district'
  layers: Set<string>
  onShade: (groupId: string | null) => void
  onIndicator: (id: string) => void
  onLevel: (l: 'state' | 'district') => void
  onToggle: (layer: string, on: boolean) => void
}) {
  const available = groups.filter((g) => g.available)
  const unavailable = groups.filter((g) => !g.available)
  const activeGroup = shading ? available.find((g) => g.indicators.some((i) => i.id === indicatorId)) : undefined
  const active = activeGroup?.indicators.find((i) => i.id === indicatorId)
  const aq = available.find((g) => g.id === 'air_quality')
  const stationsAvailable = !!aq?.indicators.some((i) => i.has_points)

  return (
    <div className="space-y-5">
      <fieldset>
        <legend className="eyebrow mb-2">Shade regions by</legend>
        <div role="radiogroup" aria-label="Shaded data layer" className="grid grid-cols-2 gap-1.5">
          {available.map((g) => {
            const on = activeGroup?.id === g.id
            return (
              <button key={g.id} type="button" role="radio" aria-checked={on} onClick={() => onShade(g.id)}
                className={clsx('flex items-center gap-2 rounded-lg border px-2.5 py-2 text-left text-[13px] transition-colors',
                  on ? 'border-accent/50 bg-accent-soft text-ink-1' : 'border-line text-ink-2 hover:border-line-strong hover:bg-surface-2')}>
                <span className={on ? 'text-accent' : 'text-ink-3'}>{GROUP_ICON[g.id]}</span>{g.label}
              </button>
            )
          })}
          <button type="button" role="radio" aria-checked={!activeGroup} onClick={() => onShade(null)}
            className={clsx('flex items-center gap-2 rounded-lg border px-2.5 py-2 text-left text-[13px] transition-colors',
              !activeGroup ? 'border-accent/50 bg-accent-soft text-ink-1' : 'border-line text-ink-2 hover:border-line-strong hover:bg-surface-2')}>
            <span className={!activeGroup ? 'text-accent' : 'text-ink-3'}><Layers size={15} aria-hidden /></span>None
          </button>
        </div>

        <AnimatePresence initial={false}>
          {activeGroup && active && (
            <motion.div key={activeGroup.id} initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto', transition: { duration: 0.22, ease } }}
              exit={{ opacity: 0, height: 0, transition: { duration: 0.14 } }} className="overflow-hidden">
              <div className="mt-2.5 space-y-2.5 rounded-lg border border-line bg-surface-2/50 p-2.5">
                <div>
                  <label htmlFor="map-indicator" className="sr-only">{activeGroup.label} indicator</label>
                  <select id="map-indicator" value={indicatorId} onChange={(e) => onIndicator(e.target.value)}
                    className="h-8 w-full rounded-md border border-line bg-surface-1 px-2 text-[13px] text-ink-1 outline-none focus:border-line-strong">
                    {activeGroup.indicators.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
                  </select>
                  <p className="mt-1.5 text-[11px] leading-snug text-ink-3">
                    {VALUE_TYPE_SHORT[active.value_type] ?? active.dataset_title} · {coverage(active)}
                  </p>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[12px] text-ink-2">Aggregate to</span>
                  <Segmented label="Region level" size="sm" value={level} onChange={onLevel}
                    options={[{ value: 'state', label: 'States', disabled: !active.levels.includes('state') },
                      { value: 'district', label: 'Districts', disabled: !active.levels.includes('district') }]} />
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </fieldset>

      <fieldset>
        <legend className="eyebrow mb-1.5">Layers</legend>
        <div className="-mx-2 space-y-0.5">
          {stationsAvailable && (
            <Switch checked={layers.has('stations')} onChange={(v) => onToggle('stations', v)} icon={<Radio size={14} />} label="Air-quality stations"
              description="Measured points · CPCB CAAQMS" />
          )}
          <Switch checked={layers.has('states')} onChange={(v) => onToggle('states', v)} icon={<MapIcon size={14} />} label="State boundaries" description="36 states & UTs · DataMeet" />
          <Switch checked={layers.has('districts')} onChange={(v) => onToggle('districts', v)} icon={<MapIcon size={13} />} label="District boundaries" description="735 districts (2021) · LGD" />
          {HAS_GLYPHS && <Switch checked={layers.has('labels')} onChange={(v) => onToggle('labels', v)} icon={<Type size={14} />} label="Region labels" />}
          {HAS_BASEMAP && <Switch checked={layers.has('base')} onChange={(v) => onToggle('base', v)} icon={<Layers size={14} />} label="Base map" description="Water, roads & towns · OpenStreetMap" />}
        </div>
      </fieldset>

      {unavailable.length > 0 && (
        <p className="text-[11px] leading-relaxed text-ink-3">
          Not shown: {unavailable.map((g) => g.label.toLowerCase()).join(', ')}. {unavailable[0].reason}
        </p>
      )}
    </div>
  )
}
