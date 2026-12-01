import React from 'react'
import { cva } from 'class-variance-authority'
import { cn } from '@/lib/utils'

const badgeVariants = cva(
  'inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-medium border transition-colors',
  {
    variants: {
      variant: {
        default: 'bg-slate-800/80 text-slate-200 border-slate-700',
        amber: 'bg-amber-500/15 text-amber-300 border-amber-500/35',
        red: 'bg-red-500/15 text-red-300 border-red-500/35',
        green: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
        blue: 'bg-sky-500/15 text-sky-300 border-sky-500/35',
        demo: 'bg-orange-500/20 text-orange-300 border-orange-500/40 font-mono uppercase tracking-wider',
      },
    },
    defaultVariants: {
      variant: 'default',
    },
  }
)

export function Badge({ className, variant, ...props }) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />
}
