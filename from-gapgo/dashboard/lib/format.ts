export function usd(n: number | null | undefined, opts: { sign?: boolean; dp?: number } = {}): string {
  if (n == null || Number.isNaN(n)) return '—'
  const { sign = false, dp = 2 } = opts
  const s = sign && n > 0 ? '+' : ''
  return `${s}${n < 0 ? '-' : ''}$${Math.abs(n).toLocaleString('en-US', {
    minimumFractionDigits: dp,
    maximumFractionDigits: dp,
  })}`
}

export function pct(n: number | null | undefined, opts: { sign?: boolean; dp?: number } = {}): string {
  if (n == null || Number.isNaN(n)) return '—'
  const { sign = false, dp = 2 } = opts
  const s = sign && n > 0 ? '+' : ''
  return `${s}${n.toFixed(dp)}%`
}

export function num(n: number | null | undefined, dp = 2): string {
  if (n == null || Number.isNaN(n)) return '—'
  return n.toLocaleString('en-US', { minimumFractionDigits: dp, maximumFractionDigits: dp })
}

export function shares(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return '—'
  return Math.round(n).toLocaleString('en-US')
}

export function pnlTone(n: number | null | undefined): 'pos' | 'neg' | 'flat' {
  if (n == null || n === 0) return 'flat'
  return n > 0 ? 'pos' : 'neg'
}

export function timeOf(ts: string | number | null | undefined): string {
  if (ts == null) return '—'
  const d = typeof ts === 'number' ? new Date(ts) : new Date(ts)
  if (Number.isNaN(d.getTime())) return '—'
  return d.toLocaleTimeString('en-US', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export function agoSec(ts: string | number | null | undefined): number | null {
  if (ts == null) return null
  const d = typeof ts === 'number' ? new Date(ts) : new Date(ts)
  if (Number.isNaN(d.getTime())) return null
  return Math.round((Date.now() - d.getTime()) / 1000)
}

export function timeAgo(ts: string | number | null | undefined): string {
  const s = agoSec(ts)
  if (s == null) return '—'
  if (s < 60) return `${s}s ago`
  if (s < 3600) return `${Math.floor(s / 60)}m ago`
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`
  return `${Math.floor(s / 86400)}d ago`
}
