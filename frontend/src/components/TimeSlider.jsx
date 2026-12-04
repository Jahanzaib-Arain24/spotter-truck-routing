import { formatDateTime } from '../lib/format'

/**
 * 0-48 hour forecast slider (Section 9, A12). Purely client-side: it
 * only changes which pre-fetched hour the heat layer displays. The
 * label shows the real local timestamp for the slider position.
 */
export default function TimeSlider({ hour, onChange, startTime }) {
  const label = startTime
    ? formatDateTime(new Date(new Date(startTime).getTime() + hour * 3600 * 1000).toISOString())
    : '—'
  return (
    <div className="flex items-center gap-3">
      <label htmlFor="heatmap-hour" className="whitespace-nowrap text-xs font-semibold text-slate-600">
        Forecast
      </label>
      <input
        id="heatmap-hour"
        type="range"
        min="0"
        max="48"
        step="1"
        value={hour}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-blue-600"
        aria-valuetext={`+${hour} hours, ${label}`}
      />
      <span className="whitespace-nowrap text-xs text-slate-600">
        +{hour}h · {label}
      </span>
    </div>
  )
}
