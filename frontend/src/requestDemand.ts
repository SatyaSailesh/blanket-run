import type { Shelter, ShelterRequest } from './blanket-run-contract/types.ts'

export function unrequestedDemand(shelter: Shelter, requests: ShelterRequest[]) {
  const open = requests.reduce((total, row) =>
    row.shelter_id === shelter.shelter_id &&
    (row.status === 'pending_allocation' || row.status === 'partially_allocated')
      ? total + row.remaining_quantity : total, 0)
  return Math.max(0, shelter.unallocated_demand - open)
}
