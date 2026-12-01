import React from 'react'
import { cva } from 'class-variance-authority'
import { cn } from '@/lib/utils'

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 rounded-md text-xs font-medium transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-amber-500 disabled:pointer-events-none disabled:opacity-50 cursor-pointer',
  {
    variants: {
      variant: {
        primary: 'bg-amber-500 text-slate-950 hover:bg-amber-400 font-semibold shadow-sm',
        secondary: 'bg-[#162238] text-slate-100 border border-[#243656] hover:bg-[#1c2b46]',
        danger: 'bg-red-600/90 text-white hover:bg-red-500',
        success: 'bg-emerald-600/90 text-white hover:bg-emerald-500',
        ghost: 'text-slate-300 hover:bg-[#162238] hover:text-white',
        outline: 'border border-[#243656] bg-transparent text-slate-200 hover:bg-[#162238]',
      },
      size: {
        sm: 'h-7 px-2.5 text-xs',
        md: 'h-9 px-3.5 text-xs',
        lg: 'h-10 px-4 text-sm',
      },
    },
    defaultVariants: {
      variant: 'primary',
      size: 'md',
    },
  }
)

export function Button({ className, variant, size, ...props }) {
  return <button className={cn(buttonVariants({ variant, size }), className)} {...props} />
}
