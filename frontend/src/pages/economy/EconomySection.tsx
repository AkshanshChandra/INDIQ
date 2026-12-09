import { Info, TriangleAlert } from 'lucide-react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'

import { useEconAvailability, useEconCategories } from '@/api/hooks'
import { EconomyExplorer } from '@/components/economy/EconomyExplorer'
import { RegionPicker } from '@/components/economy/RegionPicker'
import { profilePath, STATUS_LABEL } from '@/components/economy/econ'
import { Badge } from '@/components/ui/Badge'
import { PageHeader, PanelHeader } from '@/components/ui/Section'
import { Segmented } from '@/components/ui/Segmented'

const STATUS_TONE = { integrated: 'good', partial: 'warning', not_integrated: 'neutral', not_ingested: 'neutral' } as const

/** What this section can and cannot show yet, from the live availability matrix. */
function SectionCoverage({ category, districtOnly }: { category?: string; districtOnly?: boolean }) {
  const q = useEconAvailability()
  const rows = (q.data ?? []).filter((r) => r.status !== 'integrated' && (category ? r.category === category : true) && (!districtOnly || r.levels.includes('district')))
  if (!rows.length) return null
  return (
    <section className="panel" aria-labelledby="gaps-h">
      <PanelHeader title={<span id="gaps-h">Not yet available in this section</span>} description="Investigated sources that INDIQ does not (fully) integrate, and why"
        action={<Link to="/economy/sources" className="text-[12.5px] text-accent hover:underline">Full availability matrix</Link>} />
      <ul className="divide-y divide-line">
        {rows.map((r) => (
          <li key={r.key} className="grid gap-1 px-4 py-3 md:grid-cols-[240px_1fr]">
            <div className="flex flex-wrap items-center gap-2"><span className="text-[13px] font-medium text-ink-1">{r.family}</span><Badge tone={STATUS_TONE[r.status]}>{STATUS_LABEL[r.status]}</Badge></div>
            <p className="text-[12.5px] text-ink-2">{r.limitations} <span className="text-ink-3">Source: {r.source_url ? <a href={r.source_url} target="_blank" rel="noreferrer" className="text-accent hover:underline">{r.source}</a> : r.source}.</span></p>
          </li>
        ))}
      </ul>
    </section>
  )
}

const SECTION_INTRO: Record<string, string> = {
  'econ-industry': 'Registered factories, industrial employment, output and value added (Annual Survey of Industries), and industry value added from the national accounts. All state-level.',
  'econ-agriculture': 'Value added by agriculture and its sub-sectors (crops, livestock, forestry, fishing) from the state accounts.',
  'econ-employment': 'Labour force participation, worker population ratio and unemployment from the Periodic Labour Force Survey, by rural and urban areas.',
  'econ-infrastructure': 'Household access to electricity, drinking water, sanitation, clean cooking fuel and internet use from the National Family Health Survey.',
  'econ-living': 'Multidimensional poverty for every state and district (NITI Aayog), literacy, health insurance and urbanisation.',
}
const DEFAULTS: Record<string, string> = {
  'econ-industry': 'asi_factories', 'econ-agriculture': 'gva_agriculture_current', 'econ-employment': 'plfs_ur', 'econ-infrastructure': 'nfhs_hh_electricity',
  'econ-living': 'mpi_headcount',
}

export function EconomySection({ kind, category, title }: { kind: 'states' | 'districts' | 'theme'; category?: string; title: string }) {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const cats = useEconCategories()
  const cat = cats.data?.find((c) => c.id === category)
  const themeLevels = (cat?.levels_with_data ?? []).filter((l) => l !== 'country') as ('state' | 'district')[]
  const level: 'state' | 'district' = kind === 'districts' ? 'district' : kind === 'states' ? 'state' : (params.get('level') === 'district' && themeLevels.includes('district') ? 'district' : 'state')
  const description = kind === 'states'
    ? 'Domestic product, per capita income, growth, sector composition, employment and living standards for every state and union territory. Select a state for its full economic profile.'
    : kind === 'districts'
      ? 'District-level indicators that are officially published for every district: multidimensional poverty (NITI Aayog) and Census 2011 demographics. Select a district for its profile.'
      : SECTION_INTRO[category ?? ''] ?? ''
  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Economic Intelligence" title={title} description={description}
        actions={<div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
          {kind === 'theme' && themeLevels.length > 1 && (
            <Segmented label="Geographic level" size="sm" value={level} onChange={(v) => setParams((p) => { const n = new URLSearchParams(p); n.set('level', v); n.delete('region'); n.delete('indicator'); return n })}
              options={[{ value: 'state', label: 'States' }, { value: 'district', label: 'Districts' }]} />
          )}
          <RegionPicker className="w-full sm:w-64" placeholder={kind === 'districts' ? 'Find a district' : 'Find a state or district'} onPick={(id) => navigate(profilePath(id))} />
        </div>} />
      {kind === 'districts' && (
        <div className="flex gap-2.5 rounded-lg border border-warning/30 bg-warning/5 px-4 py-3 text-[12.5px] text-ink-2">
          <TriangleAlert size={15} className="mt-0.5 shrink-0 text-warning" aria-hidden />
          <p><span className="font-medium text-ink-1">District Domestic Product is not shown.</span> It is compiled by each state's Directorate of Economics and Statistics and
            published mostly as PDF tables on different bases; MoSPI issued a uniform guideline (base 2022-23) in June 2026, but no national machine-readable series exists yet.
            INDIQ does not substitute state GSDP or allocate it to districts. <Link to="/economy/sources" className="text-accent hover:underline">See the availability matrix</Link>.</p>
        </div>
      )}
      {kind === 'theme' && level === 'state' && themeLevels.length === 1 && (
        <p className="flex gap-1.5 text-[12.5px] text-ink-3"><Info size={13} className="mt-0.5 shrink-0" aria-hidden />Indicators in this section are published for India and states/UTs only; district profiles list them as unavailable rather than showing state values.</p>
      )}
      <EconomyExplorer key={`${kind}-${category}-${level}`} level={level} category={kind === 'theme' ? category : undefined}
        defaultIndicator={kind === 'states' ? 'pc_nsdp_current' : kind === 'districts' ? 'mpi_headcount' : DEFAULTS[category ?? '']} />
      <SectionCoverage category={kind === 'theme' ? category : kind === 'districts' ? undefined : 'econ-performance'} districtOnly={kind === 'districts'} />
    </div>
  )
}
