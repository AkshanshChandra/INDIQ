import { clsx } from 'clsx'

export function Segmented<T extends string>({ value, onChange, options, label, size = 'md' }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: string; disabled?: boolean }[]; label: string; size?: 'sm' | 'md'
}) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex rounded-[6px] border border-line bg-surface-2 p-0.5">
      {options.map((o) => {
        const active = o.value === value
        return (
          <button key={o.value} type="button" role="radio" aria-checked={active} disabled={o.disabled} onClick={() => onChange(o.value)}
            className={clsx('relative rounded-[4px] font-medium transition-colors duration-150 disabled:opacity-40', size === 'sm' ? 'h-7 px-2.5 text-[12.5px]' : 'h-8 px-3 text-[13px]',
              active ? 'bg-surface-1 text-ink-1 shadow-[0_0_0_1px_var(--border-strong)]' : 'text-ink-3 hover:text-ink-1')}>
            {o.label}
          </button>
        )
      })}
    </div>
  )
}
