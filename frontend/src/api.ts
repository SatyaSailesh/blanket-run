import { operations } from './blanket-run-contract/operations'
import type { Operations, Error as ApiError } from './blanket-run-contract/types'

type Read = 'health' | 'dashboard' | 'listCentres' | 'listShelters' | 'listVolunteers'
export const mock = (import.meta.env.VITE_USE_MOCKS ?? 'true') === 'true'

export function createClient(token?: () => Promise<string>) {
  return async function get<K extends Read>(key: K, signal: AbortSignal): Promise<Operations[K]['response']> {
    if (mock) {
      const fixtures = await import('../../docs/mock-data/responses.json')
      return structuredClone(fixtures.default[key].response) as Operations[K]['response']
    }
    const base = import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, '')
    if (!base?.endsWith('/api/v1')) throw new Error('Set VITE_API_BASE_URL including /api/v1.')
    const { method, path } = operations[key]
    const headers = new Headers({ Accept: 'application/json' })
    if (token && key !== 'health') headers.set('Authorization', 'Bearer ' + await token())
    const response = await fetch(base + path.slice('/api/v1'.length), {
      method, headers, signal: AbortSignal.any([signal, AbortSignal.timeout(12000)])
    })
    const body = await response.json().catch(() => null)
    if (response.status !== 200) {
      const error: ApiError | null = body
      const title = response.status === 409 ? 'Conflict — refresh to reload the latest data' : 'HTTP ' + response.status
      throw new Error([title, error?.message, error?.request_id].filter(Boolean).join(' · '))
    }
    if (!body || (key.startsWith('list') ? !Array.isArray(body) : typeof body !== 'object')) {
      throw new Error('Unexpected API response.')
    }
    return body
  }
}

export const get = createClient()
