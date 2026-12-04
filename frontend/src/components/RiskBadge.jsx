import { RISK_COLORS, RISK_LABELS } from '../lib/riskColors'

/** Small pill showing a risk level, coloured from riskColors.js. */
export default function RiskBadge({ level, prefix }) {
  const color = RISK_COLORS[level] || RISK_COLORS.unknown
  const label = RISK_LABELS[level] || 'Unknown'
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold text-white"
      style={{ backgroundColor: color }}
    >
      {prefix ? <span className="font-normal opacity-90">{prefix}</span> : null}
      {label}
    </span>
  )
}
