import { clsx } from 'clsx'

/**
 * INDIQ logo: the original artwork, used as supplied (see docs/brand.md).
 * The light-background version shows in the light theme and the dark-background version in the
 * dark theme. Files are built from frontend/public/brand/source by scripts/build_brand.py
 * (trimmed and resized only). A blend mode lets each artwork's plain background sit on the page
 * surface without a visible box; the artwork itself is unchanged.
 */
const FULL = { light: '/brand/indiq-logo-light.webp', dark: '/brand/indiq-logo-dark.webp' }
const MARK = { light: '/brand/indiq-mark-light.webp', dark: '/brand/indiq-mark-dark.webp' }

function Themed({ src, className, width, height }: { src: { light: string; dark: string }; className?: string; width: number; height: number }) {
  return (
    <>
      <img src={src.light} alt="" width={width} height={height} decoding="async" className={clsx('logo-light shrink-0 mix-blend-multiply', className)} />
      <img src={src.dark} alt="" width={width} height={height} decoding="async" className={clsx('logo-dark shrink-0 mix-blend-screen', className)} />
    </>
  )
}

/** The map symbol alone, for square or very small spaces. */
export function LogoMark({ className, title }: { className?: string; title?: string }) {
  return (
    <span className="inline-flex" role={title ? 'img' : undefined} aria-label={title} aria-hidden={title ? undefined : true}>
      <Themed src={MARK} width={84} height={96} className={clsx('w-auto', className ?? 'h-8')} />
    </span>
  )
}

/** The full logo (symbol, wordmark and tagline), or the symbol alone when `compact`. */
export function Logo({ className, compact, size = 'md' }: { className?: string; compact?: boolean; size?: 'sm' | 'md' | 'lg' }) {
  const h = { sm: 'h-9', md: 'h-11', lg: 'h-16' }[size]
  return (
    <span className={clsx('inline-flex items-center', className)}>
      {compact ? <LogoMark className={size === 'lg' ? 'h-12' : 'h-8'} /> : <Themed src={FULL} width={560} height={197} className={clsx(h, 'w-auto')} />}
      <span className="sr-only">INDIQ</span>
    </span>
  )
}
