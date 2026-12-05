import { clsx } from 'clsx'

export function LogoMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={clsx('shrink-0', className)} aria-hidden>
      <rect width="32" height="32" rx="7" fill="var(--surface-2)" stroke="var(--border-strong)" />
      <path d="M5 17h5l3-8 5 15 3-7h6" fill="none" stroke="var(--accent)" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function Logo({ className, compact }: { className?: string; compact?: boolean }) {
  return (
    <span className={clsx('inline-flex items-center gap-2', className)}>
      <LogoMark className="size-7" />
      {!compact && <span className="text-[15px] font-semibold tracking-[-0.02em] text-ink-1">Civic<span className="text-accent">Pulse</span></span>}
    </span>
  )
}
