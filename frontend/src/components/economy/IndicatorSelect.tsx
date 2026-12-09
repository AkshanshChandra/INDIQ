import type { EconIndicatorWithCoverage } from '@/types/api'

import { CATEGORY_TITLE } from './econ'

/** Native select grouped by category: accessible, keyboard friendly and compact on phones. */
export function IndicatorSelect({ indicators, value, onChange, id = 'econ-indicator', label = 'Indicator' }: {
  indicators: EconIndicatorWithCoverage[]; value: string | null; onChange: (id: string) => void; id?: string; label?: string
}) {
  const groups = new Map<string, EconIndicatorWithCoverage[]>()
  for (const i of indicators) groups.set(i.category_id ?? 'other', [...(groups.get(i.category_id ?? 'other') ?? []), i])
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="eyebrow mb-1 block">{label}</label>
      <select id={id} value={value ?? ''} onChange={(e) => onChange(e.target.value)}
        className="h-9 w-full rounded-lg border border-line bg-surface-2 px-2.5 text-[13px] text-ink-1 outline-none focus:border-line-strong">
        {[...groups.entries()].map(([cat, items]) => (
          <optgroup key={cat} label={CATEGORY_TITLE[cat] ?? cat}>
            {items.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
          </optgroup>
        ))}
      </select>
    </div>
  )
}
