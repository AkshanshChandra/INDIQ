import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { api } from '@/api/client'
import { PageHeader } from '@/components/ui/Section'
import { Skeleton } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import { regionPath } from '@/seo/paths'
import type { Region } from '@/types/api'

async function allDistricts(): Promise<Region[]> {
  const out: Region[] = []
  for (let page = 1; page <= 5; page++) {
    const res = await api.regions({ level: 'district', page_size: 500, page })
    out.push(...res.items)
    if (out.length >= res.total) break
  }
  return out
}

/** Crawlable index of districts, grouped by state. */
export default function DistrictsIndex() {
  const q = useQuery({ queryKey: ['all-districts'], queryFn: allDistricts, staleTime: Infinity })
  const states = useQuery({ queryKey: ['regions', { level: 'state', page_size: 100 }], queryFn: () => api.regions({ level: 'state', page_size: 100 }), staleTime: Infinity })
  const names = new Map((states.data?.items ?? []).map((s) => [s.id, s.name]))
  const groups = new Map<string, Region[]>()
  for (const d of q.data ?? []) if (d.state_id) groups.set(d.state_id, [...(groups.get(d.state_id) ?? []), d])
  const ordered = [...groups.entries()].sort((a, b) => (names.get(a[0]) ?? a[0]).localeCompare(names.get(b[0]) ?? b[0]))
  return (
    <div className="space-y-6">
      <nav aria-label="Breadcrumb" className="text-[12.5px] text-ink-3"><Link to="/" className="hover:text-ink-1">INDIQ</Link> / <span className="text-ink-2">Districts</span></nav>
      <PageHeader eyebrow="India" title="Districts of India" description="Every district, grouped by state. District pages show multidimensional poverty (NITI Aayog), Census 2011 demographics, rainfall and air quality where published." />
      {q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : q.isLoading ? <Skeleton className="h-96" /> : (
        <div className="columns-1 gap-6 sm:columns-2 xl:columns-3">
          {ordered.map(([sid, ds]) => (
            <section key={sid} className="mb-6 break-inside-avoid">
              <h2 className="mb-1.5 text-[14px] font-semibold text-ink-1"><Link to={regionPath(sid)} className="hover:text-accent">{names.get(sid) ?? sid}</Link></h2>
              <ul className="space-y-0.5 text-[13px]">
                {ds.map((d) => <li key={d.id}><Link to={regionPath(d.id)} className="text-ink-2 hover:text-accent">{d.name}</Link></li>)}
              </ul>
            </section>
          ))}
        </div>
      )}
    </div>
  )
}
