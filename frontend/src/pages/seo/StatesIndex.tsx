import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router-dom'

import { useEconDistribution, useRegions } from '@/api/hooks'
import { fmt } from '@/components/economy/econ'
import { PageHeader } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import { regionPath } from '@/seo/paths'

/** Crawlable index of every state and union territory, with per capita income where published. */
export default function StatesIndex() {
  const states = useRegions({ level: 'state', page_size: 100 })
  const pc = useEconDistribution({ indicator: 'pc_nsdp_current', level: 'state' })
  const byId = new Map((pc.data?.items ?? []).map((i) => [i.region_id, i]))
  return (
    <div className="space-y-6">
      <nav aria-label="Breadcrumb" className="text-[12.5px] text-ink-3"><Link to="/" className="hover:text-ink-1">INDIQ</Link> / <span className="text-ink-2">States</span></nav>
      <PageHeader eyebrow="India" title="States and union territories"
        description="Economic, demographic and development statistics for each of India's states and union territories, with sources. Select one for its full profile and districts." />
      {states.isError ? <ErrorState error={states.error} onRetry={() => states.refetch()} /> : states.isLoading ? <Skeleton className="h-96" /> : (
        <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {(states.data?.items ?? []).map((s) => {
            const v = byId.get(s.id)
            return (
              <li key={s.id}>
                <Link to={regionPath(s.id)} className="panel group flex items-center justify-between gap-3 px-4 py-3 hover:border-line-strong">
                  <span className="min-w-0">
                    <span className="block truncate text-[13.5px] font-medium text-ink-1">{s.name}</span>
                    <span className="block text-[12px] text-ink-3">{v && pc.data ? <>Per capita income <span className="num text-ink-2">{fmt(v.value, pc.data.indicator)}</span> ({pc.data.period_label})</> : 'Profile and districts'}</span>
                  </span>
                  <ArrowUpRight size={14} className="shrink-0 text-ink-3 group-hover:text-ink-1" aria-hidden />
                </Link>
              </li>
            )
          })}
        </ul>
      )}
      <p className="text-[12.5px] text-ink-3">Per capita income: per capita NSDP at current prices, MoSPI National Accounts (base 2011-12). <Link to="/districts" className="text-accent hover:underline">All districts</Link></p>
    </div>
  )
}
