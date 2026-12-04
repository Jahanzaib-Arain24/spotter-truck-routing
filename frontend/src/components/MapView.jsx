import { useEffect, useMemo } from 'react'
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from 'react-leaflet'
import L from 'leaflet'
import CheckpointMarker from './CheckpointMarker'
import HeatmapLayer from './HeatmapLayer'
import { ROUTE_COLORS } from '../lib/riskColors'

// Cap rendered checkpoint markers so 10-mile intervals on cross-country
// routes stay smooth (Section 12, Phase 7).
const MAX_MARKERS = 120

function pinIcon(letter, background) {
  return L.divIcon({
    className: 'place-pin',
    html:
      `<span style="display:flex;align-items:center;justify-content:center;` +
      `width:24px;height:24px;border-radius:9999px;border:2px solid #fff;` +
      `box-shadow:0 1px 4px rgba(0,0,0,.45);color:#fff;font-size:12px;` +
      `font-weight:700;background:${background}">${letter}</span>`,
    iconSize: [24, 24],
    iconAnchor: [12, 12],
  })
}

const ORIGIN_ICON = pinIcon('A', '#2563eb')
const DESTINATION_ICON = pinIcon('B', '#0f172a')

/** Fit the map to all route geometries whenever a new result arrives. */
function FitBounds({ routes }) {
  const map = useMap()
  const key = routes?.map((route) => route.id).join(',') || ''
  useEffect(() => {
    if (!routes?.length) return
    const points = routes.flatMap((route) =>
      route.geometry.coordinates.map(([lng, lat]) => [lat, lng]),
    )
    if (points.length > 1) {
      map.fitBounds(L.latLngBounds(points), { padding: [30, 30] })
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, key])
  return null
}

function capCheckpoints(checkpoints) {
  if (checkpoints.length <= MAX_MARKERS) return checkpoints
  const step = checkpoints.length / MAX_MARKERS
  return Array.from({ length: MAX_MARKERS }, (_, i) => checkpoints[Math.floor(i * step)])
}

/**
 * Leaflet map (Sections 9-10): every route in its own colour, the
 * recommended route thicker, the selected route highlighted with the
 * others dimmed, origin/destination pins, risk checkpoint markers for
 * the selected route, and the corridor heat layer underneath.
 */
export default function MapView({
  routes,
  selectedId,
  onSelectRoute,
  heatmapData,
  heatmapVisible,
  hourIndex,
}) {
  const orderedRoutes = useMemo(() => {
    if (!routes?.length) return []
    const colorById = {}
    ;[...routes]
      .sort((a, b) => a.rank - b.rank)
      .forEach((route, index) => {
        colorById[route.id] = ROUTE_COLORS[index % ROUTE_COLORS.length]
      })
    // Draw order: plain routes first, recommended next, selected last
    // (on top). Later SVG siblings render above earlier ones. Polyline
    // positions are converted once here so re-renders (e.g. moving the
    // heatmap slider) never rebuild thousands of [lat, lng] pairs.
    return [...routes]
      .sort((a, b) => {
        const score = (route) =>
          (route.id === selectedId ? 2 : 0) + (route.recommended ? 1 : 0)
        return score(a) - score(b)
      })
      .map((route) => ({
        route,
        color: colorById[route.id],
        positions: route.geometry.coordinates.map(([lng, lat]) => [lat, lng]),
      }))
  }, [routes, selectedId])

  const activeRoute = useMemo(() => {
    if (!routes?.length) return null
    return (
      routes.find((route) => route.id === selectedId) ||
      routes.find((route) => route.recommended) ||
      routes[0]
    )
  }, [routes, selectedId])

  const markers = useMemo(
    () => (activeRoute ? capCheckpoints(activeRoute.checkpoints || []) : []),
    [activeRoute],
  )

  const endpoints = useMemo(() => {
    const coords = routes?.[0]?.geometry?.coordinates
    if (!coords?.length) return null
    const first = coords[0]
    const last = coords[coords.length - 1]
    return { origin: [first[1], first[0]], destination: [last[1], last[0]] }
  }, [routes])

  return (
    <MapContainer center={[39.8, -98.5]} zoom={4} className="h-full w-full" style={{ height: '100%', width: '100%' }}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <FitBounds routes={routes} />
      <HeatmapLayer data={heatmapData} hourIndex={hourIndex} visible={heatmapVisible} />
      {orderedRoutes.map(({ route, color, positions }) => {
        const isSelected = route.id === selectedId
        const dimmed = selectedId != null && !isSelected
        return (
          <Polyline
            key={route.id}
            positions={positions}
            pathOptions={{
              color,
              weight: (route.recommended ? 6 : 4) + (isSelected ? 1 : 0),
              opacity: dimmed ? 0.3 : 0.9,
            }}
            eventHandlers={{ click: () => onSelectRoute(route.id) }}
          />
        )
      })}
      {endpoints ? (
        <>
          <Marker position={endpoints.origin} icon={ORIGIN_ICON}>
            <Popup>Origin</Popup>
          </Marker>
          <Marker position={endpoints.destination} icon={DESTINATION_ICON}>
            <Popup>Destination</Popup>
          </Marker>
        </>
      ) : null}
      {markers.map((checkpoint) => (
        <CheckpointMarker
          key={`${activeRoute.id}-${checkpoint.mile}`}
          checkpoint={checkpoint}
        />
      ))}
    </MapContainer>
  )
}
