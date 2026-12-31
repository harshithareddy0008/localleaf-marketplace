import {
  divIcon,
  latLng,
  latLngBounds,
  type LatLngTuple,
  type Map as LeafletMap,
  type Marker as LeafletMarker,
} from 'leaflet'
import { type RefObject, useEffect, useRef } from 'react'
import { Circle, MapContainer, Marker, Popup, TileLayer, useMap } from 'react-leaflet'
import { businessName, formatDistance, hasValidPosition, safeUrl } from '@/lib/format'
import type { Business } from '@/types/api'

const TILE_URL =
  import.meta.env.VITE_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const ATTRIBUTION =
  '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors'

const WORLD: LatLngTuple = [20, 10]

function pin(size: number, fill: string) {
  return divIcon({
    className: 'map-pin',
    iconSize: [size, size * 1.25],
    iconAnchor: [size / 2, size * 1.25],
    popupAnchor: [0, -size * 1.1],
    html: `<svg viewBox="0 0 24 30" aria-hidden="true"><path d="M12 1C5.900 1 1 5.900 1 12c0 7.500 11 17 11 17s11-9.500 11-17C23 5.900 18.100 1 12 1Z" fill="${fill}" stroke="#fff" stroke-width="2"/><circle cx="12" cy="12" r="4" fill="#fff"/></svg>`,
  })
}

const PIN = pin(26, '#15803D')
const SELECTED_PIN = pin(38, '#14532D')
const ORIGIN = divIcon({ className: 'map-origin', iconSize: [18, 18] })

export interface MapFocus {
  id: string
  /** Changes on every request, so the same business can be focused again. */
  request: number
}

interface Props {
  center: { latitude: number; longitude: number } | null
  centerLabel: string
  radius: number
  businesses: Business[]
  /** Identifies the search shown. The map fits its results when this changes. */
  searchKey: string
  selectedId: string | null
  focus: MapFocus | null
  onSelect: (id: string) => void
}

export default function BusinessMap(props: Props) {
  const { center, businesses, selectedId, onSelect } = props
  const markers = useRef(new Map<string, LeafletMarker>())
  const origin: LatLngTuple | null =
    center && hasValidPosition(center) ? [center.latitude, center.longitude] : null
  const places = businesses.filter(hasValidPosition)

  return (
    <section aria-label="Map of results" className="isolate h-full w-full">
      <MapContainer center={origin ?? WORLD} zoom={origin ? 14 : 2} minZoom={2} worldCopyJump>
        <TileLayer url={TILE_URL} attribution={ATTRIBUTION} maxZoom={19} />
        {origin && (
          <>
            <Circle
              center={origin}
              radius={props.radius}
              interactive={false}
              pathOptions={{ color: '#15803D', weight: 1.5, fillOpacity: 0.06 }}
            />
            <Marker
              position={origin}
              icon={ORIGIN}
              title={props.centerLabel}
              keyboard={false}
              interactive={false}
            />
          </>
        )}
        {/* The result cards offer the same actions to keyboard users. */}
        {places.map((business) => {
          const isSelected = business.id === selectedId
          return (
            <Marker
              key={business.id}
              ref={(marker) => {
                if (marker) markers.current.set(business.id, marker)
                else markers.current.delete(business.id)
              }}
              position={[business.latitude, business.longitude]}
              icon={isSelected ? SELECTED_PIN : PIN}
              zIndexOffset={isSelected ? 1000 : 0}
              title={businessName(business)}
              keyboard={false}
              eventHandlers={{ click: () => onSelect(business.id) }}
            >
              <Popup maxWidth={260} autoPanPadding={[24, 24]}>
                <PopupBody business={business} />
              </Popup>
            </Marker>
          )
        })}
        {/* Last, so that markers are on the map before one is focused. */}
        <Viewport {...props} origin={origin} places={places} markers={markers} />
      </MapContainer>
    </section>
  )
}

function PopupBody({ business }: { business: Business }) {
  const directions = safeUrl(business.directions_url)
  const source = safeUrl(business.map_url)
  return (
    <div className="space-y-1">
      <strong className="block pr-4 text-sm leading-snug">{businessName(business)}</strong>
      <span className="block text-[13px] text-muted">
        {business.category.label} · {formatDistance(business.distance_m)} in a straight line
      </span>
      {business.address && <span className="block text-[13px]">{business.address}</span>}
      <span className="flex gap-4 pt-1 text-[13px] font-semibold">
        {directions && (
          <a href={directions} target="_blank" rel="noopener noreferrer">
            Directions
          </a>
        )}
        {source && (
          <a href={source} target="_blank" rel="noopener noreferrer">
            Original listing
          </a>
        )}
      </span>
    </div>
  )
}

interface ViewportProps extends Props {
  origin: LatLngTuple | null
  places: Business[]
  markers: RefObject<Map<string, LeafletMarker>>
}

/** Moves the map when the search or the focused business changes, and never on its own. */
function Viewport({ origin, places, markers, radius, searchKey, focus }: ViewportProps) {
  const map = useMap()
  const fitted = useRef<{ map: LeafletMap; searchKey: string } | null>(null)

  useEffect(() => {
    const observer = new ResizeObserver(() => map.invalidateSize({ pan: false }))
    observer.observe(map.getContainer())
    return () => observer.disconnect()
  }, [map])

  useEffect(() => {
    // Filtering or sorting the same results must not move the map.
    if (fitted.current?.map === map && fitted.current.searchKey === searchKey) return
    fitted.current = { map, searchKey }
    if (!origin) {
      map.setView(WORLD, 2, { animate: false })
      return
    }
    const bounds = places.length
      ? latLngBounds([
          origin,
          ...places.map((place): LatLngTuple => [place.latitude, place.longitude]),
        ])
      : latLng(origin).toBounds(radius * 2)
    map.fitBounds(bounds, { padding: [36, 36], maxZoom: 16, animate: false })
  }, [map, origin, places, radius, searchKey])

  useEffect(() => {
    const marker = focus && markers.current.get(focus.id)
    if (!marker) return
    map.setView(marker.getLatLng(), Math.max(map.getZoom(), 16), { animate: false })
    marker.openPopup()
  }, [map, markers, focus])

  return null
}
