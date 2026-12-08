'use client'

import { useCallback, useState } from 'react'
import { cn } from '@/lib/cn'
import { Badge } from '@/components/Badge'
import { useVisibilityPause } from '@/lib/useVisibilityPause'

const API = '/api/py/api/v1'

type Verdict = 'alive' | 'warning' | 'dead' | 'collecting' | 'rebaselined'

interface EdgeHealth {
  available: boolean
  verdict: Verdict
  alarm: boolean
  demoted: boolean
  n_total: number
  n_post_baseline: number
  llr: number | null
  age_sec: number | null
}

const TONE: Record<Verdict, 'pos' | 'warn' | 'neg' | 'neutral' | 'info'> = {
  alive: 'pos',
  warning: 'warn',
  dead: 'neg',
  collecting: 'neutral',
  rebaselined: 'info',
}

const LABEL: Record<Verdict, string> = {
  alive: 'EDGE ALIVE',
  warning: 'EDGE WARN',
  dead: 'EDGE DEAD',
  collecting: 'EDGE …',
  rebaselined: 'EDGE NEW',
}

/**
 * Same SPRT source the worker uses for auto-demote — never invents state.
 */
export function EdgeHealthBadge({ className }: { className?: string }) {
  const [data, setData] = useState<EdgeHealth | null>(null)

  const load = useCallback(() => {
    void (async () => {
      try {
        const r = await fetch(`${API}/edge_health`, { cache: 'no-store' })
        if (!r.ok) return
        setData((await r.json()) as EdgeHealth)
      } catch {
        /* fail-soft */
      }
    })()
  }, [])

  useVisibilityPause(load, 60_000)

  if (!data?.available) {
    return (
      <Badge tone="neutral" className={className} title="No edge_health event yet">
        EDGE …
      </Badge>
    )
  }

  const v = data.verdict
  const title = [
    data.demoted ? 'AUTO-DEMOTED' : null,
    data.alarm ? 'SPRT ALARM' : null,
    `n=${data.n_total}`,
    data.n_post_baseline ? `post-baseline n=${data.n_post_baseline}` : null,
    data.llr != null ? `llr=${data.llr}` : null,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <Badge
      tone={TONE[v] ?? 'neutral'}
      className={cn(className)}
      title={title}
    >
      {data.demoted ? 'EDGE OFF' : LABEL[v] ?? 'EDGE'}
    </Badge>
  )
}
