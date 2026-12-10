import {
  Building2, Code2, Database, Factory, FileText, MessagesSquare, GitCompareArrows, HeartPulse, Landmark, LayoutDashboard, Lightbulb, Map, MapPinned, PlugZap, Scale,
  ScrollText, Settings, TrendingUp, Wheat, Briefcase, type LucideIcon,
} from 'lucide-react'

export interface NavItem { to: string; label: string; icon: LucideIcon; exact?: boolean }
export interface NavGroup { label: string; items: (NavItem & { children?: NavItem[] })[] }

/** Economic Intelligence sections (shown as one collapsible group in the sidebar). */
export const ECONOMY_NAV: NavItem[] = [
  { to: '/economy', label: 'Overview', icon: TrendingUp, exact: true },
  { to: '/economy/states', label: 'State economy', icon: Landmark },
  { to: '/economy/districts', label: 'District economy', icon: MapPinned },
  { to: '/economy/industry', label: 'Industry and business', icon: Factory },
  { to: '/economy/agriculture', label: 'Agriculture', icon: Wheat },
  { to: '/economy/employment', label: 'Employment', icon: Briefcase },
  { to: '/economy/infrastructure', label: 'Infrastructure', icon: PlugZap },
  { to: '/economy/living-standards', label: 'Living standards', icon: HeartPulse },
  { to: '/economy/compare', label: 'Economic comparison', icon: Scale },
]

export const NAV_SECTIONS: NavGroup[] = [
  { label: 'Overview', items: [
    { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/explore', label: 'India Explorer', icon: Map },
    { to: '/states', label: 'States and districts', icon: Building2 },
  ] },
  { label: 'Intelligence', items: [
    { to: '/intelligence', label: 'INDIQ Intelligence', icon: MessagesSquare },
    { to: '/reports', label: 'Report Studio', icon: FileText },
    { to: '/economy', label: 'Economic Intelligence', icon: TrendingUp, children: ECONOMY_NAV },
    { to: '/insights', label: 'Insights', icon: Lightbulb },
  ] },
  { label: 'Data', items: [
    { to: '/datasets', label: 'Datasets', icon: Database },
    { to: '/economy/sources', label: 'Sources and coverage', icon: ScrollText },
  ] },
  { label: 'Tools', items: [
    { to: '/compare', label: 'Compare regions', icon: GitCompareArrows },
    { to: '/developers', label: 'Developer API', icon: Code2 },
  ] },
  { label: 'Account', items: [{ to: '/settings', label: 'Settings', icon: Settings }] },
]

/** Flat list (command palette, tests). */
export const NAV_ITEMS: NavItem[] = NAV_SECTIONS.flatMap((g) => g.items.map(({ to, label, icon }) => ({ to, label, icon })))

/** Phone tab bar: the four most used destinations; everything else is under "More". */
export const MOBILE_TABS: NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/explore', label: 'Explorer', icon: Map },
  { to: '/economy', label: 'Economy', icon: TrendingUp },
  { to: '/intelligence', label: 'Ask', icon: MessagesSquare },
]

export function isActive(pathname: string, item: NavItem): boolean {
  if (item.exact) return pathname === item.to
  if (item.to === '/economy') return pathname === '/economy' || (pathname.startsWith('/economy/') && pathname !== '/economy/sources')
  if (item.to === '/states') return pathname === '/states' || pathname.startsWith('/states/') || pathname === '/districts' || pathname === '/india'
  return pathname === item.to || pathname.startsWith(`${item.to}/`)
}
