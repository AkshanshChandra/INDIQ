import { createContext, useCallback, useContext, useMemo, type ReactNode } from 'react'

import { useLocalStorage } from '@/hooks/useLocalStorage'

/**
 * App-wide filters shared by the map, the overview dashboard and region dashboards.
 * Selecting a region on the map focuses it everywhere; the date range limits trend charts everywhere.
 */
export interface FocusRegion { id: string; name: string; level: string }
export interface DateRange { from: string | null; to: string | null }
interface Filters {
  region: FocusRegion | null
  range: DateRange
  setRegion: (r: FocusRegion | null) => void
  setRange: (r: DateRange) => void
  clear: () => void
}

const Ctx = createContext<Filters | null>(null)
const EMPTY: { region: FocusRegion | null; range: DateRange } = { region: null, range: { from: null, to: null } }

export function FiltersProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useLocalStorage('cp-global-filters', EMPTY)
  const setRegion = useCallback((region: FocusRegion | null) => setState((s) => (s.region?.id === region?.id ? s : { ...s, region })), [setState])
  const setRange = useCallback((range: DateRange) => setState((s) => (s.range.from === range.from && s.range.to === range.to ? s : { ...s, range })), [setState])
  const clear = useCallback(() => setState(EMPTY), [setState])
  const value = useMemo(() => ({ region: state.region, range: state.range ?? EMPTY.range, setRegion, setRange, clear }), [state, setRegion, setRange, clear])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useFilters(): Filters {
  const v = useContext(Ctx)
  if (!v) throw new Error('useFilters must be used inside FiltersProvider')
  return v
}
