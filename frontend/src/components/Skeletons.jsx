/** Pulsing placeholder cards while /api/analyze/ is in flight. */
export function RouteListSkeleton() {
  return (
    <div className="space-y-3" aria-label="Loading routes">
      {[0, 1, 2].map((i) => (
        <div key={i} className="animate-pulse rounded-2xl border border-slate-200 bg-white p-4">
          <div className="h-4 w-2/3 rounded bg-slate-200" />
          <div className="mt-3 h-3 w-1/2 rounded bg-slate-200" />
          <div className="mt-2 h-3 w-3/4 rounded bg-slate-200" />
          <div className="mt-3 flex gap-2">
            <div className="h-5 w-16 rounded-full bg-slate-200" />
            <div className="h-5 w-16 rounded-full bg-slate-200" />
          </div>
        </div>
      ))}
    </div>
  )
}

/** Small inline placeholder shown while the heatmap grid loads. */
export function HeatmapSkeleton() {
  return (
    <div className="flex items-center gap-2 text-sm text-slate-600" aria-label="Loading heatmap">
      <span className="h-3 w-3 animate-spin rounded-full border-2 border-slate-300 border-t-slate-600" />
      Loading weather heatmap…
    </div>
  )
}
