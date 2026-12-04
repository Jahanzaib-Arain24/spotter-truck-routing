// Single source of risk colours and labels for the whole frontend
// (SPOTTER_BUILD_GUIDE.md, Sections 9-10). Never hardcode a risk colour
// anywhere else.

export const RISK_LEVELS = ['low', 'moderate', 'high', 'severe', 'no_travel']

export const RISK_COLORS = {
  low: '#22c55e',
  moderate: '#eab308',
  high: '#f97316',
  severe: '#ef4444',
  no_travel: '#7f1d1d',
  unknown: '#9ca3af',
}

export const RISK_LABELS = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
  severe: 'Severe',
  no_travel: 'No Travel',
  unknown: 'Unknown',
}

// One-letter codes drawn inside checkpoint markers so risk is never
// conveyed by colour alone (Section 10).
export const RISK_LETTERS = {
  low: 'L',
  moderate: 'M',
  high: 'H',
  severe: 'S',
  no_travel: 'N',
  unknown: '?',
}

// Distinct polyline colours per route (by rank order in the list).
export const ROUTE_COLORS = ['#2563eb', '#7c3aed', '#0d9488']

// leaflet.heat gradient (Section 9).
export const HEAT_GRADIENT = {
  0.2: '#22c55e',
  0.4: '#eab308',
  0.6: '#f97316',
  0.8: '#ef4444',
  1.0: '#7f1d1d',
}
