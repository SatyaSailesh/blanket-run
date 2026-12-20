import { operations } from './blanket-run-contract/operations'
import type { Operations, Error as ApiError } from './blanket-run-contract/types'
import type { Read } from './reads'
import { expireHostedSession, hostedAccessToken, hostedEnabled } from './hostedSession'
import { demoActor, demoStore, explicitSecure, publicDemo } from './demoSession'
export type { Read } from './reads'

const errors: Record<number,string> = {
  401: 'Sign-in required',
  403: 'Access denied for this role',
  409: 'Conflict — refresh to reload the latest data',
  422: 'Validation failed',
  503: 'Service temporarily unavailable'
}

export class ApiFailure extends Error {
  status: number
  constructor(status: number, error: ApiError | null) {
    super(['HTTP ' + status, errors[status], error?.message, error?.request_id].filter(Boolean).join(' · '))
    this.status = status
  }
}

type Write = {
  [K in keyof Operations]: typeof operations[K]['method'] extends 'POST' ? K : never
}[keyof Operations]
export type Mutation<K extends Write = Write> = K extends Write ? {
  key: K
  body: Operations[K]['request']
  idempotencyKey: string
  signal?: AbortSignal
} & (typeof operations[K]['path'] extends `${string}{id}${string}` ? {id: string} : {id?: never}) : never

const base = import.meta.env.VITE_API_BASE_URL?.trim().replace(/\/+$/, '')
const mode = import.meta.env.VITE_USE_MOCKS
export const connectedDemo = import.meta.env.VITE_CONNECTED_DEMO === 'true'
// Vite chooses one transport for the whole app at startup.
export const mock = !publicDemo && !explicitSecure && !base && !connectedDemo && mode === 'true'
export const readOnly = !publicDemo && (import.meta.env.VITE_READ_ONLY === 'true' || hostedEnabled || explicitSecure)

// Only mounted readers subscribe. Inactive pages always load afresh on navigation.
const changes = new EventTarget()
export function notifyDataChange() { changes.dispatchEvent(new Event('change')) }
export function onDataChange(refresh: () => void) {
  changes.addEventListener('change', refresh)
  return () => changes.removeEventListener('change', refresh)
}

export function createClient(token?: () => Promise<string>, demoRole: 'admin' | 'shelter' = 'admin',
  renew?: (rejected: string) => Promise<string>) {
  async function request(key: Read | Write | 'getDelivery', signal?: AbortSignal, mutation?: {
    id?: string, body: unknown, idempotencyKey: string
  }, empty = false, detailId?: string) {
    if (publicDemo) {
      const actor = demoActor()
      const demo = await demoStore()
      signal?.throwIfAborted()
      try {
        return mutation ? demo.write(key, actor, mutation.body as Operations[typeof key]['request'],mutation.id,mutation.idempotencyKey)
          : demo.read(key,actor,detailId)
      } catch (error) {
        if (error instanceof Error && 'status' in error && typeof error.status === 'number') {
          throw new ApiFailure(error.status,{code:'demo_rule',message:error.message,request_id:'public-demo'})
        }
        throw error
      }
    }
    if (explicitSecure && !hostedEnabled) throw new Error('Hosted sign-in must be configured for Secure Operations.')
    if (mode !== undefined && mode !== 'true' && mode !== 'false') throw new Error('VITE_USE_MOCKS must be true or false.')
    if (connectedDemo && key !== 'health') {
      throw new Error('Connected demo operations need a server-issued demo identity.')
    }
    if (!mock && key !== 'health') {
      if (!token) throw new Error('Sign in to continue.')
      signal = signal ? AbortSignal.any([signal, sessionRequests.signal]) : sessionRequests.signal
    }
    const { method, path } = operations[key]
    if (method === 'POST' && readOnly) throw new Error('Writes are disabled for this integration session.')
    const headers = new Headers({ Accept: 'application/json' })
    let bearer: string | undefined
    let url: string = path
    if (mock) {
      headers.set('X-Blanket-Run-Demo', empty ? demoRole + '-empty' : demoRole)
    } else {
      if (!base?.endsWith('/api/v1')) throw new Error('Set VITE_API_BASE_URL including /api/v1, or build with --mode demo for fictional records.')
      if (token && key !== 'health') {
        bearer = await token()
        headers.set('Authorization', 'Bearer ' + bearer)
      }
      url = base + path.slice('/api/v1'.length)
    }
    if (detailId) url = url.replace('{id}', encodeURIComponent(detailId))
    if (mutation) {
      if (!mutation.idempotencyKey.trim()) throw new Error('Missing Idempotency-Key.')
      headers.set('Idempotency-Key', mutation.idempotencyKey)
      if (path.includes('{id}')) {
        if (!mutation.id) throw new Error('Missing record ID.')
        url = url.replace('{id}', encodeURIComponent(mutation.id))
      }
      if (mutation.body !== null) headers.set('Content-Type', 'application/json')
    }
    if (connectedDemo) {
      const endpoint = new URL(url)
      if (endpoint.protocol !== 'https:' || endpoint.username || endpoint.password || endpoint.search || endpoint.hash) {
        throw new Error('Set the approved isolated HTTPS API base, including /api/v1.')
      }
    }
    const send = () => {
      signal?.throwIfAborted()
      const timeout = AbortSignal.timeout(12000)
      return fetch(url, {
        method, headers, cache:'no-store',
        ...(connectedDemo ? {credentials: 'omit', redirect: 'error'} as const : {}),
        signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
        body: mutation && mutation.body !== null ? JSON.stringify(mutation.body) : undefined,
      })
    }
    let response = await send()
    if (response.status === 401 && bearer && renew) {
      await response.body?.cancel()
      signal?.throwIfAborted()
      headers.set('Authorization', 'Bearer ' + await renew(bearer))
      bearer = headers.get('Authorization')?.slice('Bearer '.length)
      response = await send()
    }
    if (response.status === 401 && bearer && renew) expireHostedSession(bearer)
    if (response.status === 401 && bearer && !renew && bearer === localToken) disconnectLocal()
    const body = await response.json().catch(() => null)
    if (response.status !== 200) throw new ApiFailure(response.status, body)
    if (!body || typeof body !== 'object' || key.startsWith('list') !== Array.isArray(body)) {
      throw new Error('Unexpected API response.')
    }
    return body
  }

  async function get<K extends Read>(key: K, signal: AbortSignal): Promise<Operations[K]['response']> {
    if (mock) {
      if (key === 'listApplications' || key === 'analytics') throw new ApiFailure(403, null)
      const { demoScenario } = await import('./demo')
      signal.throwIfAborted()
      const scenario = await demoScenario(key, signal)
      signal.throwIfAborted()
      if (scenario.failure) throw new ApiFailure(scenario.failure.status, scenario.failure.error)
      return request(key, signal, undefined, scenario.empty)
    }
    return request(key, signal)
  }

  // One key per user intent, supplied by the caller so an explicit retry can reuse it.
  async function post<K extends Write>(mutation: Mutation<K>): Promise<Operations[K]['response']> {
    if (mock && !(demoRole === 'shelter' && mutation.key === 'createRequest')) {
      throw new Error('This action is unavailable in the local demo.')
    }
    const result = await request(mutation.key, mutation.signal, mutation)
    if (mutation.key !== 'planAllocation') notifyDataChange()
    return result
  }

  async function delivery(id: string, signal: AbortSignal): Promise<Operations['getDelivery']['response']> {
    if (!id) throw new Error('Delivery detail requires a record ID.')
    return request('getDelivery', signal, undefined, false, id)
  }

  return {get, post, delivery}
}

let sessionRequests = new AbortController()
export function cancelSessionRequests() {
  sessionRequests.abort()
  sessionRequests = new AbortController()
}

let localToken = ''
let localExpiry: ReturnType<typeof setTimeout> | undefined
const localChanges = new EventTarget()
export function watchLocalSession(update: () => void) {
  localChanges.addEventListener('disconnect', update)
  return () => localChanges.removeEventListener('disconnect', update)
}
export function disconnectLocal() {
  clearTimeout(localExpiry)
  localToken = ''
  localEntity = ''
  cancelSessionRequests()
  localChanges.dispatchEvent(new Event('disconnect'))
}
let localEntity = ''
export function localEntityId() { return publicDemo ? demoActor().entity : localEntity }

export async function connectLocal(value: string) {
  if (!import.meta.env.DEV || mock || hostedEnabled || explicitSecure || publicDemo || connectedDemo) throw new Error('Local authentication only')
  // Navigation hint only. The API verifies JWTs, roles and ownership.
  const payload = value.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
  const {role, entity_id, exp} = JSON.parse(atob(payload))
  if (!['admin','shelter','centre','volunteer','donor'].includes(role)) throw new Error('Unknown role')
  if (!Number.isFinite(exp) || exp * 1000 <= Date.now()) throw new Error('The development token has expired.')
  await createClient(async () => value).get('dashboard', AbortSignal.timeout(12000))
  localToken = value
  clearTimeout(localExpiry)
  localExpiry = setTimeout(disconnectLocal, Math.min(2_147_483_647, Math.max(0, exp * 1000 - Date.now())))
  localEntity = typeof entity_id === 'string' ? entity_id : ''
  return role
}
export const {get, post, delivery} = createClient(
  publicDemo ? undefined : hostedEnabled ? hostedAccessToken : import.meta.env.DEV && !explicitSecure ? async () => {
    if (!localToken) throw new Error('Connect to the local API first.')
    return localToken
  } : undefined,
  'admin', !publicDemo && hostedEnabled ? hostedAccessToken : undefined,
)
export const shelterDemo = createClient(undefined, 'shelter')
