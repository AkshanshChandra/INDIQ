import { ArrowRight, Moon, Sun } from 'lucide-react'
import { Link, NavLink } from 'react-router-dom'

import { buttonClass } from '@/components/ui/Button'
import { GithubMark } from '@/components/ui/GithubMark'
import { Logo } from '@/components/navigation/Logo'
import { REPO_URL } from '@/components/navigation/Sidebar'
import { BRAND, CREATOR } from '@/brand'
import { useTheme } from '@/contexts/ThemeContext'

const LINKS = [
  { to: '/explore', label: 'Explore' },
  { to: '/datasets', label: 'Datasets' },
  { to: '/compare', label: 'Compare' },
  { to: '/insights', label: 'Insights' },
  { to: '/developers', label: 'API' },
]

const COPYRIGHT_YEAR = new Date().getFullYear()

export function PublicNav() {
  const { theme, toggle } = useTheme()
  return (
    <header className="sticky top-0 z-40 border-b border-line bg-bg/80 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-[1240px] items-center gap-6 px-5">
        <Link to="/" aria-label="INDIQ home"><Logo /></Link>
        <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
          {LINKS.map((l) => (
            <NavLink key={l.to} to={l.to} className="rounded-md px-2.5 py-1.5 text-[13.5px] text-ink-2 transition-colors hover:text-ink-1">{l.label}</NavLink>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-1.5">
          <a href={REPO_URL} target="_blank" rel="noreferrer" className="hidden h-9 items-center gap-2 rounded-md px-2.5 text-[13px] text-ink-2 hover:text-ink-1 sm:flex">
            <GithubMark className="size-4" /> GitHub
          </a>
          <button onClick={toggle} className="grid size-9 place-items-center rounded-md text-ink-2 hover:bg-surface-2" aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}>
            {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
          </button>
          <Link to="/dashboard" className={buttonClass('primary', 'sm')}>Open app <ArrowRight size={14} aria-hidden /></Link>
        </div>
      </div>
    </header>
  )
}

export function Footer() {
  return (
    <footer className="border-t border-line">
      <div className="mx-auto grid max-w-[1240px] gap-10 px-5 py-12 md:grid-cols-2 lg:grid-cols-[1.4fr_repeat(4,1fr)]">
        <div>
          <Logo />
          <p className="mt-3 text-[14px] font-medium text-ink-1">{BRAND.tagline}</p>
          <p className="mt-1.5 max-w-xs text-[13px] text-ink-3">India's public data, decoded: interactive maps, state and district statistics and official datasets, with the source of every number.</p>
          <p className="mt-4 text-[12.5px] text-ink-2">Built by {CREATOR.links.github ? <a href={CREATOR.links.github} target="_blank" rel="noreferrer me" className="font-medium text-ink-1 hover:text-accent">{CREATOR.name}</a> : CREATOR.name}</p>
          <p className="mt-1 text-[12px] text-ink-3">© {COPYRIGHT_YEAR} INDIQ contributors · Code: MIT licence · Data: see each dataset's licence and attribution.</p>
        </div>
        {[
          { title: 'India data', links: [['Economy', '/economy'], ['India profile', '/india'], ['States and UTs', '/states'], ['Districts', '/districts'], ['Sources and coverage', '/economy/sources']] },
          { title: 'Product', links: [['Overview', '/dashboard'], ['Explore India', '/explore'], ['Datasets', '/datasets'], ['Comparison Studio', '/compare'], ['Insights', '/insights']] },
          { title: 'Developers', links: [['API reference', '/developers'], ['OpenAPI (Swagger)', '/api/docs'], ['Data sources', '/datasets?tab=sources']] },
          { title: 'Open source', links: [['GitHub repository', REPO_URL], ['Contributing guide', `${REPO_URL}/blob/main/CONTRIBUTING.md`], ['Security policy', `${REPO_URL}/blob/main/SECURITY.md`]] },
        ].map((col) => (
          <div key={col.title}>
            <p className="eyebrow mb-3">{col.title}</p>
            <ul className="space-y-2">
              {col.links.map(([label, href]) => (
                <li key={label}>
                  {href.startsWith('http') || href.startsWith('/api') ? <a href={href} className="text-[13px] text-ink-2 hover:text-ink-1" target={href.startsWith('http') ? '_blank' : undefined} rel="noreferrer">{label}</a>
                    : <Link to={href} className="text-[13px] text-ink-2 hover:text-ink-1">{label}</Link>}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-line">
        <p className="mx-auto max-w-[1240px] px-5 py-4 text-[11.5px] text-ink-3">
          Map boundaries are for visualisation and statistical aggregation only and are not authoritative. Not affiliated with any government body.
        </p>
      </div>
    </footer>
  )
}
