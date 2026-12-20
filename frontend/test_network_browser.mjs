import assert from 'node:assert/strict'
import { spawn, execFileSync } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { mkdtemp, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'

const frontend = import.meta.dirname
const root = resolve(frontend, '..')
const scratch = await mkdtemp(join(tmpdir(), 'blanket-phase46-'))
const children = []
const demo = 'http://localhost:5186'
const local = 'http://localhost:5187'
const api = 'http://127.0.0.1:8187/api/v1'
const debugging = 'http://127.0.0.1:9287'
const python = process.env.BLANKET_TEST_PYTHON || 'python'
const edge = process.env.BLANKET_TEST_BROWSER ||
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'
const backendEnv = {
  ...process.env, APP_ENV: 'development', DATA_MODE: 'synthetic', AUTH_MODE: 'local',
  LOCAL_JWT_SECRET: randomBytes(32).toString('hex'), REPOSITORY_BACKEND: 'sqlite',
  CORS_ORIGINS: local, ROUTING_MODE: 'simulated', ROUTING_FALLBACK: 'disabled',
  COGNITO_USER_POOL_ID: '', COGNITO_CLIENT_ID: '', COGNITO_SCOPE: '',
}

function start(command, args, cwd, env) {
  const child = spawn(command, args, { cwd, env, windowsHide: true, stdio: 'ignore' })
  children.push(child)
  child.on('error', error => { console.error(error.message) })
}

async function until(check, label) {
  let lastError
  for (let attempts = 0; attempts < 100; attempts++) {
    try {
      const result = await check()
      if (result) return result
    } catch (error) { lastError = error }
    await delay(150)
  }
  throw new Error('Timed out: ' + label, { cause: lastError })
}

async function ready(url) {
  await until(async () => (await fetch(url)).ok, url)
}

function token(role, id) {
  return execFileSync(python, ['-B', '-m', 'backend.app.dev_token', role, ...(id ? [id] : [])],
    { cwd: root, env: backendEnv, encoding: 'utf8' }).trim()
}

let socket
try {
  const vite = `
    import { createServer } from 'vite'
    const [mode, port, cacheDir] = process.argv.slice(1)
    const server = await createServer({
      mode, cacheDir, logLevel: 'error',
      server: { host: 'localhost', port: Number(port), strictPort: true, ws: false },
    })
    await server.listen()
  `
  const viteArgs = ['--input-type=module', '--eval', vite]
  start(process.execPath, [...viteArgs, 'development', '5186', join(scratch, 'vite-demo')], frontend,
    { ...process.env, VITE_USE_MOCKS: 'true', VITE_API_BASE_URL: '', VITE_CONNECTED_DEMO: 'false' })
  start(process.execPath, [...viteArgs, 'phase46-local', '5187', join(scratch, 'vite-local')], frontend,
    { ...process.env, VITE_USE_MOCKS: 'false', VITE_API_BASE_URL: api, VITE_CONNECTED_DEMO: 'false' })
  start(python, ['-B', '-c', [
    'import sys, uvicorn',
    'from dataclasses import replace',
    'from pathlib import Path',
    'from backend.app.config import Settings',
    'from backend.app.factory import create_app',
    'settings = replace(Settings.load(env_file=None), database_path=Path(sys.argv[1]))',
    'uvicorn.run(create_app(settings), host="127.0.0.1", port=8187, access_log=False)',
  ].join('\n'), join(scratch, 'pilot.sqlite3')], root, backendEnv)
  const landingReview = process.env.BLANKET_LANDING_REVIEW === '1'
  const graphics = landingReview ? ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--disable-gpu']
  start(edge, ['--headless=new', ...graphics, '--no-first-run',
    '--remote-debugging-port=9287', '--user-data-dir=' + join(scratch, 'browser'), 'about:blank'], frontend)
  await Promise.all([ready(demo), ready(local), ready(api + '/health'), ready(debugging + '/json/list')])

  const target = await until(async () => {
    const targets = await (await fetch(debugging + '/json/list')).json()
    return targets.find(candidate => candidate.type === 'page' && candidate.url === 'about:blank')
  }, 'browser tab')
  socket = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((resolve, reject) => {
    socket.addEventListener('open', resolve, { once: true })
    socket.addEventListener('error', reject, { once: true })
  })
  socket.addEventListener('message', event => {
    const message = JSON.parse(event.data)
    if (message.method === 'Runtime.exceptionThrown') {
      console.error(message.params.exceptionDetails.exception?.description ?? message.params.exceptionDetails.text)
    }
  })
  let sequence = 0
  function cdp(method, params = {}) {
    const id = ++sequence
    return new Promise((resolve, reject) => {
      function receive(event) {
        const message = JSON.parse(event.data)
        if (message.id !== id) return
        socket.removeEventListener('message', receive)
        if (message.error) reject(new Error(message.error.message))
        else resolve(message.result)
      }
      socket.addEventListener('message', receive)
      socket.send(JSON.stringify({ id, method, params }))
    })
  }
  async function evaluate(expression) {
    const result = await cdp('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true })
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description ?? result.exceptionDetails.text)
    return result.result.value
  }
  async function navigate(url) {
    for (let attempt = 0; attempt < 3; attempt++) {
      const result = await cdp('Page.navigate', { url })
      if (!result.errorText) return
      if (result.errorText !== 'net::ERR_ABORTED' || attempt === 2) throw new Error(result.errorText)
      await delay(200)
    }
  }
  async function text(phrase) {
    try {
      await until(() => evaluate('document.body?.innerText.toLowerCase().includes(' + JSON.stringify(phrase.toLowerCase()) + ')'), phrase)
    } catch (error) {
      const rendering = await evaluate('location.href + " " + (document.body?.innerText ?? "").slice(0, 350)')
      throw new Error(error.message + '\nRendered: ' + rendering)
    }
  }
  const click = label => evaluate(`[...document.querySelectorAll('a,button,summary')].find(
    element => element.textContent.trim() === ${JSON.stringify(label)}).click()`)
  const viewport = (width, height, mobile = false) =>
    cdp('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile })
  async function screenshot(name) {
    if (!process.env.BLANKET_VISUAL_REVIEW) return
    const { cssContentSize: { width, height } } = await cdp('Page.getLayoutMetrics')
    const { data } = await cdp('Page.captureScreenshot', {
      format: 'png', captureBeyondViewport: true, clip: { x: 0, y: 0, width, height: Math.min(height, 1800), scale: 1 },
    })
    await writeFile(join(frontend, name), Buffer.from(data, 'base64'))
  }
  async function submit(values, selector = 'form') {
    await evaluate(`(() => {
      const form = document.querySelector(${JSON.stringify(selector)})
      for (const [name, value] of Object.entries(${JSON.stringify(values)})) {
        const field = form.elements.namedItem(name)
        const property = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field), 'value')
        property.set.call(field, value)
        field.dispatchEvent(new Event('input', { bubbles: true }))
        field.dispatchEvent(new Event('change', { bubbles: true }))
      }
    })()`)
    await evaluate('document.querySelector(' + JSON.stringify(selector) + ').requestSubmit()')
  }

  await cdp('Runtime.enable')
  if (landingReview) {
    await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] })
    for (const [width, height, name] of [[1440, 1000, 'desktop'], [390, 844, 'mobile']]) {
      await viewport(width, height, width === 390)
      await navigate(demo + '/?landing-review=' + name)
      await text('Warmth goes')
      await until(() => evaluate("Boolean(document.querySelector('.winter-canvas.is-ready'))"), name + ' winter renderer')
      assert.equal(await evaluate("document.documentElement.scrollWidth <= innerWidth"), true)
      assert.equal(await evaluate("Boolean(document.querySelector('.relief-network, .network-access, .operations'))"), false)
      assert.equal(await evaluate("performance.getEntriesByType('resource').some(row => row.name.includes('reliefNetworkScene'))"), false)
      const capture = async suffix => {
        const { data } = await cdp('Page.captureScreenshot', { format: 'jpeg', quality: 88 })
        await writeFile(join(frontend, 'artwork', 'landing-protection', suffix + '.jpg'), Buffer.from(data, 'base64'))
        return data
      }
      await delay(450)
      const hero = await capture(name + '-hero')
      await evaluate("document.querySelector('.winter-chapters article:nth-child(2)').scrollIntoView()")
      await delay(800)
      assert.ok(await evaluate('scrollY > innerHeight'))
      assert.notEqual(await capture(name + '-journey'), hero)
    }
    console.log('Desktop and mobile landing renderer, scroll, overflow and internal-scene isolation passed.')
  }
  await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] })
  await viewport(1440, 1000)
  await navigate(demo)
  await text('Warmth goes')
  await text('Explore Dataset Demo')
  assert.equal(await evaluate("!!document.querySelector('.relief-network, .network-access, .operations')"), false)
  for (const route of ['#signin', '#join']) {
    assert.ok(await evaluate(`!!document.querySelector('a[href="${route}"]')`))
  }
  await navigate(demo + '/#donations?centre=C001')
  await text('Choose a demo workspace.')
  assert.equal(await evaluate("document.querySelectorAll('input[type=radio]').length"), 5)
  assert.equal(await evaluate("!!document.querySelector('input[type=password]')"), false)
  assert.equal(await evaluate("!!document.querySelector('.operations')"), false)
  assert.equal(await evaluate("document.querySelector('input[type=radio]:checked').labels[0].querySelector('strong').textContent"), 'Administrator')
  await screenshot('artwork/internal-sign-in.png')
  await click('Continue to Demo Workspace')
  await text('Collection centre C001')
  assert.equal(await evaluate('location.hash'), '#donations?centre=C001')
  await cdp('Page.reload', { ignoreCache: true })
  await text('Collection centre C001')
  assert.equal(await evaluate("document.querySelector('.operations').dataset.demoWorkspace"), 'admin')
  await click('Change demo role')
  await text('Choose a demo workspace.')
  await navigate(demo + '/#join')
  await text('Join the network.')
  await text('submit your application')
  await viewport(390, 900, true)
  assert.ok(await evaluate('document.documentElement.scrollWidth <= innerWidth'))
  await screenshot('artwork/internal-sign-in-mobile.png')
  await viewport(1440, 1000)

  const demoCases = [
    [0, 'volunteer', 'volunteers', ['dashboard', 'volunteers', 'deliveries'], 'Apply to volunteer'],
    [1, 'donor', 'donations', ['dashboard', 'donations', 'volunteers'], 'Register a donation'],
    [2, 'shelter', 'shelters', ['dashboard', 'shelters', 'requests', 'allocations', 'deliveries', 'volunteers'], 'Register a shelter'],
    [3, 'centre', 'centres', ['dashboard', 'centres', 'donations', 'deliveries', 'volunteers'], 'Collection centres'],
    [4, 'admin', 'dashboard', ['dashboard', 'centres', 'shelters', 'requests', 'volunteers', 'donations', 'allocations',
      'deliveries', 'map', 'analytics'], 'Synthetic records'],
  ]
  async function openWorkspacePage(page) {
    await evaluate(`document.querySelector('#workspace-navigation a[href="#${page}"]').click()`)
    await until(() => evaluate(`document.querySelector('.operations')?.dataset.workspacePage === '${page}' &&
      Boolean(document.querySelector('main h1'))`), page)
  }

  const dataset = await evaluate("fetch('/api/v1/dashboard', {headers:{'X-Blanket-Run-Demo':'admin'}}).then(response => response.json())")
  for (const [index, demoRole, page, links, content] of demoCases) {
    await navigate(demo + '/#signin')
    await text('Choose a demo workspace.')
    await evaluate(`document.querySelectorAll('input[type=radio]')[${index}].click()`)
    await click('Continue to Demo Workspace')
    await until(() => evaluate(`document.querySelector('.operations')?.dataset.demoWorkspace === '${demoRole}'`), demoRole)
    assert.equal(await evaluate("document.querySelector('.operations').dataset.workspacePage"), page)
    await text(content)
    for (const link of new Set([page, ...links])) {
      await openWorkspacePage(link)
      if (link === 'dashboard' && demoRole === 'admin') {
        await until(() => evaluate("Boolean(document.querySelector('.relief-network'))"), 'dashboard network')
        assert.equal(await evaluate("getComputedStyle(document.querySelector('.relief-network-stage')).perspective"), '700px')
        assert.equal(await evaluate("getComputedStyle(document.querySelector('.relief-network-plane')).animationName"), 'none')
        const numbers = await evaluate("[...document.querySelectorAll('.workspace-metrics .metric b [aria-hidden=true]')].map(node => Number(node.textContent.replaceAll(',', '')))")
        assert.deepEqual(numbers, [dataset.centres, dataset.shelters, dataset.volunteers])
        assert.equal(await evaluate("Number(document.querySelector('.workspace-hero-stat strong [aria-hidden=true]').textContent.replaceAll(',', ''))"), dataset.available_blankets)
        await click('View inventory')
        assert.equal(await evaluate('document.activeElement.id'), 'blanket-inventory')
        await click('Stock share %')
        assert.equal(await evaluate("document.querySelector('#blanket-inventory button').getAttribute('aria-pressed')"), 'true')
        await screenshot('artwork/internal-dashboard.png')
      }
      if (demoRole === 'admin' && ['centres', 'shelters', 'volunteers'].includes(link)) {
        await text(' of ' + dataset[link])
        if (link !== 'centres') {
          await click('Show filmstrip')
          await text('Record 1 of ' + dataset[link])
          await click('Show list')
        }
      }
      if (link === 'deliveries' && demoRole === 'volunteer') {
        await text('Details')
        await click('Details')
        await until(() => evaluate("Boolean(document.querySelector('.relief-route-stage polyline'))"), 'record route geometry')
      }
      if (link === 'shelters' && demoRole === 'shelter') {
        await until(() => evaluate("Boolean(document.querySelector('.profile-record'))"), 'shelter profile')
        await screenshot('artwork/internal-shelter.png')
      }

      for (const [width, isMobile] of [[1440, false], [820, true], [390, true]]) {
        await viewport(width, 900, isMobile)
        assert.ok(await evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),
          `${demoRole}/${link} overflows at ${width}px`)
      }
      if (link === 'dashboard' && demoRole === 'admin') await screenshot('artwork/internal-dashboard-mobile.png')
      await viewport(1440, 1000)
    }
    if (demoRole !== 'admin') {
      await navigate(demo + '/#map')
      await text('Administrator access is required.')
    }
    await click('Change demo role')
    await text('Choose a demo workspace.')
  }
  assert.equal(await evaluate(`fetch('/api/v1/dashboard', {headers:{'X-Blanket-Run-Demo':'admin'}}).then(response => response.status)`), 200)
  assert.equal(await evaluate(`fetch('/api/v1/donations', {method:'POST'}).then(response => response.status)`), 404)

  await navigate(local + '/#map')
  await text('Local FastAPI')
  assert.equal(await evaluate("!!document.querySelector('.operations')"), false)
  await submit({ token: 'invalid' })
  await text('Unable to connect.')
  await navigate(local + '/#signin')
  await cdp('Page.reload', { ignoreCache: true })
  await text('Sign in to Blanket Run.')
  await text('Connect to local API')
  const cases = [
    ['donor', undefined, 'Donor workspace', 'donations'],
    ['shelter', 'S001', 'Shelter workspace', 'shelters'],
    ['centre', 'C001', 'Collection Centre workspace', 'centres'],
    ['volunteer', 'V001', 'Volunteer workspace', 'volunteers'],
    ['admin', undefined, 'Administrator workspace', 'dashboard'],
  ]
  async function readLocal(path, bearer) {
    const response = await fetch(api + path, { headers: { Authorization: 'Bearer ' + bearer } })
    assert.equal(response.status, 200, path)
    return response.json()
  }
  async function chooseOption(selector, value) {
    await evaluate(`(() => {
      const field = document.querySelector(${JSON.stringify(selector)})
      field.value = ${JSON.stringify(value)}
      field.dispatchEvent(new Event('change', { bubbles: true }))
    })()`)
  }

  let shelterRequestId
  for (const [role, id, workspace, page] of cases) {
    await navigate(local + '/#signin')
    await text('Connect to local API')
    const bearer = token(role, id)
    await submit({ token: bearer })
    await until(() => evaluate("document.querySelector('.workspace-context')?.textContent === " +
      JSON.stringify(workspace)), workspace)
    assert.equal(await evaluate("document.querySelector('.operations').dataset.workspacePage"), page)
    console.log('Opened ' + workspace)
    const links = demoCases.find(([, name]) => name === role)[3]
    for (const link of links) await openWorkspacePage(link)

    if (role === 'donor') {
      await openWorkspacePage('donations')
      await submit({ centre: 'C001', donor: 'Synthetic Regression Donor', quantity: '3' }, 'form:has(input[name=donor])')
      await text('Awaiting physical receipt verification.')
      const donations = await readLocal('/donations', bearer)
      assert.ok(donations.some(row => row.donor_name === 'Synthetic Regression Donor' && row.status === 'pending'))
      await openWorkspacePage('volunteers')
      await text('Apply to volunteer')
      await click('Apply to volunteer')
      const form = 'form.management-form'
      await evaluate(`document.querySelector('${form} [name=vehicle_type]').value = 'car';
        document.querySelector('${form} [name=vehicle_type]').dispatchEvent(new Event('change', {bubbles:true}))`)
      await submit({
        name: 'Synthetic Browser Applicant', contact_number: '+910000004687',
        email: 'browser-applicant@example.invalid', address: 'Synthetic Pilot Address',
        latitude: '28.6', longitude: '77.2', vehicle_type: 'car', capacity_blankets: '15',
        available: 'true', verification_document_id: 'DEMO-VERIFY', license_document_id: 'DEMO-LICENSE',
      }, form)
      await until(() => evaluate("document.querySelector('.confirmation-slip')?.textContent.includes('pending')"), 'pending application receipt')
    }
    if (role === 'shelter') {
      await openWorkspacePage('requests')
      await text('Submit request')
      await submit({ quantity: '5', urgency: 'high', reason: 'Synthetic cold weather regression' }, 'form.request-fields')
      await text('Request received')
      shelterRequestId = await evaluate("document.querySelector('.confirmation-slip p strong').textContent")
      const requests = await readLocal('/requests', bearer)
      assert.ok(requests.some(row => row.request_id === shelterRequestId && row.priority.urgency === 100))
    }
    if (role === 'centre') {
      const before = (await readLocal('/centres', bearer))[0]
      await openWorkspacePage('donations')
      await text('Verify receipt')
      await click('Verify receipt')
      await submit({ accepted: '3' }, 'form:has(input[name=accepted])')
      await text('3 accepted in this verification.')
      const after = (await readLocal('/centres', bearer))[0]
      assert.equal(after.available_blankets, before.available_blankets + 3)
    }
    if (role !== 'admin') {
      await navigate(local + '/#map')
      await text('Administrator access is required.')
      assert.equal(await evaluate("!!document.querySelector('nav a[href=\"#map\"]')"), false)
    } else {
      assert.ok(shelterRequestId)
      await openWorkspacePage('allocations')
      await until(() => evaluate("[...document.querySelectorAll('.priority-list button')].some(button => button.textContent.includes('S001'))"), 'S001 priority')
      await evaluate("[...document.querySelectorAll('.priority-list button')].find(button => button.textContent.includes('S001')).click()")
      await text(shelterRequestId)
      await click('Preview allocation')
      await text('Approve and reserve')
      await until(() => evaluate("[...document.querySelectorAll('button')].some(button => button.textContent === 'Approve and reserve' && !button.disabled)"), 'approvable plan')
      await click('Approve and reserve')
      await text('tasks created')
      const deliveries = await readLocal('/deliveries', bearer)
      const assigned = deliveries.find(row => row.request_id === shelterRequestId)
      assert.ok(assigned)
      await openWorkspacePage('map')
      await until(() => evaluate("Boolean(document.querySelector('.operations-coordinate-map .map-delivery'))"), 'allocated delivery map marker')
      await openWorkspacePage('analytics')
      await text('Fulfilment progress')
      await navigate(local + '/#deliveries?delivery=' + encodeURIComponent(assigned.delivery_id))
      const actionSelect = 'select:has(option[value=reportEmergency])'
      await until(() => evaluate(`Boolean(document.querySelector('${actionSelect}'))`), 'emergency action')
      await chooseOption(actionSelect, 'reportEmergency')
      await submit({ latitude: '28.6', longitude: '77.2', reason: 'vehicle_breakdown', note: 'Synthetic regression emergency' },
        '.delivery-record form')
      await until(() => evaluate("Boolean(document.querySelector('.confirmation-slip'))"), 'emergency receipt')

      await openWorkspacePage('volunteers')
      await text('Volunteer application queue')
      await click('Volunteer application queue')
      await until(() => evaluate("document.querySelector('select[name=application_id]')?.options.length > 1"), 'application visible for review')
      const id = await evaluate("document.querySelector('select[name=application_id]').options[1].value")
      await submit({ application_id: id, decision: 'approve', reason: 'Synthetic browser test' },
        'details:has(select[name=application_id]) form')
      await until(() => evaluate("[...document.querySelectorAll('.confirmation-slip')].some(node => node.textContent.toLowerCase().includes('approved'))"), 'approved application receipt')
      await cdp('Page.reload', { ignoreCache: true })
      await text('Connect to local API')
      continue
    }
    await click('Sign out')
    await text('Connect to local API')
    await navigate(local + '/#dashboard')
    assert.equal(await evaluate("!!document.querySelector('.operations')"), false)
  }
  console.log('Browser checks passed for all five dataset and local API workspaces.')
} finally {
  socket?.close()
  for (const child of children.reverse()) child.kill()
}
