import type { DemoActor } from './publicDemo'

// A full navigation separates the anonymous simulator from the in-memory
// Cognito session. Callback handling is reserved for Secure Operations.
export const publicDemo = typeof location !== 'undefined' && location.pathname === '/' &&
  new URLSearchParams(location.search).get('mode') === 'demo'
export const explicitSecure = typeof location !== 'undefined' &&
  new URLSearchParams(location.search).get('mode') === 'secure'
export const demoEntry = '/?mode=demo#dashboard'
export const secureEntry = '/?mode=secure#dashboard'
let store: Promise<import('./publicDemo').PublicDemo> | undefined
let actor: DemoActor = {role:'admin',entity:''}

export function demoStore() {
  if (!publicDemo) throw new Error('The public demo adapter is not active.')
  return store ??= import('./publicDemo').then(({PublicDemo})=>new PublicDemo())
}

export function demoActor() { return actor }
export function selectDemoActor(value: DemoActor) {
  if (!publicDemo) throw new Error('Role switching is only available in Public Demo.')
  actor = {...value}
}
