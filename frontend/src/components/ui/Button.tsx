import { clsx } from 'clsx'
import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from 'react'

type Variant = 'primary' | 'secondary' | 'ghost' | 'outline'
type Size = 'sm' | 'md' | 'lg'

const variants: Record<Variant, string> = {
  primary: 'bg-accent-strong text-accent-ink hover:bg-accent-strong/90 active:bg-accent-strong/85',
  secondary: 'bg-surface-1 text-ink-1 border border-line-strong hover:bg-surface-2',
  outline: 'border border-line-strong text-ink-1 hover:bg-surface-2',
  ghost: 'text-ink-2 hover:text-ink-1 hover:bg-surface-2',
}
const sizes: Record<Size, string> = { sm: 'h-8 px-2.5 text-[13px] gap-1.5', md: 'h-9 px-3.5 text-[13.5px] gap-2', lg: 'h-10 px-4 text-[14px] gap-2' }

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  size?: Size
  icon?: ReactNode
}

export const buttonClass = (variant: Variant = 'secondary', size: Size = 'md', extra?: string) =>
  clsx('inline-flex items-center justify-center rounded-[6px] font-medium whitespace-nowrap transition-colors duration-150 disabled:opacity-50', variants[variant], sizes[size], extra)

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button({ variant = 'secondary', size = 'md', icon, className, children, ...rest }, ref) {
  return (
    <button ref={ref} type="button" className={buttonClass(variant, size, className)} {...rest}>
      {icon}
      {children}
    </button>
  )
})
