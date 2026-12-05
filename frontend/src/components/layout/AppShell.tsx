import { AnimatePresence, motion } from 'motion/react'
import { Suspense, useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'

import { page } from '@/animations/motion'
import { CommandPalette } from '@/components/navigation/CommandPalette'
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

export function AppShell() {
  const [search, setSearch] = useState(false)
  const [menu, setMenu] = useState(false)
  const location = useLocation()
  useCommandK(() => setSearch(true))
  useEffect(() => setMenu(false), [location.pathname])
  const fullBleed = location.pathname.startsWith('/explore')

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[232px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-[60] focus:rounded-md focus:bg-accent focus:px-3 focus:py-2 focus:text-accent-ink">Skip to content</a>
      <aside className="sticky top-0 hidden h-dvh border-r border-line bg-surface-1 lg:block" data-print-hide><Sidebar /></aside>
      <AnimatePresence>
        {menu && (
          <motion.div className="fixed inset-0 z-50 lg:hidden" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <div className="absolute inset-0 bg-black/50" onClick={() => setMenu(false)} aria-hidden />
            <motion.aside initial={{ x: -260 }} animate={{ x: 0, transition: { duration: 0.22 } }} exit={{ x: -260, transition: { duration: 0.15 } }}
              className="absolute inset-y-0 left-0 w-[260px] border-r border-line bg-surface-1" aria-label="Navigation drawer">
              <Sidebar onNavigate={() => setMenu(false)} />
            </motion.aside>
          </motion.div>
        )}
      </AnimatePresence>
      <div className="flex min-w-0 flex-col">
        <Topbar onOpenSearch={() => setSearch(true)} onOpenMenu={() => setMenu(true)} />
        <main id="main" className={fullBleed ? 'relative min-h-0 flex-1' : 'mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 md:px-6 lg:px-8'}>
          <AnimatePresence mode="wait">
            <motion.div key={location.pathname} variants={page} initial="initial" animate="animate" exit="exit" className={fullBleed ? 'h-full' : ''}>
              <Suspense fallback={<PageFallback />}><Outlet /></Suspense>
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
      <CommandPalette open={search} onClose={() => setSearch(false)} />
    </div>
  )
}
