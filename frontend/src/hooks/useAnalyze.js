import { useCallback, useRef, useState } from 'react'
import { analyzeTrip } from '../api/client'

/**
 * Runs POST /api/analyze/ and tracks its lifecycle.
 * Returns { status: 'idle'|'loading'|'success'|'error', data, error,
 * analyze, retry } - retry re-sends the last payload (error banner).
 */
export function useAnalyze() {
  const [status, setStatus] = useState('idle')
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const lastPayload = useRef(null)
  const abortRef = useRef(null)

  const analyze = useCallback(async (payload) => {
    lastPayload.current = payload
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setStatus('loading')
    setError(null)
    try {
      const result = await analyzeTrip(payload, controller.signal)
      setData(result)
      setStatus('success')
      return result
    } catch (err) {
      if (err.name === 'AbortError') return null
      setError(err.message || 'Something went wrong.')
      setStatus('error')
      return null
    }
  }, [])

  const retry = useCallback(() => {
    if (lastPayload.current) return analyze(lastPayload.current)
    return Promise.resolve(null)
  }, [analyze])

  return { status, data, error, analyze, retry }
}
