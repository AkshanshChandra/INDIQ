import { clsx } from 'clsx'
import { ExternalLink } from 'lucide-react'

import { GithubMark } from '@/components/ui/GithubMark'
import { motion } from 'motion/react'
import { NavLink, useLocation } from 'react-router-dom'

import { spring } from '@/animations/motion'
import { useHealth } from '@/api/hooks'

import { BRAND } from '@/brand'
import { Logo } from './Logo'
import { NAV_SECTIONS } from './nav'

export const REPO_URL = BRAND.repoUrl

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { pathname } = useLocation()
  const health = useHealth()
  return (
    <nav aria-label="Primary" className="flex h-full flex-col">
      <div className="flex h-14 items-center border-b border-line px-4">
        <NavLink to="/" onClick={onNavigate} aria-label="INDIQ home"><Logo /></NavLink>
      </div>
      <div className="flex-1 overflow-y-auto p-2">
        {NAV_SECTIONS.map((section) => (
          <div key={section.label} className="mb-3 last:mb-0">
            <p className="eyebrow px-2.5 pt-1 pb-1.5">{section.label}</p>
            <ul className="space-y-0.5">
              {section.items.map((item) => {
                const { to, label, icon: Icon } = item
                const exact = 'exact' in item && item.exact
                const active = exact ? pathname === to || pathname.startsWith('/economy/regions/') : pathname === to || pathname.startsWith(`${to}/`)
                return (
                  <li key={to}>
                    <NavLink to={to} end={exact} onClick={onNavigate} aria-current={active ? 'page' : undefined}
                      className={clsx('relative flex h-8.5 items-center gap-2.5 rounded-md px-2.5 text-[13px] font-medium transition-colors duration-150',
                        active ? 'text-ink-1' : 'text-ink-3 hover:bg-surface-2 hover:text-ink-1')}>
                      {active && <motion.span layoutId="nav-active" transition={spring} className="absolute inset-0 rounded-md border border-line bg-surface-2" />}
                      {active && <motion.span layoutId="nav-bar" transition={spring} className="absolute top-2 bottom-2 left-0 w-[2px] rounded-full bg-accent" />}
                      <Icon size={15} className={clsx('relative shrink-0', active && 'text-accent')} aria-hidden />
                      <span className="relative truncate">{label}</span>
                    </NavLink>
                  </li>
                )
              })}
            </ul>
          </div>
        ))}
      </div>
      <div className="space-y-2 border-t border-line p-3">
        <div className="rounded-md border border-line bg-surface-2 px-3 py-2.5">
          <p className="eyebrow">API status</p>
          <p className="mt-1 flex items-center gap-1.5 text-[12.5px] text-ink-2">
            <span className={clsx('size-1.5 rounded-full', health.data?.status === 'ok' ? 'bg-good' : health.isError ? 'bg-critical' : 'bg-warning')} aria-hidden />
            {health.isLoading ? 'Checking…' : health.data?.status === 'ok' ? `Operational · v${health.data.version}` : 'Unreachable'}
          </p>
        </div>
        <a href={REPO_URL} target="_blank" rel="noreferrer" className="flex h-8 items-center gap-2 rounded-md px-2.5 text-[12.5px] text-ink-3 hover:bg-surface-2 hover:text-ink-1">
          <GithubMark className="size-3.5" /> Open source on GitHub <ExternalLink size={11} className="ml-auto" aria-hidden />
        </a>
      </div>
    </nav>
  )
}
