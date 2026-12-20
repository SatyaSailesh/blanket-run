// Run from frontend/ with Node 22+ and the pinned local YAML parser.
import { spawn } from 'node:child_process'
import { mkdir, mkdtemp, readFile, writeFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { setTimeout as sleep } from 'node:timers/promises'
import { parse } from './.step9a-tools.local/node_modules/yaml/dist/index.js'

const origin = 'http://localhost:5173'
const api = 'https://4z8rortib7.execute-api.ap-southeast-2.amazonaws.com/api/v1'
const awsCounts = {
  centres: 20, shelters: 50, volunteers: 100, available_blankets: 5000,
  reserved_blankets: 0, in_transit_blankets: 0, delivered_blankets: 1000,
  pending_requests: 10, unmet_demand: 3460, active_deliveries: 0, emergency_requests: 0,
}
const pages = [
  ['dashboard', 'Dashboard', ['/dashboard']],
  ['centres', 'Collection centres', ['/centres']],
  ['shelters', 'Shelters', ['/shelters']],
  ['requests', 'Shelter requests', ['/requests', '/shelters']],
  ['volunteers', 'Volunteers', ['/volunteers', '/volunteer-applications']],
  ['donations', 'Donations', ['/donations']],
  ['allocations', 'Allocation centre', ['/priorities', '/requests']],
  ['deliveries', 'Deliveries', ['/deliveries']],
  ['map', 'Operations Map', ['/map']],
  ['analytics', 'Analytics', ['/analytics', '/dashboard', '/map', '/donations', '/deliveries']],
]
const spec = parse(await readFile('../docs/openapi.yaml', 'utf8'))
const schemas = Object.fromEntries(Object.entries(spec.paths).filter(([, item]) => item.get)
  .map(([route, item]) => [route, item.get.responses['200'].content['application/json'].schema]))
const config = {origin, api, awsCounts, schemas, components: spec.components}
const ajv = await readFile('node_modules/ajv/dist/ajv.bundle.js', 'utf8')

// Installed only on localhost. No CDP network, storage, cookie, or console
// collection. The probe emits route/status/schema and numeric counters only.
function install({origin, api, awsCounts, schemas, components}) {
  if (location.origin !== origin || window.__step9a) return
  const compiler = new window.Ajv({allErrors: false})
  const validators = Object.fromEntries(Object.entries(schemas)
    .map(([route, schema]) => [route, compiler.compile({...schema, components})]))
  const transport = window.fetch.bind(window)
  const reads = []
  const auth = {token200: 0, revoke200: 0}
  let errors = 0
  let unexpectedWrites = 0
  let injected401 = 0
  let rejectNext = false
  const loading = new Set()
  const watchLoading = () => {
    const page = document.querySelector('[data-workspace-page]')?.getAttribute('data-workspace-page')
    if (!page) return
    const status = [...document.querySelectorAll('[role=status]')]
      .some(node => /^(loading|refreshing)/i.test(node.textContent.trim()))
    const busyRefresh = [...document.querySelectorAll('main button:disabled')]
      .some(node => /^refresh/i.test(node.textContent.trim()))
    if (status || busyRefresh) loading.add(page)
  }
  new MutationObserver(watchLoading).observe(document, {
    childList: true, subtree: true, attributes: true, attributeFilter: ['disabled'],
  })
  window.addEventListener('error', () => { errors++ })
  window.addEventListener('unhandledrejection', () => { errors++ })
  const logError = console.error.bind(console)
  console.error = (...args) => { errors++; logError(...args) }
  window.fetch = async (input, init) => {
    const url = new URL(typeof input === 'string' || input instanceof URL ? input : input.url, location.href)
    const method = (init?.method ?? input?.method ?? 'GET').toUpperCase()
    if (url.href.startsWith(api + '/')) {
      const path = url.href.slice(api.length)
      if (method !== 'GET') {
        unexpectedWrites++
        throw Error('Blocked non-GET API request in browser verification')
      }
      if (path === '/dashboard' && rejectNext) {
        rejectNext = false
        injected401++
        return new Response(null, {status: 401})
      }
      // Hold completed API responses briefly to make the loading UI observable.
      const response = await transport(input, init)
      await new Promise(done => setTimeout(done, 250))
      const route = path.startsWith('/deliveries/') ? '/deliveries/{id}' : path
      const item = {path: Object.hasOwn(validators, route) ? route : 'unexpected API route', status: response.status, valid: false}
      if (response.ok) {
        try {
          const body = await response.clone().json()
          item.valid = Boolean(validators[route]?.(body))
          if (path === '/dashboard' && item.valid) {
            item.counts = Object.fromEntries(Object.keys(awsCounts).map(key => [key, body[key]]))
          }
        } catch { /* The sanitized invalid flag records this failure. */ }
      }
      reads.push(item)
      return response
    }
    const response = await transport(input, init)
    // Record success counts only. Never inspect Cognito request or response bodies.
    if (method === 'POST' && url.hostname.endsWith('.amazoncognito.com') && response.ok) {
      if (url.pathname === '/oauth2/token') auth.token200++
      if (url.pathname === '/oauth2/revoke') auth.revoke200++
    }
    return response
  }
  window.__step9a = {
    snapshot: () => ({reads: reads.slice(), auth: {...auth}, errors, loading: [...loading], unexpectedWrites, injected401}),
    rejectNextDashboard: () => { rejectNext = true },
  }
}

const driverDir = resolve('.step9a-browser.local')
const profileRoot = resolve('node_modules/.cache/blanket-run-chrome')
await mkdir(driverDir, {recursive: true})
// Keep Chrome's profile writes outside Vite's source watcher so an
// extension or browser settings file cannot reload the authenticated tab.
await mkdir(profileRoot, {recursive: true})
const profile = await mkdtemp(resolve(profileRoot, 'chrome-'))
const chrome = spawn(process.env.STEP9A_CHROME ?? 'C:/Program Files/Google/Chrome/Application/chrome.exe', [
  '--no-first-run', '--no-default-browser-check', '--disable-sync', '--disable-background-networking',
  '--incognito', '--disable-extensions', '--remote-debugging-address=127.0.0.1', '--remote-debugging-port=0',
  '--user-data-dir=' + profile, origin,
], {stdio: 'ignore'})
let socket
const evidence = {startedAt: new Date().toISOString(), pages: [], expectedDashboard: awsCounts}
const report = resolve(driverDir, 'report-' + Date.now() + '.json')

async function until(check, label, timeout = 15000) {
  const deadline = Date.now() + timeout
  while (Date.now() < deadline) {
    const value = await check()
    if (value) return value
    await sleep(150)
  }
  throw Error(label)
}

try {
  const port = await until(async () => {
    const text = await readFile(resolve(profile, 'DevToolsActivePort'), 'utf8').catch(() => '')
    return Number(text.split('\n')[0])
  }, 'Isolated Chrome did not start')
  const target = await until(async () => {
    const targets = await fetch('http://127.0.0.1:' + port + '/json/list').then(r => r.json())
    return targets.find(item => item.type === 'page' && item.url === origin + '/')
  }, 'Isolated Chrome tab unavailable')
  socket = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((ok, fail) => {
    socket.addEventListener('open', ok, {once: true})
    socket.addEventListener('error', fail, {once: true})
  })
  const pending = new Map()
  let next = 0
  socket.addEventListener('message', event => {
    const msg = JSON.parse(event.data)
    const reply = pending.get(msg.id)
    if (!reply) return
    pending.delete(msg.id)
    if (msg.error) reply.reject(Error('Browser command failed: ' + reply.method))
    else reply.resolve(msg.result)
  })
  const cdp = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++next
    pending.set(id, {resolve, reject, method})
    socket.send(JSON.stringify({id, method, params}))
    setTimeout(() => {
      if (pending.delete(id)) reject(Error('Browser command timed out: ' + method))
    }, 15000).unref()
  })
  const evalPage = async expression => {
    const response = await cdp('Runtime.evaluate', {
      expression: 'location.origin === ' + JSON.stringify(origin) + ' ? (' + expression + ') : null',
      returnByValue: true, awaitPromise: true,
    })
    if (response.exceptionDetails) throw Error('Local browser assertion could not run')
    return response.result.value
  }
  const snapshot = () => evalPage('window.__step9a?.snapshot()')
  const click = selector => evalPage(`document.querySelector(${JSON.stringify(selector)})?.click(), true`)
  const hold = await fetch(origin + '/src/api.ts').then(r => r.text())
  if (!hold.includes(api) || !/VITE_READ_ONLY.{0,5}true/.test(hold) || !/VITE_USE_MOCKS.{0,5}false/.test(hold)) {
    throw Error('Vite must use live API, mocks off and read-only protection on')
  }
  const injection = 'if (location.origin === ' + JSON.stringify(origin) + ' && !window.__step9a) {\n' +
    ajv + '\n;(' + install.toString() + ')(' + JSON.stringify(config) + '); }'
  await cdp('Page.addScriptToEvaluateOnNewDocument', {source: injection})
  await cdp('Page.navigate', {url: origin + '/?step9a-browser=1#dashboard'})
  console.log('LOGIN REQUIRED in the dedicated Chrome window. Use the existing admin account and complete Cognito MFA. The runner will resume automatically.')
  await until(async () => {
    try {
      const ready = await evalPage('({admin:Boolean(document.querySelector(\'nav a[href="#analytics"]\')),probe:Boolean(window.__step9a)})')
      if (!ready) return false
      if (ready.admin && !ready.probe) {
        // A hosted callback can replace the browser process. Reattach to the
        // local document without reloading it or disturbing the in-memory session.
        const injected = await cdp('Runtime.evaluate', {expression: injection})
        if (injected.exceptionDetails) throw Error('Could not initialize the local browser probe')
      }
      return ready.admin
    } catch (error) {
      if (error.message === 'Local browser assertion could not run' ||
        error.message === 'Browser command failed: Runtime.evaluate') return false
      throw error
    }
  }, 'Authenticated admin workspace did not appear', 600000)
  console.log('Admin workspace detected. Running the read-only walkthrough.')

  for (const [id, heading, routes] of pages) {
    const before = (await snapshot()).reads.length
    const result = {page: id}
    try {
      await click('nav a[href="#' + id + '"]')
      if (id === 'dashboard') {
        await until(() => evalPage(`Boolean([...document.querySelectorAll('button')].find(n=>n.textContent.trim()==='Refresh'&&!n.disabled))`), 'Dashboard refresh unavailable')
        await evalPage(`[...document.querySelectorAll('button')].find(n=>n.textContent.trim()==='Refresh'&&!n.disabled)?.click(),true`)
      }
      const sample = await until(async () => {
        const state = await snapshot()
        const fresh = state.reads.slice(before)
        return routes.every(route => fresh.some(r => r.path === route && r.status === 200 && r.valid)) ? state : false
      }, 'Expected live GET or schema match missing')
      result.responses = routes.map(path => sample.reads.slice(before).find(item => item.path === path && item.status === 200 && item.valid))
      result.navigation = await evalPage(`document.querySelector('nav a[aria-current=page]')?.getAttribute('href')===${JSON.stringify('#'+id)} && document.querySelector('main h1')?.textContent.trim()===${JSON.stringify(heading)}`)
      result.loadingObserved = sample.loading.includes(id)
      result.visibleAlerts = await evalPage(`[...document.querySelectorAll('[role=alert]')].filter(n=>n.getClientRects().length).length`)
      if (id === 'dashboard') {
        const counts = result.responses[0].counts
        result.dashboardMatches = Object.entries(awsCounts).every(([key, value]) => counts[key] === value)
        result.displayMatches = await until(() => evalPage(`Object.entries(${JSON.stringify({
          '.workspace-hero-stat strong': awsCounts.available_blankets,
          '.workspace-metrics .centres b': awsCounts.centres,
          '.workspace-metrics .shelters b': awsCounts.shelters,
          '.workspace-metrics .volunteers b': awsCounts.volunteers,
        })}).every(([card,value])=>{
          const visibleCounter=document.querySelector(card+' [aria-hidden="true"]');
          return visibleCounter && visibleCounter.getClientRects().length>0 &&
            Number(visibleCounter.textContent.replace(/[^0-9]/g,''))===value;
        })`), 'Visible dashboard counters did not match the expected counts')
      }
      if (id === 'deliveries') {
        await evalPage(`location.hash = 'deliveries?delivery=DEL001', true`)
        await until(async () => (await snapshot()).reads.some(item => item.path === '/deliveries/{id}' && item.status === 200 && item.valid), 'Delivery detail GET did not pass')
        result.deliveryDetail = true
      }
      result.pass = result.navigation && result.loadingObserved && result.visibleAlerts === 0 && result.dashboardMatches !== false
    } catch (error) {
      result.pass = false
      result.failure = error.message
      result.responses = (await snapshot())?.reads.slice(before) ?? []
    }
    evidence.pages.push(result)
    console.log(id + ': ' + (result.pass ? 'PASS' : 'FAIL'))
  }

  await click('nav a[href="#dashboard"]')
  await until(async () => evalPage(`Boolean([...document.querySelectorAll('button')].find(n=>n.textContent.trim()==='Refresh'&&!n.disabled))`), 'Dashboard refresh unavailable')
  const baseline = await snapshot()
  await evalPage(`window.__step9a.rejectNextDashboard(), [...document.querySelectorAll('button')].find(n=>n.textContent.trim()==='Refresh'&&!n.disabled)?.click(),true`)
  const refreshed = await until(async () => {
    const state = await snapshot()
    return state.injected401 === 1 && state.auth.token200 > baseline.auth.token200 &&
      state.reads.slice(baseline.reads.length).some(item => item.path === '/dashboard' && item.status === 200 && item.valid) && state
  }, 'Cognito refresh or live retry was not confirmed')
  evidence.refresh = {simulatedInitial401: true, genuineCognitoTokenExchange: true, liveDashboardRetry: true}
  evidence.consoleErrors = refreshed.errors
  evidence.unexpectedWrites = refreshed.unexpectedWrites
  evidence.validatedRoutes = [...new Set(refreshed.reads.filter(item => item.status === 200 && item.valid)
    .map(item => item.path))].sort()
  evidence.pass = evidence.pages.every(page => page.pass) && !evidence.consoleErrors && !evidence.unexpectedWrites &&
    Object.keys(schemas).every(route => evidence.validatedRoutes.includes(route))
  if (process.argv.includes('--capture-dashboard')) {
    const images = resolve('.visual-audit.local')
    await mkdir(images, {recursive: true})
    evidence.dashboardViewports = []
    for (const [label, width, height] of [['desktop', 1440, 900], ['mobile', 390, 844]]) {
      await cdp('Emulation.setDeviceMetricsOverride', {width, height, deviceScaleFactor: 1, mobile: label === 'mobile'})
      await sleep(700)
      const layout = await evalPage(`({
        dashboard:document.querySelector('[data-workspace-page=dashboard] h1')?.textContent==='Dashboard',
        viewport:window.innerWidth,
        width:document.documentElement.clientWidth,
        scrollWidth:document.documentElement.scrollWidth
      })`)
      if (!layout?.dashboard) throw Error('Authenticated dashboard was not visible for capture')
      const image = await cdp('Page.captureScreenshot', {format: 'png', captureBeyondViewport: false})
      await writeFile(resolve(images, 'after-dashboard-' + label + '.png'), Buffer.from(image.data, 'base64'))
      evidence.dashboardViewports.push({label, ...layout})
      if (layout.viewport !== width || layout.scrollWidth > layout.width) evidence.pass = false
    }
  }
  if (process.argv.includes('--verify-logout')) {
    await evalPage(`setTimeout(()=>[...document.querySelectorAll('button')].find(n=>n.textContent.trim()==='Sign out')?.click(),0),true`)
    await until(async () => {
      try { return await evalPage("location.pathname==='/' && !location.hash && Boolean(document.querySelector('.winter-site')) && !document.querySelector('.operations')") }
      catch { return false }
    }, 'Hosted logout did not return to the public landing', 30000)
    await evalPage("location.hash='dashboard',true")
    await until(() => evalPage("Boolean(document.querySelector('.winter-access button')) && !document.querySelector('.operations')"), 'Protected dashboard did not return to the sign-in gate')
    evidence.logout = {returnedToLanding:true, protectedRouteSignedOut:true}
  }
} catch (error) {
  evidence.failure = error.message
  evidence.pass = false
} finally {
  evidence.finishedAt = new Date().toISOString()
  await writeFile(report, JSON.stringify(evidence, null, 2) + '\n')
  socket?.close()
  chrome.kill()
  console.log('Sanitized report: ' + report)
  process.exitCode = evidence.pass ? 0 : 1
}
