import type { Centre, Delivery, Donation, MapData, Shelter, ShelterRequest, Volunteer } from './blanket-run-contract/types'

export type DirectoryItem = Centre | Shelter | Volunteer
type Entity = DirectoryItem | Donation | ShelterRequest | Delivery

// A delivery, request or donation also carries foreign keys. Prefer its own ID.
export function recordId(item: Entity) {
  if ('delivery_id' in item) return item.delivery_id
  if ('request_id' in item) return item.request_id
  if ('donation_id' in item) return item.donation_id
  if ('centre_id' in item) return item.centre_id
  if ('shelter_id' in item) return item.shelter_id
  return item.volunteer_id
}

export function indexDirectory(items: DirectoryItem[]) {
  const counts = new Map<string,number>()
  const entries = items.map(item => {
    counts.set(item.status, (counts.get(item.status) ?? 0) + 1)
    const fields = 'address' in item
      ? [item.address, item.contact_name]
      : [item.vehicle_type, item.verification_status, item.active_delivery_id]
    const text = [item.name, recordId(item), item.contact_number, ...fields].join(' ').toLowerCase()
    return {item, text}
  })
  return {entries, counts}
}

export function matchDirectory(index: ReturnType<typeof indexDirectory>, query: string, status: string) {
  const term = query.trim().toLowerCase()
  return index.entries.filter(({item,text}) => {
    if (status && item.status !== status) return false
    const label = item.status.replaceAll('_',' ')
    return text.includes(term) || label.startsWith(term) || item.status.startsWith(term)
  }).map(({item}) => item)
}

// A page bounds rendering only. Search, filtering and totals always use the full response.
export function recordWindow<T extends Entity>(items: T[], size: number, target: number, selected?: string) {
  const pages = Math.ceil(items.length / size)
  const found = selected === undefined ? -1 : items.findIndex(item => recordId(item) === selected)
  const page = found >= 0 ? Math.floor(found / size) : Math.max(0, Math.min(target, pages - 1))
  const start = page * size
  return {page, pages, start, visible: items.slice(start, start + size)}
}

// Derive a complete marker set from the authorized /map snapshot only.
// Replacing this set removes deleted records and prevents stale positions.
export function mapMarkers(data: MapData) {
  function marker<K extends 'centre' | 'shelter' | 'volunteer' | 'delivery'>(kind: K, item: DirectoryItem | Delivery) {
    const id = recordId(item)
    return {
      key: kind + ':' + id, kind, id, status: item.status,
      location: 'position' in item ? item.position : item.location,
      ...('tracking_mode' in item ? {tracking_mode: item.tracking_mode} : {name: item.name})
    }
  }
  return [
    ...data.centres.map(c => marker('centre',c)),
    ...data.shelters.map(s => marker('shelter',s)),
    ...data.volunteers.map(v => marker('volunteer',v)),
    ...data.deliveries.map(d => marker('delivery',d)),
  ]
}

// No database names, personal characteristics or array positions enter this art seed.
export function illustrationSeed(id: string) {
  let seed = 2166136261
  for (let i=0; i<id.length; i++) seed = Math.imul(seed ^ id.charCodeAt(i),16777619)
  seed = Math.imul(seed ^ (seed >>> 16), 0x7feb352d)
  return (seed ^ (seed >>> 15)) >>> 0
}
