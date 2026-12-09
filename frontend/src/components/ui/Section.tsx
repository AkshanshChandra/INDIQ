import { clsx } from 'clsx'
import type { ReactNode } from 'react'

export function PanelHeader({ title, eyebrow, action, description }: { title: ReactNode; eyebrow?: string; action?: ReactNode; description?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-line px-4 py-3">
      <div className="min-w-0">
        <h2 className="text-[14px] leading-snug font-semibold text-ink-1">
          {title}{eyebrow && <span className="font-normal text-ink-3"> · {eyebrow}</span>}
        </h2>
        {description && <p className="mt-0.5 text-[12.5px] text-ink-3">{description}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

export function PageHeader({ title, description, actions, eyebrow, className }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; eyebrow?: ReactNode; className?: string }) {
  return (
    <header className={clsx('flex flex-col gap-4 pb-2 md:flex-row md:items-end md:justify-between', className)}>
      <div className="min-w-0">
        {eyebrow && (typeof eyebrow === 'string' ? <p className="mb-1.5 text-[13px] font-medium text-ink-3">{eyebrow}</p> : <div className="mb-2">{eyebrow}</div>)}
        <h1 className="text-[24px] leading-tight font-semibold tracking-[-0.015em] text-ink-1 md:text-[28px]">{title}</h1>
        {description && <p className="mt-2 max-w-[68ch] text-[14.5px] leading-relaxed text-ink-2">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

export function KeyValue({ label, children, mono }: { label: string; children: ReactNode; mono?: boolean }) {
  return (
    <div className="grid grid-cols-[minmax(110px,38%)_1fr] gap-3 border-b border-line py-2 text-[13px] last:border-0">
      <dt className="text-ink-3">{label}</dt>
      <dd className={clsx('min-w-0 break-words text-ink-1', mono && 'num text-[12.5px]')}>{children}</dd>
    </div>
  )
}

export function Kbd({ children }: { children: ReactNode }) {
  return <kbd className="mono inline-flex h-5 min-w-5 items-center justify-center rounded-[4px] border border-line bg-surface-1 px-1 text-[10.5px] text-ink-3">{children}</kbd>
}
