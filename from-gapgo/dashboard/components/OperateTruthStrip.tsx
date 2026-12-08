'use client'

/**
 * One-line operator truth — champions + gap + EDGE + today.
 * Same sources as worker (snapshot.routing, edge_health, config).
 */

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { cn } from '@/lib/cn'
import { useVisibilityPause } from '@/lib/useVisibilityPause'
import { useSnapshotStore } from '@/app/store/snapshot-store'
import { useStrategyConfigStore } from '@/app/store/strategy-config-store'

const API = '/api/py/api/v1'

type Verdict = 'alive' | 'warning' | 'dead' | 'collecting' | 'rebaselined'

interface EdgeHealth {
  available?: boolean
  verdict?: Verdict
  demoted?: boolean
  alarm?: boolean
  n_post_baseline?: number
}

const EDGE_LABEL: Record<Verdict, string> = {
  alive: 'EDGE ALIVE',
  warning: 'EDGE WARN',
  dead: 'EDGE DEAD',
  collecting: 'EDGE …',
  rebaselined: 'EDGE NEW',
}

export function OperateTruthStrip({ className }: { className?: string }) {
  const snap = useSnapshotStore((s) => s.data)
  const config = useStrategyConfigStore((s) => s.data)
  const [failed, setFailed] = useState(false)
  const [lastSuccess, setLastSuccess] = useState<number | null>(null)
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(id) }, [])
  const age = lastSuccess === null ? null : Math.max(0, Math.floor((now - lastSuccess) / 1000))
  const stale = failed || (age !== null && age > 90)
  const [edge, setEdge] = useState<EdgeHealth | null>(null)

  const loadEdge = useCallback(() => {
    void (async () => {
      try {
        const r = await fetch(`${API}/edge_health`, { cache: 'no-store' })
        if (!r.ok) throw new Error('Edge health request failed')
        setEdge((await r.json()) as EdgeHealth)
        setFailed(false)
        setLastSuccess(Date.now())
      } catch {
        setFailed(true)
      }
    })()
  }, [])

  useVisibilityPause(loadEdge, 60_000)

  const roster =
    snap?.routing?.active_detectors_raw?.split(',').map((s) => s.trim()).filter(Boolean) ??
    config?.active_detectors ??
    []
  const liveNow = snap?.routing?.live_detectors ?? []
  const gap =
    (config as { min_gap_pct?: number } | null)?.min_gap_pct ??
    (config as { risk?: { min_gap_pct?: number } } | null)?.risk?.min_gap_pct
  // strategy config may nest risk — also try snapshot if present
  const gapLabel =
    typeof gap === 'number'
      ? `gap ≥ ${gap}%`
      : 'gap floor from config'

  const names =
    roster.length > 0
      ? roster.map((n) => n.replace(/_/g, ' ')).join(' · ')
      : 'no setups on roster'

  const verdict = stale ? 'EDGE STALE / OFFLINE' : edge?.demoted
    ? 'EDGE OFF'
    : edge?.available && edge.verdict
      ? EDGE_LABEL[edge.verdict]
      : 'EDGE …'

  const edgeTone = stale ? 'text-warn' :
    edge?.demoted || edge?.verdict === 'dead'
      ? 'text-neg'
      : edge?.verdict === 'warning'
        ? 'text-warn'
        : edge?.verdict === 'alive'
          ? 'text-pos'
          : 'text-faint'

  return (
    <div
      className={cn(
        'rounded-xl border border-border bg-card px-4 py-3 text-2xs leading-relaxed',
        className,
      )}
    >
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-semibold uppercase tracking-wide text-faint">Trading</span>
        <span className="font-medium capitalize text-fg">{names}</span>
        <span className="text-faint">·</span>
        <span className="tnum text-muted">{gapLabel}</span>
        <span className="text-faint">·</span>
        <span className={cn('font-semibold', edgeTone)} title="Same SPRT event as auto-demote">
          {verdict}{age !== null && <span className="ml-1 font-normal text-faint">({age}s ago)</span>}
        </span>
        {typeof edge?.n_post_baseline === 'number' && edge.n_post_baseline > 0 && (
          <span className="tnum text-faint">n={edge.n_post_baseline} since process reset</span>
        )}
      </div>
      <div className="mt-1 flex flex-wrap gap-x-3 text-faint">
        <span>
          In window now:{' '}
          <span className="text-muted">
            {liveNow.length ? liveNow.map((n) => n.replace(/_/g, ' ')).join(', ') : 'none (outside hours or paused)'}
          </span>
        </span>
        <Link href="/learn/lab" className="text-accent hover:underline">
          Lab →
        </Link>
      </div>
    </div>
  )
}
