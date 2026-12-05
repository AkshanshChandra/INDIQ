import { BarChart3, Code2, Database, GitCompareArrows, LayoutDashboard, Lightbulb, Map, Settings } from 'lucide-react'

export const NAV_ITEMS = [
  { to: '/dashboard', label: 'Overview', icon: LayoutDashboard },
  { to: '/explore', label: 'Explore India', icon: Map },
  { to: '/datasets', label: 'Datasets', icon: Database },
  { to: '/compare', label: 'Comparisons', icon: GitCompareArrows },
  { to: '/insights', label: 'Insights', icon: Lightbulb },
  { to: '/developers', label: 'Developer API', icon: Code2 },
  { to: '/settings', label: 'Settings', icon: Settings },
] as const

export const STATS_ICON = BarChart3
