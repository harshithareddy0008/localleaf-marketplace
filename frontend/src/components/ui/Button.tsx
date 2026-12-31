import type { ComponentProps } from 'react'
import { cn } from '@/lib/format'

const VARIANTS = {
  primary: 'bg-leaf text-white hover:bg-leaf-dark',
  outline: 'border border-line bg-surface text-ink hover:border-leaf hover:text-leaf-dark',
  soft: 'bg-leaf-soft text-leaf-dark hover:bg-green-200',
  ghost: 'text-leaf-dark hover:bg-leaf-soft',
} as const

const SIZES = {
  md: 'h-11 gap-2 rounded-xl px-4 text-sm',
  sm: 'h-11 gap-1.5 rounded-lg px-3 text-[13px] md:h-9',
} as const

interface Appearance {
  variant?: keyof typeof VARIANTS
  size?: keyof typeof SIZES
}

export function buttonClass({ variant = 'outline', size = 'md' }: Appearance = {}): string {
  return cn(
    'inline-flex shrink-0 items-center justify-center font-semibold whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-60',
    VARIANTS[variant],
    SIZES[size],
  )
}

export function Button({
  variant,
  size,
  className,
  type = 'button',
  ...props
}: ComponentProps<'button'> & Appearance) {
  return (
    // oxlint-disable-next-line react/button-has-type
    <button type={type} className={cn(buttonClass({ variant, size }), className)} {...props} />
  )
}
