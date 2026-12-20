import assert from 'node:assert/strict'
import test from 'node:test'
import { createServer } from 'vite'

test('hosted workspace follows scoped API permissions rather than the selected card', async t => {
  const server = await createServer({
    configFile: false, envDir: false,
    server: { middlewareMode: true, hmr: false, watch: null },
    optimizeDeps: { noDiscovery: true },
  })
  t.after(() => server.close())
  const { readHostedWorkspace, pagesFor, startPage } = await server.ssrLoadModule('/src/workspaceAccess.ts')
  const { ApiFailure } = await server.ssrLoadModule('/src/api.ts')
  const signal = new AbortController().signal
  const cases = [
    ['admin', ['listApplications']],
    ['shelter', ['listRequests', 'listDeliveries']],
    ['centre', ['listDonations', 'listDeliveries']],
    ['donor', ['listDonations']],
    ['volunteer', ['listDeliveries']],
  ]
  function reader(allowed, status = 403) {
    return async (operation, requestSignal) => {
      assert.equal(requestSignal, signal)
      if (!allowed.includes(operation)) throw new ApiFailure(status, null)
      return []
    }
  }
  for (const [role, allowed] of cases) {
    assert.equal(await readHostedWorkspace(signal, reader(allowed)), role)
    assert.ok(pagesFor(role).includes(startPage[role]))
    assert.equal(pagesFor(role).includes('map'), role === 'admin')
    assert.equal(pagesFor(role).includes('analytics'), role === 'admin')
  }
  assert.equal(await readHostedWorkspace(signal, reader(['dashboard'])), null)
  await assert.rejects(readHostedWorkspace(signal, reader([])), /approved Blanket Run access grant/)
  await assert.rejects(readHostedWorkspace(signal, reader([], 503)), /HTTP 503/)
})

test('explicit connected demo checks public health without fixture fallback or role credentials', async t => {
  const base = 'https://isolated-demo.example.invalid/api/v1'
  const server = await createServer({
    configFile: false, envDir: false,
    server: { middlewareMode: true, hmr: false, watch: null },
    optimizeDeps: { noDiscovery: true },
    define: {
      'import.meta.env.VITE_API_BASE_URL': JSON.stringify(base),
      'import.meta.env.VITE_CONNECTED_DEMO': '"true"',
      'import.meta.env.VITE_USE_MOCKS': '"true"',
    },
  })
  t.after(() => server.close())
  const { connectedDemo, mock, get, post } = await server.ssrLoadModule('/src/api.ts')
  assert.equal(connectedDemo, true)
  assert.equal(mock, false)
  const fetch = t.mock.method(globalThis, 'fetch', async (url, options) => {
    assert.equal(url, base + '/health')
    assert.equal(options.method, 'GET')
    assert.equal(options.credentials, 'omit')
    assert.equal(options.redirect, 'error')
    assert.equal(options.headers.has('Authorization'), false)
    assert.equal(options.headers.has('X-Blanket-Run-Demo'), false)
    return Response.json({ status: 'ok', contract_version: '1.0.0' })
  })
  const signal = new AbortController().signal
  assert.equal((await get('health', signal)).status, 'ok')
  await assert.rejects(get('dashboard', signal), /server-issued demo identity/)
  await assert.rejects(post({ key: 'createDonation', body: {}, idempotencyKey: 'test' }), /server-issued demo identity/)
  assert.equal(fetch.mock.callCount(), 1)
  fetch.mock.mockImplementation(async () => Response.json({ message: 'Unavailable' }, { status: 503 }))
  await assert.rejects(get('health', signal), /HTTP 503/)
  assert.equal(fetch.mock.callCount(), 2)
})
