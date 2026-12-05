import { clsx } from 'clsx'
import { AlertTriangle, Inbox, RotateCw } from 'lucide-react'
import type { ReactNode } from 'react'

import { Button } from './Button'

export function EmptyState({ title, children, icon, action, className }: { title: string; children?: ReactNode; icon?: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={clsx('flex flex-col items-center justify-center gap-2 rounded-[10px] border border-dashed border-line px-6 py-10 text-center', className)}>
      <div className="mb-1 grid size-9 place-items-center rounded-md bg-surface-2 text-ink-3" aria-hidden>{icon ?? <Inbox size={18} />}</div>
      <p className="text-sm font-medium text-ink-1">{title}</p>
      {children && <div className="max-w-md text-[13px] text-ink-2">{children}</div>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

export function ErrorState({ error, onRetry, className }: { error: unknown; onRetry?: () => void; className?: string }) {
  const message = error instanceof Error ? error.message : 'Something went wrong.'
  return (
    <div role="alert" className={clsx('flex items-start gap-3 rounded-[10px] border border-critical/30 bg-critical/5 p-4', className)}>
      <AlertTriangle size={18} className="mt-0.5 shrink-0 text-critical" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-ink-1">Couldn't load this data</p>
        <p className="mt-0.5 text-[13px] text-ink-2">{message}</p>
      </div>
      {onRetry && <Button size="sm" onClick={onRetry} icon={<RotateCw size={14} />}>Retry</Button>}
    </div>
  )
}
