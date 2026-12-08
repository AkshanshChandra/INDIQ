import { clsx } from 'clsx'

/**
 * INDIQ brand marks, drawn inline so they follow the theme (accent and ink come from CSS variables).
 * Standalone files for use outside the app live in /public/brand (see docs/brand.md).
 *
 * Symbol: an abstract, geometric India (broad north, tapering peninsula) as a kite of four facets.
 * The lines are coordinate axes and the links of a data network; they meet at a node near the
 * country's geographic centre.
 */
const KITE = 'M14.6 2.2 28.6 11.2 16.4 29.8 3.4 12.6Z'
const NETWORK = 'M3.4 12.6 15.6 14.2 28.6 11.2M14.6 2.2 15.6 14.2 16.4 29.8'

export function LogoMark({ className, title }: { className?: string; title?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={clsx('shrink-0', className)} role={title ? 'img' : undefined} aria-hidden={title ? undefined : true} aria-label={title}>
      <path d={KITE} fill="var(--accent)" fillOpacity={0.12} stroke="var(--accent)" strokeWidth={2.2} strokeLinejoin="round" />
      <path d={NETWORK} fill="none" stroke="var(--accent)" strokeWidth={1.2} strokeOpacity={0.6} strokeLinecap="round" />
      <circle cx="15.6" cy="14.2" r="2.6" fill="var(--accent)" />
    </svg>
  )
}

/** The INDIQ wordmark: geometric, uppercase, drawn as strokes. The Q's tail carries the accent. */
export function Wordmark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 -1 88 27" className={clsx('shrink-0 text-ink-1', className)} aria-hidden>
      <g fill="none" stroke="currentColor" strokeWidth={3.4}>
        <path d="M1.7 2V22M11.1 22V2L26.1 22V2" strokeLinejoin="bevel" />
        <path d="M35.5 2V22M35.5 3.7H39.5A8.3 8.3 0 0 1 39.5 20.3H35.5" />
        <path d="M57.2 2V22" />
        <circle cx="74.9" cy="12" r="8.3" />
        <path d="M79.3 16.4 85.4 22.5" stroke="var(--accent)" />
      </g>
    </svg>
  )
}

/** Primary lockup (symbol + wordmark), or the symbol alone when `compact`. */
export function Logo({ className, compact, size = 'md' }: { className?: string; compact?: boolean; size?: 'sm' | 'md' | 'lg' }) {
  const mark = { sm: 'size-6', md: 'size-7', lg: 'size-10' }[size]
  const word = { sm: 'h-[13px]', md: 'h-[16px]', lg: 'h-[22px]' }[size]
  return (
    <span className={clsx('inline-flex items-center', size === 'lg' ? 'gap-3' : 'gap-2.5', className)}>
      <LogoMark className={mark} />
      {!compact && <Wordmark className={word} />}
      <span className="sr-only">INDIQ</span>
    </span>
  )
}

