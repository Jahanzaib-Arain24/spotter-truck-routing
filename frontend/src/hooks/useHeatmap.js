import { useCallback, useEffect, useRef, useState } from 'react'
import { fetchHeatmap } from '../api/client'

/**
 * Loads the 49-hour corridor heatmap grid (Section 9) lazily, after an
 * analysis result exists. The whole grid arrives in ONE response; the
 * slider afterwards is purely client-side.
 * Returns { status: 'idle'|'loading'|'success'|'error', data, error,
 * load, retry }.
 */
export function useHeatmap() {
  const [status, setStatus] = useState('idle')
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const lastArgs = useRef(null)
  const abortRef = useRef(null)

  const load = useCallback(async (routes, loadLb) => {
    if (!routes?.length) return null
    const payload = {
      geometries: routes.map((route) => route.geometry.coordinates),
      load_lb: loadLb,
    }
    lastArgs.current = { routes, loadLb }
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    setStatus('loading')
    setError(null)
    try {
      const result = await fetchHeatmap(payload, controller.signal)
      setData(result)
      setStatus('success')
      return result
    } catch (err) {
      if (err.name === 'AbortError') return null
      setError(err.message || 'Could not load the heatmap.')
      setStatus('error')
      return null
    }
  }, [])

  const retry = useCallback(() => {
    if (lastArgs.current) return load(lastArgs.current.routes, lastArgs.current.loadLb)
    return Promise.resolve(null)
  }, [load])

  useEffect(() => () => abortRef.current?.abort(), [])

  return { status, data, error, load, retry }
}
