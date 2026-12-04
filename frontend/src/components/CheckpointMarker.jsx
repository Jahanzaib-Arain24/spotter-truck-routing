import { memo, useMemo } from 'react'
import { Marker, Popup } from 'react-leaflet'
import L from 'leaflet'
import { RISK_COLORS, RISK_LABELS, RISK_LETTERS } from '../lib/riskColors'
import { formatMeasure, formatTime } from '../lib/format'

const iconCache = new Map()

/** DivIcon: a small circle filled with the risk colour + its letter. */
function checkpointIcon(level) {
  if (!iconCache.has(level)) {
    const color = RISK_COLORS[level] || RISK_COLORS.unknown
    iconCache.set(
      level,
      L.divIcon({
        className: 'checkpoint-marker',
        html:
          `<span style="display:flex;align-items:center;justify-content:center;` +
          `width:18px;height:18px;border-radius:9999px;border:1.5px solid #fff;` +
          `box-shadow:0 1px 3px rgba(0,0,0,.4);color:#fff;font-size:10px;` +
          `font-weight:700;background:${color}">` +
          `${RISK_LETTERS[level] || '?'}</span>`,
        iconSize: [18, 18],
        iconAnchor: [9, 9],
      }),
    )
  }
  return iconCache.get(level)
}

/**
 * One weather checkpoint on the map (Section 10). The popup shows the
 * mile, the truck's ETA there, the sampled weather, the risk level and
 * the human-readable reason from the backend risk engine.
 */
const CheckpointMarker = memo(function CheckpointMarker({ checkpoint }) {
  const level = checkpoint.risk?.level || 'unknown'
  const icon = useMemo(() => checkpointIcon(level), [level])
  const weather = checkpoint.weather || {}

  return (
    <Marker position={[checkpoint.lat, checkpoint.lng]} icon={icon}>
      <Popup>
        <div className="min-w-[180px] text-xs leading-relaxed">
          <p className="text-sm font-semibold text-slate-800">
            Mile {checkpoint.mile} · ETA {formatTime(checkpoint.eta)}
          </p>
          {checkpoint.weather_unavailable ? (
            <p className="mt-1 text-slate-600">Weather unavailable for this checkpoint.</p>
          ) : (
            <ul className="mt-1 space-y-0.5 text-slate-600">
              <li>Wind: {formatMeasure(weather.wind_mph)} mph (gusts {formatMeasure(weather.gust_mph)})</li>
              <li>Rain: {formatMeasure(weather.rain_in_hr)} in/hr</li>
              <li>Snow: {formatMeasure(weather.snow_in_hr)} in/hr</li>
            </ul>
          )}
          <p className="mt-1.5">
            <span
              className="inline-block rounded-full px-2 py-0.5 font-semibold text-white"
              style={{ backgroundColor: RISK_COLORS[level] || RISK_COLORS.unknown }}
            >
              {RISK_LABELS[level] || 'Unknown'}
            </span>
          </p>
          {checkpoint.risk?.reason ? (
            <p className="mt-1 text-slate-600">{checkpoint.risk.reason}</p>
          ) : null}
          {checkpoint.forecast_extrapolated ? (
            <p className="mt-1 italic text-slate-500">
              ETA is beyond the forecast horizon; the last available hour was used.
            </p>
          ) : null}
        </div>
      </Popup>
    </Marker>
  )
})

export default CheckpointMarker
