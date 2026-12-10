import { AnimatePresence, motion } from 'motion/react'
import { Suspense, useEffect, useState } from 'react'
import { clsx } from 'clsx'
import { Menu } from 'lucide-react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'

import { page } from '@/animations/motion'
import { CommandPalette } from '@/components/navigation/CommandPalette'
import { isActive, MOBILE_TABS } from '@/components/navigation/nav'
import { Sidebar } from '@/components/navigation/Sidebar'
import { Topbar } from '@/components/navigation/Topbar'
import { Skeleton } from '@/components/ui/Skeleton'

export function useCommandK(open: () => void) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); open() }
      else if (e.key === '/' && !(e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement)) { e.preventDefault(); open() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])
}

export function PageFallback() {
  return (
    <div className="space-y-4 p-6">
      <Skeleton className="h-8 w-64" />
      <Skeleton className="h-4 w-96" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)}</div>
      <Skeleton className="h-72" />
    </div>
  )
}

/** Phone navigation: four destinations and "More" (the full menu), within thumb reach. */
function MobileTabBar({ onMore }: { onMore: () => void }) {
  const { pathname } = useLocation()
  return (
    <nav aria-label="Primary (mobile)" data-print-hide
      className="fixed inset-x-0 bottom-0 z-40 grid h-14 grid-cols-5 border-t border-line bg-surface-1 pb-[env(safe-area-inset-bottom)] lg:hidden">
      {MOBILE_TABS.map((t) => {
        const active = isActive(pathname, t)
        return (
          <NavLink key={t.to} to={t.to} aria-current={active ? 'page' : undefined}
            className={clsx('flex flex-col items-center justify-center gap-0.5 text-[11px] font-medium', active ? 'text-ink-1' : 'text-ink-3')}>
            <t.icon size={19} strokeWidth={active ? 2 : 1.75} aria-hidden />{t.label}
          </NavLink>
        )
      })}
      <button type="button" onClick={onMore} className="flex flex-col items-center justify-center gap-0.5 text-[11px] font-medium text-ink-3">
        <Menu size={19} strokeWidth={1.75} aria-hidden />More
      </button>
    </nav>
  )
}

export function AppShell() {
  const [search, setSearch] = useState(false)
  const [menu, setMenu] = useState(false)
  const location = useLocation()
  useCommandK(() => setSearch(true))
  const fullBleed = location.pathname.startsWith('/explore') || location.pathname.startsWith('/intelligence')
  // Animate between sections, not within one (e.g. /intelligence -> /intelligence/:id must not remount a streaming answer).
  const first = location.pathname.split('/')[1] ?? ''
  const section = first === 'intelligence' || first === 'reports' ? first : location.pathname

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[240px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[60] focus:rounded-md focus:bg-accent focus:px-3 focus:py-2 focus:text-accent-ink">Skip to content</a>
      <aside className="sticky top-0 hidden h-dvh border-r border-line bg-surface-1 lg:block" data-print-hide><Sidebar /></aside>
      <AnimatePresence>
        {menu && (
          <motion.div className="fixed inset-0 z-50 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="absolute inset-0 bg-black/40" onClick={() => setMenu(false)} aria-hidden />
            <motion.aside initial={{ x: -288 }} animate={{ x: 0, transition: { duration: 0.2, ease: [0.2, 0, 0, 1] } }} exit={{ x: -288, transition: { duration: 0.14 } }}
              className="absolute inset-y-0 left-0 w-[288px] max-w-[85vw] border-r border-line bg-surface-1" aria-label="Navigation drawer">
              <Sidebar onNavigate={() => setMenu(false)} />
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
      <div className="flex min-w-0 flex-col">
        <Topbar onOpenSearch={() => setSearch(true)} onOpenMenu={() => setMenu(true)} />
        <main id="main" className={fullBleed ? 'relative min-h-0 flex-1 pb-14 lg:pb-0' : 'mx-auto w-full max-w-[1360px] flex-1 px-4 pt-6 pb-24 md:px-6 lg:px-10 lg:pt-8 lg:pb-12'}>
          <AnimatePresence mode="wait">
            <motion.div key={section} variants={page} initial="initial" animate="animate" exit="exit" className={fullBleed ? 'h-full' : ''}>
              <Suspense fallback={<PageFallback />}><Outlet /></Suspense>
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
      <MobileTabBar onMore={() => setMenu(true)} />
      <CommandPalette open={search} onClose={() => setSearch(false)} />
    </div>
  )
}
