import { useMemo } from 'react'

import { useTheme } from '@/contexts/ThemeContext'
import { cssVar, SERIES_VARS } from '@/utils/colors'

/** Resolve CSS custom properties to concrete colours for canvas/SVG libraries. */
export function useThemeColors() {
  const { theme } = useTheme()
  return useMemo(() => {
    if (typeof window === 'undefined') return { series: [] as string[], text2: '', text3: '', grid: '', border: '', surface: '', accent: '', theme }
    return {
      theme,
      series: SERIES_VARS.map((v) => cssVar(v)),
      text2: cssVar('--text-2'),
      text3: cssVar('--text-3'),
      grid: cssVar('--grid'),
      border: cssVar('--border'),
      surface: cssVar('--surface-1'),
      accent: cssVar('--accent'),
    }
  }, [theme])
}
