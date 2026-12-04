import { AlertTriangle, Info } from 'lucide-react'
import RouteCard from './RouteCard'
import { ROUTE_COLORS } from '../lib/riskColors'

/**
 * Ranked route cards plus the analysis warnings and the
 * "provider returned N routes" note (Section 10 states).
 */
export default function RouteList({ data, selectedId, onSelect }) {
  if (!data) return null
  const routes = [...(data.routes || [])].sort((a, b) => a.rank - b.rank)
  const fastest = routes.reduce(
    (min, route) => (min == null || route.duration_min < min ? route.duration_min : min),
    null,
  )
  const colorByRouteId = {}
  routes.forEach((route, index) => {
    colorByRouteId[route.id] = ROUTE_COLORS[index % ROUTE_COLORS.length]
  })

  return (
    <div className="space-y-3">
      {(data.warnings || []).map((warning) => {
        const danger = warning.toLowerCase().startsWith('do not travel')
        return (
          <div
            key={warning}
            role="alert"
            className={`flex items-start gap-2 rounded-xl border px-3 py-2.5 text-sm ${
              danger
                ? 'border-red-300 bg-red-50 text-red-800'
                : 'border-amber-200 bg-amber-50 text-amber-800'
            }`}
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            <p>{warning}</p>
          </div>
        )
      })}

      {data.routes_returned != null && data.routes_returned < 3 ? (
        <p className="flex items-center gap-1.5 text-xs text-slate-500">
          <Info className="h-3.5 w-3.5" aria-hidden />
          The routing provider returned {data.routes_returned} route
          {data.routes_returned === 1 ? '' : 's'} for this trip.
        </p>
      ) : null}

      {routes.map((route) => (
        <RouteCard
          key={route.id}
          route={route}
          color={colorByRouteId[route.id]}
          selected={route.id === selectedId}
          onSelect={onSelect}
          explanation={data.explanation}
          fastestDurationMin={fastest}
        />
      ))}
    </div>
  )
}
