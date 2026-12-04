import { RISK_COLORS, RISK_LABELS, RISK_LEVELS } from '../lib/riskColors'

/** Risk colour legend for the map (Section 9/10). */
export default function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-slate-600">
      <span className="font-semibold text-slate-700">Risk:</span>
      {RISK_LEVELS.map((level) => (
        <span key={level} className="inline-flex items-center gap-1">
          <span
            className="inline-block h-2.5 w-2.5 rounded-full"
            style={{ backgroundColor: RISK_COLORS[level] }}
          />
          {RISK_LABELS[level]}
        </span>
      ))}
    </div>
  )
}
