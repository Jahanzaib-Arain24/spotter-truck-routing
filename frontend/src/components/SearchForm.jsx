import { useState } from 'react'
import { Loader2, Search } from 'lucide-react'
import PlaceAutocomplete from './PlaceAutocomplete'
import { defaultDepartureValue } from '../lib/format'

const LOAD_PRESETS = [10000, 30000, 42000, 80000]
const INTERVALS = [10, 25, 50]

/**
 * Trip input form (Section 10): origin/destination autocomplete,
 * departure time, load weight with preset chips, checkpoint interval
 * segmented control, inline validation mirroring the API rules
 * (Section 8).
 */
export default function SearchForm({ onSubmit, loading }) {
  const [origin, setOrigin] = useState(null)
  const [destination, setDestination] = useState(null)
  const [departure, setDeparture] = useState(defaultDepartureValue)
  const [load, setLoad] = useState('42000')
  const [interval, setIntervalMiles] = useState(25)
  const [errors, setErrors] = useState({})

  function validate() {
    const next = {}
    if (!origin) next.origin = 'Choose an origin from the suggestions.'
    if (!destination) next.destination = 'Choose a destination from the suggestions.'
    if (origin && destination && origin.lat === destination.lat && origin.lng === destination.lng) {
      next.destination = 'Origin and destination must be different.'
    }
    if (!departure) {
      next.departure = 'Pick a departure date and time.'
    } else {
      const when = new Date(departure)
      if (when.getTime() < Date.now() - 60 * 60 * 1000) {
        next.departure = 'Departure is more than 1 hour in the past.'
      } else if (when.getTime() > Date.now() + 7 * 24 * 60 * 60 * 1000) {
        next.departure = 'Departure is beyond the 7-day forecast horizon.'
      }
    }
    const loadValue = Number(load)
    if (load === '' || !Number.isFinite(loadValue) || loadValue < 0 || loadValue > 80000) {
      next.load = 'Load must be between 0 and 80,000 lb.'
    }
    setErrors(next)
    return Object.keys(next).length === 0
  }

  function handleSubmit(event) {
    event.preventDefault()
    if (!validate()) return
    onSubmit({
      origin,
      destination,
      departure_time: new Date(departure).toISOString(),
      load_lb: Math.round(Number(load)),
      interval_miles: interval,
    })
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-4">
      <PlaceAutocomplete
        label="Origin"
        placeholder="e.g. Chicago, IL"
        value={origin}
        onChange={setOrigin}
        error={errors.origin}
      />
      <PlaceAutocomplete
        label="Destination"
        placeholder="e.g. Denver, CO"
        value={destination}
        onChange={setDestination}
        error={errors.destination}
      />

      <div>
        <label htmlFor="departure" className="mb-1 block text-xs font-semibold text-slate-600">
          Departure date &amp; time
        </label>
        <input
          id="departure"
          type="datetime-local"
          value={departure}
          onChange={(e) => setDeparture(e.target.value)}
          aria-invalid={Boolean(errors.departure)}
          className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200"
        />
        {errors.departure ? <p className="mt-1 text-xs text-red-600">{errors.departure}</p> : null}
      </div>

      <div>
        <label htmlFor="load" className="mb-1 block text-xs font-semibold text-slate-600">
          Load weight (lb)
        </label>
        <input
          id="load"
          type="number"
          min="0"
          max="80000"
          step="1000"
          value={load}
          onChange={(e) => setLoad(e.target.value)}
          aria-invalid={Boolean(errors.load)}
          className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200"
        />
        <div className="mt-2 flex flex-wrap gap-1.5">
          {LOAD_PRESETS.map((preset) => (
            <button
              key={preset}
              type="button"
              onClick={() => setLoad(String(preset))}
              className={`rounded-full px-2.5 py-1 text-xs font-medium focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
                Number(load) === preset
                  ? 'bg-blue-600 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {preset / 1000}k
            </button>
          ))}
        </div>
        {errors.load ? <p className="mt-1 text-xs text-red-600">{errors.load}</p> : null}
      </div>

      <div>
        <span className="mb-1 block text-xs font-semibold text-slate-600">
          Weather checkpoints every
        </span>
        <div className="flex overflow-hidden rounded-xl border border-slate-300" role="group" aria-label="Checkpoint interval in miles">
          {INTERVALS.map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => setIntervalMiles(value)}
              aria-pressed={interval === value}
              className={`flex-1 py-2 text-sm font-medium focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-500 ${
                interval === value ? 'bg-blue-600 text-white' : 'bg-white text-slate-600 hover:bg-slate-50'
              }`}
            >
              {value} mi
            </button>
          ))}
        </div>
      </div>

      <button
        type="submit"
        disabled={loading}
        className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-blue-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
      >
        {loading ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> Finding safest route…
          </>
        ) : (
          <>
            <Search className="h-4 w-4" aria-hidden /> Find safest route
          </>
        )}
      </button>
    </form>
  )
}
