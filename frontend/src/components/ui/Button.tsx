import { clsx } from 'clsx'
import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react'

type Variant = 'primary' | 'secondary' | 'ghost' | 'outline'
type Size = 'sm' | 'md' | 'lg'

const variants: Record<Variant, string> = {
  primary: 'bg-accent-strong text-accent-ink hover:brightness-110 shadow-[0_0_0_1px_rgb(255_255_255/0.06)_inset]',
  secondary: 'bg-surface-2 text-ink-1 border border-line hover:bg-surface-3 hover:border-line-strong',
  outline: 'border border-line-strong text-ink-1 hover:bg-surface-2',
  ghost: 'text-ink-2 hover:text-ink-1 hover:bg-surface-2',
}
const sizes: Record<Size, string> = { sm: 'h-8 px-2.5 text-[13px] gap-1.5', md: 'h-9 px-3.5 text-sm gap-2', lg: 'h-11 px-5 text-[15px] gap-2' }

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  size?: Size
  icon?: ReactNode
}

export const buttonClass = (variant: Variant = 'secondary', size: Size = 'md', extra?: string) =>
  clsx('inline-flex items-center justify-center rounded-md font-medium whitespace-nowrap transition-[background,border-color,color,filter] duration-150 disabled:opacity-50', variants[variant], sizes[size], extra)

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button({ variant = 'secondary', size = 'md', icon, className, children, ...rest }, ref) {
  return (
    <button ref={ref} type="button" className={buttonClass(variant, size, className)} {...rest}>
      {icon}
      {children}
    </button>
  )
})
