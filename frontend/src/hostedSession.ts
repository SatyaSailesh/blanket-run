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

export function hasHostedSession() { return Boolean(current) }

export function watchHostedSession(update: () => void) {
  changes.addEventListener('change', update)
  return () => changes.removeEventListener('change', update)
}

export async function signInHosted() {
  await (await sessionManager()).signinRedirect({nonce: crypto.randomUUID()})
}

let callbackResult: Promise<void> | undefined
export function finishHostedSignIn() {
  callbackResult ??= (async () => {
    try {
      current = await (await sessionManager()).signinRedirectCallback()
      changes.dispatchEvent(new Event('change'))
    } finally {
      history.replaceState(null, '', '/#dashboard')
    }
  })()
  return callbackResult
}

async function clearSession() {
  current = null
  changes.dispatchEvent(new Event('change'))
  await (await sessionManager()).removeUser()
}

export async function hostedAccessToken(rejected?: string): Promise<string> {
  if (refresh) return refresh
  if (!current) throw new Error('Sign in to continue.')
  if (current.access_token !== rejected && (current.expires_in ?? 0) > 20) return current.access_token
  refresh = (async () => {
    try {
      if (!current?.refresh_token) throw new Error('Session expired.')
      const user = await (await sessionManager()).signinSilent()
      if (!user?.access_token || !current) throw new Error('Session expired.')
      current = user
      return user.access_token
    } catch {
      await clearSession()
      throw new Error('Session expired. Sign in again.')
    }
  })().finally(() => { refresh = undefined })
  return refresh
}

export async function signOutHosted() {
  const {client, domain, logout} = config()
  const endpoint = new URL('/logout', domain)
  endpoint.search = new URLSearchParams({client_id: client, logout_uri: logout}).toString()
  try {
    if (refresh) await refresh.catch(() => undefined)
    await (await sessionManager()).revokeTokens(['refresh_token'])
  } finally {
    await clearSession()
    location.assign(endpoint)
  }
}
