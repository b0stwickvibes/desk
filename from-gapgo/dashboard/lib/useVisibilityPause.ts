'use client'

import { useEffect, useRef } from 'react'

/**
 * Pauses a setInterval when the document is hidden (tab backgrounded),
 * resumes it when the document becomes visible again.
 *
 * Usage: pass the same factory function and interval you would pass to
 * setInterval directly — this hook owns the interval lifetime.
 *
 *   useVisibilityPause(() => void store.fetchFoo(), 5000)
 *
 * The callback fires immediately on mount, then every intervalMs while visible.
 */
export function useVisibilityPause(callback: () => void, intervalMs: number): void {
  const callbackRef = useRef(callback)
  callbackRef.current = callback

  useEffect(() => {
    // Fire immediately on mount.
    callbackRef.current()

    let id: ReturnType<typeof setInterval> | null = setInterval(() => callbackRef.current(), intervalMs)

    function onVisibilityChange() {
      if (document.hidden) {
        if (id !== null) { clearInterval(id); id = null }
      } else {
        // Resume: fire once immediately, then restart cadence.
        callbackRef.current()
        id = setInterval(() => callbackRef.current(), intervalMs)
      }
    }

    document.addEventListener('visibilitychange', onVisibilityChange)
    return () => {
      document.removeEventListener('visibilitychange', onVisibilityChange)
      if (id !== null) clearInterval(id)
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [intervalMs])
}
