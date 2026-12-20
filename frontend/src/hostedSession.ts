import type { User, UserManager } from 'oidc-client-ts'

const env = import.meta.env
export const hostedEnabled = env.VITE_COGNITO_ISSUER !== undefined ||
  env.VITE_COGNITO_CLIENT_ID !== undefined || env.VITE_COGNITO_BASE_URL !== undefined
export const atCallback = typeof location !== 'undefined' && location.pathname === '/auth/callback'
const changes = new EventTarget()
let manager: Promise<UserManager> | undefined
let current: User | null = null
let refresh: Promise<string> | undefined

function config() {
  const {VITE_COGNITO_ISSUER: authority, VITE_COGNITO_CLIENT_ID: client,
    VITE_COGNITO_BASE_URL: domain, VITE_COGNITO_REDIRECT_URI: callback,
    VITE_COGNITO_LOGOUT_URI: logout} = env
  const scope = env.VITE_COGNITO_SCOPES ?? 'openid email blanket-run/access'
  if (!authority || !client || !domain || !callback || !logout ||
    new URL(authority).protocol !== 'https:' || new URL(domain).protocol !== 'https:' ||
    callback !== location.origin + '/auth/callback' || logout !== location.origin + '/' ||
    !scope.split(' ').includes('openid') || !scope.split(' ').includes('blanket-run/access') ||
    scope.split(' ').some((value: string) => !['openid', 'email', 'blanket-run/access'].includes(value))) {
    throw new Error('Check the approved Cognito browser client settings.')
  }
  return {authority, client, domain, callback, logout, scope}
}

function sessionManager() {
  manager ??= import('oidc-client-ts').then(({InMemoryWebStorage, UserManager, WebStorageStateStore}) => {
    const {authority, client, domain, callback, scope} = config()
    return new UserManager({
      authority, client_id: client, redirect_uri: callback, response_type: 'code', scope,
      metadataSeed: {
        authorization_endpoint: new URL('/oauth2/authorize', domain).href,
        token_endpoint: new URL('/oauth2/token', domain).href,
        revocation_endpoint: new URL('/oauth2/revoke', domain).href,
      },
      stateStore: new WebStorageStateStore({store: window.sessionStorage, prefix: 'blanket-oidc.'}),
      userStore: new WebStorageStateStore({store: new InMemoryWebStorage()}),
      automaticSilentRenew: false,
      loadUserInfo: false,
      monitorSession: false,
      requestTimeoutInSeconds: 12,
    })
  })
  return manager
}

const restoreKey = 'blanket-hosted-session'
export function shouldRestoreHostedSession() {
  try { return sessionStorage.getItem(restoreKey) === 'active' }
  catch { return false }
}
function rememberSession(active: boolean) {
  try {
    if (active) sessionStorage.setItem(restoreKey, 'active')
    else sessionStorage.removeItem(restoreKey)
  } catch { /* The OIDC client handles unavailable browser storage. */ }
}

export function hasHostedSession() { return Boolean(current) }

export function watchHostedSession(update: () => void) {
  changes.addEventListener('change', update)
  return () => changes.removeEventListener('change', update)
}

export async function signInHosted(destination = '#workspace') {
  rememberSession(false)
  await (await sessionManager()).signinRedirect({nonce: crypto.randomUUID(), state: destination})
}

let callbackResult: Promise<void> | undefined
export function finishHostedSignIn() {
  callbackResult ??= (async () => {
    let destination = '#signin'
    try {
      current = await (await sessionManager()).signinRedirectCallback()
      const requested = current.state
      destination = typeof requested === 'string' && /^#[a-z]+(?:\?[^#]*)?$/.test(requested) ? requested : '#workspace'
      rememberSession(true)
      changes.dispatchEvent(new Event('change'))
    } finally {
      history.replaceState(null, '', '/' + destination)
    }
  })()
  return callbackResult
}

async function clearSession() {
  current = null
  rememberSession(false)
  changes.dispatchEvent(new Event('change'))
  await (await sessionManager()).removeUser()
}

export function expireHostedSession(rejected: string) {
  if (current?.access_token === rejected) void clearSession().catch(() => {})
}

export async function hostedAccessToken(rejected?: string): Promise<string> {
  if (!current) throw new Error('Sign in to continue.')
  if (refresh) return refresh
  if (current.access_token !== rejected && (current.expires_in ?? 0) > 20) return current.access_token
  refresh = (async () => {
    let user: User | null
    try {
      if (!current?.refresh_token) throw new Error('Session expired.')
      user = await (await sessionManager()).signinSilent()
      if (!user?.access_token) throw new Error('Session expired.')
    } catch {
      if (current) await clearSession()
      throw new Error('Session expired. Sign in again.')
    }
    if (!current) throw new Error('Sign in to continue.')
    current = user
    return user.access_token
  })().finally(() => { refresh = undefined })
  return refresh
}

export async function signOutHosted() {
  const {client, domain, logout} = config()
  const endpoint = new URL('/logout', domain)
  endpoint.search = new URLSearchParams({client_id: client, logout_uri: logout}).toString()
  const pendingRefresh = refresh
  current = null
  rememberSession(false)
  changes.dispatchEvent(new Event('change'))
  try {
    if (pendingRefresh) await pendingRefresh.catch(() => undefined)
    await (await sessionManager()).revokeTokens(['refresh_token'])
  } finally {
    await clearSession()
    location.assign(endpoint)
  }
}
