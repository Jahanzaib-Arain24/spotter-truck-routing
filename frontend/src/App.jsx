import { useEffect, useRef, useState } from 'react'
import { Flame, Route as RouteIcon } from 'lucide-react'
import SearchForm from './components/SearchForm'
import RouteList from './components/RouteList'
import ErrorBanner from './components/ErrorBanner'
import MapView from './components/MapView'
import TimeSlider from './components/TimeSlider'
import Legend from './components/Legend'
import { HeatmapSkeleton, RouteListSkeleton } from './components/Skeletons'
import { useAnalyze } from './hooks/useAnalyze'
import { useHeatmap } from './hooks/useHeatmap'

/**
 * App shell (Section 10 layout): left sidebar (~380px) with the search
 * form on top and results below; full-height map on the right with the
 * heatmap controls docked at its bottom. On mobile the map sits on top
 * and the sidebar becomes a scrollable sheet below it.
 */
export default function App() {
  const analysis = useAnalyze()
  const heatmap = useHeatmap()
  const [selectedId, setSelectedId] = useState(null)
  const [hourIndex, setHourIndex] = useState(0)
  const [heatmapVisible, setHeatmapVisible] = useState(true)
  const payloadRef = useRef(null)

  function handleSubmit(payload) {
    payloadRef.current = payload
    setHourIndex(0)
    setHeatmapVisible(true)
    setSelectedId(null)
    analysis.analyze(payload)
  }

  // When a fresh analysis lands: select the recommended route and load
  // the heatmap grid lazily so the routes render first (Section 9).
  useEffect(() => {
    if (!analysis.data) return
    setSelectedId(analysis.data.recommended_route_id)
    if (payloadRef.current) {
      heatmap.load(analysis.data.routes, payloadRef.current.load_lb)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [analysis.data])

  const showHeatmapPanel = analysis.status === 'success' && analysis.data

  return (
    <div className="flex h-full flex-col bg-slate-50 lg:flex-row">
      <main className="relative order-1 h-[42vh] shrink-0 lg:order-2 lg:h-full lg:flex-1">
        <MapView
          routes={analysis.data?.routes}
          selectedId={selectedId}
          onSelectRoute={setSelectedId}
          heatmapData={heatmap.data}
          heatmapVisible={heatmapVisible && heatmap.status === 'success'}
          hourIndex={hourIndex}
        />
        {showHeatmapPanel ? (
          <div className="absolute inset-x-3 bottom-3 z-[1000] space-y-2 rounded-2xl border border-slate-200 bg-white/95 p-3 shadow-lg backdrop-blur">
            {heatmap.status === 'loading' ? <HeatmapSkeleton /> : null}
            {heatmap.status === 'error' ? (
              <div className="flex items-center justify-between gap-2 text-sm text-red-700">
                <span>Heatmap failed to load: {heatmap.error}</span>
                <button
                  type="button"
                  onClick={heatmap.retry}
                  className="shrink-0 rounded-lg bg-red-600 px-2 py-1 text-xs font-semibold text-white hover:bg-red-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-500"
                >
                  Retry
                </button>
              </div>
            ) : null}
            {heatmap.status === 'success' && heatmap.data ? (
              <>
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-700">
                    <Flame className="h-4 w-4 text-orange-500" aria-hidden />
                    Weather heatmap
                  </span>
                  <button
                    type="button"
                    onClick={() => setHeatmapVisible((v) => !v)}
                    aria-pressed={heatmapVisible}
                    className={`rounded-full px-2.5 py-1 text-xs font-medium focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
                      heatmapVisible ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    {heatmapVisible ? 'On' : 'Off'}
                  </button>
                </div>
                {heatmapVisible ? (
                  <>
                    <TimeSlider
                      hour={hourIndex}
                      onChange={setHourIndex}
                      startTime={heatmap.data.start_time}
                    />
                    <Legend />
                  </>
                ) : null}
              </>
            ) : null}
          </div>
        ) : null}
      </main>

      <aside className="order-2 min-h-0 flex-1 overflow-y-auto border-t border-slate-200 bg-white lg:order-1 lg:h-full lg:w-[380px] lg:flex-none lg:border-r lg:border-t-0">
        <div className="p-4 pb-0">
          <header className="mb-4 flex items-center gap-2">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600 text-white">
              <RouteIcon className="h-5 w-5" aria-hidden />
            </span>
            <div>
              <h1 className="text-base font-bold leading-tight text-slate-800">
                Weather-Aware Truck Routing
              </h1>
              <p className="text-xs text-slate-500">
                Pick the safest route for your load and departure time.
              </p>
            </div>
          </header>
          <SearchForm onSubmit={handleSubmit} loading={analysis.status === 'loading'} />
        </div>

        <div className="p-4">
          {analysis.status === 'error' ? (
            <div className="mb-3">
              <ErrorBanner message={analysis.error} onRetry={analysis.retry} />
            </div>
          ) : null}
          {analysis.status === 'loading' ? <RouteListSkeleton /> : null}
          {analysis.status === 'idle' ? (
            <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 px-4 py-8 text-center">
              <RouteIcon className="mx-auto h-8 w-8 text-slate-300" aria-hidden />
              <p className="mt-2 text-sm font-medium text-slate-600">No trip analysed yet</p>
              <p className="mt-1 text-xs text-slate-500">
                Enter an origin, destination, departure time and load, then
                choose “Find safest route” to compare up to 3 routes with
                weather risk at every checkpoint.
              </p>
            </div>
          ) : null}
          {analysis.data && analysis.status !== 'loading' ? (
            <RouteList data={analysis.data} selectedId={selectedId} onSelect={setSelectedId} />
          ) : null}
        </div>
      </aside>
    </div>
  )
}
