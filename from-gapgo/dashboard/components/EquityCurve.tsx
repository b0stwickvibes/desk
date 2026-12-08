'use client'

import { useMemo, useState } from 'react'
import type { EquityPoint } from '@/lib/types'
import { usd, pct } from '@/lib/format'

const W = 720
const H = 240
const PAD = { t: 12, r: 12, b: 22, l: 56 }

function path(pts: { x: number; y: number }[]): string {
  return pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')
}

export function EquityCurve({
  points,
  loading,
}: {
  points: EquityPoint[]
  loading?: boolean
}) {
  const [hover, setHover] = useState<number | null>(null)

  const geo = useMemo(() => {
    if (points.length < 2) return null
    const eq = points.map((p) => p.equity)
    const spyVals = points.map((p) => p.spy).filter((v): v is number => v != null)
    const all = [...eq, ...spyVals]
    const min = Math.min(...all)
    const max = Math.max(...all)
    const range = max - min || 1
    const innerW = W - PAD.l - PAD.r
    const innerH = H - PAD.t - PAD.b
    const stepX = innerW / (points.length - 1)
    const x = (i: number) => PAD.l + i * stepX
    const y = (v: number) => PAD.t + innerH - ((v - min) / range) * innerH
    const eqPts = points.map((p, i) => ({ x: x(i), y: y(p.equity) }))
    const spyPts = points
      .map((p, i) => (p.spy != null ? { x: x(i), y: y(p.spy) } : null))
      .filter((p): p is { x: number; y: number } => p != null)
    const areaPath = `${path(eqPts)} L${eqPts[eqPts.length - 1].x},${PAD.t + innerH} L${eqPts[0].x},${PAD.t + innerH} Z`
    const gridY = [0, 0.25, 0.5, 0.75, 1].map((f) => ({
      y: PAD.t + innerH - f * innerH,
      v: min + f * range,
    }))
    return { eqPts, spyPts, areaPath, gridY, x, stepX }
  }, [points])

  const totalReturn = useMemo(() => {
    if (points.length < 2) return null
    const first = points[0].equity
    const last = points[points.length - 1].equity
    if (!first) return null
    return ((last - first) / first) * 100
  }, [points])

  const spyReturn = useMemo(() => {
    const withSpy = points.filter((p) => p.spy != null)
    if (withSpy.length < 2) return null
    const first = withSpy[0].spy!
    const last = withSpy[withSpy.length - 1].spy!
    if (!first) return null
    return ((last - first) / first) * 100
  }, [points])

  const up = (totalReturn ?? 0) >= 0
  const lineColor = up ? 'var(--pos)' : 'var(--neg)'

  if (loading && points.length === 0) {
    return <div className="h-60 w-full motion-safe:animate-pulse rounded bg-elevated" />
  }
  if (!geo) {
    return <div className="flex h-60 items-center justify-center text-2xs text-faint">No equity history</div>
  }

  const hp = hover != null ? points[hover] : null

  return (
    <div>
      <div className="mb-2 flex items-center gap-4 text-xs">
        <span className="flex items-center gap-1.5">
          <span className="inline-block h-0.5 w-4" style={{ background: lineColor }} />
          <span className="text-muted">Equity</span>
          <span className={`tnum font-semibold ${up ? 'text-pos' : 'text-neg'}`}>
            {pct(totalReturn, { sign: true })}
          </span>
        </span>
        {spyReturn != null && (
          <span className="flex items-center gap-1.5">
            <span
              className="inline-block h-0 w-4 border-t border-dashed border-muted"
            />
            <span className="text-muted">SPY</span>
            <span className="tnum text-faint">{pct(spyReturn, { sign: true })}</span>
          </span>
        )}
      </div>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full"
        preserveAspectRatio="xMidYMid meet"
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const rect = (e.currentTarget as SVGSVGElement).getBoundingClientRect()
          const px = ((e.clientX - rect.left) / rect.width) * W
          const i = Math.round((px - PAD.l) / geo.stepX)
          if (i >= 0 && i < points.length) setHover(i)
        }}
      >
        {geo.gridY.map((g, i) => (
          <g key={i}>
            <line x1={PAD.l} x2={W - PAD.r} y1={g.y} y2={g.y} stroke="var(--border)" strokeWidth={1} />
            <text x={PAD.l - 8} y={g.y + 3} textAnchor="end" className="tnum" fontSize={9} fill="var(--faint)">
              {usd(g.v, { dp: 0 })}
            </text>
          </g>
        ))}
        <path d={geo.areaPath} fill={lineColor} opacity={0.08} />
        {geo.spyPts.length > 1 && (
          <path
            d={path(geo.spyPts)}
            fill="none"
            stroke="var(--muted)"
            strokeWidth={1.25}
            strokeDasharray="4 3"
            opacity={0.7}
          />
        )}
        <path d={path(geo.eqPts)} fill="none" stroke={lineColor} strokeWidth={1.75} strokeLinejoin="round" />
        {hover != null && (
          <g>
            <line
              x1={geo.x(hover)}
              x2={geo.x(hover)}
              y1={PAD.t}
              y2={H - PAD.b}
              stroke="var(--border-strong)"
              strokeWidth={1}
            />
            <circle cx={geo.eqPts[hover].x} cy={geo.eqPts[hover].y} r={3} fill={lineColor} />
          </g>
        )}
      </svg>
      {hp && (
        <div className="mt-1 flex items-center gap-3 text-2xs text-muted">
          <span className="tnum">{hp.date}</span>
          <span className="tnum text-fg">{usd(hp.equity, { dp: 0 })}</span>
          <span className={`tnum ${hp.net_pnl >= 0 ? 'text-pos' : 'text-neg'}`}>
            {usd(hp.net_pnl, { sign: true, dp: 0 })}
          </span>
        </div>
      )}
    </div>
  )
}
