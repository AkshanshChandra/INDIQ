import { ChevronDown, Database, Menu, Moon, Search, Sun } from 'lucide-react'
import { Link } from 'react-router-dom'

import { useDatasets, useJobs } from '@/api/hooks'
import { Popover } from '@/components/overlays/Popover'
import { StatusDot } from '@/components/ui/Badges'
import { Kbd } from '@/components/ui/Section'
import { Logo } from '@/components/navigation/Logo'
import { useTheme } from '@/contexts/ThemeContext'
import { CATEGORY_LABEL, formatDateTime, timeAgo } from '@/utils/format'

export function Topbar({ onOpenSearch, onOpenMenu }: { onOpenSearch: () => void; onOpenMenu: () => void }) {
  const { theme, toggle } = useTheme()
  const datasets = useDatasets({ status: 'integrated', page_size: 20, sort: 'title' })
  const jobs = useJobs(8)
  const lastOk = jobs.data?.find((j) => j.status === 'succeeded')
  const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform)

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-line bg-surface-1 px-3 md:px-5" data-print-hide>
      <button onClick={onOpenMenu} className="grid size-9 place-items-center rounded-[6px] text-ink-2 hover:bg-surface-2 lg:hidden" aria-label="Open navigation">
        <Menu size={18} />
      </button>
      <Link to="/" aria-label="INDIQ home" className="shrink-0 lg:hidden"><Logo compact /></Link>
      <button onClick={onOpenSearch} className="flex h-9 min-w-0 flex-1 items-center gap-2 rounded-[6px] border border-line bg-surface-2 px-3 text-left text-[13.5px] text-ink-3 transition-colors hover:border-line-strong md:max-w-[440px]"
        aria-label="Search (Command K)">
        <Search size={15} aria-hidden />
        <span className="flex-1 truncate">Search states, districts, datasets…</span>
        <span className="hidden items-center gap-0.5 sm:flex"><Kbd>{isMac ? '⌘' : 'Ctrl'}</Kbd><Kbd>K</Kbd></span>
      </button>
      <div className="ml-auto flex items-center gap-1.5">
        <Popover label="Datasets" align="right" className="w-[320px]"
          trigger={({ toggle: t, ...aria }) => (
            <button onClick={t} {...aria} className="hidden h-9 items-center gap-1.5 rounded-[6px] px-2.5 text-[13px] text-ink-2 hover:bg-surface-2 hover:text-ink-1 md:flex">
              <Database size={14} aria-hidden /> Datasets <ChevronDown size={13} aria-hidden />
            </button>
          )}>
          {(close) => (
            <div className="p-1.5">
              <p className="eyebrow px-2 py-1.5">Integrated datasets</p>
              {datasets.data?.items.map((d) => (
                <Link key={d.id} to={`/datasets/${d.id}`} onClick={close} className="block rounded-md px-2 py-1.5 hover:bg-surface-2">
                  <span className="block truncate text-[13px] text-ink-1">{d.title}</span>
                  <span className="block text-[11.5px] text-ink-3">{CATEGORY_LABEL[d.category] ?? d.category} · {d.provider}</span>
                </Link>
              ))}
              <Link to="/datasets" onClick={close} className="mt-1 block border-t border-line px-2 pt-2 pb-1 text-[12.5px] text-accent">Browse the catalogue →</Link>
            </div>
          )}
        </Popover>
        <Popover label="Data updates" align="right" className="w-[340px]"
          trigger={({ toggle: t, ...aria }) => (
            <button onClick={t} {...aria} aria-label="Data update status" className="flex h-9 items-center gap-2 rounded-md px-2 text-[12.5px] text-ink-2 hover:bg-surface-2">
              <span className="inline-flex size-1.5 rounded-full bg-good" aria-hidden />
              <span className="hidden xl:inline">{lastOk ? `Updated ${timeAgo(lastOk.finished_at)}` : 'Updates'}</span>
            </button>
          )}>
          {() => (
            <div>
              <div className="border-b border-line px-3 py-2.5">
                <p className="text-[13px] font-medium text-ink-1">Ingestion activity</p>
                <p className="text-[12px] text-ink-3">Every run is logged. Air quality refreshes hourly.</p>
              </div>
              <ul className="max-h-80 overflow-y-auto py-1">
                {jobs.data?.map((j) => (
                  <li key={j.id} className="flex items-center gap-2.5 px-3 py-1.5 text-[12.5px]">
                    <StatusDot status={j.status} />
                    <span className="flex-1 truncate text-ink-2"><span className="text-ink-1">{j.adapter}</span> · {j.status}</span>
                    <span className="num text-[11px] text-ink-3" title={formatDateTime(j.finished_at ?? j.created_at)}>{timeAgo(j.finished_at ?? j.created_at)}</span>
                  </li>
                ))}
                {jobs.data?.length === 0 && <li className="px-3 py-3 text-[12.5px] text-ink-3">No ingestion runs yet.</li>}
              </ul>
            </div>
          )}
        </Popover>
        <button onClick={toggle} className="grid size-9 place-items-center rounded-md text-ink-2 hover:bg-surface-2 hover:text-ink-1"
          aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}>
          {theme === 'dark' ? <Sun size={16} /> : <Moon size={16} />}
        </button>
      </div>
    </header>
  )
}
