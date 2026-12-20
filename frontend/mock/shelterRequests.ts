import { randomUUID } from 'node:crypto'
import type { IncomingMessage } from 'node:http'
import type { RequestCreate, ShelterRequest } from '../src/blanket-run-contract/types.ts'
import { unrequestedDemand } from '../src/requestDemand.ts'
import { readDemo } from './fixtures.ts'

export class DemoRequestError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function requestBody(req: IncomingMessage): Promise<RequestCreate> {
  if (req.headers['content-type']?.split(';')[0] !== 'application/json') {
    throw new DemoRequestError(422, 'Expected a JSON request.')
  }
  let body = ''
  req.setEncoding('utf8')
  for await (const chunk of req.iterator({destroyOnReturn: false})) {
    body += chunk
    if (Buffer.byteLength(body) > 8192) {
      req.resume()
      throw new DemoRequestError(422, 'The demo request is too large.')
    }
  }
  let value: RequestCreate
  try { value = JSON.parse(body) } catch {
    throw new DemoRequestError(422, 'Invalid JSON request.')
  }
  if (!value || typeof value !== 'object' || Object.keys(value).length !== 4 ||
    typeof value.shelter_id !== 'string' || !value.shelter_id || value.shelter_id.length > 80 ||
    !Number.isSafeInteger(value.requested_quantity) || value.requested_quantity < 1 ||
    !['low', 'medium', 'high'].includes(value.urgency) ||
    typeof value.reason !== 'string' || !value.reason.trim()) {
    throw new DemoRequestError(422, 'Provide a shelter, quantity, urgency and reason.')
  }
  const {shelter_id, requested_quantity, urgency, reason} = value
  return {shelter_id, requested_quantity, urgency, reason}
}

export function shelterRequests(root: string) {
  const submissions = new Map<string, {payload: string; record: ShelterRequest}>()

  async function snapshot(empty: boolean) {
    const [shelters, seeded] = await Promise.all([
      readDemo('listShelters', empty, root), readDemo('listRequests', empty, root),
    ])
    // One fixed fictional identity for this server, selected from the shared seed.
    const shelter = shelters.find(row => row.status === 'active' && unrequestedDemand(row, seeded) > 0)
    const requests = seeded.filter(row => row.shelter_id === shelter?.shelter_id)
    return {shelter, requests}
  }

  function withSubmissions(requests: ShelterRequest[], shelterId?: string) {
    for (const {record} of submissions.values()) {
      if (record.shelter_id === shelterId) requests.push(record)
    }
    return requests
  }

  return {
    async read(key: 'listShelters' | 'listRequests', empty: boolean) {
      const {shelter, requests} = await snapshot(empty)
      return key === 'listShelters' ? shelter ? [shelter] : [] : withSubmissions(requests, shelter?.shelter_id)
    },
    async submit(req: IncomingMessage) {
      const key = req.headers['idempotency-key']
      if (typeof key !== 'string' || !key.trim()) {
        throw new DemoRequestError(400, 'Idempotency-Key is required.')
      }
      const body = await requestBody(req)
      const {shelter, requests} = await snapshot(false)
      if (!shelter || body.shelter_id !== shelter.shelter_id) {
        throw new DemoRequestError(403, 'This shelter is outside the demo account.')
      }
      // No asynchronous operations between checking the overlay and committing.
      const payload = JSON.stringify(body)
      const prior = submissions.get(key)
      if (prior) {
        if (prior.payload !== payload) throw new DemoRequestError(409, 'This key already belongs to another request.')
        return prior.record
      }
      if (body.requested_quantity > unrequestedDemand(shelter, withSubmissions(requests, shelter.shelter_id))) {
        throw new DemoRequestError(409, 'Requested quantity exceeds remaining unrequested demand.')
      }
      const record: ShelterRequest = {
        request_id: 'DEMO-' + randomUUID(), shelter_id: body.shelter_id,
        requested_quantity: body.requested_quantity, remaining_quantity: body.requested_quantity,
        committed_quantity: 0, delivered_quantity: 0, status: 'pending_allocation',
        priority: {
          score: 0, level: 'low', weather: 0, vulnerability: 0, shortage: 0, urgency: 0, waiting: 0,
          explanation: 'Awaiting assessment. No priority score has been calculated.',
          algorithm_version: 'unscored',
        },
        created_at: new Date().toISOString(),
      }
      submissions.set(key, {payload, record})
      return record
    },
  }
}
