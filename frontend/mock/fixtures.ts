// Node-only adapter. The shared admin exports never become browser modules.
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import type { Dashboard, MapData, Operations, ShelterRequest } from '../src/blanket-run-contract/types.ts'
import type { DemoRead as Read } from '../src/reads.ts'

type Responses = { [K in Read]: Operations[K]['response'] }
type Fixture = Exclude<Read, 'health' | 'getMap'>
const filenames = {
  dashboard: 'dashboard.json',
  listCentres: 'centres.json',
  listShelters: 'shelters.json',
  listVolunteers: 'volunteers.json',
  listDonations: 'donations.json',
  listRequests: 'requests.json',
  listDeliveries: 'deliveries.json',
} satisfies Record<Exclude<Fixture, 'listPriorities'>, string>

// Same status groups and units as the backend's build_dashboard. Outstanding
// shelter demand need not equal the quantity covered by open requests.
export function dashboardFor({centres, shelters, volunteers, deliveries}: MapData,
  requests: ShelterRequest[], mode: Dashboard['data_mode']): Dashboard {
  let inTransit = 0, delivered = 0, active = 0, emergencies = 0
  for (const delivery of deliveries) {
    const {status} = delivery
    const carrying = status === 'in_transit' || status === 'handover_pending'
    if (carrying) inTransit += delivery.quantity
    if (status === 'delivered') delivered += delivery.received_quantity
    if (status === 'handover_pending') emergencies++
    if (carrying || status === 'pending_acceptance' || status === 'reserved' || status === 'en_route_pickup') active++
  }
  return {
    centres: centres.length, shelters: shelters.length, volunteers: volunteers.length,
    available_blankets: centres.reduce((n,c) => n + c.available_blankets, 0),
    reserved_blankets: centres.reduce((n,c) => n + c.reserved_blankets, 0),
    in_transit_blankets: inTransit, delivered_blankets: delivered,
    active_deliveries: active, emergency_requests: emergencies,
    pending_requests: requests.filter(r => r.status === 'pending_allocation' || r.status === 'partially_allocated').length,
    unmet_demand: shelters.reduce((n,s) => n + s.unallocated_demand, 0),
    data_mode: mode,
  }
}

export async function readDemo<K extends Read>(key: K, empty = false, root = process.cwd()): Promise<Responses[K]> {
  // Only read allowlisted API exports, never paths supplied by a browser.
  async function fixture<T extends keyof typeof filenames>(operation: T): Promise<Responses[T]> {
    const path = resolve(root, '../datasets', filenames[operation])
    const value = JSON.parse(await readFile(path, 'utf8'))
    if (operation === 'dashboard') {
      if (value?.data_mode !== 'synthetic') throw new Error('Expected the shared synthetic dashboard.')
    } else {
      if (!Array.isArray(value)) throw new Error('Expected a shared fixture list.')
      if (empty) value.length = 0
    }
    return value
  }

  async function snapshot(): Promise<MapData> {
    const [centres, shelters, volunteers, deliveries] = await Promise.all([
      fixture('listCentres'), fixture('listShelters'), fixture('listVolunteers'), fixture('listDeliveries'),
    ])
    return {centres, shelters, volunteers, deliveries}
  }
  async function map(): Promise<MapData> {
    const data = await snapshot()
    return {...data, deliveries:data.deliveries.filter(d =>
      ['pending_acceptance', 'reserved', 'en_route_pickup', 'in_transit', 'handover_pending'].includes(d.status))}
  }

  async function dashboard() {
    const [data, requests, exported] = await Promise.all([snapshot(), fixture('listRequests'), fixture('dashboard')])
    return dashboardFor(data, requests, exported.data_mode)
  }

  async function priorities() {
    const [shelters, requests] = await Promise.all([fixture('listShelters'), fixture('listRequests')])
    // Public exports omit private urgency inputs. Keep seed scores and apply the
    // backend queue eligibility instead of manufacturing a fresh ranking.
    const open = new Set(requests.filter(r => r.remaining_quantity > 0 &&
      ['pending_allocation', 'partially_allocated'].includes(r.status)).map(r => r.shelter_id))
    return shelters.filter(s => s.status === 'active' && s.unallocated_demand > 0 && open.has(s.shelter_id))
      .sort((a,b) => b.priority.score - a.priority.score)
  }

  async function health(): Promise<Responses['health']> {
    // Health isn't an entity fixture. Use the frozen OpenAPI info.version.
    const yaml = await readFile(resolve(root, '../docs/openapi.yaml'), 'utf8')
    const version = yaml.match(/^ {2}version: ([\d.]+)\s*$/m)?.[1]
    if (!version) throw new Error('Missing API contract version.')
    return {status:'ok', contract_version:version}
  }

  const readers: { [P in Read]: () => Promise<Responses[P]> } = {
    health, dashboard, getMap:map,
    listCentres: () => fixture('listCentres'),
    listShelters: () => fixture('listShelters'),
    listVolunteers: () => fixture('listVolunteers'),
    listDonations: () => fixture('listDonations'),
    listPriorities: priorities,
    listRequests: () => fixture('listRequests'),
    listDeliveries: () => fixture('listDeliveries'),
  }
  return readers[key]()
}
