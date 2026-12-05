import { clsx } from 'clsx'

export function FacetGroup({ title, options, selected, onToggle, labels }: {
  title: string; options: { value: string; count: number }[]; selected: string[]; onToggle: (v: string) => void; labels?: Record<string, string>
}) {
  if (!options.length) return null
  return (
    <fieldset className="border-b border-line pb-4 last:border-0">
      <legend className="eyebrow mb-2">{title}</legend>
      <div className="space-y-0.5">
        {options.map((o) => {
          const on = selected.includes(o.value)
          return (
            <label key={o.value} className={clsx('flex h-8 cursor-pointer items-center gap-2.5 rounded-md px-2 text-[13px] transition-colors', on ? 'bg-surface-2 text-ink-1' : 'text-ink-2 hover:bg-surface-2/60 hover:text-ink-1')}>
              <input type="checkbox" checked={on} onChange={() => onToggle(o.value)} className="size-3.5 accent-[var(--accent-strong)]" />
              <span className="flex-1 truncate">{labels?.[o.value] ?? o.value}</span>
              <span className="num text-[11px] text-ink-3">{o.count}</span>
            </label>
          )
        })}
      </div>
    </fieldset>
  )
}
