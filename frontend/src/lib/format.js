// Small display formatters shared by cards, popups and the slider.

/** 905 -> "15h 5m"; 45 -> "45m". */
export function formatDuration(minutes) {
  if (minutes == null) return '—'
  const total = Math.round(minutes)
  const hours = Math.floor(total / 60)
  const mins = total % 60
  if (hours === 0) return `${mins}m`
  return mins === 0 ? `${hours}h` : `${hours}h ${mins}m`
}

/** 1004.2 -> "1,004 mi". */
export function formatMiles(miles) {
  if (miles == null) return '—'
  return `${Math.round(miles).toLocaleString('en-US')} mi`
}

/** 42000 -> "42,000 lb". */
export function formatLoad(lb) {
  if (lb == null) return '—'
  return `${Number(lb).toLocaleString('en-US')} lb`
}

/** ISO timestamp -> "Sun, Dec 6, 11:05 PM" in the viewer's local time. */
export function formatDateTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  }).format(date)
}

/** ISO timestamp -> "11:05 PM" local time (checkpoint ETAs). */
export function formatTime(iso) {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat('en-US', {
    hour: 'numeric',
    minute: '2-digit',
  }).format(date)
}

/** Weather measurement: 18 -> "18", 0.25 -> "0.25", null -> "—". */
export function formatMeasure(value) {
  if (value == null) return '—'
  return `${Math.round(value * 100) / 100}`
}

/** Default value for a datetime-local input: now + 1h, local time. */
export function defaultDepartureValue() {
  const date = new Date(Date.now() + 60 * 60 * 1000)
  const pad = (n) => String(n).padStart(2, '0')
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  )
}
