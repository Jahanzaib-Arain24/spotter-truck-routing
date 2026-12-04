import { useEffect, useRef } from 'react'
import { useMap } from 'react-leaflet'
import { HeatLayer } from 'leaflet.heat'
import { HEAT_GRADIENT } from '../lib/riskColors'

/**
 * Corridor weather heat layer (Section 9). The full 49-hour grid is
 * already in memory; moving the slider only swaps the intensity array
 * via setLatLngs() inside requestAnimationFrame - no refetch, no
 * remount, so the slider stays smooth.
 */
export default function HeatmapLayer({ data, hourIndex, visible }) {
  const map = useMap()
  const layerRef = useRef(null)
  const frameRef = useRef(0)

  useEffect(() => {
    if (!data || !visible) return undefined
    const layer = new HeatLayer([], {
      radius: 30,
      blur: 25,
      max: 1,
      minOpacity: 0.25,
      gradient: HEAT_GRADIENT,
    })
    layerRef.current = layer
    layer.addTo(map)
    return () => {
      map.removeLayer(layer)
      layerRef.current = null
    }
  }, [map, data, visible])

  useEffect(() => {
    const layer = layerRef.current
    if (!layer || !data || !visible) return
    cancelAnimationFrame(frameRef.current)
    frameRef.current = requestAnimationFrame(() => {
      layer.setLatLngs(
        data.points.map((point) => [
          point.lat,
          point.lng,
          point.intensity[hourIndex] ?? 0,
        ]),
      )
    })
  }, [data, hourIndex, visible])

  useEffect(() => () => cancelAnimationFrame(frameRef.current), [])

  return null
}
