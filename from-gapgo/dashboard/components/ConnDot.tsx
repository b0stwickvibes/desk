import { cn } from '@/lib/cn'
import type { ConnLevel } from '@/lib/types'

const COLOR: Record<ConnLevel, string> = {
  nominal: 'bg-pos',
  degraded: 'bg-warn',
  down: 'bg-neg',
}

export function ConnDot({
  label,
  desc,
  level,
  loading,
}: {
  label: string
  /** Plain-language name for the tooltip (e.g. "market feed" for MKT) */
  desc?: string
  level: ConnLevel | undefined
  /** When true (snap not yet received) show a neutral/loading dot instead of red "down" */
  loading?: boolean
}) {
  const name = desc ? `${desc} (${label})` : label
  if (loading || level === undefined) {
    // Initial load — neutral muted dot, no pulse, no alarm
    return (
      <span className="inline-flex items-center gap-1.5" title={`${name}: loading`}>
        <span className="h-2 w-2 shrink-0 rounded-full bg-muted/50 motion-safe:animate-pulse" />
        <span className="section-label text-faint">{label}</span>
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5" title={`${name}: ${level}`}>
      <span className={cn('h-2 w-2 shrink-0 rounded-full', COLOR[level], level !== 'nominal' && 'motion-safe:animate-status-pulse')} />
      <span className="section-label">{label}</span>
    </span>
  )
}
