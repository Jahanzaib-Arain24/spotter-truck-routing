// Thin fetch wrapper around the Django API (Section 8 contract).
// Base URL comes from VITE_API_BASE_URL (see frontend/.env.example).

const BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')

async function request(path, options = {}) {
  let response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    })
  } catch {
    throw new Error('Could not reach the server. Check your connection and try again.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = data?.detail
    const message =
      typeof detail === 'string'
        ? detail
        : data?.error
          ? 'The request was rejected. Please check your inputs and try again.'
          : `Request failed (${response.status}).`
    throw new Error(message)
  }
  return data
}

/** GET /api/geocode/?q=... -> [{label, lat, lng}] */
export async function geocode(query, signal) {
  const data = await request(`/api/geocode/?q=${encodeURIComponent(query)}`, { signal })
  return data.results || []
}

/** POST /api/analyze/ -> ranked routes with weather risk (Section 8). */
export function analyzeTrip(payload, signal) {
  return request('/api/analyze/', {
    method: 'POST',
    body: JSON.stringify(payload),
    signal,
  })
}

/** POST /api/heatmap/ -> 49-hour corridor risk grid (Section 9). */
export function fetchHeatmap(payload, signal) {
  return request('/api/heatmap/', {
    method: 'POST',
    body: JSON.stringify(payload),
    signal,
  })
}
