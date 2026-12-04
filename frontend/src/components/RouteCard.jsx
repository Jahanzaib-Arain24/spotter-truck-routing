import { CheckCircle2, Clock, Milestone } from 'lucide-react'
import RiskBadge from './RiskBadge'
import { RISK_LABELS, RISK_LEVELS } from '../lib/riskColors'
import { formatDateTime, formatDuration, formatMiles } from '../lib/format'

function avgRiskLabel(avgRisk) {
  if (avgRisk == null) return 'Unknown'
  const index = Math.min(5, Math.max(1, Math.round(avgRisk))) - 1
  return RISK_LABELS[RISK_LEVELS[index]]
}

function worstLevel(metrics) {
  if (metrics.worst_level) return metrics.worst_level
  if (metrics.no_travel_miles > 0) return 'no_travel'
  if (metrics.severe_miles > 0) return 'severe'
  if (metrics.high_miles > 0) return 'high'
  if (metrics.moderate_miles > 0) return 'moderate'
  return 'low'
}

/**
 * One route option card (Section 10): summary, distance, duration,
 * arrival, miles by risk, average/worst risk badges, and the delta
 * against the fastest route. Clicking selects the route on the map.
 */
export default function RouteCard({ route, color, selected, onSelect, explanation, fastestDurationMin }) {
  const metrics = route.metrics || {}
  const deltaMin = fastestDurationMin != null ? Math.round(route.duration_min - fastestDurationMin) : 0

  return (
    <button
      type="button"
      onClick={() => onSelect(route.id)}
      aria-pressed={selected}
      className={`block w-full rounded-2xl border bg-white p-4 text-left shadow-sm transition focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
        selected ? 'border-blue-500 ring-1 ring-blue-500' : 'border-slate-200 hover:border-slate-300'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="inline-block h-3 w-3 shrink-0 rounded-full" style={{ backgroundColor: color }} />
          <h3 className="text-sm font-semibold text-slate-800">
            {route.summary || `Route ${route.rank}`}
          </h3>
        </div>
        {route.recommended ? (
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-green-600 px-2 py-0.5 text-[11px] font-semibold text-white">
            <CheckCircle2 className="h-3 w-3" aria-hidden /> Recommended
          </span>
        ) : null}
      </div>

      {route.recommended && explanation ? (
        <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{explanation}</p>
      ) : null}

      <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1">
          <Milestone className="h-3.5 w-3.5 text-slate-400" aria-hidden />
          {formatMiles(route.distance_mi)}
        </span>
        <span className="inline-flex items-center gap-1">
          <Clock className="h-3.5 w-3.5 text-slate-400" aria-hidden />
          {formatDuration(route.duration_min)}
        </span>
        <span>Arrives {formatDateTime(route.arrival_time)}</span>
      </div>

      <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
        <span>
          <span className="font-semibold text-red-600">{formatMiles(metrics.severe_miles)}</span> severe
        </span>
        <span>
          <span className="font-semibold text-orange-600">{formatMiles(metrics.high_miles)}</span> high
        </span>
        {metrics.no_travel_miles > 0 ? (
          <span>
            <span className="font-semibold text-red-900">{formatMiles(metrics.no_travel_miles)}</span> no travel
          </span>
        ) : null}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <RiskBadge level={worstLevel(metrics)} prefix="Worst:" />
        <span className="inline-flex items-center rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
          Avg risk {metrics.avg_risk != null ? metrics.avg_risk.toFixed(2) : '—'} ({avgRiskLabel(metrics.avg_risk)})
        </span>
        <span className="inline-flex items-center rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
          {deltaMin <= 0 ? 'Fastest route' : `+${formatDuration(deltaMin)} vs fastest`}
        </span>
      </div>
    </button>
  )
}
