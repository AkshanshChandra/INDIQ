import { useParams } from 'react-router-dom'

import { useRegionIndicators } from '@/api/hooks'
import { TrendChart } from '@/components/datasets/RegionPanel'
import EconomicProfile from '@/pages/economy/EconomicProfile'
import NotFound from '@/pages/NotFound'
import { regionFromPath } from '@/seo/paths'

const ENVIRONMENT = ['rainfall_annual', 'rainfall_jjas', 'aqi']

/** Rainfall and air quality for the region, from the existing climate datasets. */
function ClimateSection({ regionId }: { regionId: string }) {
  const q = useRegionIndicators(regionId)
  const items = (q.data ?? []).filter((i) => ENVIRONMENT.includes(i.indicator.id))
  if (!items.length) return null
  return (
    <section aria-labelledby="climate-h" className="space-y-3">
      <div>
        <h2 id="climate-h" className="text-[15px] font-semibold tracking-[-0.01em] text-ink-1">Climate and environment</h2>
        <p className="text-[12.5px] text-ink-3">IMD gridded rainfall and CPCB air quality for this region.</p>
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        {items.map((it) => <TrendChart key={it.indicator.id} regionId={regionId} indicator={it.indicator} height={220} />)}
      </div>
    </section>
  )
}

/** Public landing page for India (/india), a state (/states/:state) or a district (/states/:state/:district). */
export default function RegionPage({ india = false }: { india?: boolean }) {
  const { state, district } = useParams()
  const id = india ? 'in' : regionFromPath(state, district)
  if (!id) return <NotFound />
  return (
    <div className="space-y-9">
      <EconomicProfile key={id} regionId={id} />
      {id !== 'in' && <ClimateSection regionId={id} />}
    </div>
  )
}
