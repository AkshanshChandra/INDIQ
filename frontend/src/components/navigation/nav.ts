import {
  BarChart3, Briefcase, Building2, Code2, Database, Factory, GitCompareArrows, HeartPulse, Landmark, LayoutDashboard, Lightbulb, Map, MapPinned, PlugZap, Scale,
  ScrollText, Settings, TrendingUp, Wheat,
} from 'lucide-react'

export const NAV_ITEMS = [
  { to: '/dashboard', label: 'Overview', icon: LayoutDashboard },
  { to: '/explore', label: 'Explore India', icon: Map },
  { to: '/states', label: 'States and Districts', icon: Building2 },
  { to: '/datasets', label: 'Datasets', icon: Database },
  { to: '/compare', label: 'Comparisons', icon: GitCompareArrows },
  { to: '/insights', label: 'Insights', icon: Lightbulb },
  { to: '/developers', label: 'Developer API', icon: Code2 },
  { to: '/settings', label: 'Settings', icon: Settings },
] as const

/** Economic Intelligence: one route per section, sharing the economy layout. */
export const ECONOMY_NAV = [
  { to: '/economy', label: 'Economic Overview', icon: TrendingUp, exact: true },
  { to: '/economy/states', label: 'State Economy', icon: Landmark },
  { to: '/economy/districts', label: 'District Economy', icon: MapPinned },
  { to: '/economy/industry', label: 'Industry and Business', icon: Factory },
  { to: '/economy/agriculture', label: 'Agriculture', icon: Wheat },
  { to: '/economy/employment', label: 'Employment', icon: Briefcase },
  { to: '/economy/infrastructure', label: 'Infrastructure and Development', icon: PlugZap },
  { to: '/economy/living-standards', label: 'Living Standards', icon: HeartPulse },
  { to: '/economy/compare', label: 'Comparison Studio', icon: Scale },
  { to: '/economy/sources', label: 'Sources and Coverage', icon: ScrollText },
] as const

export const NAV_SECTIONS = [
  { label: 'Platform', items: NAV_ITEMS.slice(0, 6) },
  { label: 'Economic Intelligence', items: ECONOMY_NAV },
  { label: 'Build', items: NAV_ITEMS.slice(6) },
] as const

export const STATS_ICON = BarChart3
