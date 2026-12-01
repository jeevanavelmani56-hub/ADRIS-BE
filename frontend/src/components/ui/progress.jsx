import React from 'react'
import { cn } from '@/lib/utils'

export function Progress({ value = 0, className, barClassName }) {
  const clamped = Math.max(0, Math.min(100, Number(value) || 0))
  return (
    <div className={cn('h-2 w-full overflow-hidden rounded-full bg-[#162238]', className)}>
      <div
        className={cn('h-full bg-amber-500 transition-all duration-300', barClassName)}
        style={{ width: `${clamped}%` }}
      />
    </div>
  )
}
