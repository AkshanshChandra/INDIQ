import { clsx } from 'clsx'

/**
 * INDIQ brand marks, drawn inline so they follow the theme (ink is currentColor, teal is --brand).
 * Standalone files for use outside the app live in /public/brand (see docs/brand.md).
 *
 * Symbol: India's outline (mainland, from the app's own state boundaries, simplified) with a rising
 * line of data points across the centre and a signal above the last point.
 */
const INDIA =
  'M3.7 17.9 1.8 16.3 3.5 15.3 2.3 15.8 1 14.9 1.7 14.2 3.9 14.1 2.4 11.2 3.2 10.4 4.7 10.4 7.3 7.2 7.3 6.3 8 6 6.3 5.1 6.1 3.8 6.8 3 5.3 2.2 ' +
  '6.4 1.1 8 1 10 2.6 11.8 2.1 12.7 2.5 12.5 3.4 11.4 4.2 12.1 5.5 10.9 6 11.3 6.9 13.4 8 12.5 9.5 15.1 10.9 20.1 12.1 20.2 10.4 20.9 10.4 ' +
  '21.2 11.6 24 11.6 23.5 10.5 24.5 10.6 26.5 9 27.3 9.3 27.9 8.9 28.4 9.6 28 9.9 29.1 10.2 28.6 10.8 28.9 11.3 28 11.1 27 11.8 26 14.7 ' +
  '25.2 14.4 24.8 16.6 24.2 14.8 23.6 15.6 23.1 14.9 24.4 13.4 21.9 13.2 21.7 12.2 20.5 11.8 20.2 12.7 20.9 13.1 20.1 13.8 20.8 14.2 ' +
  '21.1 16.6 20.7 16.3 20.4 17 20.1 16.3 19.1 17.3 19.2 17.9 18.6 18.7 17.2 19.4 14.7 21.7 14.7 22.2 12.7 23.1 12.3 28.7 11.4 29.4 ' +
  '11.5 29.7 10.9 29.9 10.1 31 9.1 30.1 6.1 22.7 5.4 18.8 5.2 16.6 5.6 16.3 5.1 16.3 4.9 17.4Z'
const NODES: [number, number][] = [[7.1, 19.5], [9.9, 16.9], [12.7, 17.9], [15.5, 15.3]]
const [SX, SY] = NODES[3]
const arc = (r: number) => {
  const a0 = (205 * Math.PI) / 180, a1 = (335 * Math.PI) / 180
  return `M${(SX + r * Math.cos(a0)).toFixed(2)} ${(SY + r * Math.sin(a0)).toFixed(2)}A${r} ${r} 0 0 1 ${(SX + r * Math.cos(a1)).toFixed(2)} ${(SY + r * Math.sin(a1)).toFixed(2)}`
}

export function LogoMark({ className, title }: { className?: string; title?: string }) {
  return (
    <svg viewBox="0 0 30 32" className={clsx('shrink-0 text-ink-1', className)} role={title ? 'img' : undefined} aria-hidden={title ? undefined : true} aria-label={title}>
      <path d={INDIA} fill="none" stroke="currentColor" strokeWidth={1.25} strokeLinejoin="round" />
      <path d={arc(3.7)} fill="none" stroke="var(--brand)" strokeWidth={1} strokeLinecap="round" />
      <path d={arc(2.3)} fill="none" stroke="var(--brand)" strokeOpacity={0.55} strokeWidth={1} strokeLinecap="round" />
      <polyline points={NODES.map((p) => p.join(',')).join(' ')} fill="none" stroke="currentColor" strokeWidth={0.9} strokeLinejoin="round" />
      {NODES.map(([x, y]) => <circle key={x} cx={x} cy={y} r={1.25} fill="var(--brand)" stroke="currentColor" strokeWidth={0.6} />)}
    </svg>
  )
}

/** The INDIQ wordmark: heavy geometric capitals; the Q's tail carries the teal. */
export function Wordmark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 109 25" className={clsx('shrink-0 text-ink-1', className)} aria-hidden>
      <g fill="currentColor" fillRule="evenodd">
        <rect x="0" y="0" width="5.8" height="24" />
        <path d="M10.6 0H16.6L29.6 15.4V0H35.4V24H29.4L16.4 8.6V24H10.6Z" />
        <path d="M40.6 0H50.4A12 12 0 0 1 50.4 24H40.6ZM46.4 5.6V18.4H50.2A6.4 6.4 0 0 0 50.2 5.6Z" />
        <rect x="66.6" y="0" width="5.8" height="24" />
        <path d="M89.4 0A12 12 0 1 1 89.39 0ZM89.4 5.6A6.4 6.4 0 1 0 89.41 5.6Z" />
      </g>
      <path d="M92.8 15.2H99.6L108.6 25H101.8Z" fill="var(--brand)" />
    </svg>
  )
}

/** Primary lockup (symbol | wordmark), or the symbol alone when `compact`. `lg` adds the tagline. */
export function Logo({ className, compact, size = 'md' }: { className?: string; compact?: boolean; size?: 'sm' | 'md' | 'lg' }) {
  const mark = { sm: 'h-7 w-[26px]', md: 'h-9 w-[34px]', lg: 'h-14 w-[52px]' }[size]
  const word = { sm: 'h-[13px]', md: 'h-[15px]', lg: 'h-[24px]' }[size]
  return (
    <span className={clsx('inline-flex items-center', size === 'lg' ? 'gap-4' : 'gap-2.5', className)}>
      <LogoMark className={mark} />
      {!compact && (
        <>
          <span className={clsx('w-px self-stretch bg-line-strong', size === 'lg' ? 'my-1' : 'my-1.5')} aria-hidden />
          {size === 'lg' ? (
            <span className="flex flex-col gap-1.5">
              <Wordmark className={word} />
              <span className="text-[14px] leading-none font-medium text-ink-2">India, Decoded.</span>
            </span>
          ) : <Wordmark className={word} />}
        </>
      )}
      <span className="sr-only">INDIQ</span>
    </span>
  )
}
