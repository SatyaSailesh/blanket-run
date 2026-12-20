import type { operations } from './blanket-run-contract/operations.ts'

// Scope of the read-only client. Details with path parameters are separate.
type Get = {
  [K in keyof typeof operations]: typeof operations[K]['method'] extends 'GET' ? K : never
}[keyof typeof operations]

export const reads = [
  'health', 'dashboard', 'listCentres', 'listShelters', 'listVolunteers',
  'listDonations', 'listRequests', 'listPriorities', 'listDeliveries', 'getMap'
] as const satisfies readonly Get[]

export type DemoRead = typeof reads[number]
export type Read = DemoRead | 'listApplications' | 'analytics'
