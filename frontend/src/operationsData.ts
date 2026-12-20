import type { Coordinate, Delivery, Donation, MapData } from './blanket-run-contract/types'

export function validCoordinate(value: unknown): value is Coordinate {
  if (!value || typeof value !== 'object' || !('latitude' in value) || !('longitude' in value)) return false
  const {latitude, longitude} = value
  return typeof latitude === 'number' && Number.isFinite(latitude) && Math.abs(latitude) <= 90 &&
    typeof longitude === 'number' && Number.isFinite(longitude) && Math.abs(longitude) <= 180
}

export function routeSegments(points: unknown) {
  if (!Array.isArray(points)) return []
  const segments: Coordinate[][] = []
  let current: Coordinate[] = []
  for (const point of points) {
    if (validCoordinate(point)) {
      current.push(point)
    } else {
      if (current.length > 1) segments.push(current)
      current = []
    }
  }
  if (current.length > 1) segments.push(current)
  return segments
}

export function projectMap(points: Coordinate[]) {
  let west = Infinity, east = -Infinity, south = Infinity, north = -Infinity
  for (const {latitude, longitude} of points) {
    west = Math.min(west, longitude)
    east = Math.max(east, longitude)
    south = Math.min(south, latitude)
    north = Math.max(north, latitude)
  }
  const midLat = points.length ? (north + south) / 2 : 0
  const midLon = points.length ? (east + west) / 2 : 0
  const correction = Math.max(0.01, Math.cos(midLat * Math.PI / 180))
  const scale = points.length ? Math.min(710 / Math.max(0.001, (east - west) * correction),
    410 / Math.max(0.001, north - south)) : 1
  return ({latitude, longitude}: Coordinate): [number, number] =>
    [400 + (longitude - midLon) * correction * scale, 250 - (latitude - midLat) * scale]
}

// Keep an isolated point from collapsing the default network view. Records
// outside the regional fit stay selectable, and Fit all includes them.
export function regionalPoints(points: Coordinate[]) {
  if (points.length < 8) return points
  function limits(key: keyof Coordinate) {
    const values = points.map(point => point[key]).sort((a, b) => a - b)
    const low = values[Math.floor((values.length - 1) / 4)]
    const high = values[Math.ceil((values.length - 1) * 3 / 4)]
    const padding = Math.max(0.05, 3 * (high - low))
    return [low - padding, high + padding] as const
  }
  const [south, north] = limits('latitude')
  const [west, east] = limits('longitude')
  const region = points.filter(({latitude,longitude}) =>
    latitude >= south && latitude <= north && longitude >= west && longitude <= east)
  return region.length >= points.length * 0.8 ? region : points
}

export function groupMapMarkers<T extends {location: Coordinate}>(
  markers: T[], project: ReturnType<typeof projectMap>, zoom: number,
) {
  const groups: {x: number, y: number, members: T[]}[] = []
  // Coordinates are in the SVG viewBox. Marker hit targets do not grow with zoom.
  const separation = 34 / zoom
  for (const marker of markers) {
    const [x, y] = project(marker.location)
    const group = groups.find(other => Math.hypot(other.x - x, other.y - y) < separation)
    if (group) group.members.push(marker)
    else groups.push({x, y, members: [marker]})
  }
  return groups
}

export const deliveryStatuses = [
  'pending_acceptance', 'reserved', 'en_route_pickup', 'in_transit',
  'handover_pending', 'delivered', 'cancelled', 'expired',
] as const satisfies readonly Delivery['status'][]

export function snapshotCounts(map: MapData) {
  const priorities = {high:0, medium:0, low:0, unscored:0}
  for (const {priority} of map.shelters) {
    priorities[priority.algorithm_version === 'unscored' ? 'unscored' : priority.level]++
  }
  return {
    priorities,
    availableVolunteers: map.volunteers.filter(row => row.status === 'available').length,
  }
}

export function deliveryCounts(rows: Delivery[]) {
  return deliveryStatuses.map(status => ({
    label:status.replaceAll('_',' '), value:rows.filter(row => row.status === status).length,
  }))
}

export function donationCounts(rows: Donation[]) {
  return {registered:rows.length, verified:rows.filter(row => row.status === 'verified').length}
}
