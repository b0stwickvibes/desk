'use client'

import { useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/cn'
import { useVisibilityPause } from '@/lib/useVisibilityPause'
import type { HealthStat } from '@/lib/types'

function etClock(serverTs: string): string {
  // We use the server's reported time offset to display a live ET clock.
  // Parse server_ts once; tick locally each second.
  const d = new Date(serverTs)
  if (Number.isNaN(d.getTime())) return '--:--:--'
  return d.toLocaleTimeString('en-US', {
    timeZone: 'America/New_York',
    hour12: false,
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

function formatUptime(sec: number): string {
  if (sec < 60) return `${sec}s`
  if (sec < 3600) return `${Math.floor(sec / 60)}m`
  if (sec < 86400) return `${Math.floor(sec / 3600)}h ${Math.floor((sec % 3600) / 60)}m`
  return `${Math.floor(sec / 86400)}d`
}

function ConnDot({ conn, detail }: { conn: HealthStat['conn']; detail?: string }) {
  const color =
    conn === 'live'
      ? 'bg-pos'
      : conn === 'degraded'
        ? 'bg-warn'
        : 'bg-neg'
  const label = conn === 'live' ? 'LIVE' : conn === 'degraded' ? 'DEGRADED' : 'DOWN'

  return (
    <span className="inline-flex items-center gap-1" title={detail}>
      <span
        className={cn(
          'h-1.5 w-1.5 rounded-full motion-safe:animate-pulse',
          color,
        )}
        aria-hidden
      />
      <span
        className={cn(
          'label',
          conn === 'live' ? 'text-pos' : conn === 'degraded' ? 'text-warn' : 'text-neg',
        )}
      >
        {label}
      </span>
    </span>
  )
}

export function StatusFooter() {
  const [failed, setFailed] = useState(false)
  const [age, setAge] = useState<number | null>(null)
  const [health, setHealth] = useState<HealthStat | null>(null)
  const [clockStr, setClockStr] = useState<string>('--:--:--')
  const serverTsRef = useRef<string | null>(null)
  const fetchTimeRef = useRef<number>(0)

  // Live ET clock: tick every second (not paused on hidden — cheap local op)
  useEffect(() => {
    const tick = () => {
      if (!serverTsRef.current) return
      setAge(Math.max(0, Math.floor((Date.now() - fetchTimeRef.current) / 1000)))
      const elapsedSec = Math.round((Date.now() - fetchTimeRef.current) / 1000)
      const serverDate = new Date(serverTsRef.current)
      serverDate.setSeconds(serverDate.getSeconds() + elapsedSec)
      setClockStr(
        serverDate.toLocaleTimeString('en-US', {
          timeZone: 'America/New_York',
          hour12: false,
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        }),
      )
    }
    const id = setInterval(tick, 1000)
    return () => clearInterval(id)
  }, [])

  // Health poll — pauses when tab is hidden
  useVisibilityPause(async () => {
    const t0 = performance.now()
    try {
      const res = await fetch('/api/py/api/v1/health', { cache: 'no-store' })
      const latency = Math.round(performance.now() - t0)
      if (!res.ok) throw new Error('Health request failed')
      const data: HealthStat = await res.json()
      serverTsRef.current = data.server_ts
      fetchTimeRef.current = Date.now()
      setFailed(false)
      setAge(0)
      setHealth({ ...data, api_latency_ms: latency })
      setClockStr(etClock(data.server_ts))
    } catch {
      setFailed(true)
    }
  }, 5_000)

  if (!health) {
    return (
      <div
        className="shrink-0 border-t border-border bg-surface px-3 py-0.5"
        aria-label="System status"
        role="status"
      >
        <span className="label text-faint">{failed ? 'OFFLINE - health unavailable' : 'LOADING…'}</span>
      </div>
    )
  }

  // Diagnostics (API latency / feeds / mem / uptime) live in the status-dot
  // tooltip — the always-visible footer stays status + ET clock only.
  const detail = [
    `API ${health.api_latency_ms}ms`,
    `feeds ${health.feed_count} (${health.feed_age_sec}s ago)`,
    health.mem_mb != null ? `mem ${Math.round(health.mem_mb)}mb` : null,
    `up ${formatUptime(health.uptime_sec)}`,
  ]
    .filter(Boolean)
    .join(' · ')

  return (
    <footer
      className="shrink-0 border-t border-border bg-surface px-3 py-0.5"
      aria-label="System status"
      role="contentinfo"
    >
      <div className="flex items-center gap-4 overflow-x-auto text-2xs">
        <ConnDot conn={failed || (age !== null && age > 15) ? 'down' : health.conn} detail={detail} />
        {(failed || (age !== null && age > 15)) && <span className="label text-warn">STALE - last health {age ?? '?'}s ago</span>}

        <span className="ml-auto inline-flex items-center gap-1">
          <span className="label text-faint">ET</span>
          <span className="tnum text-muted">{failed || (age !== null && age > 15) ? '--:--:--' : clockStr}</span>
        </span>
      </div>
    </footer>
  )
}
