import type { OperatorHalt } from './types'

export type HaltNoticeState =
  | { kind: 'hidden' }
  | { kind: 'unreadable'; reason: string }
  | { kind: 'paused' }

/** Decide what the Live page shows for the stop switch. Absent/allowed = nothing. */
export function haltNoticeState(h: OperatorHalt | null | undefined): HaltNoticeState {
  if (!h || h.entries_allowed !== false) return { kind: 'hidden' }
  if (h.readable === false) return { kind: 'unreadable', reason: h.reason }
  if (h.halted === true) return { kind: 'paused' }
  return { kind: 'hidden' }
}

/** Error text for a resume response, or null when new trades are allowed again. */
export function resumeError(res: unknown): string | null {
  const r = (res ?? {}) as Partial<OperatorHalt> & { status?: string; detail?: string; error?: string }
  if (r.entries_allowed === true) return null
  const why = r.reason || r.detail || r.error
  const status = r.status && r.status !== 'ok' ? r.status : null
  return [status, why].filter(Boolean).join(' — ') || 'Trading was not resumed.'
}
