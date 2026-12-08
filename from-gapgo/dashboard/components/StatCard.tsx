import { cn } from '@/lib/cn'

export function StatCard({
  label,
  value,
  sub,
  tone = 'flat',
  accent,
  className,
}: {
  label: string
  value: React.ReactNode
  sub?: React.ReactNode
  tone?: 'flat' | 'pos' | 'neg'
  /** When true, renders with an accent-color left border matching the tone */
  accent?: boolean
  className?: string
}) {
  const accentClass = accent
    ? tone === 'pos'
      ? 'card-accent card-accent-pos'
      : tone === 'neg'
        ? 'card-accent card-accent-neg'
        : 'card-accent'
    : cn(
        'card card-hairline',
        tone === 'pos' && 'card-hairline-pos',
        tone === 'neg' && 'card-hairline-neg',
      )

  return (
    <div className={cn(accentClass, 'flex flex-col gap-1.5 px-4 py-3', className)}>
      <span className="section-label">{label}</span>
      <span
        className={cn(
          'tnum text-2xl font-semibold leading-none tracking-tight',
          tone === 'pos' && 'text-pos',
          tone === 'neg' && 'text-neg',
          tone === 'flat' && 'text-fg',
        )}
      >
        {value}
      </span>
      {sub != null && <span className="tnum text-2xs text-muted">{sub}</span>}
    </div>
  )
}
