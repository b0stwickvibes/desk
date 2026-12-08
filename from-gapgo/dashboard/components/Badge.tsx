import { cn } from '@/lib/cn'

type Tone = 'neutral' | 'pos' | 'neg' | 'warn' | 'info' | 'accent'

const TONE: Record<Tone, string> = {
  neutral: 'bg-elevated text-muted border-border',
  pos: 'bg-pos/10 text-pos border-pos/25',
  neg: 'bg-neg/10 text-neg border-neg/25',
  warn: 'bg-warn/10 text-warn border-warn/25',
  info: 'bg-info/10 text-info border-info/25',
  accent: 'bg-accent/15 text-accent border-accent/30',
}

export function Badge({
  children,
  tone = 'neutral',
  className,
  mono,
  title,
}: {
  children: React.ReactNode
  tone?: Tone
  className?: string
  mono?: boolean
  title?: string
}) {
  return (
    <span
      title={title}
      className={cn(
        'inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-2xs font-semibold uppercase tracking-wide',
        TONE[tone],
        mono && 'tnum',
        className,
      )}
    >
      {children}
    </span>
  )
}
