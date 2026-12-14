import { cn } from '@/lib/utils'

export function LoadingIndicator({ label = 'Loading…', compact = false, className }: { label?: string; compact?: boolean; className?: string }) {
  return <span role="status" aria-live="polite" className={cn('inline-flex items-center gap-3 text-sm text-muted-foreground', className)}>
    <span aria-hidden="true" className="inline-flex shrink-0 items-center gap-1 py-1">
      {[0, 1, 2].map(dot => <span key={dot} className="loading-dot size-1.5 rounded-full bg-current" />)}
    </span>
    <span className={compact ? 'sr-only' : undefined}>{label}</span>
  </span>
}
