import { cn } from '@/lib/cn'

export function Sparkline({
  data,
  width = 64,
  height = 20,
  tone,
  strokeWidth = 1.25,
  fill = false,
  className,
}: {
  data: number[] | undefined | null
  width?: number
  height?: number
  tone?: 'pos' | 'neg' | 'flat'
  strokeWidth?: number
  fill?: boolean
  className?: string
}) {
  if (!data || data.length < 2) {
    return <span className={cn('inline-block text-faint', className)} style={{ width, height }} />
  }

  const min = Math.min(...data)
  const max = Math.max(...data)
  const range = max - min || 1
  const stepX = width / (data.length - 1)
  const pad = strokeWidth
  const usableH = height - pad * 2

  const points = data.map((v, i) => {
    const x = i * stepX
    const y = pad + usableH - ((v - min) / range) * usableH
    return [x, y] as const
  })

  const linePath = points.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(2)},${y.toFixed(2)}`).join(' ')
  const areaPath = `${linePath} L${width},${height} L0,${height} Z`

  const dir = data[data.length - 1] - data[0]
  const resolvedTone = tone ?? (dir > 0 ? 'pos' : dir < 0 ? 'neg' : 'flat')
  const stroke =
    resolvedTone === 'pos' ? 'var(--pos)' : resolvedTone === 'neg' ? 'var(--neg)' : 'var(--muted)'

  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      className={cn('inline-block align-middle', className)}
      preserveAspectRatio="none"
      aria-hidden
    >
      {fill && <path d={areaPath} fill={stroke} opacity={0.12} />}
      <path
        d={linePath}
        fill="none"
        stroke={stroke}
        strokeWidth={strokeWidth}
        strokeLinejoin="round"
        strokeLinecap="round"
      />
    </svg>
  )
}
