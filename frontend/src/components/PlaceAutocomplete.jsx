import { useEffect, useRef, useState } from 'react'
import { MapPin } from 'lucide-react'
import { geocode } from '../api/client'

/**
 * Place search box backed by GET /api/geocode/ (US only, A9).
 * Typing is debounced by 300 ms (Section 10); selecting a result calls
 * onChange({label, lat, lng}), typing again clears the selection.
 */
export default function PlaceAutocomplete({ label, placeholder, value, onChange, error }) {
  const [query, setQuery] = useState(value?.label || '')
  const [results, setResults] = useState([])
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [highlight, setHighlight] = useState(-1)
  const timerRef = useRef(null)
  const abortRef = useRef(null)
  const boxRef = useRef(null)

  useEffect(() => () => {
    clearTimeout(timerRef.current)
    abortRef.current?.abort()
  }, [])

  useEffect(() => {
    function onClickOutside(event) {
      if (boxRef.current && !boxRef.current.contains(event.target)) setOpen(false)
    }
    document.addEventListener('mousedown', onClickOutside)
    return () => document.removeEventListener('mousedown', onClickOutside)
  }, [])

  function handleInput(event) {
    const text = event.target.value
    setQuery(text)
    onChange(null) // free text is not a place until a result is picked
    setHighlight(-1)
    clearTimeout(timerRef.current)
    if (text.trim().length < 2) {
      setResults([])
      setOpen(false)
      return
    }
    timerRef.current = setTimeout(async () => {
      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller
      setLoading(true)
      try {
        const found = await geocode(text.trim(), controller.signal)
        setResults(found)
        setOpen(true)
      } catch (err) {
        if (err.name !== 'AbortError') {
          setResults([])
          setOpen(true)
        }
      } finally {
        setLoading(false)
      }
    }, 300)
  }

  function select(place) {
    setQuery(place.label)
    setOpen(false)
    onChange({ label: place.label, lat: place.lat, lng: place.lng })
  }

  function handleKeyDown(event) {
    if (!open || results.length === 0) return
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setHighlight((h) => Math.min(h + 1, results.length - 1))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setHighlight((h) => Math.max(h - 1, 0))
    } else if (event.key === 'Enter' && highlight >= 0) {
      event.preventDefault()
      select(results[highlight])
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  const inputId = `place-${label.replace(/\s+/g, '-').toLowerCase()}`
  return (
    <div ref={boxRef} className="relative">
      <label htmlFor={inputId} className="mb-1 block text-xs font-semibold text-slate-600">
        {label}
      </label>
      <div className="relative">
        <MapPin className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" aria-hidden />
        <input
          id={inputId}
          type="text"
          value={query}
          onChange={handleInput}
          onKeyDown={handleKeyDown}
          onFocus={() => results.length > 0 && setOpen(true)}
          placeholder={placeholder}
          autoComplete="off"
          aria-invalid={Boolean(error)}
          className="w-full rounded-xl border border-slate-300 bg-white py-2 pl-9 pr-8 text-sm text-slate-800 placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200"
        />
        {loading ? (
          <span className="absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 animate-spin rounded-full border-2 border-slate-300 border-t-slate-600" />
        ) : null}
      </div>
      {error ? <p className="mt-1 text-xs text-red-600">{error}</p> : null}
      {open ? (
        <ul className="absolute z-20 mt-1 max-h-56 w-full overflow-auto rounded-xl border border-slate-200 bg-white py-1 shadow-lg" role="listbox">
          {results.length === 0 ? (
            <li className="px-3 py-2 text-sm text-slate-500">No matching places found.</li>
          ) : (
            results.map((place, index) => (
              <li key={`${place.label}-${place.lat}-${place.lng}`}>
                <button
                  type="button"
                  onClick={() => select(place)}
                  onMouseEnter={() => setHighlight(index)}
                  className={`block w-full px-3 py-2 text-left text-sm text-slate-700 ${
                    index === highlight ? 'bg-blue-50' : ''
                  }`}
                  role="option"
                  aria-selected={index === highlight}
                >
                  {place.label}
                </button>
              </li>
            ))
          )}
        </ul>
      ) : null}
    </div>
  )
}
