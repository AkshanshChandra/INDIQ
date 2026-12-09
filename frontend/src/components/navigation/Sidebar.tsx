import { clsx } from 'clsx'
import { ChevronRight, ExternalLink } from 'lucide-react'
import { useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'

import { useHealth } from '@/api/hooks'
import { BRAND } from '@/brand'
import { GithubMark } from '@/components/ui/GithubMark'

import { Logo } from './Logo'
import { isActive, NAV_SECTIONS, type NavItem } from './nav'

export const REPO_URL = BRAND.repoUrl

const itemClass = (active: boolean, nested = false) => clsx(
  'flex items-center gap-2.5 rounded-[6px] px-2.5 text-[13px] transition-colors duration-150',
  nested ? 'h-8 pl-[34px]' : 'h-8.5',
  active ? 'bg-surface-2 font-medium text-ink-1' : 'text-ink-2 hover:bg-surface-2 hover:text-ink-1',
)

function Item({ item, pathname, onNavigate, nested }: { item: NavItem; pathname: string; onNavigate?: () => void; nested?: boolean }) {
  const active = isActive(pathname, item)
  const Icon = item.icon
  return (
    <NavLink to={item.to} end={item.exact} onClick={onNavigate} aria-current={active ? 'page' : undefined} className={itemClass(active, nested)}>
      {!nested && <Icon size={16} strokeWidth={1.75} className={clsx('shrink-0', active ? 'text-ink-1' : 'text-ink-3')} aria-hidden />}
      <span className="truncate">{item.label}</span>
    </NavLink>
  )
}

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { pathname } = useLocation()
  const health = useHealth()
  const inEconomy = pathname === '/economy' || (pathname.startsWith('/economy/') && pathname !== '/economy/sources')
  const [econOpen, setEconOpen] = useState<boolean | null>(null)
  const open = econOpen ?? inEconomy
  return (
    <nav aria-label="Primary" className="flex h-full flex-col">
      <div className="flex h-14 items-center px-4">
        <NavLink to="/" onClick={onNavigate} aria-label="INDIQ home"><Logo /></NavLink>
      </div>
      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto overscroll-contain px-2.5 pt-2 pb-4">
        {NAV_SECTIONS.map((section) => (
          <div key={section.label}>
            <p className="px-2.5 pb-1 text-[11.5px] font-medium text-ink-3">{section.label}</p>
            <ul className="space-y-px">
              {section.items.map((item) => item.children ? (
                <li key={item.to}>
                  <div className={clsx(itemClass(inEconomy && !open), 'pr-1')}>
                    <NavLink to={item.to} onClick={onNavigate} className="flex min-w-0 flex-1 items-center gap-2.5 self-stretch">
                      <item.icon size={16} strokeWidth={1.75} className={clsx('shrink-0', inEconomy ? 'text-ink-1' : 'text-ink-3')} aria-hidden />
                      <span className={clsx('truncate', inEconomy && 'font-medium text-ink-1')}>{item.label}</span>
                    </NavLink>
                    <button type="button" onClick={() => setEconOpen(!open)} aria-expanded={open} aria-label={`${open ? 'Collapse' : 'Expand'} ${item.label}`}
                      className="grid size-6 shrink-0 place-items-center rounded text-ink-3 hover:bg-surface-3 hover:text-ink-1">
                      <ChevronRight size={14} className={clsx('transition-transform duration-150', open && 'rotate-90')} aria-hidden />
                    </button>
                  </div>
                  {open && (
                    <ul className="relative mt-px space-y-px before:absolute before:top-1 before:bottom-1 before:left-[19px] before:w-px before:bg-line">
                      {item.children.map((c) => <li key={c.to}><Item item={c} pathname={pathname} onNavigate={onNavigate} nested /></li>)}
                    </ul>
                  )}
                </li>
              ) : (
                <li key={item.to}><Item item={item} pathname={pathname} onNavigate={onNavigate} /></li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="space-y-1 border-t border-line p-2.5">
        <p className="flex items-center gap-2 px-2.5 py-1.5 text-[12px] text-ink-3">
          <span className={clsx('size-1.5 rounded-full', health.data?.status === 'ok' ? 'bg-good' : health.isError ? 'bg-critical' : 'bg-warning')} aria-hidden />
          {health.isLoading ? 'Checking API…' : health.data?.status === 'ok' ? <>API operational <span className="ml-auto num">v{health.data.version}</span></> : 'API unreachable'}
        </p>
        <a href={REPO_URL} target="_blank" rel="noreferrer" className="flex h-8 items-center gap-2 rounded-[6px] px-2.5 text-[12.5px] text-ink-3 hover:bg-surface-2 hover:text-ink-1">
          <GithubMark className="size-3.5" /> Source on GitHub <ExternalLink size={11} className="ml-auto" aria-hidden />
        </a>
      </div>
    </nav>
  )
}
